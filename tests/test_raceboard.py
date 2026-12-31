import json
import re

from fastapi.testclient import TestClient

from backend import config, heat, main, openf1, schedule
from backend.alerts import Alerts
from backend.livetiming import Feed

T0 = "2026-01-04T13:00:00+00:00"


def at(s):
    return f"2026-01-04T13:{s // 60:02}:{s % 60:02}+00:00"


def test_shortening_the_delay_keeps_updates_in_order(monkeypatch):
    f = Feed()
    f.state = {"X": {"v": 0}}
    monkeypatch.setattr(config, "DELAY_S", 30)
    f._queue("X", {"v": 1})
    monkeypatch.setattr(config, "DELAY_S", 0)
    f._queue("X", {"v": 2})
    assert [d for _, _, d in f.pending] == [{"v": 1}, {"v": 2}]


def test_heat_map_pairs_speed_with_position():
    where = [{"date": at(i), "x": i * 10, "y": (i % 30) * 10 + 1} for i in range(90)]
    car = [{"date": at(i), "speed": 60 + i * 3} for i in range(90)]
    d = heat.build({"date_start": T0}, {"lap_duration": 90.5}, {"name_acronym": "AAA", "team_colour": "FF0000"},
                   where, car, 0)
    assert (d["min"], d["max"], d["time"]) == (60, 327, "1:30.500")
    assert [p[2] for p in d["points"]] == [c["speed"] for c in car]
    assert all(0 <= p[0] <= 1 and 0 <= p[1] <= 1 for p in d["points"])
    assert heat.build({"date_start": T0}, {}, {}, [], [], 0) is None


def test_schedule_survives_a_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(schedule, "KEPT", tmp_path / "s.json")
    monkeypatch.setattr(schedule, "_data", dict(schedule._data, drivers=[{"code": "VER"}]))
    schedule._save()
    schedule._data["drivers"] = []
    schedule._load()
    assert schedule._data["drivers"] == [{"code": "VER"}]


def test_race_numbers():
    who = [{"driver_number": n, "name_acronym": c, "team_colour": None} for n, c in ((1, "AAA"), (2, "BBB"))]
    pit = [{"driver_number": 1, "stop_duration": 2.31}, {"driver_number": 1, "stop_duration": 2.18},
           {"driver_number": 2, "stop_duration": None}, {"driver_number": 9, "stop_duration": 1.0}]
    laps = [{"driver_number": 2, "st_speed": 331}, {"driver_number": 2, "st_speed": 340}, {"driver_number": 1}]
    s = openf1._build_stats("Test Grand Prix", who, pit, laps, [{"overtaking_driver_number": 2}] * 3)
    assert s["name"] == "TEST GP"
    assert s["stops"] == [{"code": "AAA", "colour": "FFFFFF", "value": "2.2"}]
    assert s["passes"][0]["value"] == 3 and s["speeds"][0]["value"] == 340


def test_lap_text():
    assert openf1.lap_text(88.021) == "1:28.021"


def test_penalties_get_one_alert():
    a = Alerts()
    t = {"meeting": "TEST GP", "session": "RACE", "type": "Race", "status": "Started", "track": {"code": "1"}, "rows": [], "lap": 5, "laps": 50}
    old = {"utc": "1", "text": "FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 1 (AAA)"}
    new = {"utc": "2", "text": "FIA STEWARDS: 10 SECOND TIME PENALTY FOR CAR 2 (BBB)"}
    served = {"utc": "3", "text": "FIA STEWARDS: PENALTY SERVED - 5 SECOND TIME PENALTY FOR CAR 1 (AAA)"}
    for rc in ([old], [old, new], [old, new], [old, new, served]):
        a.update(dict(t, race_control=rc))
    assert [e["text"] for e in a.recent()] == ["10 SECOND TIME PENALTY FOR CAR 2 (BBB)"]


# No lifespan in these: nothing goes out to the internet.

def test_the_board_is_built_once_however_many_ask(monkeypatch):
    built = []
    monkeypatch.setattr(main, "snapshot", main.Snapshot(lambda: built.append(1) or {"n": len(built)}))
    c = TestClient(main.app)
    assert [c.get("/api/board").json() for _ in range(20)] == [{"n": 1}] * 20
    plain = c.get("/api/board", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.json() == {"n": 1}
    assert c.get("/api/board").headers["content-encoding"] == "gzip"


def test_the_board_gives_away_no_errors():
    main.feed.last_error = schedule._data["error"] = "SecretError: /home/me"
    try:
        body = main.build_board()
    finally:
        main.feed.last_error = schedule._data["error"] = None
    assert "SecretError" not in json.dumps(body)


def test_every_answer_has_security_headers():
    c = TestClient(main.app)
    for path in ("/", "/healthz", "/api/board", "/nope"):
        r = c.get(path)
        assert "default-src 'none'" in r.headers["content-security-policy"], path
        assert r.headers["x-content-type-options"] == "nosniff"


def test_there_is_nothing_to_write_to_and_no_way_out():
    c = TestClient(main.app)
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert c.request(method, "/api/board").status_code == 405
        assert c.request(method, "/").status_code == 405
    for path in ("/docs", "/redoc", "/openapi.json", "/..%2fbackend/main.py", "/%2e%2e/LICENSE", "/data/"):
        assert c.get(path).status_code == 404, path


def test_page_suits_the_security_policy_and_old_chromecasts():
    html = (main.FRONTEND_DIR / "index.html").read_text()
    assert "<style" not in html and " style=" not in html
    assert not re.search(r"<script(?![^>]*src=)|\son\w+=", html)
    for name in ("panel.js", "teams.js"):
        code = re.sub(r"//.*|/\*.*?\*/", "", (main.FRONTEND_DIR / name).read_text())
        assert "??" not in code and "?." not in code, name
