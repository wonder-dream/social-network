"""Align extracted aviation graphs, retain evidence and export review pairs."""

import argparse
import csv
import json
import logging
import re
import unicodedata
from collections import Counter, defaultdict, deque
from pathlib import Path

from rapidfuzz import fuzz, process

from aviation_kg.config import EVAL_DIR, PROCESSED_DIR
from aviation_kg.schema.ontology import (
    RELATION_SCHEMA, AircraftNode, AirlineNode, AirportNode, AllianceNode,
    CityNode, EngineNode, EntityLabel, ManufacturerNode, RelationRecord,
    RouteNode, make_aircraft_id, make_airline_id, make_airport_id, make_alliance_id,
    make_city_id, make_engine_id, make_manufacturer_id, slugify,
)

MODELS = {cls.model_fields['label'].default.value: cls for cls in (
    AirportNode, CityNode, AirlineNode, AllianceNode, AircraftNode,
    ManufacturerNode, EngineNode, RouteNode,
)}
OF, WIKI = 'openflights', 'wiki'
TECH = {'body_type', 'range_km', 'typical_seats', 'cruise_speed_kmh', 'first_flight_year'}
WIKI_RELS = {'MEMBER_OF', 'HUB_AT', 'POWERED_BY', 'MANUFACTURED_BY'}
PAIR_FIELDS = 'pair_id label left_id left_name right_id right_name stage score predicted_merge decision reason'.split()
REL_FIELDS = 'head_id head_label rel_type tail_id tail_label source evidence sources_json evidences_json properties_json'.split()

# Each line is one equivalence class, scoped to a single label.
GROUPS = {
    'Alliance': '''Star Alliance|星空联盟|星空聯盟
SkyTeam|天合联盟
oneworld|寰宇一家''',
    'Airline': '''Air China|中国国际航空|中国国际航空公司|国航
China Eastern Airlines|中国东方航空|中国东方航空公司|东航
China Southern Airlines|中国南方航空|中国南方航空公司|南航
Hainan Airlines|海南航空|海航
Shenzhen Airlines|深圳航空|深航
Xiamen Airlines|厦门航空|厦航
Cathay Pacific|Cathay Pacific Airways|国泰航空
Singapore Airlines|新加坡航空|新航
United Airlines|美国联合航空|联合航空|美联航
American Airlines|美国航空|美航
Delta Air Lines|达美航空
Lufthansa|Deutsche Lufthansa|汉莎|德国汉莎|汉莎航空|德国汉莎航空
British Airways|英国航空|英航
Air France|法国航空|法航
KLM|KLM Royal Dutch Airlines|荷兰皇家航空|荷航
Emirates|Emirates Airline|阿联酋航空
Qatar Airways|卡塔尔航空
Turkish Airlines|土耳其航空
All Nippon Airways|全日空|全日本空输
Asiana Airlines|韩亚航空
Japan Airlines|日本航空|日航
Korean Air|大韩航空
Air Canada|加拿大航空
Qantas|澳洲航空''',
    'Airport': '''Beijing Capital International Airport|Beijing Capital Intl|北京首都国际机场|首都机场
Beijing Daxing International Airport|北京大兴国际机场
Shanghai Pudong International Airport|Pudong|上海浦东国际机场|浦东机场
Shanghai Hongqiao International Airport|Hongqiao Intl|上海虹桥国际机场
Guangzhou Baiyun International Airport|Baiyun Intl|广州白云国际机场
Shenzhen Baoan International Airport|Baoan Intl|深圳宝安国际机场
Chengdu Shuangliu International Airport|双流机场|成都双流国际机场
Hong Kong International Airport|Hong Kong Intl|香港国际机场|赤鱲角机场
Singapore Changi Airport|Changi Intl|新加坡樟宜机场|樟宜机场
London Heathrow Airport|Heathrow|伦敦希思罗机场|希思罗机场
Frankfurt Airport|Frankfurt Main|法兰克福机场
Paris Charles de Gaulle Airport|Charles de Gaulle|巴黎戴高乐机场
Dubai International Airport|Dubai Intl|迪拜国际机场
John F Kennedy International Airport|John F Kennedy Intl|纽约肯尼迪国际机场|肯尼迪国际机场
Los Angeles International Airport|Los Angeles Intl|洛杉矶国际机场
Hartsfield Jackson Atlanta International Airport|Hartsfield Jackson Atlanta Intl|亚特兰大国际机场
Tokyo Haneda Airport|Tokyo Intl|东京国际机场|羽田机场
Narita International Airport|Narita Intl|成田国际机场
Incheon International Airport|Incheon Intl|仁川国际机场''',
    # First two fields are the canonical English and Chinese display names.
    'Manufacturer': '''Boeing|波音|The Boeing Company|波音公司|波音民用飞机集团|波音商用飞机集团|Boeing Commercial Airplanes
Airbus|空中客车|Airbus Industrie|空中客车公司|空中客车集团|空客|Airbus SAS|Airbus SE|Airbus Group
Embraer|巴西航空工业|巴西航空工业公司|巴航工业
Bombardier|庞巴迪|庞巴迪宇航|庞巴迪航空|Canadair|加拿大航空航天
COMAC|中国商飞|中国商用飞机|中国商用飞机有限责任公司
Rolls-Royce|罗尔斯·罗伊斯|劳斯莱斯|罗罗|罗尔斯·罗伊斯控股
GE Aerospace|通用电气航空|GE|GE Aviation|General Electric|通用电气|奇异航空
Pratt & Whitney|普惠|Pratt and Whitney|普惠公司|普拉特·惠特尼
CFM International|CFM国际|CFM|CFM国际公司
Engine Alliance|发动机联盟
IAE|国际航空发动机|International Aero Engines|国际航空发动机公司''',
    'Engine': '''GE90|General Electric GE90|通用电气GE90
GEnx|General Electric GEnx|通用电气GEnx
CFM56|CFM International CFM56
LEAP|CFM International LEAP|CFM LEAP
PW4000|Pratt Whitney PW4000|普惠PW4000''',
    'Aircraft': '''Embraer E-Jet|巴西航空工业E系列|E-Jet
Bombardier CRJ|Canadair RJ|庞巴迪CRJ|CRJ''',
}
for series in ('700', '800', '900', '1000', '7000', 'XWB'):
    GROUPS['Engine'] += f'\nTrent {series}|Rolls Royce Trent {series}|遄达{series}|罗尔斯罗伊斯遄达{series}'

