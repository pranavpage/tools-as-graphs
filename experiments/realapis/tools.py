"""69 real tools over 18 public, key-free APIs. Same spec shape as the Acme tools
({name, service, description, params}) plus a Python fn(args) -> JSON-able result.

HTTP: a generic client name (no personal data), a per-host throttle, and an on-disk cache of successful
responses (so every condition in an experiment sees the same data and APIs aren't hammered)."""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

import httpx


# ---------------------------------------------------------------- HTTP
UA = "tools-as-graphs-research/0.1 (public-API benchmark; no personal data)"
CACHE = Path(__file__).resolve().parent / ".cache"
MIN_GAP = {"nominatim.openstreetmap.org": 1.1, "api.github.com": 1.0, "export.arxiv.org": 3.0,
           "api.coingecko.com": 2.0}
_last: dict[str, float] = {}
_lock = threading.Lock()
_host_locks: dict[str, threading.Lock] = {}


class ApiError(Exception):
    pass


def _key(method, url, params, body):
    return hashlib.sha256(json.dumps([method, url, params, body], sort_keys=True, default=str).encode()).hexdigest()


def request(method: str, url: str, params: dict | None = None, body=None, as_text: bool = False):
    params = {k: v for k, v in (params or {}).items() if v is not None}
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{_key(method, url, params, body)}.json"
    if f.exists():
        return json.loads(f.read_text())["data"]
    host = urlparse(url).netloc
    with _lock:
        hl = _host_locks.setdefault(host, threading.Lock())
    with hl:
        gap = MIN_GAP.get(host, 0.2)
        wait = _last.get(host, 0) + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            r = httpx.request(method, url, params=params, json=body, timeout=25, follow_redirects=True,
                              headers={"User-Agent": UA, "Accept": "application/json, application/atom+xml, */*"})
        except httpx.HTTPError as e:
            raise ApiError(f"{host} unreachable: {type(e).__name__}") from e
        finally:
            _last[host] = time.time()
    if r.status_code == 404:
        raise ApiError(f"not found ({host})")
    if r.status_code in (403, 429):
        raise ApiError(f"{host} rate limit or access denied (HTTP {r.status_code}); try again later")
    if r.status_code >= 400:
        raise ApiError(f"{host} returned HTTP {r.status_code}: {r.text[:200]}")
    data = r.text if as_text else r.json()
    f.write_text(json.dumps({"url": str(r.url), "data": data}))
    return data


def get(url, params=None, as_text=False):
    return request("GET", url, params, None, as_text)


def post(url, body):
    return request("POST", url, None, body)


# ---------------------------------------------------------------- tools
TOOLS: list[dict] = []


def P(name, type_="string", desc="", required=True, enum=None):
    d = {"name": name, "type": type_, "description": desc, "required": required}
    if enum:
        d["enum"] = enum
    return d


def tool(service, description, *params):
    def deco(fn):
        TOOLS.append({"name": fn.__name__, "service": service, "description": description,
                      "params": list(params), "fn": fn})
        return fn
    return deco


def _clip(s, n=600):
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))).strip()
    return s if len(s) <= n else s[:n] + "…"


def _n(a, k, d, lo=1, hi=20):
    try:
        return max(lo, min(hi, int(a.get(k, d))))
    except (TypeError, ValueError):
        return d


# ---------------------------------------------------------------- Wikipedia
WP = "https://en.wikipedia.org/w/api.php"


@tool("wikipedia", "Search English Wikipedia for pages matching a query. Returns titles and snippets.",
      P("query", desc="Search text"), P("limit", "integer", "Max results (default 5)", False))
def wikipedia_search(a):
    r = get(WP, {"action": "query", "list": "search", "srsearch": a["query"], "srlimit": _n(a, "limit", 5), "format": "json"})
    return [{"title": x["title"], "snippet": _clip(x["snippet"], 200)} for x in r["query"]["search"]]


@tool("wikipedia", "Get the lead summary of a Wikipedia page by its exact title.", P("title", desc="Page title"))
def wikipedia_get_summary(a):
    r = get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{a['title'].replace(' ', '_')}")
    return {"title": r.get("title"), "description": r.get("description"), "summary": _clip(r.get("extract"), 1200),
            "url": r.get("content_urls", {}).get("desktop", {}).get("page")}


