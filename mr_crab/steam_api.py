"""Thin client for Steamworks IPartnerFinancialsService.

Docs: https://partner.steamgames.com/doc/webapi/IPartnerFinancialsService
"""
from __future__ import annotations

import json
import time
from typing import Iterator

import requests

BASE_URL = "https://partner.steam-api.com/IPartnerFinancialsService"


class SteamAPIError(RuntimeError):
    pass


class SteamFinancialClient:
    def __init__(self, key: str, include_view_grants: bool = False,
                 session: requests.Session | None = None, timeout: int = 60):
        self.key = key
        self.include_view_grants = include_view_grants
        self.session = session or requests.Session()
        self.timeout = timeout

    def _get(self, method: str, **params) -> dict:
        """One API call, retried if Steam is down or can't be reached.

        The key is part of the URL, which requests puts in its error texts. Errors end up
        in alerts and the log, so they're replaced (`from None`: also in the traceback).
        """
        params["key"] = self.key
        if self.include_view_grants:
            params["include_view_grants"] = "true"
        url = f"{BASE_URL}/{method}/v001/"
        for attempt in range(4):
            try:
                r = self.session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException as e:
                if attempt < 3:
                    time.sleep(5 * 2 ** attempt)
                    continue
                raise SteamAPIError(f"Couldn't reach Steam ({type(e).__name__}).") from None
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(5 * 2 ** attempt)
                continue
            if r.status_code in (401, 403):
                raise SteamAPIError(
                    f"{r.status_code} from Steam: check the Financial API key "
                    "and, if you set one, the key's IP whitelist.")
            if r.status_code >= 400:
                raise SteamAPIError(f"{r.status_code} from Steam ({method}).")
            data = r.json()
            return data.get("response", data)
        raise SteamAPIError(f"{method} failed after retries")

    def get_changed_dates(self, highwatermark: str) -> tuple[list[str], str]:
        """Dates (Pacific Time) with new or recalculated data since `highwatermark`."""
        resp = self._get("GetChangedDatesForPartner", highwatermark=highwatermark)
        return list(resp.get("dates", [])), str(resp.get("result_highwatermark", highwatermark))

    def get_store_discount(self, packageid: int) -> int | None:
        """The package's discount on the Steam store right now (0 = none), or None if unknown.

        Uses the public store API, so it needs no key.
        """
        try:
            r = self.session.get("https://store.steampowered.com/api/packagedetails",
                                 params={"packageids": packageid, "cc": "us"}, timeout=self.timeout)
            r.raise_for_status()
            entry = r.json().get(str(packageid)) or {}
            if not entry.get("success"):
                return None
            return int((entry.get("data") or {}).get("price", {}).get("discount_percent", 0))
        except (requests.RequestException, ValueError):
            return None

    def _reviews(self, appid: int, n: int) -> dict:
        query = {"appid": appid, "filter": 1, "languages": ["all"], "purchase_type": 1,
                 "num_per_page": n, "cursor": "*"}  # filter 1 = most recent first
        r = self.session.get("https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/",
                             params={"input_json": json.dumps(query)}, timeout=self.timeout)
        r.raise_for_status()
        return r.json().get("response") or r.json()

    def get_recent_reviews(self, appid: int, n: int = 100) -> list[dict] | None:
        """The newest user reviews (up to 100), newest first, or None if unavailable."""
        try:
            return list(self._reviews(appid, n).get("reviews") or [])
        except (requests.RequestException, ValueError):
            return None

    def get_wishlist(self, appid: int, date: str) -> dict:
        """One GMT day of wishlist actions: wishlist_summary + app_min_date."""
        return self._get("GetAppWishlistReporting", appid=appid, date=date)

    def iter_detailed_sales(self, date: str) -> Iterator[dict]:
        """Yields every response page for one date."""
        hw = 0
        while True:
            resp = self._get("GetDetailedSales", date=date, highwatermark_id=hw)
            yield resp
            max_id = int(resp.get("max_id", hw) or 0)
            if max_id == hw:
                return
            hw = max_id
