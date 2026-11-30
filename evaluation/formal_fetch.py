"""Bounded public data acquisition; append-only attempts, no source execution."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import urllib.request


def fetch(item, root):
    dest = root / item['name']
    if dest.exists():
        raise FileExistsError(dest)
    row = {**item, 'status': 'started', 'started_utc': datetime.now(timezone.utc).isoformat()}
    start = time.monotonic()
    partial = dest.with_name(dest.name + '.partial')
    partial.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = urllib.request.Request(item['url'], headers={'User-Agent': 'Mozilla/5.0 BioPack-public-research'})
        h = hashlib.sha256(); md5 = hashlib.md5(); size = 0
        with urllib.request.urlopen(req, timeout=90) as stream, partial.open('xb') as out:
            row.update(final_url=stream.url, etag=stream.headers.get('ETag'), last_modified=stream.headers.get('Last-Modified'))
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > item.get('max_bytes', 2 * 1024**3):
                    raise ValueError('Source exceeds declared download budget')
                out.write(block); h.update(block); md5.update(block)
        if item.get('size_bytes') is not None and size != item['size_bytes']:
            raise ValueError('Source size differs from repository metadata')
        if item.get('md5sum') and md5.hexdigest() != item['md5sum']:
            raise ValueError('Source MD5 differs from repository metadata')
        if item.get('sha256') and h.hexdigest() != item['sha256']:
            raise ValueError('Source checksum differs from fixed manifest')
        partial.rename(dest)
        row.update(status='passed', path=str(dest.resolve()), sha256=h.hexdigest(), md5sum=md5.hexdigest(), size_bytes=size)
    except Exception as exc:
        row.update(status='failed', error=str(exc), partial_path=str(partial), partial_bytes=partial.stat().st_size if partial.exists() else 0)
    row['elapsed_seconds'] = time.monotonic() - start
    (root / (item['name'].replace('/', '__') + '.receipt.json')).write_text(json.dumps(row, indent=2), encoding='utf-8')
    print(item['name'], row['status'], row.get('size_bytes') if row['status']=='passed' else row.get('error'), flush=True)
    return row


def main():
    p = argparse.ArgumentParser(); p.add_argument('--manifest', required=True); p.add_argument('--output', required=True)
    args = p.parse_args(); root = Path(args.output).resolve(); root.mkdir(parents=True, exist_ok=False)
    manifest = Path(args.manifest).read_bytes(); (root/'manifest.snapshot.json').write_bytes(manifest)
    items = json.loads(manifest)['sources']
    names = [item['name'] for item in items]
    assert len(names) == len(set(names))
    assert all(not Path(n).is_absolute() and '..' not in Path(n).parts and '\\' not in n for n in names)
    rows = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(fetch, item, root) for item in items]
        for f in as_completed(futures):
            rows.append(f.result())
            (root/'downloads.json').write_text(json.dumps({'status': 'running', 'files': rows}, indent=2), encoding='utf-8')
    (root/'downloads.json').write_text(json.dumps({'status': 'passed' if all(r['status']=='passed' for r in rows) else 'incomplete', 'files': rows}, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
