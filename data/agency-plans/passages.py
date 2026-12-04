"""Split the plan documents into passages of about a paragraph, one row each, so the app can search them.

Usage: python passages.py documents.csv ca-agency-plans-passages.parquet [PDF_DIR]

Reads each PDF from PDF_DIR if given, otherwise from the mirror at PDF_BASE, so a rebuild needs no local copies.

Follows the BOSL literature pilot: read each PDF's text blocks with PyMuPDF, drop running headers
and footers, tables of contents and reference lists, and merge blocks into passages that never
cross a page.
"""
import csv
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf
import requests
import pyarrow as pa
import pyarrow.parquet as pq

from clean import AGENCY, PDF_BASE

TARGET = 1200        # characters a passage grows to before a new one starts
MIN_CHARS = 40       # shorter passages (page numbers, stray captions) are dropped
MARGIN = 0.08        # top and bottom share of the page where running headers and footers sit

# pages to leave out, 1-based: text the publisher hid under a cover
SKIP_PAGES = {
    'opc_strategic_plan.pdf': {1},   # hidden logo style-guide text under the cover
}

# the date, title and URL lines a browser prints on a saved web page
BROWSER_LINE = re.compile(r'^\d{1,2}/\d{1,2}/\d{2,4},? \d{1,2}:\d{2}\s*[AP]M\b|^https?://\S+\s+\d+/\d+$')
TOC_LINE = re.compile(r'(\.{4,}|…{2,}|\s{3,})\s*\d+\s*$')
REFS_HEADING = re.compile(r'\b(references|works cited|bibliography|endnotes|literature cited)\b', re.I)
# a reference list ends where a glossary or appendix starts (SWAP has 100 pages of appendices after its bibliography)
AFTER_REFS = re.compile(r'\b(glossary|appendix [A-Z]\b)', re.I)
SENTENCE_END = re.compile(r'(?<=[.!?;:])\s+|\s+(?=[•▪●] )')
LEADERS = re.compile(r'\.{6,}\s*\d+')


def norm(s):
    """Text with digits blanked, to spot running headers that differ only by page number."""
    s = re.sub(r'\d+', '#', ' '.join(s.split()).lower())
    # page labels at either end, like '2-37', '5.4-30' or 'D-5'
    return re.sub(r'^(?:[a-z]{0,3}[-.#]*#[-.#]*\s+)|(?:\s+[a-z]{0,3}[-.#]*#[-.#]*)$', '', s)


def page_blocks(page):
    """(lines, at_edge) for each text block, dropping the lines a browser prints on a saved page."""
    h = page.rect.height
    for x0, y0, x1, y1, text, *_ in page.get_text('blocks', sort=False):
        lines = [' '.join(l.split()) for l in text.splitlines()]
        lines = [l for l in lines if l and not BROWSER_LINE.match(l)]
        if lines:
            yield lines, (y1 < h * MARGIN or y0 > h * (1 - MARGIN))


def split_long(text):
    if len(text) <= TARGET:
        return [text]
    parts, buf = [], ''
    for s in SENTENCE_END.split(text):
        if buf and len(buf) + len(s) > TARGET:
            parts.append(buf)
            buf = ''
        buf = f"{buf} {s}".strip()
    return parts + [buf] if buf else parts


def passages(data, skip=()):
    doc = pymupdf.open(stream=data, filetype='pdf')
    raw = [list(page_blocks(p)) for p in doc]
    # a short line repeated on most pages is a running header or footer, even inside a longer block
    seen = Counter(norm(l) for blocks in raw for l in {l for lines, _ in blocks for l in lines if len(l) < 100})
    repeated = {k for k, n in seen.items() if n >= max(5, len(raw) * 0.4)}
    pages = [[(' '.join(l for l in lines if norm(l) not in repeated), edge) for lines, edge in blocks] for blocks in raw]
    pages = [[(t, edge) for t, edge in blocks if t] for blocks in pages]
    # a margin block repeated on many pages is a running header or footer
    margin = Counter(norm(t) for blocks in pages for t, edge in blocks if edge)
    running = {k for k, n in margin.items() if n >= max(3, len(pages) * 0.2)}
    # so is a short block repeated on most pages wherever it sits (headers just below the margin)
    short = Counter(norm(t) for blocks in pages for t in {t for t, _ in blocks if len(t) < 80})
    running |= {k for k, n in short.items() if n >= max(5, len(pages) * 0.4)}

    out, ordinal, in_refs = [], 0, False
    for pno, blocks in enumerate(pages, 1):
        if pno in skip:
            continue
        # headings: short blocks at the top, and the running headers, which name the section
        top = ' | '.join(t for i, (t, edge) in enumerate(blocks) if len(t) < 80 and (edge or i < 4))
        texts = [t for t, edge in blocks if norm(t) not in running and not (edge and len(t) < 5)]
        # a table of contents: most lines end in a page number after leaders
        if texts and sum(bool(TOC_LINE.search(t)) for t in texts) >= max(4, len(texts) * 0.5):
            continue
        if len(LEADERS.findall(' '.join(texts))) >= 5:   # a contents list held in one block
            continue
        # skip a reference list in the last third of a document, up to a glossary or appendix
        if AFTER_REFS.search(top):
            in_refs = False
        elif pno > len(pages) * 0.66 and REFS_HEADING.search(top):
            in_refs = True
        if in_refs:
            continue
        # a block longer than a passage is split at sentence ends
        texts = [s for t in texts for s in split_long(t)]
        buf = ''
        for t in texts + [None]:
            if t is not None and len(buf) + len(t) < TARGET:
                buf = f"{buf} {t}".strip()
                continue
            if len(buf) >= MIN_CHARS:
                out.append((pno, ordinal, buf))
                ordinal += 1
            buf = t or ''
    return out


def read_pdf(file, pdf_dir):
    if pdf_dir:
        return (Path(pdf_dir) / file).read_bytes()
    r = requests.get(f"{PDF_BASE}/{file}", timeout=300)
    r.raise_for_status()
    return r.content


def main(documents, out, pdf_dir=None):
    docs = {}
    for d in csv.DictReader(open(documents, newline='')):
        docs.setdefault(d['file'], d)  # a document shared by several programs is split once
    rows = []
    for file, d in docs.items():
        data = read_pdf(file, pdf_dir)
        doc_id = hashlib.sha256(data).hexdigest()[:16]
        found = passages(data, SKIP_PAGES.get(file, set()))
        for page, ordinal, text in found:
            rows.append({
                'passage_id': hashlib.sha256(f"{doc_id}:{ordinal}:{text}".encode()).hexdigest()[:16],
                'doc_id': doc_id,
                'agency': AGENCY.get(d['agency'], d['agency']),
                'document_title': d['title'],
                'pdf_url': f"{PDF_BASE}/{file}",
                'page': page,
                'ordinal': ordinal,
                'text': text,
                'n_chars': len(text),
            })
        print(f"{len(found):6} passages  {file}")
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, out, compression='zstd')
    print(f"{table.num_rows} passages from {len(docs)} documents -> {out}")


if __name__ == '__main__':
    main(*sys.argv[1:4])
