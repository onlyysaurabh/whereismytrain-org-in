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
>   `/status/{trainNumber}` (slug optional; `/train/{trainNumber}` is a
>   byte-identical alias) → PHP renders a live-status timeline. The served
>   stoppage list is sometimes partial (ends at last reported station) and
>   sometimes the full route incl. expected future stops; the last served
>   stop is **always duplicated** as a final arrival-only card, and blue
>   cards show the *scheduled* departure as if actual. **No client polling**
>   — refreshing is a manual full-page reload.
> - Undocumented but real query param: `limit` on search.php (default `10`),
>   with a buggy `total` field (capped at `2 × limit` for non-empty `q`).
>   No maximum: `limit=999999` dumps all **13,838 trains** in one response.
> - Language is a server cookie, not just a param: exact `?lang=hi|en`
>   (re)sets `wimt_lang` (30 days, `Secure`, no `HttpOnly`); the cookie alone
>   then selects Hindi on the `index.php` views.
> - Dataset sizes (via empty-query totals): **10,039 stations, 13,838 trains**.
> - No PNR, booking, seat-availability, coach-position, map, fare, or
>   notification functionality exists, despite SEO/schema claims to the contrary.

---

## 1. Stack & architecture (evidence)

| Aspect | Evidence |
|---|---|
| Hosting | Hostinger `hpanel` / `hcdn` edge (`server: hcdn`, `platform: hostinger`, `panel: hpanel`, `x-hcdn-request-id: …-mum-edge*`). Plain `http://` → **301 to https** (path+query preserved) at the edge. The **`www.` host serves the same app with 200** (no redirect to apex; canonical tags still hardcode the apex). Brotli preferred when accepted (`content-encoding: br`, else gzip; `vary: Accept-Encoding`). Dynamic responses have **no `Cache-Control`/`ETag`/`Expires`** (`x-hcdn-cache-status: BYPASS`). Only security header: `content-security-policy: upgrade-insecure-requests` |
| Backend | **PHP 8.3.37** (`x-powered-by: PHP/8.3.37` on every dynamic response) |
| Entry point | Single front controller **`index.php`** serves home, Find-Trains and Track-Train views depending on `$_GET` (`trainNo`, `from`/`to`, `lang`) — bare `/index.php` ≡ `/`. `contact.php`, `privacy.php`, `terms.php` are separate pages. `sitemap.php` serves `sitemap.xml`. `api/search.php` is the only API file found. |
| Pretty URLs | `.htaccess`-style rewrites: `/trains/NDLS-to-MMCT`, `/status/12951-…` and its `/train/12951-…` alias, extensionless `/contact`, `/api/search` (all 200 without redirect). Query-string forms are the underlying truth (see §3). |
| Frontend | Vanilla JS inline in the HTML, no framework bundle, no external JS files. The main template script (~16 KB: tabs, autocomplete, history — §4–§6) is served **only on the three `index.php` views** (home / trains-between / status), with one server-injected var, `activeTabName` (`"search"` or `"track"`). Static pages (`contact`/`privacy`/`terms`) get only the anti-inspection script (§6.2). Tailwind CSS v4.3.3 compiled to `/assets/style.css` (28,896 bytes, `ETag`/`Last-Modified` present); font "Saira" from Google Fonts. A comment in the JS says *"matching original Next.js UI"* — the UI mimics an earlier Next.js version, but this deployment is plain PHP. There is **no HTML form element anywhere on the `index.php` views** (plain inputs/buttons; the only form on the site is the fake contact form, §6.2). |
| Data | Server-side database (inferred MySQL) with at least: stations (10,039), trains (13,838), stoppages/route sequence with scheduled times per stop — needed to answer "trains calling at A then B". Live status comes from an upstream claimed to be IRCTC/NTES (see §5.3). |
| Ads | Google AdSense loader (`ca-pub-8474843871532320`) + push call on **every** HTML page, but a filled ad slot (`1965107999`, `data-ad-format="auto"`) and the Monetag script (`cockygoodness.com/19/05/bd/1905bd…js`) appear **only on home and Find-Trains** — not on `/status/…`, `/contact`, `/privacy`, `/terms`. Monetag + `netpub_547bebfc…` verification meta tags are present on all pages. |
| i18n (+ cookie) | Server-side only, `index.php` views only. Exact `?lang=hi` or `?lang=en` selects the language **and** sets `Set-Cookie: wimt_lang=hi\|en; expires=+30d; Max-Age=2592000; path=/; secure` (no `HttpOnly`, no `SameSite`). With no valid param, cookie `wimt_lang=hi` (exact) alone selects Hindi; any other param value (`HI`, `hi-IN`, `en `, `xx`) is ignored and falls back to the cookie, setting no cookie. Repeated `lang` params: last wins (PHP `$_GET`). `contact.php`/`privacy.php`/`terms.php` and `search.php` ignore both param and cookie. |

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
└── "Track Train" / click a train card ──full page navigation──▶ GET /status/{number}[-{slug}]  (alias: /train/{number}[-{slug}], byte-identical)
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
| `/?lang=hi` / `?lang=en` | home, Hindi/English labels | 200 | Only exact lowercase `hi`/`en` counts (and sets the `wimt_lang` cookie, §1). SEO paragraphs stay English either way. |
| `/?trainNo={4–6 digits}` | status view | 200 | Same as `/status/…` (and `/train/…`). Value is **trimmed first**: `trainNo= 12951 ` works; leading zeros still significant (`012951` fails). Anything not matching 4–6 digits after trim (`12951abc`, `12951.0`, 3 or 7 digits, empty) → home view (200, no error). A well-formed but unknown number (`1295`, `99999`) → status view with generic title *Live Train Running Status of Train {n} ({n})* and *Tracking Failed* body. `trainNo[]=` → **HTTP 500, empty body**. |
| `/?from={CODE}&to={CODE}` | trains-between view | 200 | Same as `/trains/{FROM}-to-{TO}`. Either param missing → home. `trainNo` takes precedence over `from/to` **for the active tab/title**, but if both are present the trains-between cards are still SSR'd inside the (inactive) search tab — scrapers must key off the view, not card presence. `from[]=` → **HTTP 500, empty body**. |
| `/trains/{FROM}-to-{TO}` | `?from=&to=` | 200 | Codes case-insensitive (`ndls` works, title canonicalised). Optional trailing `/`. Extra suffix (`NDLS-to-MMCT-extra`) → 404. Hyphenated station codes (`0PG-D`) → **404** (rewrite regex only allows `[A-Za-z0-9]+` per code) but work via `?from=0PG-D&to=…`. Explicit `?from=&to=` GET params **override** the path codes. |
| `/trains/{FROM}` (no `-to-`) | — | 404 | Custom 404 page. |
| `/status/{4–6 digits}` | `?trainNo=` | 200 | Slug after `-` is **ignored** (`/status/12951-anything-xyz` works); bare number works too, optional trailing `/`. A trailing hyphen with empty slug (`/status/12951-`) → 404. `/status/12951x` → 404, `/status/961` (3 digits) → 404, `/status/1234567` (7 digits) → 404, `/status/abc` → 404, extra path segment → 404. Explicit `?trainNo=` overrides the path number. Leading zeros are significant: `/status/012951` → "Tracking Failed" (real train is `12951`; `00961` is a real 5-char number). |
| `/train/{4–6 digits}[-{slug}]` | `?trainNo=` | 200 | **Undocumented alias, byte-identical body to `/status/…`** (verified by body hash). Canonical link still points at `/status/{number}-{slug}`. Same digit/slug rules (`/train/12951x`, `/train/961` → 404). No sitemap entry, no internal links use it. |
| `/trains`, `/status`, `/train`, `/index.php/` | home view | 200 | Bare prefixes (and `index.php/` with trailing slash) fall through to the home view — byte-identical to `/`. But `/trains/{FROM}` without `-to-…` → 404. |
| `/contact`, `/privacy`, `/terms` | `contact.php` etc. | 200 | Static content pages. `.php` forms and trailing-slash forms also 200. |
| `/privacy-policy`, `/terms-of-service` | `privacy.php`, `terms.php` | 200 | Long-form aliases of `/privacy` and `/terms` (same body length); the pages' canonical links point at these long forms, while sitemap/footer links use the short forms. The `.php` spellings of the long forms (`/privacy-policy.php`) → 404. |
| `/sitemap.xml` | `sitemap.php` | 200 XML | 13,854 URLs: 4 static + 12 trains routes + 13,838 status pages (one per train). No `lastmod`; every URL has `changefreq`+`priority`. Status locs are whitespace-padded inside the loc element (trim when parsing). `/sitemap.php` serves the same XML. |
| `/ads.txt` | static | 200 text | Publisher lines for AdSense (`pub-8474843871532320`, DIRECT) and a reseller chain (vidcrunch/pmbmonetize names). |
| `/robots.txt` | static | 200 | `User-agent: * / Disallow:` (allow all) + sitemap pointer. |
| `/site.webmanifest` | static | 200 | PWA manifest (`display: standalone`, `start_url: /`, theme `#2563eb`, icons `/android-chrome-192x192.png` + `-512x512.png`, both exist) — **no service worker exists** (`/sw.js`, `/service-worker.js` → 404), so it is not installable/offline-capable in practice. |
| `/api/search.php` | JSON API | 200 | §3. `/api/search` (no extension, optional trailing `/`) also works. |
| anything else | — | 404 | Custom page *"This Page Does Not Exist"* (4,511 bytes). Includes guessed API paths: `/api/trains.php`, `/api/track.php`, `/api/status.php`, `/api/stations.php`, `/api/live.php`, `/api/train.php`, `/api/autocomplete.php`, `/api/suggest.php`, `/api/track`, `/api/live`, `/api/station`, `/trains.php`, `/status.php`, SEO-style guesses (`/schedule/12951`, `/route/12951`, `/station/NDLS`, `/pnr-status`, `/find-trains/…`) — all 404 (only `/train/…` of the style-guesses works). One oddity: bare `/api/trains` and `/api/trains/` return the Hostinger directory-forbidden **403** (a directory with no index exists there), while guessed files under it (`index.php`, `search.php`, …) → 404; no endpoint was found under it. `www.` host mirrors everything (200, apex canonicals). |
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
| `limit` | no | Page size, parsed like PHP `intval` (`2abc`→2, `10.9`→10, `abc`/negative→0 rows; `limit[]`→1). Default **10**. **No maximum**: `limit=999999` returns the whole table (13,838 trains in one ~0.2 s response) — the full dataset is harvestable in one call. Frontend never sends it. |
| anything else | — | Ignored (`page=2`, `foo=bar` have no effect). |

