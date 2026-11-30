"""Auditable manuscript BibTeX from retained publisher and registry metadata."""
import argparse
import calendar
import csv
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require


def clean(text):
    text = html.unescape(re.sub('<[^>]+>', '', text))
    return re.sub(r'\s+', ' ', text).strip()


def latex(text):
    return ''.join({'&':r'\&', '%':r'\%', '#':r'\#', '_':r'\_'}.get(c, c) for c in text)


def main(source, output, dependencies):
    sys.path.insert(0, str(Path(dependencies).resolve()))
    import bibtexparser
    def parse(text):
        parser = bibtexparser.bparser.BibTexParser(common_strings=True)
        # Publisher exports also use full English names and September's Sept.
        # Register these explicit meanings without editing publisher bytes.
        parser.bib_database.strings.update({name.lower():name for name in calendar.month_name if name})
        parser.bib_database.strings['sept'] = 'September'
        return bibtexparser.loads(text, parser=parser).entries
    source = Path(source); output = Path(output); output.mkdir(parents=True, exist_ok=False)
    entries = []; rows = []; changes = []; source_files = {}
    for folder in ['verified-01', 'verified-related-01']:
        report_path = source / folder / 'report.json'; report = read_json(report_path)
        require(report['status'] == 'passed_metadata_verification', 'E_METADATA', 'Unverified metadata')
        source_files[str(report_path)] = sha256(report_path)
        for row in report['records']:
            metadata = source / folder / 'crossref' / row['metadata']['file']
            original = source / folder / 'crossref' / row['bibtex']['file']
            require(sha256(metadata) == row['metadata']['sha256'] and sha256(original) == row['bibtex']['sha256'], 'E_CHECKSUM', 'Citation source changed')
            source_files[str(metadata)] = sha256(metadata); source_files[str(original)] = sha256(original)
            meta = read_json(metadata)['message']
            parsed = parse(original.read_text(encoding='utf8'))
            require(len(parsed) == 1 and parsed[0]['doi'].lower() == row['doi'].lower(), 'E_BIBTEX', 'DOI/entry mismatch')
            entry = parsed[0]; entry['ID'] = row['key']
            entry['title'] = '{' + latex(clean(meta['title'][0])) + '}'
            if 'journal' in entry: entry['journal'] = latex(clean(entry['journal']))
            if 'pages' in entry: entry['pages'] = entry['pages'].replace('–', '--')
            entry.pop('month', None)
            date_field = 'published-print' if meta.get('published-print') else 'published'
            year = str(meta[date_field]['date-parts'][0][0])
            if entry['year'] != year:
                changes.append(dict(key=row['key'], field='year', original=entry['year'], used=year, basis=date_field))
            entry['year'] = year
            if row['key'] == 'repo2run':
                official = source / 'primary-supplement-01/repo2run-proceedings.bib'
                source_files[str(official)] = sha256(official)
                proceedings = parse(official.read_text(encoding='utf8'))[0]
                require(proceedings['doi'].lower() == row['doi'].lower(), 'E_DOI', 'Proceedings DOI differs')
                for field in ['pages', 'volume', 'booktitle', 'publisher', 'year', 'url']:
                    if entry.get(field) != proceedings.get(field):
                        changes.append(dict(key=row['key'], field=field, original=entry.get(field), used=proceedings.get(field), basis=str(official)))
                    entry[field] = proceedings[field]
                changes.append(dict(key=row['key'], field='author', used=entry['author'], basis='Crossref-separated author names; proceedings merges XinchenWang'))
            entries.append(entry)
            rows.append(dict(key=row['key'], role=row['role'], title=clean(meta['title'][0]), year=entry['year'], doi=row['doi'], source=metadata.as_posix()))
    datacite = source / 'primary-supplement-01/omnibenchmark-datacite.json'
    source_files[str(datacite)] = sha256(datacite)
    meta = read_json(datacite)['data']['attributes']
    require(meta['version'] == '3' and meta['doi'].lower() == '10.48550/arxiv.2409.17038', 'E_VERSION', 'Expected explicitly reviewed arXiv version 3')
    submitted = next(r['date'] for r in meta['dates'] if r['dateType']=='Submitted' and r.get('dateInformation')=='v3')
    entries.append(dict(ENTRYTYPE='misc', ID='omnibenchmark', title='{'+latex(clean(meta['titles'][0]['title']))+'}',
                        author=' and '.join(r['name'] for r in meta['creators']), year=submitted[:4],
                        doi=meta['doi'], eprint='2409.17038v3', archiveprefix='arXiv', primaryclass='q-bio.OT',
                        url='https://arxiv.org/abs/2409.17038v3', note='Preprint, version 3; first version published in 2024'))
    rows.append(dict(key='omnibenchmark', role='related_work_preprint', title=meta['titles'][0]['title'], year=submitted[:4], doi=meta['doi'], source=datacite.as_posix()))
    database = bibtexparser.bibdatabase.BibDatabase(); database.entries = entries
    bibliography = output / 'references.bib'; bibliography.write_text(bibtexparser.dumps(database), encoding='utf8')
    checked = parse(bibliography.read_text(encoding='utf8'))
    require(len(checked)==len(rows)==32 and len({r['ID'] for r in checked})==32 and len({r['doi'].lower() for r in checked})==32, 'E_BIBTEX', 'Roundtrip count/unique identifiers differ')
    require(all(r.get('author') and r.get('title') and re.fullmatch(r'\d{4}',r.get('year','')) for r in checked), 'E_BIBTEX', 'Missing required fields')
    require(all(not re.search(r'<[^>]+>|&amp;',r['title']) for r in checked), 'E_BIBTEX', 'Publisher HTML remained')
    with (output/'reference-map.tsv').open('w',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),delimiter='\t');writer.writeheader();writer.writerows(rows)
    write_json(output/'verification.json',dict(status='passed_metadata_and_bibtex_roundtrip',references=len(rows),
        bibtexparser_version=bibtexparser.__version__,script_sha256=sha256(__file__),sources=source_files,
        files={p.name:sha256(p) for p in output.iterdir() if p.is_file()},metadata_reconciliation=changes,
        independent_review=False,software_version_or_scientific_protocol_changes=False,new_scientific_runs=0))
    print(output, '32 citations; metadata and BibTeX roundtrip passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--dependencies',default=str(ROOT/'.runtime/citation-tools'));args=parser.parse_args()
    main(args.source,args.output,args.dependencies)
