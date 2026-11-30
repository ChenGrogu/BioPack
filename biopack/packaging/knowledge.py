"""Evidence-linked literature lookup; a latest release is never a paper version.

This module indexes text, verifies official release endpoints and records provenance.
It never imports a repository, runs installation instructions, or guesses a commit
from publication time. Model-based capability assessment still happens afterwards.
"""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse,quote
from packaging.utils import canonicalize_name
from biopack.common import require,write_json,sha256
from biopack.advisor.knowledge import knowledge,metadata

VERSION=r'(\d+\.\d+(?:\.\d+)?(?:[a-z]+\d*)?)'
RUNTIME_NAMES={'numpy':'numpy','pandas':'pandas','scipy':'scipy','anndata':'anndata',
               'scikit-learn':'scikit-learn','matplotlib':'matplotlib','Python':'python','R':'r'}
USE=re.compile(r'\b(?:used|using|utili[sz]ed|performed|processed|implemented|imported|normalized|analysed|analyzed|calculated|computed|identified|generated|employed)\b|使用|采用|分析',re.I)

def pattern(name):
    # Citations can be joined to a name by PDF extraction (Scanpy70, Scrublet71).
    return re.compile(r'(?<![\w])'+re.escape(name)+r'(?![A-Za-z_]|[0-9]+[A-Za-z_])',re.I)

def version_after(text,end,strict=False):
    suffix=text[end:end+110]
    marked=re.search(r'\b(?:version\s*|v\s*[.=]?\s*)'+VERSION,suffix,re.I)
    direct=re.match(r'\s*[(:]?\s*'+VERSION,suffix)
    match=marked or direct
    if not match:return None
    # A following package name must not lend its version to this method.
    prefix=suffix[:match.start()]
    if strict and re.search(r'[^\s()\[\]:]',prefix):return None
    if re.search(r'[,;]|\b(?:pandas|numpy|scipy|anndata|scanpy|seurat|scrublet|python)\b',prefix,re.I):return None
    return {'version':match.group(1),'end':end+match.end()}

