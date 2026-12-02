"""Version-scoped lexical retrieval over captured evidence; never executes sources."""
from collections import Counter
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3

from biopack.common import require, write_json


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def tokens(text):
    words = re.findall(r'[a-z0-9_]+|[\u4e00-\u9fff]', text.lower())
    return Counter(words)


def capture(report):
    sources, chunks = [], []
    for source in report.get('sources', []):
        if source.get('status') != 'resolved':
            continue
        identity = {k: source.get(k) for k in ('source_id', 'kind', 'original', 'commit', 'requested_revision', 'snapshot_sha256')}
        identity['evidence_sha256'] = digest(source.get('evidence', []))
        identity['identity_sha256'] = digest(identity)
        sources.append(identity)
        for document in source.get('evidence', []):
            lines = document['text'].splitlines(keepends=True)
            # Overlap preserves nearby API signatures and their parameter descriptions.
            start = 0
            while start < len(lines):
                end, size = start, 0
                while end < len(lines) and (size < 5000 or end == start):
                    size += len(lines[end]); end += 1
                text = ''.join(lines[start:end])
                item = {'source_id': source['source_id'], 'source_identity': identity['identity_sha256'],
                        'revision': source.get('commit') or source.get('snapshot_sha256') or identity['evidence_sha256'],
                        'requested_revision': source.get('requested_revision'), 'file': document['file'],
                        'page': document.get('page'),
                        **({k: document[k] for k in ('cell', 'cell_type', 'outputs_omitted') if k in document}),
                        'line_start': document.get('line_start',1) + start, 'line_end': document.get('line_start',1) + end - 1, 'text': text,
                        'document_sha256': hashlib.sha256(document['text'].encode()).hexdigest(),
                        'truncated_document': document.get('truncated', False)}
                item['evidence_id'] = 'ev_' + digest(item)
                chunks.append(item)
                if end == len(lines): break
                start = max(start + 1, end - 3)
    return {'version': '1.0.0', 'sources': sources, 'chunks': chunks,
            'snapshot_sha256': digest({'sources': sources, 'chunks': chunks}),
            'policy': 'Captured source text only. Retrieval relevance is not semantic verification. Missing versions are never replaced with latest.'}


def search_snapshot(snapshot, query, source_id=None, revision=None, limit=8):
    require(1 <= limit <= 30, 'E_PARAMETER', 'Evidence limit must be 1..30')
    documents = [c for c in snapshot['chunks'] if (source_id is None or c['source_id'] == source_id)
                 and (revision is None or revision in (c['revision'], c.get('requested_revision')))]
    q = tokens(query)
    if not q: return []
    counts = [tokens(c['text'] + ' ' + c['file']) for c in documents]
    frequencies = Counter(w for count in counts for w in count)
    hits = []
    for chunk, count in zip(documents, counts):
        score = sum((1 + math.log(count[w])) * math.log(1 + len(documents) / frequencies[w])
                    for w in q if w in count)
        if score:
            hits.append({**chunk, 'score': round(score, 6), 'retrieval': 'version_filtered_lexical'})
    return sorted(hits, key=lambda c: (-c['score'], c['evidence_id']))[:limit]


def source_context(report, query, source_ids=None, max_chars=90000):
    """Bound context by selected version; retain pin metadata and exact text spans.

    Original snapshots remain available for citation checks and subsequent source
    navigation. This context is evidence, never an authority to execute commands.
    """
    snapshot=capture(report)
    selected=[s for s in report.get('sources',[]) if s.get('status')=='resolved'
              and (source_ids is None or s['source_id'] in source_ids)]
    budget=max_chars//max(1,len(selected));views=[]
    for source in selected:
        view={k:source[k] for k in ('source_id','kind','original','requested_revision','commit','snapshot_sha256','knowledge_match','paper_version_conflicts') if k in source}
        hits=search_snapshot(snapshot,query,source_id=source['source_id'],limit=30)
        candidates=hits+[c for c in snapshot['chunks'] if c['source_id']==source['source_id'] and c['evidence_id'] not in {h['evidence_id'] for h in hits}]
        # Cover each selected file before allocating extra context to long files.
        first={}
        for chunk in candidates:first.setdefault(chunk['file'],chunk)
        first_ids={c['evidence_id'] for c in first.values()}
        # Reserve actual characters for every selected file. Previously a few
        # long chunks could exhaust the budget despite the file-first ordering.
        excerpts=[];remaining=budget;allocated={}
        per_file=budget//max(1,len(first))
        for chunk in first.values():
            text=chunk['text'][:per_file];remaining-=len(text)
            if not text:continue
            item={**chunk,'text':text,'context_truncated':len(text)<len(chunk['text'])}
            excerpts.append(item);allocated[chunk['evidence_id']]=item
        # Spend unused reservations without duplicating prefixes or losing the
        # original chunk's line numbering and literal quote relationship.
        for chunk in candidates:
            if remaining<=0:break
            item=allocated.get(chunk['evidence_id'])
            if item is not None:
                extra=chunk['text'][len(item['text']):len(item['text'])+remaining]
                item['text']+=extra;remaining-=len(extra)
                item['context_truncated']=len(item['text'])<len(chunk['text'])
            else:
                text=chunk['text'][:remaining];remaining-=len(text)
                excerpts.append({**chunk,'text':text,'context_truncated':len(text)<len(chunk['text'])})
        view['evidence']=excerpts
        view['context_policy']='Version-scoped lexical excerpts; original captured evidence retained for checking. Missing evidence is unknown, not absent functionality.'
        # Binary assets remain discoverable without reproducing whole library inventories in every prompt.
        inventory=source.get('bundled_resource_inventory')
        if inventory:view['bundled_resource_inventory']=inventory
        views.append(view)
    return views


