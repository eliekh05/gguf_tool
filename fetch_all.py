#!/usr/bin/env python3
"""
fetch_all.py
Downloads ALL GGUF models from HuggingFace and saves to CSV.
Run this the first time to build your base CSV.

Usage:
    python fetch_all.py
    python fetch_all.py --output my_models.csv
"""

import requests
import csv
import time
import re
import os
import argparse

BASE_URL = "https://huggingface.co/api/models"
OUTPUT_FILE = "huggingface_gguf_models.csv"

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


def fetch_all(output_file):
    params = {"search": "gguf", "limit": 1000, "full": "false"}
    all_models = []
    cursor = None
    page = 1

    print("=" * 55)
    print("  HuggingFace GGUF Model Fetcher — Full Download")
    print("=" * 55)
    print(f"  Output: {output_file}\n")

    while True:
        p = params.copy()
        if cursor:
            p["cursor"] = cursor

        try:
            resp = requests.get(BASE_URL, params=p, timeout=60)
            resp.raise_for_status()
            batch = resp.json()

            if not batch:
                print("Empty batch — done.")
                break

            all_models.extend(batch)
            print(f"  Page {page:4d} │ +{len(batch):5d} │ Total: {len(all_models):7,}", flush=True)

            link_header = resp.headers.get("link", "")
            if 'rel="next"' not in link_header:
                print("\n  No more pages.")
                break

            match = re.search(r"cursor=([^&>]+)", link_header)
            if not match:
                break
            cursor = requests.utils.unquote(match.group(1))
            page += 1
            time.sleep(0.2)

        except KeyboardInterrupt:
            print("\n  Interrupted — saving what we have...")
            break
        except Exception as e:
            print(f"\n  Error on page {page}: {e}")
            time.sleep(3)
            break

    print(f"\n  Fetched {len(all_models):,} models total.")
    print("  Writing CSV...", end=" ", flush=True)

    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(HEADERS)
        for m in all_models:
            writer.writerow(model_to_row(m))

    size_mb = os.path.getsize(output_file) / 1024 / 1024
    print(f"done.\n  Saved {len(all_models):,} rows → {output_file} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch all GGUF models from HuggingFace")
    parser.add_argument("--output", default=OUTPUT_FILE, help="Output CSV filename")
    args = parser.parse_args()
    fetch_all(args.output)
