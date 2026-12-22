"""Build a self-contained offline Scan/OCR evidence queue for one pinned SCR draft."""
from __future__ import annotations

import argparse
import base64
import html
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from apply_scr_numeric_review import apply, digest, read, rect
from record_scr_review_decisions import build_packet

PNG = b"\x89PNG\r\n\x1a\n"

# Linked note coordinates are separate from the OCR body. Preserve the unresolved
# decision: these clips are evidence for a reviewer, not an automatic citation.
LINKS = {
    ("1952_1_513_518", "63f75a1dbc75066a79e5cc8baf9b66ca56ff59067c939b9a0e507d4b91e2ded6"):
        (5, "Abdur Rahim v. Barkat", [0.163, 0.850, 0.205, 0.025], "(1928) 55 I A. 96"),
    ("1952_1_674_682", "af0bef8d190318aec38fb09ff99576c3e0f34dd5f12a3dcbfce6d29fd7d62f90"):
        (8, "Rasik Lal", [0.165, 0.895, 0.320, 0.024], "(1910) I.L.R. 37 Cal. 259"),
}

STYLE = """body{margin:auto;max-width:70rem;padding:1.25rem;font:1rem/1.5 system-ui,sans-serif;color:#1f302a;background:#f8f7f2}
article{background:#fff;border:1px solid #ccd4cd;border-radius:8px;margin:1rem 0;padding:1rem}
.grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1rem}
figure{margin:0}figcaption,small{display:block;color:#394941}img{max-width:100%;height:auto;border:1px solid #ccd4cd}
code{overflow-wrap:anywhere;white-space:pre-wrap}h1,h2,h3{line-height:1.2}h3{margin-top:0}
nav,summary{margin-block:1rem}a{color:#15563d}a:focus-visible,summary:focus-visible{outline:3px solid #15563d}
@media(max-width:42rem){.grid{grid-template-columns:1fr}}"""

LABEL = {"corrected": "Corrected in draft", "confirmed": "Confirmed unchanged", "held": "Held for review"}


def queue(pdf, ocr, receipt, recipe):
    verified = apply(pdf, ocr, receipt, recipe)
    source = verified["source"]
    link = LINKS.get((source["archive_id"], source["pdf_sha256"]))
    originals = ocr.decode().split("\n")
    updated = verified["draft_text"].split("\n")
    offsets = {}
    index = 0
    for page in source["regions"]:
        offsets[page["pdf_page"]] = index
        index += page["recognized_line_count"]
    rows, clips = [], []
    if len(verified["reviews"]) > 32:
        raise ValueError("queue exceeds validated batch size")
    for record in sorted(verified["reviews"], key=lambda r: (r["decision"] != "held", r["pdf_page"], r["line"], r["column"])):
        page = record["pdf_page"]
        scan = record["scan_rectangle"]
        line = offsets[page] + record["line"] - 1
        row = {**record, "original_line": originals[line], "draft_line": updated[line],
               "scan_index": len(clips)}
        clips.append({"page": page, "rectangle": scan})
        if (link and record["decision"] == "held" and record["kind"] == "reporter_citation"
                and (page, record["before"]) == link[:2]):
            note_rect, reading = link[2:]
            rect(note_rect)
            row["note"] = {"index": len(clips), "rectangle": note_rect, "reading": reading}
            clips.append({"page": page, "rectangle": note_rect})
        rows.append(row)
    return source, rows, clips


