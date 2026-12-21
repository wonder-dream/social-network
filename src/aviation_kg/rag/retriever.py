"""Parameterized graph reads and deterministic itinerary verification."""

from collections import defaultdict

from pydantic import BaseModel, Field

from aviation_kg.graph.neo4j_store import Neo4jStore


class EvidenceTriple(BaseModel):
    eid: str
    head_id: str
    head_name: str
    head_label: str
    rel_type: str
    tail_id: str
    tail_name: str
    tail_label: str
    source: str
    evidence: str
    properties: dict = Field(default_factory=dict)


class SegmentResult(BaseModel):
    route_id: str
    airline_id: str
    airline_name: str
    airline_iata: str
    alliance_ids: list[str]
    alliance_names: list[str]
    origin_iata: str
    origin_name: str
    dest_iata: str
    dest_name: str
    stops: int
    has_nonstop: bool
    matched_aircraft: list[dict]
    all_aircraft: list[dict]
    evidences: list[EvidenceTriple]


class ItineraryResult(BaseModel):
    transfers: int
    segments: list[SegmentResult]
    via_airport_iata: str | None = None
    via_airport_name: str | None = None


class ExcludedCandidate(BaseModel):
    description: str
    reason_code: str
    reason_detail: str


class RouteQueryResult(BaseModel):
    verified: list[ItineraryResult]
    excluded: list[ExcludedCandidate]
    evidences: list[EvidenceTriple]
    notes: list[str]


ENGINE_NOTE = ('POWERED_BY 表示维基百科记录的机型兼容或可选发动机，'
               '不代表已核实的具体航司机队装机记录。')


def _name(node):
    return node.get('name_zh') or node.get('name') or node['id']


def _triple(head, kind, tail, props):
    return EvidenceTriple(
        eid='', head_id=head['id'], head_name=_name(head), head_label=head['label'],
        rel_type=kind, tail_id=tail['id'], tail_name=_name(tail), tail_label=tail['label'],
        source=props.get('source', ''), evidence=props.get('evidence', ''),
        properties={**props, 'head': head, 'tail': tail},
    )


def _number(triples):
    unique = {}
    for edge in triples:
        key = edge.head_id, edge.rel_type, edge.tail_id, edge.source, edge.evidence
        if key not in unique:
            unique[key] = edge
            edge.eid = f'[E{len(unique)}]'
        else:
            edge.eid = unique[key].eid
    return list(unique.values())


# Only static Cypher fragments are composed; all user values are bound parameters.
_EDGE = '''{h: properties(startNode(e)), hl: labels(startNode(e))[0],
            t: properties(endNode(e)), tl: labels(endNode(e))[0],
            kind: type(e), props: properties(e)}'''


def _decode(edge):
    return _triple(dict(edge['h'], label=edge['hl']), edge['kind'],
                   dict(edge['t'], label=edge['tl']), edge['props'])


_ROUTES = '''
CALL () {
    MATCH (o:Airport)<-[:DEPARTS_FROM]-(r:Route)-[:ARRIVES_AT]->(d:Airport)
    WHERE o.id IN $origins AND d.id IN $destinations
    RETURN [r] AS legs
    UNION ALL
    MATCH (o:Airport)<-[:DEPARTS_FROM]-(a:Route)-[:ARRIVES_AT]->(h:Airport)
          <-[:DEPARTS_FROM]-(b:Route)-[:ARRIVES_AT]->(d:Airport)
    WHERE o.id IN $origins AND d.id IN $destinations AND h <> o AND h <> d
    RETURN [a,b] AS legs
}
RETURN [r IN legs | {
    route: r{.*, label:'Route'},
    departures: [(r)-[x:DEPARTS_FROM]->(o:Airport) | [o{.*, label:'Airport'}, properties(x)]],
    arrivals: [(r)-[x:ARRIVES_AT]->(d:Airport) | [d{.*, label:'Airport'}, properties(x)]],
    operators: [(a:Airline)-[x:OPERATES]->(r) | {
        airline: a{.*, label:'Airline'}, props: properties(x),
        members: [(a)-[m:MEMBER_OF]->(g:Alliance) | [g{.*, label:'Alliance'}, properties(m)]]}],
    planes: [(r)-[x:USES_AIRCRAFT]->(p:Aircraft) | [p{.*, label:'Aircraft'}, properties(x)]]
}] AS segments
'''


class _Rejected(Exception):
    pass


def _supported(props):
    return bool(props.get('source') and props.get('evidence'))


