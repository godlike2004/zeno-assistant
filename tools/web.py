"""Web search, page reading, weather, time/date and news.

All output that comes from the internet is untrusted data (the registry wraps it).
Network notes: queries go to DuckDuckGo (search), Open-Meteo (weather city name), and the news RSS host.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser

from tools.registry import Tool, ToolContext, ToolRegistry

_UA = "Mozilla/5.0 (compatible; ZenoAssistant/1.0)"
MAX_BYTES = 600_000


# ---------- safe HTTP ----------
def _check_url(url: str) -> None:
    """Reject non-http(s) URLs and any host resolving to a private/loopback/link-local address (SSRF)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("Only http(s) URLs are allowed.")
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except socket.gaierror as e:
        raise ValueError(f"Could not resolve {u.hostname}.") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("That address points to a private network, so I won't fetch it.")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _ssl_context():
    import ssl

    ctx = ssl.create_default_context()  # system trust store
    try:  # plus certifi's bundle: Windows' store can lack roots that haven't been auto-installed yet
        import certifi

        ctx.load_verify_locations(cafile=certifi.where())
    except ImportError:
        pass
    return ctx


_opener = urllib.request.build_opener(_SafeRedirect, urllib.request.HTTPSHandler(context=_ssl_context()))


def http_get(url: str, timeout: float = 20, max_bytes: int = MAX_BYTES) -> tuple[bytes, str]:
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept-Language": "en"})
    try:
        with _opener.open(req, timeout=timeout) as r:
            return r.read(max_bytes), r.headers.get("Content-Type", "")
    except TimeoutError as e:
        raise ValueError("The website took too long to respond.") from e
    except urllib.error.URLError as e:
        raise ValueError(f"Network error: {getattr(e, 'reason', e)}") from e


class _TextExtractor(HTMLParser):
    _skip = {"script", "style", "noscript", "svg", "head", "nav", "footer"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._skip:
            self._depth += 1

    def handle_endtag(self, tag):
        if tag in self._skip and self._depth:
            self._depth -= 1

    def handle_data(self, data):
        if not self._depth and data.strip():
            self.parts.append(data.strip())


def html_to_text(html: str) -> str:
    p = _TextExtractor()
    p.feed(html)
    return re.sub(r"\s+", " ", " ".join(p.parts)).strip()


# ---------- tools ----------
def web_search(ctx: ToolContext, query: str) -> str:
    try:
        from ddgs import DDGS
    except ImportError as e:
        raise RuntimeError("Web search needs the 'ddgs' package (pip install ddgs).") from e
    try:
        results = DDGS(timeout=15).text(query, max_results=5)
    except Exception as e:  # search backends time out or get rate limited fairly often
        if "NoResults" in type(e).__name__:
            return "No results found."
        raise RuntimeError("The web search service didn't respond in time. Try again in a moment.") from e
    if not results:
        return "No results found."
    return "\n".join(f"{i}. {r.get('title','')}: {r.get('body','')} ({r.get('href','')})" for i, r in enumerate(results, 1))


def fetch_page(ctx: ToolContext, url: str) -> str:
    data, ctype = http_get(url)
    if "html" not in ctype and "text" not in ctype:
        raise ValueError("That URL isn't a readable web page.")
    text = html_to_text(data.decode("utf-8", errors="replace"))
    return text[:6000] or "The page had no readable text."


_WMO = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "foggy", 48: "foggy",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers", 81: "rain showers", 82: "violent showers",
    95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail",
}


def default_city(ctx: ToolContext) -> str:
    """Configured city, else a 'home city' the user asked Zeno to remember."""
    city = str(ctx.cfg.get("location.city", "") or "").strip()
    if city or ctx.store is None:
        return city
    facts = dict(ctx.store.all())
    return next((facts[k] for k in ("home city", "city", "my city", "location", "home") if k in facts), "").strip()


def get_weather(ctx: ToolContext, city: str = "") -> str:
    city = (city or default_city(ctx)).strip()
    if not city:
        return "No city given and none configured. Ask the user which city, or set location.city in config.yaml."
    geo = json.loads(http_get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(city))[0])
    if not geo.get("results"):
        return f"I couldn't find a place called {city}."
    g = geo["results"][0]
    url = (
        "https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto&forecast_days=2"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max" % (g["latitude"], g["longitude"])
    )
    w = json.loads(http_get(url)[0])
    c, d = w["current"], w["daily"]
    return (
        f"{g['name']}, {g.get('country','')}: {c['temperature_2m']}°C (feels {c['apparent_temperature']}°C), "
        f"{_WMO.get(c['weather_code'], 'unknown conditions')}, humidity {c['relative_humidity_2m']}%, wind {c['wind_speed_10m']} km/h. "
        f"Today high {d['temperature_2m_max'][0]}°C, low {d['temperature_2m_min'][0]}°C, "
        f"rain chance {d['precipitation_probability_max'][0]}%. "
        f"Tomorrow high {d['temperature_2m_max'][1]}°C, low {d['temperature_2m_min'][1]}°C."
    )


def get_time_date(ctx: ToolContext, timezone: str = "") -> str:
    if timezone:
        from zoneinfo import ZoneInfo

        try:
            now = datetime.now(ZoneInfo(timezone))
        except Exception as e:
            raise ValueError(f"Unknown timezone '{timezone}'. Use a name like 'Asia/Tokyo'.") from e
    else:
        now = datetime.now().astimezone()
    return now.strftime("%A, %d %B %Y, %H:%M (%Z)")


def get_news(ctx: ToolContext, topic: str = "") -> str:
    if topic.strip():
        url = "https://news.google.com/rss/search?hl=en&q=" + urllib.parse.quote(topic.strip())
    else:
        url = ctx.cfg.get("news.feed", "https://feeds.bbci.co.uk/news/rss.xml")
    root = ET.fromstring(http_get(url)[0])
    titles = [(i.findtext("title") or "").strip() for i in root.iter("item")][:6]
    titles = [t for t in titles if t]
    return "\n".join(f"{n}. {t}" for n, t in enumerate(titles, 1)) or "No headlines found."


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    reg.register(Tool("web_search", "Search the web and return the top results (titles, snippets, links). Summarize them for the user.",
                      {"query": S}, ["query"], web_search, untrusted="web_search"))
    reg.register(Tool("read_webpage", "Fetch and read the text of one public web page the user asked about.",
                      {"url": S}, ["url"], fetch_page, untrusted="webpage"))
    reg.register(Tool("get_weather", "Current weather and short forecast for a city (defaults to the user's configured city).",
                      {"city": S}, [], get_weather))
    reg.register(Tool("get_time_date", "Current local date and time, or in a given IANA timezone like 'Asia/Tokyo'.",
                      {"timezone": S}, [], get_time_date))
    reg.register(Tool("get_news", "Top news headlines, optionally about a topic.",
                      {"topic": S}, [], get_news, untrusted="news"))
