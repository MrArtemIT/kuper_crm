"""
Дедупликация кандидатов через SQLite.

Гарантирует, что один и тот же телефон не будет отправлен
в CRM Купера повторно — ни в рамках одного цикла, ни между запусками.
"""

import logging
import os
import re
from datetime import datetime, timezone
from typing import List, Optional, Set

import aiosqlite

logger = logging.getLogger(__name__)


def normalize_phone(raw: str) -> Optional[str]:
    """Нормализует телефон к формату 7XXXXXXXXXX (11 цифр).

    Убирает +, пробелы, дефисы, скобки. Заменяет ведущую 8 на 7.
    Возвращает None если результат не похож на валидный номер.
    """
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11:
        if digits.startswith("8"):
            digits = "7" + digits[1:]
        if digits.startswith("7"):
            return digits
    elif len(digits) == 10:
        return "7" + digits
    return None


class DeduplicationStorage:
    """Async-обёртка над SQLite для хранения отправленных телефонов."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._db: Optional[aiosqlite.Connection] = None

    async def initialize(self) -> None:
        """Создаёт БД и таблицу, если не существуют."""
        os.makedirs(os.path.dirname(self._db_path) or ".", exist_ok=True)
        self._db = await aiosqlite.connect(self._db_path)
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS sent_candidates (
                phone           TEXT PRIMARY KEY,
                sent_at         TEXT NOT NULL,
                uuid            TEXT,
                status          TEXT,
                employee_name   TEXT,
                hh_negotiation_id TEXT
            )
            """
        )
        await self._db.commit()
        logger.info("Dedup storage ready: %s", self._db_path)

    async def filter_new(self, phones: List[str]) -> Set[str]:
        """Возвращает только те телефоны, которых НЕТ в базе."""
        if not phones:
            return set()
        assert self._db is not None
        placeholders = ",".join("?" for _ in phones)
        query = f"SELECT phone FROM sent_candidates WHERE phone IN ({placeholders})"
        cursor = await self._db.execute(query, phones)
        existing = {row[0] for row in await cursor.fetchall()}
        return set(phones) - existing

    async def record_sent(
        self,
        phone: str,
        uuid: Optional[str],
        status: str,
        employee_name: str,
        negotiation_id: Optional[str] = None,
    ) -> None:
        """Записывает отправленного кандидата. INSERT OR IGNORE — идемпотентно."""
        assert self._db is not None
        await self._db.execute(
            """
            INSERT OR IGNORE INTO sent_candidates
                (phone, sent_at, uuid, status, employee_name, hh_negotiation_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                phone,
                datetime.now(timezone.utc).isoformat(),
                uuid,
                status,
                employee_name,
                negotiation_id,
            ),
        )
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None
