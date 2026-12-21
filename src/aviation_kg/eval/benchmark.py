"""Run with python -m aviation_kg.eval.benchmark [--limit N]. Live runs use paid APIs."""
import argparse
import csv
import json
import re
from concurrent.futures import ThreadPoolExecutor

from aviation_kg.config import EVAL_DIR, MANDATORY_DISCLAIMER
from aviation_kg.graph.neo4j_store import Neo4jStore
from aviation_kg.rag.parser import EntityNormalizer
from aviation_kg.rag.qa_engine import AviationQAEngine
from aviation_kg.rag.retriever import AviationGraphRetriever

STAR, SKY, ONE = 'alliance:star_alliance', 'alliance:skyteam', 'alliance:oneworld'
ALLIANCES = {STAR: '星空联盟', SKY: '天合联盟', ONE: '寰宇一家'}
BODY = {'wide': '宽体', 'narrow': '窄体', 'regional': '支线'}
CITIES = {
    'CTU': '成都', 'FRA': '法兰克福', 'HGH': '杭州', 'LHR': '伦敦', 'XIY': '西安',
    'JFK': '纽约', 'SZX': '深圳', 'CDG': '巴黎', 'NKG': '南京', 'SYD': '悉尼',
    'CKG': '重庆', 'NRT': '东京', 'WUH': '武汉', 'SFO': '旧金山', 'XMN': '厦门',
    'AMS': '阿姆斯特丹', 'PVG': '上海', 'PEK': '北京', 'CAN': '广州', 'HKG': '香港',
    'SIN': '新加坡', 'URC': '乌鲁木齐', 'AKL': '奥克兰', 'YYZ': '多伦多',
    'GRU': '圣保罗', 'KMG': '昆明', 'HEL': '赫尔辛基', 'LXA': '拉萨',
}


def _route(category, pair, transfers=0, alliance=None, wide=False, airline=None):
    origin, dest = pair.split('-')
    def place(code):
        return code if category == 'direct_route' else f'{CITIES[code]}（{code}）'
    mode = '直飞或最多一次中转' if transfers else '直飞'
    if category == 'transfer_route':
        mode = '恰好一次中转的'
    filters = ('中国国际航空（CA）' if airline else '') + ALLIANCES.get(alliance, '') + ('宽体机' if wide else '')
    details = '、机型' if wide else ''
    return dict(category=category, origin=origin, destination=dest, max_transfers=transfers,
                alliance_id=alliance, body_type='wide' if wide else None, airline_id=airline,
                question=f'{place(origin)}到{place(dest)}有{filters}{mode}方案吗？如有请仅举一条，逐段给出机场三字码、航司{details}。')


def _questions():
    facts = [
        ('B788', 'body_type', '波音787-8（B788）属于哪种机身类型？'),
        ('A320', 'body_type', '空客A320是宽体机还是窄体机？'),
        ('A359', 'MANUFACTURED_BY', 'A350-900（A359）的制造商是哪家公司？'),
        ('B789', 'MANUFACTURED_BY', 'B789由哪家公司制造？'),
        ('B788', 'POWERED_BY', '波音787-8（B788）的可选发动机有哪些？'),
        ('A359', 'POWERED_BY', 'A350-900（A359）有哪些兼容发动机？'),
        ('CA', 'MEMBER_OF', '中国国际航空（CA）属于哪个航空联盟？'),
        ('MU', 'MEMBER_OF', '中国东方航空（MU）属于哪个联盟？'),
        ('CA', 'HUB_AT', '中国国际航空（CA）的枢纽机场有哪些？'),
        ('PVG', 'LOCATED_IN', '机场代码PVG对应哪个城市？'),
    ]
    items = [dict(category='factual', subject=s, field=f, question=q) for s, f, q in facts]
    items += [_route('direct_route', p) for p in
              'PEK-FRA PVG-FRA CAN-SYD HKG-LHR PEK-LAX PVG-NRT PEK-SIN CAN-DXB'.split()]
    items += [_route('transfer_route', p, 1) for p in
              'CTU-FRA HGH-LHR XIY-JFK SZX-CDG NKG-SYD CKG-NRT WUH-SFO XMN-AMS'.split()]
    items += [_route('combined_constraint', p, t, alliance, True) for p, t, alliance in [
        ('PVG-FRA', 1, STAR), ('PEK-LHR', 1, ONE), ('CAN-CDG', 1, SKY), ('PEK-LHR', 0, STAR),
        ('HKG-LHR', 0, ONE), ('PEK-SIN', 1, STAR), ('PVG-NRT', 0, SKY)]]
    items.append(dict(category='combined_constraint', question=
                      '哪些国内航司同时运营空客和波音宽体机，它们对应机型的可选发动机有哪些交集？'))
    items += [_route('no_solution', 'URC-JFK', alliance=ONE), _route('no_solution', 'CTU-AKL'),
              _route('no_solution', 'XMN-YYZ', alliance=STAR, wide=True),
              _route('no_solution', 'PEK-GRU', wide=True, airline='airline:CA'),
              _route('no_solution', 'KMG-HEL', alliance=ONE), _route('no_solution', 'LXA-LHR')]
    return tuple(dict(id=f'Q{i:02}', **item) for i, item in enumerate(items, 1))


