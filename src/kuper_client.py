"""
Async HTTP-клиент для Partner Leads API Купера.

Принимает credentials в конструкторе (per-account).
"""

import asyncio
import logging
from typing import Any, List, Optional

import httpx

from .models import (
    Candidate,
    CheckCandidate,
    CheckRequest,
    CheckResponse,
    ImportRequest,
    ImportResponse,
)

logger = logging.getLogger(__name__)

MAX_RETRIES = 3


class KuperCRMClient:
    """Клиент для работы с Partner Leads API Купера."""

    IMPORT_PATH = "/partner-candidate/v2/leads/import"
    CHECK_PATH = "/partner-candidate/v1/leads/check"

    def __init__(self, username: str, password: str, base_url: str) -> None:
        self._client: Optional[httpx.AsyncClient] = None
        self._username = username
        self._password = password
        self._base_url = base_url

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                auth=(self._username, self._password),
                headers={"Content-Type": "application/json"},
                timeout=30.0,
            )
        return self._client

    async def _post_with_retry(self, path: str, content: str) -> httpx.Response:
        """POST с retry при 5xx и сетевых ошибках."""
        client = await self._ensure_client()
        last_exc: Optional[Exception] = None

        for attempt in range(MAX_RETRIES):
            try:
                response = await client.post(path, content=content)
                if response.status_code >= 500:
                    delay = 2 ** attempt
                    logger.warning(
                        "Kuper CRM %d, retry через %ds (attempt %d)",
                        response.status_code, delay, attempt + 1,
                    )
                    await asyncio.sleep(delay)
                    continue
                return response
            except httpx.RequestError as exc:
                last_exc = exc
                delay = 2 ** attempt
                logger.warning(
                    "Kuper CRM сетевая ошибка: %s, retry через %ds",
                    exc, delay,
                )
                await asyncio.sleep(delay)

        if last_exc:
            raise last_exc
        raise RuntimeError("Max retries exceeded for Kuper CRM")

    async def import_candidates(
        self, candidates: List[Candidate]
    ) -> ImportResponse:
        """Отправляет список кандидатов в CRM Купера (до 300 за раз)."""
        payload = ImportRequest(candidates=candidates)
        logger.info("Отправка %d кандидата(ов) в Купер CRM...", len(candidates))

        response = await self._post_with_retry(
            self.IMPORT_PATH,
            payload.model_dump_json(exclude_none=True),
        )
        response.raise_for_status()

        result = ImportResponse.model_validate(response.json())
        logger.info(
            "Импорт: всего=%d, создано=%d, пропущено=%d",
            result.total_rows,
            result.created_count,
            result.skipped_count,
        )
        return result

    async def check_leads(
        self, candidates: List[CheckCandidate]
    ) -> CheckResponse:
        """Проверяет статус ранее отправленных лидов (до 1000 за раз)."""
        payload = CheckRequest(candidates=candidates)
        logger.info("Проверка статуса %d лида(ов)...", len(candidates))

        response = await self._post_with_retry(
            self.CHECK_PATH,
            payload.model_dump_json(exclude_none=True),
        )
        response.raise_for_status()
        return CheckResponse.model_validate(response.json())

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "KuperCRMClient":
        await self._ensure_client()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()