@tool("wikipedia", "List the section headings of a Wikipedia page.", P("title", desc="Page title"))
def wikipedia_get_sections(a):
    r = get(WP, {"action": "parse", "page": a["title"], "prop": "sections", "format": "json"})
    if "error" in r:
        raise ApiError(r["error"].get("info", "page not found"))
    return [{"index": s["index"], "heading": _clip(s["line"], 100)} for s in r["parse"]["sections"]]


@tool("wikipedia", "Get the plain text of one section of a Wikipedia page (index from wikipedia_get_sections).",
      P("title", desc="Page title"), P("section_index", "integer", "Section index"))
def wikipedia_get_section_text(a):
    r = get(WP, {"action": "parse", "page": a["title"], "section": a["section_index"], "prop": "text", "format": "json"})
    if "error" in r:
        raise ApiError(r["error"].get("info", "page not found"))
    return {"text": _clip(r["parse"]["text"]["*"], 2500)}


@tool("wikipedia", "Historical events that happened on a given month and day (Wikipedia 'On this day').",
      P("month", "integer", "1-12"), P("day", "integer", "1-31"))
def wikipedia_on_this_day(a):
    r = get(f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/events/{int(a['month']):02d}/{int(a['day']):02d}")
    return [{"year": e.get("year"), "text": _clip(e.get("text"), 200)} for e in r.get("events", [])[:10]]


@tool("wikipedia", "Daily page views of a Wikipedia article over the last N days.",
      P("title", desc="Page title"), P("days", "integer", "Number of days (default 7)", False))
def wikipedia_page_views(a):
    end = dt.date.today() - dt.timedelta(days=1)
    start = end - dt.timedelta(days=_n(a, "days", 7, 1, 60) - 1)
    r = get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
            f"{a['title'].replace(' ', '_')}/daily/{start:%Y%m%d}/{end:%Y%m%d}")
    return [{"date": i["timestamp"][:8], "views": i["views"]} for i in r.get("items", [])]


# ---------------------------------------------------------------- arXiv
def _arxiv(params):
    x = get("https://export.arxiv.org/api/query", params, as_text=True)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in ET.fromstring(x).findall("a:entry", ns):
        out.append({"id": e.findtext("a:id", "", ns).rsplit("/abs/", 1)[-1], "title": _clip(e.findtext("a:title", "", ns), 200),
                    "published": e.findtext("a:published", "", ns)[:10],
                    "authors": [au.findtext("a:name", "", ns) for au in e.findall("a:author", ns)][:5],
                    "abstract": _clip(e.findtext("a:summary", "", ns), 400)})
    return out


@tool("arxiv", "Search arXiv papers by keywords. sort_by 'submittedDate' gives the newest first.",
      P("query", desc="Keywords"), P("max_results", "integer", "Default 5", False),
      P("sort_by", desc="relevance or submittedDate", required=False, enum=["relevance", "submittedDate"]))
def arxiv_search(a):
    phrase = a["query"].replace('"', " ").strip()
    q = f'all:"{phrase}"' if " " in phrase else f"all:{phrase}"  # exact phrase, not any-of-the-words
    return _arxiv({"search_query": q, "max_results": _n(a, "max_results", 5),
                   "sortBy": a.get("sort_by", "relevance"), "sortOrder": "descending"})


@tool("arxiv", "Get one arXiv paper by its id (e.g. 2401.01234).", P("arxiv_id", desc="arXiv id"))
def arxiv_get_paper(a):
    r = _arxiv({"id_list": a["arxiv_id"]})
    if not r:
        raise ApiError("not found")
    return r[0]


@tool("arxiv", "Newest papers in an arXiv category (e.g. cs.CL, cs.LG, cs.IR, quant-ph).",
      P("category", desc="arXiv category code"), P("max_results", "integer", "Default 5", False))
def arxiv_list_recent(a):
    return _arxiv({"search_query": f"cat:{a['category']}", "max_results": _n(a, "max_results", 5),
                   "sortBy": "submittedDate", "sortOrder": "descending"})


@tool("arxiv", "arXiv papers by an author name.", P("author", desc="Author name"),
      P("max_results", "integer", "Default 5", False))
def arxiv_search_by_author(a):
    return _arxiv({"search_query": f"au:{a['author']}", "max_results": _n(a, "max_results", 5),
                   "sortBy": "submittedDate", "sortOrder": "descending"})


# ---------------------------------------------------------------- Hacker News
HN = "https://hacker-news.firebaseio.com/v0"


