"""Write the STAC collection for the cleaned agency plans table.

Usage: python make_stac.py ca-agency-plans.parquet stac-collection.json
"""
import json
import sys
from datetime import date

import pyarrow.parquet as pq

BUCKET = "https://s3-west.nrp-nautilus.io/public-tpl"
PARQUET = f"{BUCKET}/ca-agency-plans.parquet"


def main(src, out):
    rows = pq.read_table(src).to_pylist()
    agencies = sorted({r['agency'] for r in rows})
    today = f"{date.today().isoformat()}T00:00:00Z"

    columns = [
        ("agency", {"type": "string", "description": "California state agency that owns the plan or program. Values: " + ", ".join(agencies) + ".", "values": agencies}),
        ("plan_name", {"type": "string", "description": "Name of the action plan, strategic plan, initiative or program. Several agencies each have one named 'Strategic Plan', so name plans together with their agency."}),
        ("url", {"type": "string", "description": "Link to the plan document or program web page."}),
    ]

    description = f"""A list of {len(rows)} action plans, strategic plans and programs from {len(agencies)} California state agencies that fund or guide land conservation, parks, climate resilience and water work. Trust for Public Land California compiled it as a reference: a competitive grant proposal should show how a project advances the funding agency's own plans and priorities. Each row gives the agency, the plan or program name, and a link to it.

This is a short table with no geometry and no plan content beyond the name and link. To say what a plan contains, open the link rather than infer from the name.

**Example: the plans of agencies whose name mentions a conservancy:**

```sql
SELECT agency, plan_name, url
FROM read_parquet('{PARQUET}')
WHERE agency ILIKE '%conservancy%'
ORDER BY agency, plan_name;
```

**Source.** Trust for Public Land California team.

**Processing.** Converted from a spreadsheet. Column names were changed to agency, plan_name and url. Short agency names were replaced with full ones (e.g. 'CNRA' became 'California Natural Resources Agency', 'Department of State Parks' became 'California Department of Parks and Recreation'), and 'SALC' became 'Sustainable Agricultural Lands Conservation Program'.

**Terms.** May only be used in the Trust for Public Land California app."""

    collection = {
        "type": "Collection",
        "id": "ca-agency-plans",
        "stac_version": "1.0.0",
        "stac_extensions": [
            "https://stac-extensions.github.io/table/v1.2.0/schema.json",
            "https://stac-extensions.github.io/scientific/v1.0.0/schema.json",
        ],
        "title": "California State Agency Action and Strategic Plans (Trust for Public Land)",
        "description": description,
        "license": "proprietary",
        "sci:citation": "Trust for Public Land California team. Agency Action and Strategic Plans.",
        "keywords": ["strategic plans", "state agencies", "California", "conservation", "parks", "climate", "Trust for Public Land"],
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
        ],
        "assets": {
            "ca-agency-plans-parquet": {
                "href": PARQUET,
                "type": "application/x-parquet",
                "title": "California state agency plans (one row per plan or program)",
                "roles": ["data"],
                "created": today,
                "table:columns": [dict(name=n, **c) for n, c in columns],
            }
        },
    }
    json.dump(collection, open(out, "w"), indent=2)
    print(f"{len(rows)} plans from {len(agencies)} agencies -> {out}")


if __name__ == '__main__':
    main(*sys.argv[1:3])