def build_index(report, output, classification=None, state=None):
    folder = Path(output); folder.mkdir(parents=True, exist_ok=True)
    snapshot = capture(report)
    write_json(folder / 'evidence-snapshot.json', snapshot)
    path = folder / 'evidence.sqlite3'
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript('''
          CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS nodes (id TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS edges (source TEXT NOT NULL, relation TEXT NOT NULL, target TEXT NOT NULL, evidence TEXT NOT NULL,
             PRIMARY KEY(source, relation, target));
          DELETE FROM metadata; DELETE FROM nodes; DELETE FROM edges;
        ''')
        db.execute('INSERT INTO metadata VALUES (?,?)', ('snapshot_sha256', snapshot['snapshot_sha256']))
        def node(key, kind, body):
            db.execute('INSERT OR REPLACE INTO nodes VALUES (?,?,?)', (key, kind, json.dumps(body, ensure_ascii=False)))
        def edge(a, relation, b, evidence):
            db.execute('INSERT OR REPLACE INTO edges VALUES (?,?,?,?)', (a, relation, b, json.dumps(evidence, ensure_ascii=False)))
        for source in snapshot['sources']: node('source:' + source['source_id'], 'source', source)
        for chunk in snapshot['chunks']:
            node(chunk['evidence_id'], 'evidence', chunk)
            edge('source:' + chunk['source_id'], 'contains', chunk['evidence_id'], [chunk['evidence_id']])
        for cap in (classification or {}).get('capabilities', []):
            key = 'capability:' + cap['capability_id']
            node(key, 'capability', {k: v for k, v in cap.items() if k != 'execution_plan'})
            for sid in cap.get('source_ids',[]): edge(key, 'implemented_by', 'source:' + sid, cap.get('evidence', []))
            if cap.get('contract_id'):
                contract_key = 'contract:' + cap['contract_id']
                node(contract_key, 'contract', {'contract_id': cap['contract_id']})
                edge(key, 'proposes_contract', contract_key, {'status': cap['status'], 'assessment': cap.get('contract_assessment')})
            for asset in cap.get('required_assets', []):
                asset_key = 'asset:' + digest(asset)
                node(asset_key, 'asset', asset); edge(key, 'requires_asset', asset_key, {'compatibility': asset.get('compatibility'), 'verified_execution': False})
            if cap.get('environment'):
                env_key='environment:'+digest(cap['environment'])
                node(env_key,'environment_requirements',cap['environment'])
                edge(key,'declares_environment',env_key,{'installed_inventory_verified':False})
            run=(state or {}).get('capabilities',{}).get(cap['capability_id'])
            if run:
                run_key='run:'+digest(run);node(run_key,'validation_record',run)
                edge(key,'has_validation_record',run_key,{'status':run['status']})
                image_ids={a['image_id'] for a in run.get('attempts',[]) if a.get('image_id')}
                if run.get('reuse',{}).get('image_id'):image_ids.add(run['reuse']['image_id'])
                for image_id in sorted(image_ids):
                    node(image_id,'image',{'image_id':image_id})
                    edge(run_key,'used_image',image_id,{'overall_status':run['status'],'scientific_fidelity':run.get('fidelity','not_run')})
        for usage in (classification or {}).get('usages', []):
            key = 'usage:' + usage['usage_id']; node(key, 'usage', usage)
            for cid in usage['capability_ids']: edge(key, 'uses_capability', 'capability:' + cid, usage['evidence'])
        graph = {'nodes': [list(r) for r in db.execute('SELECT id,kind,body FROM nodes ORDER BY id')],
                 'edges': [list(r) for r in db.execute('SELECT source,relation,target,evidence FROM edges ORDER BY source,relation,target')]}
        graph_sha256 = digest(graph)
        db.execute('INSERT INTO metadata VALUES (?,?)', ('graph_sha256', graph_sha256))
    summary = {'version': '1.0.0', 'snapshot_sha256': snapshot['snapshot_sha256'],
               'sources': len(snapshot['sources']), 'chunks': len(snapshot['chunks']),
               'database': 'evidence.sqlite3', 'snapshot': 'evidence-snapshot.json',
               'retrieval': 'version_filtered_lexical', 'embeddings': False, 'scientific_verification': 'not_implied',
               'graph_sha256': graph_sha256}
    write_json(folder / 'evidence-index.json', summary)
    return summary


