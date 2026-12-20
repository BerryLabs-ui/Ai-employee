from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = {}

FILES["app/config.py"] = '''from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    erpnext_base_url: str = "http://localhost:8081"
    erpnext_api_key: str = ""
    erpnext_api_secret: str = ""
    database_url: str = "postgresql+psycopg://ai_employee:ai_employee_pass@localhost:5433/ai_employee"

    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""

    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""

    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_refresh_token: str = ""
    zoho_organization_id: str = ""
    zoho_accounts_base: str = "https://accounts.zoho.com"
    zoho_books_api_base: str = "https://www.zohoapis.com/books/v3"


settings = Settings()
'''

FILES["app/services/telegram_service.py"] = '''import os
from typing import Any

import httpx

from app.config import settings

TELEGRAM_API = "https://api.telegram.org"


def bot_token() -> str:
    return settings.telegram_bot_token


def api_base() -> str:
    return os.getenv("AI_EMPLOYEE_API_BASE", "http://127.0.0.1:8000")


async def tg(method: str, **payload: Any) -> dict:
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(f"{TELEGRAM_API}/bot{bot_token()}/{method}", json=payload)
        return r.json()


async def _download_file(file_id: str) -> bytes:
    token = bot_token()
    async with httpx.AsyncClient(timeout=60.0) as client:
        meta = await client.get(f"{TELEGRAM_API}/bot{token}/getFile", params={"file_id": file_id})
        file_path = (meta.json().get("result") or {}).get("file_path")
        if not file_path:
            raise RuntimeError("getFile failed")
        r = await client.get(f"{TELEGRAM_API}/file/bot{token}/{file_path}")
        r.raise_for_status()
        return r.content


def format_result(data: dict) -> str:
    status = data.get("status", "unknown")
    top = data.get("top_match")
    if not top:
        return "Product not recognized. " + str(data.get("message", ""))
    lines = []
    if status == "matched":
        lines.append("MATCHED - " + str(round(top.get("confidence", 0) * 100)) + "% confidence")
    elif status == "uncertain":
        lines.append("PLEASE CONFIRM - best match " + str(round(top.get("confidence", 0) * 100)) + "%")
    else:
        lines.append("NOT RECOGNIZED - rejected (below threshold)")
    lines.append(str(data.get("message", "")))
    lines.append("")
    lines.append("Product: " + str(top.get("product_name")))
    lines.append("SKU: " + str(top.get("sku")))
    lines.append("Brand: " + str(top.get("brand") or "-"))
    lines.append("Size / UOM: " + str(top.get("uom")))
    lines.append("Available stock: " + str(top.get("available_stock")) + " " + str(top.get("uom")))
    lines.append("Selling price: " + str(top.get("selling_price")) + " " + str(top.get("currency")))
    lines.append("Warehouse: " + str(top.get("warehouse") or "N/A"))
    similar = data.get("similar_products") or []
    if similar:
        lines.append("")
        lines.append("Similar products:")
        for s in similar[:3]:
            lines.append("- " + str(s.get("product_name")) + " (" + str(s.get("sku")) + ")")
    return "\\n".join(lines)


async def recognize_bytes(content: bytes, filename: str = "photo.jpg") -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.post(
            api_base() + "/api/v1/recognition/search",
            files={"file": (filename, content, "image/jpeg")},
        )
        r.raise_for_status()
        return r.json()


async def process_update(update: dict) -> None:
    if not bot_token():
        return
    message = update.get("message") or update.get("edited_message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if not chat_id:
        return
    text = (message.get("text") or "").strip()
    if text in ("/start", "/help"):
        await tg("sendMessage", chat_id=chat_id,
                 text="AI Employee ready.\\nSend a product photo to get SKU, live stock, selling price and warehouse from the company ERP.")
        return
    photos = message.get("photo") or []
    document = message.get("document") or {}
    file_id = None
    if photos:
        file_id = photos[-1].get("file_id")
    elif str(document.get("mime_type") or "").startswith("image/"):
        file_id = document.get("file_id")
    if not file_id:
        if text:
            await tg("sendMessage", chat_id=chat_id, text="Please send a product photo (image).")
        return
    try:
        content = await _download_file(file_id)
        data = await recognize_bytes(content)
        reply = format_result(data)
    except Exception as exc:
        reply = "Error contacting AI Employee backend: " + str(exc)
    await tg("sendMessage", chat_id=chat_id, text=reply)
'''

