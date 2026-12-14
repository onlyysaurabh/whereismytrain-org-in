# whereismytrain.org.in — API & functionality recon

Black-box documentation of <https://whereismytrain.org.in/> gathered by direct
HTTP probing of the public site (page HTML, inline JS, JSON responses, route
variants, sitemap/robots) on **14 Dec 2026**. No login, no private endpoints,
no exploitation: every request below is one the site's own browser code makes,
or a harmless GET variant of a public URL.

> **TL;DR**
> - There is **exactly one JSON API**: `GET /api/search.php` — an autocomplete
>   for stations and trains. Everything else is **server-rendered HTML**.
> - **Find Trains** = autocomplete (JSON) → full-page navigation to
>   `/trains/{FROM}-to-{TO}` → PHP (`index.php`) renders train cards from a
>   schedule/route dataset. No JSON, no date/quota/class filters.
> - **Track Train** = autocomplete (JSON) → full-page navigation to
>   `/status/{trainNumber}-{slug}` → PHP renders a live-status timeline.
>   **No client polling** — refreshing is a manual full-page reload.
> - Undocumented but real query param: `limit` on search.php (default `10`),
>   with a buggy `total` field (capped at `2 × limit` for non-empty `q`).
> - Dataset sizes (via empty-query totals): **10,039 stations, 13,838 trains**.
> - No PNR, booking, seat-availability, coach-position, map, fare, or
>   notification functionality exists, despite SEO/schema claims to the contrary.

---

## 1. Stack & architecture (evidence)

| Aspect | Evidence |
|---|---|
| Hosting | Hostinger `hpanel` / `hcdn` edge (`server: hcdn`, `platform: hostinger`, `panel: hpanel`, `x-hcdn-request-id: …-mum-edge*`) |
| Backend | **PHP 8.3.37** (`x-powered-by: PHP/8.3.37` on every dynamic response) |
| Entry point | Single front controller **`index.php`** serves home, Find-Trains and Track-Train views depending on `$_GET` (`trainNo`, `from`/`to`, `lang`) — bare `/index.php` ≡ `/`. `contact.php`, `privacy.php`, `terms.php` are separate pages. `sitemap.php` serves `sitemap.xml`. `api/search.php` is the only API file found. |
| Pretty URLs | `.htaccess`-style rewrites: `/trains/NDLS-to-MMCT`, `/status/12951-…`, extensionless `/contact`, `/api/search` (all 200 without redirect). Query-string forms are the underlying truth (see §3). |
| Frontend | Vanilla JS inline in the HTML (same template script on every page, with 2 server-injected vars). No framework bundle. Tailwind CSS v4.3.3 compiled to `/assets/style.css`; font "Saira" from Google Fonts. A comment in the JS says *"matching original Next.js UI"* — the UI mimics an earlier Next.js version, but this deployment is plain PHP. |
| Data | Server-side database (inferred MySQL) with at least: stations (10,039), trains (13,838), stoppages/route sequence with scheduled times per stop — needed to answer "trains calling at A then B". Live status comes from an upstream claimed to be IRCTC/NTES (see §6.3). |
| Ads | Google AdSense (`ca-pub-8474843871532320`, slot `1965107999`) + Monetag script (`cockygoodness.com/19/05/bd/1905bd…js`) on content pages. |
| i18n | `?lang=hi` (exact lowercase value) swaps UI label strings to Hindi server-side. `?lang=en`, `HI`, `hi-IN`, `xx` → English. |

### Architecture diagram

```
Browser (inline JS in index.php template)
│
├── autocomplete keystrokes (300 ms debounce, ≥1 char)
│     └── GET /api/search.php?q=…&type=station|train&[limit=…]   ← ONLY JSON API
│           └── stations / trains tables (substring LIKE match)
│
├── "Search" (Find Trains)  ──full page navigation──▶  GET /trains/{FROM}-to-{TO}
│     = GET /?from={FROM}&to={TO}                          (index.php)
│           └── route/stoppage join: trains whose stop sequence
│               contains FROM before TO; sorted by departure at FROM;
│               results SSR'd as HTML cards (no JSON)
│
└── "Track Train" / click a train card ──full page navigation──▶ GET /status/{number}[-{slug}]
      = GET /?trainNo={number}                             (index.php)
            └── train lookup + live-running-status source (server-side,
                claimed IRCTC/NTES; URL/keys never exposed to browser);
                timeline SSR'd as HTML; manual reload = only refresh
```

