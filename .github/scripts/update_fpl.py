"""Update fpl/data.json from the FPL Draft API.

Keeps only team names and points per finished gameweek; manager names
from the API are never written out.
"""
import json
import pathlib
import urllib.request

LEAGUE_ID = 8124
API = "https://draft.premierleague.com/api"
OUT = pathlib.Path(__file__).resolve().parents[2] / "fpl" / "data.json"
COLORS = ["#3d7bff", "#ff4d5e", "#f59e0b", "#9b5cff", "#00b862",
          "#14b8a6", "#ec4899", "#64748b", "#84cc16", "#0ea5e9"]


def get(path):
    req = urllib.request.Request(f"{API}/{path}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    league = get(f"league/{LEAGUE_ID}/details")
    events = get("bootstrap-static")["events"]["data"]
    finished = [e for e in events if e.get("finished")]
    gws = [e["id"] for e in finished]
    upcoming = [e for e in events if not e.get("finished")]

    teams = []
    entries = sorted(league["league_entries"], key=lambda e: e["id"])
    for i, e in enumerate(entries):
        hist = {h["event"]: h["points"] for h in get(f"entry/{e['entry_id']}/history")["history"]}
        teams.append({
            "t": e["entry_name"],
            "c": COLORS[i % len(COLORS)],
            "p": [hist.get(g, 0) for g in gws],
        })
    # Order by total points, highest first.
    teams.sort(key=lambda t: -sum(t["p"]))

    data = {
        "league": league["league"]["name"],
        "deadlines": [e["deadline_time"] for e in finished],
        # Next gameweek's deadline, or None once the season is over.
        "next_deadline": upcoming[0]["deadline_time"] if upcoming else None,
        "teams": teams,
    }
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    if OUT.exists() and OUT.read_text() == text:
        print("Sem alterações.")
        return
    OUT.write_text(text)
    print(f"Atualizado até à GW{gws[-1] if gws else 0}.")


if __name__ == "__main__":
    main()