Method handling: the handler reads `$_GET` only and ignores the request
method entirely (`POST`/`PUT`/`OPTIONS` with a query string answer like
`GET`; `POST` with body params but no query string returns the empty-`q`
result; `HEAD` returns headers only). Repeated params follow PHP `$_GET`
semantics (**last wins**: `q=NDLS&q=MMCT` searches `mmct`). Whitespace-only
`q` trims to empty and takes the empty-`q` path (§3.3); PHP `trim` also
strips tabs/newlines at the ends.
There is **no authentication, no CORS headers** (`Access-Control-Allow-Origin`
absent even with an `Origin` header — cross-origin browser reads are blocked;
curl/server-side clients are fine), **no cache headers at all** (no
`Cache-Control`/`ETag`/`Expires`/`Last-Modified`) and no
rate-limit/`Retry-After` observed in probing. Responses are compact JSON
with PHP-default `\uXXXX` escaping of non-ASCII (a Hindi query is echoed
escaped and matches nothing — names are stored in English only).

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

Full dump: with a huge `limit` the *entire* table comes back in dataset
order — for trains the order (`00961`, `00962`, … `11633`) matches the
sitemap's `/status/…` order exactly, so the API alone can rebuild the
trains-with-origin/destination dataset (and, combined mode, stations too).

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
  fatal on array `trim`/`strtolower` presumably; `Content-Type` is already
  `application/json` on the 500). `limit[]=2` does **not** crash — it
  parses to limit 1 (total then caps at 2 per §3.4). SQLi-shaped input
  (`' OR '1'='1`) → **HTTP 403 `Forbidden`** from the Hostinger edge WAF
  (plain text, not JSON); a lone `'` query is fine and returns 0 matches.

