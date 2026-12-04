"""Write the STAC collection for the agency plans table and its passages.

Usage: python make_stac.py ca-agency-plans.parquet ca-agency-plans-passages.parquet stac-collection.json
"""
import json
import sys
from datetime import date

import pyarrow.parquet as pq

BUCKET = "https://s3-west.nrp-nautilus.io/public-tpl"
PLANS = f"{BUCKET}/ca-agency-plans.parquet"
PASSAGES = f"{BUCKET}/ca-agency-plans-passages.parquet"
GRANTS = f"{BUCKET}/ca-grant-opportunities.parquet"


def pdf_assets(rows):
    """One `source` asset per mirrored document, with where it came from. The app does not load
    `source` assets; they record the originals, as the passages are derived from them."""
    assets = {}
    for r in rows:
        if not r['pdf_url'] or any(a['href'] == r['pdf_url'] for a in assets.values()):
            continue
        key = 'pdf-' + r['pdf_url'].rsplit('/', 1)[1].removesuffix('.pdf').replace('_', '-')
        assets[key] = {
            "href": r['pdf_url'],
            "type": "application/pdf",
            "title": r['document_title'],
            "description": f"{r['agency']}. Downloaded from {r['source_url']}",
            "roles": ["source"],
        }
    return assets


def main(plans_src, passages_src, out):
    rows = pq.read_table(plans_src).to_pylist()
    passages = pq.read_table(passages_src, columns=['doc_id', 'agency']).to_pylist()
    agencies = sorted({r['agency'] for r in rows})
    n_plans = len({(r['agency'], r['plan_name']) for r in rows})
    n_docs = len({p['doc_id'] for p in passages})
    today = f"{date.today().isoformat()}T00:00:00Z"

    plan_columns = [
        ("agency", {"type": "string", "description": "California state agency that owns the plan or program, spelled exactly as in the grant opportunities table's administering_agency (join with list_contains(administering_agency, agency)). Values: " + ", ".join(agencies) + ".", "values": agencies}),
        ("plan_name", {"type": "string", "description": "Name of the action plan, strategic plan, initiative or program. Several agencies each have one named 'Strategic Plan', so name plans together with their agency."}),
        ("url", {"type": "string", "description": "The agency's web page for the plan or program, as TPL listed it."}),
        ("document_title", {"type": "string", "description": "Title of the document behind the plan: the plan itself, the program's guidelines or fact sheet, or its web page saved as a PDF (titles ending '(web page)')."}),
        ("pdf_url", {"type": "string", "description": "Link to TPL's copy of the document. Give this link when citing a plan; it joins to the passages table."}),
        ("source_url", {"type": "string", "description": "Where the document was downloaded from on the agency's website."}),
    ]
    passage_columns = [
        ("passage_id", {"type": "string", "description": "Unique passage id."}),
        ("doc_id", {"type": "string", "description": "Document id, a hash of the PDF's bytes."}),
        ("agency", {"type": "string", "description": "Agency that published the document, spelled as in the plans table and the grant opportunities table's administering_agency."}),
        ("document_title", {"type": "string", "description": "Title of the document the passage is from."}),
        ("pdf_url", {"type": "string", "description": "Link to the document; joins to the plans table to find which plan or program it belongs to."}),
        ("page", {"type": "int64", "description": "PDF page number (1 is the first page of the file, not the printed page number)."}),
        ("ordinal", {"type": "int64", "description": "Position of the passage in the document, from 0. Neighbouring ordinals give the surrounding text."}),
        ("text", {"type": "string", "description": "The passage, about a paragraph (up to ~1,200 characters) of the document's own words."}),
        ("n_chars", {"type": "int64", "description": "Length of the passage in characters."}),
    ]

    description = f"""California state agency action plans, strategic plans and grant programs that fund or guide land conservation, parks, climate resilience and water work: {n_plans} plans and programs from {len(agencies)} agencies, compiled by Trust for Public Land California, with the full text of {n_docs} plan documents. A competitive grant proposal should show how a project advances the funding agency's own plans and priorities; these tables let you find and quote what each plan actually says, and compare plans across agencies.

There are two tables.

- **Plans** (`ca-agency-plans.parquet`): one row per plan document. A plan or program with two documents (for example a Wildlife Conservation Board program's web page and WCB's General Grant Guidelines) has two rows.
- **Passages** (`ca-agency-plans-passages.parquet`): the documents' text, split into passages of about a paragraph, with the page each is on. Running headers, tables of contents and reference lists are left out.

**Answer from the passages, not from plan names.** To say what a plan contains, which priorities it sets, or whether it mentions a topic, search the passages and quote them, citing the document title, page and `pdf_url`. Do not infer a plan's content from its name or from general knowledge, and do not tell users to open the agency's link to find out: search the text. Search with several wordings (`ILIKE` on each, or `regexp_matches(text, '(?i)wildfire|fire risk')`), because plans use different terms for the same idea. Read neighbouring passages (`ordinal ± 1`) for context. Where a document is a program's web page or fact sheet rather than a full plan, say so; it holds less detail.

**Example: what each agency's plans say about tribal partnerships, to compare across agencies:**

```sql
SELECT agency, document_title, page, text, pdf_url
FROM read_parquet('{PASSAGES}')
WHERE regexp_matches(text, '(?i)tribal|tribes|indigenous|native american')
  AND regexp_matches(text, '(?i)partner|co-manage|consult|land return')
ORDER BY agency, document_title, page
LIMIT 40;
```

**Example: which plans and programs mention wetlands, with the number of passages in each:**

```sql
SELECT p.agency, p.plan_name, t.document_title, count(*) AS passages, min(t.page) AS first_page
FROM read_parquet('{PASSAGES}') t
JOIN read_parquet('{PLANS}') p USING (pdf_url)
WHERE t.text ILIKE '%wetland%'
GROUP BY ALL ORDER BY passages DESC;
```

**Cross-referencing grants.** The California grant opportunities table (`{GRANTS}`), where loaded, lists programs TPL can apply to. `agency` here is spelled exactly as in its `administering_agency` list, so a grant joins to its agency's plans with `list_contains(g.administering_agency, t.agency)`. The Sierra Nevada Conservancy has plans here but no grant there. Example: what the plans of the agencies running current grants say about extreme heat:

```sql
SELECT g.grant_name, t.agency, t.document_title, t.page, t.text, t.pdf_url
FROM read_parquet('{GRANTS}') g
JOIN read_parquet('{PASSAGES}') t ON list_contains(g.administering_agency, t.agency)
WHERE g.current_opp AND regexp_matches(t.text, '(?i)extreme heat|urban heat|cooling')
ORDER BY g.grant_name, t.page
LIMIT 30;
```

**Coverage.** Most documents are the plan itself or the program's current guidelines. Some programs publish only a web page or a short fact sheet, saved here as a PDF: the four Wildlife Conservation Board programs (each also paired with WCB's General Grant Guidelines), State Parks' Outdoors for All Initiative, the Coastal Conservancy's Climate Ready Program, DWR's Climate Change and Urban Streams Restoration programs, OPC's two goal pages, the Santa Monica Mountains Conservancy's programs page, the Sierra Nevada Conservancy's grants page, and the SGC CACE, SALC and AHSC fact sheets. The California Water Plan has both Update 2023 and the web page on the 2028 update. Documents were downloaded in December 2026; plans and grant rounds change, so check dates in the text.

**Source.** Trust for Public Land California team (the list of plans); the documents are each agency's own publications, downloaded from the agency's website (`source_url`).

**Processing.** The list was converted from a spreadsheet. Agency names were respelled to match the grant opportunities table (e.g. 'CNRA' became 'CNRA CA Natural Resources Agency', 'Department of State Parks' became 'CA State Parks'), 'SALC' became 'Sustainable Agricultural Lands Conservation Program', and DWR's 'Strategic Plan' became 'State Water Project Strategic Plan (Elevate to '28)', which is what the document is. Each plan was matched to its documents by hand; the documents are mirrored unchanged under `{BUCKET}/ca-agency-plans/pdfs/`. Passages were extracted with PyMuPDF.

**Terms.** The list may only be used in the Trust for Public Land California app. The documents are public agency publications."""

    def asset(href, title, columns):
        return {
            "href": href,
            "type": "application/x-parquet",
            "title": title,
            "roles": ["data"],
            "created": today,
            "table:columns": [dict(name=n, **c) for n, c in columns],
        }

    collection = {
        "type": "Collection",
        "id": "ca-agency-plans",
        "stac_version": "1.0.0",
        "stac_extensions": [
            "https://stac-extensions.github.io/table/v1.2.0/schema.json",
            "https://stac-extensions.github.io/scientific/v1.0.0/schema.json",
        ],
        "title": "California State Agency Action and Strategic Plans, with full text (Trust for Public Land)",
        "description": description,
        "license": "proprietary",
        "sci:citation": "Trust for Public Land California team. Agency Action and Strategic Plans. Documents from each agency's website.",
        "keywords": ["strategic plans", "state agencies", "California", "conservation", "parks", "climate", "grants", "full text", "Trust for Public Land"],
        # no geometry or dates; STAC requires an extent, so these are placeholders
        "extent": {
            "spatial": {"bbox": [[-180, -90, 180, 90]]},
            "temporal": {"interval": [[today, None]]},
        },
        "providers": [
            {"name": "The Trust for Public Land", "roles": ["producer", "licensor"], "url": "https://www.tpl.org/"},
            {"name": "National Research Platform (NRP)", "roles": ["host"], "url": "https://nationalresearchplatform.org/"},
        ],
        "created": today,
        "updated": today,
        "links": [
            {"rel": "root", "href": "https://s3-west.nrp-nautilus.io/public-data/stac/catalog.json", "type": "application/json", "title": "NRP Public Data Catalog"},
            {"rel": "parent", "href": f"{BUCKET}/stac-collection.json", "type": "application/json"},
            {"rel": "self", "href": f"{BUCKET}/ca-agency-plans/stac-collection.json", "type": "application/json"},
            {"rel": "license", "href": f"{BUCKET}/ca-agency-plans/LICENSE.md", "type": "text/markdown", "title": "Terms of use"},
            {"rel": "describedby", "href": f"{BUCKET}/ca-agency-plans/SOURCES.md", "type": "text/markdown", "title": "Where each document came from"},
        ],
        "assets": {
            "ca-agency-plans-parquet": asset(PLANS, "Plans (one row per plan document)", plan_columns),
            "ca-agency-plans-passages-parquet": asset(PASSAGES, "Passages (full text of the plan documents, about a paragraph per row)", passage_columns),
            **pdf_assets(rows),
        },
    }
    json.dump(collection, open(out, "w"), indent=2, ensure_ascii=False)
    print(f"{n_plans} plans, {len(rows)} plan documents, {n_docs} documents with text, from {len(agencies)} agencies -> {out}")


if __name__ == '__main__':
    main(*sys.argv[1:4])
