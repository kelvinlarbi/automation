#!/usr/bin/env python3
"""
Basketball odds from SportyBet (Ghana) + The Odds API
SportyBet scraped directly. OddsAPI requires free API key (the-odds-api.com).
"""
import json, csv, sys, os, time, logging
from dataclasses import dataclass
from datetime import datetime, timezone
import requests

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("odds")

TG_TOKEN = os.environ.get("TG_TOKEN", "8725819448:AAFaQo5_MXQxRGin3CuTaqVqMmuC0UxlsjI")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "786312246")
ODDS_API_KEY = os.environ.get("ODDS_API_KEY", "0f5e72316d0f78a7e4bc955804d79ed7")

@dataclass
class Game:
    home: str; away: str
    market: str; line: str
    outcome1: str; odds1: float
    outcome2: str; odds2: float
    start_time: str = ""
    source: str = "SportyBet"

SB_URL = "https://www.sportybet.com/api/gh/factsCenter/pcUpcomingEvents?sportId=sr%3Asport%3A2&marketId=219%2C18%2C223%2C1%2C14%2C11&pageSize=100&pageNum=1&option=1"
SB_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Referer": "https://www.sportybet.com/gh/sport/basketball",
}

def ms_to_str(ms):
    try: return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%d %b %H:%M")
    except: return ""

def fetch_games() -> list[Game]:
    for attempt in range(3):
        try:
            r = requests.get(SB_URL, headers=SB_HEADERS, timeout=15)
            log.info(f"SportyBet: {r.status_code} len={len(r.text)}")
            if r.status_code != 200 or len(r.text) < 100:
                time.sleep(5); continue

            data = r.json()
            games = []
            seen = set()

            for tournament in data.get("data", {}).get("tournaments", []):
                for event in tournament.get("events", []):
                    home = event.get("homeTeamName", "")
                    away = event.get("awayTeamName", "")
                    start = ms_to_str(event.get("estimateStartTime"))
                    if not home or not away: continue

                    for market in event.get("markets", []):
                        mn = market.get("name", "")
                        st = market.get("status", 1)
                        outcomes = market.get("outcomes", [])
                        if len(outcomes) != 2 or st != 0: continue
                        desc = market.get("desc", "")
                        mg = market.get("farNearOdds")

                        if mn == "Winner (incl. overtime)":
                            mk = "Winner"
                            ln = ""
                        elif mn == "Over/Under" and mg == 1:
                            mk = "O/U"
                            ln = desc
                        elif mn == "Handicap (incl. overtime)" and mg == 1:
                            mk = "HCP"
                            ln = desc
                        else:
                            continue

                        key = (home, away, mk, ln)
                        if key in seen: continue
                        seen.add(key)

                        games.append(Game(home, away, mk, ln,
                            outcomes[0]["desc"], float(outcomes[0]["odds"]),
                            outcomes[1]["desc"], float(outcomes[1]["odds"]),
                            start))

            log.info(f"Games: {len(games)} markets")
            return games

        except Exception as e:
            log.warning(f"Attempt {attempt+1}: {e}"), time.sleep(5)

    log.error("SportyBet failed after 3 attempts")
    return []

# ── The Odds API fetch ────────────────────────────────

OA_BASKETBALL_SPORTS = ["basketball_nba", "basketball_wnba", "basketball_ncaab"]
OA_BASE = "https://api.the-odds-api.com/v4"

def fetch_oddsapi_games(sports=None, regions="eu,us", markets="h2h,spreads,totals") -> list[Game]:
    key = ODDS_API_KEY
    if not key:
        log.warning("No ODDS_API_KEY set")
        return []
    if sports is None:
        sports = OA_BASKETBALL_SPORTS
    games = []
    seen = set()
    for sport in sports:
        try:
            r = requests.get(
                f"{OA_BASE}/sports/{sport}/odds",
                params={"apiKey": key, "regions": regions, "markets": markets,
                        "oddsFormat": "decimal", "dateFormat": "iso"},
                timeout=15)
            if r.status_code != 200:
                log.warning(f"OddsAPI {sport}: {r.status_code}")
                continue
            data = r.json()
            log.info(f"OddsAPI {sport}: {len(data)} events")
            for event in data:
                home = event.get("home_team", "")
                away = event.get("away_team", "")
                start = event.get("commence_time", "")
                if start:
                    try:
                        start = datetime.fromisoformat(start.replace("Z", "+00:00")).strftime("%d %b %H:%M")
                    except:
                        pass
                if not home or not away: continue
                for bm in event.get("bookmakers", []):
                    src = bm.get("title", "Unknown")
                    for mkt in bm.get("markets", []):
                        mk = mkt.get("key", "")
                        outcomes = mkt.get("outcomes", [])
                        if len(outcomes) != 2: continue
                        if mk == "h2h":
                            mk_name = "Winner"
                            ln = ""
                        elif mk == "spreads":
                            mk_name = "HCP"
                            ln = str(outcomes[0].get("point", ""))
                        elif mk == "totals":
                            mk_name = "O/U"
                            ln = str(outcomes[0].get("point", ""))
                        else:
                            continue
                        key = (home, away, mk_name, ln, src)
                        if key in seen: continue
                        seen.add(key)
                        games.append(Game(home, away, mk_name, ln,
                            outcomes[0]["name"], float(outcomes[0]["price"]),
                            outcomes[1]["name"], float(outcomes[1]["price"]),
                            start, src))
        except Exception as e:
            log.warning(f"OddsAPI {sport}: {e}")
    log.info(f"OddsAPI total: {len(games)} markets")
    return games