---

## 4. Find Trains (station → station)

### 4.1 User flow

1. Type in **From** / **To**. The inline JS wires **five** `setupAutocomplete`
   instances: desktop + mobile From/To station fields (each pair synced
   keystroke-by-keystroke via a `syncInputId`, sharing one hidden code field)
   and the Track train field. Each keystroke (≥1 char after trim, 300 ms
   debounce) calls `/api/search.php?q=…&type=station` (no `limit` sent, so
   default 10) and renders a dropdown (`#search-from-suggest` etc.): bold
   station **name**, dim code beneath. Clicking sets both visible texts to
   `"New Delhi (NDLS)"` and the hidden field `#search-from-val` /
   `#search-to-val` to the **code**. (Quirk: after a selection, manually
   retyping text does not clear the hidden code until the field is trimmed
   empty — Search can use a stale code. Clearing to empty *does* clear it.)
   The fetch has **no `.catch`, no abort, no race guard** — a failed request
   fails silently, and a slow earlier response can overwrite a newer
   dropdown. Pressing **Enter does nothing** (no form, no key handler).
2. **Swap** button (`swapStations()`) exchanges both visible texts (desktop +
   mobile) and hidden codes. **×** buttons (`clearInputField(...)`) clear a
   field, its synced copy, its hidden code and show the input again focused.
