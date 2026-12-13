"""Freeze catalogue records, then resolve installation evidence without an LLM."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import ast
import configparser
import gzip
import hashlib
import json
from pathlib import Path
import re
import time
import tomllib
from urllib.parse import urlparse
import httpx
from biopack import process
from .oci import digest, write_json


def github_repository(url):
    parsed = urlparse(url or '')
    if parsed.hostname not in ('github.com', 'www.github.com'): return None
    parts = parsed.path.strip('/').split('/')
    if len(parts) < 2 or not all(re.fullmatch(r'[A-Za-z0-9_.-]+', s) for s in parts[:2]): return None
    return '/'.join(parts[:2]).removesuffix('.git').lower()


def pypi_repositories(info):
    """Include source links in the distribution's own long description."""
    links=list((info.get('project_urls') or {}).values())+[info.get('home_page') or '']
    links+=re.findall(r'https?://[^\s<>"\)\]]+',info.get('description') or '')
    return {github_repository(url) for url in links}-{None}


def dcfs(text):
    result = []; row = {}; last = None
    for line in text.splitlines() + ['']:
        if not line.strip():
            if row: result.append(row)
            row = {}; last = None
        elif line[0].isspace() and last: row[last] += ' ' + line.strip()
        elif ':' in line:
            last, value = line.split(':', 1); row[last] = value.strip()
    return result


def poetry_constraint(value):
    """Translate supported Poetry version ranges without discarding upper bounds."""
    from packaging.specifiers import SpecifierSet
    value=str(value).strip()
    if value in ('','*'):return ''
    if re.fullmatch(r'=[0-9]+(?:\.[0-9]+)*',value):value='='+value
    if value.startswith(('^','~')) and not value.startswith('~='):
        operator=value[0];parts=[int(p) for p in value[1:].split('.')]
        if not 1<=len(parts)<=3:raise ValueError('Unsupported Poetry version range')
        padded=parts+[0]*(3-len(parts))
        position=(next((i for i,n in enumerate(parts) if n),len(parts)-1) if operator=='^' else (1 if len(parts)>1 else 0))
        upper=padded[:];upper[position]+=1
        upper[position+1:]=[0]*(2-position)
        return '>='+'.'.join(map(str,padded))+',<'+'.'.join(map(str,upper))
    if re.fullmatch(r'[0-9]+(?:\.(?:[0-9]+|\*))*',value):value='=='+value
    SpecifierSet(value)  # Unsupported unions/conditional forms are not silently ignored.
    return value


def poetry_metadata(project):
    from packaging.requirements import Requirement
    dependencies=project.get('dependencies') or {}
    if not isinstance(dependencies,dict):raise ValueError('Invalid Poetry dependency table')
    requirements=[];unresolved=[]
    for name,definition in dependencies.items():
        if name=='python':continue
        info={'version':definition} if isinstance(definition,str) else definition
        if not isinstance(info,dict):unresolved.append(name);continue
        if info.get('optional'):continue
        if any(k in info for k in ('git','path','url','python','platform','markers')):
            # Keep the raw declaration; do not turn conditional or VCS constraints into
            # an unconditional compatible dependency. Installation uses original source.
            unresolved.append(name);continue
        extras='['+','.join(info['extras'])+']' if info.get('extras') else ''
        requirement=name+extras+poetry_constraint(info.get('version','*'))
        Requirement(requirement);requirements.append(requirement)
    return {'name':project['name'],'version':project.get('version'),
        'requires_python':poetry_constraint(dependencies.get('python','*')),
        'requirements':None if unresolved else requirements,'parsed_requirements':requirements,
        'unresolved_dependency_declarations':{name:dependencies[name] for name in unresolved},
        'declared_dependencies':dependencies,'evidence':'pyproject.toml [tool.poetry]'}


