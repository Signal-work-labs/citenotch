"""Compare five discovered SCI JUDIS editions with the pinned offline SCR pilot."""
from __future__ import annotations

import argparse
import json
from datetime import date
from io import BytesIO
from pathlib import Path
import re

import pypdf

from pilot_missing_judgments import norm, pinned, sha
from review_archive_candidates import bounded_document, load_tars

# The document IDs below were discovered in primary SCI judgments returned
# for exact party/date searches. Never guess IDs or fetch arbitrary URLs.
# SCR locator for 28804 is a visually checked OCR form on PDF p. 3; for
# 29159 we preserve the conflicting *printed* Civil Appeal designation.
# Fields: JUDIS ID, downloaded SHA-256, archive ID, decision, type/no./year,
# expected petitioner/respondent (JUDIS), SCR appeal pattern, closing anchor.
RECIPES = (
    ("28670","768650aa91a8d7cb91c6ffab74f156fa0d7a2b724559ddc55cdea4d63d2328fd","2007_2_862_875","2007-02-20",
     "crl.","664","2002","S.M.S. Pharmaceuticals Ltd","Neeta Bhalla & Anr",
     r"criminal appeal no\. 664 of 2002\.","fee assessed at Rs. 10,000/-."),
    ("28804","09ca2e39bcdc83cf6750efcd8809f9314d706759e71646d4add014d6ae6a1076","2007_4_960_967","2007-04-05",
     "civil","1813","2007","Commnr. of Income Tax & Anr","M/s. Distillers Co. Ltd.",
     r"civil appeal no\. l 813 of2007\.","fee assessed at Rs. 25,000/-."),
    ("29048","f8a61c51fb3e14b85a8852e0ada235361163cc3208c946edc34e03597575d3ba","2007_6_1152_1181","2007-05-16",
     "civil","1672","2006","G.L. Sultania and another","The Securities and Exchange Board of India and others",
     r"civil appeal no\. 1672 of2006\.","dismissed but without any order as to costs."),
    ("29159","141148bfc7bf94fa3955d140a25953acdcc8332ce99490cd1e3601ae765c30d8","2007_7_1137_1140","2007-06-21",
     "crl.","1295","2002","State of Punjab and Ors","Kuldip Singh",
     r"civil appeal no\. 1295 of 2002\.","extent."),
    ("29538","daabb38cbf0728dc400cb70740e91882bb4c4e0f41fee12df9117fd80b1df6dc","2007_9_1091_1096","2007-09-18",
     "crl.","1250","2007","Anil Ritolla @ A.K. Ritolia","State of Bihar & Anr",
     r"criminal appeal no\. 1250 of 2007\.","there shall be no order as to costs."),
)
URL = "https://api.sci.gov.in/jonew/judis/"
HEADER = re.compile(r"http://JUDIS\.NIC\.IN SUPREME COURT OF INDIA Page ([1-9][0-9]*) of ([1-9][0-9]*)")
BYLINE = re.compile(r"(?:Dr\. )?[A-Z][A-Za-z .'-]{1,60}, J\.")
DOCKET_LINE = re.compile(r"(?:CIVIL|CRIMINAL) APPEAL NO\. [1-9][0-9]* OF [0-9]{4}",re.I)
DOCKET_SLP = re.compile(r"\(Arising out of SLP \((?:C|Crl\.)\) No\. ?[1-9][0-9]* of [0-9]{4}\)", re.I)


def unwrap(data):
    if data.startswith(b"%PDF-"):
        return data, "raw PDF"
    # All five actual responses used a little-endian byte-count prefix.
    if data[4:9] == b"%PDF-" and int.from_bytes(data[:4],"little")==len(data)-4:
        return data[4:], "four-byte length-prefixed PDF"
    raise ValueError("unsupported SCI PDF response wrapper")


def tokens(text):
    return re.findall(r"[^\W_]+",text.casefold())


