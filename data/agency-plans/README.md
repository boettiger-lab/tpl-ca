# California agency action and strategic plans

TPL California's list of state agency plans and programs, published as a table the app can query. One row per plan or program, with the agency, the name and a link.

Published to `s3://public-tpl/`:

| file | from |
|---|---|
| `ca-agency-plans.parquet` | `clean.py` |
| `ca-agency-plans/stac-collection.json` | `make_stac.py` |
| `ca-agency-plans/LICENSE.md` | `LICENSE.md` in this folder |

The collection is linked as a child of `public-tpl/stac-collection.json` and loaded by the app through `layers-input.json`.

## Refresh

1. Get the latest `Agency Action and Strategic Plans.xlsx` from TPL. Do not commit it.
2. Build the table and its metadata:
   ```bash
   uv run --with openpyxl --with pyarrow python clean.py "Agency Action and Strategic Plans.xlsx" ca-agency-plans.parquet
   uv run --with pyarrow python make_stac.py ca-agency-plans.parquet stac-collection.json
   ```
3. Upload:
   ```bash
   rclone copyto ca-agency-plans.parquet nrp:public-tpl/ca-agency-plans.parquet
   rclone copyto stac-collection.json nrp:public-tpl/ca-agency-plans/stac-collection.json
   rclone copyto LICENSE.md nrp:public-tpl/ca-agency-plans/LICENSE.md
   ```

## What `clean.py` does

- Renames the columns to `agency`, `plan_name` and `url`.
- Replaces short agency names with full ones, and the `SALC` acronym with the program name (the `AGENCY` and `PLAN` tables). Add new entries there if the list grows some.