def python_metadata(files):
    if 'pyproject.toml' in files:
        data = tomllib.loads(files['pyproject.toml']); project = data.get('project') or {}
        if project.get('name'): return {'name': project['name'], 'version': project.get('version'),
            'requires_python': project.get('requires-python'), 'requirements': project.get('dependencies'), 'evidence': 'pyproject.toml'}
        poetry=data.get('tool',{}).get('poetry') or {}
        if poetry.get('name'):return poetry_metadata(poetry)
    if 'setup.cfg' in files:
        cfg = configparser.ConfigParser(interpolation=None); cfg.read_string(files['setup.cfg'])
        if cfg.has_option('metadata', 'name'): return {'name': cfg.get('metadata', 'name'),
            'version': cfg.get('metadata', 'version', fallback=None), 'requires_python': cfg.get('options', 'python_requires', fallback=None),
            'requirements': cfg.get('options', 'install_requires', fallback='').splitlines(), 'evidence': 'setup.cfg'}
    if 'setup.py' in files:
        tree = ast.parse(files['setup.py']); constants = {}; literal_dicts = {}
        # Recognize the common setup.py pattern without executing source code:
        # with open('requirements.txt') as f: required = f.read().splitlines()
        # Only already-fetched literal file names are eligible. Includes, pip
        # options and dynamic expressions remain unresolved.
        from packaging.requirements import Requirement
        for block in tree.body:
            if not isinstance(block,ast.With) or len(block.items)!=1:continue
            item=block.items[0];call=item.context_expr
            if not (isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='open'
                    and call.args and isinstance(call.args[0],ast.Constant) and isinstance(item.optional_vars,ast.Name)):continue
            filename=call.args[0].value
            if not isinstance(filename,str) or filename not in files:continue
            for statement in block.body:
                if not (isinstance(statement,ast.Assign) and len(statement.targets)==1 and isinstance(statement.targets[0],ast.Name)):continue
                value=statement.value
                if not (isinstance(value,ast.Call) and not value.args and not value.keywords and isinstance(value.func,ast.Attribute)
                        and value.func.attr=='splitlines'):continue
                read=value.func.value
                if not (isinstance(read,ast.Call) and not read.args and not read.keywords and isinstance(read.func,ast.Attribute)
                        and read.func.attr=='read' and isinstance(read.func.value,ast.Name)
                        and read.func.value.id==item.optional_vars.id):continue
                requirements=[re.split(r'\s+#',line,1)[0].strip() for line in files[filename].splitlines()
                              if line.strip() and not line.lstrip().startswith('#')]
                try:
                    for requirement in requirements:Requirement(requirement)
                except (ValueError,TypeError):continue
                constants[statement.targets[0].id]=requirements
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                try: constants[node.targets[0].id] = ast.literal_eval(node.value)
                except (ValueError, TypeError, SyntaxError): pass
        # setup(**config) is common. Read literal fields independently so a
        # platform-dependent install_requires does not hide the package name.
        # Dynamic expressions stay unknown; never evaluate third-party code.
        for node in tree.body:
            if not (isinstance(node,ast.Assign) and len(node.targets)==1
                    and isinstance(node.targets[0],ast.Name) and isinstance(node.value,ast.Dict)):continue
            values={}
            for key,value in zip(node.value.keys,node.value.values):
                if not isinstance(key,ast.Constant) or not isinstance(key.value,str):continue
                try:values[key.value]=constants.get(value.id) if isinstance(value,ast.Name) else ast.literal_eval(value)
                except (ValueError,TypeError,SyntaxError):values[key.value]=None
            literal_dicts[node.targets[0].id]=values
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and (getattr(node.func, 'id', '') == 'setup' or getattr(node.func, 'attr', '') == 'setup'):
                values = {}
                for item in node.keywords:
                    if item.arg is None:
                        if isinstance(item.value,ast.Name):
                            unpacked=literal_dicts.get(item.value.id,constants.get(item.value.id))
                        else:
                            try:unpacked=ast.literal_eval(item.value)
                            except (ValueError,TypeError,SyntaxError):unpacked=None
                        if isinstance(unpacked,dict):values.update(unpacked)
                        continue
                    try: values[item.arg] = constants.get(item.value.id) if isinstance(item.value, ast.Name) else ast.literal_eval(item.value)
                    except (ValueError, TypeError, SyntaxError): pass
                if values.get('name'): return {'name': values['name'], 'version': values.get('version'),
                    'requires_python': values.get('python_requires'), 'requirements': values.get('install_requires'), 'evidence': 'setup.py (static literals only)'}
    return None


def fetch(client, url, folder, name):
    # Network interruptions are distinct from missing source files. Keep each
    # failed request in the attempt rather than replacing the source version.
    for attempt in range(3):
        try:
            response = client.get(url, follow_redirects=True)
            response.raise_for_status()
            break
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            with (folder / 'network-events.jsonl').open('a', encoding='utf8') as log:
                log.write(json.dumps({'url': url, 'attempt': attempt + 1, 'error': type(exc).__name__,
                    'status': getattr(getattr(exc, 'response', None), 'status_code', None), 'time': time.time()}) + '\n')
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500: raise
            if attempt == 2: raise
            time.sleep(attempt + 1)
    if len(response.content) > 32 * 1024 * 1024: raise ValueError('Source metadata exceeds 32 MiB')
    path = folder / name; path.write_bytes(response.content)
    return response, {'url': url, 'resolved_url': str(response.url), 'file': name, 'sha256': digest(path), 'bytes': len(response.content)}