def collect(pages, recipe):
    _,_,_,decision,kind,number,year,party1,party2,_,tail=recipe
    lines=[]
    detached=[]
    for i,page in enumerate(pages,1):
        pairs=[(n,norm(line)) for n,line in enumerate(page.splitlines(),1) if line.strip()]
        if not pairs or not (h:=HEADER.fullmatch(pairs[0][1])) or (int(h[1]),int(h[2]))!=(i,len(pages)):
            raise ValueError("missing or non-sequential official page counter")
        if any(HEADER.fullmatch(l) for _,l in pairs[1:]):
            raise ValueError("multiple official page headers in page")
        lines.append(pairs[1:])
        detached.append(pairs[0][0])
    first=[l for _,l in lines[0]]
    headings=["CASE NO.:",f"Appeal ({kind}) {number} of {year}","PETITIONER:",party1,
              "RESPONDENT:",party2,f"DATE OF JUDGMENT: {date.fromisoformat(decision):%d/%m/%Y}","BENCH:"]
    if first[:len(headings)]!=headings:
        raise ValueError("official petitioner, respondent, docket or date conflicts")
    marks=[i for i,l in enumerate(first) if l=="JUDGMENT:"]
    if len(marks)!=1 or first[marks[0]+1:marks[0]+2]!=["J U D G M E N T"]:
        raise ValueError("official court-body boundary is not unique")
    start=marks[0]+2
    while start<len(first) and (DOCKET_LINE.fullmatch(first[start]) or DOCKET_SLP.fullmatch(first[start])):
        start+=1
    if start>=len(first) or not BYLINE.fullmatch(first[start]):
        raise ValueError("no simple judicial byline after official title; compound caption or layout held")
    if not lines[-1] or not lines[-1][-1][1].endswith(tail):
        raise ValueError("last physical page differs from pinned terminal judgment anchor")
    kept=[lines[0][start:],*lines[1:]]
    spans=[]
    chunks=[]
    for i,page in enumerate(kept,1):
        if not page or any(l in {"JUDGMENT:", "J U D G M E N T", "HEADNOTE:", "BENCH:"} for _,l in page):
            raise ValueError("additional editorial or judgment boundary")
        text="\n".join(l for _,l in page)
        spans.append(dict(pdf_page=i,first_line=page[0][0],last_line=page[-1][0],text_sha256=sha(text.encode())))
        chunks.append(text)
    return "\n\n".join(chunks),spans


def shingle_overlap(official, alternate):
    def grams(text):
        seq=tokens(text)
        return set(zip(seq,seq[1:],seq[2:],seq[3:],seq[4:]))
    o,s=grams(official),grams(alternate)
    return dict(official_unique_five_token_spans=len(o), also_seen_in_scr_layout=len(o&s))


