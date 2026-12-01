"""Collect selected real operational receipts; exclude DBs, tokens and model prompts."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence-root', type=Path, required=True)
    parser.add_argument('--state', type=Path, action='append', required=True)
    parser.add_argument('--connection', type=Path, action='append', default=[])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    tokens = [json.loads(p.read_text(encoding='utf8'))['token'] for p in args.connection]

    def public_copy(source, target):
        text = source.read_text(encoding='utf8', errors='replace')
        for token in tokens:
            text = text.replace(token, '[REDACTED]')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf8')
        return {'path': target.relative_to(out).as_posix(), 'sha256': digest(target),
                'original_sha256': digest(source), 'public_copy_differs': target.read_bytes() != source.read_bytes()}

    receipts = []
    for pattern in ('ui-*/report.json', 'legacy-ui-*/report.json', 'runtime-ui-*/report.json',
                    'electron-*/report.json', 'final-ui-*/report.json', 'screenshots-final/report.json',
                    'mcp-final/report.json', 'wheel-04/report.json', 'restart-dev*.json',
                    'targeted-tests-*.log', 'pytest-final-dev5.log', 'release-tests-final.log'):
        for source in sorted(args.evidence_root.glob(pattern)):
            receipts.append(public_copy(source, out / source.relative_to(args.evidence_root)))

    jobs = []
    for state in args.state:
        with sqlite3.connect(state.resolve().as_uri() + '/jobs.sqlite3?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            rows = list(db.execute('SELECT * FROM jobs ORDER BY created'))
        for row in rows:
            folder = state / 'jobs' / row['id']
            payload = json.loads(row['payload'])
            saved = json.loads((folder / 'job.json').read_text()) if (folder / 'job.json').is_file() else payload
            summary = json.loads(row['summary'])
            item = {'job_id': row['id'], 'mode': saved.get('mode'), 'status': row['status'],
                    'controller_revision': saved.get('controller_revision'),
                    'contract_id': summary.get('contract_id'), 'tool': summary.get('tool'),
                    'runtime': summary.get('runtime'), 'image_id': summary.get('image_id'),
                    'elapsed_seconds': summary.get('console_elapsed_seconds'), 'files': []}
            request = Path(saved['request']) if saved.get('request') else None
            if request and request.is_file():
                item['prepared_request_sha256'] = digest(request)
            names = ['completion.json', 'worker.log', 'output/result.json', 'output/provenance.json',
                     'output/plan.json', 'model/usage.json']
            names += [p.relative_to(folder).as_posix() for p in (folder / 'output').glob('runtime-evidence-*/runtime.log')]
            for name in names:
                source = folder / name
                if source.is_file():
                    item['files'].append(public_copy(source, out / 'execution' / row['id'] / name))
            jobs.append(item)
    (out / 'execution-index.json').write_text(json.dumps({'jobs': jobs, 'receipts': receipts}, indent=2), encoding='utf8')
    print(json.dumps({'jobs': len(jobs), 'reports': len(receipts), 'output': str(out)}))


if __name__ == '__main__':
    main()
