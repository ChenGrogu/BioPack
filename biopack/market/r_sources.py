"""Resolve exact CRAN/Bioconductor source archives; never run their R code."""
import io
import json
from pathlib import Path
import re
import tarfile
import time
import httpx
import yaml
from .catalogue import dcfs, fetch, github_repository
from .oci import write_json, digest
from .source_archive import download_file


def resolve_r(record, folder, bioc):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=False)
    row = record['catalogue_record']; package = record['package']; version = record['selected_version']
    report = {**record, 'previous_resolution': record['status'], 'evidence': list(record['evidence']),
              'status': 'resolving', 'started': time.time()}
    try:
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*', package) or not re.fullmatch(r'[0-9][A-Za-z0-9.+_-]*', version):
            raise ValueError('Unsafe R package/version')
        filename = f'{package}_{version}.tar.gz'
        if record['installer'] == 'cran':
            urls = ['https://cran.r-project.org/src/contrib/' + filename,
                    f'https://cran.r-project.org/src/contrib/Archive/{package}/{filename}']
        else:
            # Catalogue observations can precede a Bioconductor release. Never
            # silently substitute the current package for the recorded version.
            major, minor = map(int, str(bioc['release_version']).split('.'))
            # An explicitly selected historical release must be tried even when
            # it predates the initial campaign's 3.15 floor.
            releases = [f'{major}.{n}' for n in range(minor, max(-1, minor - 6), -1)]
            section=record.get('bioconductor_section','bioc')
            if section not in ('bioc','data/experiment','data/annotation'):
                raise ValueError('Unknown Bioconductor repository section')
            urls = [url for release in releases for url in (
                    f'https://bioconductor.org/packages/{release}/{section}/src/contrib/{filename}',
                    f'https://bioconductor.org/packages/{release}/{section}/src/contrib/Archive/{package}/{filename}')]
        with httpx.Client(timeout=35, follow_redirects=True) as client:
            for url in urls:
                try:
                    evidence = download_file(client, url, folder, filename)
                    report['evidence'].append(evidence)
                    if record['installer'] == 'bioconductor':
                        selected = re.search(r'/packages/(3\.[0-9]+)/', url).group(1)
                        report.update(bioconductor_release=selected,
                            r_series=bioc.get('r_ver_for_bioc_ver', {}).get(selected))
                    break
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code != 404: raise
            else: raise ValueError('Exact R source version is unavailable in selected release/archive')
        with tarfile.open(folder / filename, mode='r:gz') as tar:
            member = tar.getmember(package + '/DESCRIPTION')
            if not member.isfile() or member.size > 2_000_000: raise ValueError('Invalid DESCRIPTION')
            description = tar.extractfile(member).read().decode('utf8', errors='replace')
        (folder / 'DESCRIPTION').write_text(description, encoding='utf8')
        meta = dcfs(description)[0]
        if meta.get('Package') != package or meta.get('Version') != version: raise ValueError('Archive package/version differs from catalogue')
        repo = github_repository(row.get('code_url'))
        links = set(github_repository(u.rstrip('.,;)')) for u in re.findall(r'https://github.com/[^\s,;]+', description)) - {None}
        report.update(source_archive=str(folder / filename), source_archive_sha256=digest(folder / filename),
            requirements={k:meta[k] for k in ('Depends','Imports','LinkingTo','Remotes','SystemRequirements') if k in meta},
            license=meta.get('License'), description_title=meta.get('Title'), registry_repositories=sorted(links))
        if repo and repo not in links:
            report.update(status='needs_source_identity_review', reason='R DESCRIPTION does not independently link to the catalogue GitHub repository')
        else:
            report.update(status='ready')
            if report.get('reason'):report['previous_source_issue']=report.pop('reason')
    except Exception as exc:
        report.update(status='source_resolution_failed', reason=str(exc))
    report.update(finished=time.time(), seconds=time.time() - report['started'])
    write_json(folder / 'resolution.json', report)
    return report


def resolve_all_r(root, source_root, workers=4):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=30) as client:
        response, evidence = fetch(client, 'https://bioconductor.org/config.yaml', root, 'bioconductor-config.yaml')
    config = yaml.safe_load(response.text)
    write_json(root / 'config-evidence.json', evidence)
    records = [json.loads(p.read_text(encoding='utf8')) for p in Path(source_root).glob('*/resolution.json')]
    records = [r for r in records if r['status'] == 'registry_source_pending' and not (root/r['method_id']).exists()]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(resolve_r, r, root/r['method_id'], config) for r in records]
        for future in as_completed(futures):
            r = future.result(); print(json.dumps({'method':r['name'],'status':r['status']},ensure_ascii=True),flush=True)