---

## 2. Route inventory

| Route | Resolves to | HTTP | Notes |
|---|---|---|---|
| `/` | `index.php` (home view) | 200 | Tabs + SEO long-form content. |
| `/index.php` | `index.php` | 200 | Identical to `/`. |
| `/?lang=hi` | home, Hindi labels | 200 | Only exact `hi` works. SEO paragraphs stay English. |
| `/?trainNo={4–6 digits}` | status view | 200 | Same as `/status/…`. Invalid/short/long → home view (200, no error). |
| `/?from={CODE}&to={CODE}` | trains-between view | 200 | Same as `/trains/{FROM}-to-{TO}`. Either param missing → home. `trainNo` takes precedence over `from/to`. |
| `/trains/{FROM}-to-{TO}` | `?from=&to=` | 200 | Codes case-insensitive (`ndls` works, title canonicalised). Optional trailing `/`. Extra suffix (`NDLS-to-MMCT-extra`) → 404. Hyphenated station codes (`0PG-D`) → **404** (rewrite regex only allows `[A-Za-z0-9]+` per code) but work via `?from=0PG-D&to=…`. Explicit `?from=&to=` GET params **override** the path codes. |
| `/trains/{FROM}` (no `-to-`) | — | 404 | Custom 404 page. |
| `/status/{4–6 digits}` | `?trainNo=` | 200 | Slug after `-` is **ignored** (`/status/12951-anything-xyz` works); bare number works too. `/status/12951x` → 404, `/status/961` (3 digits) → 404, `/status/1234567` (7 digits) → 404, `/status/abc` → 404. Explicit `?trainNo=` overrides the path number. Leading zeros are significant: `/status/012951` → "Tracking Failed" (real train is `12951`; `00961` is a real 5-char number). |
| `/contact`, `/privacy`, `/terms` | `contact.php` etc. | 200 | Static content pages. `.php` forms also 200. |
| `/sitemap.xml` | `sitemap.php` | 200 XML | 13,854 URLs: 4 static + 12 trains routes + 13,838 status pages (one per train). |
| `/robots.txt` | static | 200 | `User-agent: * / Disallow:` (allow all) + sitemap pointer. |
| `/site.webmanifest` | static | 200 | PWA manifest ("standalone", icons) — **no service worker exists** (`/sw.js`, `/service-worker.js` → 404), so it is not installable/offline-capable in practice. |
| `/api/search.php` | JSON API | 200 | §4. `/api/search` (no extension) also works. |
| anything else | — | 404 | Custom page *"This Page Does Not Exist"* (4,511 bytes). Includes guessed API paths: `/api/trains.php`, `/api/track.php`, `/api/status.php`, `/api/stations.php`, `/api/live.php`, `/api/train.php`, `/api/autocomplete.php`, `/api/suggest.php`, `/trains.php`, `/status.php` — all 404. |
| `/image.png` (og:image target) | — | **404** | Referenced in OpenGraph/Twitter meta but missing on the server. |

The 12 sitemap'd trains routes (programmatic-SEO picks, both directions for
most): `NDLS↔MMCT`, `SBC↔NDLS`, `NDLS↔BSB`, `NDLS↔RKMP`, `HWH→NDLS`,
`TVC→NZM`, `MMCT→NZM`, `BKN→SDAH`.

### Canonical / language links discovered in page source

Status pages link `<link rel="canonical" href="…/status/12951-new-delhi-tejas-rajdhani-express">`
and the language menu uses view-preserving relative queries:
`?trainNo=12951&lang=hi`, `?from=NDLS&to=MMCT&lang=hi`, `?lang=hi` — confirming
the `$_GET`-driven front controller described above.

---

## 3. The one JSON API: `/api/search.php`

Used by the site's autocomplete for **both** tabs. Reproducible client:
[`scripts/probe_search.py`](scripts/probe_search.py) (stdlib only). Captured
responses: [`examples/`](examples/).

### 3.1 Request

