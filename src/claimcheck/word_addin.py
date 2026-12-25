"""Optional Word task pane with one-use, session-bound verification codes."""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
import threading
import time
from html import escape
from urllib.parse import urlsplit

TTL = 300
MAX_CODES = 256
OFFICE_CDN = "https://officeapis.public.onecdn.static.microsoft/1/office.js"


def secure_origin(value: str) -> str:
    try:
        url = urlsplit(value)
        if (url.scheme != "https" or not url.hostname or url.username or url.password or
                url.path not in ("", "/") or url.query or url.fragment or
                not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?", url.netloc)):
            return ""
        return "https://" + url.netloc
    except ValueError:
        return ""


class PairCodes:
    """Ephemeral hashed codes; one outstanding code per user, single use."""

    def __init__(self):
        self._lock = threading.Lock()
        self._codes: dict[str, tuple[int, str, float]] = {}

    @staticmethod
    def _digest(value: str) -> str:
        return hashlib.sha256(value.encode()).hexdigest()

    def issue(self, user_id: int, session_token: str) -> str:
        now = time.monotonic()
        with self._lock:
            self._codes = {key: item for key, item in self._codes.items()
                           if item[2] > now and item[0] != user_id}
            if len(self._codes) >= MAX_CODES:
                raise ValueError("Too many active Word codes. Try again shortly.")
            token = secrets.token_urlsafe(32)
            self._codes[self._digest(token)] = (user_id, self._digest(session_token), now + TTL)
            return token

    def consume(self, token: str) -> tuple[int, str] | None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            return None
        with self._lock:
            row = self._codes.pop(self._digest(token), None)
        if row and row[2] > time.monotonic():
            return row[0], row[1]
        return None


def manifest(origin: str) -> str:
    base = escape(origin, quote=True)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp xmlns="http://schemas.microsoft.com/office/appforoffice/1.1" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="TaskPaneApp">
<Id>62fbe93d-6da3-4df5-8b4c-c1bcda1f1cab</Id>
<Version>1.0.0.0</Version>
<ProviderName>Signalwork Labs</ProviderName>
<DefaultLocale>en-US</DefaultLocale>
<DisplayName DefaultValue="CiteNotch"/>
<Description DefaultValue="Check selected or whole-document text against the configured CiteNotch legal corpus."/>
<SupportUrl DefaultValue="{base}/word/setup"/>
<AppDomains><AppDomain>{base}</AppDomain></AppDomains>
<Hosts><Host Name="Document"/></Hosts>
<DefaultSettings><SourceLocation DefaultValue="{base}/word/pane"/></DefaultSettings>
<Permissions>ReadDocument</Permissions>
</OfficeApp>'''


def setup_body(code: str = "") -> str:
    shown = (f'<p role="status">Single-use code, expires in five minutes. Copy it into the trusted CiteNotch Word pane. '
             f'Never share it.</p><label for="word-code">Verification code</label><input readonly id="word-code" value="{escape(code,quote=True)}">'
             if code else "")
    return ('<p>Use CiteNotch in Word without opening your document to other accounts. The add-in reads only text '
            'you explicitly select or import, and only submits it after you press Check. It never modifies a document.</p>'
            '<p><a class="button" href="/word/manifest.xml">Download Word add-in manifest</a></p>'
            '<p>Sideload the manifest through your Word installation. The HTTPS installation must have Word enabled.</p>'
            '<form method="post" action="/word/pair"><button type="submit">Generate a one-use verification code</button></form>'
            + shown + '<p class="hint">Each code authorizes one check, not account access. Signing out or changing your password invalidates it.</p>')


WORD_STYLE = '''
:root {color-scheme:only light;font:16px/1.45 system-ui,sans-serif;color:#192e28;background:#f7f5ef}
*{box-sizing:border-box}body{margin:0;padding:16px}h1,h2,h3{font-family:Georgia,serif;margin:0 0 .65rem}h1{font-size:1.5rem}h2{font-size:1.2rem}p{margin:0 0 .8rem}
label{display:block;font-weight:650;margin:.6rem 0 .2rem}button,input,textarea,select{font:inherit;min-height:44px;border:1px solid #777d72;border-radius:4px;background:#fff;padding:.5rem .6rem;color:#192e28}
textarea,input,select{width:100%;overflow-wrap:anywhere}textarea{min-height:90px}button{cursor:pointer}button:disabled{opacity:.6;cursor:not-allowed}
.primary{color:#fff;background:#214a3c;border-color:#214a3c;font-weight:650;width:100%}a{color:#214a3c}a:focus-visible,button:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible{outline:3px solid #214a3c;outline-offset:2px}
.controls{display:flex;flex-wrap:wrap;gap:.5rem}.sheet{background:#fff;border:1px solid #dcd8cc;border-radius:4px;padding:.9rem;margin-top:1rem}
article{border-top:1px solid #dcd8cc;padding:.8rem 0;white-space:normal;overflow-wrap:anywhere}blockquote{white-space:pre-wrap;margin:.5rem 0;font-family:Georgia,serif}
.hint{color:#4d5b55;font-size:.87rem}.badge{font-weight:650;color:#85490d}#status{margin-top:.7rem;overflow-wrap:anywhere}[hidden]{display:none!important}
'''

WORD_SCRIPT = r'''
const q = id => document.getElementById(id);
const status = q('status'), draft = q('draft'), token = q('pair-code'), findings = q('findings');
let report = null, reading = false, hostReady = false;
const caps = {chars:400000,bytes:5000000,slices:80};
function ready(value) {
  q('read-selection').disabled=!value;
  q('read-document').disabled=!value;
}
function resolveOffice(call) {
  return new Promise((resolve,reject)=>call(result=>{
    if(result.status===Office.AsyncResultStatus.Succeeded) resolve(result.value);
    else reject(new Error('Word could not read this text.'));
  }));
}
async function readWhole() {
  const file=await resolveOffice(cb=>Office.context.document.getFileAsync(Office.FileType.Text,{sliceSize:65536},cb));
  try {
    if(!Number.isInteger(file.size)||!Number.isInteger(file.sliceCount)||file.sliceCount<1||file.size>caps.bytes || file.sliceCount>caps.slices) throw new Error('Document exceeds the text limits.');
    let value='',decoder=new TextDecoder('utf-8',{fatal:true});
    for(let i=0;i<file.sliceCount;i++){
      const slice=await resolveOffice(cb=>file.getSliceAsync(i,cb));
      value+=typeof slice.data==='string'?slice.data:decoder.decode(new Uint8Array(slice.data),{stream:true});
      if(value.length>caps.chars) throw new Error('Document exceeds the text limits.');
    }
    value+=decoder.decode();
    return value;
  } finally {file.closeAsync(()=>{});}
}
async function read(which) {
  if(reading)return;
  reading=true;ready(false);status.textContent='Reading Word text locally…';
  draft.value='';report=null;findings.replaceChildren();q('download').hidden=true;
  try {
    const text=which==='selection'
      ? await resolveOffice(cb=>Office.context.document.getSelectedDataAsync(Office.CoercionType.Text,cb))
      : await readWhole();
    if(typeof text!=='string'||!text.trim()||[...text].length>caps.chars||new TextEncoder().encode(text).length>caps.bytes)
      throw new Error('Select nonempty text within the document limits.');
    draft.value=text;status.textContent='Text loaded locally. Confirm the contents, then check explicitly.';
  } catch(error){status.textContent=error.message;} finally{reading=false;ready(hostReady);}
}
q('read-selection').addEventListener('click',()=>read('selection'));
q('read-document').addEventListener('click',()=>read('document'));
function add(parent,tag,text) {const node=document.createElement(tag);node.textContent=String(text??'');parent.append(node);return node;}
function render(data) {
  findings.replaceChildren();
  add(findings,'h2','Citation findings');
  add(findings,'p',data.corpus_note||'');
  const labels={verified:'Verified',citation_exists:'Citation only',needs_review:'Needs review',quote_mismatch:'Quote mismatch',citation_mismatch:'Citation mismatch',proposition_unsupported:'Claim unsupported',not_found:'Not in this corpus'};
  for(const [index,item] of data.findings.entries()){
    const article=document.createElement('article');findings.append(article);
    add(article,'h3',item.claim.citation.raw);add(article,'p',labels[item.status]||'Needs review').className='badge';
    add(article,'p',item.reason);
    if(item.claim.text){add(article,'strong','Brief excerpt');add(article,'blockquote',item.claim.text);}
    for(const passage of item.evidence||[]){add(article,'strong','Corpus evidence');add(article,'blockquote',passage);}
    if(item.source?.pdf_url){
      try {const u=new URL(item.source.pdf_url);if(u.protocol==='https:'){
        const a=add(article,'a','Open indexed source PDF');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';
      }} catch {}
    }
    const select=document.createElement('select');select.dataset.finding=String(index);
    select.setAttribute('aria-label','Independent review decision for '+item.claim.citation.raw);
    for(const [value,name] of [['','No decision'],['confirmed','Confirmed'],['corrected','Corrected in brief'],['unresolved','Unresolved']]){
      const option=add(select,'option',name);option.value=value;
    }
    article.append(select);
  }
  if(data.unchecked?.length){add(findings,'h3','Not checked');for(const item of data.unchecked)add(findings,'p',item);}
  q('download').hidden=false;
}
q('check').addEventListener('click',async()=>{
  const code=token.value.trim(),value=draft.value;
  if(reading||!code||!value.trim()||[...value].length>caps.chars||new TextEncoder().encode(value).length>caps.bytes){
    status.textContent='Enter a valid one-use code and text within the limits.';return;
  }
  q('check').disabled=true;draft.readOnly=true;ready(false);token.value='';status.textContent='Checking the text with your CiteNotch instance…';
  report=null;findings.replaceChildren();q('download').hidden=true;
  try {
    const response=await fetch('/word/check',{method:'POST',credentials:'omit',headers:{'Authorization':'Bearer '+code,'Content-Type':'application/octet-stream'},body:value});
    if(!response.ok)throw new Error('Check could not finish. Generate a new one-use code and try again.');
    report=await response.json();render(report);status.textContent='Check completed. Review the source evidence independently.';
  } catch(error){status.textContent=error.message;} finally{q('check').disabled=false;draft.readOnly=false;ready(hostReady);}
});
draft.addEventListener('input',()=>{report=null;findings.replaceChildren();q('download').hidden=true;});
q('download').addEventListener('click',()=>{
  if(!report)return;
  const decisions=[...findings.querySelectorAll('[data-finding]')].filter(item=>item.value).map(item=>({index:Number(item.dataset.finding),decision:item.value}));
  const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify({...report,local_review_decisions:decisions},null,2)],{type:'application/json'}));
  link.download='citenotch-word-review.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
});
if(typeof Office!=='undefined') Office.onReady(info=>{
  if(info.host===Office.HostType.Word){hostReady=true;ready(true);status.textContent='Word is ready.';}
  else status.textContent='Open this pane in Microsoft Word.';
});
'''


def pane() -> tuple[str,str]:
    def digest(value: str) -> str:
        return "'sha256-" + base64.b64encode(hashlib.sha256(value.encode()).digest()).decode() + "'"
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; img-src 'self'; connect-src 'self'; "
           "frame-ancestors https://*.officeapps.live.com https://*.office.com https://*.microsoft365.com; "
           "script-src " + digest(WORD_SCRIPT) + " https://officeapis.public.onecdn.static.microsoft/1/ "
           "https://appsforoffice.microsoft.com/lib/1/hosted/; style-src " + digest(WORD_STYLE))
    html = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>CiteNotch in Word</title><style>' + WORD_STYLE + '</style>'
            '<script src="' + OFFICE_CDN + '"></script></head><body><h1>CiteNotch</h1>'
            '<p>Check citations in Word, then review the actual evidence. Nothing is automatically corrected.</p>'
            '<div class="controls"><button id="read-selection" disabled>Read selection</button>'
            '<button id="read-document" disabled>Read document text</button></div>'
            '<label for="draft">Text to check (review before sending)</label><textarea id="draft"></textarea>'
            '<div class="sheet"><p><a href="/word/setup" target="_blank" rel="noopener noreferrer">Get a one-use code from CiteNotch</a></p>'
            '<label for="pair-code">Verification code</label><input type="password" autocomplete="off" id="pair-code">'
            '<p class="hint">Only the displayed text is sent to this CiteNotch server when you press Check. Code is single-use.</p>'
            '<button class="primary" id="check" type="button">Check displayed text</button></div>'
            '<p role="status" id="status">Waiting for Word; you can also paste text manually.</p>'
            '<section id="findings" aria-label="Citation findings" class="sheet"></section>'
            '<button id="download" type="button" hidden>Download review JSON</button>'
            '<script>' + WORD_SCRIPT + '</script></body></html>')
    return html,csp