TRAD = str.maketrans('國際聯機場東廣漢達飛華蘭門爾業龐寶興輸龍馬臺韓亞發動特倫車團電氣羅勞萊', '国际联机场东广汉达飞华兰门尔业庞宝兴输龙马台韩亚发动特伦车团电气罗劳莱')


def normalize(text):
    text = unicodedata.normalize('NFKC', text).casefold().translate(TRAD)
    return re.sub(r'[\W_]+', '', text).replace('空中巴士', '空中客车').replace('瑞达', '遄达')


ALIASES = {(label, normalize(alias)): normalize(line.split('|')[0])
           for label, lines in GROUPS.items() for line in lines.splitlines()
           for alias in line.split('|')}
MANUFACTURERS = {normalize(en): (en, zh) for en, zh, *_ in
                 (line.split('|') for line in GROUPS['Manufacturer'].splitlines())}


def manufacturer(node):
    for name in (node['name'], node.get('name_zh'), *node.get('aliases', [])):
        key = ALIASES.get(('Manufacturer', normalize(name or '')))
        if key:
            return MANUFACTURERS[key]
    return None


ENGINE_MODEL = re.compile(r'(trent|leap|genx|ge|cfm|cf|pw|gp|jt|v)(xwb[a-z0-9]*|\d[a-z0-9]*)')


def engine(text):
    """Keep the full model suffix, including letters such as LEAP-1B."""
    key = re.sub('发动机|引擎|系列|engines?$', '', normalize(text))
    key = re.sub('遄达|特伦特', 'trent', key)
    key = re.sub('普惠|pratt(?:and)?whitney', 'pw', key)
    key = re.sub('通用电气|generalelectric', 'ge', key)
    match = ENGINE_MODEL.search(key)
    if match:
        return match[0], match.groups()
    for family in ('trent', 'leap', 'genx'):
        if key.endswith(family):
            return family, (family, '')
    # Unknown series still need a numeric guard (e.g. RB211-524 vs RB211-535).
    numeric = re.search(r'\d[a-z0-9]*', key)
    return key, ('numeric', numeric[0]) if numeric else ('', '')


BODY_TYPES = {
    **dict.fromkeys(('B787', 'B777', 'B747', 'B767', 'A350', 'A330', 'A380', 'A340'), 'wide'),
    'B737': 'narrow', 'A320': 'narrow', 'EJet': 'regional', 'CRJ': 'regional',
}