```
GET https://whereismytrain.org.in/api/search.php?q={query}&type={station|train}&limit={n}
```

| Param | Required | Semantics (observed) |
|---|---|---|
| `q` | no (default `""`) | Trimmed, then lower-cased (echoed back lower-cased as `query`). Case-insensitive **substring** match: stations match on code *or* name; trains on number *or* name. `%` and `_` are escaped (literal search, no wildcards). Single quote is safe (parameterised). |
| `type` | no | `station` or `train`, case-insensitive (`STATION` works) but **not** trimmed (`" station "` → combined mode). Missing/empty/any other value → **combined mode** (stations + trains mixed in one `data` array; objects discriminated by `code` vs `number` keys). The website's own JS always sends a valid type. |
| `limit` | no | Page size, parsed like PHP `intval` (`2abc`→2, `10.9`→10, `abc`/negative→0 rows). Default **10**. No observed maximum (1000 / 100000 accepted). Frontend never sends it. |
| anything else | — | Ignored (`page=2`, `foo=bar` have no effect). |

Method handling: the handler reads `$_GET` only. `POST` (with empty query
string) returns the empty-`q` result; `OPTIONS`/`HEAD` behave like `GET`.
There is **no authentication, no CORS headers** (`Access-Control-Allow-Origin`
absent — cross-origin browser reads are blocked; curl/server-side clients are
fine), and no rate-limit/`Retry-After` observed in probing.

### 3.2 Response

`Content-Type: application/json; charset=utf-8`, compact JSON, always
`success:true` for well-formed scalar params (including zero matches).

```jsonc
{
  "success": true,
  "data": [ /* …see schemas… */ ],
  "total": 1,          // count quirks — §3.4
  "query": "ndls"      // ABSENT when q is empty/missing (see §3.3)
}
```

Station object: `{"code":"NDLS","name":"New Delhi"}`
Train object: `{"number":"12951","name":"New Delhi Tejas Rajdhani Express","fromStnCode":"MMCT","toStnCode":"NDLS"}`
(`number` is a string — leading zeros preserved, e.g. `"00961"`.)

```bash
$ curl -s "https://whereismytrain.org.in/api/search.php?q=NDLS&type=station"
{"success":true,"data":[{"code":"NDLS","name":"New Delhi"}],"total":1,"query":"ndls"}

$ curl -s "https://whereismytrain.org.in/api/search.php?q=12951&type=train"
{"success":true,"data":[{"number":"12951","name":"New Delhi Tejas Rajdhani Express","fromStnCode":"MMCT","toStnCode":"NDLS"}],"total":1,"query":"12951"}

$ curl -s "https://whereismytrain.org.in/api/search.php?q=zzz&type=station"
{"success":true,"data":[],"total":0,"query":"zzz"}
```

### 3.3 Empty-`q` behaviour (also reveals dataset size)

Missing/empty `q` returns the first `limit` rows of the table in dataset
order, the **true** table count as `total`, and — bug — **omits the `query` key**:

```bash
$ curl -s "https://whereismytrain.org.in/api/search.php?q=&type=station&limit=2"
{"success":true,"data":[{"code":"0PG-D","name":"Gede Darshana Zero Point"},{"code":"AA","name":"Ataria"}],"total":10039}

$ curl -s "https://whereismytrain.org.in/api/search.php?q=&type=train&limit=2"
{"success":true,"data":[{"number":"00961",…},{"number":"00962",…}],"total":13838}

$ curl -s "https://whereismytrain.org.in/api/search.php?limit=2"   # combined
{"success":true,"data":[{"code":"0PG-D",…},{"number":"00961",…}],"total":23877}
```

So: **10,039 stations + 13,838 trains = 23,877 rows** (matches the sitemap's
13,838 `/status/…` URLs exactly).

### 3.4 The `total` bug (non-empty `q`)

For non-empty `q`, `total` is **not** a true count. Empirically, per entity
type: `total ≈ min(true_matches, 2 × limit)`.

