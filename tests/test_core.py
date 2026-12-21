"""Offline contract tests plus a read-only local graph smoke test. No model requests."""
from collections import Counter
from unittest.mock import MagicMock

import pytest
from neo4j.exceptions import ServiceUnavailable
from pydantic import ValidationError
from rapidfuzz.fuzz import ratio

from aviation_kg.config import MANDATORY_DISCLAIMER
from aviation_kg.eval.benchmark import BENCHMARK_QUESTIONS, _factual, _path, build_ground_truth, score_answer
from aviation_kg.graph.neo4j_store import Neo4jStore, group_rows
from aviation_kg.rag.parser import EntityNormalizer, ParsedConstraints, QueryIntent, _mention_candidates
from aviation_kg.rag.qa_engine import AviationQAEngine, _check
from aviation_kg.rag.retriever import AviationGraphRetriever
from aviation_kg.schema.ontology import (
    NEO4J_CONSTRAINTS, RELATION_SCHEMA, EntityLabel, RelationRecord, RelationType,
    export_ontology_mermaid, make_aircraft_id, make_airline_id, make_airport_id, make_route_id,
)


def test_ontology_contract():
    labels = {'Airport', 'City', 'Airline', 'Alliance', 'Aircraft', 'Manufacturer', 'Engine', 'Route'}
    relations = {'OPERATES', 'DEPARTS_FROM', 'ARRIVES_AT', 'USES_AIRCRAFT', 'LOCATED_IN',
                 'MEMBER_OF', 'HUB_AT', 'MANUFACTURED_BY', 'POWERED_BY'}
    assert set(EntityLabel) == labels
    assert set(RELATION_SCHEMA) == set(RelationType) == relations
    assert len(NEO4J_CONSTRAINTS) == len(set(NEO4J_CONSTRAINTS)) == 8
    for label in labels:
        assert any(f'(n:{label}) REQUIRE n.id IS UNIQUE' in c for c in NEO4J_CONSTRAINTS)
    mermaid = export_ontology_mermaid()
    assert mermaid.startswith('flowchart LR') and mermaid.count('-->') == 9
    for rel, (head, tail) in RELATION_SCHEMA.items():
        assert f'{head.value} -->|{rel.value}| {tail.value}' in mermaid


MEMBER = dict(head_id='airline:CA', head_label='Airline', rel_type='MEMBER_OF',
              tail_id='alliance:star_alliance', tail_label='Alliance', source='wiki', evidence='CA 属于星盟')


@pytest.mark.parametrize('changes', [{'head_label': 'Airport'}, {'tail_label': 'Aircraft'},
                                    {'rel_type': 'INVALID'}, {'source': ''}, {'evidence': '  '}])
def test_invalid_relation(changes):
    with pytest.raises(ValidationError):
        RelationRecord(**(MEMBER | changes))


def test_relation_provenance_survives_deduplicated_import():
    rel = RelationRecord(**MEMBER, sources=['manual'], evidences=['成员表'])
    assert rel.sources == ['manual', 'wiki']
    assert rel.evidences == ['成员表', 'CA 属于星盟']
    edge = RelationRecord.model_validate(rel.model_dump()).model_dump(mode='json')
    nodes = [{'label': edge[k + '_label'], 'id': edge[k + '_id']} for k in ('head', 'tail')]
    _, batches = group_rows({'nodes': nodes, 'relations': [edge]})
    row, = batches[RelationType.MEMBER_OF]
    assert row['props']['sources'] == rel.sources
    assert row['props']['evidences'] == rel.evidences


def test_canonical_ids():
    assert make_aircraft_id(' b-788 ') == 'aircraft:B788' != make_aircraft_id('B789')
    assert make_aircraft_id('A359') != make_aircraft_id('A35K')
    assert make_airport_id(' pvg ') == 'airport:PVG'
    assert make_airline_id('ca') == 'airline:CA'
    assert make_route_id('ca', 'pvg', 'fra') == 'route:CA_PVG_FRA'


@pytest.fixture
def normalizer():
    nodes = [dict(id=make_aircraft_id(code), label='Aircraft', name=f'Boeing 787-{variant}',
                  name_zh=f'波音787-{variant}', icao=code, aliases=[f'Dreamliner {variant}'])
             for code, variant in [('B788', 8), ('B789', 9)]]
    nodes.append(dict(id='airline:CA', label='Airline', name='Air China', iata='CA',
                      name_zh='中国国际航空', aliases=['国航', 'Air China Limited']))
    store = MagicMock()
    session = store.driver.session.return_value.__enter__.return_value
    session.run.return_value.data.return_value = [{'node': n, 'city_id': None} for n in nodes]
    return EntityNormalizer(store)


@pytest.mark.parametrize('mention', ['CA', '国航', '中国国际航空', 'Air China', 'air china limited'])
def test_code_and_bilingual_alias(normalizer, mention):
    assert [n['id'] for n in normalizer.resolve_entity(mention, ['Airline'])] == ['airline:CA']


