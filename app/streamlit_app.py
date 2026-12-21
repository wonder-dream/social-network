"""启动：streamlit run app/streamlit_app.py"""
from html import escape

import streamlit as st
import streamlit.components.v1 as components
from neo4j.exceptions import DriverError, Neo4jError
from openai import OpenAIError
from pyvis.network import Network

from aviation_kg.config import MANDATORY_DISCLAIMER, Settings
from aviation_kg.graph.neo4j_store import Neo4jStore
from aviation_kg.rag.parser import EntityNormalizer
from aviation_kg.rag.qa_engine import AviationQAEngine
from aviation_kg.rag.retriever import AviationGraphRetriever

st.set_page_config(page_title="全球民航知识图谱与 GraphRAG 智能问答系统", layout="wide")
LABELS = {
    'Airport': ('机场', '#38bdf8'), 'City': ('城市', '#34d399'),
    'Airline': ('航司', '#fb923c'), 'Alliance': ('联盟', '#c084fc'),
    'Aircraft': ('机型', '#facc15'), 'Manufacturer': ('制造商', '#f472b6'),
    'Engine': ('发动机', '#2dd4bf'), 'Route': ('航线', '#a5b4fc'),
}
EXAMPLES = [
    '上海到法兰克福有哪些星空联盟宽体机直飞或一次中转方案？',
    '哪些国内航司同时运营空客和波音宽体机，它们对应机型的可选发动机有哪些交集？',
    '波音787有哪些可选发动机，属于宽体机还是窄体机？',
    '中国国际航空属于哪个航空联盟，主要枢纽机场有哪些？',
    '乌鲁木齐到纽约有哪些寰宇一家直飞航班？',
]


@st.cache_resource
def database():
    return Neo4jStore()


@st.cache_resource
def engine():
    return AviationQAEngine(database())


def name(node):
    return node.get('name_zh') or node.get('name') or node['id']


def evidence_table(edges):
    if not edges:
        st.info('没有可展示的关系证据。')
        return
    st.dataframe([{'编号': e.eid, '头实体': e.head_name, '关系': e.rel_type,
                   '尾实体': e.tail_name, '来源 (source)': e.source, '证据 (evidence)': e.evidence}
                  for e in edges], hide_index=True, use_container_width=True)


def explore(graph):
    left, right = st.columns([3, 1])
    text = left.text_input('名称、中文别名或 IATA / ICAO 代码', 'PVG',
                           help='试试：中国国际航空、波音787、GEnx、星空联盟')
    label = right.selectbox('实体类别', [None, *LABELS],
                            format_func=lambda k: LABELS[k][0] if k else '不限')
    hits = graph.search_entities(text, label)
    if not hits:
        st.info('未检索到实体，请尝试其他关键词。')
        return
    selected = st.selectbox('匹配实体 · 最多 30 项', hits,
                            format_func=lambda n: f"{name(n)} · {n['id']}")
    sub = graph.get_entity_subgraph(selected['id'])
    nodes = {n['id']: n for n in sub['nodes']}
    card, view = st.columns([1, 2])
    with card.container(border=True):
        st.subheader(name(selected))
        st.caption('实体属性')
        st.json(selected, expanded=1)
    net = Network(height='450px', width='100%', directed=True, bgcolor='#101c32',
                  font_color='#f1f5f9', cdn_resources='in_line')
    for uid, node in nodes.items():
        kind = node['label']
        source = '、'.join(node.get('sources') or []) or node.get('source') or '未标注'
        title = escape(f'id: {uid}\nlabel: {kind}\nsource: {source}')
        net.add_node(uid, label=name(node), title=title, color=LABELS[kind][1],
                     size=28 if uid == selected['id'] else 14)
    rows = []
    for edge in sub['edges']:
        h, t = edge['head_id'], edge['tail_id']
        net.add_edge(h, t, title=edge['rel_type'], color='#7186a4')
        rows.append({'头实体': name(nodes[h]), '关系': edge['rel_type'], '尾实体': name(nodes[t]),
                     '来源 (source)': edge.get('source'), '证据 (evidence)': edge.get('evidence')})
    with view:
        st.markdown('　'.join(f'<span style="color:{color}">●</span> {cn}'
                             for cn, color in LABELS.values()), unsafe_allow_html=True)
        components.html(net.generate_html(notebook=False), height=475)
        st.caption('拖动节点 · 滚轮缩放 · 悬停查看标识和来源　|　一跳邻域，最多 80 条关系')
    st.markdown('**有向关系与原始证据**')
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True)
    else:
        st.info('当前实体没有邻接关系。')


