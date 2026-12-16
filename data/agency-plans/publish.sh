#!/usr/bin/env bash
# Upload the agency plans tables, the plan PDFs and their metadata to s3://public-tpl.
# Usage: ./publish.sh BUILD_DIR [PDF_DIR]
#   BUILD_DIR holds ca-agency-plans.parquet, ca-agency-plans-passages.parquet and stac-collection.json.
#   PDF_DIR, if given, holds new or changed PDFs to upload first (only files listed in documents.csv).
# The STAC collection goes last, so it never names a file that is not there yet.
set -euo pipefail
cd "$(dirname "$0")"
build=$1
pdfs=${2:-}
dest=nrp:public-tpl

if [ -n "$pdfs" ]; then
    # only the files documents.csv lists, not drafts or alternatives left in the folder
    tail -n +2 documents.csv | python3 -c 'import csv,sys; print("\n".join(sorted({r[2] for r in csv.reader(sys.stdin)})))' > "$build/files.txt"
    rclone copy "$pdfs" "$dest/ca-agency-plans/pdfs/" --files-from "$build/files.txt" -v
    rclone check "$pdfs" "$dest/ca-agency-plans/pdfs/" --files-from "$build/files.txt" --one-way
fi
rclone copyto "$build/ca-agency-plans-passages.parquet" "$dest/ca-agency-plans-passages.parquet" -v
rclone copyto "$build/ca-agency-plans.parquet" "$dest/ca-agency-plans.parquet" -v
rclone copyto SOURCES.md "$dest/ca-agency-plans/SOURCES.md" -v
rclone copyto LICENSE.md "$dest/ca-agency-plans/LICENSE.md" -v
rclone copyto "$build/stac-collection.json" "$dest/ca-agency-plans/stac-collection.json" -v
echo "published"
