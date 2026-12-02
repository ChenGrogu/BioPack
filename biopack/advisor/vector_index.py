"""Offline, versioned sparse-vector retrieval. No model or downloaded weights.

Catalogue and dependency declarations are candidate evidence, never installation
instructions or validation. JSON + CSR arrays are used instead of pickle.
"""
import hashlib
import json
import os
import re
import threading
import uuid
from pathlib import Path

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from biopack.common import require, read_json, write_json, sha256
from biopack.advisor.knowledge import knowledge, CATEGORY_TERMS, DOMAINS

ENGINE = 'word-char-tfidf-cosine-v1'
LOCK = threading.RLock()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def terms(text):
    text = text.casefold()
    words = re.findall(r'[a-z0-9][a-z0-9_+.-]*', text)
    for part in re.findall(r'[\u3400-\u9fff]+', text):
        words.extend(part[i:i + 2] for i in range(max(0, len(part) - 1)))
    return words


def identity(url):
    from biopack.advisor.engine import repo_key
    return repo_key(url)


class MethodIndex:
    def __init__(self, root=None, catalogue=None):
        self.root = Path(root or os.environ.get('BIOPACK_KNOWLEDGE_DIR', Path.home() / '.biopack/knowledge'))
        self.catalogue = catalogue or knowledge()
        seed=Path(__file__).parent/'data/dependency-evidence.json'
        self.seed_dependencies=read_json(seed)['records'] if catalogue is None and seed.is_file() else []

    def dependencies(self):
        records=[*self.seed_dependencies,*[read_json(p) for p in sorted((self.root / 'dependencies').glob('*.json'))]]
        unique={digest(r):r for r in records}
        return [unique[key] for key in sorted(unique)]

    def ensure(self):
        dependencies = self.dependencies()
        fingerprint = digest({'engine': ENGINE, 'catalogue': self.catalogue, 'dependencies': dependencies})
        folder = self.root / fingerprint
        with LOCK:
            if (folder / 'index.json').exists():
                meta = read_json(folder / 'index.json')
                require(all(sha256(folder / n) == h for n, h in meta['files'].items()), 'E_KNOWLEDGE_CHECKSUM', 'Local index files changed; retain this snapshot and rebuild from source')
                return folder, meta
            stage = self.root / ('.building-' + uuid.uuid4().hex)
            stage.mkdir(parents=True)
            docs = []
            for method in self.catalogue['methods']:
                declarations = [d for d in dependencies if identity(d.get('repository')) and identity(d['repository']) == identity(method.get('code_url'))]
                record = dict(method=method, dependencies=declarations,
                    dependency_status='versioned_evidence' if declarations else 'not_collected',
                    evidence_status='candidate_reference_requires_source_and_runtime_verification')
                fields = ('method_name', 'aliases', 'domains', 'category', 'main_use', 'secondary_tasks', 'input_data', 'output_data', 'platform', 'assets', 'pairing', 'latest_version')
                text = ' '.join(str(method.get(k) or '') for k in fields)
                text += ' ' + ' '.join(CATEGORY_TERMS.get(method.get('category'), []))
                text += ' ' + ' '.join(DOMAINS.get(d, d) for d in method.get('domains', []))
                text += ' ' + json.dumps(declarations, ensure_ascii=False)
                docs.append({**record, 'text': text})
            require(docs, 'E_KNOWLEDGE', 'The method catalogue is empty')
            vectorizer = TfidfVectorizer(tokenizer=terms, token_pattern=None, lowercase=False, sublinear_tf=True)
            matrix = vectorizer.fit_transform([d['text'] for d in docs]).tocsr()
            sparse.save_npz(stage / 'vectors.npz', matrix)
            write_json(stage / 'documents.json', docs)
            write_json(stage / 'vectorizer.json', {'vocabulary': vectorizer.vocabulary_, 'idf': vectorizer.idf_.tolist()})
            meta = dict(schema_version='1.0.0', engine=ENGINE, fingerprint=fingerprint,
                method_count=len(docs), dependency_method_count=sum(bool(d['dependencies']) for d in docs),
                dimensions=matrix.shape[1], catalogue_version=self.catalogue.get('version'),
                catalogue_as_of=self.catalogue.get('as_of'), catalogue_sha256=digest(self.catalogue),
                files={n: sha256(stage / n) for n in ['vectors.npz', 'documents.json', 'vectorizer.json']},
                policy='Offline lexical vectors with bilingual task terms. Scores rank references; not probabilities, semantic-model embeddings, paper-era version matches or runnable-method verdicts.')
            write_json(stage / 'index.json', meta)
            try: stage.rename(folder)
            except FileExistsError:
                # Another process completed the same immutable content snapshot.
                return self.ensure()
            return folder, meta

    def search(self, query, domains=(), limit=12):
        require(isinstance(query, str) and len(query) <= 24000, 'E_KNOWLEDGE_QUERY', 'Query must be at most 24000 characters')
        require(set(domains) <= set(DOMAINS), 'E_KNOWLEDGE_QUERY', 'Unknown data domain')
        require(1 <= limit <= 100, 'E_KNOWLEDGE_QUERY', 'Limit must be 1–100')
        folder, meta = self.ensure()
        docs = read_json(folder / 'documents.json'); spec = read_json(folder / 'vectorizer.json')
        vocab = spec['vocabulary']; counts = {}
        expanded = query
        for category, aliases in CATEGORY_TERMS.items():
            if any(a.casefold() in query.casefold() for a in aliases): expanded += ' ' + category + ' ' + ' '.join(aliases)
        for token in terms(expanded):
            if token in vocab: counts[vocab[token]] = counts.get(vocab[token], 0) + 1
        cols = sorted(counts)
        q = sparse.csr_matrix(([(1 + np.log(counts[i])) * spec['idf'][i] for i in cols], ([0] * len(cols), cols)), shape=(1, len(vocab)))
        scores = (sparse.load_npz(folder / 'vectors.npz') @ normalize(q).T).toarray().ravel()
        results = []
        for i, doc in enumerate(docs):
            m = doc['method']
            if domains and not set(domains) & set(m.get('domains', [])): continue
            exact = any(re.search(r'(?<![\w])' + re.escape(str(n).casefold()) + r'(?![\w])', query.casefold()) for n in [m['method_name'], *(m.get('aliases') or [])] if len(str(n)) > 2)
            if query.strip() and not exact and scores[i] <= 0: continue
            results.append({**m, 'dependencies': doc['dependencies'], 'dependency_status': doc['dependency_status'],
                'evidence_status': doc['evidence_status'], 'vector_score': float(scores[i]), 'name_match': exact,
                'retrieval_score': float(scores[i]) + int(exact), 'index_fingerprint': meta['fingerprint']})
        results.sort(key=lambda x: (-x['retrieval_score'], x['method_id']))
        return {'index': meta, 'query': query, 'results': results[:limit], 'total_matches': len(results)}

    def ingest_sources(self, report):
        """Persist literal dependency evidence from already pinned source snapshots."""
        from biopack.advisor.dependency_evidence import declarations
        saved = []
        for source in report.get('sources', []):
            if source.get('status') != 'resolved' or source.get('kind') != 'repository': continue
            revision = source.get('commit')
            repository = source.get('original') or source.get('url')
            if not revision or not identity(repository): continue
            for evidence in source.get('evidence', []):
                items = declarations(evidence['file'], evidence.get('text', ''))
                if not items: continue
                value = dict(repository=repository, revision=revision, source_snapshot_sha256=source.get('snapshot_sha256'),
                    file=evidence['file'], text_sha256=hashlib.sha256(evidence['text'].encode()).hexdigest(),
                    requirements=items, status='declared_not_installed', evidence_kind='pinned_source_literal')
                key = digest(value); target = self.root / 'dependencies' / (key + '.json')
                if not target.exists(): write_json(target, value)
                saved.append(key)
        return {'declaration_ids': saved, 'count': len(saved)}

    def ingest_environments(self,rows):
        """Index measured inventories separately from method dependency declarations."""
        saved=[]
        for row in rows:
            inv=row.get('inventory',{})
            if inv.get('status')!='passed' or inv.get('image_id')!=row.get('image_id'):continue
            for binding in row.get('bindings',[]):
                path=Path(binding.get('bundle',''))
                if not path.is_file() or sha256(path)!=binding.get('bundle_sha256'):continue
                for repository,revision in binding.get('sources',[]):
                    if not revision or not identity(repository):continue
                    value=dict(repository=repository,revision=revision,image_id=row['image_id'],
                        bundle_sha256=binding['bundle_sha256'],platform=inv.get('platform'),
                        requirements=[{'ecosystem':ecosystem,'requirement':name+'=='+str(version),'scope':'present_in_environment_not_necessarily_required_by_method'}
                            for group,ecosystem in [('python_packages','python'),('r_packages','R'),('system_packages','system')]
                            for name,version in sorted(inv.get(group,{}).items())],
                        status='measured_environment_inventory',evidence_kind='recorded_image_probe',
                        validation=binding.get('validation',{}),revalidation_required=True)
                    key=digest(value);target=self.root/'dependencies'/(key+'.json')
                    if not target.exists():write_json(target,value)
                    saved.append(key)
        return {'inventory_ids':saved,'count':len(saved)}