def planner(graph):
    st.info('OpenFlights 2014-06 历史快照 · 逐段核验零经停、航司、联盟与机型，不核验实际衔接时间。')
    normalizer = EntityNormalizer(graph.store)
    places, carriers = {}, {None: '不限'}
    for uid, n in sorted(normalizer.nodes.items()):
        if n['label'] == 'City' and normalizer.airports.get(uid):
            places[uid] = f"城市 · {name(n)} / {n['name']} · {n.get('country', '')}"
        elif n['label'] == 'Airport':
            places[uid] = f"{n.get('iata')} · {name(n)} · {n.get('city', '')}"
        elif n['label'] == 'Airline':
            carriers[uid] = f"{n.get('iata')} · {name(n)}"
    if not places:
        st.warning('请先导入机场和航线数据。')
        return

    def airports(uid):
        return sorted(normalizer.airports.get(uid) or [uid])

    def location(col, title, code):
        keys = list(places)
        default = keys.index(code) if code in places else 0
        return col.selectbox(title, keys, default, format_func=places.get)

    with st.form('plan'):
        a, b, c = st.columns(3)
        origin = location(a, '出发机场 / 城市', 'airport:PVG')
        dest = location(b, '到达机场 / 城市', 'airport:FRA')
        airline = c.selectbox('指定航司（每一段）', list(carriers), format_func=carriers.get)
        alliances = {None: '不限', 'alliance:star_alliance': '星空联盟',
                     'alliance:skyteam': '天合联盟', 'alliance:oneworld': '寰宇一家'}
        bodies = {None: '不限', 'wide': '宽体机 (wide)', 'narrow': '窄体机 (narrow)', 'regional': '支线 (regional)'}
        group = a.selectbox('航空联盟', list(alliances), format_func=alliances.get)
        body = b.selectbox('机身类型', list(bodies), format_func=bodies.get)
        count = c.selectbox('中转上限', [0, 1], index=1,
                            format_func=lambda i: ['仅直飞 (0次中转)', '最多1次中转'][i])
        if st.form_submit_button('检索并核验行程', type='primary'):
            st.session_state.plan_result = graph.query_routes(airports(origin), airports(dest),
                alliance_id=group, body_type=body, max_transfers=count, airline_id=airline)
    result = st.session_state.get('plan_result')
    if result is None:
        return
    st.caption('上次检索 · ' + ' '.join(result.notes))
    if not result.verified:
        st.warning('当前快照没有可核验的匹配行程。')
    for i, trip in enumerate(result.verified, 1):
        with st.container(border=True):
            badge = (f':blue[一次中转] · 经由 {trip.via_airport_name} ({trip.via_airport_iata}) 中转'
                     if trip.transfers else ':green[直飞]')
            st.markdown(f'**方案 {i}**　{badge}')
            for s in trip.segments:
                models = '、'.join(name(p) for p in s.matched_aircraft) or '缺少机型证据'
                st.markdown(f"**{s.origin_iata} → {s.dest_iata}**　{s.airline_name} ({s.airline_iata}) · "
                            f"{'、'.join(s.alliance_names) or '联盟未核实'}　|　匹配机型：{models}")
                with st.expander(f'{s.origin_iata} → {s.dest_iata} · 航段来源与证据'):
                    evidence_table(s.evidences)
    with st.expander(f'被排除候选及原因 (Excluded Candidates & Reasons) · {len(result.excluded)}',
                     expanded=not result.verified):
        if result.excluded:
            st.dataframe([{'候选路径': x.description, '原因代码': x.reason_code, '核验说明': x.reason_detail}
                          for x in result.excluded], hide_index=True, use_container_width=True)
        else:
            st.caption('无被排除的候选路径。')


def ask():
    st.caption('选择示例填入问题，点击提问后才会调用模型。')
    for example in EXAMPLES:
        if st.button(example):
            st.session_state.question = example
    question = st.text_input('你的民航问题', key='question').strip()
    compare = st.toggle('同时运行纯大模型基线对比 (Pure LLM Baseline)')
    if st.button('提交问题', type='primary', disabled=not question):
        if not Settings().llm_api_key:
            st.error('请先在 .env 中配置 LLM_API_KEY。')
            return
        with st.spinner('解析约束、核验证据并生成回答…'):
            qa = engine()
            result = qa.answer_graphrag(question)
            st.session_state.answers = result, None
            if compare:
                try:
                    st.session_state.answers = result, qa.answer_pure_llm(question)
                except OpenAIError:
                    st.warning('基线请求失败，已保留图谱回答。')
    if 'answers' not in st.session_state:
        return
    result, baseline = st.session_state.answers
    st.subheader(result.question)
    with st.expander('解析出的结构化约束 · parsed', expanded=True):
        st.json(result.parsed.model_dump(mode='json'))
    st.markdown('**编号证据链**')
    evidence_table(result.evidences)
    left, right = st.columns(2)
    check = result.citation_check
    with left:
        st.subheader('约束感知 GraphRAG 回答')
        if check.valid:
            st.success(f'CitationCheck · 编号与声明校验通过 · 引用 {len(check.cited_ids)} 条')
        else:
            st.error('CitationCheck · ' + ' '.join(check.notes + check.invalid_ids))
        st.markdown(result.answer)
    with right:
        st.subheader('纯大模型基线回答 (Pure LLM Baseline)')
        st.caption('无图谱检索、无证据编号 · 不作为已核验事实')
        if baseline is None:
            st.info('开启对比后重新提交即可查看基线。')
        else:
            st.markdown(baseline)
            if MANDATORY_DISCLAIMER not in baseline:
                st.caption(MANDATORY_DISCLAIMER)


def main():
    st.title('全球民航知识图谱与 GraphRAG 智能问答系统')
    with st.sidebar:
        st.header('图谱概览')
        st.markdown(f':blue[OpenFlights · 2014-06]　:green[{Settings().llm_model}]')
        graph = AviationGraphRetriever(database())
        stats = graph.store.get_graph_stats()
        a, b = st.columns(2)
        a.metric('实体', f"{stats['total_nodes']:,}")
        b.metric('三元组', f"{stats['total_rels']:,}")
        for title, key in [('实体类别', 'nodes_by_label'), ('关系类型', 'rels_by_type')]:
            with st.expander(title, expanded=True):
                st.dataframe([{title: k, '数量': v} for k, v in stats[key].items()], hide_index=True)
    search, routes, qa = st.tabs(['① 民航图谱检索与子图可视化', '② 多约束航线与中转规划器', '③ 证据可追溯智能问答'])
    with search:
        explore(graph)
    with routes:
        planner(graph)
        st.caption(MANDATORY_DISCLAIMER)
    with qa:
        ask()


try:
    main()
except (Neo4jError, DriverError):
    st.error('无法读取图谱，请检查 Neo4j 服务、访问权限和 .env 配置。')
except OpenAIError:
    st.error('模型请求失败，请检查模型配置与网络后重试。')