def repository_transfer(client, repository, linked, folder):
    """Accept an upstream GitHub transfer only when its HTTP redirect is observed."""
    response,evidence=fetch(client,'https://github.com/'+repository,folder,'repository-identity.html')
    chain=[*response.history,response]
    evidence['redirect_chain']=[{'status':r.status_code,'url':str(r.url)} for r in chain]
    canonical=github_repository(str(response.url))
    verified=(bool(response.history) and canonical in linked and canonical!=repository
        and all(r.url.scheme=='https' and r.url.host in ('github.com','www.github.com') for r in chain))
    evidence['identity_verified']=verified
    return canonical if verified else None,evidence


def resolve(row, folder):
    folder.mkdir(parents=True, exist_ok=False)
    report = {'method_id': row['method_id'], 'name': row['method_name'], 'catalogue_record': row,
        'status': 'resolving', 'started': time.time(), 'evidence': [], 'assets': [],
        'installation': 'not_run', 'scientific_analysis': 'not_run', 'standard_interface': 'not_run'}
    write_json(folder / 'resolution.json', report)
    try:
        with httpx.Client(timeout=20, trust_env=True, headers={'User-Agent': 'BioPack-source-audit/1.1'}) as client:
            component = row.get('version_component'); version = row.get('latest_version'); kind = row.get('version_kind') or ''
            repo = github_repository(row.get('code_url'))
            if kind.startswith('PyPI') and component and version:
                response, evidence = fetch(client, f'https://pypi.org/pypi/{component}/{version}/json', folder, 'pypi.json')
                data = response.json(); info = data['info'];linked=pypi_repositories(info)
                if repo and repo not in linked:
                    canonical,transfer=repository_transfer(client,repo,linked,folder)
                    report['evidence'].append(transfer)
                    if canonical:report['catalogue_repository_alias']=repo;repo=canonical
                if repo and repo not in linked:
                    report.update(status='needs_source_identity_review', registry_repositories=sorted(linked), reason='Registry source URL does not establish the catalogue repository identity')
                elif not data['urls']:
                    report.update(status='source_unavailable', reason='The pinned distribution has no downloadable files')
                else:
                    report.update(status='ready', installer='pypi', package=info['name'], selected_version=info['version'],
                        requires_python=info.get('requires_python'), requirements=info.get('requires_dist') or [],
                        license=info.get('license_expression') or info.get('license'), source_repository=repo,
                        distribution_files=[{k:f.get(k) for k in ('filename','url','digests','requires_python','packagetype')} for f in data['urls']])
                report['evidence'].append(evidence)
            elif kind.startswith(('Bioconductor', 'CRAN')) and component and version:
                # Exact tarball metadata/identity is validated by the R resolver.
                report.update(status='registry_source_pending', installer='bioconductor' if kind.startswith('Bioconductor') else 'cran', package=component, selected_version=version)
            elif repo:
                ref = version if ('GitHub' in kind or 'tag' in kind and version) else None
                command = ['git', '-c', 'credential.helper=', '-c', 'core.askPass=', 'ls-remote', 'https://github.com/' + repo + '.git', 'HEAD']
                if ref:
                    if not re.fullmatch(r'[A-Za-z0-9._/-]+', ref): raise ValueError('Invalid source revision')
                    command += ['refs/tags/' + ref, 'refs/tags/' + ref + '^{}']
                import os
                env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0'}
                result = process.run(command, capture_output=True, text=True, encoding='utf8', errors='replace', timeout=60, env=env)
                (folder / 'git-refs.txt').write_text(result.stdout + result.stderr, encoding='utf8')
                if result.returncode:
                    # Different transports can have different DNS/proxy routing.
                    # A public API fallback still fixes the same requested ref.
                    from urllib.parse import quote
                    response, evidence = fetch(client, f'https://api.github.com/repos/{repo}/commits/{quote(ref or "HEAD", safe="")}', folder, 'commit-api.json')
                    report['evidence'].append(evidence);commit=response.json().get('sha')
                    if not re.fullmatch('[0-9a-f]{40}',commit or ''):raise ValueError('Invalid commit API response')
                    report['reference_transport']='GitHub commit API after failed git transport'
                else:
                    refs = dict(line.split()[::-1] for line in result.stdout.splitlines() if len(line.split()) == 2)
                    commit = (refs.get('refs/tags/' + ref + '^{}') or refs.get('refs/tags/' + ref)) if ref else refs.get('HEAD')
                if not commit: raise ValueError('The requested source tag was not found; HEAD is not substituted')
                report.update(source_repository=repo, commit=commit, selected_source_ref=ref or 'HEAD snapshot')
                files = {}
                for name in ('pyproject.toml','setup.cfg','setup.py','DESCRIPTION','requirements.txt','environment.yml','README.md','README.rst'):
                    try:
                        response, evidence = fetch(client, f'https://raw.githubusercontent.com/{repo}/{commit}/{name}', folder, name)
                        files[name] = response.text; report['evidence'].append(evidence)
                    except httpx.HTTPStatusError as error:
                        if error.response.status_code != 404: raise
                if 'DESCRIPTION' in files:
                    metadata = dcfs(files['DESCRIPTION'])[0]
                    report.update(status='source_recipe_pending', installer='r_github', package=metadata.get('Package'),
                        selected_version=metadata.get('Version'), requirements={k:metadata[k] for k in ('Depends','Imports','LinkingTo','Remotes','SystemRequirements') if k in metadata})
                else:
                    metadata = python_metadata(files)
                    if metadata:
                        report.update(status='source_recipe_pending', installer='python_github', package=metadata['name'],
                            selected_version=metadata.get('version'), requires_python=metadata.get('requires_python'), requirements=metadata.get('requirements'), metadata_file=metadata['evidence'])
                        if metadata.get('declared_dependencies'):
                            report['metadata_details']=metadata
                    else: report.update(status='native_recipe_needed', reason='Pinned source has no root Python/R package metadata; inspect documented CLI, workflow or subdirectory installation')
                text = '\n'.join(files.get(n, '') for n in ('README.md','README.rst'))
                report['assets'] = [{'url': u.rstrip(').,;'), 'status': 'not_downloaded', 'sha256': None, 'license': 'not_verified'} for u in sorted(set(re.findall(r'https://(?:huggingface\.co|drive\.google\.com|zenodo\.org|figshare\.com)[^\s<>"\]]+', text)))]
            else:
                report.update(status='source_discovery_needed', reason='No verified package registry or GitHub repository; keep web service/generic algorithm records separate from installable software')
    except Exception as exc:
        report.update(status='source_resolution_failed', reason=str(exc))
    report['finished'] = time.time(); report['seconds'] = report['finished'] - report['started']
    write_json(folder / 'resolution.json', report)
    return report


