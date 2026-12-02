"""Clean TPL's list of state agency action and strategic plans into a parquet table.

Usage: python clean.py "Agency Action and Strategic Plans.xlsx" ca-agency-plans.parquet
"""
import sys

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq

# the spreadsheet mixes short and full agency names; use the full name throughout
AGENCY = {
    'CNRA': 'California Natural Resources Agency',
    'CalFire': 'CAL FIRE',
    'Department of State Parks': 'California Department of Parks and Recreation',
    'Department of Fish and Wildlife': 'California Department of Fish and Wildlife',
    'Department of Water Resources': 'California Department of Water Resources',
}

# acronyms used as plan names
PLAN = {
    'SALC': 'Sustainable Agricultural Lands Conservation Program',
    'Pathways to 30X30': 'Pathways to 30x30',
}


def main(src, out):
    ws = openpyxl.load_workbook(src, read_only=True).active
    header, *rows = [[(c or '').strip() if isinstance(c, str) else c for c in r] for r in ws.iter_rows(values_only=True)]
    assert header == ['Agency', 'Program/Plan', 'Link'], header
    rows = [r for r in rows if any(r)]
    table = pa.table({
        'agency': [AGENCY.get(r[0], r[0]) for r in rows],
        'plan_name': [PLAN.get(r[1], r[1]) for r in rows],
        'url': [r[2] for r in rows],
    })
    pq.write_table(table, out)
    print(f"{table.num_rows} plans -> {out}")


if __name__ == '__main__':
    main(*sys.argv[1:3])