def mention_records(record,catalogue=None):
    catalogue=catalogue or knowledge();matches=[]
    pages=record.get('pages') or [{'page':None,'text':e.get('text','')} for e in record.get('evidence',[])]
    regions=[];reference_mode=False
    for page in pages:
        switches=[(0,reference_mode)]
        for heading in re.finditer(r'(?im)^\s*(References|Bibliography|(?:Materials\s+and\s+)?Methods)\s*$',page['text']):
            reference_mode=heading[1].lower() in ('references','bibliography');switches.append((heading.start(),reference_mode))
        regions.append(switches)
    for method in catalogue['methods']:
        require(re.fullmatch(r'M-[A-Za-z0-9_-]{1,80}',method['method_id']),'E_KNOWLEDGE','Method ID must be a safe stable identifier, not a path')
        occurrences=[]
        for page_number,page in enumerate(pages):
            text=page['text']
            aliases=sorted(set([method['method_name']]+(method.get('aliases') or [])),key=len,reverse=True)
            occupied=[]
            for alias in aliases:
                if len(alias)<3:continue
                for hit in pattern(alias).finditer(text):
                    if any(a<=hit.start()<b for a,b in occupied):continue
                    occupied.append(hit.span());version=version_after(text,hit.end())
                    start=max(0,hit.start()-220);end=min(len(text),max(hit.end()+260,(version or {}).get('end',0)))
                    context=text[start:end];in_refs=next(state for pos,state in reversed(regions[page_number]) if pos<=hit.start())
                    # Short/common words need method/software context, not capitalisation alone.
                    common=alias.lower() in {'magic','mast','star','string','snap','destiny','scope','cell','raceid','wishbone','slingshot','camera','stage','scale','portal','vision','brie','dca','clustermap','hotspot'}
                    ambiguous=common and (hit.group()!=alias or not re.search(r'package|software|toolkit|algorithm|\bv\.?\s*\d|version',context,re.I))
                    if alias.lower()=='dca' and re.search(r'decision\s+curve',context,re.I):ambiguous=True
                    # Prefer a distinct longer catalogue identifier (DESeq2 over DESeq).
                    if any(text[hit.start():].lower().startswith(other.lower()) for m in catalogue['methods'] if m['method_id']!=method['method_id'] for other in [m['method_name']]+(m.get('aliases') or []) if len(other)>len(alias) and other.lower().startswith(alias.lower())):continue
                    role='reference_only' if in_refs else 'ambiguous_name' if ambiguous else 'used_in_analysis' if USE.search(context) or version else 'mentioned'
                    occurrences.append({'source_id':record['source_id'],'file':'paper.pdf' if record.get('kind')=='pdf' else 'document.txt','page':page.get('page'),
                        'quote':context,'matched_alias':alias,'role':role,'paper_version':version['version'] if version and not in_refs and not ambiguous else None,
                        'supports':'Literal method mention and adjacent version, if present; does not establish full workflow reproducibility'})
        if not occurrences:continue
        used=[o for o in occurrences if o['role']=='used_in_analysis']
        versions=sorted({o['paper_version'] for o in used if o['paper_version']})
        matches.append({**{k:method.get(k) for k in ('method_id','method_name','code_url','official_docs_url','platform','version_component','latest_version','version_source','domains','primary_doi')},
            'role':'used_in_analysis' if used else 'reference_only' if all(o['role']=='reference_only' for o in occurrences) else 'unconfirmed_mention',
            'paper_versions':versions,'version_status':'conflicting_paper_versions' if len(versions)>1 else 'paper_version_explicit' if versions else 'paper_version_unreported',
            'evidence':sorted(occurrences,key=lambda o:(o['role']!='used_in_analysis',o['paper_version'] is None))[:4],
            'repository_status':'not_followed','version_alignment':'not_verified','installation_status':'not_run',
            'note':'Knowledge-base current version and current documentation are discovery hints, not evidence of the version used by this paper.'})
    return matches

def runtime_claims(record):
    claims=[]
    for page in record.get('pages',[]):
        text=page['text']
        for name,package in RUNTIME_NAMES.items():
            # pandasv=2.2.0 is a common PDF ligature/spacing artefact.
            regex=re.compile(r'(?<![A-Za-z_])'+re.escape(name)+r'(?=\s|[\d(v=.]|$)',re.I)
            for hit in regex.finditer(text):
                version=version_after(text,hit.end(),strict=True)
                if version:
                    claims.append({'package':package,'version':version['version'],'source_id':record['source_id'],'page':page['page'],
                                   'quote':text[max(0,hit.start()-55):min(len(text),version['end']+45)]})
    return list({(c['package'],c['version'],c['page']):c for c in claims}.values())

def repo_identity(url):
    parsed=urlparse(url or '')
    if parsed.hostname not in {'github.com','www.github.com'}:return None
    parts=parsed.path.strip('/').split('/')
    if len(parts)<2 or not all(re.fullmatch(r'[A-Za-z0-9_.-]+',p) for p in parts[:2]):return None
    return '/'.join(parts[:2]).removesuffix('.git')