| Request | returned | `total` | true matches |
|---|---:|---:|---:|
| `q=delhi&type=station` (default limit 10) | 10 | 12 | 12 |
| `q=delhi&type=station&limit=5` | 5 | 10 | 12 |
| `q=delhi&type=station&limit=100` | 12 | 12 | 12 |
| `q=raj&type=train` | 10 | 20 | 320 |
| `q=raj&type=train&limit=2` | 2 | 4 | 320 |
| `q=raj&type=train&limit=100` | 100 | 200 | 320 |
| `q=raj&type=train&limit=1000` | 320 | 320 | 320 |
| `q=raj&type=station&limit=100` | 100 | 114 | 114 |
| `q=jn&type=station&limit=1000` | 743 | 743 | 743 |

Combined mode sums the two capped per-type totals
(`q=raj&limit=100` → 314 = 114 stations + 200 capped-train; `limit=1000` →
434 = 114 + 320). **Workaround for a true count: pass a large `limit`**
(no cap observed) and use `len(data)`.

### 3.5 Matching & ordering quirks

- Matching is substring, not prefix: `q=2951&type=train` → `12951, 22951, 52951`;
  `q=delhi&type=station` includes `ANDI` (Adarsh Nagar **Delhi**) and `NDLS`
  (New **Delhi**); `q=raj&type=train` includes `07523 Kakinada Port - Rajahmundry …`.
- Internally it behaves like several passes (code-prefix, code-substring,
  name-substring). At `limit=1000`, `q=jn&type=station` orders as:
  `JN, JNA, JNCV, …` (code prefix) → `AJJN, AJN, AJNI, …` (code contains)
  → then name matches alphabetically (`ABO, ABP, ABS, …`).
- **Ordering is not stable across `limit` values** (no `ORDER BY` evidence):
  `q=raj&type=station&limit=3` → `AJM, ANE, ARPR`, but
  `…&limit=100` starts `RAJP, GP, RAGM, …`. The frontend's default `limit=10`
  ordering is what users see; treat order as unspecified.
- Combined mode (unused by the site) interleaves blocks unpredictably:
  default `q=raj` → 1 station + 9 trains; `&limit=100` → 55 stations + 45
  trains (stations first). Don't build on it.
- Malformed params: `q[]=x` or `type[]=x` → **HTTP 500, empty body** (PHP
  fatal on array `trim`/`strtolower` presumably). SQLi-shaped input
  (`' OR '1'='1`) → **HTTP 403 `Forbidden`** from the Hostinger edge WAF
  (plain text, not JSON); a lone `'` query is fine and returns 0 matches.

---

## 4. Find Trains (station → station)

### 4.1 User flow

1. Type in **From** / **To** (desktop and mobile copies are synced). Each
   keystroke (≥1 char, trimmed, 300 ms debounce) calls
   `/api/search.php?q=…&type=station` and renders a dropdown:
   bold station **name**, dim code beneath. Clicking sets the visible text to
   `"New Delhi (NDLS)"` and the hidden field `#search-from-val` / `#search-to-val`
   to the **code**. (Quirk: after a selection, manually retyping text does not
   clear the hidden code until the field is emptied — Search can use a stale code.)
2. **Swap** button exchanges both visible texts and hidden codes. **×** buttons
   clear a field.
3. **Search** (`executeSearch()`): if either hidden code is empty → red inline
   error *"Please select both stations"* for 3 s, no navigation. Otherwise
   full-page navigation to `/trains/{FROM}-to-{TO}`.
4. Server (`index.php?from=&to=`) looks up station names for the title/hidden
   fields and renders all matching trains as HTML cards. Unknown codes still
   return **200** with the code echoed as its own name
   (*"Trains between XXXX (XXXX) and YYYY (YYYY)"*) and an empty result list —
   there is no explicit "no trains found" message (same for From = To).

### 4.2 What the query means

All trains whose **stoppage sequence contains From before To** (directional;
intermediate pairs included). E.g. `/trains/ST-to-BRC` (Surat→Vadodara)
returns 192 trains including through-trains like `12951 MMCT→NDLS`, and does
**not** return the reverse `12952`. `/trains/NDLS-to-MMCT` returns 33.
Cards are **sorted ascending by departure time at the From station**
(`00:03 … 23:53` verified).

### 4.3 Card fields (SSR HTML — there is no JSON version)

Each card is a `<div onclick="saveToHistoryAndRedirect('12904','Golden Temple Mail')">`:

| Displayed | Meaning | Caveat |
|---|---|---|
| Number badge + name | train number/name | Clicking the card saves to history (§6.1) and navigates to `/status/…` |
| Type pill | e.g. `Superfast` / `Express` / `Special Express` | Dataset badge, unreliable: Rajdhani `12951` is labelled merely `Express` |
| `ASR → BDTS` line; green/red times | train's **origin → destination** codes; departure at *From*, arrival at *To* | **Label bug:** the codes under the times are always origin/destination, even though the times are at the requested stations. `12951` on ST→BRC shows `19:48 MMCT / 21:06 NDLS` — those are the Surat departure and Vadodara arrival. |
| Calendar row | `Daily` if the train runs all 7 days | **Non-daily trains render an empty string** (172 Daily / 20 blank in the ST→BRC sample; e.g. `12450 Goa Sampark Kranti` shows nothing) — running days are effectively not shown. |
| Purple `C` box + class list | classes offered, e.g. `1A 2A 3A SL GEN PWD`, `3E`, `CC 2S …` | The `C` icon is hardcoded on every card; 23/192 sampled cards have an empty class list. This is a static dataset field — **not** live availability. |

There are **no filters**: no journey date, quota, class, or departure-window
parameters exist in the URL or the SSR query.

---

## 5. Track Train (live running status)

### 5.1 User flow

1. Type in the Track field: autocomplete calls
   `/api/search.php?q=…&type=train`; rows show bold **number**, dim name.
   Clicking fills the input (`"12951 - New Delhi Tejas Rajdhani Express"`) and
   hidden `#track-train-val`, but does not navigate.
2. **Track Train** (`executeTracking()`): uses the hidden number; if none was
   selected it falls back to the first `/\d{4,6}/` match in the raw text —
   so typing `12951 New Delhi…` manually works, typing a name with no number
   shows *"Please enter a valid train number"* (3 s). It then saves history
   and navigates to `/status/{number}-{slug}` where `slug = slugify(name)`
   (lowercase, non-word chars removed, whitespace runs → `-`). The slug is
   cosmetic: `/status/12951`, `/status/12951-anything` serve identically.
3. Recent-search rows and Find-Trains cards navigate immediately via the same
   `saveToHistoryAndRedirect()`.

### 5.2 Server rendering

`index.php?trainNo={4–6 digits}` (exact string match, leading zeros matter)
renders, inside the "track" tab:

- Header card: `{source station name} → {destination name}`, `Source:` /
  `Destination:` codes (from the trains dataset).
- Summary card: the static text **"Status is being updated…"** (hardcoded —
  present in every sample, even completed/on-time trains and in Hindi mode),
  `Last Updated: {time}` (per-train upstream timestamp, **no date, no
  timezone**), and a headline delay pill (`15min Late`, `1hr 51min Late`,
  `5min Early`, `On Time`).
- **Journey Timeline**: one card per stop *from origin up to the current
  (last-reported) station only* — future stops are **not** shown. Each card:
  - station `Name (CODE)`, platform pill `• PF {n}` when known;
  - per-stop delay pill (`…min Late` red / `…min Early` green / `On Time`);
  - `ARRIVAL` / `DEPARTURE`: large = actual/expected time, small grey =
    scheduled time (when it differs);
  - colour coding: past stops green-tinted, current stop blue-tinted, origin grey.
- **Bug:** the current/last station card is rendered **twice** at the end of
  the timeline (the loop includes it, then a "current location" card repeats
  it — the repeat lacks the departure block). Verified on `12951` (Kota Jn ×2),
  `12952` (Borivali ×2), `12345` (Kamakhya ×2), `00961` (Phulad ×2).
- A floating **refresh button** does `window.location.reload()` — the only
  refresh mechanism. There is no polling (`setInterval` exists only for the
  header clock), no websocket/SSE, and no JSON endpoint for status.
- The JS auto-scrolls to `#train-icon`, but no element with that id is
  rendered (dead code).

Example (abridged, `12951` as served 14 Dec 2026):