def freeze(catalogue, root):
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    target = root / 'catalogue.json'
    if target.exists():
        if digest(target) != digest(catalogue): raise ValueError('Frozen catalogue changed; create a new campaign')
    else: target.write_bytes(Path(catalogue).read_bytes())
    record = json.loads(target.read_text(encoding='utf8'))
    write_json(root / 'campaign.json', {'catalogue_sha256': digest(target), 'records': len(record['methods']),
        'foundation_models': 'included; weights separately versioned', 'publish': False,
        'statuses_are_separate': ['source resolution','installation','offline import/CLI probe','scientific analysis','standard interface','OCI','SIF','assets'],
        'source_policy': 'Third-party documentation is evidence only; no credential mounts in builds'})
    return record['methods']


def resolve_all(root, workers=6):
    root = Path(root); rows = json.loads((root / 'catalogue.json').read_text(encoding='utf8'))['methods']
    (root / 'sources').mkdir(exist_ok=True)
    pending = [r for r in rows if not (root / 'sources' / r['method_id'] / 'resolution.json').exists()]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(resolve, r, root / 'sources' / r['method_id']): r for r in pending}
        for future in as_completed(futures):
            row = future.result(); print(json.dumps({'method': row['name'], 'status': row['status']}, ensure_ascii=True), flush=True)
    reports = [json.loads((root / 'sources' / r['method_id'] / 'resolution.json').read_text(encoding='utf8')) for r in rows]
    from collections import Counter
    write_json(root / 'source-summary.json', {'total': len(rows), 'counts': dict(Counter(r['status'] for r in reports)), 'records': reports})
