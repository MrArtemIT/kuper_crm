"""
Оркестрация: hh.ru → дедупликация → CRM Купера.

Обрабатывает все аккаунты сотрудников параллельно.
Каждый сотрудник: свой hh.ru аккаунт → свой Kuper CRM аккаунт.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Set

from .accounts import EmployeeAccount
from .city_mapping import resolve_city_id
from .config import settings
from .hh_client import HHApiClient, HHAuthError, HHTokenExpiredError
from .kuper_client import KuperCRMClient
from .models import Candidate, Utm, VacancyId
from .storage import DeduplicationStorage, normalize_phone

logger = logging.getLogger(__name__)

BATCH_SIZE = 300  # Максимум кандидатов за один запрос к CRM


def _make_utm(kuper_username: str) -> Utm:
    """UTM-метки: utm_source = kuper_username (требование API Купера)."""
    return Utm(
        utm_source=kuper_username,
        utm_medium=settings.utm_medium,
        utm_campaign=settings.utm_campaign,
        utm_term=settings.utm_term,
        utm_content=settings.utm_content,
    )


def _extract_phone_from_resume(resume: dict) -> Optional[str]:
    """Извлекает и нормализует телефон из данных резюме hh.ru.

    hh.ru API может возвращать контакты в разных форматах:
    - resume.contact[] с type.id == 'cell' или 'home'
    - Некоторые поля могут отсутствовать
    """
    contacts = resume.get("contact", [])
    for contact in contacts:
        contact_type = contact.get("type", {}).get("id", "")
        if contact_type in ("cell", "home"):
            value = contact.get("value", {})
            if isinstance(value, dict):
                # Формат: {"country": "7", "city": "999", "number": "1234567"}
                country = value.get("country", "")
                city = value.get("city", "")
                number = value.get("number", "")
                raw = f"{country}{city}{number}"
            else:
                raw = str(value)
            phone = normalize_phone(raw)
            if phone:
                return phone
    return None


def _extract_area_name(negotiation: dict) -> Optional[str]:
    """Извлекает название города из отклика hh.ru."""
    # Город может быть в вакансии или в резюме
    vacancy = negotiation.get("vacancy", {})
    area = vacancy.get("area", {})
    return area.get("name")


async def _fetch_candidates_from_account(
    hh_client: HHApiClient,
    account: EmployeeAccount,
    city_map: Dict[str, int],
) -> List[dict]:
    """Получает данные кандидатов с hh.ru для одного аккаунта.

    Возвращает список dict с полями: phone, first_name, last_name,
    city_id, negotiation_id.
    """
    token = await hh_client.ensure_auth(account)

    negotiations = await hh_client.get_all_negotiations(token)
    logger.info(
        "%s: получено %d откликов с hh.ru", account.name, len(negotiations)
    )

    candidates_data: List[dict] = []
    seen_resumes: Dict[str, dict] = {}  # cache resume_id → resume data

    for neg in negotiations:
        resume_ref = neg.get("resume", {})
        resume_id = resume_ref.get("id")
        if not resume_id:
            continue

        negotiation_id = neg.get("id")

        # Кэш резюме — одно резюме может быть в нескольких откликах
        if resume_id not in seen_resumes:
            try:
                seen_resumes[resume_id] = await hh_client.get_resume(
                    token, resume_id
                )
            except HHTokenExpiredError:
                token = await hh_client.ensure_auth(account)
                seen_resumes[resume_id] = await hh_client.get_resume(
                    token, resume_id
                )
            except Exception as exc:
                logger.warning(
                    "%s: не удалось получить резюме %s: %s",
                    account.name, resume_id, exc,
                )
                continue

        resume = seen_resumes[resume_id]
        phone = _extract_phone_from_resume(resume)
        if not phone:
            logger.debug(
                "%s: нет телефона в резюме %s", account.name, resume_id
            )
            continue

        # Город из вакансии
        area_name = _extract_area_name(neg)
        city_id: Optional[int] = None
        if area_name:
            city_id = resolve_city_id(area_name, city_map)
            if city_id is None:
                logger.warning(
                    "%s: город '%s' не найден в маппинге, кандидат %s пропущен",
                    account.name, area_name, phone,
                )
                continue
        else:
            logger.warning(
                "%s: нет города в отклике, кандидат %s пропущен",
                account.name, phone,
            )
            continue

        first_name = resume.get("first_name")
        last_name = resume.get("last_name")

        candidates_data.append({
            "phone": phone,
            "first_name": first_name,
            "last_name": last_name,
            "city_id": city_id,
            "negotiation_id": str(negotiation_id) if negotiation_id else None,
        })

    return candidates_data


async def process_account(
    hh_client: HHApiClient,
    account: EmployeeAccount,
    storage: DeduplicationStorage,
    city_map: Dict[str, int],
) -> int:
    """Обработка одного сотрудника: hh.ru → dedup → CRM Купера.

    Возвращает количество новых кандидатов, отправленных в CRM.
    НЕ бросает исключений наружу.
    """
    try:
        # 1. Получить кандидатов с hh.ru
        candidates_data = await _fetch_candidates_from_account(
            hh_client, account, city_map
        )
        if not candidates_data:
            logger.info("%s: нет кандидатов с телефонами", account.name)
            return 0

        # 2. Дедупликация — оставить только новых
        all_phones = [c["phone"] for c in candidates_data]
        new_phones: Set[str] = await storage.filter_new(all_phones)
        if not new_phones:
            logger.info(
                "%s: все %d кандидатов уже отправлены ранее",
                account.name, len(all_phones),
            )
            return 0

        new_candidates_data = [
            c for c in candidates_data if c["phone"] in new_phones
        ]
        # Убрать дубли по телефону внутри одного цикла
        seen: Set[str] = set()
        unique_data: List[dict] = []
        for c in new_candidates_data:
            if c["phone"] not in seen:
                seen.add(c["phone"])
                unique_data.append(c)

        logger.info(
            "%s: %d новых из %d кандидатов",
            account.name, len(unique_data), len(all_phones),
        )

        # 3. Собрать Candidate объекты
        utm = _make_utm(account.kuper_username)
        candidates: List[Candidate] = []
        for c in unique_data:
            candidates.append(
                Candidate(
                    phone=c["phone"],
                    utm=utm,
                    vacancy_id=VacancyId.FOOT_COURIER,
                    city_id=c["city_id"],
                    first_name=c.get("first_name"),
                    last_name=c.get("last_name"),
                )
            )

        # 4. Отправить в CRM Купера батчами по 300
        sent_count = 0
        async with KuperCRMClient(
            username=account.kuper_username,
            password=account.kuper_password,
            base_url=settings.kuper_base_url,
        ) as kuper:
            for i in range(0, len(candidates), BATCH_SIZE):
                batch = candidates[i : i + BATCH_SIZE]
                batch_data = unique_data[i : i + BATCH_SIZE]
                try:
                    result = await kuper.import_candidates(batch)
                except Exception as exc:
                    logger.error(
                        "%s: ошибка CRM при отправке батча: %s",
                        account.name, exc,
                    )
                    # НЕ записываем в dedup — попробуем в след. цикле
                    continue

                # 5. Записать результаты в dedup storage
                for detail, cdata in zip(result.details, batch_data):
                    if detail.success:
                        await storage.record_sent(
                            phone=detail.phone,
                            uuid=detail.uuid,
                            status="success",
                            employee_name=account.name,
                            negotiation_id=cdata.get("negotiation_id"),
                        )
                        sent_count += 1
                    elif (
                        detail.deduplication
                        and detail.deduplication.applied
                    ):
                        # CRM сказал "уже есть" — записываем, чтобы не слать повторно
                        await storage.record_sent(
                            phone=detail.phone,
                            uuid=detail.uuid,
                            status="dedup_by_crm",
                            employee_name=account.name,
                            negotiation_id=cdata.get("negotiation_id"),
                        )
                        logger.info(
                            "%s: CRM dedup для %s: %s",
                            account.name, detail.phone,
                            detail.deduplication.message,
                        )
                    else:
                        logger.warning(
                            "%s: кандидат %s не принят CRM: %s",
                            account.name, detail.phone, detail.error,
                        )

        logger.info(
            "%s: отправлено %d новых кандидатов в CRM",
            account.name, sent_count,
        )
        return sent_count

    except HHAuthError as exc:
        logger.error("%s: ошибка авторизации hh.ru — %s", account.name, exc)
        return 0
    except Exception as exc:
        logger.error(
            "%s: необработанная ошибка — %s", account.name, exc, exc_info=True
        )
        return 0


async def run_cycle(
    hh_client: HHApiClient,
    storage: DeduplicationStorage,
    accounts: List[EmployeeAccount],
    city_map: Dict[str, int],
) -> int:
    """Один цикл: обработка всех аккаунтов параллельно.

    Возвращает суммарное количество новых кандидатов.
    """
    tasks = [
        process_account(hh_client, acc, storage, city_map)
        for acc in accounts
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    total = 0
    for acc, result in zip(accounts, results):
        if isinstance(result, Exception):
            logger.error(
                "%s: исключение в gather — %s", acc.name, result, exc_info=result
            )
        elif isinstance(result, int):
            total += result
    return total