# ── Stake fetch (fallback, likely blocked) ──────────

def fetch_stake_games() -> list[Game]:
    try:
        from stake import fetch_basketball_odds
        raw = fetch_basketball_odds()
        games = []
        seen = set()
        for g in raw:
            key = (g["home"], g["away"], g["market"], g["line"])
            if key in seen: continue
            seen.add(key)
            games.append(Game(g["home"], g["away"], g["market"], g["line"],
                g["outcome1"], g["odds1"], g["outcome2"], g["odds2"],
                source="Stake"))
        log.info(f"Stake: {len(games)} markets")
        return games
    except Exception as e:
        log.warning(f"Stake unavailable: {e}")
        return []

# ── Comparison ───────────────────────────────────────

def build_comparison(sb_games: list[Game], oa_games: list[Game]) -> str:
    by_game = {}
    for g in sb_games:
        by_game.setdefault((g.home, g.away, g.market, g.line), {})["SportyBet"] = g
    for g in oa_games:
        by_game.setdefault((g.home, g.away, g.market, g.line), {})[g.source] = g
    lines = ["<b>SportyBet vs Other Bookmakers</b>\n"]
    for (home, away, mk, ln), odds in by_game.items():
        lines.append(f"\n<b>{home} vs {away}</b>")
        lines.append(f"  Market: {mk} {ln}".rstrip())
        best1 = max(v.odds1 for v in odds.values())
        best2 = max(v.odds2 for v in odds.values())
        for src in sorted(odds):
            g = odds[src]
            tag1 = " ← best" if g.odds1 >= best1 else ""
            tag2 = " ← best" if g.odds2 >= best2 else ""
            lines.append(f"  {src:15s}: {g.outcome1} @ {g.odds1:.2f}{tag1}  |  {g.outcome2} @ {g.odds2:.2f}{tag2}")
    lines.append(f"\n{len(by_game)} game/market combos")
    return "\n".join(lines)

# ── Arbitrage Detection ──────────────────────────────

ARB_MIN_PCT = 0.1
ARB_INTERVAL = 1800

def _norm(name, home, away):
    lowered = name.lower()
    if lowered == "home" or lowered.startswith("home "):
        return home + name[len("Home"):]
    if lowered == "away" or lowered.startswith("away "):
        return away + name[len("Away"):]
    return name

def find_arbitrage(all_games: list[Game]) -> list[dict]:
    by_game = {}
    for g in all_games:
        key = (g.home, g.away, g.market, g.line)
        if key not in by_game:
            by_game[key] = {"home": g.home, "away": g.away,
                            "market": g.market, "line": g.line,
                            "start": g.start_time, "best": {}}
        d = by_game[key]
        n1 = _norm(g.outcome1, g.home, g.away)
        n2 = _norm(g.outcome2, g.home, g.away)
        for name, odds, src in [(n1, g.odds1, g.source), (n2, g.odds2, g.source)]:
            if name not in d["best"] or odds > d["best"][name][0]:
                d["best"][name] = (odds, src)

    opps = []
    for key, d in by_game.items():
        best = d["best"]
        if len(best) != 2:
            continue
        items = list(best.items())
        ip = 1.0 / items[0][1][0] + 1.0 / items[1][1][0]
        profit = round((1.0 - ip) * 100, 2)
        if profit > ARB_MIN_PCT:
            out1, (odds1, src1) = items[0]
            out2, (odds2, src2) = items[1]
            opps.append({"home": d["home"], "away": d["away"],
                         "market": d["market"], "line": d["line"],
                         "start": d["start"],
                         "outcome1": out1, "odds1": odds1, "book1": src1,
                         "outcome2": out2, "odds2": odds2, "book2": src2,
                         "profit": profit})
    opps.sort(key=lambda x: x["profit"], reverse=True)
    return opps