def inspect(recipe,pilot,found,directory):
    jid,digest,ident,decision,kind,number,year,party1,party2,scr_number,tail=recipe
    receipt={"archive_id":ident,"neutral":pilot["neutral"],"decision_date":decision,
             "source_url":URL+jid+".pdf","status":"held","source_review":"not_quote_verified",
             "scr_register_page":pilot["official_register_page"],"scr_register_ordinal":pilot["official_register_ordinal"],
             "official_case_number":f"{kind} {number}/{year}","scr_pdf_copies":pilot["pdf_copies"]}
    try:
        raw=pinned(directory/(jid+".pdf"),digest,4*1024*1024)
        receipt["official_download_sha256"]=sha(raw)
        payload,wrapper=unwrap(raw)
        receipt.update(pdf_payload_sha256=sha(payload),delivery_wrapper=wrapper)
        expected={v["partition"]:(v["pdf_sha256"],v["pdf_tar_sha256"]) for v in pilot["pdf_copies"]}
        if (pilot["decision_date"]!=decision or not expected or set(expected)!=set(found) or any(
            not data or (sha(data),tar)!=expected[k] for k,(data,tar) in found.items())):
            raise ValueError("SCR source differs from the pinned batch receipt")
        old_pages=bounded_document(next(iter(found.values()))[0])
        scr_head=norm(old_pages[0].partition("\f")[0]).casefold()
        # Title anchor is a narrow case-specific comparison, not fuzzy name
        # matching. Abbreviations below are observed in the pinned editions.
        party_anchors={"28670":("pharmaceuticals ltd","neeta bhalla"),
                       "28804":("income tax","distillers co."),
                       "29048":("sul tania","securities and exchange"),
                       "29159":("sta te of punjab","kuldip singh"),
                       "29538":("anil ritolla","state of bihar")}
        if not all(x in scr_head for x in party_anchors[jid]):
            raise ValueError("SCR names not found in first physical page")
        scr_hits=[i for i,p in enumerate(old_pages[:8],1)
                  if re.search(scr_number,norm(p.partition("\f")[0]),re.I)]
        if len(scr_hits)!=1:
            raise ValueError("SCR docket phrase not unique in pinned edition")
        receipt["scr_appeal_pdf_page"]=scr_hits[0]
        pdf=pypdf.PdfReader(BytesIO(payload),strict=True)
        if pdf.is_encrypted or not 1<=len(pdf.pages)<=40:
            raise ValueError("official PDF page count outside limits or locked")
        pages=[p.extract_text() for p in pdf.pages]
        if sum(map(len,pages))>1_000_000:
            raise ValueError("official text outside bounded size")
        body, spans=collect(pages,recipe)
        if jid=="29159":
            raise ValueError("SCR visibly prints civil appeal while official JUDIS says criminal; identity held")
        scr="\n".join(p.partition("\f")[0] for p in old_pages)
        # Similarity is a diagnostic across untrusted SCR extracted layout;
        # matching words cannot establish quote correctness or a common end.
        agreement=shingle_overlap(body,scr)
        receipt.update(status="official_bounded_review_only",evidence=spans,comparison=agreement,
                       official_text_sha256=sha(body.encode()),word_count=len(body.split()),
                       note=("SCR docket read directly on source scan: 1813, not extraction's l 813."
                             if jid=="28804" else "No claim of exact equality to the SCR text."))
        return receipt,body
    except (ValueError,OSError,pypdf.errors.PyPdfError) as exc:
        return dict(receipt,reason=str(exc)),None


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("pilot_receipt","archive_cache","official_dir","new_output_dir"):
        cli.add_argument(k,type=Path)
    cli.add_argument("--pilot-sha256",required=True)
    a=cli.parse_args()
    if pypdf.__version__!="7.4.1" or a.new_output_dir.exists() or a.new_output_dir.is_symlink():
        cli.error("requires pypdf 7.4.1 and a new output directory")
    report=json.loads(pinned(a.pilot_receipt,a.pilot_sha256,256*1024))
    if report["status"]!="offline_review_only" or report["sampled"]!=36:
        cli.error("expected pinned 36-judgment SCR pilot receipt")
    chosen={r[2] for r in RECIPES}
    rows=[p for p in report["receipts"] if p["archive_id"] in chosen]
    if len(rows)!=len(chosen) or {p["archive_id"] for p in rows}!=chosen:
        cli.error("incomplete or duplicate SCR pilot identities")
    by_id={p["archive_id"]:p for p in rows}
    archives=load_tars(a.archive_cache,[
        {"archive_id":r["archive_id"],"archive_copies":r["archive_metadata_copies"],
         "status":"matched_identity"} for r in rows])
    results=[inspect(r,by_id[r[2]],archives[r[2]],a.official_dir) for r in RECIPES]
    a.new_output_dir.mkdir(mode=0o700)
    for r,text in results:
        if text:
            (a.new_output_dir/(r["archive_id"]+".judis-review-only.txt")).write_text(text,encoding="utf-8")
    output={"version":1,"status":"offline_review_only","scr_pilot_receipt_sha256":a.pilot_sha256,
            "eligible_for_quote_or_index":False,"verified_content_count":0,
            "original_pilot_sampled":36,"official_sources_tested":len(RECIPES),
            "receipts":[r for r,_ in results]}
    (a.new_output_dir/"pilot-receipt.json").write_text(json.dumps(output,indent=2))
    print([(r["neutral"],r["status"],r.get("reason",r.get("comparison"))) for r,_ in results])


if __name__=="__main__":
    main()