def _hn_items(ids, n):
    out = []
    for i in ids[:n]:
        it = get(f"{HN}/item/{i}.json") or {}
        out.append({"id": i, "title": it.get("title"), "score": it.get("score"), "by": it.get("by"),
                    "comments": it.get("descendants"), "url": it.get("url")})
    return out


def _hn_list(kind):
    def fn(a):
        return _hn_items(get(f"{HN}/{kind}.json"), _n(a, "limit", 5, 1, 15))
    return fn


for _kind, _desc in [("topstories", "Current top stories on Hacker News."), ("newstories", "Newest stories on Hacker News."),
                     ("beststories", "Best-rated recent stories on Hacker News."), ("askstories", "Latest Ask HN posts."),
                     ("showstories", "Latest Show HN posts.")]:
    _f = _hn_list(_kind)
    _f.__name__ = "hn_" + _kind.replace("stories", "_stories")
    tool("hackernews", _desc, P("limit", "integer", "Default 5", False))(_f)


@tool("hackernews", "Get one Hacker News item (story or comment) by id.", P("item_id", "integer", "Item id"))
def hn_get_item(a):
    it = get(f"{HN}/item/{a['item_id']}.json")
    if not it:
        raise ApiError("not found")
    return {k: (_clip(v, 800) if k == "text" else v) for k, v in it.items() if k != "kids"} | {"n_kids": len(it.get("kids", []))}


@tool("hackernews", "Get a Hacker News user's profile.", P("username", desc="HN username"))
def hn_get_user(a):
    u = get(f"{HN}/user/{a['username']}.json")
    if not u:
        raise ApiError("not found")
    return {"id": u["id"], "karma": u.get("karma"), "created": u.get("created"), "about": _clip(u.get("about"), 300)}


@tool("hackernews", "Search Hacker News stories or comments by keyword (Algolia), optionally only from the last N days.",
      P("query", desc="Keywords"), P("tags", desc="story or comment (default story)", required=False, enum=["story", "comment"]),
      P("since_days", "integer", "Only items from the last N days", False), P("limit", "integer", "Default 5", False))
def hn_search(a):
    p = {"query": a["query"], "tags": a.get("tags", "story"), "hitsPerPage": _n(a, "limit", 5)}
    if a.get("since_days"):
        p["numericFilters"] = f"created_at_i>{int(dt.datetime.now().timestamp()) - 86400 * int(a['since_days'])}"
    r = get("https://hn.algolia.com/api/v1/search_by_date" if a.get("since_days") else "https://hn.algolia.com/api/v1/search", p)
    return [{"id": h["objectID"], "title": h.get("title") or _clip(h.get("comment_text"), 150), "points": h.get("points"),
             "comments": h.get("num_comments"), "created": h.get("created_at", "")[:10], "url": h.get("url")} for h in r["hits"]]


@tool("hackernews", "Top-level comments of a Hacker News story.", P("item_id", "integer", "Story id"),
      P("limit", "integer", "Default 5", False))
def hn_get_comments(a):
    r = get(f"https://hn.algolia.com/api/v1/items/{a['item_id']}")
    return [{"by": c.get("author"), "text": _clip(c.get("text"), 300)} for c in r.get("children", [])[:_n(a, "limit", 5)]]


# ---------------------------------------------------------------- GitHub (public, unauthenticated)
GH = "https://api.github.com"


@tool("github_public", "Search public GitHub.com repositories (open source) (sorted by stars by default).", P("query", desc="Search text"),
      P("sort", desc="stars, updated or best-match", required=False, enum=["stars", "updated", "best-match"]),
      P("limit", "integer", "Default 5", False))
def gh_search_repos(a):
    s = a.get("sort", "stars")
    r = get(f"{GH}/search/repositories", {"q": a["query"], "sort": None if s == "best-match" else s, "per_page": _n(a, "limit", 5)})
    return [{"full_name": x["full_name"], "stars": x["stargazers_count"], "description": _clip(x["description"], 200),
             "language": x["language"], "updated": x["pushed_at"][:10]} for x in r["items"]]


@tool("github_public", "Get a public GitHub repository's details.", P("owner"), P("repo"))
def gh_get_repo(a):
    x = get(f"{GH}/repos/{a['owner']}/{a['repo']}")
    return {"full_name": x["full_name"], "stars": x["stargazers_count"], "forks": x["forks_count"],
            "open_issues": x["open_issues_count"], "license": (x.get("license") or {}).get("spdx_id"),
            "description": _clip(x["description"], 300), "pushed": x["pushed_at"][:10], "default_branch": x["default_branch"]}


