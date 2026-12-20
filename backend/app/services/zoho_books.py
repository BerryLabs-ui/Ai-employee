from typing import Any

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