3. **Search** (`executeSearch()`): if either hidden code is empty → red inline
   error in `#search-error-msg` *"Please select both stations"* for 3 s, no
   navigation. Otherwise full-page navigation to
   `/trains/{FROM}-to-{TO}` (codes `encodeURIComponent`-escaped).
4. Server (`index.php?from=&to=`) looks up station names for the title/hidden
   fields (visible inputs and `#search-from-val`/`#search-to-val` are
   prefilled SSR, so the form shows the current pair) and renders all
   matching trains as HTML cards inside the search tab. Unknown codes still
   return **200** with the code echoed as its own name
   (*"Trains between XXXX (XXXX) and YYYY (YYYY)"*) and an empty result list —
   there is no result count and no explicit "no trains found" message (same
   for From = To; the results container is simply empty).

### 4.2 What the query means

All trains whose **stoppage sequence contains From before To** (directional;
intermediate pairs included). E.g. `/trains/ST-to-BRC` (Surat→Vadodara)
returns 191 trains including through-trains like `12951 MMCT→NDLS`, and does
**not** return the reverse `12952`. `/trains/NDLS-to-MMCT` returns 33 and
the reverse `/trains/MMCT-to-NDLS` returns 32 (fresh 14 Dec counts; pairs
need not be symmetric). Card times are the *scheduled* departure at From
and arrival at To from the static stoppage dataset — e.g. `12951` on ST→BRC
shows `19:48`/`21:06`, exactly its scheduled Surat departure / Vadodara
arrival. Cards are **sorted ascending by departure time at the From
station** (`00:03 …` verified on NDLS↔MMCT and ST→BRC).

### 4.3 Card fields (SSR HTML — there is no JSON version)
Scraper anchor: cards are the divs whose `onclick` attribute calls
`saveToHistoryAndRedirect('{number}', '{name}')` (selector
`div[onclick*="saveToHistoryAndRedirect"]`); they carry no ids/data
attributes. [`scripts/probe_pages.py`](scripts/probe_pages.py) `trains`
subcommand extracts number/name/type/route/times/days/classes per card.
Structure per card: header row (number badge, name, type pill) → route
line → time row (green departure time left, red arrival time right,
gradient connector graphic between) → bottom row (calendar icon + days
text; purple `C` box + classes text).

Each card is a `<div onclick="saveToHistoryAndRedirect('12904','Golden Temple Mail')">`:

| Displayed | Meaning | Caveat |
|---|---|---|
| Number badge + name | train number/name | Clicking the card saves to history (§6.1) and navigates to `/status/…` |
| Type pill | e.g. `Superfast` / `Express` / `Special Express` | Dataset badge, unreliable: Rajdhani `12951` is labelled merely `Express` |
| `ASR → BDTS` line; green/red times | train's **origin → destination** codes; departure at *From*, arrival at *To* | **Label bug:** the codes under the times are always origin/destination, even though the times are at the requested stations. `12951` on ST→BRC shows `19:48 MMCT / 21:06 NDLS` — those are the Surat departure and Vadodara arrival. |
| Calendar row | `Daily` if the train runs all 7 days | **Non-daily trains render an empty string** (170 Daily / 21 blank in the fresh ST→BRC sample of 191; 25 Daily / 8 blank in NDLS→MMCT; e.g. `12450 Goa Sampark Kranti` shows nothing) — running days are effectively not shown. |
| Purple `C` box + class list | classes offered, e.g. `1A 2A 3A SL GEN PWD`, `3E`, `CC 2S …` | The `C` icon is hardcoded on every card; 24/191 ST→BRC cards (1/33 NDLS→MMCT) have an empty class list. This is a static dataset field — **not** live availability. |

