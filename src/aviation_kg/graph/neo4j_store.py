"""Batch MERGE a fused aviation graph and verify its database counts."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from neo4j import GraphDatabase

from aviation_kg.config import EVAL_DIR, PROCESSED_DIR, Settings
from aviation_kg.schema.ontology import (
    NEO4J_CONSTRAINTS, RELATION_SCHEMA, EntityLabel, RelationType,
)

DEFAULT_GRAPH = PROCESSED_DIR / 'fused_graph.json'
SAMPLES = {
    'top_hub_airports': '''
        MATCH (a:Airport)<-[r:DEPARTS_FROM|ARRIVES_AT]-(:Route)
        RETURN a.id AS id, a.name AS name, count(r) AS route_degree
        ORDER BY route_degree DESC, id LIMIT 10''',
    'alliance_member_counts': '''
        MATCH (a:Alliance) OPTIONAL MATCH (a)<-[:MEMBER_OF]-(m:Airline)
        RETURN a.id AS id, a.name AS name, count(DISTINCT m) AS members
        ORDER BY members DESC, id''',
    'aircraft_body_types': '''
        MATCH (a:Aircraft) RETURN coalesce(a.body_type, 'unknown') AS body_type,
        count(*) AS aircraft ORDER BY aircraft DESC, body_type''',
}


def group_rows(data):
    """Validate all tokens and references before issuing any data writes."""
    nodes, rels = defaultdict(list), defaultdict(list)
    ids = set()
    for node in data['nodes']:
        label = EntityLabel(node['label'])
        key = label, node['id']
        if not node['id'] or key in ids:
            raise ValueError(f'Empty or duplicate node key: {key}')
        ids.add(key)
        props = {k: v for k, v in node.items() if k not in ('id', 'label') and v is not None}
        nodes[label].append({'id': node['id'], 'props': props})
    for edge in data['relations']:
        rel = RelationType(edge['rel_type'])
        head, tail = RELATION_SCHEMA[rel]
        if (edge['head_label'], edge['tail_label']) != (head.value, tail.value):
            raise ValueError(f'Invalid endpoint labels for {rel.value}')
        h, t = edge['head_id'], edge['tail_id']
        if (head, h) not in ids or (tail, t) not in ids:
            raise ValueError(f'Missing endpoint for {h} -{rel.value}-> {t}')
        props = dict(edge.get('properties', {}))
        for field in ('source', 'evidence'):
            props[field] = edge[field]
            props[field + 's'] = edge.get(field + 's') or [edge[field]]
        rels[rel].append({'head_id': h, 'tail_id': t, 'props': props})
    return nodes, rels


class Neo4jStore:
    def __init__(self, uri=None, user=None, password=None):
        settings = Settings()
        uri = uri or settings.neo4j_uri
        user = user or settings.neo4j_user
        password = settings.neo4j_password if password is None else password
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self):
        self.driver.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def apply_constraints(self):
        with self.driver.session() as session:
            for statement in NEO4J_CONSTRAINTS:
                session.run(statement).consume()

    def clear_database(self):
        """Destructive: only call explicitly for a clean rebuild of a dedicated DB."""
        with self.driver.session() as session:
            session.run('MATCH (n) DETACH DELETE n').consume()

    def import_fused_graph(self, fused_graph_path=DEFAULT_GRAPH, batch_size=500) -> dict:
        if batch_size < 1:
            raise ValueError('batch_size must be positive')
        self.apply_constraints()
        data = json.loads(Path(fused_graph_path).read_text(encoding='utf-8-sig'))
        nodes, rels = group_rows(data)
        with self.driver.session() as session:
            def execute(query, rows):
                for start in range(0, len(rows), batch_size):
                    session.run(query, rows=rows[start:start + batch_size]).consume()

            for label in EntityLabel:
                execute(f'''UNWIND $rows AS row
                    MERGE (n:{label.value} {{id: row.id}}) SET n += row.props''', nodes[label])
            for rel, (head, tail) in RELATION_SCHEMA.items():
                execute(f'''UNWIND $rows AS row
                    MATCH (h:{head.value} {{id: row.head_id}})
                    MATCH (t:{tail.value} {{id: row.tail_id}})
                    MERGE (h)-[r:{rel.value}]->(t) SET r += row.props''', rels[rel])
            return self._counts(session)

    @staticmethod
    def _counts(session):
        def count(pattern):
            return session.run(f'MATCH {pattern} RETURN count(*) AS total').single()['total']

        return {
            'nodes_by_label': {label.value: count(f'(:{label.value})') for label in EntityLabel},
            'rels_by_type': {rel.value: count(f'()-[:{rel.value}]->()') for rel in RELATION_SCHEMA},
            'total_nodes': count('(n)'), 'total_rels': count('()-[r]->()'),
        }

    def get_graph_stats(self) -> dict:
        with self.driver.session() as session:
            stats = self._counts(session)
            stats['constraints'] = session.run('SHOW CONSTRAINTS').data()
            stats['samples'] = {key: session.run(query).data() for key, query in SAMPLES.items()}
            return stats

    def verify_idempotence(self, fused_graph_path=DEFAULT_GRAPH) -> dict:
        first = self.import_fused_graph(fused_graph_path)
        second = self.import_fused_graph(fused_graph_path)
        report = {**self.get_graph_stats(), 'before_second': first, 'after_second': second,
                  'idempotent': first == second}
        EVAL_DIR.mkdir(parents=True, exist_ok=True)
        path = EVAL_DIR / 'neo4j_stats.json'
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        if first != second:
            raise AssertionError(f'Graph counts changed on second import; see {path}')
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph', type=Path, default=DEFAULT_GRAPH)
    parser.add_argument('--clear', action='store_true', help='Delete ALL nodes and relationships before import')
    parser.add_argument('--verify-idempotence', action='store_true')
    args = parser.parse_args()
    with Neo4jStore() as store:
        if args.clear:
            if not args.graph.is_file():
                parser.error(f'Graph not found: {args.graph}')
            store.clear_database()
        if args.verify_idempotence:
            result = store.verify_idempotence(args.graph)
        else:
            result = store.import_fused_graph(args.graph)
        print(json.dumps(result, ensure_ascii=False, indent=2))