def test_parenthetical_codes(normalizer):
    assert _mention_candidates('北京（PEK）') == ['PEK', '北京', '北京（PEK）']
    assert _mention_candidates('787-8(B788)') == ['B788', '787-8', '787-8(B788)']
    assert normalizer.resolve_entity('中国国际航空（CA）') == [normalizer.nodes['airline:CA']]
    assert normalizer.resolve_entity('787-8（B788）') == [normalizer.nodes['aircraft:B788']]


def test_exact_airport_before_city_and_aircraft_code_fallbacks():
    nodes = [dict(id='airport:' + code, label='Airport', iata=code, city='Beijing')
             for code in ('PEK', 'PKX')]
    nodes.extend([dict(id='aircraft:788', label='Aircraft', iata='788'),
                  dict(id='aircraft:波音787_9', label='Aircraft', name='波音787-9'),
                  dict(id='aircraft:空中客车a350_900', label='Aircraft', name='空中客车A350-900')])
    store = MagicMock()
    session = store.driver.session.return_value.__enter__.return_value
    session.run.return_value.data.return_value = [{'node': n, 'city_id': None} for n in nodes]
    index = EntityNormalizer(store)
    assert index.resolve_location_to_airports('北京（PEK）') == ([nodes[0]], False)
    assert index.resolve_location_to_airports('北京(XXX)') == (nodes[:2], False)
    for code, node in zip(('B788', 'B789', 'A359'), nodes[2:]):
        assert index.resolve_entity(code, ['Aircraft'], exact_only=True) == [node]

    maker = dict(id='manufacturer:airbus', label='Manufacturer', name='Airbus')
    graph = MagicMock()
    graph.query_entity_evidence.return_value = [MagicMock(
        head_id=nodes[-1]['id'], rel_type='MANUFACTURED_BY', tail_id=maker['id'],
        tail_name=maker['name'], properties={'tail': maker})]
    fact, = _factual(dict(subject='A359', field='MANUFACTURED_BY'), graph, index)
    assert fact['entity'] == maker['id']


def test_candidate_threshold(normalizer):
    assert ratio('airchinaa', 'airchina') >= 85 > ratio('airchxxx', 'airchina')
    assert normalizer.resolve_entity('Air Chinaa')[0]['id'] == 'airline:CA'
    assert not normalizer.resolve_entity('Air Chxxx')


def test_variants_and_code_conflict(normalizer):
    assert ratio('Boeing 787-8', 'Boeing 787-9') > 85
    for mention, code in [('Boeing 787-8', 'B788'), ('Boeing 787-9', 'B789'), ('波音787-8', 'B788')]:
        node, = normalizer.resolve_entity(mention, ['Aircraft'])
        assert node['id'] == make_aircraft_id(code)
        assert normalizer.resolve_entity(code.lower()) == [node]
    assert not normalizer.resolve_entity('B787', ['Aircraft'])


def leg(start='PVG', end='FRA', group='star_alliance', body='wide', stops=0):
    props = {'source': 'fixture', 'evidence': 'verified'}
    def airport(code):
        return {'id': make_airport_id(code), 'label': 'Airport', 'iata': code}
    return {
        'route': dict(id=make_route_id('CA', start, end), label='Route', stops=stops,
                      has_nonstop=True, origin_iata=start, dest_iata=end),
        'departures': [(airport(start), props)], 'arrivals': [(airport(end), props)],
        'operators': [{'airline': dict(id='airline:CA', label='Airline', iata='CA', name='中国国际航空'),
                       'props': props, 'members': [(dict(id='alliance:' + group, label='Alliance'), props)]}],
        'planes': [(dict(id='aircraft:B788', label='Aircraft', icao='B788', body_type=body), props)],
    }


def query(*legs, transfers=1):
    graph = AviationGraphRetriever(MagicMock())
    graph._read = MagicMock(return_value=[{'segments': legs}])
    return graph.query_routes(['airport:PVG'], ['airport:FRA'], alliance_id='alliance:star_alliance',
                              body_type='wide', max_transfers=transfers)


@pytest.mark.parametrize('legs,limit,reason', [
    ([leg(stops=1)], 0, 'nonstop_violation'),
    ([leg(body='unknown')], 1, 'missing_body_type_evidence'),
    ([leg(body='narrow')], 1, 'body_type_mismatch'),
    ([leg(end='PEK'), leg('PEK')], 0, 'transfer_limit'),
    ([leg(end='PEK'), leg('CAN')], 1, 'continuity_violation'),
    ([leg(end='PEK', group='skyteam'), leg('PEK')], 1, 'alliance_mismatch'),
    ([leg(end='PEK'), leg('PEK', group='oneworld')], 1, 'alliance_mismatch'),
    ([leg(end='PEK'), leg('PEK', body='unknown')], 1, 'missing_body_type_evidence'),
])
def test_rejections(legs, limit, reason):
    result = query(*legs, transfers=limit)
    assert not result.verified and not result.evidences
    assert [e.reason_code for e in result.excluded] == [reason]