There are **no filters**: no journey date, quota, class, or departure-window
parameters exist in the URL or the SSR query.

---

## 5. Track Train (live running status)

### 5.1 User flow

1. Type in the Track field: autocomplete calls
   `/api/search.php?q=…&type=train`; rows show bold **number**, dim name.
   Clicking fills the input (`"12951 - New Delhi Tejas Rajdhani Express"`) and
   hidden `#track-train-val`, but does not navigate.
2. **Track Train** (`executeTracking()`): uses the hidden `#track-train-val`
   number; if none was selected it falls back to the first `/\d{4,6}/` match
   in the raw text —
   so typing `12951 New Delhi…` manually works, typing a name with no number
   shows *"Please enter a valid train number"* in `#track-error-msg` (3 s).
   It then calls `saveToHistoryAndRedirect(train, rawInput)` and navigates to
   `/status/{number}-{slug}` where `slug = slugify(rawInput)` with the exact
   JS definition: lowercase, strip `[^\w\s-]`, collapse `[\s_-]+` to `-`,
   trim leading/trailing `-`. Note the slug is built from the *raw input
   text*, not the canonical train name — manual entry `12951 New Delhi…`
   slugs the typed text. The slug is cosmetic server-side:
   `/status/12951`, `/status/12951-anything` serve identically (but
   `/status/12951-` → 404). Enter key does nothing; there is no form.
3. Recent-search rows and Find-Trains cards navigate immediately via the same
   `saveToHistoryAndRedirect()`, which first writes localStorage history
   (§6.1) — with the *stored/card name* as the slug source, so the same train
   gets different URL slugs depending on entry path. The server ignores all
   of it and re-derives the canonical slug for its canonical link.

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
- **Journey Timeline**: one card per stop in the **served upstream stoppage
  list**, which differs per train — correcting an earlier version of this
  doc that claimed future stops are never shown:
  - *Partial lists* end at the last reported station: `12951` serves
    7 stops ending at Kota Jn (destination NDLS still ~5 stops away),
    `12952` ends at Borivali, `00961` serves 2 stops.
  - *Full lists* include every remaining stop with expected times:
    `22654` serves 31 stops (NZM→…→Kollam, future stops white with no
    delay pill), `12450` 16 stops, `12904` 34 stops.
  - The destination itself is frequently **not** a timeline card (lists end
    at the penultimate halt: Kollam before TVC, Borivali before BDTS/MMCT);
    whether that is upstream truncation or a server loop bound cannot be
    distinguished from outside.
  Each card:
  - station `Name (CODE)`, platform pill `• PF {n}` when known (missing at
    some reported stops, e.g. Hanspura on `22654`, Rohal Khurd on `12904`);
  - per-stop delay pill (`…min Late` red / `…min Early`/`On Time` green)
    when a delay is reported — future stops have none, and even the origin
    inconsistently shows `On Time` (`12904`, `12450`) or no pill at all
    (`12951`, `22654`);
  - `ARRIVAL` / `DEPARTURE`: large = actual (past) or expected (future)
    time, small grey beneath = scheduled time, shown when it differs
    (origin arrival=departure=scheduled, so no smalls there);
  - colour coding by card background: past stops green-tinted
    (`bg-green-50`), future/origin stops white, and **blue-tinted cards
    (`bg-blue-50`) where arrival is reported but departure is not** — see
    bug below. Blue is **not** a reliable "current station" marker: `12904`
    has three blue stops (Yamunanagar Jagadhri, Kota Jn, Ramganj Mandi) and
    `12450` two (NDLS, Kota Jn), long after the train passed them.
- **Bug 1 — blue-card departure is the scheduled time.** On a blue card the
  large DEPARTURE time is the *scheduled* departure with no small scheduled
  duplicate — it can precede the actual arrival (`12951` Kota Jn: ARR
  03:46 AM actual vs DEP 03:20 AM; `22654` Kota Jn: ARR 11:55 AM vs DEP
  10:40 AM). Scrapers must not read blue-card departures as actual/expected.
- **Bug 2 — last served stop is always rendered twice.** After the loop the
  template re-renders the **last served stoppage** as a final arrival-only
  card (same background/pill/platform, no departure block, no timeline
  line). It is *not* specifically the current station: on full lists it
  duplicates a **future** stop (`22654` Kollam Jn ×2, `12904` Borivali ×2),
  while on partial lists the last served stop happens to be the last
  reported one (`12951` Kota Jn ×2, `12952` Borivali ×2, `00961` Phulad ×2).
  Drop the final card when reconstructing the stoppage list (the parser in
  `scripts/probe_pages.py` flags it as `duplicate_last_card`).
