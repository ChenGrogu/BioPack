"""Fetch publisher-deposited citation metadata; no scientific runs or new selection."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import write_json, sha256, require


def fetch(row, folder):
    key = row['key']
    require(re.fullmatch('[a-z][a-z0-9_]+', key), 'E_KEY', 'Unsafe citation key')
    base = 'https://api.crossref.org/works/' + urllib.parse.quote(row['doi'], safe='')
    record = dict(row, checked_utc=datetime.now(timezone.utc).isoformat(), status='running')
    try:
        for kind, url in [('metadata', base), ('bibtex', base + '/transform/application/x-bibtex')]:
            req = urllib.request.Request(url, headers={'User-Agent': 'BioPack-manuscript-reference-verification/1.0'})
            with urllib.request.urlopen(req, timeout=40) as response:
                data = response.read(2_000_001)
                require(len(data) <= 2_000_000, 'E_SIZE', 'Unexpected citation response size')
            target = folder / (key + ('.json' if kind == 'metadata' else '.bib'))
            target.write_bytes(data)
            record[kind] = dict(url=url, file=target.name, sha256=sha256(target))
        meta = json.loads((folder / (key + '.json')).read_bytes())['message']
        require(meta['DOI'].lower() == row['doi'].lower(), 'E_DOI', 'Metadata DOI differs')
        title = meta['title'][0]
        require(meta.get('author') and meta.get('container-title'), 'E_METADATA', 'Article metadata incomplete')
        bib = (folder / (key + '.bib')).read_text(encoding='utf8').strip()
        require(re.match(r'@\w+\s*\{[^,]+,', bib) is not None, 'E_BIBTEX', 'Endpoint did not return BibTeX')
        require(row['doi'].lower() in bib.lower(), 'E_DOI', 'BibTeX does not contain requested DOI')
        bib = re.sub(r'(@\w+\s*\{)[^,]+,', lambda m: m[1] + key + ',', bib, count=1)
        record.update(status='passed_metadata_verification', title=title, journal=meta['container-title'][0],
                      publication_dates={k:meta[k] for k in ['published','published-print','published-online'] if k in meta},
                      author_count=len(meta['author']), normalized_bibtex=bib)
    except Exception as exc:
        record.update(status='failed', error=str(exc))
    return record


def main(manifest, output):
    output = Path(output); output.mkdir(parents=True, exist_ok=False)
    captured = output / 'selection.snapshot.json'; captured.write_bytes(Path(manifest).read_bytes())
    rows = json.loads(captured.read_bytes())['references']
    require(len({r['key'] for r in rows}) == len(rows), 'E_KEY', 'Duplicate keys')
    require(len({r['doi'].lower() for r in rows}) == len(rows), 'E_DOI', 'Duplicate DOIs')
    raw = output / 'crossref'; raw.mkdir()
    records = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        for future in as_completed([executor.submit(fetch, row, raw) for row in rows]):
            record = future.result(); records.append(record)
            print(record['key'], record['status'], flush=True)
            write_json(output / 'report.json', dict(status='running', records=records))
    order = {r['key']:i for i,r in enumerate(rows)}
    records.sort(key=lambda r:order[r['key']])
    bibliography = output / 'references.bib'
    bibliography.write_text('\n\n'.join(r.pop('normalized_bibtex') for r in records if r['status']=='passed_metadata_verification')+'\n', encoding='utf8')
    write_json(output / 'report.json', dict(status='passed_metadata_verification' if all(r['status']=='passed_metadata_verification' for r in records) else 'incomplete',
               selection_sha256=sha256(captured), script_sha256=sha256(__file__), bibliography_sha256=sha256(bibliography),
               records=records, scientific_validation=False, independent_human_review='not_run',
               scope='Publisher-deposited metadata and exact DOI verification; does not validate biological claims or change frozen software versions'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--manifest', required=True); parser.add_argument('--output', required=True)
    args = parser.parse_args(); main(args.manifest, args.output)