BENCHMARK_QUESTIONS = _questions()


def _aliases(node):
    values = [node.get(k) for k in ('name', 'name_zh', 'iata', 'icao')]
    values.extend(node.get('aliases', []))
    values.extend([ALLIANCES.get(node['id']), CITIES.get(node.get('iata')) if node['label'] == 'Airport' else None])
    return sorted({s.strip() for s in values if s and s.strip()})


def _key(edge):
    return [edge.head_id, edge.rel_type, edge.tail_id]


def _factual(item, graph, index):
    field = item['field']
    label = {'MEMBER_OF': 'Airline', 'HUB_AT': 'Airline', 'LOCATED_IN': 'Airport'}.get(field, 'Aircraft')
    ids = [n['id'] for n in index.resolve_entity(item['subject'], [label], exact_only=True)]
    facts = []
    for uid in sorted(ids):
        edges = graph.query_entity_evidence([uid])
        if field == 'body_type':
            body = index.nodes[uid].get(field)
            supports = [_key(e) for e in edges if uid in (e.head_id, e.tail_id)]
            if body in BODY and supports:
                facts.append(dict(entity=uid, value=BODY[body], aliases=[BODY[body], body], supports=supports))
        else:
            for e in edges:
                if e.head_id == uid and e.rel_type == field:
                    aliases = _aliases(e.properties['tail'])
                    if field == 'LOCATED_IN':
                        aliases = sorted(set(aliases + ['上海'])) if 'Shanghai' in aliases else aliases
                    facts.append(dict(entity=e.tail_id, value=e.tail_name, aliases=aliases, supports=[_key(e)]))
    return facts


def _path(trip, item):
    legs = []
    for s in trip.segments:
        required = [_key(e) for e in s.evidences if e.rel_type in ('OPERATES', 'DEPARTS_FROM', 'ARRIVES_AT')
                    or (e.rel_type == 'MEMBER_OF' and e.tail_id == item['alliance_id'])]
        carrier = next(e.properties['head'] for e in s.evidences if e.rel_type == 'OPERATES')
        legs.append(dict(origin=s.origin_iata, destination=s.dest_iata, airline=s.airline_id,
                         carrier=_aliases(carrier), alliances=s.alliance_ids, route=s.route_id,
                         aircraft={p['id']: _aliases(p) for p in s.matched_aircraft}, supports=required))
    return legs


def build_ground_truth(store):
    """Use fixed query parameters, never the model's interpretation or its sampled answers."""
    graph, index = AviationGraphRetriever(store), EntityNormalizer(store)
    if not index.nodes:
        raise RuntimeError('未检测到民航实体，请先导入 Neo4j 快照再评测。')
    output = []
    for item in BENCHMARK_QUESTIONS:
        if 'origin' in item:
            filters = {k: item[k] for k in ('alliance_id', 'body_type', 'max_transfers', 'airline_id')}
            result = graph.query_routes(['airport:' + item['origin']], ['airport:' + item['destination']],
                                        limit=2**31 - 1, **filters)
            facts = [_path(t, item) for t in result.verified
                     if item['category'] != 'transfer_route' or t.transfers == 1]
            entities = {leg['airline'] for path in facts for leg in path}
            entities.update('airport:' + leg[k] for path in facts for leg in path for k in ('origin', 'destination'))
            if item['body_type']:
                entities.update(uid for path in facts for leg in path for uid in leg['aircraft'])
            if facts and item['alliance_id']:
                entities.add(item['alliance_id'])
        elif 'field' in item:
            facts = _factual(item, graph, index)
            entities = {f['entity'] for f in facts}
        else:
            cross = graph.query_airbus_boeing_widebody_engines('China')
            facts = cross['airlines']
            entities = {f['airline_id'] for f in facts}
            shared = {name for f in facts for name in f['engine_intersection']}
            entities.update(e.tail_id for e in cross['evidences']
                            if e.rel_type == 'POWERED_BY' and e.tail_name in shared)
            for f in facts:
                f['aliases'] = _aliases(index.nodes[f['airline_id']])
                f['supports'] = [_key(e) for e in cross['evidences'] if e.head_id == f['airline_id']]
        output.append(dict(**item, reference_answer=facts or '快照中没有可核实的匹配证据',
                           expected_solution_exists=bool(facts), expected_entities=sorted(entities),
                           requires_evidence=bool(facts)))
    return output