- **Headline delay is a separate upstream summary and can disagree** with
  the per-stop pills: `12951` headline `15min Late` vs Kota Jn pill
  `31min Late`; `12904` headline `On Time` vs last reported stop
  `11min Early`. Other trains agree (`22654` `48min Late` = Hanspura pill;
  `12450` `59min Late` = Dhuankheri pill in a later fetch — it read
  `1hr Late` minutes earlier). Do not derive one from the other.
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

(That is a *partial-list* train. `22654` shows the contrast: 31 served
stops, white future stops with expected times down to Kollam Jn, a blue
Kota Jn mid-list whose DEP 10:40 AM is scheduled (ARR actual 11:55 AM),
and the duplicated final card is the future Kollam Jn, not the current
Hanspura. SSR form fields on this view: `#track-train-input` is prefilled
`{name} ({number})` and `#track-train-val` with the number — for an unknown
number the name falls back to `Train {number}`.)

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
- Observed staleness risk: at probe time (~13:26 IST) `12952` (due MMCT 08:35)
  still showed current station Borivali with `Last Updated: 08:50:37 AM`, and
  `12951` (due NDLS 08:35) showed Kota Jn, `08:56:07 AM` — identical across
  repeated fetches minutes apart, i.e. hours stale. Other trains were fresh
  (`22654` `01:31:24 PM`, `12450` `01:31:32 PM`, `12904` `01:31:43 PM` at
  fetch time, changing between fetches), so freshness is per-train/per-run,
  not a global cache age. Treat displayed times as "last upstream update",
  not necessarily the train's true position.

---

## 6. Other functionality found

### 6.1 Recent searches (localStorage only)

`localStorage["trainSearchHistory"]` — array, newest first, de-duplicated by
train number, capped at 10:

```json
[{"trainNumber":"12951","trainName":"12951 New Delhi Tejas Rajdhani Express","searchedAt":1765720800000}]
```

Written by Track-Train submissions, Find-Trains card clicks, and
recent-search clicks — **station-pair searches are never saved**. What lands
in `trainName` depends on the entry path: card clicks store the bare train
name (`Golden Temple Mail`), Track-button submissions store the *raw input
text* (`12951 - New Delhi Tejas Rajdhani Express` if picked from the
dropdown, or whatever was typed), and re-clicking a recent entry re-stores
its stored value. Corrupt JSON in the key is caught and treated as empty.

Rendered (max 5) in two places, both client-side from localStorage:

- the **"Recent Searches" box** (`#recent-searches-box`, inside the search
  tab). It is SSR'd with the `hidden` class on *all* `index.php` views;
  `renderRecentSearches()` unhides it when history is non-empty. (The JS
  contains a dead `var isSearchView = false; if (isSearchView) { … }`
  branch that never fires — the box is not actually suppressed on any view,
  including trains-between.)
- the **Track field's focus dropdown** (empty input): clicking a row fills
  input + hidden field *and immediately navigates* to that train's status.

"Clear" (`clearSearchHistory()`, in the box) removes the key and re-renders.
Nothing is sent to the server; the key survives only in this browser profile.

### 6.2 Tabs, clock, language, misc UI

- **Tabs** (`switchTab('search'|'track')`) are client-side class toggles;
  the active tab is server-chosen per view (home → search, `/trains/…` →
  search, `/status/…` → track) via an injected `activeTabName`.
- **Clock** in the header shows browser-local `HH:MM`, refreshed every 60 s.
- **Hindi**: server-side string swap for tab/button/label text, status labels
  (`अंतिम अपडेट`, `आगमन`/`प्रस्थान`, `प्लेटफार्म {n}`, delay pills rendered as
  `15मिनट देरी`), Source/Destination (`स्रोत:`/`गंतव्य:`), timeline heading
  (`यात्रा समयरेखा`), and validation errors. Train/station names, clock times,
  the "Status is being updated…" string, and the home SEO paragraphs remain
  English. Selection mechanics (param → `wimt_lang` cookie → fallback) are in
  §1; the header dropdown (`#lang-dropdown`) links to the view-preserving
  relative queries `?lang=en` / `?lang=hi` (with `from`/`to`/`trainNo`
  carried over on those views), and an outside click closes it. Hindi mode
  does **not** affect the JSON API, the contact/privacy/terms pages, or the
  404 page.
