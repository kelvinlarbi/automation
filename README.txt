===== BASKETBALL ODDS BOT =====
SportyBet (Ghana) + The Odds API cross-bookmaker comparison + arbitrage

1. DEPLOY TO RAILWAY (recommended):

   a) Push these files to a GitHub repo:
      git init
      git add .
      git commit -m "initial"
      gh repo create basketball-odds-bot --public --push

   b) Go to https://railway.app -> New Project -> Deploy from GitHub repo

   c) Add environment variables in Railway dashboard:
      TG_TOKEN      - Telegram bot token from @BotFather
      TG_CHAT_ID    - Your Telegram chat ID
      ODDS_API_KEY  - Free API key from https://the-odds-api.com

   d) Railway will auto-detect Nixpacks and start the bot.
      The healthcheck endpoint listens on $PORT (Railway sets this).

2. COMMANDS:
   /sportybet  - SportyBet odds
   /stake      - Stake odds (likely blocked)
   /oddsapi    - Odds from all bookmakers (via OddsAPI)
   /compare    - SportyBet vs bookmakers side-by-side
   /arb        - Scan for arbitrage opportunities
   /refresh    - Refresh data
   /status     - Show status + remaining API credits
   /help       - This menu

   Background arb monitor runs every 30 min and auto-alerts.

3. FILES:
   arbitrage.py    - Main bot
   stake.py        - Stake.com scraper (fallback, likely blocked)
   railway.json    - Railway config
   requirements.txt - Dependencies