def aircraft(text):
    """Return (family, precise model). Empty model denotes a family, not a wildcard."""
    s = re.sub(r'(?:系列客机|系列|家族|family|series|客机|dreamliner|梦想客机)$', '', normalize(text))
    s = re.sub(r'^(?:boeing|波音)b', 'b', s)
    s = re.sub(r'^(?:airbus|空中客车|空客)a', 'a', s)
    s = ALIASES.get(('Aircraft', s), s)
    # Short equipment designators (B789, A359, etc.) are variants, not parents.
    short = re.fullmatch(r'b7([34768])([a-z0-9])', s)
    if short and short[2] != '7':
        family = f'B7{short[1]}7'
        return family, s.upper()
    if re.fullmatch(r'a3[3458][a-z0-9]', s) and not s.endswith('0'):
        return s[:3].upper() + '0', s.upper()
    if re.fullmatch(r'a(19|20|21)n', s):
        return 'A320', s.upper()
    if s in ('e90', 'e95'):
        return 'EJet', 'E1' + s[1:]
    for pattern, prefix in (
        (r'(?:boeing|波音|b)?(7[0-9]7)(.*)', 'B'),
        (r'(?:airbus|空中客车|空客)?a?(3\d\d)(.*)', 'A'),
        (r'(?:embraer|巴西航空工业)?e?(170|175|190|195)(.*)', 'E'),
        (r'(?:bombardier|庞巴迪|canadair)?(?:crj|rj)(.*)', 'CRJ'),
    ):
        match = re.fullmatch(pattern, s)
        if not match:
            continue
        if prefix == 'CRJ':
            return 'CRJ', 'CRJ' + match[1] if match[1] else ''
        model = prefix + match[1]
        family = 'EJet' if prefix == 'E' else model
        if model in {'A318', 'A319', 'A321'}:
            family = 'A320'
        return family, model + match[2] if model != family or match[2] else ''
    return ('EJet', '') if s == 'embraerejet' else ('', '')


def identity(node):
    label = node['label']
    names = [node['name'], node.get('name_zh', ''), *node.get('aliases', [])]
    codes = {k: node[k].strip().upper() for k in ('iata', 'icao')
             if node.get(k) and node[k].strip().upper() not in ('', r'\N')}
    code_keys = {normalize(code) for code in codes.values()}
    keys = set()
    model = ('', '')
    for name in names:
        key = normalize(name or '')
        if not key:
            continue
        if label == 'Engine':
            key, signature = engine(name)
            if not key:
                continue
            if not model[0]:
                model = signature
        if label == 'Aircraft':
            family, variant = aircraft(name)
            if family:
                if not model[0]:
                    model = family, variant
                key = (variant or family).lower()
        # A code repeated as an alias is not independent name evidence.
        if normalize(name) not in code_keys:
            keys.add(ALIASES.get((label, key), key))
    if label == 'Aircraft' and not model[1]:
        for value in (codes.get('icao'), codes.get('iata'), node.get('family')):
            family, variant = aircraft(value or '')
            if family and (not model[0] or (family == model[0] and variant)):
                model = family, variant
                if variant:
                    break
    if label == 'Route':
        codes = {k: node[k].upper() for k in ('airline_code', 'origin_iata', 'dest_iata')}
    return keys, codes, model


def guard(left, right, a, b):
    if left['label'] == 'Engine' and a[2][0] and b[2][0] and a[2] != b[2]:
        return 'rejected_variant'
    if any(a[1][k] != b[1][k] for k in a[1].keys() & b[1].keys()):
        return 'code_conflict'
    if a[2][0] and b[2][0] and a[2] != b[2]:
        # A short designator and a spelled-out variant can denote the same plane.
        shared_codes = a[1].keys() & b[1].keys()
        if not (shared_codes and a[2][0] == b[2][0] and a[2][1] and b[2][1]
                and any(a[1][k] in (a[2][1], b[2][1]) for k in shared_codes)):
            return 'rejected_variant'
    if left['label'] == 'City' and left.get('country') and right.get('country'):
        if normalize(left['country']) != normalize(right['country']):
            return 'country_conflict'
    return ''


def union(*groups):
    return list(dict.fromkeys(x for group in groups for x in group if x))


def missing(value):
    return value in (None, '', 'unknown', r'\N', [])


