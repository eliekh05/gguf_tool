#!/usr/bin/env python3
"""
update.py
Incrementally updates your existing CSV with new GGUF models added since your last run.
Run this regularly (daily/weekly) to keep your CSV current.

Usage:
    python update.py
    python update.py --csv my_models.csv
"""

import requests
import csv
import time
import re
import os
import argparse
from datetime import datetime

BASE_URL = "https://huggingface.co/api/models"
DEFAULT_CSV = "huggingface_gguf_models.csv"

HEADERS = [
    "Model ID",
    "Author",
    "Model Name",
    "Pipeline / Task",
    "Likes",
    "Downloads (30d)",
    "Trending Score",
    "Last Modified",
    "Created At",
    "Private",
    "Gated",
    "Tags",
    "GGUF File Count",
    "URL",
]


def model_to_row(m):
    model_id = m.get("id", "")
    author = m.get("author", "")
    name = model_id.split("/")[-1] if "/" in model_id else model_id
    pipeline = m.get("pipeline_tag", "")
    likes = m.get("likes", 0)
    downloads = m.get("downloads", 0)
    trending = round(m.get("trendingScore", 0), 2)
    last_modified = m.get("lastModified", "")[:10] if m.get("lastModified") else ""
    created_at = m.get("createdAt", "")[:10] if m.get("createdAt") else ""
    private = "Yes" if m.get("private", False) else "No"
    gated = "Yes" if m.get("gated", False) else "No"

    tags = m.get("tags", [])
    clean_tags = [
        t for t in tags
        if not t.startswith("base_model:") and not t.startswith("region:")
    ]
    tags_str = " | ".join(clean_tags[:20])

    siblings = m.get("siblings", [])
    gguf_count = sum(1 for s in siblings if s.get("rfilename", "").endswith(".gguf"))
    url = f"https://huggingface.co/{model_id}"

    return [
        model_id, author, name, pipeline,
        likes, downloads, trending,
        last_modified, created_at,
        private, gated, tags_str, gguf_count, url,
    ]


def load_existing_csv(path):
    rows = []
    if not os.path.exists(path):
        return rows, set(), None

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader, None)  # skip header
        for row in reader:
            if len(row) >= 9:
                rows.append(row)

    ids = {r[0] for r in rows}  # Model ID is col 0

    # Find the latest Created At date (col 8)
    dates = [r[8] for r in rows if r[8] and re.match(r"\d{4}-\d{2}-\d{2}", r[8])]
    latest = max(dates) if dates else None

    return rows, ids, latest


def fetch_new_models(since_date, existing_ids):
    params = {"search": "gguf", "limit": 1000, "full": "false"}
    new_rows = []
    cursor = None
    page = 1
    stopped = False

    print(f"  Fetching models created after {since_date or 'the beginning'}...\n")

    while not stopped:
        p = params.copy()
        if cursor:
            p["cursor"] = cursor

        try:
            resp = requests.get(BASE_URL, params=p, timeout=60)
            resp.raise_for_status()
            batch = resp.json()

            if not batch:
                print("  Empty batch — done.")
                break

            page_new = 0
            for m in batch:
                created = (m.get("createdAt", "") or "")[:10]
                # Stop when we reach models older than our latest date
                if since_date and created < since_date:
                    stopped = True
                    break
                if m.get("id") not in existing_ids:
                    new_rows.append(model_to_row(m))
                    existing_ids.add(m.get("id"))
                    page_new += 1

            status = f"+{page_new} new" if page_new else "no new"
            print(f"  Page {page:4d} │ {status:10s} │ Running total new: {len(new_rows):6,}", flush=True)

            link_header = resp.headers.get("link", "")
            if 'rel="next"' not in link_header or stopped:
                print("\n  Caught up — no more new models.")
                break

            match = re.search(r"cursor=([^&>]+)", link_header)
            if not match:
                break
            cursor = requests.utils.unquote(match.group(1))
            page += 1
            time.sleep(0.2)

        except KeyboardInterrupt:
            print("\n  Interrupted.")
            break
        except Exception as e:
            print(f"\n  Error on page {page}: {e}")
            time.sleep(3)
            break

    return new_rows


def update_csv(csv_path):
    print("=" * 55)
    print("  HuggingFace GGUF Model Updater — Incremental")
    print("=" * 55)
    print(f"  CSV: {csv_path}\n")

    existing_rows, existing_ids, latest_date = load_existing_csv(csv_path)

    print(f"  Existing models : {len(existing_rows):,}")
    print(f"  Latest date     : {latest_date or 'none (fresh start)'}")
    print()

    new_rows = fetch_new_models(latest_date, existing_ids)

    if not new_rows:
        print("\n  Already up to date — no new models found.")
        return

    # Prepend new rows so newest is at top, then existing
    all_rows = new_rows + existing_rows

    print(f"\n  Writing {len(all_rows):,} rows to {csv_path}...", end=" ", flush=True)

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(HEADERS)
        for row in all_rows:
            writer.writerow(row)

    size_mb = os.path.getsize(csv_path) / 1024 / 1024
    print("done.")
    print(f"\n  ✓ Added {len(new_rows):,} new models")
    print(f"  ✓ Total: {len(all_rows):,} models")
    print(f"  ✓ File size: {size_mb:.1f} MB")
    print(f"  ✓ Saved to: {csv_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Incrementally update GGUF models CSV")
    parser.add_argument("--csv", default=DEFAULT_CSV, help="Path to your CSV file")
    args = parser.parse_args()
    update_csv(args.csv)
