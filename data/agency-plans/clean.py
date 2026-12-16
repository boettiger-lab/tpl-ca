"""Clean TPL's list of state agency action and strategic plans into a parquet table,
one row per plan document, and write SOURCES.md, the list of where each document came from.

Usage: python clean.py "Agency Action and Strategic Plans.xlsx" documents.csv ca-agency-plans.parquet SOURCES.md
"""
import csv
import sys

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq

PDF_BASE = "https://s3-west.nrp-nautilus.io/public-tpl/ca-agency-plans/pdfs"

# agency names spelled exactly as in the grant opportunities table's `administering_agency`,
# so a grant joins to its agency's plans. Sierra Nevada Conservancy has no grant there yet.
AGENCY = {
    'CNRA': 'CNRA CA Natural Resources Agency',
    'CalFire': 'CAL FIRE',
    'California Coastal Conservancy': 'SCC State Coastal Conservancy',
    'Department of State Parks': 'CA State Parks',
    'Department of Fish and Wildlife': 'CDFW Department of Fish and Wildlife',
    'Department of Water Resources': 'CA DWR Department of Water Resources',
    'Ocean Protection Council': 'CA Ocean Protection Council',
    'Rivers and Mountains Conservancy': 'RMC San Gabriel and Lower LA Rivers and Mountains Conservancy',
    'Santa Monica Mountains Conservancy': 'SMMC Santa Monica Mountains Conservancy',
    'Strategic Growth Council': 'CA Strategic Growth Council',
    'Wildlife Conservation Board': 'CA WCB Wildlife Conservation Board',
}

# acronyms, spelling and vague names used as plan names
PLAN = {
    'SALC': 'Sustainable Agricultural Lands Conservation Program',
    'Pathways to 30X30': 'Pathways to 30x30',
    'Grant Programs (many not accepting proposals)': 'Grant Programs',
}

# plan names that need the agency to fix, keyed by the spreadsheet's (agency, plan)
PLAN_BY_AGENCY = {
    # the document is the State Water Project's plan, not DWR's as a whole
    ('Department of Water Resources', 'Strategic Plan'): "State Water Project Strategic Plan (Elevate to '28)",
    ('Santa Monica Mountains Conservancy', 'Programs and Plans'): 'Programs',
}


def plan_name(agency, plan):
    return PLAN_BY_AGENCY.get((agency, plan), PLAN.get(plan, plan))


def read_plans(src):
    ws = openpyxl.load_workbook(src, read_only=True).active
    header, *rows = [[(c or '').strip() if isinstance(c, str) else c for c in r] for r in ws.iter_rows(values_only=True)]
    assert header == ['Agency', 'Program/Plan', 'Link'], header
    return [r for r in rows if any(r)]


def read_documents(path):
    """documents.csv, keyed by the spreadsheet's own (agency, plan) spelling."""
    docs = {}
    for d in csv.DictReader(open(path, newline='')):
        docs.setdefault((d['agency'], d['plan_name']), []).append(d)
    return docs


def main(src, documents, out, sources_md):
    plans = read_plans(src)
    docs = read_documents(documents)
    unknown = set(docs) - {(r[0], r[1]) for r in plans}
    assert not unknown, f"documents.csv rows with no plan in the spreadsheet: {unknown}"

    rows = []
    for agency, plan, url in plans:
        for d in docs.get((agency, plan)) or [None]:
            rows.append({
                'agency': AGENCY.get(agency, agency),
                'plan_name': plan_name(agency, plan),
                'url': url,
                'document_title': d and d['title'],
                'pdf_url': d and f"{PDF_BASE}/{d['file']}",
                'source_url': d and d['source_url'],
            })
    pq.write_table(pa.Table.from_pylist(rows), out)
    missing = [r for r in rows if not r['pdf_url']]
    print(f"{len(plans)} plans, {len(rows)} rows -> {out}; {len(missing)} plans without a document")

    lines = [
        "# Sources of the agency plan documents",
        "",
        "Where each document in the California agency action and strategic plans table came from.",
        "Each was downloaded from the agency's own website (or the web page saved as a PDF, where marked) and is",
        f"mirrored unchanged at `{PDF_BASE}/`.",
        "",
        "| Agency | Plan or program | Document | Source |",
        "|---|---|---|---|",
    ]
    for r in rows:
        if r['pdf_url']:
            lines.append(f"| {r['agency']} | {r['plan_name']} | [{r['document_title']}]({r['pdf_url']}) | <{r['source_url'].replace(' ', '%20')}> |")
    open(sources_md, 'w').write('\n'.join(lines) + '\n')
    print(f"-> {sources_md}")


if __name__ == '__main__':
    main(*sys.argv[1:5])