def wiki_id(node):
    label, name = node['label'], node['name']
    if label == 'Manufacturer' and (names := manufacturer(node)):
        return make_manufacturer_id(names[0])
    iata, icao = node.get('iata'), node.get('icao')
    try:
        if label == 'Airport':
            return make_airport_id(iata)
        if label == 'Airline':
            return make_airline_id(iata, icao)
        if label == 'Aircraft':
            return make_aircraft_id(iata or icao or '')
        if label == 'City' and node.get('country'):
            return make_city_id(name, node['country'])
    except ValueError:
        pass  # No usable code; use a name-based ID instead.
    factory = {'Alliance': make_alliance_id, 'Manufacturer': make_manufacturer_id,
               'Engine': make_engine_id}.get(label)
    return factory(name) if factory else f'{label.lower()}:{slugify(name)}'


def wiki_node(raw):
    label = EntityLabel(raw['label']).value
    node = {k: v for k, v in raw.items() if k in MODELS[label].model_fields}
    name_zh = (node.get('name_zh') or '').strip()
    name = (node.get('name') or '').strip() or name_zh
    node['name'] = name
    node['name_zh'] = name_zh or (name if re.search(r'[\u3400-\u9fff]', name) else '')
    if not node.get('id'):
        node['id'] = wiki_id(node)
    node['source'] = raw.get('source', '')
    return node


class Alignment:
    def __init__(self):
        self.nodes = {}
        self.keys = {}
        self.by_label = defaultdict(list)
        self.ids = {}
        self.node_ids = defaultdict(set)
        self.edge_keys = defaultdict(set)
        self.candidate_pairs = []
        self.merges = 0

    def match(self, node):
        label = node['label']
        a = identity(node)
        candidates = {}
        # Routes are identified by their complete topology, never by a similar name.
        pool = self.by_label[label]
        if label == 'Route':
            pool = [i for i in pool if self.keys[i][1] == a[1]]
        for i in pool:
            b = self.keys[i]
            shared = a[1].keys() & b[1].keys()
            if any(a[1][k] == b[1][k] for k in shared):
                candidates[i] = ('code', 100, guard(node, self.nodes[i], a, b))
            elif a[0] & b[0]:
                candidates[i] = ('alias', 100, guard(node, self.nodes[i], a, b))
            elif (a[2][0] and b[2][0] and a[2] != b[2]
                  and (label == 'Engine' or a[2][0] == b[2][0])):
                score = max((fuzz.token_sort_ratio(x, y) for x in a[0] for y in b[0]), default=0)
                candidates[i] = ('variant', score, guard(node, self.nodes[i], a, b))
            elif i == node['id']:
                # IDs can be generated from codes in different namespaces.
                block = guard(node, self.nodes[i], a, b) or 'unverified_id'
                candidates[i] = ('id_collision', 100, block)

        valid = [i for i, (_, _, block) in candidates.items() if not block]
        if not valid and label != 'Route':
            choices = [(i, key) for i in pool if i not in candidates for key in self.keys[i][0]]
            strings = [key for _, key in choices]
            scores = Counter()
            for key in a[0]:
                for _, score, idx in process.extract_iter(key, strings, scorer=fuzz.token_sort_ratio, score_cutoff=70):
                    i = choices[idx][0]
                    scores[i] = max(scores[i], score)
            for i, score in scores.items():
                block = guard(node, self.nodes[i], a, self.keys[i])
                candidates[i] = ('rapidfuzz', score, block)
                if score >= 85 and not block:
                    valid.append(i)

        def primary_key(entity):
            name = normalize(entity['name'])
            return ALIASES.get((label, name), name)

        def rank(i):
            stage, score, _ = candidates[i]
            # Prefer the canonical ID over incidental alias ties, never over a guard.
            prefer = stage == 'alias' and label in {'Manufacturer', 'Airline', 'Airport', 'Engine'}
            canonical = prefer and i == node['id']
            primary = prefer and primary_key(self.nodes[i]) == primary_key(node)
            return ({'code': 2, 'alias': 1, 'rapidfuzz': 0}[stage], score, canonical, primary)

        best = max(map(rank, valid), default=None)
        winners = [i for i in valid if rank(i) == best]
        winner = winners[0] if len(winners) == 1 else None
        for i, (stage, score, block) in candidates.items():
            if block:
                decision = block
            elif i == winner:
                decision = 'merged'
            elif i in winners:
                decision = 'needs_review_tie'
            else:
                decision = 'below_threshold' if score < 85 else 'lower_priority'
            self.candidate_pairs.append(dict(zip(PAIR_FIELDS, (
                len(self.candidate_pairs) + 1, label, node['id'], node['name'], i,
                self.nodes[i]['name'], stage, round(score, 4), int(i == winner),
                decision, stage if i == winner else decision,
            ), strict=True)))
        return winner

    def add(self, raw, origin):
        node = wiki_node(raw) if origin == WIKI else dict(raw)
        label = EntityLabel(node['label']).value
        original = node['id']
        if label == 'Manufacturer' and (names := manufacturer(node)):
            node['aliases'] = union(node.get('aliases', []), [node['name'], node.get('name_zh')])
            node['name'], node['name_zh'] = names
            node['id'] = make_manufacturer_id(node['name'])
        node['sources'] = union(node.get('sources', []), [node.pop('source', '')]) or [origin]
        codes = identity(node)[1]
        for field in ('iata', 'icao'):
            if field in node:
                node[field] = codes.get(field, '')
        # OpenFlights IDs define the baseline; don't fuzzy-collapse different routes or hubs.
        target = self.match(node) if origin == WIKI or node['id'] in self.nodes else None
        if target is None:
            target = node['id']
            while target in self.nodes:
                target += ':' + origin
            node['id'] = target
            self.nodes[target] = node
            self.by_label[label].append(target)
        else:
            self.merges += 1
            base = self.nodes[target]
            base['aliases'] = union(base.get('aliases', []), node.get('aliases', []),
                                    [node['name'], node.get('name_zh')])
            base['sources'] = union(base['sources'], node['sources'])
            for key, value in node.items():
                if key in ('id', 'label', 'aliases', 'sources') or missing(value):
                    continue
                if missing(base.get(key)) or (origin == WIKI and (key in TECH or label == 'Alliance')):
                    base[key] = value
        self.keys[target] = identity(self.nodes[target])
        self.ids[origin, original] = target
        self.node_ids[origin].add(target)
        return target


