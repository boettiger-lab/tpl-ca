# California agency action and strategic plans

TPL California's list of state agency plans and programs, with the full text of each plan's documents, published as tables the app can query. The app's LLM searches the passages to quote what a plan actually says, and to compare plans across agencies.

Published to `s3://public-tpl/`:

| file | from |
|---|---|
| `ca-agency-plans.parquet` | `clean.py`: one row per plan document (agency, plan, TPL's link, document title, `pdf_url`, `source_url`) |
| `ca-agency-plans-passages.parquet` | `passages.py`: the documents' text, one row per passage of about a paragraph, with its page |
| `ca-agency-plans/pdfs/*.pdf` | the documents, mirrored unchanged from the agencies' websites |
| `ca-agency-plans/stac-collection.json` | `make_stac.py`: lists both tables and every PDF (as `source` assets, with where each came from) |
| `ca-agency-plans/SOURCES.md` | `clean.py`: where each document came from, as a table to send to partners |
| `ca-agency-plans/LICENSE.md` | `LICENSE.md` in this folder |

The LLM apps load the collection by its URL (`collection_url` in `layers-input.json`, here and in `tpl-internal/ca`). Both tables are assets of the one collection, so an app that loads `ca-agency-plans` gets both.

## Files in this folder

- **`documents.csv`** (committed) matches each plan to its documents: `agency` and `plan_name` spelled as in TPL's spreadsheet, the PDF's `file` name, its `title`, and the `source_url` it was downloaded from. A plan can have several documents, and one document can serve several plans (WCB's General Grant Guidelines serve all four WCB programs). This is the record of where everything came from; the PDFs themselves live only in the bucket.
- **`SOURCES.md`** (committed) is generated from it.
- `Agency Action and Strategic Plans.xlsx` and `pdfs/` are working copies, ignored by git. Delete `pdfs/` once published.

## Refresh

1. Get the latest `Agency Action and Strategic Plans.xlsx` from TPL into this folder. Do not commit it.
2. For a new or changed plan, add its documents to `documents.csv` and put the PDFs in `pdfs/`.
   - Prefer the plan itself, or a grant program's current guidelines, then its fact sheet. Where a program publishes only a web page, save the page as a PDF (browser Print, Save as PDF) and give it a title ending `(web page)`.
   - Record the link the PDF was downloaded from, not a link that expires: an ArcGIS download link carries a temporary token, so use `https://www.arcgis.com/sharing/rest/content/items/<item id>/data` instead.
   - Several agency sites (resources.ca.gov, water.ca.gov, fire.ca.gov, opc.ca.gov, rmc.ca.gov) refuse downloads from the cluster, so download those in a browser and upload them.
   - CAL FIRE's server sends its strategic plan wrapped in browser form-upload text. Cut the file to start at `%PDF` and end at the last `%%EOF` before publishing.
3. Build the tables, the sources list and the metadata. `passages.py` reads the PDFs from `pdfs/` when given the folder, otherwise from the bucket, so a rebuild with no new documents needs no local copies:
   ```bash
   B=/tmp/agency-plans && mkdir -p $B
   uv run --with openpyxl --with pyarrow python clean.py "Agency Action and Strategic Plans.xlsx" documents.csv $B/ca-agency-plans.parquet SOURCES.md
   uv run --with pymupdf --with pyarrow --with openpyxl --with requests python passages.py documents.csv $B/ca-agency-plans-passages.parquet pdfs
   uv run --with pyarrow python make_stac.py $B/ca-agency-plans.parquet $B/ca-agency-plans-passages.parquet $B/stac-collection.json
   ```
4. Upload. The bucket's write key is the `rclone-config` secret in the `geo-workflows` namespace, so run `publish.sh` in a pod there (it needs Python and rclone; `ghcr.io/boettiger-lab/datasets` has both). The second argument uploads the PDFs that `documents.csv` lists; leave it out when no document changed:
   ```bash
   kubectl -n geo-workflows run tpl-agency-plans-publish --image=ghcr.io/boettiger-lab/datasets:latest --restart=Never \
     --overrides='{"spec":{"containers":[{"name":"tpl-agency-plans-publish","image":"ghcr.io/boettiger-lab/datasets:latest","command":["sleep","7200"],"volumeMounts":[{"name":"rc","mountPath":"/root/.config/rclone","readOnly":true}]}],"volumes":[{"name":"rc","secret":{"secretName":"rclone-config"}}]}}'
   kubectl -n geo-workflows wait --for=condition=Ready pod/tpl-agency-plans-publish
   P="-n geo-workflows tpl-agency-plans-publish"
   kubectl exec $P -- mkdir -p /work/ap /work/build
   tar cf - documents.csv SOURCES.md LICENSE.md publish.sh pdfs | kubectl exec -i $P -- tar xf - -C /work/ap
   tar cf - -C $B ca-agency-plans.parquet ca-agency-plans-passages.parquet stac-collection.json | kubectl exec -i $P -- tar xf - -C /work/build
   kubectl exec $P -- bash -c 'cd /work/ap && ./publish.sh /work/build pdfs'
   kubectl delete pod $P
   ```
   Then delete `pdfs/`.

## What `clean.py` does

- Renames the columns to `agency`, `plan_name` and `url`, and adds each plan's documents from `documents.csv`.
- Spells each agency exactly as the grant opportunities table's `administering_agency` does (the `AGENCY` table), so a grant joins to its agency's plans with `list_contains(administering_agency, agency)`. When a new agency is added, copy its spelling from that table.
- Replaces acronyms or vague plan names with the program name (the `PLAN` and `PLAN_BY_AGENCY` tables). DWR's 'Strategic Plan' becomes 'State Water Project Strategic Plan (Elevate to '28)', which is what the document is.
- Writes `SOURCES.md`.

## What `passages.py` does

It follows the BOSL literature pilot (`bosl-high-seas/docs/text-query-walkthrough.md`): it reads each PDF's text blocks with PyMuPDF in the PDF's own reading order, drops running headers and footers (short lines repeated on many pages, ignoring page labels), tables of contents and reference lists (up to a following glossary or appendix, so SWAP's appendices stay), and the date and URL lines a browser prints on a saved page. It merges blocks into passages of up to about 1,200 characters that never cross a page, splitting long blocks at sentence ends and bullets. `SKIP_PAGES` drops pages with hidden text (the OPC plan's cover hides its logo style guide).
