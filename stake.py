import requests, json, logging, time
from datetime import datetime

log = logging.getLogger("stake")

def fetch_basketball_odds(proxy: str = None) -> list[dict]:
    """Fetch Stake.com basketball odds. Returns list of game dicts."""
    query = """
    query SportTournamentFixtureList($sport: String!, $groups: String!, $tournamentLimit: Int = 25, $fixtureCountLimit: Int = 20, $type: SportSearchEnum!) {
      slugSport(sport: $sport) {
        tournamentList(type: $type, limit: $tournamentLimit) {
          name
          fixtureList(type: $type, limit: $fixtureCountLimit) {
            name
            data { ... on SportFixtureDataMatch { competitors { name } } }
            groups(groups: [$groups], status: [active]) {
              templates(limit: 10, includeEmpty: false) {
                markets(limit: 5) { name status specifiers outcomes { name odds active } }
              }
            }
          }
        }
      }
    }
    """
    payload = {"query": query, "variables": {"sport": "basketball", "type": "upcoming", "groups": "main", "tournamentLimit": 25, "fixtureCountLimit": 20}}

    proxies = {"https": proxy} if proxy else None

    for attempt in range(3):
        data = _call_graphql(payload, proxies)
        if data:
            games = []
            seen = set()
            for tournament in data.get("data", {}).get("slugSport", {}).get("tournamentList", []):
                for fixture in tournament.get("fixtureList", []):
                    competitors = fixture.get("data", {}).get("competitors", [])
                    if len(competitors) < 2: continue
                    home, away = competitors[0]["name"], competitors[1]["name"]

                    for group in fixture.get("groups", []):
                        for template in group.get("templates", []):
                            for market in template.get("markets", []):
                                mn = market.get("name", "")
                                outcomes = market.get("outcomes", [])
                                if market.get("status") != "active" or len(outcomes) != 2: continue
                                sp = market.get("specifiers", "")

                                mk, ln = None, ""
                                if mn == "Winner (Incl. Overtime)":
                                    mk, ln = "Winner", ""
                                elif "over/under" in mn.lower() or "total" in mn.lower():
                                    mk, ln = "O/U", sp
                                elif "handicap" in mn.lower():
                                    mk, ln = "HCP", sp
                                else:
                                    continue

                                key = (home, away, mk, ln)
                                if key in seen: continue
                                seen.add(key)

                                games.append({
                                    "home": home, "away": away,
                                    "market": mk, "line": ln,
                                    "outcome1": outcomes[0]["name"],
                                    "odds1": float(outcomes[0]["odds"]),
                                    "outcome2": outcomes[1]["name"],
                                    "odds2": float(outcomes[1]["odds"]),
                                })
            log.info(f"Stake: {len(games)} markets")
            return games

        log.warning(f"Attempt {attempt+1} failed"), time.sleep(3)

    log.error("Stake failed after 3 attempts")
    return []

def _call_graphql(payload: dict, proxies: dict = None):
    """Try multiple strategies to call Stake GraphQL."""
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://stake.com/sports/basketball",
        "Origin": "https://stake.com", "x-language": "en",
        "Accept": "application/json",
    }

    # 1. Plain POST
    try:
        r = requests.post("https://stake.com/_api/graphql", json=payload, headers=headers, proxies=proxies, timeout=15)
        if r.status_code == 200: return r.json()
    except: pass

    # 2. Session with init
    try:
        s = requests.Session(); s.headers.update(headers)
        s.get("https://stake.com/sports/basketball", proxies=proxies, timeout=15)
        r = s.post("https://stake.com/_api/graphql", json=payload, proxies=proxies, timeout=15)
        if r.status_code == 200: return r.json()
    except: pass

    # 3. curl_cffi
    try:
        from curl_cffi import requests as cr
        for fp in ("chrome120", "safari17_0", "chrome124"):
            try:
                s = cr.Session(impersonate=fp, proxies=proxies)
                s.headers.update({"Content-Type": "application/json", "Referer": "https://stake.com/sports/basketball", "Origin": "https://stake.com", "x-language": "en"})
                r = s.post("https://stake.com/_api/graphql", json=payload, headers={"Content-Type": "application/json"}, timeout=15)
                if r.status_code == 200: return r.json()
            except: continue
    except: pass

    return None

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    games = fetch_basketball_odds()
    print(f"\nTotal: {len(games)} markets")
    for g in games[:5]:
        print(f"  {g['home']} vs {g['away']} | {g['market']} {g['line']}: {g['outcome1']}@{g['odds1']} / {g['outcome2']}@{g['odds2']}")