def provenance(edge, key):
    values = edge.get(key + 's', [])
    single = edge.get(key, '')
    return union(values, [] if single == ' | '.join(values) else [single])


def wiki_edge(graph, raw):
    labels = raw['head_label'], raw['tail_label']
    if RELATION_SCHEMA.get(raw['rel_type']) != labels or 'Route' in labels:
        raise ValueError(f"invalid named endpoints for {raw['rel_type']}: {labels}")
    edge = {k: v for k, v in raw.items() if k in RelationRecord.model_fields}
    edge['evidence'] = raw.get('evidence') or raw.get('evidence_quote', '')
    if raw['rel_type'] == 'POWERED_BY':
        edge['properties'] = {'relation_scope': 'aircraft_compatible', **raw.get('properties', {})}
    # Validate both ends and provenance before inserting either stub.
    stubs = {}
    for end in ('head', 'tail'):
        code = (raw.get(end + '_code') or '').strip().upper()
        label = raw[end + '_label']
        stub = wiki_node(dict(label=label, name=raw[end + '_name'], source=raw['source'],
                              iata=code if len(code) in (2, 3) else '',
                              icao=code if len(code) in (3, 4) else ''))
        # A three-character token is ambiguous. Don't manufacture a conflict
        # with the other namespace on an already coded OpenFlights node.
        if len(code) == 3 and 'iata' in stub:
            if label == 'Airline':
                stub['iata'] = ''
            elif label == 'Airport':
                stub['icao'] = ''
            elif label == 'Aircraft':
                for field in ('iata', 'icao'):
                    if any(graph.keys[i][1].get(field) == code for i in graph.by_label[label]):
                        stub['icao' if field == 'iata' else 'iata'] = ''
                        break
        stubs[end] = stub
        edge[end + '_id'] = stub['id']
    record = RelationRecord.model_validate(edge).model_dump(mode='json')
    for end, stub in stubs.items():
        record[end + '_id'] = graph.add(stub, WIKI)
    return record


