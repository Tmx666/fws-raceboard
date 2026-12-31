"""The last race in numbers, from OpenF1 (openf1.org): pit stops, overtakes, speeds.

OpenF1's historical data is free and needs no key, for non-commercial use
(CC BY-NC-SA 4.0). Its live data costs money and is never asked for.
"""

import asyncio
import logging
import re
import time
from datetime import datetime, timezone

import httpx

log = logging.getLogger("raceboard.openf1")

API = "https://api.openf1.org/v1"
HEADERS = {"User-Agent": "fws-raceboard (https://github.com/Tmx666/fws-raceboard)"}
_stats = {"key": None, "data": None}
_sessions = {}          # year -> (fetched at, list)


def epoch(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


async def get(c, what, **params):
    """A list from OpenF1. It answers 404 for 'nothing found', 429 for too fast."""
    for attempt in range(5):
        await asyncio.sleep(0.5 if not attempt else 8 * attempt)   # 3 a second, 30 a minute
        r = await c.get(f"{API}/{what}", params=params)
        if r.status_code == 404:
            return []
        if r.status_code != 429:
            break
    r.raise_for_status()
    return r.json()


def client():
    return httpx.AsyncClient(timeout=60, headers=HEADERS)


async def races(year):
    """The year's finished races and sprints, latest first."""
    kept = _sessions.get(year)
    if kept and time.time() - kept[0] < 3600:
        return kept[1]
    async with client() as c:
        sessions = await get(c, "sessions", year=year, session_type="Race")
        names = {m["meeting_key"]: m["meeting_name"] for m in await get(c, "meetings", year=year)}
    now = time.time()
    out = [{"key": s["session_key"], "name": names.get(s["meeting_key"], s["location"]),
            "session": s["session_name"], "date": s["date_start"][:10]}
           for s in sessions if not s.get("is_cancelled") and epoch(s["date_end"]) + 3600 < now]
    out.sort(key=lambda s: (s["date"], s["key"]), reverse=True)
    _sessions[year] = (now, out)
    return out


def lap_text(s):
    return f"{int(s // 60)}:{s % 60:06.3f}"


# ---- the last race in numbers ----

def _build_stats(name, drivers, pit, laps, overtakes):
    who = {d["driver_number"]: d for d in drivers}
    tag = lambda n: {"code": who[n]["name_acronym"], "colour": who[n]["team_colour"] or "FFFFFF"}
    stops = sorted((p for p in pit if p.get("stop_duration") and p["driver_number"] in who),
                   key=lambda p: p["stop_duration"])
    quickest = {}
    for p in stops:
        quickest.setdefault(p["driver_number"], p)
    stops = list(quickest.values())
    count = {}
    for o in overtakes:
        n = o["overtaking_driver_number"]
        if n in who:
            count[n] = count.get(n, 0) + 1
    speed = {}
    for l in laps:
        n, v = l["driver_number"], l.get("st_speed")
        if v and n in who:
            speed[n] = max(speed.get(n, 0), v)
    top = lambda d: sorted(d.items(), key=lambda x: -x[1])
    return {
        "name": re.sub(r" GRAND PRIX$", " GP", name.upper()),
        "stops": [dict(tag(p["driver_number"]), value=f"{p['stop_duration']:.1f}") for p in stops[:10]],
        "passes": [dict(tag(n), value=v) for n, v in top(count)[:10]],
        "speeds": [dict(tag(n), value=round(v)) for n, v in top(speed)[:10]],
    }


def stats():
    return _stats["data"]


async def refresh_stats():
    now = datetime.now(timezone.utc)
    done = await races(now.year) or await races(now.year - 1)
    done = [r for r in done if r["session"] == "Race"]
    if not done or done[0]["key"] == _stats["key"]:
        return
    key = done[0]["key"]
    async with client() as c:
        got = [await get(c, t, session_key=key) for t in ("drivers", "pit", "laps", "overtakes")]
    if got[0] and got[2]:
        _stats.update(key=key, data=_build_stats(done[0]["name"], *got))


async def run():
    while True:
        try:
            await refresh_stats()
            wait = 3600
        except asyncio.CancelledError:
            raise
        except Exception as e:   # noqa: BLE001 - its page just stays away
            log.warning("openf1: %s: %s", type(e).__name__, e)
            wait = 900
        await asyncio.sleep(wait)
