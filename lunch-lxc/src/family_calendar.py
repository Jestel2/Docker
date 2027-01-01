#!/usr/bin/env python3
"""Read-only, LAN-only family calendar viewer.

The server deliberately has a very small Home Assistant API surface.  It never
accepts entity IDs from a client and only requests the five safe TV calendar
entities listed in ``SAFE_CALENDAR_ENTITIES``.  Event descriptions, locations,
attendees, URLs, and all other fields are discarded before data reaches the
browser.  This protects the "unknown stays hidden" rule even if an upstream
calendar starts carrying unexpected fields.
"""

from __future__ import annotations

import html
import ipaddress
import json
import os
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen


# This is the security boundary.  Do not make this configurable from the web
# request, and do not substitute source-calendar IDs here.
SAFE_CALENDAR_ENTITIES = (
    "calendar.tv_amelia",
    "calendar.tv_peyton_and_evelynn",
    "calendar.tv_birthdays",
    "calendar.tv_middlebury_days_off",
    "calendar.tv_lunch",
)


@dataclass(frozen=True)
class Config:
    ha_url: str
    ha_token: str
    weather_entity: str
    allowed_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    cache_seconds: int


def load_config(environ: dict[str, str] | None = None) -> Config:
    """Load process configuration without logging or returning the HA token."""
    env = os.environ if environ is None else environ
    ha_url = env.get("HA_URL", "").rstrip("/")
    ha_token = env.get("HA_TOKEN", "")
    if not ha_url.startswith("https://"):
        raise ValueError("HA_URL must be an https:// URL")
    if not ha_token:
        raise ValueError("HA_TOKEN is required")
    raw_networks = env.get("ALLOWED_NETWORKS", "")
    if not raw_networks:
        raise ValueError("ALLOWED_NETWORKS is required; never default this broadly")
    networks = tuple(ipaddress.ip_network(item.strip(), strict=False)
                     for item in raw_networks.split(",") if item.strip())
    if not networks:
        raise ValueError("ALLOWED_NETWORKS contains no valid networks")
    return Config(
        ha_url=ha_url,
        ha_token=ha_token,
        weather_entity=env.get("WEATHER_ENTITY", "weather.home"),
        allowed_networks=networks,
        cache_seconds=max(30, int(env.get("CACHE_SECONDS", "300"))),
    )