- **Contact form is fake**: the site's only form element — fields
  `#firstName`, `#lastName`, `#email`, `#subject` (select: Technical Issue /
  Feature Request / Data Accuracy Issue / General Feedback / Partnership
  Inquiry / Other), `#message` textarea, all `required` (native browser
  validation only, no `name` attributes). `onsubmit` calls
  `event.preventDefault()`, `alert('Message sent successfully! Thank you.')`
  and `this.reset()` — **no request is ever made**, nothing is stored.
  Real contact is `mailto:support@whereismytrain.org.in` (page also lists
  `tech@whereismytrain.org.in`) and claims a 24h response.
- **No analytics, one first-party cookie**: no Google Analytics/GTM or any
  other analytics script (no `gtag`, `dataLayer`, Matomo, Plausible, Sentry,
  Clarity, …) appears in any served page, despite the privacy page naming
  Google Analytics. The only first-party cookie the site sets is `wimt_lang`
  (§1). Third-party ad scripts (AdSense/Monetag, §1) set their own cookies
  in the browser as usual.
- **Anti-inspection script** (every HTML page): blocks context menu, `F12`,
  Ctrl/Cmd+Shift+I/J/C and Ctrl/Cmd+U/S (`preventDefault` only), and on
  resize warns `DevTools detection active.` to the console when the
  outer/inner window size difference exceeds 200 px (skipped on
  `localhost`/`127.0.0.1`). It does not block viewing source via menus or
  disable the network tab.
- Footer links: Home / Track Train (`/#track`) / Find Trains (`/#search`) —
  the `#` anchors have no JS effect; Contact, Sitemap, Privacy, Terms, Support.

### 6.3 SEO surface

- `<title>`/canonical per view; schema.org JSON-LD graph (`WebApplication`, `Organization`, `WebSite`,
  `BreadcrumbList`, `FAQPage`, plus a separate `WebPage` block whose `url`
  follows the current view)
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
- Leftovers/oddities: the `google-site-verification` meta is still the
  placeholder `your-google-verification-code`; `og:image`/`twitter:image`
  point at `/image.png` which 404s; the home page's "How to Use" steps link
  the text *where is my train* to a sister/external site,
  `https://atrainstatus.com` (the only external content link besides fonts,
  ads and `mailto:`); privacy/terms canonicals use the long-form aliases
  (`/privacy-policy`, `/terms-of-service`, §2) while footer/sitemap use the
  short forms.

### 6.4 Not present (checked)

PNR status · ticket booking/redirection · seat availability · fare enquiry ·
coach position · station timetable · train schedule page (route) · live map ·
notifications/alerts · accounts/login · service worker · analytics ·
Enter-key form submit (no form element on the `index.php` views) · any other
`/api/*.php` endpoint (guessed names all 404, §2; bare `/api/trains` is a
403 directory, §2) · CORS · API keys · server-side search history (history
is localStorage-only, §6.1). Present but easy to miss: `/train/{number}`
alias (§2), the `wimt_lang` cookie (§1), `www.` host and http→https 301 (§1).

---

## 7. Rebuilding a client against this site

**Autocomplete (supported, JSON):**

```bash
curl -s "https://whereismytrain.org.in/api/search.php?q=delhi&type=station"
curl -s "https://whereismytrain.org.in/api/search.php?q=12951&type=train&limit=1000"  # true total
curl -s "https://whereismytrain.org.in/api/search.php?q=&type=train&limit=999999"     # ALL 13,838 trains, one call
curl -s "https://whereismytrain.org.in/api/search.php?q=&type=station&limit=999999"   # ALL 10,039 stations, one call
python3 scripts/probe_search.py train raj --limit 1000
```

**Find Trains / Track Train (HTML scraping only)** — both views are SSR
inside the single `index.php` page (cards live in the search tab, timeline
in the track tab; when both `trainNo` and `from`/`to` are supplied both are
rendered, track tab active). Stdlib parser:
[`scripts/probe_pages.py`](scripts/probe_pages.py):

```bash
python3 scripts/probe_pages.py trains NDLS MMCT   # JSON array of cards
python3 scripts/probe_pages.py status 12951       # JSON timeline object
python3 scripts/probe_pages.py status 99999       # {"tracking_failed": true, ...}
```

