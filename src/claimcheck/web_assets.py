"""Inline assets for the web workspace, hashed by the server's CSP."""

from pathlib import Path

# Only these immutable public font files are served.
_FONT_DIR = Path(__file__).with_name("fonts")
FONT_FILES = {f"/fonts/{name}": (_FONT_DIR / name).read_bytes() for name in ("source-sans-3.woff2", "source-serif-4.woff2")}

# Signalwork brand kit: the pine citation mark, reused for masthead and favicon.
APP_ICON = '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48" role="img" aria-label="CiteNotch"><rect width="48" height="48" rx="10" fill="#216553"/><g transform="translate(4 4)"><g fill="none" stroke="#FFFFFF" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round"><path d="M11 8H6v24h5M29 8h5v24h-5M13 21l5 5 9-11"/></g></g></svg>'

STYLE = """
.saved-list { list-style: none; padding: 0; }
.saved-list li { border-top: 1px solid var(--line); padding: .85rem 0; overflow-wrap: anywhere; }
.saved-list p { margin: .25rem 0; }
.saved-form { padding: .85rem; background: var(--paper); border-radius: .45rem; }
.saved-form p { margin: .65rem 0; }
#save-status:empty { display: none; }
:root {
  /* Keep the paper palette when the device prefers dark mode. */
  color-scheme: only light;
  /* Shared Signalwork neutral and semantic roles, with CiteNotch’s pine accent. */
  --paper: #F6F5F1;
  --surface: #FFFFFF;
  --ink: #18211D;
  --muted: #515D56;
  --line: #DADDD6;
  --control-line: #69746D;
  --accent: #216553;
  --accent-hover: #164F41;
  --accent-ink: #164F41;
  --accent-soft: #E4F1EB;
  --on-accent: #FFFFFF;
  --verified: #1D6148;
  --verified-bg: #E4F2E9;
  --review: #754600;
  --review-bg: #FFF0D7;
  --flag: #8E302B;
  --flag-bg: #FBE9E7;
  --font-ui: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  --editorial: Georgia, "Times New Roman", serif;
  --data: ui-monospace, SFMono-Regular, Consolas, monospace;
  --control-radius: 6px;
  --panel-radius: 12px;
  --target: 44px;
  font: 16px/1.55 var(--font-ui);
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); }
a { color: var(--accent-ink); text-underline-offset: .2em; }
button, input, textarea, select { font: inherit; }
button, select, .button {
  display: inline-block; min-height: var(--target); padding: .5rem .875rem; border: 1px solid var(--control-line);
  border-radius: var(--control-radius); background: var(--surface); color: var(--ink);
}
button, select { cursor: pointer; }
button:hover, .button:hover { border-color: var(--accent); }
button:disabled { opacity: .65; cursor: wait; }
button[type=submit], form:not(#brief) > div > button, .primary {
  color: var(--on-accent); background: var(--accent); border-color: var(--accent); font-weight: 700;
}
button[type=submit]:hover, form:not(#brief) > div > button:hover { background: var(--accent-hover); }
:focus-visible { outline: 3px solid var(--accent-ink); outline-offset: 3px; }
[hidden] { display: none !important; }
.skip { position: absolute; left: 1rem; top: -5rem; z-index: 1; background: var(--surface); padding: .5rem; }
.skip:focus { top: .5rem; }
.masthead { background: var(--surface); border-bottom: 1px solid var(--line); }
.masthead-inner, main { width: min(100% - 2.5rem, 72rem); margin-inline: auto; }
.masthead-inner { min-height: 4.4rem; display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.brand { display: inline-flex; align-items: center; gap: .55rem; text-decoration: none; font-weight: 800; color: var(--ink); }
.brand-mark { display: block; flex: none; }
nav { display: flex; flex-wrap: wrap; align-items: center; gap: .55rem 1.2rem; }
.history-form { display: flex; flex-wrap: wrap; align-items: end; gap: .75rem; }
.history-form > div { flex: 1 1 15rem; min-width: 0; }
.history-form input, .history-form select { width: 100%; }
.history-form button { margin: 0; }
.history-results { overflow-wrap: anywhere; }
.history-results h3 { margin: .1rem 0 .35rem; }
.history-draft-page { margin-block: 1.5rem; border-block-start: 1px solid #cfdbd2; }
.history-draft-text { white-space: pre-wrap; overflow-wrap: anywhere; max-width: 72ch; }

.history-pagination { margin-top: 1rem; }
nav a { text-decoration: none; }
nav a:hover { text-decoration: underline; }
nav [aria-current=page] { font-weight: 800; text-decoration: underline; }
main { padding-block: clamp(1.8rem, 5vw, 4.5rem); }
h1, h2, h3, p { margin: 0 0 .8rem; }
h1, h2 { font-family: var(--editorial); font-weight: 500; line-height: 1.1; letter-spacing: -.035em; }
h1 { font-size: clamp(2.4rem, 6vw, 4.75rem); }
h2 { font-size: clamp(1.6rem, 3vw, 2.5rem); }
h3 { font-size: 1.06rem; line-height: 1.35; }
.lead { font-size: 1.11rem; max-width: 50ch; color: var(--muted); margin-bottom: 1.8rem; }
.panel, .page-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--panel-radius);
  padding: clamp(1rem, 3vw, 1.75rem);
}
.page-card { max-width: 40rem; }
.admin-page .page-card { max-width: none; }
.brief-page { padding-block-start: clamp(1.4rem, 4vw, 2.75rem); }
.brief-page h1 { font-size: clamp(2rem, 4.3vw, 3.25rem); margin-bottom: .55rem; }
.brief-page .lead { margin-bottom: 1.25rem; }
/* The intake reads like a single sheet; the review keeps its full workspace width. */
.brief-page:has(#review-view[hidden]) { max-width: 42rem; padding-top: clamp(1.8rem, 6vw, 4.75rem); }
.intake-card { border-top: 3px solid var(--accent); padding: clamp(1rem, 4vw, 2rem); }
.intake-links { margin-top: .45rem; }
.quiet-action {
  border: 1px solid transparent; background: transparent; color: var(--accent-ink);
  padding-inline: 0; text-decoration: underline; text-underline-offset: .2em; font-weight: 650;
}
.quiet-action:hover { border-color: transparent; color: var(--accent); }
.file-button {
  position: relative; display: inline-flex; align-items: center; gap: .6rem;
  min-height: 3rem; padding: .6rem .9rem; margin: 0; border: 1px solid var(--accent);
  border-radius: var(--control-radius);
}
.file-button:hover { background: var(--accent-hover); }
.file-button:focus-within { outline: 3px solid var(--accent-ink); outline-offset: 3px; }
.brief-page .file-button input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.brief-page #text { display: block; margin-top: .35rem; min-height: 11rem; }
.brief-page #count { font-variant-numeric: tabular-nums; }
#count[data-over-limit] { color: var(--flag); font-weight: 800; }
.brief-page #text-help, .brief-page #file-help { margin: .45rem 0 0; }
.sample-brief { border-top: 1px solid var(--line); margin-top: 1rem; padding-top: .45rem; }
.sample-brief summary {
  display: list-item; width: fit-content; min-height: var(--target); padding-block: .65rem;
  color: var(--accent-ink); font-weight: 750; cursor: pointer;
}
.sample-content { padding-top: .55rem; }
.sample-content h2 { font-size: 1.55rem; }
.sample-content dl { margin-block: .85rem; }
.sample-content dl > div { padding: .65rem .75rem; background: var(--paper); border-left: 2px solid var(--line); }
.sample-content dl > div + div { margin-top: .4rem; }
.sample-content dt { font-size: .82rem; font-weight: 750; }
.sample-content dd { margin: .25rem 0 0; font-family: var(--editorial); }
.sample-content del { background: var(--flag-bg); color: var(--flag); }
.sample-content ins { background: var(--verified-bg); color: var(--verified); }
.selected-file {
  display: flex; justify-content: space-between; align-items: center; gap: .6rem .9rem;
  flex-wrap: wrap; padding: .65rem .85rem; background: var(--accent-soft); border-radius: var(--control-radius);
}
.selected-file div { min-width: 0; overflow-wrap: anywhere; }
.selected-file span, .selected-file strong { display: block; }
.brief-actions { margin-top: 1rem; }
.brief-guardrails { margin: 1rem .15rem 0; }
.brief-guardrails p { margin-bottom: .45rem; }
.brief-guardrails strong { color: var(--ink); }
.hint { color: var(--muted); font-size: .92rem; }
.form-row, .report-bar, .filters { display: flex; gap: .65rem; align-items: center; flex-wrap: wrap; }
.form-row { justify-content: space-between; }
label { display: block; margin: .65rem 0 .25rem; font-weight: 700; }
.form-row label, .filters label { margin: 0; }
input:not([type=checkbox]):not([type=hidden]), textarea {
  width: 100%; padding: .7rem .8rem; border: 1px solid var(--control-line); border-radius: var(--control-radius);
  color: var(--ink); background: var(--surface);
}
textarea { min-height: 14rem; resize: vertical; }
textarea::placeholder { color: var(--muted); }
h4 { margin: .8rem 0 .3rem; }
input::file-selector-button { margin-right: .5rem; font: inherit; }
form:not(#brief) > div > button { margin-top: .9rem; margin-bottom: .65rem; }
#progress { margin: .8rem 0 0; }
#progress:empty { display: none; }
#progress[data-error], [role=alert] { color: var(--flag); background: var(--flag-bg); padding: .65rem .9rem; border-radius: .4rem; }
.workspace-notice, #baseline-control {
  border-block-start: 1px solid var(--line); padding-block: .6rem;
}
.workspace-notice { margin-bottom: .75rem; }
.workspace-notice p, .review-toolbar p { margin: 0; }
.review-toolbar { margin: .65rem 0 1rem; gap: .45rem 1rem; }
.review-toolbar > div { min-width: 0; flex: 1 1 14rem; }
.review-source { font: 600 .875rem/1.45 var(--data); overflow-wrap: anywhere; }
#review-stale { margin-top: .25rem; color: var(--review); }
#out { scroll-margin-top: 1rem; }
#out:empty, [role=status]:empty { display: none; }
#out { border-top: 3px solid var(--accent); }
.report-bar { justify-content: space-between; align-items: flex-end; gap: 1rem; margin-bottom: 1.15rem; }
.report-bar h2 { margin: .2rem 0 .45rem; }
.report-bar p { color: var(--muted); margin: 0; max-width: 58ch; }
.report-kicker {
  color: var(--accent-ink); font: 700 .75rem/1.4 var(--data);
  letter-spacing: .08em; text-transform: uppercase;
}
.metrics {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 0 0 1.15rem;
  border-block: 1px solid var(--line); background: var(--paper);
}
.metrics > div { display: flex; flex-direction: column; padding: .6rem clamp(.5rem, 2.5vw, 1rem); }
.metrics > div + div { border-inline-start: 1px solid var(--line); }
.metrics dt { font-size: .85rem; color: var(--muted); overflow-wrap: anywhere; }
.metrics dd { order: -1; margin: 0 0 .15rem; font: 1.55rem/1.25 var(--data); }
.filters { padding: .15rem 0 .8rem; }
.filters .hint { margin-inline-start: auto; }
.findings-list { border-top: 1px solid var(--line); }
.findings-list:empty { display: none; }
.finding {
  border-bottom: 1px solid var(--line);
  padding: .85rem clamp(.15rem, 1.3vw, .9rem); overflow-wrap: anywhere;
}
.finding-header { display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem .9rem; }
.finding h3 { font: 600 clamp(1.13rem, 2vw, 1.34rem)/1.3 var(--editorial); margin: 0; }
.finding-meta { display: flex; align-items: baseline; flex-wrap: wrap; gap: .25rem .65rem; }
.finding-reason { margin: .4rem 0 0; max-width: 76ch; color: var(--muted); }
.finding-evidence { margin-top: .55rem; }
.report-footnote { margin: .85rem 0 0; }
.ok { --tone: var(--verified); --tint: var(--verified-bg); }
.review { --tone: var(--review); --tint: var(--review-bg); }
.flag { --tone: var(--flag); --tint: var(--flag-bg); }
.badge {
  display: inline-block; color: var(--tone); background: var(--tint); font-weight: 700;
  font-size: .8125rem; padding: .12rem .42rem; border-radius: 3px;
}
summary { cursor: pointer; font-weight: 700; color: var(--accent-ink); }
.finding summary { min-height: var(--target); padding-block: .625rem; }
details { margin-top: .5rem; }
details > :nth-child(2) { margin-top: .5rem; }
blockquote { margin: .5rem 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.wide { overflow-x: auto; margin-bottom: 1.25rem; }
table { border-collapse: collapse; width: 100%; }
td, th { text-align: left; padding: .6rem; border-bottom: 1px solid var(--line); }
td form { display: inline-block; margin: .15rem 0; }
.link { overflow-wrap: anywhere; }
.button { width: 100%; text-align: center; text-decoration: none; font-weight: 700; }
.evidence-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
.evidence-pane {
  min-width: 0; background: var(--paper); border: 1px solid var(--line);
  border-radius: var(--panel-radius); padding: .875rem 1rem;
}
.evidence-pane h4 {
  margin: 0 0 .75rem; font: 700 .8125rem/1.45 var(--font-ui);
  letter-spacing: .045em; text-transform: uppercase;
}
.evidence-pane blockquote { font-family: var(--editorial); font-size: 1.0625rem; line-height: 1.5; }
.evidence-pane p, .evidence-pane blockquote:last-child { margin-bottom: 0; }
.evidence-pane p { color: var(--muted); }
.evidence-source { background: var(--surface); }
.evidence-source h4 { color: var(--accent-ink); }
.judgment-source { margin-bottom: .7rem; padding-bottom: .65rem; border-bottom: 1px solid var(--line); }
.judgment-source p { margin: .2rem 0 0; }
.judgment-source a { overflow-wrap: anywhere; }
.source-excerpt { margin: .7rem 0 0; }
.source-excerpt + .source-excerpt { border-top: 1px solid var(--line); padding-top: .7rem; }
.source-excerpt figcaption { margin-bottom: .25rem; }
.quote-changes { margin-bottom: .75rem; table-layout: fixed; }
.quote-changes caption { text-align: left; font-weight: 700; }
.quote-changes th { color: var(--muted); font-size: .8125rem; }
.quote-changes th, .quote-changes td { padding: .5rem; }
.quote-changes del, .quote-changes ins { padding: .1rem .2rem; text-decoration-thickness: .1em; }
.quote-changes del { color: var(--flag); background: var(--flag-bg); }
.quote-changes ins { color: var(--accent-ink); background: var(--accent-soft); }
.pdf-location { font-size: .84rem; color: var(--muted); }
.report-actions { display: flex; gap: .5rem .8rem; flex-wrap: wrap; align-items: flex-start; }
.report-options { position: relative; margin: 0; }
.report-options summary { min-height: var(--target); padding: .55rem .35rem; }
.report-options > div {
  position: absolute; z-index: 1; inset-inline-end: 0; min-width: max-content; margin-top: .1rem;
  border: 1px solid var(--control-line); border-radius: var(--control-radius); background: var(--surface);
  padding: .25rem; display: grid; gap: .2rem;
}
.report-options button { text-align: start; border-color: transparent; }
.report-options button:hover { background: var(--accent-soft); }
.source-followup { border-left: 3px solid var(--accent); padding: .5rem .75rem; margin: .8rem 0; overflow-wrap: anywhere; }
.source-followup h4 { margin: 0 0 .4rem; }
.report-actions #export-text { color: var(--on-accent); background: var(--accent); border-color: var(--accent); }
.report-actions #export-text:hover { background: var(--accent-hover); }
#baseline-control { margin: .65rem 0; }
#comparison { padding: .85rem; margin-bottom: .85rem; background: var(--paper); border-radius: .45rem; }
#comparison h3 { margin-bottom: .4rem; }
#comparison details { overflow-wrap: anywhere; }
#comparison ul { margin-bottom: .25rem; }
.review-entry { border-top: 1px solid var(--line); margin-top: 1rem; padding-top: .25rem; }
.review-entry[data-annotated] summary { color: var(--ink); }
.review-entry textarea { min-height: 5rem; }
.coverage-warning { color: var(--review); background: var(--review-bg); border-radius: .4rem; padding: .65rem .9rem; }
@media (max-width: 43rem) {
  .evidence-grid { grid-template-columns: minmax(0, 1fr); }
  .report-bar { align-items: flex-start; }
  .report-options > div { position: static; min-width: 0; }
  .filters .hint { margin-inline-start: 0; }
  .quote-changes td { min-width: 0; }
  .masthead-inner { align-items: flex-start; padding-block: .75rem; flex-direction: column; }
  nav { gap: .45rem .9rem; }
  td { min-width: 4rem; }
}
/* Stitch: CiteNotch Editorial Legal Workspace. Self-hosted OFL fonts. */
@font-face { font-family: "Source Sans 3"; src: url("/fonts/source-sans-3.woff2") format("woff2"); font-weight: 400 700; font-display: swap; }
@font-face { font-family: "Source Serif 4"; src: url("/fonts/source-serif-4.woff2") format("woff2"); font-weight: 400 700; font-display: swap; }
:root {
  --paper: #F7F5EF; --surface: #FFFFFF; --ink: #192E28; --muted: #4D5B55;
  --line: #DCD8CC; --control-line: #777D72; --accent: #214A3C;
  --accent-hover: #17382C; --accent-ink: #214A3C; --accent-soft: #EAF1EB;
  --verified: #214A3C; --verified-bg: #EAF1EB; --review: #85490D;
  --review-bg: #FFF1DF; --flag: #9E2A2B; --flag-bg: #FCECE9;
  --font-ui: "Source Sans 3", system-ui, sans-serif;
  --editorial: "Source Serif 4", Georgia, serif;
  --control-radius: 4px; --panel-radius: 6px;
}
::selection { background: #DDE9DE; color: var(--ink); }
body { accent-color: var(--accent); }
input, textarea { caret-color: var(--accent); }
.masthead-inner, main { width: min(100% - 4rem, 82rem); }
.masthead-inner { min-height: 4.1rem; justify-content: flex-start; gap: 2rem; }
.brand { font-family: var(--editorial); font-size: 1.36rem; font-weight: 600; flex: none; }
.primary-nav { flex: 1; gap: 1.5rem; }
.primary-nav > a { display: inline-flex; align-items: center; min-height: 4.1rem; border-bottom: 2px solid transparent; font-weight: 600; }
.primary-nav [aria-current=page] { border-color: var(--accent); text-decoration: none; }
.utility-nav { margin-inline-start: auto; gap: .5rem; flex: none; }
.nav-menu { position: relative; margin: 0; }
.nav-menu summary { list-style: none; min-height: var(--target); display: flex; align-items: center; gap: .65rem; padding: .45rem .7rem; border: 1px solid transparent; border-radius: var(--control-radius); white-space: nowrap; font-size: .94rem; }
.nav-menu summary::-webkit-details-marker { display: none; }
.nav-menu summary::after { content: ""; width: .4rem; height: .4rem; border: solid currentColor; border-width: 0 1.5px 1.5px 0; transform: rotate(45deg); margin-top: -.2rem; }
.nav-menu[open] summary, .nav-menu[data-current] summary { background: var(--accent-soft); border-color: var(--line); }
.nav-popover { position: absolute; z-index: 5; top: 100%; right: 0; min-width: 13rem; margin-top: .25rem; border: 1px solid var(--line); border-radius: 4px; background: var(--surface); padding: .35rem; box-shadow: 0 3px 8px #192e2810; }
.nav-popover a, .nav-popover button { display: flex; align-items: center; min-height: var(--target); width: 100%; padding: .45rem .6rem; text-align: start; font-weight: 600; border: none; background: transparent; color: var(--ink); }
.nav-popover a:hover, .nav-popover button:hover { background: var(--accent-soft); color: var(--accent-ink); }
.nav-popover [aria-current=page] { background: var(--accent-soft); text-decoration: none; }
main { padding-block: 2rem 4rem; }
h1, h2 { letter-spacing: -.025em; font-weight: 600; }
h1, .brief-page h1 { font-size: clamp(1.85rem, 3.4vw, 2.65rem); }
h2 { font-size: clamp(1.35rem, 2.3vw, 1.75rem); }
h3 { font-size: 1.125rem; }
.hint { font-size: .9rem; }
.panel, .page-card { padding: 1.5rem; }
.brief-page { padding-block-start: 1.8rem; }
.brief-page:has(#review-view[hidden]) { max-width: 66rem; padding-top: clamp(2rem, 5vw, 3.75rem); }
.brief-page .lead { max-width: 70ch; }
.intake-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(15rem, .48fr); gap: 1.5rem; align-items: start; }
.intake-card { border: 1px solid var(--line); padding: clamp(1rem, 3vw, 1.5rem); }
#file-picker { padding: 1.75rem 1rem; border: 1px dashed var(--control-line); border-radius: 4px; background: var(--paper); text-align: center; }
#file-picker h2 { font-size: 1.25rem; }
#file-picker .hint { max-width: 42ch; margin: 0 auto 1.1rem; }
.file-button { min-height: 2.75rem; }
.intake-links { border-bottom: 1px solid var(--line); margin-block: .7rem; padding-bottom: .35rem; }
.brief-guardrails { margin: 0; border-top: 1px solid var(--line); padding-top: 1.05rem; }
.brief-guardrails h2 { font-size: 1.25rem; color: var(--ink); margin-bottom: 1rem; }
.brief-guardrails p { margin-bottom: 1rem; }
#out { border: 1px solid var(--line); padding: 1.25rem; }
.report-bar h2 { margin-top: 0; font-size: 1.65rem; }
.metrics { background: var(--surface); margin-bottom: .75rem; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.metrics > div { flex-direction: row; align-items: center; gap: .8rem; padding: .8rem; }
.metrics dd { font: 600 1.2rem/1.2 var(--font-ui); margin: 0; }
.metrics > div:first-child dd { color: var(--review); }
.metrics > div:last-child dd { color: var(--verified); }
.review-workbench { display: grid; grid-template-columns: minmax(14rem, .68fr) minmax(0, 1.4fr); gap: 1.25rem; align-items: start; }
.finding-navigator { border: 1px solid var(--line); border-radius: 4px; background: var(--surface); min-width: 0; overflow: hidden; }
.finding-navigator h3 { padding: .9rem 1rem; font-weight: 650; margin: 0; border-bottom: 1px solid var(--line); }
.finding-nav-list { max-height: min(42rem, 68vh); overflow: auto; padding: .25rem; }
.finding-nav-list button { width: 100%; display: flex; flex-direction: column; align-items: flex-start; text-align: start; gap: .35rem; padding: .8rem .75rem; border: 1px solid transparent; border-bottom-color: var(--line); border-radius: 4px; overflow-wrap: anywhere; }
.finding-nav-list button:last-child { border-bottom-color: transparent; }
.finding-nav-list button:hover { background: var(--paper); }
.finding-nav-list button[aria-pressed="true"] { background: var(--accent-soft); border-color: var(--accent); }
.finding-nav-title { font-weight: 650; }
.finding-nav-state { font: 500 .8rem/1.35 var(--data); color: var(--tone, var(--muted)); }
.review-workbench .findings-list { border: 1px solid var(--line); border-radius: 4px; min-width: 0; }
.review-workbench .finding { display: none; padding: 1.25rem; border-bottom: 0; }
.review-workbench .finding[data-selected] { display: block; }
.review-workbench .finding-header { align-items: flex-start; flex-direction: column; gap: .65rem; }
.review-workbench .finding-header h3 { font-size: clamp(1.3rem, 2vw, 1.65rem); }
.review-workbench .finding-evidence { margin-top: 1rem; }
.evidence-grid { gap: .8rem; }
.evidence-pane { border-radius: 4px; padding: .9rem; }
.evidence-pane blockquote { line-height: 1.6; }
.finding-empty { padding: .8rem; color: var(--muted); }
.review-entry summary { font-weight: 700; min-height: 44px; }
.review-entry textarea { min-height: 6rem; }
.review-entry select { max-width: 100%; }
.page-card { max-width: 48rem; }
.register-page .page-card, .admin-page .page-card, .sample-page .page-card { max-width: none; }
.reading-page .page-card { max-width: 64rem; }
.auth-page { max-width: 29rem; margin-inline: auto; padding-top: clamp(2rem, 7vh, 5rem); }
.auth-page h1 { text-align: center; margin-bottom: 1.25rem; }
.auth-page .page-card { padding: 1.75rem; }
.auth-page form button { width: 100%; }
.register-page .saved-list { margin-top: 1.25rem; border-top: 1px solid var(--line); }
.register-page .saved-list li { padding: 1.15rem .65rem; border-top: 0; border-bottom: 1px solid var(--line); }
.register-identity > a { font: 600 1.2rem/1.4 var(--editorial); }
.register-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(17rem, .9fr); gap: 1rem; }
.register-identity { min-width: 0; }
.register-actions { display: flex; gap: .4rem 1rem; flex-wrap: wrap; align-items: baseline; }
.register-actions > a { display: inline-flex; align-items: center; min-height: 44px; }
.register-actions > details > summary { min-height: 44px; padding-block: .6rem; }
.register-actions > details { margin: 0; min-width: 0; }
.register-actions > details[open] { flex-basis: 100%; }
.register-search { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: .35rem .8rem; align-items: end; }
.register-search > label { grid-column: 1 / -1; }
.register-search > div { display: flex; gap: .75rem; align-items: center; }
.register-search > div > button { margin: 0; }
.privacy-notice { padding: .8rem 1rem; background: var(--paper); border: 1px solid var(--line); border-radius: 4px; }
.help-index { border-block: 1px solid var(--line); padding-block: .6rem; margin-block: 1.25rem; gap: .5rem 1.25rem; }
.help-index a { display: inline-flex; align-items: center; min-height: 44px; }
.reading-page .page-card > h2 { margin-top: 1.5rem; }
.findings-list.empty-findings { display: none; }
.register-page form:not(.history-form) { max-width: 38rem; }
.history-form { background: var(--paper); border: 1px solid var(--line); padding: 1rem; border-radius: 4px; }
.history-availability { font-size: .94rem; }
.history-draft-page { padding-block-start: .9rem; }
.history-draft-text { font-family: var(--editorial); line-height: 1.7; }
.source-review-page fieldset { min-width: 0; padding: 1rem; margin-block: 1.15rem; border: 1px solid var(--line); border-radius: 4px; }
.source-review-page legend { font-weight: 700; padding-inline: .25rem; }
.source-review-page fieldset label { display: block; margin: .65rem 0; }
.source-review-page fieldset ol { padding-inline-start: 1.5rem; }
.source-review-page fieldset li { margin-block: .65rem; }
.source-review-page fieldset li label { display: inline; margin-inline-end: .6rem; }
.source-review-page select { max-width: 100%; }
.source-review-page dd { margin-inline-start: 0; overflow-wrap: anywhere; }
.source-review-page details { margin-block: 1.2rem; }
@media (max-width: 58rem) {
  .masthead-inner, main { width: min(100% - 2rem, 82rem); }
  .masthead-inner { flex-wrap: wrap; gap: .2rem 1rem; padding-block: .45rem; }
  .primary-nav { order: 3; flex: 1 0 100%; gap: 1.1rem; }
  .primary-nav > a { min-height: 44px; }
  .utility-nav { flex-wrap: nowrap; }
  .intake-layout { grid-template-columns: minmax(0, 1fr); }
  .review-workbench { grid-template-columns: minmax(0, 1fr); gap: .8rem; }
  .finding-nav-list { max-height: 16rem; }
  .register-row, .register-search { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 43rem) {
  .masthead-inner { align-items: center; flex-direction: row; gap: .25rem .5rem; }
  .brand { font-size: 1.1rem; }
  .brand-mark { width: 25px; height: 25px; }
  .utility-nav { gap: .2rem; }
  .nav-menu summary { font-size: .84rem; gap: .35rem; padding-inline: .35rem; }
  .primary-nav { border-top: 1px solid var(--line); }
  main { padding-block-start: 1.4rem; }
  .panel, .page-card, #out { padding: .9rem; }
  .metrics > div { flex-direction: column; align-items: flex-start; gap: .25rem; padding: .6rem .4rem; }
  .metrics dt { font-size: .78rem; }
  .review-workbench .finding { padding: .85rem; }
  .review-workbench .finding-header h3 { font-size: 1.25rem; }
  .report-actions { gap: .4rem; }
  .auth-page .page-card { padding: 1.1rem; }
}
@media print {
  .finding-navigator, .masthead, .report-actions, .filters { display: none; }
  .review-workbench { display: block; }
  .review-workbench .finding:not([hidden]) { display: block; }
}

.workspace-tabs { display: flex; gap: 1.2rem; border-bottom: 1px solid var(--line); margin: .4rem 0 1.25rem; }
.workspace-tabs a { min-height: 44px; display: inline-flex; align-items: center; text-decoration: none; font-weight: 600; border-bottom: 2px solid transparent; }
.workspace-tabs [aria-current=page] { border-color: var(--accent); font-weight: 700; }
.quick-page .page-card { max-width: 72rem; }
.quick-layout { display: grid; grid-template-columns: minmax(17rem,.85fr) minmax(0,1.15fr); gap: 1.5rem; align-items: start; }
.quick-result { border-inline-start: 1px solid var(--line); padding-inline-start: 1.25rem; min-width:0; }
.quick-result .finding { padding: .8rem 0; }
.quick-result .evidence-grid { grid-template-columns: minmax(0, 1fr); }
@media (max-width: 58rem) { .quick-layout { grid-template-columns: minmax(0,1fr); } .quick-result { border-inline-start: 0; border-block-start: 1px solid var(--line); padding-inline-start:0; padding-block-start:1rem; } }
.ocr-choice { display: flex; align-items:center; gap:.6rem; min-height:44px; }
.quick-form { max-width: 50rem; margin-block: 1.2rem; }
.quick-form textarea { min-height: 6.5rem; }
.quick-form button { margin-top: .75rem; }
.quick-page .report-bar { margin-top: 1.25rem; }
.quote-hit { padding: 1rem 0; border-top: 1px solid var(--line); }
.quote-hit blockquote { font-family: var(--editorial); line-height: 1.6; }
.research-layout { display: grid; grid-template-columns: minmax(0,1.65fr) minmax(0,1fr); gap: 1.4rem; align-items: start; margin-top: 1rem; }
.research-layout > * { min-width: 0; }
.research-shortlist { border: 1px solid var(--line); padding: 1rem; background: var(--paper); border-radius: 4px; overflow-wrap: anywhere; }
.research-shortlist h2 { margin-top: 0; }
.research-shortlist .button { width: 100%; text-align: center; text-decoration: none; }
.research-passage { font-family: var(--editorial); margin: .75rem 0; padding: .7rem .9rem; background: var(--paper); border-left: 3px solid var(--accent); overflow-wrap: anywhere; }
.shortlist-action { display: inline-block; margin: .3rem 0; }
.shortlist-action button { background: var(--surface); color: var(--accent-ink); border: 1px solid var(--control-line); font-weight: 600; }
.shortlist-action button:hover { background: var(--accent-soft); }
.research-form > div:nth-child(2) { flex: 2 1 18rem; }
@media (max-width: 800px) { .research-layout { grid-template-columns: 1fr; } }
.history-pagination { margin-block: 1rem; }

#authorities-panel { border: 1px solid var(--line); padding: 1rem; margin-block: .8rem; background: var(--paper); }
#authority-provenance { overflow-wrap: anywhere; margin-bottom: .8rem; }
.authority-table { font-size: .85rem; background: var(--surface); }
.authority-table th { min-width: 8rem; }
.authority-table td { white-space: pre-wrap; vertical-align: top; overflow-wrap: anywhere; }
@media print {
  body.printing-authorities .masthead, body.printing-authorities main > :not(#review-view),
  body.printing-authorities #review-view > :not(#out), body.printing-authorities #out > :not(#authorities-panel),
  body.printing-authorities #authorities-panel button { display: none !important; }
  body.printing-authorities main, body.printing-authorities #out, body.printing-authorities #authorities-panel { width:100%; margin:0; padding:0; border:0; }
  body.printing-authorities .authority-table { font-size: 9pt; }
}

"""

