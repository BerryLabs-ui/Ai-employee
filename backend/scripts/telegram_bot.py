import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.telegram_service import TELEGRAM_API, bot_token, process_update


async def main():
    token = bot_token()
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set in backend/.env")
        print("1) Telegram -> @BotFather -> /newbot -> copy token")
        print("2) Add TELEGRAM_BOT_TOKEN=<token> to backend/.env and rerun")
        return
    offset = 0
    print("AI Employee Telegram bot polling started. Control+C to stop.")
    while True:
        try:
            async with httpx.AsyncClient(timeout=40.0) as client:
                r = await client.get(f"{TELEGRAM_API}/bot{token}/getUpdates",
                                     params={"offset": offset, "timeout": 30})
                updates = r.json().get("result", [])
            for upd in updates:
                offset = upd["update_id"] + 1
                await process_update(upd)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print("poll error:", exc)
            await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(main())