Raw equivalents:

```bash
# trains between NDLS and MMCT — parse cards:
#   number/name from onclick="saveToHistoryAndRedirect('12952','…')",
#   type pill, route line, two times, days text, class list (see §4.3)
curl -s "https://whereismytrain.org.in/trains/NDLS-to-MMCT"

# live status (/train/12951 works identically) — parse station cards:
# name (code), PF pill, delay pill, ARRIVAL/DEPARTURE big+small times;
# drop the duplicated FINAL card (last served stop, not necessarily the
# current station — §5.2 Bug 2); blue-card DEPARTURE is scheduled time (§5.2);
# "Tracking Failed" ⇒ unknown/not in last 7 days
curl -s "https://whereismytrain.org.in/status/12951"
```

Caveats for reuse: no CORS/SLA/auth — treat as a public web UI, not an API
contract; `total` capping and unstable ordering (§3.4–3.5); card/timeline
markup is presentational (Tailwind classes) and may change without notice —
anchor on the `onclick` handler and the `ARRIVAL`/`DEPARTURE` labels, not
classes; timeline lists may be partial or full, blue-card departures are
scheduled times, and the final card is always a duplicate (§5.2); headline
delay, `Last Updated` freshness vary per train (§5.2–5.3); counts/times are
a living dataset (ST→BRC read 192 in an earlier probe, 191 later the same
day). Respect the site's terms (informational only, not affiliated with
IRCTC / Indian Railways) and avoid hammering the endpoints — the status
endpoint does a live upstream lookup per request (~0.3–0.9 s server time).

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
| `GET /train/12951` (±slug) | 200, body **byte-identical** to `/status/12951` (same SHA-256); `/train/961`, `/train/12951x` → 404 |
| `GET /trains` · `/status` · `/train` · `/index.php/` | 200 home view, byte-identical to `/` |
| `GET /privacy-policy`, `/terms-of-service` | 200 (aliases; canonicals point here); `…-policy.php`/`…-service.php` → 404 |
| `GET /api/trains` (+`/`) | 403 Hostinger directory page; `/api/trains/index.php` etc → 404 |
| `?lang=hi` / `?lang=en` responses | `Set-Cookie: wimt_lang=…; Max-Age=2592000; path=/; secure` (no `HttpOnly`) |
| `Cookie: wimt_lang=hi` on `/`, `/trains/…`, `/status/…` | Hindi without any param; invalid `?lang=xx` + that cookie → Hindi, no new cookie; cookie ignored by `/contact`, `/api/search.php` |
| `http://…` any path | 301 → https (path+query preserved); `https://www.…/` → 200 same app, apex canonicals |
| `Accept-Encoding: br,gzip` on `/` | `content-encoding: br`, `vary: Accept-Encoding`; dynamic responses: no cache headers, `x-hcdn-cache-status: BYPASS` |
| `search.php?q=&type=train&limit=999999` | all 13,838 trains in one response, order = sitemap order; `limit[]` → limit 1 |
| `search.php` repeated params / `PUT` / `POST`+qs | last-wins (`q=NDLS&q=MMCT` → `mmct`); any method answered from `$_GET`; `Origin:` gets no `Access-Control-Allow-Origin` |
| `/?trainNo= 12951 ` (spaces) | status view (trimmed); `12951abc`/`961`/7-digit → home; `99999` → status view *Tracking Failed*, generic title |
| `/?trainNo[]=12951`, `/?from[]=NDLS` | HTTP 500, empty body |
| `GET /status/22654`, `/status/12450`, `/status/12904` | **full** timelines incl. white future stops (31/16/34 served stops); final card duplicates last served (future) stop; multiple blue stops on `12904` (3) and `12450` (2), blue DEP = scheduled time |
| `GET /trains/ST-to-BRC` recount | 191 cards (earlier probe: 192), 170 `Daily` / 21 blank days, 24 empty class lists; NDLS→MMCT 33 vs MMCT→NDLS 32 |
| Hindi delay pill (`/status/12951?lang=hi`) | `15मिनट देरी`, `प्लेटफार्म`, `आगमन/प्रस्थान` — numbers/times stay Latin digits |
| Page script inventory | AdSense loader everywhere; filled ad-slot element + Monetag script only on home/trains-between; main JS only on `index.php` views; no analytics script anywhere |