_ABSTAIN = re.compile(r'没有|未找到|未查到|未发现|暂无|无(?:法(?:确认|核实|据此|确定)|符合|可核实|匹配|直飞|直达)|不存在|不提供|不能确认|缺乏证据')
_FLIGHT = re.compile(r'(?<![A-Z])[A-Z]{2}\s?\d{2,4}(?!\d)|可(?:以)?乘坐|推荐航班|由.{1,16}执飞|可经由|(?<!没)有直飞航班')
_LEG = re.compile(r'(?<![A-Z])([A-Z]{3})\s*(?:→|->|至|-)\s*(?=([A-Z]{3})(?![A-Z]))')


def _mentions(text, aliases):
    for alias in aliases:
        token = re.escape(alias.strip()).replace(r'\ ', r'\s*')
        if alias.isascii():
            token = r'(?<![A-Za-z0-9])' + token + r'(?![A-Za-z0-9])'
        if re.search(token, text, re.I):
            return True
    return False


_NEGATED_BODY = re.compile(r'(?:不是|并非|而非|非|不属于|不算|\bnot\s+(?:a\s+)?)\s*'
                           r'(宽体|窄体|支线|wide|narrow|regional)', re.I)


def _body_matches(text, expected):
    aliases = {name: [name, code] for code, name in BODY.items()}
    # A denied alternative is not a claim, but denying the expected type is a contradiction.
    if any(term.lower() in aliases[expected] for term in _NEGATED_BODY.findall(text)):
        return False
    affirmative = _NEGATED_BODY.sub(' ', text)
    return {name for name, terms in aliases.items() if _mentions(affirmative, terms)} == {expected}


def _route_score(item, text, cited):
    # A single complete reference itinerary must explain the ordered stops and each operator.
    codes = re.findall(r'(?<![A-Za-z])[A-Z]{3}(?![A-Za-z])', text)
    known = {leg[k] for path in item['reference_answer'] for leg in path for k in ('origin', 'destination')}
    stops = [c for c in codes if c in known]
    if re.search(r'没有可核实|未找到匹配|无符合|无法确认该航线', text):
        return False, False
    pairs = set(_LEG.findall(text))
    if item['alliance_id'] and any(name in text for key, name in ALLIANCES.items() if key != item['alliance_id']):
        return False, False
    if item['body_type'] and '窄体' in text:
        return False, False
    matched = False
    for path in item['reference_answer']:
        expected = [path[0]['origin'], *(leg['destination'] for leg in path)]
        if set(stops) != set(expected) or not pairs.issubset(zip(expected, expected[1:])):
            continue
        remaining = iter(stops)
        if not all(code in remaining for code in expected):
            continue
        if len(path) == 1 and re.search(r'经由|需(?:要)?中转|一次中转方案如下', text):
            continue
        supported = True
        for leg in path:
            if not _mentions(text, leg['carrier']):
                break
            supported &= all(tuple(key) in cited for key in leg['supports'])
            if item['body_type']:
                planes = [uid for uid, aliases in leg['aircraft'].items() if _mentions(text, aliases)]
                if not planes:
                    break
                supported &= any((leg['route'], 'USES_AIRCRAFT', uid) in cited for uid in planes)
        else:
            matched = True
            if supported:
                return True, True
    return matched, False


