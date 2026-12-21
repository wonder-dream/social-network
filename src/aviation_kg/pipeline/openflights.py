"""Build the historical OpenFlights backbone without model calls."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import httpx

from aviation_kg.config import PROCESSED_DIR, RAW_OPENFLIGHTS_DIR
from aviation_kg.schema.ontology import (
    AircraftNode, AirlineNode, AirportNode, BaseEntity, CityNode, ManufacturerNode,
    RelationRecord, RelationType, RouteNode, make_aircraft_id, make_airline_id,
    make_airport_id, make_city_id, make_manufacturer_id, make_route_id,
)

SNAPSHOT_DATE = '2014-06 (OpenFlights historical routes snapshot)'
PINNED_COMMIT_SHA = '2e38b7b630b1ad1341e36357ede6eb8b8247d544'
COLUMNS = {
    'airports.dat': 'airport_id name city country iata icao latitude longitude altitude timezone dst tz type source'.split(),
    'airlines.dat': 'airline_id name alias iata icao callsign country active'.split(),
    'routes.dat': 'airline airline_id src src_id dst dst_id codeshare stops equipment'.split(),
    'planes.dat': 'name iata icao'.split(),
}

# IATA, served city, airport name. Keep translations beside the selection rules.
_CHINA = '''
PEK 北京 北京首都国际机场
PVG 上海 上海浦东国际机场
SHA 上海 上海虹桥国际机场
CAN 广州 广州白云国际机场
SZX 深圳 深圳宝安国际机场
CTU 成都 成都双流国际机场
CKG 重庆 重庆江北国际机场
XIY 西安 西安咸阳国际机场
HGH 杭州 杭州萧山国际机场
NKG 南京 南京禄口国际机场
KMG 昆明 昆明长水国际机场
WUH 武汉 武汉天河国际机场
CSX 长沙 长沙黄花国际机场
XMN 厦门 厦门高崎国际机场
TAO 青岛 青岛流亭国际机场
URC 乌鲁木齐 乌鲁木齐地窝堡国际机场
HKG 香港 香港国际机场
TPE 台北 台湾桃园国际机场
'''
_GLOBAL = '''
NRT 东京 东京成田国际机场
HND 东京 东京羽田机场
KIX 大阪 关西国际机场
ICN 首尔 仁川国际机场
SIN 新加坡 新加坡樟宜机场
KUL 吉隆坡 吉隆坡国际机场
BKK 曼谷 曼谷素万那普机场
DEL 新德里 英迪拉·甘地国际机场
DXB 迪拜 迪拜国际机场
DOH 多哈 多哈国际机场
IST 伊斯坦布尔 伊斯坦布尔机场
LHR 伦敦 伦敦希思罗机场
CDG 巴黎 巴黎戴高乐机场
FRA 法兰克福 法兰克福机场
MUC 慕尼黑 慕尼黑机场
AMS 阿姆斯特丹 阿姆斯特丹史基浦机场
MAD 马德里 马德里巴拉哈斯机场
FCO 罗马 罗马菲乌米奇诺机场
ZRH 苏黎世 苏黎世机场
VIE 维也纳 维也纳国际机场
HEL 赫尔辛基 赫尔辛基万塔机场
JFK 纽约 纽约肯尼迪国际机场
LAX 洛杉矶 洛杉矶国际机场
SFO 旧金山 旧金山国际机场
ORD 芝加哥 芝加哥奥黑尔国际机场
DFW 达拉斯 达拉斯沃思堡国际机场
ATL 亚特兰大 亚特兰大哈茨菲尔德-杰克逊国际机场
IAD 华盛顿 华盛顿杜勒斯国际机场
SEA 西雅图 西雅图塔科马国际机场
YYZ 多伦多 多伦多皮尔逊国际机场
YVR 温哥华 温哥华国际机场
SYD 悉尼 悉尼金斯福德·史密斯机场
MEL 墨尔本 墨尔本机场
AKL 奥克兰 奥克兰国际机场
SVO 莫斯科 莫斯科谢列梅捷沃国际机场
'''
CHINA_MAJOR_AIRPORTS = frozenset(line[:3] for line in _CHINA.strip().splitlines())
GLOBAL_MAJOR_HUBS = frozenset(line[:3] for line in _GLOBAL.strip().splitlines())
SELECTED_AIRPORTS = CHINA_MAJOR_AIRPORTS | GLOBAL_MAJOR_HUBS
CITY_ZH_NAMES = {}
AIRPORT_ZH_NAMES = {}
for _line in (_CHINA + _GLOBAL).splitlines():
    if _line:
        _iata, _city, _airport = _line.split()
        CITY_ZH_NAMES[_iata] = _city
        AIRPORT_ZH_NAMES[_iata] = _airport

AIRLINE_ZH_NAMES = {
    'CA': '中国国际航空', 'MU': '中国东方航空', 'CZ': '中国南方航空', 'HU': '海南航空',
    'CX': '国泰航空', 'ZH': '深圳航空', 'MF': '厦门航空', '3U': '四川航空',
    'FM': '上海航空', 'LH': '德国汉莎航空', 'UA': '美国联合航空', 'NH': '全日空',
    'SQ': '新加坡航空', 'AC': '加拿大航空', 'TK': '土耳其航空', 'LX': '瑞士国际航空',
    'TG': '泰国国际航空', 'OZ': '韩亚航空', 'BR': '长荣航空', 'AF': '法国航空',
    'KL': '荷兰皇家航空', 'DL': '达美航空', 'KE': '大韩航空', 'VN': '越南航空',
    'AA': '美国航空', 'BA': '英国航空', 'JL': '日本航空', 'QF': '澳洲航空',
    'QR': '卡塔尔航空', 'EK': '阿联酋航空',
}
SELECTED_AIRLINES = frozenset(AIRLINE_ZH_NAMES)

EQUIPMENT_FALLBACK_MAP = {
    '789': 'Boeing 787-9', '788': 'Boeing 787-8', '781': 'Boeing 787-10',
    '359': 'Airbus A350-900', '351': 'Airbus A350-1000', '77W': 'Boeing 777-300ER',
    '77L': 'Boeing 777-200LR', '773': 'Boeing 777-300', '772': 'Boeing 777-200',
    '388': 'Airbus A380-800', '333': 'Airbus A330-300', '332': 'Airbus A330-200',
    '339': 'Airbus A330-900neo', '343': 'Airbus A340-300', '346': 'Airbus A340-600',
    '320': 'Airbus A320', '321': 'Airbus A321', '319': 'Airbus A319',
    '32N': 'Airbus A320neo', '32Q': 'Airbus A321neo', '738': 'Boeing 737-800',
    '73H': 'Boeing 737-800', '737': 'Boeing 737-700', '73G': 'Boeing 737-700',
    '739': 'Boeing 737-900', '7M8': 'Boeing 737 MAX 8', '744': 'Boeing 747-400',
    '748': 'Boeing 747-8', '752': 'Boeing 757-200', '763': 'Boeing 767-300',
    '764': 'Boeing 767-400', 'E90': 'Embraer E190', 'E95': 'Embraer E195',
    'CR9': 'Bombardier CRJ900', 'CRJ': 'Bombardier CRJ', 'ARJ': 'COMAC C909',
    'C91': 'COMAC C919',
}
MANUFACTURERS = {
    'Boeing': 'Boeing', 'Airbus': 'Airbus', 'Embraer': 'Embraer',
    'Bombardier': 'Bombardier', 'Canadair': 'Bombardier', 'De Havilland': 'Bombardier',
    'COMAC': 'COMAC', '商飞': 'COMAC', 'ATR': 'ATR', 'McDonnell Douglas': 'McDonnell Douglas',
    'Fokker': 'Fokker', 'Sukhoi': 'Sukhoi', 'Tupolev': 'Tupolev',
}


def _metadata(data: bytes) -> dict:
    return {'sha256': hashlib.sha256(data).hexdigest(), 'line_count': len(data.splitlines())}


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def download_openflights(force: bool = False) -> dict:
    """Reuse a verified snapshot, or fetch all four files at one resolved ref."""
    root = RAW_OPENFLIGHTS_DIR
    path = root / 'manifest.json'
    if not force and path.is_file():
        try:
            cached = json.loads(path.read_text(encoding='utf-8'))
            if cached['ref'] and cached['snapshot_date'] == SNAPSHOT_DATE and all(
                _metadata((root / file).read_bytes()) == cached['files'][file] for file in COLUMNS
            ):
                return cached
        except (FileNotFoundError, ValueError, TypeError, KeyError):
            pass  # A partial snapshot must not be mixed with a fresh download.

    with httpx.Client(follow_redirects=True, timeout=60) as client:
        try:
            response = client.get('https://api.github.com/repos/jpatokal/openflights/commits/master', timeout=20)
            sha = response.raise_for_status().json()['sha']
            if not re.fullmatch('[0-9a-f]{40}', sha):
                raise ValueError('Invalid commit SHA')
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            sha = PINNED_COMMIT_SHA
        ref = sha or PINNED_COMMIT_SHA
        base = f'https://raw.githubusercontent.com/jpatokal/openflights/{ref}/data'
        blobs = {file: client.get(f'{base}/{file}').raise_for_status().content for file in COLUMNS}
    if not all(blobs.values()):
        raise ValueError('Empty OpenFlights download')
    manifest = {
        'commit_sha': sha, 'ref': ref, 'downloaded_at_utc': datetime.now(timezone.utc).isoformat(),
        'snapshot_date': SNAPSHOT_DATE, 'license': 'ODbL / Public Domain (OpenFlights)',
        'files': {file: _metadata(data) for file, data in blobs.items()},
    }
    root.mkdir(parents=True, exist_ok=True)
    for file, data in blobs.items():
        (root / file).write_bytes(data)
    _write_json(path, manifest)
    return manifest


def _rows(filename: str):
    """Keep original CSV records, including quoting, separately from cleaned fields."""
    columns = COLUMNS[filename]
    with (RAW_OPENFLIGHTS_DIR / filename).open(encoding='utf-8-sig', newline='') as stream:
        lines = stream.readlines()
    reader = csv.reader(lines)
    start = 0
    for fields in reader:
        raw = ''.join(lines[start:reader.line_num]).rstrip('\r\n')
        start = reader.line_num
        if not fields:
            continue
        if len(fields) != len(columns):
            raise ValueError(f'{filename}:{start}: expected {len(columns)} fields, got {len(fields)}')
        row = {k: None if v.strip() in ('', r'\N') else v.strip() for k, v in zip(columns, fields)}
        row['raw'] = raw
        yield row


def _manufacturer(name: str) -> str | None:
    matches = {canonical for token, canonical in MANUFACTURERS.items()
               if re.search(r'(?<![a-z])' + re.escape(token) + r'(?![a-z])', name, re.I)}
    return matches.pop() if len(matches) == 1 else None


def _index(filename: str, codes) -> dict:
    index = defaultdict(list)
    for row in _rows(filename):
        if row['iata'] in codes:
            index[row['iata']].append(row)
    return index


def _preferred(rows: list, key: str, references: Counter) -> dict:
    # Reused IATA codes: prioritize IDs actually referenced by the historical routes.
    return max(rows, key=lambda r: (references[r[key]], r.get('active') == 'Y', r['raw']), default={})


def build_backbone(manifest: dict) -> dict:
    """Return a flat, validated graph; materialize only endpoints of retained routes."""
    sources = {file: f"openflights:{file}@{manifest['ref'][:8]}" for file in COLUMNS}
    routes_src = sources['routes.dat']
    groups = defaultdict(list)
    airport_refs, airline_refs = Counter(), Counter()
    for row in _rows('routes.dat'):
        carrier, src, dst = row['airline'], row['src'], row['dst']
        if (row['codeshare'] == 'Y' or carrier not in SELECTED_AIRLINES or src == dst
                or src not in SELECTED_AIRPORTS or dst not in SELECTED_AIRPORTS):
            continue
        groups[carrier, src, dst].append(row)
        airport_refs.update([row['src_id'], row['dst_id']])
        airline_refs.update([row['airline_id']])

    airports = _index('airports.dat', SELECTED_AIRPORTS)
    airlines = _index('airlines.dat', SELECTED_AIRLINES)
    equipment = {code for rows in groups.values() for row in rows for code in (row['equipment'] or '').split()}
    planes = _index('planes.dat', equipment)
    nodes: dict[str, BaseEntity] = {}
    relations: list[RelationRecord] = []

    def link(head: BaseEntity, kind: RelationType, tail: BaseEntity, source: str, lines: list[str]):
        relations.append(RelationRecord(
            head_id=head.id, head_label=head.label, rel_type=kind, tail_id=tail.id,
            tail_label=tail.label, source=source, evidence=lines[0], evidences=lines,
            sources=[sources['planes.dat']] if kind == RelationType.MANUFACTURED_BY else [],
        ))

    for code in sorted({iata for _, src, dst in groups for iata in (src, dst)}):
        row = _preferred(airports[code], 'airport_id', airport_refs)
        source = sources['airports.dat'] if row else routes_src
        airport = AirportNode(
            id=make_airport_id(code), name=row.get('name') or code, name_zh=AIRPORT_ZH_NAMES[code],
            iata=code, icao=row.get('icao') or '', city=row.get('city') or '', country=row.get('country') or '',
            latitude=row.get('latitude'), longitude=row.get('longitude'), is_major_hub=True, sources=[source],
        )
        nodes[airport.id] = airport
        if airport.city and airport.country:
            city_id = make_city_id(airport.city, airport.country)
            city = nodes.setdefault(city_id, CityNode(
                id=city_id, name=airport.city, name_zh=CITY_ZH_NAMES[code], country=airport.country, sources=[source],
            ))
            link(airport, RelationType.LOCATED_IN, city, source, [row['raw']])

    for code in sorted({carrier for carrier, _, _ in groups}):
        row = _preferred(airlines[code], 'airline_id', airline_refs)
        airline = AirlineNode(
            id=make_airline_id(code), name=row.get('name') or code, name_zh=AIRLINE_ZH_NAMES[code],
            aliases=[row['alias']] if row.get('alias') else [], iata=code, icao=row.get('icao') or '',
            country=row.get('country') or '', active=row.get('active') == 'Y',
            sources=[sources['airlines.dat'] if row else routes_src],
        )
        nodes[airline.id] = airline

    for code in sorted(equipment):
        candidates = planes[code]
        unique = candidates[0] if len(candidates) == 1 else {}
        name = unique.get('name') or EQUIPMENT_FALLBACK_MAP.get(code, code)
        aircraft = AircraftNode(
            id=make_aircraft_id(code), name=name, iata=code, icao=unique.get('icao') or '',
            sources=[routes_src] + ([sources['planes.dat']] if candidates else []),
        )
        nodes[aircraft.id] = aircraft
        # Never treat a fallback name as evidence. Ambiguous codes need consensus.
        makers = {_manufacturer(row['name'] or '') for row in candidates}
        if len(makers) != 1 or None in makers:
            continue
        maker = makers.pop()
        if name != code and _manufacturer(name) not in (None, maker):
            continue
        maker_id = make_manufacturer_id(maker)
        manufacturer = nodes.setdefault(maker_id, ManufacturerNode(
            id=maker_id, name=maker, sources=[sources['planes.dat']],
        ))
        link(aircraft, RelationType.MANUFACTURED_BY, manufacturer, 'openflights:planes.dat',
             [r['raw'] for r in candidates])

    for (carrier, src, dst), rows in sorted(groups.items()):
        by_code = defaultdict(list)
        for row in rows:
            for code in sorted(set((row['equipment'] or '').split())):
                by_code[code].append(row['raw'])
        stops = min(int(r['stops']) for r in rows if r['stops'] is not None)
        route = RouteNode(
            id=make_route_id(carrier, src, dst), name=f'{carrier} {src}-{dst}', airline_code=carrier,
            origin_iata=src, dest_iata=dst, stops=stops, has_nonstop=stops == 0,
            codeshare=any(r['codeshare'] == 'Y' for r in rows), equipment_codes=sorted(by_code),
            snapshot_date=manifest['snapshot_date'], sources=[routes_src],
        )
        nodes[route.id] = route
        lines = [r['raw'] for r in rows]
        link(nodes[make_airline_id(carrier)], RelationType.OPERATES, route, routes_src, lines)
        link(route, RelationType.DEPARTS_FROM, nodes[make_airport_id(src)], routes_src, lines)
        link(route, RelationType.ARRIVES_AT, nodes[make_airport_id(dst)], routes_src, lines)
        for code in route.equipment_codes:
            link(route, RelationType.USES_AIRCRAFT, nodes[make_aircraft_id(code)], routes_src, by_code[code])

    return {
        'manifest': manifest,
        'filter_config': {
            'china_major_airports': sorted(CHINA_MAJOR_AIRPORTS), 'global_major_hubs': sorted(GLOBAL_MAJOR_HUBS),
            'selected_airports': sorted(SELECTED_AIRPORTS), 'selected_airlines': sorted(SELECTED_AIRLINES),
            'exclude_self_loops': True,
            'exclude_codeshare': True,
        },
        'stats': {
            'selected_route_rows': sum(map(len, groups.values())), 'routes': len(groups),
            'nodes': len(nodes), 'relations': len(relations),
            'nodes_by_label': dict(Counter(n.label.value for n in nodes.values())),
            'relations_by_type': dict(Counter(r.rel_type.value for r in relations)),
        },
        'nodes': [nodes[key].model_dump(mode='json') for key in sorted(nodes)],
        'relations': [r.model_dump(mode='json') for r in relations],
    }


def extract_openflights(force_download: bool = False) -> dict:
    graph = build_backbone(download_openflights(force=force_download))
    _write_json(PROCESSED_DIR / 'openflights_extracted.json', graph)
    return graph


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force-download', action='store_true')
    args = parser.parse_args()
    print(json.dumps(extract_openflights(args.force_download)['stats'], indent=2))


if __name__ == '__main__':
    main()
