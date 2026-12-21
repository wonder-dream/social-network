"""民航图谱的实体、关系、规范标识及导出契约。"""

import re
import unicodedata
from enum import Enum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EntityLabel(str, Enum):
    AIRPORT = "Airport"
    CITY = "City"
    AIRLINE = "Airline"
    ALLIANCE = "Alliance"
    AIRCRAFT = "Aircraft"
    MANUFACTURER = "Manufacturer"
    ENGINE = "Engine"
    ROUTE = "Route"


class RelationType(str, Enum):
    OPERATES = "OPERATES"
    DEPARTS_FROM = "DEPARTS_FROM"
    ARRIVES_AT = "ARRIVES_AT"
    USES_AIRCRAFT = "USES_AIRCRAFT"
    LOCATED_IN = "LOCATED_IN"
    MEMBER_OF = "MEMBER_OF"
    HUB_AT = "HUB_AT"
    MANUFACTURED_BY = "MANUFACTURED_BY"
    POWERED_BY = "POWERED_BY"


RELATION_SCHEMA: dict[RelationType, tuple[EntityLabel, EntityLabel]] = {
    RelationType.OPERATES: (EntityLabel.AIRLINE, EntityLabel.ROUTE),
    RelationType.DEPARTS_FROM: (EntityLabel.ROUTE, EntityLabel.AIRPORT),
    RelationType.ARRIVES_AT: (EntityLabel.ROUTE, EntityLabel.AIRPORT),
    RelationType.USES_AIRCRAFT: (EntityLabel.ROUTE, EntityLabel.AIRCRAFT),
    RelationType.LOCATED_IN: (EntityLabel.AIRPORT, EntityLabel.CITY),
    RelationType.MEMBER_OF: (EntityLabel.AIRLINE, EntityLabel.ALLIANCE),
    RelationType.HUB_AT: (EntityLabel.AIRLINE, EntityLabel.AIRPORT),
    RelationType.MANUFACTURED_BY: (EntityLabel.AIRCRAFT, EntityLabel.MANUFACTURER),
    RelationType.POWERED_BY: (EntityLabel.AIRCRAFT, EntityLabel.ENGINE),
}


class BodyType(str, Enum):
    WIDE = "wide"
    NARROW = "narrow"
    REGIONAL = "regional"
    UNKNOWN = "unknown"


def slugify(text: str) -> str:
    """保留中文等 Unicode 字母和数字，连续分隔符合并为下划线。"""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    slug = re.sub(r"[\W_]+", "_", normalized).strip("_")
    if not slug:
        raise ValueError("名称必须包含字母或数字")
    return slug


def _code(value: str | None) -> str:
    code = (value or "").strip().upper()
    return "" if code == r"\N" else code


def _openflights_key(openflights_id: int | None) -> str:
    if openflights_id is None or openflights_id <= 0:
        raise ValueError("缺少有效代码或 OpenFlights 编号")
    return f"OF_{openflights_id}"


def make_airport_id(iata: str | None, openflights_id: int | None = None) -> str:
    code = _code(iata)
    key = code if re.fullmatch(r"[A-Z]{3}", code) else _openflights_key(openflights_id)
    return f"airport:{key}"


def make_city_id(city: str, country: str) -> str:
    return f"city:{slugify(city)}_{slugify(country)}"


def make_airline_id(
    iata: str | None, icao: str | None = None, openflights_id: int | None = None
) -> str:
    primary, secondary = _code(iata), _code(icao)
    if re.fullmatch(r"[A-Z0-9]{2}", primary):
        return f"airline:{primary}"
    if re.fullmatch(r"[A-Z]{3}", secondary):
        return f"airline:ICAO_{secondary}"
    return f"airline:{_openflights_key(openflights_id)}"


def make_alliance_id(key: str) -> str:
    return f"alliance:{slugify(key)}"


def make_aircraft_id(code: str) -> str:
    key = re.sub(r"[^A-Z0-9]", "", _code(code))
    if not key:
        raise ValueError("缺少有效机型代码")
    return f"aircraft:{key}"


def make_manufacturer_id(name: str) -> str:
    return f"manufacturer:{slugify(name)}"


def make_engine_id(name: str) -> str:
    return f"engine:{slugify(name)}"