@pytest.mark.parametrize('legs,hub', [([leg()], None), ([leg(end='PEK'), leg('PEK')], 'PEK')])
def test_valid_path(legs, hub):
    result = query(*legs)
    trip, = result.verified
    assert trip.transfers == len(trip.segments) - 1
    assert trip.via_airport_iata == hub
    assert all(s.matched_aircraft[0]['body_type'] == 'wide' for s in trip.segments)
    assert [e.eid for e in result.evidences] == [f'[E{i+1}]' for i in range(len(result.evidences))]


def test_citations():
    evidence = query(leg()).evidences
    assert _check('[E1]' + MANDATORY_DISCLAIMER, evidence).valid
    bad = _check('[E1][E99]' + MANDATORY_DISCLAIMER, evidence)
    assert not bad.valid and bad.invalid_ids == ['[E99]']
    assert not _check('[E1]', evidence).valid
    assert not _check(MANDATORY_DISCLAIMER, evidence).valid


def test_disclaimer_added_without_llm(monkeypatch):
    parsed = ParsedConstraints(intent=QueryIntent.CLARIFICATION, clarification_question='请补充机场。')
    monkeypatch.setattr('aviation_kg.rag.qa_engine.parse_user_question', lambda *args: parsed)
    client = MagicMock()
    result = AviationQAEngine(MagicMock(), client=client).answer_graphrag('哪里？')
    assert result.answer.endswith(MANDATORY_DISCLAIMER) and result.citation_check.has_disclaimer
    client.chat.completions.create.assert_not_called()


def test_benchmark_contract():
    assert len({q['question'] for q in BENCHMARK_QUESTIONS}) == 40
    assert Counter(q['category'] for q in BENCHMARK_QUESTIONS) == dict(
        factual=10, direct_route=8, transfer_route=8, combined_constraint=8, no_solution=6)
    item = dict(category='no_solution', expected_solution_exists=False, requires_evidence=False)
    assert score_answer(item, '没有可核实的匹配证据。')['compliant']
    assert not score_answer(item, '没有直达，但可乘坐 CA123 前往。')['accurate']
    assert not score_answer(item, MANDATORY_DISCLAIMER)['accurate']


@pytest.mark.parametrize('answer, expected', [
    ('空客 A320 是窄体机，不是宽体机', True),
    ('空客 A320 是窄体机（narrow-body），不是宽体机', True),
    ('窄体机，非宽体机', True), ('窄体机而非宽体机', True),
    ('不是窄体机', False), ('不是宽体机', False), ('窄体机，也是宽体机', False),
])
def test_factual_body_negation(answer, expected):
    fact = dict(value='窄体', aliases=['窄体', 'narrow'], supports=[])
    item = dict(category='factual', field='body_type', expected_solution_exists=True,
                requires_evidence=True, reference_answer=[fact])
    score = score_answer(item, answer)
    assert score['accurate'] is expected
    assert not score['traceable']


def test_empty_snapshot_cannot_be_scored():
    empty = MagicMock()
    empty.driver.session.return_value.__enter__.return_value.run.return_value.data.return_value = []
    with pytest.raises(RuntimeError, match='未检测到民航实体'):
        build_ground_truth(empty)


def test_route_requires_complete_cited_witness():
    result = query(leg())
    item = dict(category='combined_constraint', origin='PVG', destination='FRA',
                alliance_id='alliance:star_alliance', body_type='wide',
                expected_solution_exists=True, requires_evidence=True)
    item['reference_answer'] = [_path(result.verified[0], item)]
    text = 'PVG → FRA 中国国际航空 B788'
    assert score_answer(item, text)['accurate']
    assert not score_answer(item, 'PVG → PEK → FRA 中国国际航空 B788')['compliant']
    assert not score_answer(item, text.replace('B788', 'A320'))['accurate']
    for citations, expected in [('[E1]', False), (''.join(e.eid for e in result.evidences), True)]:
        answer = text + citations + MANDATORY_DISCLAIMER
        qa = MagicMock(evidences=result.evidences, citation_check=_check(answer, result.evidences))
        assert score_answer(item, answer, qa)['traceable'] is expected


def test_local_neo4j_read_only():
    with Neo4jStore() as store:
        try:
            store.driver.verify_connectivity()
        except ServiceUnavailable:
            pytest.skip('本地 Neo4j 不可达')
        graph = AviationGraphRetriever(store)
        with store.driver.session() as session:
            count = session.run('MATCH (n) RETURN count(n) AS n').single()['n']
        assert len(graph.search_entities('', limit=1)) == min(count, 1)
        result = graph.query_routes(['airport:PVG'], ['airport:FRA'], max_transfers=0)
        for trip in result.verified:
            segment, = trip.segments
            assert segment.stops == trip.transfers == 0
            assert (segment.origin_iata, segment.dest_iata) == ('PVG', 'FRA')