SCRIPT = r"""
const form = document.getElementById('brief');
const out = document.getElementById('out');
const intake = document.getElementById('intake-view');
const title = intake.closest('main').querySelector('h1');
const review = document.getElementById('review-view');
const resume = document.getElementById('resume-review');
const resumeSummary = document.getElementById('resume-summary');
const source = document.getElementById('review-source');
const stale = document.getElementById('review-stale');
const viewReport = document.getElementById('view-report');
const editInput = document.getElementById('edit-input');
const progress = document.getElementById('progress');
const submit = document.getElementById('run');
const clear = document.getElementById('clear');
const actions = document.getElementById('brief-actions');
const text = document.getElementById('text');
const file = document.getElementById('file');
const ocrChoice = document.getElementById('use-ocr');
ocrChoice?.addEventListener('change', inputChanged);
const count = document.getElementById('count');
const modes = document.getElementById('brief-modes');
const pasteMode = document.getElementById('mode-paste');
const uploadMode = document.getElementById('mode-upload');
const pastePanel = document.getElementById('paste-panel');
const uploadPanel = document.getElementById('upload-panel');
const filePicker = document.getElementById('file-picker');
const selectedFile = document.getElementById('selected-file');
const fileName = document.getElementById('file-name');
const removeFile = document.getElementById('remove-file');
let mode = 'upload';
const limit = Number(text.dataset.maxCharacters);
let characterCount = 0;
const number = new Intl.NumberFormat();
let exportData;
let snapshot;
let proof;
let savedReview;
let pdfUrl;
let reviewDirty = false;
let baseline;
let baselineTitle;
let comparison;
let lastPendingRow;

const changeLabels = {
  persistent: 'Still flagged', added: 'New issues', missing: 'Not detected in this revision', improved: 'Now verified by CiteNotch'
};

function versionEntries(report) {
  return [
    ...report.findings.map(finding => ({
      key: JSON.stringify([finding.citation_key, finding.claim.citation.case_name.toLowerCase()]),
      wording: finding.claim.text.replace(/\s+/g, ' ').trim(),
      label: finding.claim.citation.raw,
      status: finding.status
    })),
    ...report.unchecked.map(reference => ({
      key: JSON.stringify(['unchecked', reference]),
      wording: '', label: reference, status: 'unchecked'
    }))
  ];
}

function groupUnmatched(entries, matched, identify) {
  const groups = new Map();
  entries.forEach((entry, index) => {
    if (matched.has(index)) return;
    const key = identify(entry);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(index);
  });
  return groups;
}

function compareVersions(previous, current) {
  const beforeMatched = new Set();
  const afterMatched = new Set();
  const result = {improved: [], added: [], persistent: [], missing: []};

  function record(beforeIndex, afterIndex) {
    beforeMatched.add(beforeIndex);
    afterMatched.add(afterIndex);
    const before = previous[beforeIndex];
    const after = current[afterIndex];
    if (before.status === 'verified' && after.status === 'verified') return;
    const group = before.status === 'verified' ? 'added' : after.status === 'verified' ? 'improved' : 'persistent';
    result[group].push({label: after.label, before: before.status, after: after.status, current_index: afterIndex});
  }

  // Pair identical wording first. Repeated copies of the same finding are matched in document order.
  function exact(entry) { return JSON.stringify([entry.key, entry.wording]); }
  const oldExact = groupUnmatched(previous, beforeMatched, exact);
  const newExact = groupUnmatched(current, afterMatched, exact);
  for (const [key, oldIndices] of oldExact) {
    const newIndices = newExact.get(key) || [];
    for (let i = 0; i < Math.min(oldIndices.length, newIndices.length); i++) record(oldIndices[i], newIndices[i]);
  }

  // Pair edited wording only where the same citation has one unmatched finding on each side.
  const oldKeys = groupUnmatched(previous, beforeMatched, entry => entry.key);
  const newKeys = groupUnmatched(current, afterMatched, entry => entry.key);
  for (const [key, oldIndices] of oldKeys) {
    const newIndices = newKeys.get(key);
    if (oldIndices.length === 1 && newIndices?.length === 1) record(oldIndices[0], newIndices[0]);
  }

  previous.forEach((entry, index) => {
    if (!beforeMatched.has(index) && entry.status !== 'verified') {
      result.missing.push({label: entry.label, before: entry.status, after: ''});
    }
  });
  current.forEach((entry, index) => {
    if (!afterMatched.has(index) && entry.status !== 'verified') {
      result.added.push({label: entry.label, before: '', after: entry.status, current_index: index});
    }
  });
  return result;
}

function describeChange(entry) {
  return entry.label + ' (' + (entry.before || 'not detected').replaceAll('_', ' ') +
    ' → ' + (entry.after || 'not detected').replaceAll('_', ' ') + ')';
}

function openComparisonReview(currentIndex) {
  const count = exportData.findings.length;
  const target = currentIndex < count ? 'finding' : 'unchecked';
  const index = currentIndex < count ? currentIndex : currentIndex - count;
  const review = out.querySelector('.review-entry[data-review-target="' + target +
    '"][data-review-index="' + index + '"]');
  if (!review) return;
  if (review.closest('[data-finding]').hidden) {
    const filter = out.querySelector('#report-filter');
    filter.value = 'all';
    filter.dispatchEvent(new Event('change', {bubbles: true}));
  }
  selectFinding(review.closest('[data-finding]'));
  review.open = true;
  review.querySelector('summary').focus();
}

function showComparison() {
  comparison = undefined;
  const panel = out.querySelector('#comparison');
  if (!panel) return;
  const isBaseline = baseline?.hash === exportData.doc_sha256 && baseline.corpus_sha256 === exportData.corpus_sha256;
  const pin = out.querySelector('#pin-baseline');
  pin.disabled = isBaseline;
  pin.textContent = isBaseline ? 'Current baseline' : 'Use as baseline';
  panel.replaceChildren();
  panel.hidden = !baseline || isBaseline;
  if (panel.hidden) return;

  const groups = compareVersions(baseline.entries, versionEntries(exportData));
  const previousCorpus = baseline.corpus_sha256;
  const currentCorpus = exportData.corpus_sha256;
  const corpusNotice = !previousCorpus || !currentCorpus
    ? 'One review did not record a corpus snapshot. Differences may not come from draft edits.'
    : previousCorpus !== currentCorpus
      ? 'These checks used different corpus snapshots. Differences may come from the corpus, not the draft.'
      : '';
  comparison = {
    baseline_sha256: baseline.hash, groups,
    ...(previousCorpus ? {baseline_corpus_sha256: previousCorpus} : {}),
    ...(corpusNotice ? {corpus_notice: corpusNotice} : {}),
  };
  const heading = document.createElement('h3');
  heading.textContent = 'Review changes since baseline';
  const hint = document.createElement('p');
  hint.className = 'hint';
  hint.textContent = 'Start with still flagged, new, and not detected. An item not detected may have been edited, removed, or missed; it is not a confirmed fix. Review decisions are not copied to the revised brief.';
  panel.append(heading);
  if (corpusNotice) {
    const notice = document.createElement('p');
    notice.className = 'hint';
    const label = document.createElement('strong');
    label.textContent = corpusNotice;
    notice.append(label);
    panel.append(notice);
  }
  panel.append(hint);
  for (const [group, label] of Object.entries(changeLabels)) {
    const rows = groups[group];
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = label + ' · ' + number.format(rows.length);
    if (rows.length) {
      details.open = group !== 'improved';
      const list = document.createElement('ul');
      for (const row of rows) {
        const item = document.createElement('li');
        item.textContent = describeChange(row);
        if (Number.isInteger(row.current_index)) {
          const button = document.createElement('button');
          button.type = 'button';
          button.textContent = 'Open review';
          button.setAttribute('aria-label', 'Open review: ' + row.label);
          button.addEventListener('click', () => openComparisonReview(row.current_index));
          item.append(' ', button);
        }
        list.append(item);
      }
      details.append(summary, list);
      panel.append(details);
    } else {
      const empty = document.createElement('div');
      empty.className = 'hint';
      empty.textContent = summary.textContent;
      panel.append(empty);
    }
  }
}

function pinCurrentBaseline() {
  baseline = {
    hash: exportData.doc_sha256, corpus_sha256: exportData.corpus_sha256, entries: versionEntries(exportData),
  };
  baselineTitle = savedReview?.title;
  updateBaseline();
}

function updateBaseline() {
  document.getElementById('baseline-control').hidden = !baseline;
  document.getElementById('baseline-label').textContent = baseline
    ? 'Comparison baseline: ' + (baselineTitle || baseline.hash.slice(0, 12)) + ' (this tab).' : '';
  showComparison();
}

document.getElementById('remove-baseline').addEventListener('click', () => {
  baseline = undefined;
  baselineTitle = undefined;
  updateBaseline();
  (review.hidden ? submit : editInput).focus();
});

function message(content, error = false) {
  progress.toggleAttribute('data-error', error);
  progress.textContent = content;
}

function updateText() {
  characterCount = 0;
  for (const character of text.value) characterCount++;
  count.textContent = number.format(characterCount) + ' / ' + number.format(limit);
  count.toggleAttribute('data-over-limit', characterCount > limit);
}

function warnOnExit(event) {
  event.preventDefault();
  event.returnValue = true;
}

function setReviewDirty(dirty) {
  reviewDirty = dirty;
  if (dirty) window.addEventListener('beforeunload', warnOnExit);
  else window.removeEventListener('beforeunload', warnOnExit);
}

function confirmDiscard() {
  return !reviewDirty || window.confirm('Replace this report and discard its unsaved review decisions and notes?');
}

function showReview() {
  if (!exportData) return;
  updateReviewProgress();
  ensureAuthoritiesUI();
  intake.hidden = true;
  review.hidden = false;
  title.textContent = 'Review a brief';
  document.title = 'Review a brief | CiteNotch';
  title.setAttribute('tabindex', '-1');
  title.focus({preventScroll: true});
  window.scrollTo(0, 0);
}

function showIntake() {
  intake.hidden = false;
  review.hidden = true;
  title.textContent = 'Check citations in a brief';
  document.title = 'Check a brief | CiteNotch';
  (mode === 'paste' ? text : file.files.length ? removeFile : file).focus();
}

editInput.addEventListener('click', showIntake);
viewReport.addEventListener('click', showReview);

function clearReport() {
  setReviewDirty(false);
  out.replaceChildren();
  lastPendingRow = undefined;
  exportData = undefined;
  snapshot = undefined;
  proof = undefined;
  savedReview = undefined;
  comparison = undefined;
  resume.hidden = true;
  review.hidden = true;
  stale.hidden = true;
  if (pdfUrl) {
    URL.revokeObjectURL(pdfUrl);
    pdfUrl = undefined;
  }
  message('');
}

function inputChanged() {
  if (progress.hasAttribute('data-error')) message('');
  if (exportData) {
    stale.hidden = false;
    resumeSummary.textContent = 'The previous report is still available. It does not include your edits.';
  }
}

function selectMode(next) {
  mode = next;
  const uploads = mode === 'upload';
  pasteMode.hidden = !uploads;
  uploadMode.hidden = uploads;
  pastePanel.hidden = uploads;
  uploadPanel.hidden = !uploads;
  updateActions();
  if (progress.hasAttribute('data-error')) message('');
}

function updateActions() {
  actions.hidden = !(mode === 'upload' ? file.files.length : text.value.trim());
}

function updateFile() {
  const selected = file.files[0];
  const pickerHadFocus = document.activeElement === file;
  fileName.textContent = selected?.name || '';
  filePicker.hidden = Boolean(selected);
  selectedFile.hidden = !selected;
  updateActions();
  if (selected && pickerHadFocus) removeFile.focus();
}

pasteMode.addEventListener('click', () => {
  selectMode('paste');
  text.focus();
});
uploadMode.addEventListener('click', () => {
  selectMode('upload');
  (file.files.length ? removeFile : file).focus();
});
removeFile.addEventListener('click', () => {
  file.value = '';
  updateFile();
  inputChanged();
  file.focus();
});

text.addEventListener('input', () => {
  updateText();
  if (text.value) file.value = '';
  updateFile();
  inputChanged();
});
file.addEventListener('change', () => {
  if (file.files.length) text.value = '';
  updateText();
  updateFile();
  inputChanged();
});
form.addEventListener('reset', event => {
  if (!confirmDiscard()) {
    event.preventDefault();
    return;
  }
  clearReport();
  requestAnimationFrame(() => {
    selectMode('upload');
    updateText();
    updateFile();
    file.focus();
  });
});

function reviewPending(category, decision) {
  return decision === 'unresolved' || (category !== 'ok' && !['confirmed', 'corrected'].includes(decision));
}


function syncFindingNavigator(rows) {
  const list = out.querySelector('.findings-list');
  if (!list || !rows.length) return;
  let workbench = list.closest('.review-workbench');
  if (!workbench) {
    workbench = document.createElement('div');
    workbench.className = 'review-workbench';
    const nav = document.createElement('aside');
    nav.className = 'finding-navigator';
    nav.setAttribute('aria-label', 'Citations in the current filter');
    const heading = document.createElement('h3');
    heading.textContent = 'Citations';
    const buttons = document.createElement('div');
    buttons.className = 'finding-nav-list';
    nav.append(heading, buttons);
    list.before(workbench);
    workbench.append(nav, list);
  }
  const visible = rows.filter(row => !row.hidden);
  const current = visible.find(row => row.hasAttribute('data-selected')) || visible[0];
  const buttons = workbench.querySelector('.finding-nav-list');
  // Keep buttons and focus stable when only the selected citation changes.
  if (buttons.children.length !== visible.length ||
      visible.some((row, index) => buttons.children[index]?.getAttribute('aria-controls') !== row.id)) {
    buttons.replaceChildren();
    for (const row of visible) {
      if (!row.id) row.id = 'result-' + row.querySelector('h3').id;
      const button = document.createElement('button');
      button.type = 'button';
      button.setAttribute('aria-controls', row.id);
      const title = document.createElement('span');
      title.className = 'finding-nav-title';
      title.textContent = row.querySelector('h3').textContent;
      const state = document.createElement('span');
      state.className = 'finding-nav-state ' + (row.dataset.finding === 'unchecked' ? 'review' : row.dataset.finding);
      state.textContent = row.querySelector('.badge').textContent;
      button.append(title, state);
      button.addEventListener('click', () => {
        selectFinding(row);
        if (window.matchMedia('(max-width: 58rem)').matches) {
          const heading = row.querySelector('h3');
          heading.setAttribute('tabindex', '-1');
          heading.focus();
        }
      });
      buttons.append(button);
    }
  }
  if (!visible.length) {
    const empty = document.createElement('p');
    empty.className = 'finding-empty';
    empty.textContent = 'No citations in the current filter.';
    buttons.replaceChildren(empty);
  }
  list.classList.toggle('empty-findings', !visible.length);
  selectFinding(current);
}

function selectFinding(row) {
  for (const item of out.querySelectorAll('[data-finding]')) {
    item.toggleAttribute('data-selected', item === row);
  }
  for (const button of out.querySelectorAll('.finding-nav-list button')) {
    button.setAttribute('aria-pressed', String(row?.id === button.getAttribute('aria-controls')));
  }
  if (row) {
    const evidence = row.querySelector('.finding-evidence');
    if (evidence) evidence.open = true;
  }
}

function updateReviewProgress(changedRow) {
  const filter = out.querySelector('#report-filter');
  if (!filter) return;
  let visible = 0, pending = 0;
  const rows = out.querySelectorAll('[data-finding]');
  for (const row of rows) {
    const category = row.dataset.finding;
    const isPending = reviewPending(category, row.querySelector('[data-decision]').value);
    pending += Number(isPending);
    row.hidden = filter.value === 'remaining' ? !isPending
      : filter.value === 'attention' ? category === 'ok' : filter.value !== 'all' && category !== filter.value;
    visible += Number(!row.hidden);
  }
  const next = out.querySelector('#next-pending');
  if (next) {
    next.hidden = false;
    next.disabled = pending === 0;
  }
  const progress = out.querySelector('#review-progress');
  const pendingText = number.format(pending) + (pending === 1 ? ' item left' : ' items left') +
    ' for human review. Decisions do not change automated findings.';
  if (progress.textContent !== pendingText) progress.textContent = pendingText;
  const status = out.querySelector('#filter-status');
  const shownText = visible ? number.format(visible) + ' of ' + number.format(rows.length) + ' shown'
    : filter.value === 'remaining' ? 'No items left in this review queue. Check any coverage warnings separately.'
      : 'No results match this filter.';
  if (status.textContent !== shownText) status.textContent = shownText;
  syncFindingNavigator([...rows]);
  if (changedRow?.hidden) filter.focus();
}

out.addEventListener('change', event => {
  if (event.target.id === 'report-filter') updateReviewProgress();
});

out.addEventListener('click', event => {
  if (event.target.id !== 'next-pending') return;
  const rows = [...out.querySelectorAll('[data-finding]')];
  const last = rows.indexOf(lastPendingRow);
  const ordered = [...rows.slice(last + 1), ...rows.slice(0, last + 1)];
  const row = ordered.find(item => reviewPending(item.dataset.finding, item.querySelector('[data-decision]').value));
  if (!row) return;
  lastPendingRow = row;
  const filter = out.querySelector('#report-filter');
  if (filter.value !== 'remaining') {
    filter.value = 'remaining';
    updateReviewProgress();
  }
  selectFinding(row);
  const entry = row.querySelector('.review-entry');
  entry.open = true;
  entry.querySelector('summary').focus();
});


function reviewEdited(event, restoring = false) {
  const entry = event.target.closest('.review-entry');
  if (!entry) return;
  const decision = entry.querySelector('[data-decision]').value;
  const note = entry.querySelector('[data-review-note]').value.trim();
  entry.toggleAttribute('data-annotated', Boolean(decision || note));
  const label = entry.querySelector('[data-decision]').selectedOptions[0].textContent;
  entry.querySelector('summary').textContent = decision ? 'Review: ' + label
    : note ? 'Review: Note added' : 'Record review';
  if (!restoring) {
    setReviewDirty(true);
    if (event.target.matches('[data-decision]')) {
      updateReviewProgress(entry.closest('[data-finding]'));
      const panel=out.querySelector('#authorities-panel');
      if (panel && !panel.hidden) panel.hidden=true;
    }
  }
}

out.addEventListener('input', reviewEdited);
out.addEventListener('change', reviewEdited);

function reviewedReport() {
  const reviews = Array.from(out.querySelectorAll('.review-entry[data-annotated]'), entry => ({
    target: entry.dataset.reviewTarget,
    index: Number(entry.dataset.reviewIndex),
    decision: entry.querySelector('[data-decision]').value,
    note: entry.querySelector('[data-review-note]').value.trim()
  }));
  return {...exportData, reviews, ...(comparison ? {comparison} : {})};
}

// The table is derived solely from the current report and its independent review notes.
function authorityRows(report) {
  const records = new Map();
  const decisions = new Map(report.reviews.map(review => [review.target + '-' + review.index, review.decision]));
  const labels = {verified:'Verified',citation_exists:'Citation only',needs_review:'Needs review',
    proposition_unsupported:'Claim unsupported',quote_mismatch:'Quote mismatch',citation_mismatch:'Citation mismatch',
    not_found:'Not in this corpus',unchecked:'Not checked'};
  function add(key, citation, item, index, target) {
    if (!records.has(key)) records.set(key, {citations:new Set(),locations:new Set(),statuses:new Map(),reviews:new Map(),sources:new Set(),count:0});
    const row = records.get(key); row.count++; row.citations.add(citation);
    const pages = target === 'finding' ? item.pdf_pages : report.pdf?.unchecked_pages?.[index];
    if (pages?.length && pages.every(Number.isInteger)) {
      const unique=[...new Set(pages)];
      row.locations.add('PDF ' + (unique.length === 1 ? 'page '+unique[0] : 'pages '+unique.join(target === 'finding' ? '–' : ', ')));
    }
    else if (target === 'finding' && Number.isInteger(item.claim.citation.start)) row.locations.add('Text offset ' + item.claim.citation.start);
    else row.locations.add('Location not recorded');
    const status = labels[target === 'finding' ? item.status : 'unchecked'] || 'Needs review';
    const decision = decisions.get(target + '-' + index);
    const review = ({confirmed:'Confirmed',corrected:'Corrected in brief',unresolved:'Unresolved'})[decision] || 'No decision';
    row.statuses.set(status,(row.statuses.get(status)||0)+1);
    row.reviews.set(review,(row.reviews.get(review)||0)+1);
    if (target === 'finding' && item.source?.pdf_url) {
      try {
        const url = new URL(item.source.pdf_url);
        if (url.protocol === 'https:') row.sources.add(url.href);
      } catch {}
    }
  }
  report.findings.forEach((item,index) => {
    const citation = item.claim.citation;
    // Preserve different claimed case names even when a reporter number collides.
    const key = JSON.stringify([item.citation_key || citation.raw, citation.case_name || '']);
    add(key,citation.raw,item,index,'finding');
  });
  report.unchecked.forEach((citation,index) => add('unchecked:'+citation,citation,{},index,'unchecked'));
  const counts = map => [...map].map(([name,count]) => name + ' (' + count + ')').join('; ');
  return [...records.values()].map(row => [
    [...row.citations].join('\n'),String(row.count),[...row.locations].join('; '),counts(row.statuses),counts(row.reviews),
    [...row.sources].join('\n') || 'No direct source PDF link'
  ]);
}
const authorityHeaders = ['Citation / reference','Detected entries','Locations','Automated findings','Reviewer decisions','Indexed source PDFs'];

function ensureAuthoritiesUI() {
  // Older saved review snapshots keep their original HTML. Upgrade just the
  // new local export controls when reopened; never change the saved evidence.
  if (out.querySelector('#authorities-panel')) return;
  const menu = out.querySelector('.report-options > div');
  if (!menu) return;
  function button(id, text) {
    const element = document.createElement('button'); element.type = 'button';
    element.id = id; element.textContent = text; return element;
  }
  menu.append(button('open-authorities','Table of authorities'));
  const panel = document.createElement('section');
  panel.id='authorities-panel'; panel.hidden=true;
  panel.setAttribute('aria-label','Table of authorities');
  const header=document.createElement('div'); header.className='form-row';
  const heading=document.createElement('h3'); heading.textContent='Table of authorities';
  header.append(heading,button('close-authorities','Close table'));
  const hint=document.createElement('p');hint.className='hint';
  hint.textContent='All detected references in this review, including unchecked items. Not filing clearance or a legal-status determination.';
  const table=document.createElement('div'); table.id='authorities-table';table.className='wide';
  const actions=document.createElement('div');actions.className='report-actions';
  actions.append(button('authorities-print','Print / Save PDF'),button('authorities-docx','Download DOCX'));
  panel.append(header,hint,table,actions);
  const comparison = out.querySelector('#comparison');
  if (comparison) comparison.after(panel); else out.prepend(panel);
}

function openAuthorities() {
  const panel = out.querySelector('#authorities-panel');
  const report = reviewedReport();
  let provenance=panel.querySelector('#authority-provenance');
  if (!provenance) {
    provenance=document.createElement('div');provenance.id='authority-provenance';
    panel.querySelector('#authorities-table').before(provenance);
  }
  provenance.replaceChildren();
  for (const line of [report.corpus_note, 'Document SHA-256: '+report.doc_sha256,
                       'Corpus snapshot: '+(report.corpus_sha256||'Not recorded'), ...(report.coverage_warnings||[])]) {
    if (!line) continue;
    const p=document.createElement('p');p.className='hint';p.textContent=line;provenance.append(p);
  }
  const table = document.createElement('table');
  table.className = 'authority-table';
  const head = table.createTHead().insertRow();
  for (const label of authorityHeaders) {
    const th = document.createElement('th'); th.scope='col'; th.textContent=label; head.append(th);
  }
  const tbody=table.createTBody();
  for (const row of authorityRows(report)) {
    const tr=tbody.insertRow();
    for (let index=0;index<row.length;index++) {
      const td=tr.insertCell();
      if (index === 5 && row[index].startsWith('https://')) {
        for (const url of row[index].split('\n')) {
          const a=document.createElement('a');a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.textContent='Open indexed PDF';td.append(a,document.createElement('br'));
        }
      } else td.textContent=row[index];
    }
  }
  if (!tbody.rows.length) {
    const td=tbody.insertRow().insertCell();td.colSpan=authorityHeaders.length;td.textContent='No supported or unchecked references were detected.';
  }
  panel.querySelector('#authorities-table').replaceChildren(table);
  panel.hidden=false;
  panel.querySelector('h3').setAttribute('tabindex','-1');
  panel.querySelector('h3').focus();
}

// A minimal uncompressed Office Open XML archive. No macros, external
// relationships, network request or new library; all cells are escaped text.
function authorityDocx(report) {
  const encoder = new TextEncoder();
  const xml = value => String(value).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\uFFFE\uFFFF]/g,'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
  const paragraph = value => '<w:p><w:r><w:t xml:space="preserve">'+xml(value)+'</w:t></w:r></w:p>';
  const row = cells => '<w:tr>'+cells.map(cell=>'<w:tc>'+String(cell).split('\n').map(paragraph).join('')+'</w:tc>').join('')+'</w:tr>';
  const body = paragraph('CiteNotch — Table of authorities')+paragraph('Detected entries only; automated findings and reviewer decisions are independent. Not filing clearance or a legal-status determination.')
    +paragraph('Corpus snapshot: '+(report.corpus_sha256||'Not recorded'))+paragraph('Document SHA-256: '+report.doc_sha256)
    +paragraph(report.corpus_note||'')+(report.coverage_warnings||[]).map(paragraph).join('')
    +'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders><w:top w:val="single" w:sz="4"/><w:left w:val="single" w:sz="4"/><w:bottom w:val="single" w:sz="4"/><w:right w:val="single" w:sz="4"/><w:insideH w:val="single" w:sz="4"/><w:insideV w:val="single" w:sz="4"/></w:tblBorders></w:tblPr><w:tblGrid>'+[2600,1000,2100,2200,2200,3600].map(w=>'<w:gridCol w:w="'+w+'"/>').join('')+'</w:tblGrid>'+row(authorityHeaders)+authorityRows(report).map(row).join('')+'</w:tbl>';
  const files = {
    '[Content_Types].xml':'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
    '_rels/.rels':'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
    'word/document.xml':'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/></w:sectPr></w:body></w:document>'
  };
  function crc32(bytes) {
    let crc=0xffffffff;
    for(const byte of bytes) {crc^=byte;for(let i=0;i<8;i++) crc=(crc>>>1)^(0xedb88320 & -(crc&1));}
    return (crc^0xffffffff)>>>0;
  }
  let offset=0,centralSize=0;const locals=[],central=[];
  for(const [name,value] of Object.entries(files)) {
    const n=encoder.encode(name),data=encoder.encode(value),crc=crc32(data);
    const h=new Uint8Array(30),d=new DataView(h.buffer);
    d.setUint32(0,0x04034b50,true);d.setUint16(4,20,true);d.setUint16(12,33,true);d.setUint32(14,crc,true);
    d.setUint32(18,data.length,true);d.setUint32(22,data.length,true);d.setUint16(26,n.length,true);
    const c=new Uint8Array(46),v=new DataView(c.buffer);
    v.setUint32(0,0x02014b50,true);v.setUint16(4,20,true);v.setUint16(6,20,true);
    v.setUint16(14,33,true);v.setUint32(16,crc,true);v.setUint32(20,data.length,true);v.setUint32(24,data.length,true);
    v.setUint16(28,n.length,true);v.setUint32(42,offset,true);
    locals.push(h,n,data);central.push(c,n);offset+=h.length+n.length+data.length;centralSize+=c.length+n.length;
  }
  const end=new Uint8Array(22),e=new DataView(end.buffer);
  e.setUint32(0,0x06054b50,true);e.setUint16(8,Object.keys(files).length,true);e.setUint16(10,Object.keys(files).length,true);
  e.setUint32(12,centralSize,true);e.setUint32(16,offset,true);
  return new Blob([...locals,...central,end],{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});
}

function readableReport(report) {
  const decisions = {confirmed: 'Confirmed', corrected: 'Corrected in brief', unresolved: 'Unresolved'};
  const entries = new Map(report.reviews.map(review => [review.target + '-' + review.index, review]));
  const lines = [
    'CiteNotch review', 'Document SHA-256: ' + report.doc_sha256,
    'Automated report status: ' + report.worst.replaceAll('_', ' '), report.corpus_note,
    ...(report.corpus_sha256 ? ['Corpus snapshot SHA-256: ' + report.corpus_sha256] : []),
    ...(report.coverage_warnings || [])
  ];
  const uncheckedLabels = {
    short_form: 'Short-form references',
    unsupported_format: 'Unsupported citation formats',
    case_name_only: 'Case names without a supported full citation'
  };
  if (report.unchecked_reasons) {
    lines.push('', 'Why references were not checked (distinct detected references)');
    for (const [kind, label] of Object.entries(uncheckedLabels)) {
      if (report.unchecked_reasons[kind]) lines.push(report.unchecked_reasons[kind] + ': ' + label);
    }
  }
  function addReview(target, index) {
    const review = entries.get(target + '-' + index);
    lines.push('Reviewer decision: ' + (decisions[review?.decision] || 'No decision'));
    if (review?.note) lines.push('Reviewer note: ' + review.note);
  }
  report.findings.forEach((finding, index) => {
    lines.push('', finding.claim.citation.raw);
    if (finding.pdf_pages) {
      const [first, last] = finding.pdf_pages;
      lines.push(first === last ? 'PDF page ' + first : 'PDF pages ' + first + '–' + last);
    }
    lines.push('Automated finding: ' + finding.status.replaceAll('_', ' '), finding.reason);
    if (finding.source) {
      const src = finding.source;
      lines.push('Corpus record: ' + [src.name, src.court, src.decision_date || src.year, src.edition].filter(Boolean).join(' · '));
      if (src.citations.length) lines.push('Source citations: ' + src.citations.join(' · '));
      if (src.parallel_citation) lines.push('Matched via parallel citation: ' + src.parallel_citation +
        '. This mapping connects editions; it does not verify the cited edition or its page numbers.');
      else if (src.indexed_citation) lines.push('Direct match in this index: ' + src.indexed_citation);
      if (src.pdf_url) lines.push('Archived judgment PDF: ' + src.pdf_url);
    }
    if (finding.source_followup) {
      const followup = finding.source_followup;
      lines.push('Historical source follow-up (metadata only): ' + followup.message);
      for (const row of followup.matches || []) {
        lines.push([row.neutral, row.scr, row.court, row.decision_date].join(' · '),
          'SCI register page ' + row.register_page + ', row ' + row.register_ordinal + ': ' + row.register_url);
        if (row.official_pdf_url) lines.push('Official judgment PDF: ' + row.official_pdf_url);
      }
      if (followup.matching > followup.matches.length) lines.push('More catalog matches available; search the full number.');
    }
    for (const candidate of finding.citation_candidates || []) {
      lines.push('Possible corpus match: ' + candidate.name + ' — ' + candidate.citation_keys.join(', '));
    }
    addReview('finding', index);
  });
  report.unchecked.forEach((reference, index) => {
    lines.push('', reference, 'Automated finding: unchecked reference');
    const pages = report.pdf?.unchecked_pages?.[index];
    if (pages?.length) lines.push('PDF ' + (pages.length === 1 ? 'page ' : 'pages ') + pages.join(', '));
    addReview('unchecked', index);
  });
  if (report.comparison) {
    lines.push('', 'Compared with baseline ' + report.comparison.baseline_sha256);
    if (report.comparison.baseline_corpus_sha256) {
      lines.push('Baseline corpus snapshot SHA-256: ' + report.comparison.baseline_corpus_sha256);
    }
    if (report.comparison.corpus_notice) lines.push(report.comparison.corpus_notice);
    for (const [group, label] of Object.entries(changeLabels)) {
      const entries = report.comparison.groups[group];
      lines.push(label + ': ' + entries.length, ...entries.map(describeChange));
    }
  }
  return lines.join('\n') + '\n';
}


function reviewerHandoff(report) {
  const reviews = new Map(report.reviews.map(review => [review.target + '-' + review.index, review.decision]));
  const statusLabels = {
    verified: 'Verified by CiteNotch', citation_exists: 'Citation only', not_found: 'Not in this corpus',
    citation_mismatch: 'Citation mismatch', quote_mismatch: 'Quote mismatch',
    proposition_unsupported: 'Claim unsupported', needs_review: 'Needs manual review',
    unchecked: 'Not checked'
  };
  const lines = [
    'CiteNotch reviewer handoff',
    'Work list only. This is not filing clearance or legal advice.',
    'Citation and reference identifiers may be confidential. Review before sharing.',
    'Use with the same revision. Brief passages and reviewer notes are not included.',
    ''
  ];
  function label(value) {
    return String(value || 'Reference').replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]+/g, ' ')
      .replace(/\s+/g, ' ').trim().slice(0, 240);
  }
  const outstanding = [];
  function addRow(target, index, identifier, status, pages) {
    const decision = reviews.get(target + '-' + index);
    if (decision === 'confirmed' || decision === 'corrected' || (status === 'verified' && decision !== 'unresolved')) return;
    const [first, last] = pages || [];
    const uncheckedPages = target === 'unchecked' ? (report.pdf?.unchecked_pages?.[index] || []).filter(Number.isInteger) : [];
    const page = uncheckedPages.length
      ? ' · PDF ' + (uncheckedPages.length === 1 ? 'page ' : 'pages ') + uncheckedPages.join(', ')
      : Number.isInteger(first) && Number.isInteger(last)
      ? ' · PDF ' + (first === last ? 'page ' + first : 'pages ' + first + '–' + last) : '';
    outstanding.push('- ' + (target === 'finding' ? 'Finding ' : 'Unchecked reference ') + (index + 1) +
      ': ' + label(identifier) + page + ' · ' + (statusLabels[status] || 'Check manually') +
      ' · ' + (decision === 'unresolved' ? 'Marked unresolved' : 'No decision'));
  }
  report.findings.forEach((item, index) => addRow('finding', index, item.claim.citation.raw, item.status, item.pdf_pages));
  report.unchecked.forEach((item, index) => addRow('unchecked', index, item, 'unchecked'));
  lines.push('Outstanding items (' + outstanding.length + ')', ...(outstanding.length ? outstanding :
    ['No outstanding entries in the current results. This does not rule out missing citations.']));
  const missing = report.comparison?.groups?.missing || [];
  if (missing.length) {
    lines.push('', 'Not detected in this revision (' + missing.length + ')',
      'Check the revised brief. These items may have been edited, removed, or missed; they are not confirmed fixes.',
      ...missing.map(row => '- ' + label(row.label) + ' · Previously: ' + (statusLabels[row.before] || 'Check manually')));
  }
  const unreadable = (report.pdf?.unreadable_pages || []).filter(Number.isInteger);
  const warnings = report.coverage_warnings?.length || 0;
  if (unreadable.length || warnings) {
    lines.push('', 'Coverage to check separately');
    if (unreadable.length) lines.push('- No text extracted on PDF pages: ' + unreadable.join(', ') + '.');
    if (warnings) lines.push('- See the full report for ' + warnings + ' coverage notice' + (warnings === 1 ? '' : 's') + '.');
  }
  return lines.join('\n') + '\n';
}

function updateSaveButton() {
  out.querySelector('#open-save').textContent = savedReview ? 'Update saved review' : 'Save review';
}

async function reopenReview(id) {
  const fields = [submit, clear, text, file, pasteMode, uploadMode, removeFile, viewReport];
  for (const field of fields) field.disabled = true;
  out.setAttribute('aria-busy', 'true');
  message('Opening saved review…');
  try {
    const response = await fetch('/saved-reviews/' + id + '/data');
    if (!response.ok) throw new Error();
    const result = await response.json();
    exportData = result.report;
    savedReview = {id: result.id, title: result.title, version: result.version};
    out.innerHTML = result.html;
    for (const review of result.reviews) {
      const entry = out.querySelector(
        '.review-entry[data-review-target="' + review.target + '"][data-review-index="' + review.index + '"]'
      );
      if (!entry) continue;
      const field = entry.querySelector('[data-decision]');
      field.value = review.decision;
      entry.querySelector('[data-review-note]').value = review.note;
      reviewEdited({target: field}, true);
    }
    setReviewDirty(false);
    baseline = result.baseline || undefined;
    baselineTitle = undefined;
    updateBaseline();
    updateSaveButton();
    out.querySelector('#save-status').textContent = 'Opened ' + result.title + '.';
    source.textContent = result.title;
    resume.hidden = false;
    resumeSummary.textContent = 'Your saved review is ready.';
    message('');
    if (window.location.hash === '#compare') {
      pinCurrentBaseline();
      resumeSummary.textContent = 'Your baseline report is ready. Add a revised brief to compare.';
      showIntake();
      queueMicrotask(() => file.focus());
      return;
    }
    showReview();
    if (window.location.hash === '#pending') {
      const filter = out.querySelector('#report-filter');
      if (filter) {
        filter.value = 'remaining';
        updateReviewProgress();
        const entry = out.querySelector('[data-finding]:not([hidden]) .review-entry');
        if (entry) {
          lastPendingRow = entry.closest('[data-finding]');
          selectFinding(lastPendingRow);
          entry.open = true;
          entry.querySelector('summary').focus();
        } else {
          filter.focus();
        }
      }
    }
  } catch {
    message('Could not open the saved review. Return to Saved reviews and try again.', true);
  } finally {
    out.removeAttribute('aria-busy');
    for (const field of fields) field.disabled = false;
  }
}

out.addEventListener('submit', async event => {
  if (event.target.id !== 'save-review') return;
  event.preventDefault();
  const saveForm = event.target;
  const status = out.querySelector('#save-status');
  const button = saveForm.querySelector('[type=submit]');
  const titleField = saveForm.querySelector('#saved-title');
  const {reviews} = reviewedReport();
  const payload = {
    title: titleField.value.trim(), reviews, baseline,
    ...(savedReview ? {id: savedReview.id, version: savedReview.version} : {snapshot, proof})
  };
  button.disabled = true;
  titleField.disabled = true;
  status.textContent = 'Saving review…';
  try {
    const response = await fetch('/saved-reviews', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
    });
    if (!response.ok) {
      status.textContent = await response.text();
      return;
    }
    const result = await response.json();
    if (!out.contains(saveForm)) return;
    savedReview = result;
    updateSaveButton();
    saveForm.hidden = true;
    status.textContent = 'Saved ' + result.title + '.';
    if (JSON.stringify(reviewedReport().reviews) === JSON.stringify(reviews) && payload.baseline === baseline) {
      setReviewDirty(false);
    }
    out.querySelector('#open-save').focus();
  } catch {
    status.textContent = 'Could not save the review. Please try again.';
  } finally {
    button.disabled = false;
    titleField.disabled = false;
  }
});

out.addEventListener('click', event => {
  if (event.target.id === 'open-save') {
    const saveForm = out.querySelector('#save-review');
    const titleField = saveForm.querySelector('#saved-title');
    saveForm.hidden = false;
    titleField.value = savedReview?.title || '';
    titleField.focus();
    return;
  }
  if (event.target.id === 'cancel-save') {
    out.querySelector('#save-review').hidden = true;
    out.querySelector('#open-save').focus();
    return;
  }
  if (event.target.id === 'pin-baseline' && exportData) {
    pinCurrentBaseline();
    event.target.closest('.report-options').open = false;
    document.getElementById('remove-baseline').focus();
    return;
  }
  if (event.target.id === 'open-authorities' && exportData) {
    event.target.closest('.report-options').open = false;
    openAuthorities(); return;
  }
  if (event.target.id === 'close-authorities') {
    out.querySelector('#authorities-panel').hidden=true;
    out.querySelector('.report-options summary').focus(); return;
  }
  if (event.target.id === 'authorities-print' && exportData) {
    openAuthorities();
    document.body.classList.add('printing-authorities');
    try { window.print(); } finally { document.body.classList.remove('printing-authorities'); }
    return;
  }
  if (event.target.id === 'authorities-docx' && exportData) {
    const url=URL.createObjectURL(authorityDocx(reviewedReport()));
    const a=document.createElement('a');a.href=url;a.download='citenotch-authorities.docx';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000); return;
  }
  const handoff = event.target.id === 'export-handoff';
  const format = {'export': 'json', 'export-text': 'txt', 'export-handoff': 'txt'}[event.target.id];
  if (!format || !exportData) return;
  const menu = event.target.closest('.report-options');
  if (menu) {
    menu.open = false;
    menu.querySelector('summary').focus();
  }
  const report = reviewedReport();
  const body = format === 'json' ? JSON.stringify(report, null, 2) + '\n' : handoff ? reviewerHandoff(report) : readableReport(report);
  const type = format === 'json' ? 'application/json' : 'text/plain;charset=utf-8';
  const url = URL.createObjectURL(new Blob([body], {type}));
  const link = document.createElement('a');
  link.href = url;
  link.download = handoff ? 'citenotch-reviewer-handoff.txt' : 'citenotch-' + report.doc_sha256.slice(0, 12) + '.' + format;
  link.click();
  if (!handoff) setReviewDirty(false);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const selected = mode === 'upload' ? file.files[0] : undefined;
  if (mode === 'upload' ? !selected : !text.value.trim()) {
    message(mode === 'upload' ? 'Choose a file to check.' : 'Paste the brief text to check.', true);
    (mode === 'upload' ? file : text).focus();
    return;
  }
  updateText();
  if (!selected && characterCount > limit) {
    message('Shorten the brief to ' + number.format(limit) + ' characters or fewer.', true);
    text.focus();
    return;
  }
  if (selected && selected.size > Number(file.dataset.maxBytes)) {
    message('Choose a file no larger than ' + number.format(Number(file.dataset.maxBytes) / 1_000_000) + ' MB.', true);
    removeFile.focus();
    return;
  }
  if (!confirmDiscard()) return;
  const controls = [submit, clear, text, file, pasteMode, uploadMode, removeFile, viewReport];
  for (const field of controls) field.disabled = true;
  out.setAttribute('aria-busy', 'true');
  const useOCR = Boolean(selected && ocrChoice?.checked && selected.name.toLowerCase().endsWith('.pdf'));
  message(useOCR ? 'Extracting PDF text and attempting local OCR before checking citations…' : 'Checking citations, quotations, and claims…');
  try {
    const response = await fetch('/check', {
      method: 'POST', body: selected || text.value,
      headers: {'Content-Type': 'application/octet-stream', 'Accept': 'application/json', ...(useOCR ? {'X-CiteNotch-OCR':'1'} : {})}
    });
    if (response.status === 401) {
      message('Your session expired. Sign in again in a new tab, then retry here.', true);
      document.getElementById('renew').hidden = false;
      return;
    }
    document.getElementById('renew').hidden = true;
    if (!response.ok) {
      message(await response.text(), true);
      return;
    }
    const checkedSnapshot = await response.text();
    const result = JSON.parse(checkedSnapshot);
    clearReport();
    snapshot = checkedSnapshot;
    proof = response.headers.get('X-Review-Proof');
    exportData = result.report;
    if (out.dataset.savedReview) {
      delete out.dataset.savedReview;
      window.history.replaceState(null, '', '/');
    }
    out.innerHTML = result.html;
    source.textContent = selected ? selected.name : 'Pasted brief';
    resume.hidden = false;
    resumeSummary.textContent = 'Your report is ready to review.';
    showComparison();
    if (selected && exportData.pdf) {
      pdfUrl = URL.createObjectURL(new Blob([selected], {type: 'application/pdf'}));
      for (const marker of out.querySelectorAll('[data-pdf-page]')) {
        const link = document.createElement('a');
        link.className = marker.className;
        link.href = pdfUrl + '#page=' + marker.dataset.pdfPage;
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = marker.textContent;
        link.setAttribute('aria-label', marker.textContent + ' (opens in a new tab)');
        marker.replaceWith(link);
      }
    }
    message('');
    out.removeAttribute('aria-busy');
    showReview();
  } catch {
    message('Could not get the report. Please try again.', true);
  } finally {
    out.removeAttribute('aria-busy');
    for (const field of controls) field.disabled = false;
  }
});
updateText();
updateFile();
selectMode(file.files.length || !text.value ? 'upload' : 'paste');
modes.hidden = false;
submit.disabled = false;
if (out.dataset.savedReview) reopenReview(out.dataset.savedReview);
"""