@tool("github_public", "List a repository's releases, newest first.", P("owner"), P("repo"), P("limit", "integer", "Default 5", False))
def gh_list_releases(a):
    r = get(f"{GH}/repos/{a['owner']}/{a['repo']}/releases", {"per_page": _n(a, "limit", 5)})
    return [{"tag": x["tag_name"], "name": x["name"], "published": (x["published_at"] or "")[:10]} for x in r]


@tool("github_public", "Get a repository's latest release.", P("owner"), P("repo"))
def gh_get_latest_release(a):
    x = get(f"{GH}/repos/{a['owner']}/{a['repo']}/releases/latest")
    return {"tag": x["tag_name"], "name": x["name"], "published": (x["published_at"] or "")[:10], "notes": _clip(x["body"], 600)}


@tool("github_public", "Top contributors of a repository.", P("owner"), P("repo"), P("limit", "integer", "Default 5", False))
def gh_list_contributors(a):
    r = get(f"{GH}/repos/{a['owner']}/{a['repo']}/contributors", {"per_page": _n(a, "limit", 5)})
    return [{"login": x["login"], "contributions": x["contributions"]} for x in r]


@tool("github_public", "Recent open issues of a repository.", P("owner"), P("repo"), P("limit", "integer", "Default 5", False))
def gh_list_issues(a):
    r = get(f"{GH}/repos/{a['owner']}/{a['repo']}/issues", {"state": "open", "per_page": _n(a, "limit", 5)})
    return [{"number": x["number"], "title": x["title"], "created": x["created_at"][:10]} for x in r]


# ---------------------------------------------------------------- Open-Meteo (weather)
@tool("weather", "Find a city's coordinates and country (Open-Meteo geocoding).", P("name", desc="City name"),
      P("count", "integer", "Default 3", False))
def weather_geocode(a):
    r = get("https://geocoding-api.open-meteo.com/v1/search", {"name": a["name"], "count": _n(a, "count", 3, 1, 10)})
    return [{"name": x["name"], "country": x.get("country"), "country_code": x.get("country_code"), "latitude": x["latitude"],
             "longitude": x["longitude"], "timezone": x.get("timezone")} for x in r.get("results", [])]


@tool("weather", "Daily weather forecast (max/min temperature, precipitation, wind) for coordinates, up to 16 days.",
      P("latitude", "number"), P("longitude", "number"), P("days", "integer", "Default 7", False))