def document(source, rows, clips, images):
    e = lambda s: html.escape(str(s), quote=True)
    if len(images) != len(clips):
        raise ValueError("missing scan clip")
    def figure(index, title, page):
        b64 = images[index]
        png = base64.b64decode(b64, validate=True)
        if not png.startswith(PNG):
            raise ValueError("non-PNG scan raster")
        geometry = e(clips[index]["rectangle"])
        return (f'<figure><figcaption>{e(title)} · PDF page {e(page)}</figcaption>'
                f'<img src="data:image/png;base64,{b64}" alt="{e(title)}, PDF page {e(page)}">'
                f'<small>Page rectangle: {geometry}</small><details><summary>Clip SHA-256</summary>'
                f'<code>{digest(png)}</code></details></figure>')
    counts = Counter(r["decision"] for r in rows)
    chunks = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        f'<title>SCR evidence queue · {e(source["neutral"])}</title><style>{STYLE}</style></head><body><main>',
        f'<h1>SCR evidence queue</h1><p>{e(source["neutral"])} · archive member {e(source["archive_member"])}</p>',
        '<p><strong>Offline review only. Not ready to quote or index.</strong> '
        'This queue shows selected spans, not a fully verified judgment.</p>',
        f'<p>{counts["held"]} held · {counts["corrected"]} corrected in draft · {counts["confirmed"]} confirmed unchanged</p>',
        '<nav aria-label="Queue"><a href="#entries">Review entries</a></nav>',
        f'<details><summary>Source provenance</summary><dl><dt>PDF SHA-256</dt><dd><code>{e(source["pdf_sha256"])}</code></dd>'
        f'<dt>Original OCR SHA-256</dt><dd><code>{e(source["ocr_sha256"])}</code></dd></dl></details>',
        '<h2 id="entries">Review entries</h2>',
    ]
    for i, r in enumerate(rows, 1):
        label, page = LABEL[r["decision"]], r["pdf_page"]
        chunks += [f'<article aria-labelledby="entry-{i}"><h3 id="entry-{i}">{e(label)} · {e(r["kind"].replace("_"," "))}</h3>',
                   f'<p>PDF page {page} · OCR line {r["line"]}, column {r["column"]}</p><div class="grid">',
                   figure(r["scan_index"], "Original scan", page),
                   f'<div><p>Original OCR<br><code>{e(r["original_line"])}</code></p>'
                   f'<p>Reviewed draft line<br><code>{e(r["draft_line"])}</code></p></div></div>']
        if r["decision"] == "held":
            chunks.append(f'<p>{e(r["reason"])}</p>')
        if "note" in r:
            n = r["note"]
            chunks.extend(['<section aria-label="Linked reporter footnote"><h4>Linked reporter footnote</h4>',
                           figure(n["index"], "Separate reporter footnote", page),
                           f'<p>Provisional reading: <code>{e(n["reading"])}</code>. '
                           'Shown separately; not inserted into judgment text or marked verified.</p></section>'])
        chunks.append('</article>')
    return "\n".join(chunks + ['</main></body></html>'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pdf", "ocr", "receipt", "recipe", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--packet-output", type=Path, help="new local decision packet JSON")
    a = parser.parse_args()
    try:
        pdf, ocr = read(a.pdf, 2_000_000), read(a.ocr, 160_000)
        receipt, recipe = read(a.receipt, 160_000), read(a.recipe, 160_000)
        decoded_receipt, decoded_recipe = json.loads(receipt), json.loads(recipe)
        source, rows, clips = queue(pdf, ocr, decoded_receipt, decoded_recipe)
        if a.packet_output and a.packet_output.exists():
            raise FileExistsError("decision packet must be new")
        swift = Path(__file__).resolve().with_name("render_scr_review_clips.swift")
        images = json.loads(subprocess.run(
            ["swift", str(swift), str(a.pdf.resolve()), source["pdf_sha256"]],
            input=json.dumps(clips).encode(), capture_output=True, check=True, timeout=120).stdout)
        result = document(source, rows, clips, images)
        if a.packet_output:
            draft_hash = apply(pdf, ocr, decoded_receipt, decoded_recipe)["draft_sha256"]
            packet = build_packet(source, rows, clips, images, draft_hash,
                                  digest(result.encode()), digest(receipt), digest(recipe))
        with a.output.open("x", encoding="utf-8") as f:
            f.write(result)
        if a.packet_output:
            with a.packet_output.open("x", encoding="utf-8") as f:
                json.dump(packet, f, indent=2)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as err:
        parser.exit(2, f"Evidence queue held ({type(err).__name__}); inputs unchanged.\n")
    print(f"{source['neutral']}: {len(rows)} review entries, {sum('note' in r for r in rows)} linked footnote clips")


if __name__ == "__main__":
    main()