class HomeAssistantClient:
    """Minimal REST client.  Returned values are already privacy-filtered."""

    def __init__(self, config: Config, opener=urlopen) -> None:
        self.config = config
        self.opener = opener

    def _get_json(self, path: str, query: dict[str, str] | None = None) -> Any:
        url = f"{self.config.ha_url}{path}"
        if query:
            url = f"{url}?{urlencode(query)}"
        request = Request(url, headers={
            "Authorization": f"Bearer {self.config.ha_token}",
            "Accept": "application/json",
        })
        with self.opener(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def events(self, start: date, end: date) -> list[dict[str, str | bool]]:
        """Return title/times only from the fixed safe entity allowlist."""
        filtered: list[dict[str, str | bool]] = []
        for entity_id in SAFE_CALENDAR_ENTITIES:
            endpoint = "/api/calendars/" + quote(entity_id, safe="")
            values = self._get_json(endpoint, {
                "start": f"{start.isoformat()}T00:00:00Z",
                "end": f"{end.isoformat()}T00:00:00Z",
            })
            if not isinstance(values, list):
                continue
            for event in values:
                safe_event = sanitize_event(event)
                if safe_event is not None:
                    filtered.append(safe_event)
        return sorted(filtered, key=lambda event: str(event["start"]))

    def weather(self) -> dict[str, str]:
        """Return only the small weather subset used by the page."""
        state = self._get_json("/api/states/" + quote(self.config.weather_entity, safe=""))
        if not isinstance(state, dict):
            return {}
        attributes = state.get("attributes") if isinstance(state.get("attributes"), dict) else {}
        result: dict[str, str] = {}
        if isinstance(state.get("state"), str):
            result["condition"] = state["state"]
        if isinstance(attributes.get("temperature"), (str, int, float)):
            result["temperature"] = str(attributes["temperature"])
        if isinstance(attributes.get("temperature_unit"), str):
            result["temperature_unit"] = attributes["temperature_unit"]
        return result


def sanitize_event(event: Any) -> dict[str, str | bool] | None:
    """Drop an event unless it has a plain title and usable time fields.

    In particular, source entity, description, location, URL, and arbitrary
    provider data must never be emitted to browser JSON.
    """
    if not isinstance(event, dict):
        return None
    title = event.get("summary")
    start = event.get("start")
    end = event.get("end")
    if not isinstance(title, str) or not title.strip():
        return None
    if not isinstance(start, str) or not isinstance(end, str):
        return None
    # HA represents all-day values as dates.  Times must remain ISO-like;
    # malformed values are safer to omit than to guess at rendering them.
    if len(start) < 10 or len(end) < 10:
        return None
    return {"title": title.strip()[:160], "start": start, "end": end,
            "all_day": "T" not in start}


class DataCache:
    """Owns the last safe response.  Stale data may be served after HA fails."""

    def __init__(self, client: HomeAssistantClient, seconds: int) -> None:
        self.client = client
        self.seconds = seconds
        self.lock = threading.Lock()
        self.value: dict[str, Any] | None = None
        self.loaded_at = 0.0

    def get(self) -> dict[str, Any]:
        with self.lock:
            now = time.monotonic()
            if self.value is not None and now - self.loaded_at < self.seconds:
                return self.value
            today = datetime.now().astimezone().date()
            first = today.replace(day=1)
            next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
            start = first - timedelta(days=first.weekday())
            end = next_month + timedelta(days=42)
            try:
                value = {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "today": today.isoformat(),
                    "events": self.client.events(start, end),
                    "weather": self.client.weather(),
                }
                self.value, self.loaded_at = value, now
            except (HTTPError, URLError, OSError, ValueError, json.JSONDecodeError):
                if self.value is None:
                    raise
            return self.value


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Family calendar</title>
<style>
:root{color-scheme:dark;font-family:system-ui,sans-serif;background:#0b1020;color:#f5f7ff}body{margin:0;padding:clamp(16px,3vw,48px)}
header{display:flex;justify-content:space-between;gap:1rem;align-items:baseline;border-bottom:1px solid #26324d;padding-bottom:1rem}h1{margin:0;font-size:clamp(1.6rem,3vw,3rem)}#weather{color:#a9c9ff}.agenda{margin:1.5rem 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:.75rem}.day{background:#111a2e;border-radius:.6rem;padding:.75rem;min-height:4rem}.date{color:#8eacd9;font-weight:700}.event{margin-top:.4rem;overflow-wrap:anywhere}.month{display:grid;grid-template-columns:repeat(7,1fr);border:1px solid #26324d}.weekday,.cell{padding:.55rem;border-right:1px solid #26324d;border-bottom:1px solid #26324d}.weekday{color:#8eacd9;font-weight:700;text-align:center}.cell{min-height:6rem}.cell.today{background:#17233d}.daynum{color:#8eacd9}.event.small{font-size:.82rem;background:#243b62;border-radius:.25rem;padding:.15rem .3rem}.muted{color:#8391aa}@media(max-width:650px){body{padding:16px}.cell{min-height:4.5rem;padding:.3rem}.weekday{font-size:.7rem}.event.small{font-size:.7rem}}
</style></head><body><header><h1>Family calendar</h1><div id="weather" aria-live="polite"></div></header><section class="agenda" id="agenda" aria-label="Upcoming events"></section><section class="month" id="month" aria-label="Month calendar"></section>
<script>
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const dayKey=s=>s.slice(0,10); const pretty=d=>new Date(d+'T12:00:00').toLocaleDateString(undefined,{weekday:'short',month:'short',day:'numeric'});
async function render(){const r=await fetch('/api/calendar',{cache:'no-store'});if(!r.ok)throw Error();const d=await r.json();const ev=d.events||[];const byDay={};for(const e of ev)(byDay[dayKey(e.start)]??=[]).push(e);const today=d.today;document.querySelector('#weather').textContent=d.weather?.temperature?`${d.weather.temperature}${d.weather.temperature_unit||''} · ${d.weather.condition||''}`:'';
const agenda=[];for(let i=0;i<7;i++){const x=new Date(today+'T12:00:00');x.setDate(x.getDate()+i);const k=x.toISOString().slice(0,10);agenda.push(`<article class="day"><div class="date">${esc(pretty(k))}</div>${(byDay[k]||[]).map(e=>`<div class="event">${esc(e.title)}</div>`).join('')||'<div class="muted">Nothing planned</div>'}</article>`)}document.querySelector('#agenda').innerHTML=agenda.join('');
const base=new Date(today+'T12:00:00');base.setDate(1);base.setDate(base.getDate()-((base.getDay()+6)%7));let out=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(x=>`<div class="weekday">${x}</div>`);for(let i=0;i<42;i++){const x=new Date(base);x.setDate(base.getDate()+i);const k=x.toISOString().slice(0,10);out.push(`<div class="cell ${k===today?'today':''}"><div class="daynum">${x.getDate()}</div>${(byDay[k]||[]).map(e=>`<div class="event small">${esc(e.title)}</div>`).join('')}</div>`)}document.querySelector('#month').innerHTML=out.join('');}
render().catch(()=>document.body.insertAdjacentHTML('beforeend','<p class="muted">Calendar is temporarily unavailable.</p>'));
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    cache: DataCache
    allowed_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]

    def log_message(self, format: str, *args: Any) -> None:
        # Deliberately omit request path/query from logs; there should not be
        # sensitive content there, but a family display needs quiet logs too.
        return

    def client_allowed(self) -> bool:
        try:
            address = ipaddress.ip_address(self.client_address[0])
            return any(address in network for network in self.allowed_networks)
        except ValueError:
            return False

    def do_GET(self) -> None:
        if not self.client_allowed():
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        path = urlparse(self.path).path
        if path == "/":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(PAGE.encode("utf-8"))
            return
        if path == "/api/calendar":
            try:
                payload = self.cache.get()
            except (HTTPError, URLError, OSError, ValueError, json.JSONDecodeError):
                self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
                return
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(HTTPStatus.NOT_FOUND)


def main() -> None:
    config = load_config()
    Handler.cache = DataCache(HomeAssistantClient(config), config.cache_seconds)
    Handler.allowed_networks = config.allowed_networks
    host = os.environ.get("LISTEN_HOST", "0.0.0.0")
    port = int(os.environ.get("LISTEN_PORT", "8088"))
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
