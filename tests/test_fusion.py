"""Focused tests for alignment, relation provenance and pair evaluation."""

import json

import pytest

from aviation_kg.pipeline.fusion import OF, WIKI, Alignment, evaluate_fusion_pairs, fuse_edges


def align(label, first, second, *, base_codes=None, wiki_codes=None, wiki_label=None):
    graph = Alignment()
    graph.add(dict(id='base', label=label, name=first, **(base_codes or {})), OF)
    graph.add(dict(id='new', label=wiki_label or label, name=second, **(wiki_codes or {})), WIKI)
    return graph


def check_pair(graph, stage, decision):
    pair, = graph.candidate_pairs
    merged = decision == 'merged'
    assert (pair['stage'], pair['decision']) == (stage, decision)
    assert pair['predicted_merge'] == int(merged)
    assert graph.ids[WIKI, 'new'] == ('base' if merged else 'new')
    assert set(graph.nodes) == ({'base'} if merged else {'base', 'new'})
    return pair


@pytest.mark.parametrize('field,code', [('iata', 'PEK'), ('icao', 'ZBAA')])
def test_exact_code_requires_same_label(field, code):
    codes = dict(base_codes={field: code}, wiki_codes={field: f' {code.lower()} '})
    graph = align('Airport', 'Capital', '北京', **codes)
    assert check_pair(graph, 'code', 'merged')['score'] == 100

    other = align('Airport', 'Capital', '北京', wiki_label='Aircraft', **codes)
    assert other.candidate_pairs == []
    assert other.ids[WIKI, 'new'] == 'new'
    assert len(other.nodes) == 2


def test_same_token_in_different_code_systems_is_not_a_match():
    graph = align('Aircraft', 'Alpha', 'Zulu', base_codes={'iata': 'ABC'}, wiki_codes={'icao': 'ABC'})
    assert graph.candidate_pairs == []
    assert len(graph.nodes) == 2


@pytest.mark.parametrize('label,english,chinese', [
    ('Airline', 'Air China', '中国国际航空'),
    ('Alliance', 'Star Alliance', '星空联盟'),
    ('Alliance', 'ＳＴＡＲ-Alliance', '星空聯盟'),
])
def test_bilingual_aliases(label, english, chinese):
    graph = align(label, english, chinese)
    check_pair(graph, 'alias', 'merged')
    assert chinese in graph.nodes['base']['aliases']
    assert graph.nodes['base']['sources'] == [OF, WIKI]


@pytest.mark.parametrize('english,chinese,aliases', [
    ('Boeing', '波音', ['波音公司', '波音民用飞机集团']),
    ('Airbus', '空中客车', ['空中客车集团', '空中巴士']),
])
def test_wiki_manufacturer_and_endpoint_stubs_share_canonical_id(english, chinese, aliases):
    graph = Alignment()
    target = 'manufacturer:' + english.lower()
    graph.add(dict(id='raw', label='Manufacturer', name=aliases[0]), WIKI)
    for name in [chinese, *aliases, english]:
        assert graph.add(dict(label='Manufacturer', name=name), WIKI) == target
    assert graph.ids[WIKI, 'raw'] == target
    assert set(graph.nodes) == {target}
    assert graph.nodes[target]['name'] == english
    assert graph.nodes[target]['name_zh'] == chinese


@pytest.mark.parametrize('first,second', [
    ('遄达700', '遄达800'), ('瑞达1000', '瑞达XWB'), ('Trent', '遄达1000'),
    ('Trent 700', 'Trent 7000'), ('LEAP-1A', 'LEAP-1B'), ('GE90', 'GEnx'),
    ('CF6', 'CFM56'), ('普惠1000G', 'PW4000'), ('JT8D', 'JT9D'),
    ('RB211-524', 'RB211-535'),
])
def test_distinct_engine_variants_stay_separate(first, second):
    check_pair(align('Engine', first, second), 'variant', 'rejected_variant')


@pytest.mark.parametrize('label,first,second', [
    ('Airline', '韓亞航空', 'Asiana Airlines'), ('Airline', '全日本空輸', '全日空'),
    ('Airport', '首都机场', '北京首都國際機場'),
    ('Engine', '特伦特900發動機', 'Rolls-Royce Trent 900'),
    ('Engine', '瑞达800引擎', '遄达800'), ('Engine', '通用电气90', 'GE90'),
])
def test_wiki_only_alias_reuses_node(label, first, second):
    graph = Alignment()
    target = graph.add(dict(label=label, name=first), WIKI)
    assert graph.add(dict(label=label, name=second), WIKI) == target
    assert len(graph.nodes) == 1


def test_wiki_stub_prefers_canonical_name_over_incidental_alias():
    graph = Alignment()
    graph.add(dict(id='first', label='Airline', name='Asiana Airlines', iata='OZ'), WIKI)
    graph.add(dict(id='other', label='Airline', name='Other', aliases=['韩亚航空'], iata='XX'), WIKI)
    assert graph.add(dict(label='Airline', name='Asiana Airlines'), WIKI) == 'first'
    assert len(graph.nodes) == 2