def format_arbitrage(opps: list[dict]) -> str:
    if not opps:
        return "No arbitrage opportunities found."
    lines = ["<b>Arbitrage Opportunities</b>\n"]
    for o in opps:
        lines.append(f"\n<b>{o['home']} vs {o['away']}</b>  <code>{o['start']}</code>")
        lines.append(f"  {o['market']} {o['line']}".rstrip())
        lines.append(f"  {o['outcome1']} @ {o['odds1']:.2f} ({o['book1']})")
        lines.append(f"  {o['outcome2']} @ {o['odds2']:.2f} ({o['book2']})")
        lines.append(f"  <b>Profit: {o['profit']:.2f}%</b>")
    lines.append(f"\n{len(opps)} opportunities")
    return "\n".join(lines)

def arb_monitor_loop(tg_token: str, tg_chat: str):
    log.info(f"Arb monitor started (interval={ARB_INTERVAL}s)")
    while True:
        try:
            time.sleep(ARB_INTERVAL)
            log.info("Arb monitor: checking...")
            oa = fetch_oddsapi_games(sports=["basketball_nba"], regions="eu", markets="h2h")
            sb = fetch_games()
            opps = find_arbitrage(oa + sb)
            if opps:
                tg_send(tg_token, tg_chat, format_arbitrage(opps))
                log.info(f"Arb monitor: {len(opps)} opps found, alert sent")
            else:
                log.info("Arb monitor: no opps")
        except Exception as e:
            log.warning(f"Arb monitor error: {e}")

# ── Telegram ─────────────────────────────────────────

TG_OK = True
TG_MAX = 4000

def tg_send(token: str, chat_id: str, text: str):
    global TG_OK
    try:
        chunks = [text[i:i+TG_MAX] for i in range(0, len(text), TG_MAX)] if len(text) > TG_MAX else [text]
        for c in chunks:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": c, "parse_mode": "HTML"}, timeout=15)
            if r.status_code != 200:
                log.warning(f"TG error: {r.text}"); return
        log.info(f"TG sent ({len(chunks)} chunk{'s' if len(chunks)>1 else ''})")
    except Exception as e:
        log.warning(f"TG unreachable: {e}"); TG_OK = False

# ── Interactive Bot ──────────────────────────────────

CACHE = {"sb": [], "st": [], "oa": [], "updated": ""}

def start_healthcheck():
    import http.server, threading
    PORT = int(os.environ.get("PORT", 8080))
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *a): pass
    t = threading.Thread(target=lambda: http.server.HTTPServer(("0.0.0.0", PORT), H).serve_forever(), daemon=True)
    t.start()
    log.info(f"Healthcheck on port {PORT}")

def format_games(games: list[Game], title: str = "SportyBet") -> str:
    if not games: return f"No {title} games available."
    lines = [f"<b>{title} Basketball Odds</b>\n"]
    for g in games:
        if g.start_time:
            lines.append(f"<b>{g.home} vs {g.away}</b>  <code>{g.start_time}</code>")
        else:
            lines.append(f"<b>{g.home} vs {g.away}</b>")
        lines.append(f"  {g.market} {g.line}: {g.outcome1} @ {g.odds1}  |  {g.outcome2} @ {g.odds2}")
    lines.append(f"\n{len(games)} markets")
    return "\n".join(lines)

def bot_refresh() -> str:
    global CACHE
    sb = fetch_games()
    st = fetch_stake_games()
    oa = fetch_oddsapi_games()
    bms = len(set((g.home, g.away, g.market, g.line, g.source) for g in oa))
    CACHE = {"sb": sb, "st": st, "oa": oa, "updated": datetime.now().strftime("%H:%M:%S")}
    if not sb: return "SportyBet returned no data."
    msg = f"Refreshed: {len(sb)} markets (SportyBet)"
    if st: msg += f", {len(st)} markets (Stake)"
    else: msg += ", Stake unavailable"
    if oa: msg += f", {len(oa)} markets (OddsAPI, {bms} bookmakers)"
    return msg