def _segment(raw, airline_id, alliance_id, body_type):
    route = raw['route']
    if route.get('has_nonstop') is not True or route.get('stops') != 0:
        raise _Rejected('nonstop_violation', '无法确认该段零经停')
    if any(len(raw[k]) != 1 for k in ('operators', 'departures', 'arrivals')):
        raise _Rejected('missing_route_evidence', '运营航司或起降机场不唯一')
    op = raw['operators'][0]
    airline = op['airline']
    origin, dep = raw['departures'][0]
    dest, arr = raw['arrivals'][0]
    if not all(map(_supported, (op['props'], dep, arr))):
        raise _Rejected('missing_route_evidence', '运营或起降关系缺少来源或证据')
    if (not origin.get('iata') or not dest.get('iata') or origin['iata'] == dest['iata']
            or route.get('origin_iata') != origin['iata'] or route.get('dest_iata') != dest['iata']):
        raise _Rejected('direction_violation', '起降机场与航段方向不符')
    if airline_id is not None and airline['id'] != airline_id:
        raise _Rejected('airline_mismatch', '运营航司不符')
    members = sorted(((g, p) for g, p in op['members'] if _supported(p)), key=lambda x: x[0]['id'])
    ids = [g['id'] for g, _ in members]
    if alliance_id is not None and alliance_id not in ids:
        if not ids:
            raise _Rejected('missing_alliance_evidence', '缺少联盟成员关系证据')
        raise _Rejected('alliance_mismatch', '所属联盟不符')
    planes = sorted(raw['planes'], key=lambda x: x[0]['id'])
    supported = [(p, x) for p, x in planes if _supported(x)]
    matches = [p for p, _ in supported if body_type is None or p.get('body_type') == body_type]
    if body_type is not None and not matches:
        if not planes or len(supported) != len(planes) or any(
                p.get('body_type') not in ('wide', 'narrow', 'regional') for p, _ in planes):
            raise _Rejected('missing_body_type_evidence', '缺少可确认机身类型的机型证据')
        raise _Rejected('body_type_mismatch', '已知机型均不符合机身类型')
    return SegmentResult(
        route_id=route['id'], airline_id=airline['id'], airline_name=_name(airline),
        airline_iata=airline.get('iata', ''), alliance_ids=ids,
        alliance_names=[_name(g) for g, _ in members], origin_iata=origin['iata'],
        origin_name=_name(origin), dest_iata=dest['iata'], dest_name=_name(dest),
        stops=route['stops'], has_nonstop=route['has_nonstop'], matched_aircraft=matches,
        all_aircraft=[p for p, _ in planes], evidences=[
            _triple(airline, 'OPERATES', route, op['props']),
            _triple(route, 'DEPARTS_FROM', origin, dep), _triple(route, 'ARRIVES_AT', dest, arr),
            *[_triple(airline, 'MEMBER_OF', g, x) for g, x in members],
            *[_triple(route, 'USES_AIRCRAFT', p, x) for p, x in supported],
        ])


