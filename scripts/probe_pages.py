#!/usr/bin/env python3
"""Parse server-rendered Find-Trains / Track-Train pages (no JSON API).
Stdlib only:  probe_pages.py trains NDLS MMCT | status 12951
Card times are labelled with origin/destination codes even when the
times are at requested intermediate stations (README 4.3). Last
timeline card duplicates last served stoppage; flagged, not dropped.
"""
import argparse, html, json, re, urllib.request

BASE = "https://whereismytrain.org.in"


def fetch(path):
    r = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 probe"})
    with urllib.request.urlopen(r, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def clean(t):
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def grab(pat, text):
    m = re.search(pat, text, re.S)
    return clean(m.group(1)) if m else None


def parse_trains(page):
    starts = [m.start() for m in re.finditer(r'onclick="saveToHistoryAndRedirect', page)]
    cards = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 != len(starts) else start + 6000
        seg = page[start:min(end, start + 6000)]
        m = re.search(r"saveToHistoryAndRedirect\('([^']+)',\s*'([^']*)'\)", seg)
        if not m:
            continue
        route = re.search(r"([A-Z0-9-]+)\s*&rarr;\s*([A-Z0-9-]+)", seg)
        spans = re.findall(r'text-gray-500 truncate">\s*(.*?)\s*\x3c', seg)
        cards.append({
            "number": m.group(1), "name": m.group(2),
            "type": grab(r'shrink-0 ml-1[^>]*>\s*(.+?)\s*\x3c', seg),
            "route": f"{route.group(1)}->{route.group(2)}" if route else None,
            "times": [{"time": clean(t), "labelled_code": clean(c)}
                      for t, c in re.findall(r'font-bold text-(?:green|red)-600">\s*(.+?)\s*\x3c/div>\s*\x3cdiv[^>]*text-gray-500">\s*(.+?)\s*\x3c', seg)],
            "days": clean(spans[0]) if spans else None,
            "classes": clean(spans[1]) if len(spans) > 1 else None,
        })
    return cards
def small_times(seg):
    return [clean(x) for x in re.findall(r'text-gray-400">\s*(.+?)\s*\x3c', seg)]


def parse_status(page):
    if "Tracking Failed" in page:
        return {"tracking_failed": True, "stops": []}
    stops = []
    for part in page.split("\x3c!-- Station Card -->")[1:]:
        seg = part.split("\x3c!-- Train Icon Overlay -->")[0]
        name = grab(r'font-medium text-sm[^>]*>\s*(.+?)\s*\x3c/h3>', seg)
        cls = grab(r'Station Details Card -->\s*\x3cdiv class="([^"]+)"', seg) or ""
        bg = "blue" if "bg-blue-50" in cls else "green" if "bg-green-50" in cls else "white"
        smalls = small_times(seg)
        stops.append({
            "station": name, "bg": bg,
            "platform": grab(r'PF\s*(\d+)', seg),
            "delay": (re.search(r'(?:bg-red-100|bg-green-100)[^>]*>\s*(.+?)\s*\x3c', seg, re.S).group(1).strip()
                      if re.search(r'(?:bg-red-100|bg-green-100)[^>]*>\s*(.+?)\s*\x3c', seg, re.S) else None),
            "arrival": grab(r'ARRIVAL.*?font-semibold[^>]*>\s*(.+?)\s*\x3c', seg),
            "departure": grab(r'DEPARTURE.*?font-semibold[^>]*>\s*(.+?)\s*\x3c', seg),
            "scheduled_small": smalls,
        })
    dup = len(stops) >= 2 and stops[-1]["station"] == stops[-2]["station"] \
        and stops[-1]["arrival"] == stops[-2]["arrival"]
    return {
        "tracking_failed": False,
        "source": grab(r'Source:\x3c/span>\s*([A-Z0-9-]+)', page),
        "destination": grab(r'Destination:\x3c/span>\s*([A-Z0-9-]+)', page),
        "last_updated": grab(r'Last Updated:\s*(.+?)\s*\x3c', page),
        "headline_delay": grab(r'Status is being updated.*?\x3cspan[^>]*>\s*(.+?)\s*\x3c', page),
        "duplicate_last_card": dup,
        "stops": stops,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trains"); t.add_argument("frm"); t.add_argument("to")
    s = sub.add_parser("status"); s.add_argument("number")
    args = ap.parse_args()
    if args.cmd == "trains":
        out = parse_trains(fetch(f"/trains/{args.frm}-to-{args.to}"))
    else:
        out = parse_status(fetch(f"/status/{args.number}"))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
