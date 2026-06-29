"""
Маппинг городов hh.ru → city_id Купера.

Парсит cities.txt и предоставляет функцию для разрешения
названия города (из hh.ru area.name) в числовой city_id Купера.
"""

import logging
import re
from typing import Dict, Optional

logger = logging.getLogger(__name__)


def load_city_mapping(path: str = "cities.txt") -> Dict[str, int]:
    """Загружает cities.txt → {название_lower: city_id}.

    Формат строки: ``123: Название города``
    """
    mapping: Dict[str, int] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            match = re.match(r"^(\d+)\s*:\s*(.+)$", line)
            if not match:
                continue
            city_id = int(match.group(1))
            city_name = match.group(2).strip().lower()
            if city_name:
                mapping[city_name] = city_id
    logger.info("Загружено %d городов из %s", len(mapping), path)
    return mapping


def resolve_city_id(
    hh_area_name: str, mapping: Dict[str, int]
) -> Optional[int]:
    """Ищет city_id по названию города из hh.ru (case-insensitive).

    Возвращает None если город не найден в маппинге.
    """
    normalized = hh_area_name.strip().lower()
    return mapping.get(normalized)