def fuse_edges(graph, inputs):
    direct = defaultdict(dict)
    family_edges = defaultdict(list)
    for origin, (_, edges) in inputs.items():
        for raw in edges:
            if origin == WIKI and not (raw.get('head_id') and raw.get('tail_id')):
                try:
                    edge = wiki_edge(graph, raw)
                except (KeyError, ValueError, TypeError) as exc:
                    logging.warning('Skipping invalid Wikipedia relation: %s', exc)
                    continue
            else:
                edge = dict(raw)
                for end in ('head', 'tail'):
                    key = end + '_id'
                    edge[key] = graph.ids[origin, raw[key]]
                    edge.setdefault(end + '_label', graph.nodes[edge[key]]['label'])
                edge = RelationRecord.model_validate(edge).model_dump(mode='json')
            for field in ('source', 'evidence'):
                edge[field + 's'] = provenance(raw if raw.get(field) else edge, field)
            h, r, t = edge['head_id'], edge['rel_type'], edge['tail_id']
            graph.edge_keys[origin].add((h, r, t))
            direct[h, r].setdefault(origin, []).append(edge)
            if origin == WIKI and r in ('MANUFACTURED_BY', 'POWERED_BY'):
                family_edges[h, r].append(edge)

    selected = []
    for (_, rel), groups in direct.items():
        preferred = WIKI if rel in WIKI_RELS else OF
        # Additional hubs and compatible engines are not mutually exclusive.
        authoritative = set() if rel in ('HUB_AT', 'POWERED_BY') else {
            e['tail_id'] for e in groups.get(preferred, [])}
        for origin in (OF, WIKI):
            for edge in groups.get(origin, []):
                if not authoritative or edge['tail_id'] in authoritative:
                    selected.append((origin, edge))

    families = defaultdict(list)
    for h in graph.by_label['Aircraft']:
        family, variant = graph.keys[h][2]
        if h in graph.node_ids[WIKI] and family and not variant:
            families[family].append(h)
    inherited = 0
    for raw in inputs[OF][0]:
        if raw['label'] != 'Aircraft':
            continue
        h = graph.ids[OF, raw['id']]
        node = graph.nodes[h]
        family, _ = graph.keys[h][2]
        if family and missing(node.get('family')):
            node['family'] = family
        for parent in families[family]:
            if parent == h:
                continue
            base = graph.nodes[parent]
            if missing(node.get('body_type')) and base.get('body_type') in ('wide', 'narrow', 'regional'):
                node['body_type'] = base['body_type']
                node['sources'] = union(node['sources'], base['sources'])
            for rel in ('MANUFACTURED_BY', 'POWERED_BY'):
                if (h, rel) in direct:
                    continue
                for edge in family_edges[parent, rel]:
                    selected.append((WIKI, {**edge, 'head_id': h, 'properties': {
                        'relation_scope': 'aircraft_family_compatible'}}))
                    inherited += 1
        if missing(node.get('body_type')) and family in BODY_TYPES:
            node['body_type'] = BODY_TYPES[family]

    unique = {}
    for origin, edge in selected:
        key = tuple(edge[k] for k in ('head_id', 'rel_type', 'tail_id'))
        if key not in unique:
            unique[key] = dict(edge)
        result = unique[key]
        for field in ('source', 'evidence'):
            values = union(result[field + 's'], edge[field + 's'])
            result[field + 's'] = values
            result[field] = ' | '.join(values)
        if origin == (WIKI if key[1] in WIKI_RELS else OF):
            result['properties'] = result['properties'] | edge['properties']
        else:
            result['properties'] = edge['properties'] | result['properties']
    return list(unique.values()), len(selected) - len(unique), inherited


def load_graph(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))

    def rows(*keys):
        for key in keys:
            if key in data:
                values = data[key]
                if isinstance(values, dict):
                    return [row for v in values.values() for row in (v if isinstance(v, list) else [v])]
                return values
        raise ValueError(f'{path}: expected one of {keys}')

    return (rows('nodes', 'entities', 'valid_entities'),
            rows('relations', 'relationships', 'edges', 'triples', 'valid_relations'))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def write_csv(path, fields, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                             for k, v in row.items()})


def sample_pairs(pairs, size=50):
    strata = defaultdict(deque)
    for row in pairs:
        strata[row['label'], row['decision'], row['stage']].append(row)
    sample = []
    while len(sample) < min(size, len(pairs)):
        for group in strata.values():
            if group and len(sample) < size:
                sample.append(group.popleft())
    return sample