```
Mumbai Ctrl → New Delhi        Source: MMCT   Destination: NDLS
Status is being updated…  Last Updated: 08:56:07 AM        [15min Late]
Journey Timeline
  Mumbai Ctrl (MMCT) •PF1        ARR 05:00 PM        DEP 05:00 PM
  Borivali (BVI) •PF6  14min Late ARR 05:34 PM (05:20 PM)  DEP 05:44 PM (05:22 PM)
  Surat (ST) •PF1       13min Late ARR 07:56 PM (07:43 PM)  DEP 08:04 PM (07:48 PM)
  Vadodara Jn (BRC) …  Ratlam Jn (RTM) …  Nagda Jn (NAD) …
  Kota Jn (KOTA) •PF1   31min Late ARR 03:46 AM (03:15 AM)  DEP 03:20 AM
  Kota Jn (KOTA) •PF1   31min Late ARR 03:46 AM (03:15 AM)   ← duplicated
```

Failure mode: unknown number, or no run found in the live source →
still **HTTP 200**, timeline replaced by
*"Tracking Failed — Train not found or not scheduled in the last 7 days."*
(`99999`, `00001`, `012951` all behave this way, ~0.7–1.0 s vs ~0.25 s for hits,
suggesting a live upstream lookup attempt.)

### 5.3 Upstream live-status source — what is (not) known

- The site's FAQ claims: *"This tool uses data from IRCTC/NTES APIs"*;
  privacy page: *"Indian Railways API: To fetch real-time train information"*;
  meta description: *"using official Indian Railways data"*.
- **No upstream URL, key, or response is ever exposed to the browser** —
  status data reaches the page only as SSR HTML. From outside, per-request
  NTES fetch vs. a server-side sync into the DB cannot be distinguished;
  identical repeats seconds apart and preserved per-train `Last Updated`
  timestamps are consistent with either.
- Observed staleness risk: at probe time (~13:17 IST) `12952` (due MMCT 08:35)
  still showed current station Borivali with `Last Updated: 08:50:37 AM`, and
  `12951` (due NDLS 08:35) showed Kota Jn, `08:56:07 AM`. Treat displayed
  times as "last upstream update", not necessarily the train's true position.

---

## 6. Other functionality found

### 6.1 Recent searches (localStorage only)

`localStorage["trainSearchHistory"]` — array, newest first, de-duplicated by
train number, capped at 10:

```json
[{"trainNumber":"12951","trainName":"12951 New Delhi Tejas Rajdhani Express","searchedAt":1765720800000}]
```

Written by Track-Train submissions, Find-Trains card clicks, and
recent-search clicks — **station-pair searches are never saved**. Rendered
(max 5) in the Find-Trains tab's "Recent Searches" box (hidden on the
trains-between view) and in the Track field's focus dropdown (empty input).
"Clear" removes the key. Nothing is sent to the server.

### 6.2 Tabs, clock, language, misc UI

- **Tabs** (`switchTab('search'|'track')`) are client-side class toggles;
  the active tab is server-chosen per view (home → search, `/trains/…` →
  search, `/status/…` → track) via an injected `activeTabName`.
- **Clock** in the header shows browser-local `HH:MM`, refreshed every 60 s.
- **Hindi** (`?lang=hi`): server-side string swap for tab/button/label text,
  status labels (`अंतिम अपडेट`, `आगमन/प्रस्थान`, `प्लेटफार्म`, `…मिनट देरी`),
  and validation errors. Train/station names, the "Status is being updated…"
  string, and the home SEO paragraphs remain English.
- **Contact form is fake**: `onsubmit` prevents default and `alert()`s
  "Message sent successfully!" — no request is made. Real contact is
  `mailto:support@whereismytrain.org.in`.
- **Anti-inspection script**: blocks context menu, `F12`, Ctrl+Shift+I/J/C,
  Ctrl+U/S, and warns if DevTools is detected (skipped on localhost).
- Footer links: Home / Track Train (`/#track`) / Find Trains (`/#search`) —
  the `#` anchors have no JS effect; Contact, Sitemap, Privacy, Terms, Support.

### 6.3 SEO surface

- `<title>`/canonical per view; schema.org `WebApplication` + `FAQPage` JSON-LD
  (`SearchAction` target `/status/{search_term_string}`).