@pytest.mark.parametrize('suffix,score,decision', [
    ('xy', 90, 'merged'),
    ('xyz', 85, 'merged'),
    ('wxyz', 80, 'below_threshold'),
])
def test_rapidfuzz_merge_boundary(suffix, score, decision):
    # Equal-length strings sharing exactly 18, 17 or 16 of 20 characters.
    name = 'abcdefghijklmnopqrst'
    graph = align('Airline', name, name[:-len(suffix)] + suffix)
    assert check_pair(graph, 'rapidfuzz', decision)['score'] == score


@pytest.mark.parametrize('first,second', [
    ('Boeing 787-8', 'Boeing 787-9'),
    ('Airbus A350-900', 'Airbus A350-1000'),
])
def test_distinct_aircraft_variants_stay_separate(first, second):
    check_pair(align('Aircraft', first, second), 'variant', 'rejected_variant')


@pytest.mark.parametrize('base,wiki,stage', [
    ({'iata': 'AA'}, {'iata': 'AB'}, 'rapidfuzz'),
    ({'icao': 'AAA'}, {'icao': 'AAB'}, 'rapidfuzz'),
    ({'iata': 'AA', 'icao': 'AAA'}, {'iata': 'AA', 'icao': 'AAB'}, 'code'),
    ({'iata': 'AA', 'icao': 'AAA'}, {'iata': 'AB', 'icao': 'AAA'}, 'code'),
])
def test_code_conflict_overrides_strong_match(base, wiki, stage):
    graph = align('Airline', 'Northern Airlines', 'Northern Airline', base_codes=base, wiki_codes=wiki)
    assert check_pair(graph, stage, 'code_conflict')['score'] >= 85


def test_duplicate_triples_keep_all_provenance_after_endpoint_alignment():
    base_nodes = [dict(id='ca', label='Airline', name='Air China'),
                  dict(id='star', label='Alliance', name='Star Alliance')]
    wiki_nodes = [dict(id='w1', label='Airline', name='中国国际航空'),
                  dict(id='w2', label='Alliance', name='星空联盟')]
    base_edge = dict(head_id='ca', rel_type='MEMBER_OF', tail_id='star',
                     source='snapshot', evidence='membership row')
    wiki_edge = dict(head_id='w1', rel_type='MEMBER_OF', tail_id='w2',
                     source='airline page | alliance page', sources=['airline page', 'alliance page'],
                     evidence='member list', evidences=['joined in 2007'])
    inputs = {OF: (base_nodes, [base_edge]), WIKI: (wiki_nodes, [wiki_edge, wiki_edge.copy()])}
    graph = Alignment()
    for origin, (nodes, _) in inputs.items():
        for node in nodes:
            graph.add(node, origin)

    edges, duplicates, inherited = fuse_edges(graph, inputs)
    assert (duplicates, inherited) == (2, 0)
    edge, = edges
    assert (edge['head_id'], edge['rel_type'], edge['tail_id']) == ('ca', 'MEMBER_OF', 'star')
    assert edge['sources'] == ['snapshot', 'airline page', 'alliance page']
    assert edge['evidences'] == ['membership row', 'joined in 2007', 'member list']
    assert edge['source'] == ' | '.join(edge['sources'])
    assert edge['evidence'] == ' | '.join(edge['evidences'])


def evaluate(tmp_path, rows):
    pairs = tmp_path / 'pairs.csv'
    pairs.write_text('label,predicted_merge,gold_merge\n' + rows, encoding='utf-8')
    output = tmp_path / 'report.json'
    report = evaluate_fusion_pairs(pairs, output)
    assert json.loads(output.read_text(encoding='utf-8')) == report
    return report


def test_exact_overall_and_per_label_metrics(tmp_path):
    report = evaluate(tmp_path, 'Airline,1,1\nAirline,1,0\nAirline,0,0\n'
                                'Airport,1,1\nAirport,0,1\nAirport,0,1\n')
    assert report['overall'] == dict(TP=2, FP=1, FN=2, TN=1, Precision=2/3, Recall=1/2, F1=4/7)
    assert report['by_label'] == {
        'Airline': dict(TP=1, FP=1, FN=0, TN=1, Precision=1/2, Recall=1, F1=2/3),
        'Airport': dict(TP=1, FP=0, FN=2, TN=0, Precision=1, Recall=1/3, F1=1/2),
    }


@pytest.mark.parametrize('row,expected', [
    ('0,0', ('N/A', 'N/A', 'N/A')),
    ('0,1', ('N/A', 0, 0)),
    ('1,0', (0, 'N/A', 0)),
])
def test_only_undefined_metrics_are_na(tmp_path, row, expected):
    report = evaluate(tmp_path, f'Airport,{row}\n')
    for metrics in (report['overall'], report['by_label']['Airport']):
        assert (metrics['Precision'], metrics['Recall'], metrics['F1']) == expected