def evaluate_fusion_pairs(labeled_csv_path, report_json_path):
    """Use gold_merge (0/1) as the manual judgment; never infer it from predictions."""
    counts = defaultdict(lambda: dict.fromkeys(('TP', 'FP', 'FN', 'TN'), 0))
    counts[None] = dict.fromkeys(('TP', 'FP', 'FN', 'TN'), 0)

    def binary(value):
        return {'0': False, '1': True, 'true': True, 'false': False,
                'yes': True, 'no': False}[value.strip().lower()]

    with Path(labeled_csv_path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        gold = next((key for key in ('gold_merge', 'actual_merge', 'true_merge', 'manual_merge', 'gold_label')
                     if key in (reader.fieldnames or [])), None)
        if not gold:
            raise ValueError('Add a gold_merge column (0/1) before evaluation')
        for row in reader:
            pred, truth = binary(row['predicted_merge']), binary(row[gold])
            key = ('T' if pred == truth else 'F') + ('P' if pred else 'N')
            for group in (None, row['label']):
                counts[group][key] += 1
    for c in counts.values():
        tp, fp, fn = c['TP'], c['FP'], c['FN']
        c['Precision'] = tp / (tp + fp) if tp + fp else 'N/A'
        c['Recall'] = tp / (tp + fn) if tp + fn else 'N/A'
        c['F1'] = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 'N/A'
    report = {'overall': counts.pop(None), 'by_label': dict(counts)}
    write_json(report_json_path, report)
    return report


def counts(nodes, edges):
    return {'total_nodes': len(nodes), 'total_rels': len(edges),
            'nodes_by_label': dict(Counter(n['label'] for n in nodes)),
            'rels_by_type': dict(Counter(e['rel_type'] for e in edges))}


def run_fusion():
    inputs = {OF: load_graph(PROCESSED_DIR / 'openflights_extracted.json'),
              WIKI: load_graph(PROCESSED_DIR / 'wiki_extracted.json')}
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    graph = Alignment()
    for origin, (rows, _) in inputs.items():
        for raw in rows:
            graph.add(raw, origin)
    edges, duplicates, inherited = fuse_edges(graph, inputs)
    nodes = [MODELS[n['label']].model_validate(n).model_dump(mode='json') for n in graph.nodes.values()]
    write_json(PROCESSED_DIR / 'fused_graph.json', {'nodes': nodes, 'relations': edges})
    for label, cls in MODELS.items():
        write_csv(PROCESSED_DIR / f'nodes_{label.lower()}.csv', list(cls.model_fields),
                  (n for n in nodes if n['label'] == label))
    for rel in RELATION_SCHEMA:
        rows = ({k: e[k.removesuffix('_json')] for k in REL_FIELDS}
                for e in edges if e['rel_type'] == rel.value)
        write_csv(PROCESSED_DIR / f'rels_{rel.value.lower()}.csv', REL_FIELDS, rows)
    pairs = graph.candidate_pairs
    write_csv(EVAL_DIR / 'candidate_pairs.csv', PAIR_FIELDS, pairs)
    write_csv(EVAL_DIR / 'fusion_50pairs_candidates.csv', PAIR_FIELDS, sample_pairs(pairs))
    after = counts(nodes, edges)
    after['by_source'] = {}
    for origin in inputs:
        ids = graph.node_ids[origin]
        keys = graph.edge_keys[origin]
        after['by_source'][origin] = counts([n for n in nodes if n['id'] in ids],
            [e for e in edges if (e['head_id'], e['rel_type'], e['tail_id']) in keys])
    before = counts([n for rows, _ in inputs.values() for n in rows],
                    [e for _, rels in inputs.values() for e in rels])
    before['by_source'] = {k: counts(*v) for k, v in inputs.items()}
    stats = {'before': before, 'after': after, 'merged_entity_pairs': graph.merges,
             'deduplicated_edges': duplicates, 'propagated_edges': inherited,
             'candidate_pairs': len(pairs), 'sample_size': min(50, len(pairs)),
             'scale_target_met': 2000 <= len(nodes) <= 4000 and 8000 <= len(edges) <= 15000}
    write_json(EVAL_DIR / 'fusion_stats.json', stats)
    return stats


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evaluate', type=Path, help='Review CSV with a gold_merge column')
    parser.add_argument('--report', type=Path, default=EVAL_DIR / 'fusion_evaluation.json')
    args = parser.parse_args()
    result = evaluate_fusion_pairs(args.evaluate, args.report) if args.evaluate else run_fusion()
    print(json.dumps(result, ensure_ascii=False, indent=2))
