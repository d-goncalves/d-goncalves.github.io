"""Update fpl/data.json from the FPL Draft API.

Keeps team names, points and footballer names; manager names from the
API are never written out. Squad value uses Fantasy (not Draft) prices.
"""
import json
import pathlib
import urllib.request

LEAGUE_ID = 8124
DRAFT = "https://draft.premierleague.com/api"
FANTASY = "https://fantasy.premierleague.com/api"
OUT = pathlib.Path(__file__).resolve().parents[2] / "fpl" / "data.json"
COLORS = ["#3d7bff", "#ff4d5e", "#f59e0b", "#9b5cff", "#00b862",
          "#14b8a6", "#ec4899", "#64748b", "#84cc16", "#0ea5e9"]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    league = get(f"{DRAFT}/league/{LEAGUE_ID}/details")
    boot = get(f"{DRAFT}/bootstrap-static")
    events = boot["events"]["data"]
    finished = [e for e in events if e.get("finished")]
    upcoming = [e for e in events if not e.get("finished")]
    gws = [e["id"] for e in finished]

    names = {p["id"]: p["web_name"] for p in boot["elements"]}
    code = {p["id"]: p["code"] for p in boot["elements"]}

    # Points and minutes of every player in every finished gameweek.
    live = {}
    for g in gws:
        els = get(f"{DRAFT}/event/{g}/live")["elements"]
        live[g] = {int(k): (v["stats"]["total_points"], v["stats"]["minutes"]) for k, v in els.items()}

    # Fantasy prices: current price, and price per gameweek where known.
    fantasy = {p["code"]: p for p in get(f"{FANTASY}/bootstrap-static/")["elements"]}
    price_hist = {}

    def price(el, g):
        f = fantasy.get(code.get(el))
        if not f:
            return 0
        if f["id"] not in price_hist:
            try:
                h = get(f"{FANTASY}/element-summary/{f['id']}/")["history"]
                price_hist[f["id"]] = {x["round"]: x["value"] for x in h}
            except Exception:
                price_hist[f["id"]] = {}
        hist = price_hist[f["id"]]
        # Price in that gameweek, or the last known one before it.
        known = [r for r in hist if r <= g]
        return hist[max(known)] if known else f["now_cost"]

    teams, negs, dnps = [], [], []
    entries = sorted(league["league_entries"], key=lambda e: e["id"])
    for i, e in enumerate(entries):
        hist = {h["event"]: h["points"] for h in get(f"{DRAFT}/entry/{e['entry_id']}/history")["history"]}
        t = {"t": e["entry_name"], "c": COLORS[i % len(COLORS)],
             "p": [], "bench": [], "neg": [], "dnp": [], "val": [], "top": []}
        for g in gws:
            pk = get(f"{DRAFT}/entry/{e['entry_id']}/event/{g}")
            # Past picks come back with automatic subs already applied:
            # positions 1-11 are who counted, 12-15 who stayed on the bench.
            picks = sorted(pk["picks"], key=lambda x: x["position"])
            played = [x["element"] for x in picks if x["position"] <= 11]
            bench = [x["element"] for x in picks if x["position"] > 11]
            subs_in = {s["element_in"] for s in pk["subs"]}
            subs_out = {s["element_out"] for s in pk["subs"]}
            # The XI as picked before the deadline.
            xi = [x for x in played if x not in subs_in] + [x for x in bench if x in subs_out]
            pts = lambda el: live[g].get(el, (0, 0))[0]
            mins = lambda el: live[g].get(el, (0, 0))[1]

            total = sum(pts(x) for x in played)
            if total != hist.get(g, total):
                print(f"Aviso: {e['entry_name']} GW{g} calculado {total}, API {hist[g]}")
            t["p"].append(hist.get(g, total))
            t["bench"].append(sum(pts(x) for x in bench))
            neg = [x for x in played if pts(x) < 0]
            t["neg"].append(sum(pts(x) for x in neg))
            for x in neg:
                negs.append([g, len(teams), names.get(x, "?"), pts(x)])
            dnp = [x for x in xi if mins(x) == 0]
            t["dnp"].append(len(dnp))
            for x in dnp:
                dnps.append([g, len(teams), names.get(x, "?"), x in subs_out])
            best = max(played, key=pts)
            t["top"].append([names.get(best, "?"), pts(best)])
            t["val"].append(round(sum(price(x, g) for x in played + bench) / 10, 1))
        teams.append(t)

    # Order by total points, highest first; keep player lists pointing at the right team.
    order = sorted(range(len(teams)), key=lambda k: -sum(teams[k]["p"]))
    remap = {old: new for new, old in enumerate(order)}
    teams = [teams[k] for k in order]
    for row in negs + dnps:
        row[1] = remap[row[1]]

    data = {
        "league": league["league"]["name"],
        "deadlines": [e["deadline_time"] for e in finished],
        # Next gameweek's deadline, or None once the season is over.
        "next_deadline": upcoming[0]["deadline_time"] if upcoming else None,
        "teams": teams,
        "negatives": negs,
        "did_not_play": dnps,
    }
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
    if OUT.exists() and OUT.read_text() == text:
        print("Sem alterações.")
        return
    OUT.write_text(text)
    print(f"Atualizado até à GW{gws[-1] if gws else 0}.")


if __name__ == "__main__":
    main()
