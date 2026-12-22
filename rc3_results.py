"""Reviewed RC2 cache corrections. No forecast or training writes."""
import json
from pathlib import Path
from result_coverage import atomic
from alternate_results import pair

BASE = "https://www.football-data.co.uk/mmz4281/2627/"
POST = "SC3|2026-12-12|Stranraer|Forfar"
CLUB = "https://stranraerfc.org/stranraer-v-forfar-athletic-10/"
NEW_DATE = "2027-01-16T18:00:00+03:00"
# Istanbul kickoff, FT, HT, corners, SHA256 of Football-Data season file, 2026-12-22
EVIDENCE = {
    "B1|2026-12-12|RAAL La Louviere|Antwerp": (
        "20:15", [2, 2], [1, 0], [4, 5],
        "f92f202f3a268b09f32d0ed4ef48d63f940afd6238dfe7387b16e0b5d40e097c"),
    "E3|2026-12-17|Crewe|Salford": (
        "23:00", [1, 1], [0, 1], [8, 4],
        "41eaf1441ef8564e8e66dbfd0baa49d383dc052f5a5787d609234e3e41f59383")
}


def postponed(row):
    return (row.get("key") == POST and row.get("status") == "postponed"
            and row.get("rescheduled_to") == NEW_DATE and row.get("status_source") == CLUB
            and all(row.get(k) is None for k in ("score", "half", "corners")))


def repair(key, rows):
    code, day, home, away = key.split("|")
    time = "18:00" if key == POST else EVIDENCE[key][0]
    entry = dict(key=key, source=CLUB if key == POST else BASE+code+".csv")
    matches = [r for r in rows if r.get("key") == key or
               [r["fixture"].get(k) for k in ("league_code","date","home","away")] == [code,day,home,away]]
    if len(matches) != 1:
        return dict(entry, state="duplicate" if matches else "missing")
    row = matches[0]
    if row.get("key") != key or [row["fixture"].get(k) for k in
            ("league_code","date","home","away","time")] != [code,day,home,away,time]:
        return dict(entry, state="identity_conflict")
    if key == POST:
        if row.get("status") == "unmatched" and all(row.get(k) is None for k in
                ("score","half","corners","rescheduled_to","status_source")):
            row.update(status="postponed", status_source=CLUB, rescheduled_to=NEW_DATE)
        return dict(entry, state="postponed" if postponed(row) else "status_conflict",
                    rescheduled_to=NEW_DATE)
    _, ft, ht, corners, digest = EVIDENCE[key]
    entry.update(expected_ft=ft, expected_ht=ht, source_sha256=digest,
                 cache_corners=row.get("corners"), source_corners=corners,
                 corner_conflict=row.get("corners") is not None and row["corners"] != corners)
    if row.get("status") != "finished" or not pair(row.get("score")) or row["score"] != ft:
        return dict(entry, state="score_conflict")
    if row.get("half") is None and not row.get("half_source"):
        row.update(half=ht.copy(), half_source=entry["source"], rc3_half_sha256=digest)
        return dict(entry, state="filled")
    return dict(entry, state="verified" if pair(row["half"]) and row["half"] == ht else "half_conflict")


def run(root=Path(".")):
    out = []
    for day in sorted({k.split("|")[1] for k in [POST, *EVIDENCE]}):
        path = root/"results"/(day+".json")
        data = json.loads(path.read_text(encoding="utf8")) if path.exists() else {"rows":[]}
        before = json.dumps(data)
        for key in [POST, *EVIDENCE]:
            if key.split("|")[1] == day:
                if data.get("date") != day and data["rows"]:
                    raise ValueError("Cache date mismatch: "+day)
                out.append(repair(key, data["rows"]))
        if json.dumps(data) != before:
            atomic(path, data)
    atomic(root/"docs"/"rc3-results.json",out)
    return out


if __name__ == "__main__":
    print([(r["key"],r["state"]) for r in run()])