FILES["scripts/telegram_bot.py"] = '''import asyncio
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
'''

FILES["app/services/whatsapp_service.py"] = '''import httpx

from app.config import settings

GRAPH = "https://graph.facebook.com/v20.0"


def _headers() -> dict:
    return {"Authorization": "Bearer " + settings.whatsapp_token}


async def _download_media(media_id: str) -> bytes:
    async with httpx.AsyncClient(timeout=60.0) as client:
        meta = await client.get(GRAPH + "/" + media_id, headers=_headers())
        meta.raise_for_status()
        url = meta.json().get("url")
        r = await client.get(url, headers=_headers())
        r.raise_for_status()
        return r.content


async def _send_text(phone_number_id: str, to: str, text: str) -> None:
    async with httpx.AsyncClient(timeout=30.0) as client:
        await client.post(
            GRAPH + "/" + phone_number_id + "/messages",
            headers=_headers(),
            json={"messaging_product": "whatsapp", "to": to, "type": "text",
                  "text": {"body": text[:4000]}},
        )


async def process_whatsapp_payload(payload: dict) -> None:
    if not settings.whatsapp_token or not settings.whatsapp_phone_number_id:
        return
    try:
        entry = (payload.get("entry") or [])[0]
        change = (entry.get("changes") or [])[0]
        value = change.get("value") or {}
        messages = value.get("messages") or []
        if not messages:
            return
        msg = messages[0]
        sender = msg.get("from")
        phone_number_id = settings.whatsapp_phone_number_id
        if msg.get("type") == "text":
            text = (msg.get("text") or {}).get("body", "").strip().lower()
            if text in ("hi", "hello", "help", "start"):
                await _send_text(phone_number_id, sender,
                                 "AI Employee ready. Send a product photo to get SKU, live stock, selling price and warehouse.")
            else:
                await _send_text(phone_number_id, sender, "Please send a product photo (image).")
            return
        if msg.get("type") != "image":
            await _send_text(phone_number_id, sender, "Please send a product photo (image).")
            return
        media_id = (msg.get("image") or {}).get("id")
        content = await _download_media(media_id)
        from app.services.telegram_service import format_result, recognize_bytes
        data = await recognize_bytes(content, filename="whatsapp.jpg")
        await _send_text(phone_number_id, sender, format_result(data))
    except Exception as exc:
        print("whatsapp processing error:", exc)
'''