def bot_listen(tg_token: str, tg_chat: str):
    start_healthcheck()
    log.info("Bot started")
    bot_refresh()
    last = 0

    while True:
        try:
            r = requests.post(f"https://api.telegram.org/bot{tg_token}/getUpdates",
                json={"offset": last + 1, "timeout": 30}, timeout=35)
            if r.status_code != 200: time.sleep(5); continue
            for u in r.json().get("result", []):
                last = u["update_id"]
                msg = u.get("message", {})
                cid = str(msg.get("chat", {}).get("id", ""))
                text = (msg.get("text") or "").strip().lower()
                if not cid or not text: continue

                if text == "/start":
                    tg_send(tg_token, cid,
                        "<b>Basketball Odds Bot</b>\n\n"
                        "/sportybet - SportyBet odds\n"
                        "/stake - Stake odds\n"
                        "/oddsapi - OddsAPI bookmaker odds\n"
                        "/compare - cross-bookmaker comparison\n"
                        "/arb - find arbitrage opportunities\n"
                        "/refresh - refresh data\n"
                        "/status - status\n"
                        "/help - this")

                elif text in ("/help", "/start@"):
                    tg_send(tg_token, cid,
                        "/sportybet - SportyBet odds\n/stake - Stake odds\n"
                        "/oddsapi - OddsAPI odds\n/compare - cross-bookmaker comparison\n"
                        "/arb - find arbitrage\n/refresh - refresh\n/status - status")

                elif text == "/status":
                    c = CACHE
                    oa = c["oa"]
                    bms = set(g.source for g in oa)
                    creds = ""
                    try:
                        r = requests.get(f"{OA_BASE}/sports", params={"apiKey": ODDS_API_KEY}, timeout=10)
                        rem = r.headers.get("x-requests-remaining", "?")
                        creds = f"\nOA credits: {rem} remaining"
                    except:
                        pass
                    tg_send(tg_token, cid,
                        f"<b>Status</b>\n"
                        f"SportyBet: {len(c['sb'])} markets\n"
                        f"Stake: {len(c['st'])} markets\n"
                        f"OddsAPI: {len(oa)} markets ({len(bms)} bookmakers){creds}\n"
                        f"Updated: {c['updated'] or 'never'}")

                elif text == "/refresh":
                    tg_send(tg_token, cid, bot_refresh())

                elif text in ("/sportybet", "/sporty"):
                    tg_send(tg_token, cid, format_games(CACHE["sb"]))

                elif text in ("/stake", "/stakecom"):
                    tg_send(tg_token, cid, format_games(CACHE["st"], "Stake"))

                elif text == "/oddsapi":
                    oa = CACHE["oa"]
                    bms = sorted(set(g.source for g in oa))
                    tg_send(tg_token, cid,
                        format_games(oa, f"OddsAPI ({', '.join(bms[:5])}{'...' if len(bms)>5 else ''})"))

                elif text == "/compare":
                    tg_send(tg_token, cid, build_comparison(CACHE["sb"], CACHE["oa"]))

                elif text in ("/arb", "/arbitrage"):
                    all_g = CACHE["sb"] + CACHE["oa"]
                    opps = find_arbitrage(all_g)
                    tg_send(tg_token, cid, format_arbitrage(opps))

        except Exception as e:
            log.warning(f"Bot error: {e}"), time.sleep(5)

def main():
    import argparse
    ap = argparse.ArgumentParser(description="SportyBet basketball odds bot")
    ap.add_argument("--tg-token", default=TG_TOKEN)
    ap.add_argument("--tg-chat", default=TG_CHAT_ID)
    ap.add_argument("--once", action="store_true", help="Fetch and send once")
    ap.add_argument("--bot", action="store_true", help="Interactive bot")
    ap.add_argument("--test-tg", action="store_true", help="Test Telegram")
    args = ap.parse_args()

    if args.test_tg:
        global TG_OK
        if not args.tg_token: print("No TG_TOKEN"); return
        TG_OK = True
        tg_send(args.tg_token, args.tg_chat, "Test - Bot working.")
        print("OK" if TG_OK else "FAIL")
        return

    if not args.tg_token:
        print("TG_TOKEN required"); return

    if args.bot:
        import threading
        t = threading.Thread(target=arb_monitor_loop, args=(args.tg_token, args.tg_chat), daemon=True)
        t.start()
        bot_listen(args.tg_token, args.tg_chat)
    elif args.once:
        sb = fetch_games()
        st = fetch_stake_games()
        oa = fetch_oddsapi_games()
        if sb: tg_send(args.tg_token, args.tg_chat, format_games(sb))
        if st: tg_send(args.tg_token, args.tg_chat, format_games(st, "Stake"))
        if oa: tg_send(args.tg_token, args.tg_chat, format_games(oa, "OddsAPI"))
        if sb and oa: tg_send(args.tg_token, args.tg_chat, build_comparison(sb, oa))
    else:
        sb = fetch_games()
        st = fetch_stake_games()
        oa = fetch_oddsapi_games()
        if sb: print(format_games(sb))
        if st: print(format_games(st, "Stake"))
        if oa: print(format_games(oa, "OddsAPI"))

if __name__ == "__main__":
    main()