def make_route_id(airline_code: str, origin_iata: str, dest_iata: str) -> str:
    airline = _code(airline_code)
    if not re.fullmatch(r"[A-Z0-9]{2,3}|ICAO_[A-Z]{3}|OF_[0-9]+", airline):
        raise ValueError("缺少有效航司代码")
    origin, dest = _code(origin_iata), _code(dest_iata)
    if not re.fullmatch(r"[A-Z]{3}", origin) or not re.fullmatch(r"[A-Z]{3}", dest):
        raise ValueError("起降机场须使用三字 IATA 代码")
    return f"route:{airline}_{origin}_{dest}"


class BaseEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: EntityLabel
    name: str
    name_zh: str = ""
    aliases: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class AirportNode(BaseEntity):
    label: Literal[EntityLabel.AIRPORT] = EntityLabel.AIRPORT
    iata: str = ""
    icao: str = ""
    city: str = ""
    country: str = ""
    latitude: float | None = None
    longitude: float | None = None
    is_major_hub: bool = False


class CityNode(BaseEntity):
    label: Literal[EntityLabel.CITY] = EntityLabel.CITY
    country: str = ""
    region: str = ""


class AirlineNode(BaseEntity):
    label: Literal[EntityLabel.AIRLINE] = EntityLabel.AIRLINE
    iata: str = ""
    icao: str = ""
    country: str = ""
    active: bool = True


class AllianceNode(BaseEntity):
    label: Literal[EntityLabel.ALLIANCE] = EntityLabel.ALLIANCE
    founded_year: int | None = None
    headquarters: str = ""


class AircraftNode(BaseEntity):
    label: Literal[EntityLabel.AIRCRAFT] = EntityLabel.AIRCRAFT
    iata: str = ""
    icao: str = ""
    family: str = ""
    body_type: BodyType = BodyType.UNKNOWN
    range_km: int | None = None
    typical_seats: int | None = None
    cruise_speed_kmh: int | None = None
    first_flight_year: int | None = None


class ManufacturerNode(BaseEntity):
    label: Literal[EntityLabel.MANUFACTURER] = EntityLabel.MANUFACTURER
    country: str = ""


class EngineNode(BaseEntity):
    label: Literal[EntityLabel.ENGINE] = EntityLabel.ENGINE
    manufacturer_name: str = ""
    engine_type: str = ""
    thrust_kn: str = ""


class RouteNode(BaseEntity):
    label: Literal[EntityLabel.ROUTE] = EntityLabel.ROUTE
    airline_code: str
    origin_iata: str
    dest_iata: str
    stops: int = 0
    has_nonstop: bool = True
    codeshare: bool = False
    equipment_codes: list[str] = Field(default_factory=list)
    snapshot_date: str = ""


class RelationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    head_id: str
    head_label: EntityLabel
    rel_type: RelationType
    tail_id: str
    tail_label: EntityLabel
    source: str
    evidence: str
    sources: list[str] = Field(default_factory=list)
    evidences: list[str] = Field(default_factory=list)
    properties: dict[str, str | int | float | bool] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_relation(self) -> Self:
        head, tail = RELATION_SCHEMA[self.rel_type]
        if (self.head_label, self.tail_label) != (head, tail):
            raise ValueError(
                f"{self.rel_type.value} 的方向必须为 {head.value} → {tail.value}"
            )
        self.source = self.source.strip()
        self.evidence = self.evidence.strip()
        if not self.source or not self.evidence:
            raise ValueError("关系的来源和证据均不能为空")
        if self.source not in self.sources:
            self.sources.append(self.source)
        if self.evidence not in self.evidences:
            self.evidences.append(self.evidence)
        return self


NEO4J_CONSTRAINTS: list[str] = [
    f"CREATE CONSTRAINT {label.value.lower()}_id IF NOT EXISTS "
    f"FOR (n:{label.value}) REQUIRE n.id IS UNIQUE;"
    for label in EntityLabel
]


def export_ontology_mermaid() -> str:
    """从关系契约生成可直接嵌入 Mermaid 的有向图。"""
    lines = ["flowchart LR"]
    for relation, (head, tail) in RELATION_SCHEMA.items():
        lines.append(f"    {head.value} -->|{relation.value}| {tail.value}")
    return "\n".join(lines)