def query_index(folder, query, source_id=None, revision=None, limit=8):
    folder = Path(folder).resolve()
    path = folder / 'evidence.sqlite3'
    require(path.is_file(), 'E_EVIDENCE', 'No evidence index for this job; historical jobs are not silently reclassified')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        chunks = [json.loads(r[0]) for r in db.execute("SELECT body FROM nodes WHERE kind='evidence'")]
        sources = [json.loads(r[0]) for r in db.execute("SELECT body FROM nodes WHERE kind='source'")]
        stored = db.execute("SELECT value FROM metadata WHERE key='snapshot_sha256'").fetchone()[0]
    # Re-sort to reconstruct the captured order, independently of SQLite row ordering.
    expected = json.loads((folder / 'evidence-snapshot.json').read_text(encoding='utf-8'))
    require(stored == digest({'sources': expected['sources'], 'chunks': expected['chunks']}) == expected['snapshot_sha256'],
            'E_EVIDENCE', 'Evidence snapshot checksum mismatch')
    require({c['evidence_id']: c for c in chunks} == {c['evidence_id']: c for c in expected['chunks']}
            and sorted(sources, key=lambda s: s['source_id']) == sorted(expected['sources'], key=lambda s: s['source_id']),
            'E_EVIDENCE', 'Evidence database differs from captured snapshot')
    return {'snapshot_sha256': stored, 'query': query, 'filters': {'source_id': source_id, 'revision': revision},
            'hits': search_snapshot(expected, query, source_id, revision, limit), 'version_fallback': False}


def related_records(folder, node_id, depth=1, limit=40):
    """Read a bounded provenance neighborhood; relationships remain typed claims.

    Graph checksums detect accidental modification, not a cryptographic authority.
    Legacy records without a graph checksum remain readable and visibly unverified.
    """
    require(isinstance(node_id,str) and 0 < len(node_id) <= 500, 'E_PARAMETER', 'A node ID is required')
    require(1 <= depth <= 3 and 1 <= limit <= 100, 'E_PARAMETER', 'Depth must be 1..3 and limit 1..100')
    folder=Path(folder).resolve()
    # Reuse source-text integrity checks; no query rewriting or LLM invocation.
    snapshot=query_index(folder, '', limit=1)['snapshot_sha256']
    with closing(sqlite3.connect((folder/'evidence.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        node_rows=[list(r) for r in db.execute('SELECT id,kind,body FROM nodes ORDER BY id')]
        edge_rows=[list(r) for r in db.execute('SELECT source,relation,target,evidence FROM edges ORDER BY source,relation,target')]
        saved=db.execute("SELECT value FROM metadata WHERE key='graph_sha256'").fetchone()
    expected=json.loads((folder/'evidence-index.json').read_text(encoding='utf-8')).get('graph_sha256')
    require(bool(saved)==bool(expected), 'E_EVIDENCE', 'Relationship index checksum receipt missing')
    if saved:
        require(saved[0]==expected==digest({'nodes':node_rows,'edges':edge_rows}), 'E_EVIDENCE', 'Relationship index checksum mismatch')
    nodes={r[0]:{'id':r[0],'kind':r[1],'body':json.loads(r[2])} for r in node_rows}
    require(node_id in nodes, 'E_EVIDENCE', 'Unknown relationship node: '+node_id)
    selected={node_id};frontier={node_id};truncated=False
    for _ in range(depth):
        found={v for a,_,b,_ in edge_rows if a in frontier or b in frontier for v in (a,b) if v in nodes}-selected
        room=limit-len(selected);take=set(sorted(found)[:room]);truncated |= len(take)<len(found)
        selected.update(take);frontier=take
        if not frontier:break
    edges=[{'source':a,'relation':r,'target':b,'evidence':json.loads(e)} for a,r,b,e in edge_rows if a in selected and b in selected]
    return {'root':node_id,'depth':depth,'nodes':[nodes[n] for n in sorted(selected)],'edges':edges,
            'truncated':truncated,'snapshot_sha256':snapshot,'integrity':'checksum_verified' if saved else 'legacy_graph_checksum_not_recorded',
            'policy':'Recorded claims, requirements and execution evidence are distinct; a relationship does not establish scientific fidelity.'}
