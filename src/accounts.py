"""
Модель сотрудника и загрузка аккаунтов из accounts.csv.

Каждый сотрудник имеет пару аккаунтов: hh.ru + CRM Купера.
"""

import csv
import logging
from typing import List, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class EmployeeAccount(BaseModel):
    """Один сотрудник с кредами hh.ru и CRM Купера."""

    name: str
    # hh.ru
    hh_login: str
    hh_password: str
    hh_client_id: str
    hh_client_secret: str
    # Runtime — заполняются при аутентификации
    hh_access_token: Optional[str] = None
    hh_token_expires_at: Optional[float] = None
    # Kuper CRM
    kuper_username: str
    kuper_password: str


def load_accounts(path: str) -> List[EmployeeAccount]:
    """Загружает accounts.csv → список EmployeeAccount.

    Ожидаемые колонки:
        name, hh_login, hh_password, hh_client_id, hh_client_secret,
        kuper_username, kuper_password
    """
    accounts: List[EmployeeAccount] = []
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            stripped = {k.strip(): v.strip() for k, v in row.items()}
            try:
                acc = EmployeeAccount(**stripped)
                accounts.append(acc)
            except Exception as exc:
                logger.warning(
                    "Пропуск строки CSV (name=%s): %s",
                    stripped.get("name", "?"),
                    exc,
                )
    logger.info("Загружено %d аккаунтов из %s", len(accounts), path)
    return accounts
