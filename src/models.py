from enum import IntEnum
from typing import List, Optional

from pydantic import BaseModel, Field


class VacancyId(IntEnum):
    PICKER = 2          # Сборщик заказов
    DRIVER_COURIER = 3  # Водитель-курьер
    FOOT_COURIER = 13   # Пеший курьер
    BIKE_COURIER = 15   # Велокурьер
    CALL_CENTER = 17    # Оператор колл-центра
    RESEARCHER_TK = 23  # Ресерчер ТК
    RESEARCHER_SMZ = 24 # Ресерчер СМЗ


class Utm(BaseModel):
    utm_source: str
    utm_medium: str = ""
    utm_campaign: str = ""
    utm_term: str = ""
    utm_content: str = ""


class Candidate(BaseModel):
    phone: str = Field(..., description="Номер телефона, начиная с 7")
    utm: Utm
    vacancy_id: VacancyId
    city_id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    request_id: Optional[str] = None


class ImportRequest(BaseModel):
    candidates: List[Candidate] = Field(..., min_length=1, max_length=300)


class DeduplicationInfo(BaseModel):
    applied: bool
    message: str


class ImportDetail(BaseModel):
    phone: str
    success: bool
    error: str = ""
    request_id: Optional[str] = None
    uuid: Optional[str] = None
    deduplication: Optional[DeduplicationInfo] = None


class ImportResponse(BaseModel):
    total_rows: int
    created_count: int
    skipped_count: int
    details: List[ImportDetail]


# --- Check leads models ---

class CheckCandidate(BaseModel):
    phone: Optional[str] = None
    uuid: Optional[str] = None
    request_id: Optional[str] = None


class CheckRequest(BaseModel):
    candidates: List[CheckCandidate] = Field(..., min_length=1, max_length=1000)


class CheckDetail(BaseModel):
    phone: str
    stage: Optional[str] = None
    last_result: Optional[str] = None
    last_reason: Optional[str] = None
    error: str = ""
    city_id: Optional[int] = None
    city_name: Optional[str] = None
    role: Optional[str] = None
    uuid: Optional[str] = None
    request_id: Optional[str] = None


class CheckResponse(BaseModel):
    result: List[CheckDetail]