FILES["app/services/zoho_books.py"] = '''from typing import Any

import httpx

from app.config import settings


class ZohoNotConfigured(Exception):
    pass


class ZohoBooksClient:
    def __init__(self) -> None:
        self.client_id = settings.zoho_client_id
        self.client_secret = settings.zoho_client_secret
        self.refresh_token = settings.zoho_refresh_token
        self.org_id = settings.zoho_organization_id
        self.accounts_base = settings.zoho_accounts_base.rstrip("/")
        self.api_base = settings.zoho_books_api_base.rstrip("/")
        self._access_token: str | None = None
        if not self.is_configured():
            raise ZohoNotConfigured("Zoho Books OAuth credentials are not configured")

    @staticmethod
    def is_configured() -> bool:
        return all([settings.zoho_client_id, settings.zoho_client_secret,
                    settings.zoho_refresh_token, settings.zoho_organization_id])

    async def _token(self) -> str:
        if self._access_token:
            return self._access_token
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(self.accounts_base + "/oauth/v2/token",
                                  data={"refresh_token": self.refresh_token,
                                        "client_id": self.client_id,
                                        "client_secret": self.client_secret,
                                        "grant_type": "refresh_token"})
            data = r.json()
        token = data.get("access_token")
        if not token:
            raise ZohoNotConfigured("Zoho token refresh failed")
        self._access_token = token
        return token

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict:
        token = await self._token()
        p = dict(params or {})
        p["organization_id"] = self.org_id
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.get(self.api_base + path,
                                 headers={"Authorization": "Zoho-oauthtoken " + token},
                                 params=p)
        if r.status_code >= 400:
            raise RuntimeError("Zoho Books error " + str(r.status_code))
        return r.json()

    async def list_items(self) -> list[dict[str, Any]]:
        data = await self._get("/items", params={"per_page": 200})
        items = data.get("items", []) or []
        return [{
            "name": it.get("sku") or str(it.get("item_id")),
            "item_name": it.get("name"),
            "item_group": it.get("group_name"),
            "brand": it.get("brand"),
            "stock_uom": it.get("unit"),
            "disabled": it.get("status") == "inactive",
            "stock_on_hand": it.get("stock_on_hand"),
            "rate": it.get("rate"),
        } for it in items]

    async def list_item_prices(self, price_list: str | None = None) -> list[dict[str, Any]]:
        items = await self.list_items()
        return [{"item_code": it["name"],
                 "price_list": price_list or "Standard Selling",
                 "price_list_rate": it.get("rate"), "currency": "AED",
                 "uom": it.get("stock_uom")} for it in items if it.get("rate") is not None]

    async def list_stock_bins(self, warehouse: str | None = None) -> list[dict[str, Any]]:
        items = await self.list_items()
        return [{"item_code": it["name"],
                 "warehouse": warehouse or "Zoho Books (organization stock)",
                 "actual_qty": float(it.get("stock_on_hand") or 0),
                 "reserved_qty": 0.0,
                 "projected_qty": float(it.get("stock_on_hand") or 0)} for it in items]
'''

FILES["app/routers/__init__.py"] = ""

FILES["app/routers/integrations.py"] = '''import asyncio
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse

from app.config import settings
from app.services.telegram_service import process_update
from app.services.whatsapp_service import process_whatsapp_payload
from app.services.zoho_books import ZohoBooksClient, ZohoNotConfigured

router = APIRouter()

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"


@router.get("/dashboard")
async def dashboard_page():
    path = STATIC_DIR / "dashboard.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="dashboard.html not found")
    return FileResponse(path)


@router.post("/api/v1/telegram/webhook")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = None):
    secret = settings.telegram_webhook_secret
    if secret and x_telegram_bot_api_secret_token != secret:
        raise HTTPException(status_code=403, detail="Invalid Telegram secret token")
    update = await request.json()
    asyncio.create_task(process_update(update))
    return {"ok": True}


@router.get("/api/v1/whatsapp/webhook")
async def whatsapp_verify(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_verify_token: str = Query(alias="hub.verify_token", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
):
    if settings.whatsapp_verify_token and hub_verify_token == settings.whatsapp_verify_token:
        return PlainTextResponse(hub_challenge)
    raise HTTPException(status_code=403, detail="Invalid WhatsApp verify token")


@router.post("/api/v1/whatsapp/webhook")
async def whatsapp_webhook(request: Request):
    payload = await request.json()
    asyncio.create_task(process_whatsapp_payload(payload))
    return {"ok": True}


@router.get("/api/v1/zoho/status")
async def zoho_status() -> dict:
    if not ZohoBooksClient.is_configured():
        return {"configured": False, "connected": False,
                "detail": "Set ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET, ZOHO_REFRESH_TOKEN, ZOHO_ORGANIZATION_ID"}
    try:
        client = ZohoBooksClient()
        items = await client.list_items()
        return {"configured": True, "connected": True, "items_count": len(items)}
    except ZohoNotConfigured as exc:
        return {"configured": False, "connected": False, "detail": str(exc)}
    except Exception as exc:
        return {"configured": True, "connected": False, "detail": str(exc)}


@router.get("/api/v1/integrations/status")
async def integrations_status() -> dict:
    return {
        "erpnext": {"base_url": settings.erpnext_base_url,
                    "configured": bool(settings.erpnext_api_key and settings.erpnext_api_secret),
                    "read_only": True},
        "telegram": {"configured": bool(settings.telegram_bot_token),
                     "webhook_path": "/api/v1/telegram/webhook",
                     "run": "python scripts/telegram_bot.py"},
        "whatsapp": {"configured": bool(settings.whatsapp_token and settings.whatsapp_phone_number_id),
                     "webhook_path": "/api/v1/whatsapp/webhook",
                     "mode": "WhatsApp Cloud API webhook (needs Meta credentials + HTTPS)"},
        "zoho_books": {"configured": ZohoBooksClient.is_configured(),
                       "status_endpoint": "/api/v1/zoho/status"},
        "dashboard": {"url": "/dashboard", "demo_ui": "/demo", "api_docs": "/docs"},
    }
'''