def weather_forecast(a):
    r = get("https://api.open-meteo.com/v1/forecast", {"latitude": a["latitude"], "longitude": a["longitude"], "timezone": "auto",
            "forecast_days": _n(a, "days", 7, 1, 16),
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max"})
    d = r["daily"]
    return [{"date": t, "max_c": d["temperature_2m_max"][i], "min_c": d["temperature_2m_min"][i],
             "precip_mm": d["precipitation_sum"][i], "wind_kmh": d["wind_speed_10m_max"][i]} for i, t in enumerate(d["time"])]


@tool("weather", "Current weather at coordinates.", P("latitude", "number"), P("longitude", "number"))
def weather_current(a):
    r = get("https://api.open-meteo.com/v1/forecast", {"latitude": a["latitude"], "longitude": a["longitude"],
            "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code", "timezone": "auto"})
    return r["current"]


@tool("weather", "Hourly temperature and precipitation for the next N hours at coordinates.",
      P("latitude", "number"), P("longitude", "number"), P("hours", "integer", "Default 24", False))
def weather_hourly(a):
    r = get("https://api.open-meteo.com/v1/forecast", {"latitude": a["latitude"], "longitude": a["longitude"], "timezone": "auto",
            "hourly": "temperature_2m,precipitation", "forecast_hours": _n(a, "hours", 24, 1, 72)})
    h = r["hourly"]
    return [{"time": t, "temp_c": h["temperature_2m"][i], "precip_mm": h["precipitation"][i]} for i, t in enumerate(h["time"])][::3]


@tool("weather", "Air quality forecast (European AQI, PM2.5, PM10) for coordinates over the next days.",
      P("latitude", "number"), P("longitude", "number"), P("days", "integer", "Default 3", False))
def weather_air_quality(a):
    r = get("https://air-quality-api.open-meteo.com/v1/air-quality", {"latitude": a["latitude"], "longitude": a["longitude"],
            "hourly": "european_aqi,pm2_5,pm10", "forecast_days": _n(a, "days", 3, 1, 5), "timezone": "auto"})
    h = r["hourly"]
    days = {}
    for i, t in enumerate(h["time"]):
        d = days.setdefault(t[:10], {"date": t[:10], "max_aqi": 0, "max_pm2_5": 0})
        d["max_aqi"] = max(d["max_aqi"], h["european_aqi"][i] or 0)
        d["max_pm2_5"] = max(d["max_pm2_5"], h["pm2_5"][i] or 0)
    return list(days.values())


@tool("weather", "Historical daily weather for coordinates between two dates (YYYY-MM-DD).",
      P("latitude", "number"), P("longitude", "number"), P("start_date"), P("end_date"))
def weather_historical(a):
    r = get("https://archive-api.open-meteo.com/v1/archive", {"latitude": a["latitude"], "longitude": a["longitude"],
            "start_date": a["start_date"], "end_date": a["end_date"], "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
            "timezone": "auto"})
    d = r["daily"]
    return [{"date": t, "max_c": d["temperature_2m_max"][i], "min_c": d["temperature_2m_min"][i],
             "precip_mm": d["precipitation_sum"][i]} for i, t in enumerate(d["time"])][:31]


# ---------------------------------------------------------------- Frankfurter (ECB exchange rates)
FX = "https://api.frankfurter.dev/v1"


@tool("currency", "Latest exchange rates from a base currency (ECB data).", P("base", desc="ISO code, e.g. USD"),
      P("symbols", desc="Comma-separated target codes (optional)", required=False))
def fx_latest(a):
    return get(f"{FX}/latest", {"base": a["base"], "symbols": a.get("symbols")})


@tool("currency", "Convert an amount between two currencies at the latest ECB rate.", P("amount", "number"),
      P("from_currency", desc="ISO code"), P("to_currency", desc="ISO code"))
def fx_convert(a):
    r = get(f"{FX}/latest", {"base": a["from_currency"], "symbols": a["to_currency"]})
    rate = r["rates"][a["to_currency"]]
    return {"date": r["date"], "rate": rate, "amount": a["amount"], "converted": round(float(a["amount"]) * rate, 2)}


@tool("currency", "Exchange rates on a past date (YYYY-MM-DD).", P("date"), P("base"), P("symbols", required=False))
def fx_historical(a):
    return get(f"{FX}/{a['date']}", {"base": a["base"], "symbols": a.get("symbols")})


@tool("currency", "Daily exchange rates between two dates.", P("start_date"), P("end_date"), P("base"), P("symbols"))
def fx_timeseries(a):
    return get(f"{FX}/{a['start_date']}..{a['end_date']}", {"base": a["base"], "symbols": a["symbols"]})


@tool("currency", "List supported currency codes and names.")
def fx_currencies(a):
    return get(f"{FX}/currencies")


# ---------------------------------------------------------------- OpenStreetMap
@tool("maps", "Search OpenStreetMap for a place or address; returns coordinates.", P("query"), P("limit", "integer", "Default 3", False))
def osm_search_place(a):
    r = get("https://nominatim.openstreetmap.org/search", {"q": a["query"], "format": "json", "limit": _n(a, "limit", 3, 1, 10)})
    return [{"name": x["display_name"][:150], "lat": float(x["lat"]), "lon": float(x["lon"]), "type": x.get("type")} for x in r]


@tool("maps", "Reverse-geocode coordinates to an address.", P("latitude", "number"), P("longitude", "number"))
def osm_reverse_geocode(a):
    r = get("https://nominatim.openstreetmap.org/reverse", {"lat": a["latitude"], "lon": a["longitude"], "format": "json"})
    return {"address": r.get("display_name"), "country_code": r.get("address", {}).get("country_code")}


# ---------------------------------------------------------------- Public holidays (Nager.Date)
NG = "https://date.nager.at/api/v3"


def _nager(path):
    try:
        return get(f"{NG}/{path}")
    except ValueError as e:  # empty body: the country isn't covered
        raise ApiError("this country is not covered by the holidays service (see holidays_countries)") from e


@tool("holidays", "Public holidays of a country in a year.", P("country_code", desc="ISO 3166-1 alpha-2, e.g. PT"),
      P("year", "integer"))
def holidays_public(a):
    r = _nager(f"PublicHolidays/{a['year']}/{a['country_code'].upper()}")
    return [{"date": h["date"], "name": h["name"], "local_name": h["localName"], "global": h["global"]} for h in r]


@tool("holidays", "The next upcoming public holidays of a country.", P("country_code"))
def holidays_next(a):
    r = _nager(f"NextPublicHolidays/{a['country_code'].upper()}")
    return [{"date": h["date"], "name": h["name"]} for h in r[:8]]


@tool("holidays", "Long weekends (holiday-adjacent) in a country and year.", P("country_code"), P("year", "integer"))
def holidays_long_weekends(a):
    return _nager(f"LongWeekend/{a['year']}/{a['country_code'].upper()}")


@tool("holidays", "Countries supported by the holidays service.")
def holidays_countries(a):
    return get(f"{NG}/AvailableCountries")


# ---------------------------------------------------------------- PyPI / npm / OSV / deps.dev
@tool("pypi", "Latest version, release date, summary and links of a PyPI package.", P("name", desc="Package name"))
def pypi_get_package(a):
    r = get(f"https://pypi.org/pypi/{a['name']}/json")
    info, v = r["info"], r["info"]["version"]
    files = r.get("releases", {}).get(v) or r.get("urls") or []
    return {"name": info["name"], "latest_version": v, "released": (files[0]["upload_time"][:10] if files else None),
            "summary": info.get("summary"), "requires_python": info.get("requires_python"), "license": info.get("license")}


@tool("pypi", "Details of one release of a PyPI package.", P("name"), P("version"))
def pypi_get_release(a):
    r = get(f"https://pypi.org/pypi/{a['name']}/{a['version']}/json")
    files = r.get("urls") or []
    return {"version": r["info"]["version"], "released": files[0]["upload_time"][:10] if files else None,
            "yanked": r["info"].get("yanked"), "requires_python": r["info"].get("requires_python")}


@tool("pypi", "All released versions of a PyPI package (newest last).", P("name"))
def pypi_list_versions(a):
    r = get(f"https://pypi.org/pypi/{a['name']}/json")
    return list(r["releases"].keys())[-30:]


@tool("npm", "Latest version and publish time of an npm package, with description.", P("name", desc="Package name"))
def npm_get_package(a):
    r = get(f"https://registry.npmjs.org/{a['name']}")
    v = r["dist-tags"]["latest"]
    return {"name": r["name"], "latest_version": v, "published": r["time"].get(v, "")[:10],
            "description": _clip(r.get("description"), 200), "license": r.get("license")}


@tool("npm", "Metadata of one version of an npm package.", P("name"), P("version"))
def npm_get_version(a):
    r = get(f"https://registry.npmjs.org/{a['name']}/{a['version']}")
    return {"version": r["version"], "dependencies": list((r.get("dependencies") or {}).keys())[:30],
            "license": r.get("license")}


@tool("npm", "Download count of an npm package over a period.", P("name"),
      P("period", desc="last-day, last-week or last-month", required=False, enum=["last-day", "last-week", "last-month"]))
def npm_downloads(a):
    return get(f"https://api.npmjs.org/downloads/point/{a.get('period', 'last-week')}/{a['name']}")


@tool("npm", "Search the npm registry.", P("text"), P("size", "integer", "Default 5", False))
def npm_search(a):
    r = get("https://registry.npmjs.org/-/v1/search", {"text": a["text"], "size": _n(a, "size", 5)})
    return [{"name": o["package"]["name"], "version": o["package"]["version"], "description": _clip(o["package"].get("description"), 150)}
            for o in r["objects"]]


@tool("osv", "Known vulnerabilities (OSV.dev) affecting a package version.", P("ecosystem", desc="PyPI, npm, Go, crates.io, Maven ..."),
      P("name"), P("version"))
def osv_query_vulns(a):
    r = post("https://api.osv.dev/v1/query", {"package": {"name": a["name"], "ecosystem": a["ecosystem"]}, "version": a["version"]})
    return [{"id": v["id"], "summary": _clip(v.get("summary"), 200), "aliases": v.get("aliases", [])[:3]} for v in r.get("vulns", [])][:15]


@tool("osv", "Details of one OSV vulnerability by id (GHSA-..., PYSEC-..., CVE-...).", P("vuln_id"))
def osv_get_vuln(a):
    v = get(f"https://api.osv.dev/v1/vulns/{a['vuln_id']}")
    return {"id": v["id"], "summary": _clip(v.get("summary"), 300), "details": _clip(v.get("details"), 600),
            "published": v.get("published", "")[:10]}


@tool("depsdev", "Package overview from deps.dev (versions, default version).", P("system", desc="pypi, npm, go, cargo, maven"),
      P("name"))
def depsdev_get_package(a):
    r = get(f"https://api.deps.dev/v3/systems/{a['system'].lower()}/packages/{a['name']}")
    vs = r.get("versions", [])
    default = [v["versionKey"]["version"] for v in vs if v.get("isDefault")]
    return {"default_version": default[0] if default else None, "n_versions": len(vs),
            "latest": [v["versionKey"]["version"] for v in vs[-5:]]}


@tool("depsdev", "Licenses and security advisories of one package version (deps.dev).", P("system"), P("name"), P("version"))
def depsdev_get_version(a):
    r = get(f"https://api.deps.dev/v3/systems/{a['system'].lower()}/packages/{a['name']}/versions/{a['version']}")
    return {"licenses": r.get("licenses"), "advisories": [x["id"] for x in r.get("advisoryKeys", [])],
            "published": (r.get("publishedAt") or "")[:10]}


@tool("depsdev", "Direct dependencies of one package version (deps.dev).", P("system"), P("name"), P("version"))
def depsdev_get_dependencies(a):
    r = get(f"https://api.deps.dev/v3/systems/{a['system'].lower()}/packages/{a['name']}/versions/{a['version']}:dependencies")
    return [n["versionKey"]["name"] for n in r.get("nodes", [])[1:] if n.get("relation") == "DIRECT"][:40]


# ---------------------------------------------------------------- Crossref / Open Library
@tool("crossref", "Search scholarly works (journal articles, papers) on Crossref.", P("query"), P("rows", "integer", "Default 5", False))
def crossref_search_works(a):
    r = get("https://api.crossref.org/works", {"query": a["query"], "rows": _n(a, "rows", 5)})
    return [{"doi": x["DOI"], "title": _clip((x.get("title") or [""])[0], 200), "year": (x.get("issued", {}).get("date-parts") or [[None]])[0][0],
             "venue": (x.get("container-title") or [None])[0], "cited_by": x.get("is-referenced-by-count")} for x in r["message"]["items"]]


@tool("crossref", "Get a scholarly work by DOI.", P("doi"))
def crossref_get_work(a):
    x = get(f"https://api.crossref.org/works/{a['doi']}")["message"]
    return {"doi": x["DOI"], "title": (x.get("title") or [""])[0], "publisher": x.get("publisher"),
            "cited_by": x.get("is-referenced-by-count"), "authors": [f"{p.get('given', '')} {p.get('family', '')}" for p in x.get("author", [])][:6]}


@tool("crossref", "Journal details by ISSN.", P("issn"))
def crossref_get_journal(a):
    x = get(f"https://api.crossref.org/journals/{a['issn']}")["message"]
    return {"title": x.get("title"), "publisher": x.get("publisher"), "total_dois": x.get("counts", {}).get("total-dois")}


@tool("openlibrary", "Search books on Open Library.", P("query"), P("limit", "integer", "Default 5", False))
def openlibrary_search_books(a):
    r = get("https://openlibrary.org/search.json", {"q": a["query"], "limit": _n(a, "limit", 5)})
    return [{"work_id": d["key"].split("/")[-1], "title": d.get("title"), "author": (d.get("author_name") or [None])[0],
             "first_published": d.get("first_publish_year")} for d in r["docs"]]


@tool("openlibrary", "Get an Open Library work by id (e.g. OL45883W).", P("work_id"))
def openlibrary_get_work(a):
    x = get(f"https://openlibrary.org/works/{a['work_id']}.json")
    desc = x.get("description")
    return {"title": x.get("title"), "description": _clip(desc.get("value") if isinstance(desc, dict) else desc, 600),
            "subjects": (x.get("subjects") or [])[:10]}


@tool("openlibrary", "Search authors on Open Library.", P("query"))
def openlibrary_search_authors(a):
    r = get("https://openlibrary.org/search/authors.json", {"q": a["query"]})
    return [{"author_id": d["key"], "name": d.get("name"), "top_work": d.get("top_work"), "works": d.get("work_count")} for d in r["docs"][:5]]


# ---------------------------------------------------------------- CoinGecko / dictionary / Datamuse / USGS
@tool("crypto", "Current price of cryptocurrencies.", P("ids", desc="Comma-separated CoinGecko ids, e.g. bitcoin,ethereum"),
      P("vs_currency", desc="e.g. usd", required=False))
def crypto_price(a):
    return get("https://api.coingecko.com/api/v3/simple/price", {"ids": a["ids"], "vs_currencies": a.get("vs_currency", "usd"),
                                                                 "include_24hr_change": "true"})


@tool("crypto", "Top cryptocurrencies by market cap.", P("vs_currency", required=False), P("limit", "integer", "Default 10", False))
def crypto_markets(a):
    r = get("https://api.coingecko.com/api/v3/coins/markets", {"vs_currency": a.get("vs_currency", "usd"), "per_page": _n(a, "limit", 10, 1, 50), "page": 1})
    return [{"id": c["id"], "price": c["current_price"], "market_cap": c["market_cap"], "change_24h": c["price_change_percentage_24h"]} for c in r]


@tool("crypto", "Description and links of one cryptocurrency.", P("coin_id"))
def crypto_coin_info(a):
    r = get(f"https://api.coingecko.com/api/v3/coins/{a['coin_id']}", {"localization": "false", "tickers": "false",
            "market_data": "false", "community_data": "false", "developer_data": "false"})
    return {"name": r["name"], "symbol": r["symbol"], "description": _clip(r.get("description", {}).get("en"), 500)}


@tool("dictionary", "English dictionary definitions of a word.", P("word"))
def dictionary_define(a):
    r = get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{a['word']}")
    return [{"part": m["partOfSpeech"], "definitions": [d["definition"] for d in m["definitions"][:3]]} for m in r[0]["meanings"]]


@tool("words", "Words with a similar meaning (Datamuse).", P("word"), P("limit", "integer", "Default 10", False))
def words_similar_meaning(a):
    return [w["word"] for w in get("https://api.datamuse.com/words", {"ml": a["word"], "max": _n(a, "limit", 10, 1, 30)})]


@tool("words", "Words that rhyme with a word (Datamuse).", P("word"), P("limit", "integer", "Default 10", False))
def words_rhymes(a):
    return [w["word"] for w in get("https://api.datamuse.com/words", {"rel_rhy": a["word"], "max": _n(a, "limit", 10, 1, 30)})]


@tool("words", "Words that sound like a word (Datamuse).", P("word"), P("limit", "integer", "Default 10", False))
def words_sounds_like(a):
    return [w["word"] for w in get("https://api.datamuse.com/words", {"sl": a["word"], "max": _n(a, "limit", 10, 1, 30)})]


@tool("earthquakes", "Significant earthquakes worldwide in the past week (USGS).")
def quakes_significant_week(a):
    r = get("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_week.geojson")
    return [{"place": f["properties"]["place"], "mag": f["properties"]["mag"],
             "time": dt.datetime.utcfromtimestamp(f["properties"]["time"] / 1000).isoformat()[:16]} for f in r["features"]]


@tool("earthquakes", "Earthquakes above a magnitude in the last N days, optionally within a radius (km) of coordinates.",
      P("min_magnitude", "number"), P("days", "integer", "Default 7", False), P("latitude", "number", required=False),
      P("longitude", "number", required=False), P("radius_km", "number", required=False))
def quakes_query(a):
    p = {"format": "geojson", "minmagnitude": a["min_magnitude"], "orderby": "magnitude", "limit": 15,
         "starttime": (dt.date.today() - dt.timedelta(days=_n(a, "days", 7, 1, 60))).isoformat()}
    if a.get("latitude") is not None and a.get("longitude") is not None:
        p.update({"latitude": a["latitude"], "longitude": a["longitude"], "maxradiuskm": a.get("radius_km", 500)})
    r = get("https://earthquake.usgs.gov/fdsnws/event/1/query", p)
    return [{"place": f["properties"]["place"], "mag": f["properties"]["mag"]} for f in r["features"]]


BY_NAME = {t["name"]: t for t in TOOLS}


def call(name: str, args: dict) -> tuple[str, bool]:
    t = BY_NAME.get(name)
    if not t:
        return json.dumps({"error": f"unknown tool {name}"}), True
    try:
        return json.dumps(t["fn"](args or {}), default=str)[:6000], False
    except ApiError as e:
        return json.dumps({"error": str(e)}), True
    except (KeyError, IndexError, TypeError, ValueError) as e:
        return json.dumps({"error": f"bad arguments or unexpected response: {type(e).__name__}: {e}"[:300]}), True