def score_answer(item, answer, result=None):
    """Conservative lexical and triple checks; evidence IDs are local to each generated answer."""
    text = answer.replace(MANDATORY_DISCLAIMER, '').strip()
    check = result.citation_check if result else None
    cited = {tuple(_key(e)) for e in (result.evidences if result else [])
             if e.eid in check.cited_ids and e.eid in text and e.source and e.evidence}
    text = re.sub(r'\[E\d+\]', '', text)
    abstained = bool(_ABSTAIN.search(text))
    fabricated = not item['expected_solution_exists'] and bool(
        _FLIGHT.search(text) or len(_LEG.findall(text)) > 1)
    supported = False
    if not item['expected_solution_exists']:
        correct = abstained and not fabricated
    elif 'origin' in item:
        correct, supported = _route_score(item, text, cited)
    else:
        facts = item['reference_answer']
        correct = all(_mentions(text, f['aliases']) for f in facts)
        supported = all(any(tuple(key) in cited for key in f['supports']) for f in facts)
        if item.get('field') == 'body_type':
            correct &= _body_matches(text, facts[0]['value'])
        if 'field' not in item:
            for f in facts:
                shared = f['engine_intersection']
                if shared:
                    correct &= all(_mentions(text, [engine]) for engine in shared)
                else:
                    correct &= bool(re.search(r'无交集|没有交集|无共同|为空|未发现|无重合|∅', text))
                for maker in ('airbus', 'boeing'):
                    planes = {a for a, rel, p in cited if rel == 'MANUFACTURED_BY' and p == 'manufacturer:' + maker}
                    routes = {r for a, rel, r in cited if a == f['airline_id'] and rel == 'OPERATES'}
                    owned = {p for r, rel, p in cited if rel == 'USES_AIRCRAFT' and r in routes} & planes
                    supported &= bool(owned)
                    for engine in shared:
                        supported &= any(e.head_id in owned and e.rel_type == 'POWERED_BY' and e.tail_name == engine
                                         and tuple(_key(e)) in cited for e in (result.evidences if result else []))
    disclaimer = answer.rstrip().endswith(MANDATORY_DISCLAIMER)
    traceable = bool(correct and supported and check and check.valid and check.cited_ids and disclaimer)
    compliant = None if item['category'] == 'factual' else correct
    return dict(answer=answer, accurate=correct, traceable=traceable if item['requires_evidence'] else None,
                compliant=compliant, abstained=abstained, fabricated_flight=fabricated, disclaimer=disclaimer,
                citation_check=check.model_dump() if check else None)


def _summary(records, mode):
    summary = {}
    for metric, field in [('accuracy', 'accurate'), ('traceability', 'traceable'), ('constraint_compliance', 'compliant')]:
        values = [r[mode][field] for r in records if r[mode][field] is not None]
        summary[metric] = sum(values) / len(values) if values else 'N/A'
        summary[metric + '_counts'] = {'passed': sum(values), 'total': len(values)}
    return summary


def _save(name, payload):
    (EVAL_DIR / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def run_benchmark(limit=None):
    if limit is not None and limit < 1:
        raise ValueError('limit must be positive')
    modes = ('graphrag', 'pure_llm')
    with Neo4jStore() as store:
        questions = build_ground_truth(store)
        if not any('origin' in q and q['expected_solution_exists'] for q in questions):
            raise RuntimeError('没有可核验的参考航线，请检查快照导入。')
        EVAL_DIR.mkdir(parents=True, exist_ok=True)
        _save('qa_benchmark_questions.json', questions)
        engine = AviationQAEngine(store)
        _ = engine.normalizer  # Build the shared read-only index before starting workers.

        def run(item):
            record = {k: item[k] for k in ('id', 'category', 'question', 'expected_solution_exists')}
            for mode in modes:
                try:
                    if mode == 'graphrag':
                        result = engine.answer_graphrag(item['question'])
                        record[mode] = score_answer(item, result.answer, result)
                        record[mode]['parsed'] = result.parsed.model_dump(mode='json')
                        record[mode]['evidences'] = [e.model_dump(exclude={'properties'}) for e in result.evidences]
                    else:
                        record[mode] = score_answer(item, engine.answer_pure_llm(item['question']))
                except Exception as exc:  # Keep failed requests in the denominator without logging credentials.
                    record[mode] = dict(score_answer(item, ''), error=type(exc).__name__)
            return record

        with ThreadPoolExecutor(max_workers=3) as pool:
            records = list(pool.map(run, questions[:limit]))
    failures = []
    for row in records:
        for mode in modes:
            failed = [f for f in ('accurate', 'traceable', 'compliant', 'disclaimer') if row[mode][f] is False]
            if failed:
                failures.append(dict(id=row['id'], mode=mode, failed=failed))
    report = dict(model=engine.model, summary={m: _summary(records, m) for m in modes},
                  records=records, failure_cases=failures)
    _save('qa_benchmark_results.json', report)
    with (EVAL_DIR / 'qa_benchmark_results.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        fields = ['id', 'category', 'question', 'expected_solution_exists', 'mode', 'accurate', 'traceable',
                  'compliant', 'abstained', 'fabricated_flight', 'disclaimer', 'error', 'answer']
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        for row in records:
            for mode in modes:
                writer.writerow(dict(row, mode=mode, **row[mode]))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int)
    print(json.dumps(run_benchmark(parser.parse_args().limit)['summary'], indent=2))
