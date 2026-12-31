"""The speed heat map: a circuit coloured by how fast the best qualifying lap went.

Speed and position come from OpenF1's free historical telemetry, for the latest
qualifying session run at the circuit. Live telemetry needs an F1 TV login, so
this is always a past lap. Kept in data/heat/, checked again monthly.
"""

import asyncio
import bisect
import json
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import circuits, openf1, schedule

log = logging.getLogger("raceboard.heat")

DIR = Path(__file__).resolve().parent.parent / "data" / "heat"
MAX_AGE_S = 30 * 24 * 3600
_kept = {}      # circuit key -> data


def build(session, lap, driver, where, car, rotation):
    """Position samples coloured with the speed at the same moment."""
    speeds = sorted((openf1.epoch(c["date"]), c["speed"]) for c in car if c.get("speed") is not None)
    spots = sorted((openf1.epoch(p["date"]), p["x"], p["y"]) for p in where if p["x"] or p["y"])
    if len(speeds) < 50 or len(spots) < 50:
        return None
    times = [t for t, _ in speeds]

    def speed_at(t):
        i = bisect.bisect(times, t)
        if i == 0 or i == len(times):
            return speeds[min(i, len(times) - 1)][1]
        (t0, v0), (t1, v1) = speeds[i - 1], speeds[i]
        return v0 + (v1 - v0) * (t - t0) / ((t1 - t0) or 1)

    # turned the way the other maps are: see circuits._f1_outline
    a = math.radians(rotation + 90)
    ca, sa = math.cos(a), math.sin(a)
    pts = [(y * ca + x * sa, x * ca - y * sa, speed_at(t)) for t, x, y in spots]
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    w, h = max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0
    span = max(w, h) or 1
    vs = [v for _, v in speeds]
    return {
        "points": [[round((x - x0) / span, 4), round((y - y0) / span, 4), round(v)] for x, y, v in pts],
        "w": round(w / span, 4), "h": round(h / span, 4),
        "min": min(vs), "max": max(vs), "year": session["date_start"][:4],
        "code": driver["name_acronym"], "colour": driver["team_colour"] or "FFFFFF",
        "time": openf1.lap_text(lap["lap_duration"]),
    }


async def _fetch(key, rotation):
    now = datetime.now(timezone.utc).timestamp()
    async with openf1.client() as c:
        found = await openf1.get(c, "sessions", circuit_key=key, session_name="Qualifying")
        past = [s for s in found if not s.get("is_cancelled") and openf1.epoch(s["date_end"]) + 3600 < now]
        for s in sorted(past, key=lambda s: s["date_start"], reverse=True)[:3]:
            sk = s["session_key"]
            laps = [l for l in await openf1.get(c, "laps", session_key=sk)
                    if l.get("lap_duration") and l.get("date_start")]
            if not laps:
                continue
            lap = min(laps, key=lambda l: l["lap_duration"])
            n = lap["driver_number"]
            start = datetime.fromisoformat(lap["date_start"])
            when = {"session_key": sk, "driver_number": n,
                    "date>": start.replace(tzinfo=None).isoformat(),
                    "date<": (start + timedelta(seconds=lap["lap_duration"])).replace(tzinfo=None).isoformat()}
            who = await openf1.get(c, "drivers", session_key=sk, driver_number=n)
            where = await openf1.get(c, "location", **when)
            car = await openf1.get(c, "car_data", **when)
            data = build(s, lap, who[0], where, car, rotation) if who else None
            if data:
                return data
    return None


def for_circuit(circuit_id):
    key = circuits.F1_KEYS.get(circuit_id)
    if key is None:
        return None
    if key not in _kept:
        try:
            _kept[key] = json.loads((DIR / f"{key}.json").read_text())
        except (OSError, ValueError):
            return None
    return _kept[key]


async def refresh(circuit_id):
    key = circuits.F1_KEYS.get(circuit_id)
    path = DIR / f"{key}.json"
    if key is None or (path.exists() and time.time() - path.stat().st_mtime < MAX_AGE_S):
        return
    outline = circuits.f1_file(circuit_id)
    if not outline.exists():
        async with openf1.client() as c:
            await circuits.refresh(c, circuit_id)
    rotation = json.loads(outline.read_text(encoding="utf-8")).get("rotation") or 0
    data = await _fetch(key, rotation)
    if data:
        DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        _kept[key] = data
        log.info("heat: %s from %s's %s lap", circuit_id, data["code"], data["year"])


async def run():
    while True:
        wait = 60
        cid = (schedule.snapshot().get("next") or {}).get("circuitId")
        if cid:
            try:
                await refresh(cid)
                wait = 1800
            except asyncio.CancelledError:
                raise
            except Exception as e:   # noqa: BLE001 - its page just stays away
                log.warning("heat: %s: %s", type(e).__name__, e)
                wait = 900
        await asyncio.sleep(wait)
