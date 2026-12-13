"""Pinned Bioconda binaries, with separate installation and analysis evidence."""
import json
import re
from urllib.parse import urlsplit
from .catalogue import github_repository


def repository_identity(link):
    """Recognize an exact GitHub repository or its owner/repository Pages site."""
    direct=github_repository(link)
    if direct:return direct
    url=urlsplit(link)
    host=(url.hostname or '').lower()
    if url.scheme not in ('http','https') or not host.endswith('.github.io'):return None
    owner=host.removesuffix('.github.io');parts=url.path.strip('/').split('/')
    if not re.fullmatch(r'[a-z0-9-]+',owner) or not parts or not re.fullmatch(r'[A-Za-z0-9_.-]+',parts[0]):return None
    return owner+'/'+parts[0].lower()


def select_distribution(metadata,repository,version,recipe_text=''):
    if not isinstance(repository,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository):
        raise ValueError('An explicit verified repository identity is required')
    links=[metadata.get(k) or '' for k in ('home','dev_url','doc_url','source_git_url')]
    links+=re.findall(r'https?://[^\s<>"\]]+',recipe_text)
    if repository.lower() not in {repository_identity(link.rstrip('.,;)')) for link in links}:
        raise ValueError('Bioconda metadata does not establish the catalogue repository identity')
    return pinned_distribution(metadata,version)


def site_identity(url):
    parsed=urlsplit(url)
    if (parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.port not in (None,80,443)):
        return None
    # Repository registries need repository identity, never a whole-site match.
    if parsed.hostname.lower() in ('github.com','www.github.com','pypi.org','anaconda.org','api.anaconda.org'):
        return None
    return parsed.hostname.lower(),parsed.path.rstrip('/')


def select_site_distribution(metadata,official_url,version):
    """Match an explicitly reviewed official software site, including its path."""
    identity=site_identity(official_url)
    if not identity or identity not in {site_identity(metadata.get(k) or '') for k in ('home','dev_url','doc_url')}:
        raise ValueError('Bioconda metadata does not establish the reviewed official website identity')
    return pinned_distribution(metadata,version)


def pinned_distribution(metadata,version):
    matches=[f for f in metadata.get('files',[]) if f.get('version')==version
        and f.get('attrs',{}).get('subdir') in ('linux-64','noarch') and 'main' in f.get('labels',[])]
    if not matches:raise ValueError('Exact selected version has no Linux/noarch Bioconda distribution')
    matches.sort(key=lambda f:(f['attrs'].get('build_number',0),f.get('upload_time',''),f['basename']))
    selected=matches[-1]
    if not re.fullmatch(r'[A-Za-z0-9_]+',selected['attrs']['build']):raise ValueError('Invalid Conda build identifier')
    return {k:selected.get(k) for k in ['basename','version','sha256','md5','download_url','size','attrs']}


PROBE=r'''
import json,pathlib,subprocess
config=json.loads(pathlib.Path('/opt/biopack-install/source.json').read_text())
packages=[json.loads(p.read_text()) for p in pathlib.Path('/opt/method/conda-meta').glob('*.json')]
item=next(p for p in packages if p['name']==config['package'])
assert item['version']==config['version'], 'Installed version differs from pinned selection'
assert item['build']==config['build'], 'Installed build differs from pinned selection'
if config.get('md5'):assert item.get('md5')==config['md5'], 'Conda package checksum differs'
commands=[]
for probe in config['probes']:
    r=subprocess.run(probe['argv'],capture_output=True,text=True,errors='replace',timeout=60)
    output=r.stdout+r.stderr
    if r.returncode not in probe.get('exit_codes',[0]):raise RuntimeError('Native command failed: '+output[-2000:])
    if not output.strip():raise RuntimeError('Native command produced no diagnostic output')
    reported=probe.get('diagnostic_version',config['version'])
    if probe.get('version_in_output') and reported not in output:raise RuntimeError('Native version output mismatch: '+output[-2000:])
    commands.append({'argv':probe['argv'],'exit_code':r.returncode,'output':output[-8000:],
        'expected_diagnostic_version':reported if probe.get('version_in_output') else None,
        'version_evidence':probe.get('version_evidence')})
print(json.dumps({'package':item['name'],'version':item['version'],'build':item['build'],
 'commands':commands,'packages':[{k:p.get(k) for k in ['name','version','build','channel','url','md5','sha256']} for p in packages],
 'meaning':'Offline native CLI installation check only; scientific analysis and standard interface not validated'}))
'''


def recipe(software,base):
    src=software['source'];package=src['package'];version=src['selected_version'];build=src['conda_distribution']['attrs']['build']
    if not re.fullmatch(r'[a-z0-9_.-]+',package) or not re.fullmatch(r'[A-Za-z0-9_.+-]+',version) or not re.fullmatch(r'[A-Za-z0-9_]+',build):
        raise ValueError('Unsafe Conda package/version/build')
    probes=src.get('native_probes')
    if not probes or any(not isinstance(p.get('argv'),list) or not p['argv'] for p in probes):
        raise ValueError('An explicit native installation probe is required')
    for probe in probes:
        if 'diagnostic_version' in probe:
            from pathlib import Path
            from .oci import digest
            evidence=probe.get('version_evidence') or {}
            if (not probe.get('version_in_output') or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}',str(probe['diagnostic_version']))
                or not evidence.get('path') or not evidence.get('sha256') or not evidence.get('explanation')):
                raise ValueError('Different CLI diagnostic versions require pinned upstream evidence')
            if digest(Path(evidence['path']))!=evidence['sha256']:raise ValueError('Native version evidence changed')
    config={'package':package,'version':version,'build':build,'md5':src['conda_distribution'].get('md5'),'probes':probes}
    dockerfile='\n'.join([f'FROM {base}','USER root','WORKDIR /opt/biopack-install',
        'COPY source.json probe.py ./',
        f'RUN micromamba install -y -p /opt/method --override-channels -c conda-forge -c bioconda --strict-channel-priority {package}={version}={build} && micromamba clean --all --yes',
        'ENV PATH=/opt/method/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/tmp',
        'WORKDIR /work','USER 65532:65532','ENTRYPOINT []','CMD ["bash"]',''])
    return {'Dockerfile':dockerfile,'source.json':json.dumps(config),'probe.py':PROBE}