def resolve_release(item,folder,fetch=None):
    """Resolve exact official tags; no HEAD fallback for a paper version claim."""
    from biopack.packaging.sources import download
    require(len(item['paper_versions'])==1,'E_PAPER_VERSION','An unambiguous paper version is required')
    fetch=fetch or download;folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    version=item['paper_versions'][0];repo=repo_identity(item['code_url'])
    require(repo,'E_KNOWLEDGE_SOURCE','Official code is not an identified GitHub repository; retain link without guessing')
    attempts=[];resolved=None
    for tag in (version,'v'+version):
        path=folder/('tag-'+tag+'.json');url=f'https://api.github.com/repos/{repo}/git/ref/tags/{quote(tag,safe="")}'
        try:
            fetch(url,path,limit=2_000_000);data=json.loads(path.read_text(encoding='utf8'));obj=data['object']
            for depth in range(3):
                if obj['type']=='commit':break
                require(obj['type']=='tag','E_PAPER_VERSION','Unsupported Git tag object')
                nested=folder/f'tag-object-{tag}-{depth}.json';fetch(f'https://api.github.com/repos/{repo}/git/tags/{obj["sha"]}',nested,limit=2_000_000)
                obj=json.loads(nested.read_text(encoding='utf8'))['object']
            require(obj['type']=='commit' and re.fullmatch(r'[0-9a-f]{40}',obj['sha']),'E_PAPER_VERSION','Tag did not resolve to an immutable commit')
            attempts.append({'tag':tag,'status':'resolved','url':url,'metadata_sha256':sha256(path)})
            resolved={'tag':tag,'commit':obj['sha'],'repository':f'https://github.com/{repo}','tag_evidence':url};break
        except Exception as exc:attempts.append({'tag':tag,'status':'failed','error':str(exc)})
    write_json(folder/'tag-resolution.json',{'attempts':attempts,'resolved':resolved})
    require(resolved,'E_PAPER_VERSION','No exact official tag found; refusing to substitute HEAD or latest')
    # PyPI metadata must identify the same official repository before it supplies install pins.
    component=item.get('version_component') or ''
    install={'status':'unverified_distribution','requirements':[],'note':'A Git tag alone does not verify the distributable package version.'}
    if 'python' in str(item.get('platform','')).lower() and re.fullmatch(r'[A-Za-z0-9_.-]+',component):
        path=folder/'pypi.json';url=f'https://pypi.org/pypi/{component}/{version}/json'
        try:
            fetch(url,path,limit=4_000_000);data=json.loads(path.read_text(encoding='utf8'));info=data['info']
            project_urls=list((info.get('project_urls') or {}).values())+[info.get('home_page') or '']
            identities=list(dict.fromkeys(repo_identity(u) for u in project_urls if repo_identity(u)))
            exact_repo=any(i.lower()==repo.lower() for i in identities)
            # Official organisations can move repositories. Verify the redirect using
            # GitHub's own repository metadata, never a guessed alias table.
            identity_checks=[]
            if not exact_repo:
                for number,identity in enumerate(identities[:3]):
                    meta=folder/f'distribution-repository-{number}.json'
                    try:
                        fetch(f'https://api.github.com/repos/{identity}',meta,limit=2_000_000)
                        canonical=json.loads(meta.read_text(encoding='utf8'))['full_name']
                        identity_checks.append({'declared':identity,'canonical':canonical,'sha256':sha256(meta)})
                        if canonical.lower()==repo.lower():exact_repo=True;break
                    except Exception as exc:identity_checks.append({'declared':identity,'error':str(exc)})
            require(exact_repo and str(info['version'])==version,'E_PAPER_VERSION','Distribution identity/version does not match the paper and official repository')
            install={'status':'verified_release_metadata','distribution':info['name'],'version':info['version'],'requirements':[f'{info["name"]}=={version}'],
                     'requires_python':info.get('requires_python'),'requires_dist':info.get('requires_dist'),
                     'metadata_url':url,'metadata_sha256':sha256(path),'repository_identity_checks':identity_checks,
                     'files':[{'filename':f['filename'],'url':f['url'],'sha256':f['digests']['sha256']} for f in data.get('urls',[])],
                     'note':'Release metadata verified; installation and runtime compatibility still require a container build.'}
        except Exception as exc:install['error']=str(exc)
    resolved['installation']=install
    resolved['versioned_source_docs']=f'https://github.com/{repo}/tree/{resolved["commit"]}'
    return resolved