class AviationGraphRetriever:
    def __init__(self, store: Neo4jStore):
        self.store = store

    def _read(self, query, **params):
        with self.store.driver.session() as session:
            return session.run(query, **params).data()

    def search_entities(self, query: str, label: str | None = None, limit: int = 30) -> list[dict]:
        rows = self._read('''MATCH (n) WHERE ($label IS NULL OR $label IN labels(n))
            AND any(s IN [n.id,n.name,n.name_zh,n.iata,n.icao] + coalesce(n.aliases,[])
                    WHERE toLower(s) CONTAINS $q)
            RETURN n{.*, label:labels(n)[0]} AS node ORDER BY n.name,n.id LIMIT $limit''',
            label=label, q=query.strip().lower(), limit=limit)
        return [r['node'] for r in rows]

    def get_entity_subgraph(self, entity_id: str, limit: int = 80) -> dict:
        rows = self._read('''MATCH (n {id:$id}) OPTIONAL MATCH (n)-[e]-(m)
            RETURN n{.*, label:labels(n)[0]} AS center, m{.*, label:labels(m)[0]} AS neighbor,
            e{.*, head_id:startNode(e).id, tail_id:endNode(e).id, rel_type:type(e)} AS edge
            ORDER BY type(e),m.id LIMIT $limit''', id=entity_id, limit=limit)
        center = rows[0]['center'] if rows else None
        nodes = {entity_id: center} if center else {}
        for row in rows:
            if row['neighbor']:
                nodes[row['neighbor']['id']] = row['neighbor']
        return {'center': center, 'nodes': list(nodes.values()), 'edges': [r['edge'] for r in rows if r['edge']]}

    def list_filter_options(self) -> dict:
        rows = self._read('''MATCH (n) WHERE labels(n)[0] IN $labels
            RETURN n{.*, label:labels(n)[0]} AS node ORDER BY n.iata,n.name,n.id''',
            labels=['Airport', 'Alliance', 'Airline', 'Aircraft'])
        groups = defaultdict(list)
        for row in rows:
            groups[row['node']['label']].append(row['node'])
        return {'airports': groups['Airport'], 'alliances': groups['Alliance'], 'airlines': groups['Airline'],
                'body_types': sorted({p['body_type'] for p in groups['Aircraft']
                                      if p.get('body_type') in ('wide', 'narrow', 'regional')})}

    def query_routes(self, origin_ids: list[str], dest_ids: list[str], alliance_id: str | None = None,
                     body_type: str | None = None, max_transfers: int = 1, airline_id: str | None = None,
                     limit: int = 25) -> RouteQueryResult:
        if max_transfers not in (0, 1) or limit < 1 or body_type not in (None, 'wide', 'narrow', 'regional'):
            raise ValueError('Unsupported transfer, body type or result limit')
        verified, excluded = [], []
        for row in self._read(_ROUTES, origins=origin_ids, destinations=dest_ids):
            legs = row['segments']
            transfers = len(legs) - 1
            description = ' → '.join(r['route']['id'] for r in legs)
            try:
                if not 0 <= transfers <= max_transfers:
                    raise _Rejected('transfer_limit', '中转次数超限')
                segments = []
                for leg in legs:
                    segments.append(_segment(leg, airline_id, alliance_id, body_type))
                first, last = segments[0], segments[-1]
                if (legs[0]['departures'][0][0]['id'] not in origin_ids
                        or legs[-1]['arrivals'][0][0]['id'] not in dest_ids
                        or first.origin_iata == last.dest_iata):
                    raise _Rejected('direction_violation', '起终点不符或相同')
                if transfers and (first.dest_iata != last.origin_iata or
                                  legs[0]['arrivals'][0][0]['id'] != legs[1]['departures'][0][0]['id']):
                    raise _Rejected('continuity_violation', '中转机场不连续')
                verified.append(ItineraryResult(transfers=transfers, segments=segments,
                    via_airport_iata=first.dest_iata if transfers else None,
                    via_airport_name=first.dest_name if transfers else None))
            except _Rejected as exc:
                code, detail = exc.args
                excluded.append(ExcludedCandidate(description=description, reason_code=code, reason_detail=detail))
        verified.sort(key=lambda i: (i.transfers, [(s.airline_id, s.route_id) for s in i.segments]))
        excluded.sort(key=lambda x: x.description)
        notes = [f'OpenFlights 2014-06：核验通过 {len(verified)} 条，展示前 {limit} 条；不验证实时衔接时刻。']
        verified = verified[:limit]
        evidence = _number(e for i in verified for s in i.segments for e in s.evidences)
        return RouteQueryResult(verified=verified, excluded=excluded, evidences=evidence, notes=notes)

    def query_airbus_boeing_widebody_engines(self, country: str = 'China') -> dict:
        # One deterministic witness route per operator/model, not every route in its network.
        rows = self._read('''
            MATCH path=(a:Airline)-[:OPERATES]->(:Route)-[:USES_AIRCRAFT]->(p:Aircraft)
                       -[:MANUFACTURED_BY]->(m:Manufacturer)
            WHERE (a.country=$country OR ($country='China' AND any(s IN $regions WHERE a.country CONTAINS s)))
              AND p.body_type=$body AND m.id IN $makers
              AND all(x IN relationships(path) WHERE x.source <> '' AND x.evidence <> '')
            WITH a,p,m,path ORDER BY nodes(path)[1].id
            WITH a,p,m,head(collect(relationships(path))) AS witness
            OPTIONAL MATCH (p)-[eng:POWERED_BY]->(engine:Engine)
            WHERE eng.source <> '' AND eng.evidence <> ''
            RETURN a.id AS airline_id, p.id AS plane_id, m.id AS maker,
                   [e IN witness | ''' + _EDGE + '''] AS edges,
                   [e IN [eng] WHERE e IS NOT NULL | ''' + _EDGE + '''] AS engines
            ORDER BY airline_id,maker,plane_id,engine.id''', country=country,
            regions=['China', 'Hong Kong', 'Taiwan'], body='wide', makers=['manufacturer:airbus', 'manufacturer:boeing'])
        groups = defaultdict(list)
        for row in rows:
            groups[row['airline_id']].append(row)
        results, evidence = [], []
        for uid, group in groups.items():
            if len({row['maker'] for row in group}) != 2:
                continue
            models, engines = defaultdict(dict), defaultdict(dict)
            for row in group:
                maker = row['maker'].split(':')[1]
                edges = [_decode(e) for e in row['edges']]
                evidence.extend(edges)
                models[maker][row['plane_id']] = edges[1].tail_name
                for raw in row['engines']:
                    engine = _decode(raw)
                    evidence.append(engine)
                    engines[maker][engine.tail_id] = engine.tail_name
            shared = engines['airbus'].keys() & engines['boeing'].keys()
            result = {'airline_id': uid, 'airline_name': edges[0].head_name,
                      'engine_intersection': sorted(engines['airbus'][i] for i in shared)}
            for maker in ('airbus', 'boeing'):
                result[maker + '_models'] = sorted(models[maker].values())
                result[maker + '_engines'] = sorted(engines[maker].values())
            results.append(result)
        return {'country': country, 'airlines': results, 'evidences': _number(evidence), 'limitation_note': ENGINE_NOTE}

    def query_entity_evidence(self, entity_ids: list[str], limit: int = 60) -> list[EvidenceTriple]:
        rows = self._read('''
            MATCH (n) WHERE n.id IN $ids
            CALL (n) {
                MATCH (n)-[e]-() RETURN e, 0 AS distance
                UNION ALL
                MATCH (n)-[:MEMBER_OF|HUB_AT|MANUFACTURED_BY|POWERED_BY|OPERATES|USES_AIRCRAFT|LOCATED_IN]-(m)
                    -[e:MEMBER_OF|HUB_AT|MANUFACTURED_BY|POWERED_BY|USES_AIRCRAFT]-()
                RETURN e, 1 AS distance
            }
            WITH e,min(distance) AS depth
            WHERE e.source <> '' AND e.evidence <> ''
            RETURN ''' + _EDGE + ''' AS edge ORDER BY
                CASE WHEN depth=0 AND type(e) IN $context THEN 0
                     WHEN depth=1 AND type(e) IN $context THEN 1 ELSE 2 END,
                depth,type(e),startNode(e).id,endNode(e).id
            LIMIT $limit''', ids=entity_ids, limit=limit,
            context=['MEMBER_OF', 'HUB_AT', 'MANUFACTURED_BY', 'POWERED_BY', 'LOCATED_IN'])
        return _number(_decode(r['edge']) for r in rows)

    def aggregate_evidence(self, counts: list[dict], evidence: list[EvidenceTriple]) -> list[EvidenceTriple]:
        """Anchor full-graph counts to a real incident edge even outside the sample limit."""
        rows = self._read('''UNWIND $ids AS uid MATCH (n {id:uid})
            CALL (n) {
                MATCH (n)-[e:MEMBER_OF|HUB_AT|ARRIVES_AT|DEPARTS_FROM]-()
                WHERE e.source <> '' AND e.evidence <> ''
                RETURN e ORDER BY type(e), startNode(e).id, endNode(e).id LIMIT 1
            }
            RETURN uid, ''' + _EDGE + ''' AS edge ORDER BY uid''', ids=[c['id'] for c in counts])
        anchors = {row['uid']: _decode(row['edge']) for row in rows}
        numbered = _number([*anchors.values(), *evidence])
        for count in counts:
            if count['id'] in anchors:
                count['citation'] = anchors[count['id']].eid
                anchor = numbered[int(count['citation'][2:-1]) - 1]
                anchor.properties.setdefault('aggregate_counts', []).append(dict(count))
        return numbered

    def aggregate_counts(self, entity_ids: list[str]) -> list[dict]:
        return self._read('''
            MATCH (g:Alliance) WHERE g.id IN $ids OR size($ids)=0
            OPTIONAL MATCH (g)<-[:MEMBER_OF]-(a:Airline)
            OPTIONAL MATCH (a)-[:HUB_AT]->(h:Airport)
            RETURN g.id AS id, count(DISTINCT a) AS members, count(DISTINCT h) AS hubs, null AS route_degree, null AS hub_airlines
            UNION ALL
            MATCH (h:Airport) WHERE h.id IN $ids OR size($ids)=0
            OPTIONAL MATCH (h)<-[r:ARRIVES_AT|DEPARTS_FROM]-(:Route)
            WITH h,count(r) AS degree ORDER BY degree DESC,h.id LIMIT $top
            OPTIONAL MATCH (h)<-[:HUB_AT]-(a:Airline)
            RETURN h.id AS id, null AS members, null AS hubs, degree AS route_degree, count(DISTINCT a) AS hub_airlines
            ORDER BY route_degree DESC,id
            UNION ALL
            MATCH (a:Airline) WHERE a.id IN $ids
            OPTIONAL MATCH (a)-[:HUB_AT]->(h:Airport)
            RETURN a.id AS id, null AS members, count(DISTINCT h) AS hubs, null AS route_degree, null AS hub_airlines
        ''', ids=entity_ids, top=max(10, len(entity_ids)))
