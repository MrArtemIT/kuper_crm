"""
Async HTTP-клиент для hh.ru API.

Обеспечивает аутентификацию (OAuth2), получение откликов,
резюме с контактами. Включает retry-логику и rate limiting.
"""

import asyncio
import logging
import time
from typing import Any, Dict, Optional

import httpx

from .accounts import EmployeeAccount

logger = logging.getLogger(__name__)


class HHAuthError(Exception):
    """Ошибка аутентификации hh.ru (плохие креды, заблокирован и т.п.)."""


class HHTokenExpiredError(Exception):
    """Токен истёк — нужна переавторизация."""


class HHApiClient:
    """Async-клиент для работы с hh.ru API."""

    OAUTH_URL = "https://hh.ru/oauth/token"
    BASE_URL = "https://api.hh.ru"

    MAX_RETRIES = 3
    RATE_LIMIT_DELAY = 0.2  # секунд между запросами

    def __init__(self) -> None:
        self._http: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "HHApiClient":
        self._http = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=30.0,
            headers={"User-Agent": "kuper_crm/1.0 (hh-integration)"},
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._http:
            await self._http.aclose()
            self._http = None

    async def authenticate(self, account: EmployeeAccount) -> None:
        """OAuth2 аутентификация через client_credentials + password grant.

        Обновляет account.hh_access_token и hh_token_expires_at.
        Бросает HHAuthError при ошибке.
        """
        assert self._http is not None

        try:
            response = await self._http.post(
                self.OAUTH_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": account.hh_client_id,
                    "client_secret": account.hh_client_secret,
                },
            )
        except httpx.RequestError as exc:
            raise HHAuthError(f"Ошибка сети при OAuth: {exc}") from exc

        if response.status_code != 200:
            raise HHAuthError(
                f"OAuth failed (HTTP {response.status_code}): {response.text}"
            )

        data = response.json()
        account.hh_access_token = data["access_token"]
        account.hh_token_expires_at = time.time() + data.get("expires_in", 1209600)
        logger.info("hh.ru: авторизован %s", account.name)

    def _token_valid(self, account: EmployeeAccount) -> bool:
        """Проверяет, жив ли токен (с запасом 60 сек)."""
        if not account.hh_access_token or not account.hh_token_expires_at:
            return False
        return time.time() < account.hh_token_expires_at - 60

    async def ensure_auth(self, account: EmployeeAccount) -> str:
        """Возвращает валидный access_token, при необходимости переавторизуется."""
        if not self._token_valid(account):
            await self.authenticate(account)
        assert account.hh_access_token is not None
        return account.hh_access_token

    async def _request(
        self,
        method: str,
        path: str,
        token: str,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Запрос к hh.ru API с retry и rate limiting.

        Raises:
            HHTokenExpiredError: если 403 (нужна переавторизация).
            httpx.HTTPStatusError: при других HTTP-ошибках после retry.
        """
        assert self._http is not None
        headers = {"Authorization": f"Bearer {token}"}

        last_exc: Optional[Exception] = None
        for attempt in range(self.MAX_RETRIES):
            try:
                await asyncio.sleep(self.RATE_LIMIT_DELAY)
                response = await self._http.request(
                    method, path, headers=headers, **kwargs
                )

                if response.status_code == 403:
                    raise HHTokenExpiredError("Token expired or forbidden")

                if response.status_code == 429:
                    delay = 2 ** attempt
                    logger.warning(
                        "hh.ru 429 rate limit, retry через %ds (attempt %d)",
                        delay, attempt + 1,
                    )
                    await asyncio.sleep(delay)
                    continue

                if response.status_code >= 500:
                    delay = 2 ** attempt
                    logger.warning(
                        "hh.ru %d, retry через %ds (attempt %d)",
                        response.status_code, delay, attempt + 1,
                    )
                    await asyncio.sleep(delay)
                    continue

                response.raise_for_status()
                return response.json()

            except (httpx.RequestError, httpx.HTTPStatusError) as exc:
                last_exc = exc
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 403:
                    raise HHTokenExpiredError("Token expired or forbidden") from exc
                delay = 2 ** attempt
                logger.warning(
                    "hh.ru request error: %s, retry через %ds", exc, delay
                )
                await asyncio.sleep(delay)

        raise last_exc or RuntimeError("Max retries exceeded")

    async def get_negotiations(
        self,
        token: str,
        page: int = 0,
        per_page: int = 200,
    ) -> Dict[str, Any]:
        """GET /negotiations — список откликов/приглашений (одна страница)."""
        return await self._request(
            "GET",
            "/negotiations",
            token,
            params={"page": page, "per_page": per_page},
        )

    async def get_all_negotiations(self, token: str) -> list:
        """Получает ВСЕ отклики, итерируя все страницы."""
        all_items = []
        page = 0
        while True:
            data = await self.get_negotiations(token, page=page)
            items = data.get("items", [])
            all_items.extend(items)
            pages = data.get("pages", 1)
            if page + 1 >= pages:
                break
            page += 1
        return all_items

    async def get_resume(self, token: str, resume_id: str) -> Dict[str, Any]:
        """GET /resumes/{resume_id} — данные резюме с контактами."""
        return await self._request("GET", f"/resumes/{resume_id}", token)
