#!/usr/bin/env python3
"""Probe the only JSON API on whereismytrain.org.in: GET /api/search.php.

Stdlib only. Examples:
    python3 scripts/probe_search.py station NDLS
    python3 scripts/probe_search.py train 12951
    python3 scripts/probe_search.py train raj --limit 1000   # bypass total-cap bug
    python3 scripts/probe_search.py combined raj

There is NO JSON API for Find-Trains results or live status: those pages are
server-rendered HTML (see README.md). This script covers the autocomplete API
that the site's own JavaScript uses.
"""
import argparse
import json
import urllib.parse
import urllib.request

BASE = "https://whereismytrain.org.in/api/search.php"


def search(query, kind="station", limit=None):
    params = {"q": query}
    if kind in ("station", "train"):
        params["type"] = kind
    # kind == "combined" deliberately omits `type` (mixed stations+trains)
    if limit is not None:
        params["limit"] = limit
    url = BASE + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=15) as resp:
        return json.load(resp)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("kind", choices=["station", "train", "combined"])
    ap.add_argument("query")
    ap.add_argument("--limit", type=int, default=None,
                    help="server parameter; default is 10. Large values also "
                         "reveal the true `total` (see README: total is capped "
                         "at 2*limit for non-empty q).")
    args = ap.parse_args()
    result = search(args.query, args.kind, args.limit)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"# total={result.get('total')} returned={len(result.get('data', []))} "
          f"query={result.get('query', '<absent: empty-q responses omit this key>')}")


if __name__ == "__main__":
    main()
