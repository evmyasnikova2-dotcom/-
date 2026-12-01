# NyxGiftWatcher 🎁

A small Python notifier for NyxGram's Bot API. It watches `getAvailableGifts` and sends a private message when newly listed gifts appear.

## Features
- Uses NyxGram API endpoint (`https://nyxgram.new.tg`)
- Polls gift availability at a configurable interval
- Saves a baseline on first launch (no initial notification flood)
- Notifies only about gifts that appear after the baseline
- Private admin allowlist via numeric `ADMIN_ID`
- `/start`, `/help`, `/status`, `/check`
- Token stored in `.env`, ignored by Git
- No purchases, gifting, or personal-account access

## Setup

1. Create a bot in NyxGram's `@BotFather` with `/newbot`.
2. Copy the bot token.
3. Copy `.env.example` to `.env` and fill in:
   - `NYXGRAM_BOT_TOKEN`
   - `ADMIN_ID` — your numeric NyxGram user ID
4. Install dependencies:
   ```bash
   python -m venv .venv
   # Windows: .venv\\Scripts\\activate
   # Linux/macOS/Termux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
5. Start:
   ```bash
   python main.py
   ```
6. Open the bot in NyxGram and send `/start`.

## Configuration
- `POLL_SECONDS`: interval between gift checks (minimum 10 seconds; default 30)
- `API_BASE`: API server URL
- `LOG_LEVEL`: `INFO`, `WARNING`, etc.

## GitHub
Never commit `.env` or your token. Commit `.env.example` only. If a token accidentally gets published, revoke it in BotFather and create a replacement.

## Notes
The API documentation lists `getAvailableGifts`, `sendGift`, and `giftPremiumSubscription`. This project intentionally uses only `getAvailableGifts` and sends notifications; it does not automate purchases.
