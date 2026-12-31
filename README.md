# fws-raceboard

A Formula 1 timing board that looks like a panel of LEDs, for a TV or any
browser. Powered by FWS Cloud.

This is a modified version of **[RaceBoard](https://github.com/gonzalu/RaceBoard)
by gonzalu**, who did the hard part. RaceBoard's own guide, with pictures and how
to cast it to a TV, is in [RACEBOARD.md](RACEBOARD.md). For a board at home,
start there.

Unofficial, and not associated in any way with the Formula 1 companies. F1,
FORMULA ONE and related marks are trade marks of Formula One Licensing B.V.

## What's different here

- **Speed heat map** of the next track, from its last qualifying session
- **The last race in numbers**: quickest pit stops, overtakes, top speeds
- **Full-screen alerts** for penalties
- **Built for more than one viewer**: the board is built and compressed once a
  second, however many are watching
- **Keeps its last good data** across restarts and when a source is down
- **Locked down**: see [SECURITY.md](SECURITY.md)
- Team logos are off by default, as they're the teams' trademarks
- The delay setting can no longer put updates out of order

## Run it

    docker compose up --build -d

Then open http://localhost:8080. Settings are environment variables, listed in
[raceboard.env.example](raceboard.env.example). It keeps everything in memory
and a few small files, so there's no database. Run one copy, and put a caching
TLS proxy in front if many people will use it.

## Before you put it on the internet

The code is open source. The data isn't ours to license:

| Source | Used for | Terms |
|---|---|---|
| F1 live timing | live sessions | unofficial, undocumented, no permission given |
| [OpenF1](https://openf1.org) | heat map, race numbers | CC BY-NC-SA 4.0, non-commercial |
| [Jolpica](https://github.com/jolpica/jolpica-f1) | calendar, results, standings | non-commercial |
| [Open-Meteo](https://open-meteo.com) | forecast | CC BY 4.0, free tier non-commercial |
| Wikipedia | the day's story | CC BY-SA 4.0 |
| MultiViewer, ESPN, MotoGP, IndyCar | track outlines, schedules, other series | unofficial |

Check them for yourself. It isn't an official record either: penalties given
after a race can change the result.

## Work on it

    python3 -m venv .venv
    .venv/bin/pip install --require-hashes -r backend/requirements.txt
    .venv/bin/pip install pytest httpx2 ruff pip-tools
    .venv/bin/python -m pytest tests && .venv/bin/ruff check .
    .venv/bin/uvicorn backend.main:app --port 8080

After changing `backend/requirements.in`:

    .venv/bin/pip-compile --generate-hashes --strip-extras --output-file backend/requirements.txt backend/requirements.in

To update the base image, change both digests in the `Dockerfile` together.

## Licence

Apache 2.0, as RaceBoard is: see [LICENSE](LICENSE). The LED font is Adafruit's
(BSD) and the fallback track outlines are from bacinger/f1-circuits (MIT, see
`backend/circuits.LICENSE`).