def link_paper(record,folder,settings=None,goal='',catalogue=None,fetch=None):
    settings=settings or {};catalogue=catalogue or knowledge()
    matches=mention_records(record,catalogue);claims=runtime_claims(record)
    max_follow=settings.get('max_repositories',2)
    require(isinstance(max_follow,int) and 0<=max_follow<=4,'E_KNOWLEDGE_BUDGET','Knowledge repository budget must be 0..4')
    preferred=settings.get('methods',[])
    eligible=[m for m in matches if m['role']=='used_in_analysis' and len(m['paper_versions'])==1 and repo_identity(m['code_url'])]
    if preferred:eligible=[m for m in eligible if m['method_name'] in preferred or m['method_id'] in preferred]
    eligible.sort(key=lambda m:(not bool(pattern(m['method_name']).search(goal)),m['method_name'].lower()))
    for item in eligible[:max_follow] if settings.get('follow_repositories',True) else []:
        try:
            resolved=resolve_release(item,Path(folder)/item['method_id'],fetch)
            item.update(repository_status='release_resolved',version_alignment='paper_version_to_official_tag',resolved=resolved)
        except Exception as exc:item.update(repository_status='blocked',version_alignment='not_verified',error={'code':getattr(exc,'code','E_KNOWLEDGE_SOURCE'),'message':str(exc)})
    return {'version':'1.0.0','catalog':{k:catalogue.get(k) for k in ('version','as_of','source','source_sha256','collection_files')},
            'paper_source_id':record['source_id'],'paper_sha256':record.get('snapshot_sha256'),
            'methods':matches,'runtime_version_claims':claims,
            'policy':'Only explicit method-use/version evidence may follow exact official releases. Citation, format, current latest release and publication date do not prove paper versions. No source code executed.'}

def enforce_versions(capability,sources):
    """Gate a matched capability on pinned release identities, without changing its plan."""
    from packaging.requirements import Requirement
    from packaging.version import Version
    pins={canonicalize_name(Requirement(raw).name):Requirement(raw) for raw in capability['environment']['pip']}
    checks=[]
    for source in sources:
        if source['source_id'] not in capability['source_ids']:continue
        if source.get('paper_version_conflicts'):
            capability.update(status='incompatible_profile',rationale=capability['rationale']+'; supplied source revision conflicts with the paper release; select an independently aligned source.')
            checks.extend(source['paper_version_conflicts'])
        link=source.get('knowledge_match') or {};install=link.get('installation') or {}
        if install.get('status')!='verified_release_metadata':continue
        name=canonicalize_name(install['distribution']);expected=install['version'];actual=pins.get(name)
        ok=actual is not None and str(actual.specifier)=='=='+expected
        checks.append({'distribution':install['distribution'],'paper_version':expected,'source_commit':source.get('commit'),
                       'planned_requirement':str(actual) if actual else None,'status':'aligned' if ok else 'conflict','evidence':link.get('paper_evidence',[])})
        if not ok:capability.update(status='incompatible_profile',rationale=capability['rationale']+f'; paper/source requires {name}=={expected}; plan does not pin that version. Latest/current base is not a substitute.')
        grouped={}
        for claim in link.get('runtime_version_claims',[]):
            if claim['package'] in ('python','r'):continue
            grouped.setdefault(claim['package'],[]).append(claim)
        for package,claims in grouped.items():
            versions={c['version'] for c in claims}
            if len(versions)!=1:continue  # Retain ambiguity in evidence; never pick the latest.
            expected=next(iter(versions));actual=pins.get(canonicalize_name(package));ok=actual is not None and str(actual.specifier)=='=='+expected
            checks.append({'distribution':package,'paper_version':expected,'planned_requirement':str(actual) if actual else None,'status':'aligned' if ok else 'conflict','evidence':claims})
            if not ok:capability.update(status='incompatible_profile',rationale=capability['rationale']+f'; adjacent paper runtime declaration requires {package}=={expected}.')
    capability['paper_version_alignment']=checks
    return capability