- The 13,838 `/status/{number}-{slug}` URLs and 12 `/trains/…` URLs in
  `sitemap.xml` are the programmatic-SEO inventory — they double as a
  complete train-number/name list (same order as the DB: `00961`, `00962`,
  `00112`, …).
- Home-page long-form text makes claims the app does not implement:
  live **map/GPS position, distance covered, seat availability, coach
  position, platform alerts** (platform *is* shown on the status timeline).
  No map library, coordinates, fare, PNR, booking, or notification code or
  endpoints were found anywhere in the served pages.

### 6.4 Not present (checked)

PNR status · ticket booking/redirection · seat availability · fare enquiry ·
coach position · station timetable · train schedule page (route) · live map ·
notifications/alerts · accounts/login · service worker · any other
`/api/*.php` endpoint (guessed names all 404, §2) · CORS · API keys.

---

## 7. Rebuilding a client against this site

**Autocomplete (supported, JSON):**

```bash
curl -s "https://whereismytrain.org.in/api/search.php?q=delhi&type=station"
curl -s "https://whereismytrain.org.in/api/search.php?q=12951&type=train&limit=1000"  # true total
python3 scripts/probe_search.py train raj --limit 1000
```

**Find Trains / Track Train (HTML scraping only):**

```bash
# trains between NDLS and MMCT — parse cards:
#   number/name from onclick="saveToHistoryAndRedirect('12952','…')",
#   type pill, route line, two times, days text, class list (see §4.3)
curl -s "https://whereismytrain.org.in/trains/NDLS-to-MMCT"

# live status — parse station cards: name (code), PF pill, delay pill,
# ARRIVAL/DEPARTURE big+small times; drop the duplicated final card;
# "Tracking Failed" ⇒ unknown/not in last 7 days
curl -s "https://whereismytrain.org.in/status/12951"
```

Caveats for reuse: no CORS/SLA/auth — treat as a public web UI, not an API
contract; `total` and ordering bugs (§3.4–3.5); card/timeline markup is
presentational and may change without notice; status can be stale (§5.3);
respect the site's terms (informational only, not affiliated with IRCTC /
Indian Railways) and avoid hammering the endpoints.

---

## 8. Probe log (key evidence, 14 Dec 2026)

| Probe | Result |
|---|---|
| `GET /` headers | 200, `x-powered-by: PHP/8.3.37`, Hostinger hcdn |
| Inline JS in all pages | single `fetch('/api/search.php?q='+…+'&type='+type)`; no other fetches |
| `search.php?q=NDLS&type=station` | `[{code:NDLS,name:New Delhi}]`, total 1 |
| `search.php?q=&type=station/train` | totals 10039 / 13838, no `query` key |
| `search.php?q=raj&type=train&limit=1000` | 320 rows, total 320 (vs 20 at default) |
| `search.php?type=(missing/invalid/blank/" station ")` | combined stations+trains |
| `search.php?q[]=x` | HTTP 500 empty body |
| `search.php?q=' OR '1'='1` | HTTP 403 `Forbidden` (edge WAF) |
| `OPTIONS`/`POST` to search.php | treated as GET (`$_GET` only); no CORS headers |
| `/trains/NDLS-to-MMCT` | 200, 33 cards, sorted by From-departure |
| `/trains/ST-to-BRC` | 200, 192 cards; `12951` shows Surat/Vadodara times labelled MMCT/NDLS |
| `/trains/XXXX-to-YYYY`, `/trains/NDLS-to-NDLS` | 200, empty list, code-as-name title |
| `/status/12951` (± slug, trailing `/`, `?trainNo=`) | identical timeline; current station duplicated; future stops absent |
| `/status/99999` | 200 "Tracking Failed … last 7 days", ~0.9 s |
| `/status/961`, `/status/12951x`, `/trains/NDLS` | 404 custom page |
| `?trainNo=12951&from=NDLS&to=MMCT` | status view wins |
| `?lang=hi` vs `HI`/`hi-IN`/`xx` | only exact `hi` translates |
| Guessed `/api/{trains,track,status,…}.php` | all 404 |
| `/sitemap.xml` | 13,854 locs (4 static + 12 trains + 13,838 status) |
| `/sw.js`, `/image.png` | 404 (manifest exists; og:image target missing) |
| Contact form submit | `alert()` only, no network request |
