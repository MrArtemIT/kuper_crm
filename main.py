"""
Точка входа: непрерывный цикл опроса hh.ru → дедупликация → CRM Купера.

Запуск: python main.py
Остановка: Ctrl+C (graceful shutdown).
"""

import asyncio
import logging
import signal
import sys

from src.accounts import load_accounts
from src.city_mapping import load_city_mapping
from src.config import settings
from src.hh_client import HHApiClient
from src.hh_provider import run_cycle
from src.storage import DeduplicationStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

_shutdown_event: asyncio.Event = asyncio.Event()


def _handle_signal(sig: int, _frame) -> None:
    logger.info("Получен сигнал %s, завершение после текущего цикла...", sig)
    _shutdown_event.set()


async def main() -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    # Загрузка конфигурации
    accounts = load_accounts(settings.accounts_csv)
    if not accounts:
        logger.error("Нет аккаунтов в %s. Заполните файл.", settings.accounts_csv)
        sys.exit(1)

    city_map = load_city_mapping(settings.cities_path)
    if not city_map:
        logger.error("Пустой маппинг городов в %s.", settings.cities_path)
        sys.exit(1)

    storage = DeduplicationStorage(settings.db_path)
    await storage.initialize()

    logger.info(
        "Запуск: %d аккаунтов, интервал %ds, БД %s",
        len(accounts),
        settings.poll_interval_seconds,
        settings.db_path,
    )

    try:
        async with HHApiClient() as hh_client:
            while not _shutdown_event.is_set():
                try:
                    sent = await run_cycle(hh_client, storage, accounts, city_map)
                    logger.info(
                        "=== Цикл завершён: %d новых кандидатов отправлено ===",
                        sent,
                    )
                except Exception as exc:
                    logger.error(
                        "Ошибка в цикле: %s", exc, exc_info=True
                    )

                # Ожидание с возможностью прерывания
                try:
                    await asyncio.wait_for(
                        _shutdown_event.wait(),
                        timeout=settings.poll_interval_seconds,
                    )
                except asyncio.TimeoutError:
                    pass  # Таймаут = пора начинать новый цикл
    finally:
        await storage.close()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    asyncio.run(main())