FILES["static/dashboard.html"] = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AI Employee — Company Dashboard</title>
<style>
  body { margin:0; font-family: Inter, system-ui, sans-serif; background:#0b1220; color:#e2e8f0; }
  .top { padding:22px 32px; background:linear-gradient(135deg,#111c33,#0b1220); border-bottom:1px solid #1e293b; display:flex; justify-content:space-between; align-items:center; }
  .top h1 { margin:0; font-size:22px; }
  .top p { margin:4px 0 0; color:#94a3b8; font-size:13px; }
  .top a { color:#60a5fa; text-decoration:none; font-size:13px; margin-left:14px; }
  .wrap { max-width:1200px; margin:26px auto; padding:0 20px; }
  .kpis { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:22px; }
  .kpi { background:#111c33; border:1px solid #1e293b; border-radius:12px; padding:16px; }
  .kpi .v { font-size:26px; font-weight:700; }
  .kpi .l { font-size:12px; color:#94a3b8; margin-top:4px; }
  .card { background:#111c33; border:1px solid #1e293b; border-radius:12px; padding:18px; margin-bottom:18px; }
  .card h2 { margin:0 0 12px; font-size:16px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th, td { text-align:left; padding:8px 6px; border-bottom:1px solid #1e293b; }
  th { color:#94a3b8; font-weight:600; }
  .pill { padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }
  .ok { background:#064e3b; color:#6ee7b7; }
  .warn { background:#78350f; color:#fcd34d; }
  .bad { background:#7f1d1d; color:#fca5a5; }
  input[type=file] { padding:10px; background:#0b1220; border:1px dashed #475569; border-radius:8px; color:#cbd5e1; }
  .row { display:flex; justify-content:space-between; padding:6px 0; border-bottom:1px solid #1e293b; font-size:13px; }
  .row span:first-child { color:#94a3b8; }
  .muted { color:#64748b; font-size:12px; }
</style>
</head>
<body>
<div id="root"></div>
<script crossorigin src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
<script crossorigin src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>
<script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>
<script type="text/babel" data-presets="env,react">
const { useEffect, useState, useCallback } = React;

function App() {
  const [products, setProducts] = useState([]);
  const [bins, setBins] = useState([]);
  const [prices, setPrices] = useState([]);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    setErr("");
    try {
      const [p, s, pr] = await Promise.all([
        fetch("/api/v1/products").then(r => r.json()),
        fetch("/api/v1/stock").then(r => r.json()),
        fetch("/api/v1/prices").then(r => r.json()),
      ]);
      setProducts(p.items || []);
      setBins(s.stock || []);
      setPrices(pr.prices || []);
    } catch (e) { setErr(String(e)); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const stockBySku = {};
  bins.forEach(b => {
    const k = b.item_code;
    stockBySku[k] = stockBySku[k] || { total: 0, warehouses: [] };
    stockBySku[k].total += Number(b.actual_qty || 0);
    if (b.warehouse) stockBySku[k].warehouses.push(b.warehouse);
  });
  const priceBySku = {};
  prices.forEach(p => { priceBySku[p.item_code] = p; });

  const totalStock = bins.reduce((a, b) => a + Number(b.actual_qty || 0), 0);
  const warehouseCount = new Set(bins.map(b => b.warehouse).filter(Boolean)).size;

  async function recognize(e) {
    const f = e.target.files[0];
    if (!f) return;
    setBusy(true); setResult(null);
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await fetch("/api/v1/recognition/search", { method: "POST", body: fd });
      setResult(await r.json());
    } catch (ex) { setResult({ status: "error", message: String(ex) }); }
    setBusy(false);
  }

  const t = result && result.top_match;

  return (
    <div>
      <div className="top">
        <div>
          <h1>AI Employee — Company Dashboard</h1>
          <p>Live ERPNext products, stock and selling prices · visual product recognition</p>
        </div>
        <div>
          <a href="/demo">Demo UI</a>
          <a href="/docs">API Docs</a>
          <a href="/api/v1/integrations/status" target="_blank">Integrations</a>
        </div>
      </div>
      <div className="wrap">
        {err && <p style={{color:"#fca5a5"}}>{err}</p>}
        <div className="kpis">
          <div className="kpi"><div className="v">{products.length}</div><div className="l">Products in ERPNext</div></div>
          <div className="kpi"><div className="v">{totalStock}</div><div className="l">Total stock (Nos)</div></div>
          <div className="kpi"><div className="v">{warehouseCount}</div><div className="l">Warehouses</div></div>
          <div className="kpi"><div className="v">{prices.length}</div><div className="l">Selling prices (AED)</div></div>
        </div>
        <div className="card">
          <h2>Product Catalogue (live from ERPNext)</h2>
          <table>
            <thead><tr><th>SKU</th><th>Name</th><th>Group</th><th>Stock</th><th>Warehouse</th><th>Price</th></tr></thead>
            <tbody>
              {products.map(p => {
                const st = stockBySku[p.name] || { total: 0, warehouses: [] };
                const pr = priceBySku[p.name] || {};
                return (
                  <tr key={p.name}>
                    <td>{p.name}</td>
                    <td>{p.item_name}</td>
                    <td>{p.item_group || "-"}</td>
                    <td>{st.total}</td>
                    <td>{(st.warehouses[0] || "-")}</td>
                    <td>{pr.price_list_rate ? pr.price_list_rate + " " + (pr.currency || "AED") : "-"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="card">
          <h2>Visual Product Recognition</h2>
          <input type="file" accept="image/*" onChange={recognize} />
          {busy && <p className="muted">Recognizing...</p>}
          {result && !t && <p>{result.message}</p>}
          {t && (
            <div>
              <div className={"pill " + (result.status === "matched" ? "ok" : result.status === "uncertain" ? "warn" : "bad")}>
                {result.status.toUpperCase()} · {Math.round((t.confidence || 0) * 100)}%
              </div>
              <p className="muted">{result.message}</p>
              <div className="row"><span>Product</span><span>{t.product_name}</span></div>
              <div className="row"><span>SKU</span><span>{t.sku}</span></div>
              <div className="row"><span>Stock</span><span>{t.available_stock} {t.uom}</span></div>
              <div className="row"><span>Price</span><span>{t.selling_price} {t.currency}</span></div>
              <div className="row"><span>Warehouse</span><span>{t.warehouse}</span></div>
              {(result.similar_products || []).slice(0, 3).map(s => (
                <div className="row" key={s.sku}><span>{s.product_name}</span><span>{s.sku}</span></div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
</script>
</body>
</html>
"""

FILES["scripts/fix_prices.py"] = '''import httpx

from app.config import settings

BASE = settings.erpnext_base_url.rstrip("/")
H = {"Authorization": f"token {settings.erpnext_api_key}:{settings.erpnext_api_secret}"}
TARGET = {"PVC-ELB-090": 8.5, "PVC-ELB-045": 7.5, "PVC-TEE-090": 10.0, "PVC-CPL-025": 4.25}

r = httpx.get(
    BASE + "/api/resource/Item Price",
    headers=H,
    params={
        "fields": '["name","item_code","price_list","price_list_rate"]',
        "filters": '[["price_list","=","Standard Selling"]]',
        "limit_page_length": 100,
    },
    timeout=20,
)
rows = r.json().get("data", [])
for row in rows:
    code = row["item_code"]
    if code in TARGET:
        want = float(TARGET[code])
        if abs(float(row["price_list_rate"]) - want) > 1e-6:
            rr = httpx.put(
                BASE + "/api/resource/Item Price/" + row["name"],
                headers=H, json={"price_list_rate": want}, timeout=20,
            )
            print(code, row["name"], row["price_list_rate"], "->", want, rr.status_code)
print("prices checked")
'''

FILES["frontend/package.json"] = '''{
  "name": "ai-employee-dashboard",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite --port 5173",
    "build": "tsc && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@types/react": "^18.3.3",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.1",
    "typescript": "^5.5.4",
    "vite": "^5.4.0"
  }
}
'''

FILES["frontend/vite.config.ts"] = '''import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:8000", "/media": "http://localhost:8000" },
  },
});
'''

FILES["frontend/tsconfig.json"] = '''{
  "compilerOptions": {
    "target": "ES2020",
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true,
    "skipLibCheck": true,
    "isolatedModules": true
  },
  "include": ["src"]
}
'''

FILES["frontend/index.html"] = '''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AI Employee Dashboard</title>
</head>
<body>
<div id="root"></div>
<script type="module" src="/src/main.tsx"></script>
</body>
</html>
'''

FILES["frontend/src/main.tsx"] = '''import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
'''

FILES["frontend/src/App.tsx"] = '''import { useEffect, useState } from "react";

type Product = { name: string; item_name: string; item_group?: string };
type Stock = { item_code: string; warehouse: string; actual_qty: number };
type Price = { item_code: string; price_list_rate: number; currency?: string };

export default function App() {
  const [products, setProducts] = useState<Product[]>([]);
  const [bins, setBins] = useState<Stock[]>([]);
  const [prices, setPrices] = useState<Price[]>([]);

  useEffect(() => {
    Promise.all([
      fetch("/api/v1/products").then((r) => r.json()),
      fetch("/api/v1/stock").then((r) => r.json()),
      fetch("/api/v1/prices").then((r) => r.json()),
    ]).then(([p, s, pr]) => {
      setProducts(p.items || []);
      setBins(s.stock || []);
      setPrices(pr.prices || []);
    });
  }, []);

  const totalStock = bins.reduce((a, b) => a + Number(b.actual_qty || 0), 0);

  return (
    <div style={{ fontFamily: "Inter, system-ui, sans-serif", padding: 24, background: "#0b1220", color: "#e2e8f0", minHeight: "100vh" }}>
      <h1>AI Employee — Company Dashboard</h1>
      <p>Products: {products.length} · Total stock: {totalStock} Nos · Prices: {prices.length}</p>
      <table style={{ width: "100%", borderCollapse: "collapse", marginTop: 16 }}>
        <thead>
          <tr><th align="left">SKU</th><th align="left">Name</th><th align="left">Group</th></tr>
        </thead>
        <tbody>
          {products.map((p) => (
            <tr key={p.name}>
              <td>{p.name}</td><td>{p.item_name}</td><td>{p.item_group || "-"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
'''

for rel, content in FILES.items():
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    print("wrote", rel)

# patch main.py
mp = ROOT / "app/main.py"
s = mp.read_text()
if "integrations_router" not in s:
    s = s.replace(
        "from app.services.erpnext import ERPNextError, erpnext_client",
        "from app.routers.integrations import router as integrations_router\nfrom app.services.erpnext import ERPNextError, erpnext_client",
    )
    s = s.replace('app.mount("/demo"', 'app.include_router(integrations_router)\napp.mount("/demo"', 1)
    mp.write_text(s)
print("main.py patched:", "integrations_router" in mp.read_text())

# patch .env
envp = ROOT / ".env"
env = envp.read_text() if envp.exists() else ""
extra = ["TELEGRAM_BOT_TOKEN=", "TELEGRAM_WEBHOOK_SECRET=", "WHATSAPP_TOKEN=",
         "WHATSAPP_PHONE_NUMBER_ID=", "WHATSAPP_VERIFY_TOKEN=", "ZOHO_CLIENT_ID=",
         "ZOHO_CLIENT_SECRET=", "ZOHO_REFRESH_TOKEN=", "ZOHO_ORGANIZATION_ID="]
for line in extra:
    if line.split("=")[0] + "=" not in env:
        env += "\n" + line
envp.write_text(env)
print(".env updated")

# patch .env.example
(ROOT / ".env.example").write_text(
    "ERPNEXT_BASE_URL=http://localhost:8081\nERPNEXT_API_KEY=replace_me\nERPNEXT_API_SECRET=replace_me\n"
    "DATABASE_URL=postgresql+psycopg://ai_employee:ai_employee_pass@localhost:5433/ai_employee\n\n"
    "TELEGRAM_BOT_TOKEN=\nTELEGRAM_WEBHOOK_SECRET=\nWHATSAPP_TOKEN=\nWHATSAPP_PHONE_NUMBER_ID=\n"
    "WHATSAPP_VERIFY_TOKEN=\nZOHO_CLIENT_ID=\nZOHO_CLIENT_SECRET=\nZOHO_REFRESH_TOKEN=\nZOHO_ORGANIZATION_ID=\n"
)
print("wrote .env.example")

# patch README at repo root
root_readme = ROOT.parent / "README.md"
if root_readme.exists() and "## Integrations" not in root_readme.read_text():
    with root_readme.open("a") as f:
        f.write("""

## Integrations

### Telegram bot
- Long-polling bot: `python scripts/telegram_bot.py` (photo → SKU card with live stock/price/warehouse)
- Webhook ready: `POST /api/v1/telegram/webhook` (header `X-Telegram-Bot-Api-Secret-Token`)
- Requires `TELEGRAM_BOT_TOKEN` (from @BotFather) in `backend/.env`

### WhatsApp Cloud API
- Webhook: `GET/POST /api/v1/whatsapp/webhook` (verify token + media download + reply)
- Requires Meta credentials: `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` + public HTTPS

### React dashboard
- Works now: `http://localhost:8000/dashboard`
- Full Vite + React + TypeScript project in `frontend/`: `cd frontend && npm install && npm run dev` → `http://localhost:5173`

### Zoho Books adapter (read-only, OAuth2 refresh token)
- `backend/app/services/zoho_books.py`
- Status: `GET /api/v1/zoho/status`
- Env: `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`, `ZOHO_REFRESH_TOKEN`, `ZOHO_ORGANIZATION_ID`

### Integrations status
- `GET /api/v1/integrations/status`
""")
    print("README updated")

prog = ROOT.parent / "PROGRESS.md"
if prog.exists() and "Session 3" not in prog.read_text():
    with prog.open("a") as f:
        f.write("\n## Session 3 — Messaging, Dashboards, Zoho Adapter\n- Telegram bot + webhook\n- WhatsApp Cloud webhook\n- React dashboard /dashboard + frontend/ Vite app\n- Zoho Books OAuth2 read-only adapter\n- /api/v1/integrations/status\n")
    print("PROGRESS updated")

print("SETUP DONE")