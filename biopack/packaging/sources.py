from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import urllib.parse
import urllib.request
import yaml
from biopack.common import BioPackError,require,sha256,write_json,resolve

ALLOWED_TEXT={'.ipynb','.qmd','.py','.pyx','.pxd','.pxi','.R','.r','.Rmd','.Rd','.md','.rst','.txt','.toml','.yaml','.yml','.json','.cfg','.ini','.sh','.c','.cpp','.h','.f','.f90','.in'}
EXCLUDED={'.git','.venv','node_modules','__pycache__','.env','.ssh','.aws','.codex','.biopack',
          '.codebuddy','.codebuddy.json','.workbuddy','.workbuddy.json','model-credentials','model-settings.json','connection.json',
          '.biopack-remote','.biopack-workspace','studio-targets.json','studio-targets.tmp'}
ASSET_SUFFIXES={'.rda','.rdata','.rds','.h5','.h5ad','.pkl','.pt','.pth','.feather','.parquet'}
SOURCE_NAMES={'Dockerfile','LICENSE','Makefile','GNUmakefile','NAMESPACE','DESCRIPTION',
              'Makevars','Makevars.win','Makevars.ucrt','configure','configure.ac',
              'configure.win','configure.in','cleanup','cleanup.win','install-sh',
              'config.sub','config.guess','meson.build','meson_options.txt',
              'CMakeLists.txt','MANIFEST','renv.lock','uv.lock','poetry.lock','Cargo.lock'}

def safe_url(url):
    parsed=urllib.parse.urlparse(url)
    require(parsed.scheme=='https' and parsed.hostname and not parsed.username and not parsed.password,'E_SOURCE','Only credential-free HTTPS source URLs accepted')
    return url

def download(url,path,limit=50_000_000):
    safe_url(url)
    request=urllib.request.Request(url,headers={'User-Agent':'BioPack/0.2 source resolver'})
    total=0
    with urllib.request.urlopen(request,timeout=45) as response,Path(path).open('wb') as stream:
        safe_url(response.url)
        while chunk:=response.read(65536):
            total+=len(chunk); require(total<=limit,'E_SOURCE_BUDGET','Source download exceeds budget'); stream.write(chunk)

def extract_pdf(path):
    from pypdf import PdfReader
    pdf=PdfReader(path)
    require(not pdf.is_encrypted,'E_PDF','Encrypted PDF needs user-supplied decrypted source')
    require(len(pdf.pages)<=500,'E_SOURCE_BUDGET','PDF exceeds 500 pages')
    pages=[]; links=set()
    for i,page in enumerate(pdf.pages):
        text=page.extract_text() or ''; pages.append({'page':i+1,'text':text})
        links.update(re.findall(r'https://[^\s<>\[\]"\)]+',text))
        for annotation in page.get('/Annots',[]):
            action=annotation.get_object().get('/A',{})
            if action.get('/URI'): links.add(str(action['/URI']))
    return {'pages':pages,'links':sorted(links),'extraction':'pypdf','needs_ocr':sum(len(x['text'].strip()) for x in pages)<100}

def snapshot_tree(source,destination,max_bytes=100_000_000):
    source=Path(source).resolve(); files=[]; total=0
    require(source.is_dir(),'E_SOURCE',f'Source directory absent: {source}')
    for path in sorted(source.rglob('*')):
        relative=path.relative_to(source)
        if any(p.lower() in EXCLUDED for p in relative.parts) or path.is_symlink() or not path.is_file(): continue
        # Never include credentials, local data or binary model weights in a code snapshot.
        if path.suffix not in ALLOWED_TEXT and path.name not in SOURCE_NAMES: continue
        if any(w in path.name.lower() for w in ('credential','secret','token','id_rsa')): continue
        total+=path.stat().st_size; require(total<=max_bytes,'E_SOURCE_BUDGET','Repository snapshot exceeds byte budget')
        target=destination/relative; target.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(path,target)
        files.append({'path':relative.as_posix(),'sha256':sha256(target),'size':target.stat().st_size})
    require(files,'E_SOURCE','No source files found')
    return files

def repository_host(url):
    safe_url(url)
    parsed=urllib.parse.urlparse(url)
    parts=parsed.path.strip('/').split('/')
    github=parsed.netloc=='github.com' and len(parts)==2
    bioconductor=parsed.netloc=='git.bioconductor.org' and len(parts)==2 and parts[0]=='packages'
    require((github or bioconductor) and not parsed.query and not parsed.fragment
            and not parsed.path.endswith('/') and all(re.fullmatch(r'[A-Za-z0-9_.-]+',p) and p not in ('.','..') for p in parts),
            'E_SOURCE','Expected an explicit GitHub or official Bioconductor package repository root')
    return parsed.hostname


def git_checkout(url,revision,folder,log):
    host=repository_host(url)
    require(isinstance(revision,str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_./-]*',revision)
            and '..' not in revision and not revision.endswith('/'),'E_SOURCE','Invalid revision')
    env={**__import__('os').environ,'GIT_TERMINAL_PROMPT':'0','GIT_CONFIG_NOSYSTEM':'1'}
    with log.open('w',encoding='utf-8') as stream:
        def execute(command):
            subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT,check=True,timeout=180,env=env)
        execute(["git","-c","core.hooksPath=/dev/null","init",str(folder)])
        execute(['git','-C',str(folder),'remote','add','origin',url])
        selected='FETCH_HEAD'
        try:execute(['git','-C',str(folder),'-c','protocol.file.allow=never','fetch','--depth','1','origin',revision])
        except subprocess.CalledProcessError:
            # Bioconductor can refuse a reachable historical SHA as an unadvertised
            # object. Fetch bounded public branch history, never substitute HEAD.
            if host!='git.bioconductor.org' or not re.fullmatch('[0-9a-f]{40}',revision):raise
            for depth in (128,512):
                execute(['git','-C',str(folder),'-c','protocol.file.allow=never','fetch','--depth',str(depth),'origin','+refs/heads/*:refs/remotes/origin/*'])
                found=subprocess.run(['git','-C',str(folder),'cat-file','-e',revision+'^{commit}'],stdout=stream,stderr=subprocess.STDOUT,env=env,timeout=30)
                if found.returncode==0:break
            require(found.returncode==0,'E_SOURCE','Historical commit absent within bounded official branch history; supply a verified local snapshot')
            selected=revision
        execute(['git','-C',str(folder),'-c','core.hooksPath=/dev/null','checkout','--detach',selected])
    return subprocess.check_output(['git','-C',str(folder),'rev-parse','HEAD'],text=True).strip()

def archive_checkout(url,revision,folder):
    """Official archive fallback, resolved to an immutable commit first."""
    require(repository_host(url)=='github.com','E_SOURCE','Commit archive fallback is available only for GitHub')
    name=urllib.parse.urlparse(safe_url(url)).path.strip('/').removesuffix('.git')
    metadata=folder.parent/'commit.json'
    download(f'https://api.github.com/repos/{name}/commits/{urllib.parse.quote(revision,safe="")}',metadata,limit=2_000_000)
    commit=json.loads(metadata.read_text(encoding='utf-8'))['sha']
    require(re.fullmatch('[0-9a-f]{40}',commit),'E_SOURCE','Invalid GitHub commit')
    archive=folder.parent/'source.tar.gz'; download(f'https://codeload.github.com/{name}/tar.gz/{commit}',archive,limit=100_000_000)
    folder.mkdir(parents=True,exist_ok=True); total=0; omitted=[]
    with tarfile.open(archive,'r:gz') as stream:
        for member in stream:
            path=Path(member.name)
            require(not path.is_absolute() and '..' not in path.parts,'E_SOURCE','Unsafe archive member')
            if not member.isfile() or len(path.parts)<2: continue
            relative=Path(*path.parts[1:]); total+=member.size
            require(total<=250_000_000,'E_SOURCE_BUDGET','Expanded source exceeds budget')
            # Extract only material used by the existing code/asset inventory.
            # In particular, rendered test images with very long filenames must
            # not prevent reading a package's actual API on Windows.
            included=(relative.suffix in ALLOWED_TEXT or relative.suffix.lower() in ASSET_SUFFIXES or relative.name in SOURCE_NAMES)
            if any(p.lower() in EXCLUDED for p in relative.parts) or not included:
                omitted.append({'path':relative.as_posix(),'size_bytes':member.size,'reason':'not_code_or_inventoried_asset'})
                continue
            dest=(folder/relative).resolve()
            require(dest.is_relative_to(folder.resolve()),'E_SOURCE','Archive member escapes snapshot')
            dest.parent.mkdir(parents=True,exist_ok=True)
            with stream.extractfile(member) as src,dest.open('wb') as out: shutil.copyfileobj(src,out)
    write_json(folder.parent/'archive-extraction.json',{'policy':'code, documentation text and inventoried assets; images and unrelated binaries remain in the original archive','omitted':omitted,'archive_sha256':sha256(archive)})
    return commit

def paper_repository_candidates(record):
    """Locate source links, not task classes. Never treat every cited package as the method."""
    candidates={}
    pattern=r'https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)'
    for page in record.get('pages',[]):
        text=page['text']
        for match in re.finditer(pattern,text):
            owner,name=match.group(1),match.group(2).rstrip('.').removesuffix('.git')
            if not name or owner.lower() in ('features','topics','settings','login','orgs'): continue
            url=f'https://github.com/{owner}/{name}'
            line_start=text.rfind('\n',0,match.start())+1
            line_end=text.find('\n',match.end()); line_end=len(text) if line_end<0 else line_end
            line=text[line_start:line_end]
            before=text[max(0,match.start()-220):match.start()]
            # Evidence must concern this link, not a broad page containing other software citations.
            strong=bool(re.search(r'this\s+paper|(?:source\s+code|our\s+(?:code|software|package)|implementation).{0,90}(?:available|https?)',line,re.I))
            strong=strong or bool(re.search(r'(?:data\s+and\s+)?code\s+availability[^\n]*(?:\n[^\n]*){0,2}$',before,re.I))
            strong=strong or bool(re.search(r'(?:is\s+available|available\s+online)\s+at\s*$',before,re.I))
            quote=text[max(line_start,match.start()-140):min(line_end,match.end()+80)]
            item=candidates.setdefault(url.lower(),{'url':url,'status':'candidate','evidence':[],'primary_link_evidence':False})
            item['primary_link_evidence'] |= strong
            item['evidence'].append({'source_id':record['source_id'],'file':'paper.pdf','page':page['page'],'quote':quote,'supports':'Paper links to repository; code identity/version still require verification'})
    return list(candidates.values())

def resource_inventory(checkout,url,commit,max_files=150):
    """Inventory bundled binary assets without loading serialized scientific objects on the host."""
    assets=[]
    for p in sorted(Path(checkout).rglob('*')):
        if p.is_symlink() or not p.is_file() or p.suffix.lower() not in ASSET_SUFFIXES: continue
        relative=p.relative_to(checkout)
        if any(part.lower() in EXCLUDED for part in relative.parts): continue
        if len(assets)>=max_files: break
        assets.append({'path':relative.as_posix(),'size_bytes':p.stat().st_size,'sha256':sha256(p),'included_in_code_snapshot':False,'semantic_compatibility':'not_verified','url':f'https://raw.githubusercontent.com/{urllib.parse.urlparse(url).path.strip("/").removesuffix(".git")}/{commit}/{urllib.parse.quote(relative.as_posix())}' if commit and url.startswith('https://github.com/') else None})
    return assets

def resolve_sources(manifest,output,policy=None):
    manifest=Path(manifest).resolve(); output=Path(output); output.mkdir(parents=True,exist_ok=True)
    config=yaml.safe_load(manifest.read_text(encoding='utf-8'))
    require(isinstance(config,dict) and isinstance(config.get('sources'),list) and config['sources'],'E_SOURCE','Nonempty sources list required')
    # Only source-discovery policy may be supplied by controller configuration.
    # Credentials, model configuration and hidden evaluation inputs never enter it.
    policy=policy or {}
    if 'method_knowledge' in policy:
        config['method_knowledge']={**config.get('method_knowledge',{}),**policy['method_knowledge']}
    if 'follow_paper_repositories' in policy:config['follow_paper_repositories']=policy['follow_paper_repositories']
    require(len(config['sources'])<=12,'E_SOURCE_BUDGET','At most 12 sources per job')
    records=[]; used=set(); pending=list(config['sources']); discoveries=[];knowledge_links=[]
    def repository_key(location):
        return location.rstrip('/.').removesuffix('.git').lower() if isinstance(location,str) else ''
    known={repository_key(s.get('url',s.get('path',''))):s.get('id',f'source{i}') for i,s in enumerate(pending)}
    for index,source in enumerate(pending):
        sid=source.get('id',f'source{index}')
        require(re.fullmatch('[A-Za-z0-9_-]+',sid) and sid not in used,'E_SOURCE','Source IDs must be unique and path-safe'); used.add(sid)
        folder=output/sid; folder.mkdir(exist_ok=False)
        record={'source_id':sid,'status':'resolved','relationships_declared':source.get('relationships',[]),'warnings':[]}
        if source.get('knowledge_match'):record['knowledge_match']=source['knowledge_match']
        if source.get('discovered_from'):
            record['discovered_from']=source['discovered_from']
            record['warnings'].append('Repository follows an explicit paper version through verified official tag metadata; full paper environment still requires validation.' if source.get('knowledge_match') else 'Repository followed from literal paper code-link evidence. HEAD is pinned now; equivalence to the paper-era revision is not asserted.')
        try:
            location=source.get('url',source.get('path')); require(isinstance(location,str),'E_SOURCE','Missing source URL/path')
            kind=source.get('kind') or ('pdf' if location.lower().endswith('.pdf') else 'repository' if 'github.com/' in location or location.startswith('https://git.bioconductor.org/packages/') or resolve(manifest.parent,location).is_dir() else 'document')
            record.update(kind=kind,original=location,requested_revision=source.get('revision',source.get('version','HEAD')))
            if kind=='repository':
                if location.startswith('https://'):
                    checkout=folder/'checkout'
                    try:
                        if source.get('transport')=='archive':
                            commit=archive_checkout(location,record['requested_revision'],checkout); record['transport']='github_commit_archive'
                        else:
                            commit=git_checkout(location,record['requested_revision'],checkout,folder/'fetch.log'); record['transport']='git'
                    except (subprocess.SubprocessError,OSError) as exc:
                        if repository_host(location)!='github.com':raise
                        record['warnings'].append('Git failed; official archive fallback: '+str(exc))
                        checkout=folder/'archive-checkout'; commit=archive_checkout(location,record['requested_revision'],checkout); record['transport']='github_commit_archive'
                    record['commit']=commit
                else:
                    checkout=resolve(manifest.parent,location); record['commit']=None
                    record['warnings'].append('Local source snapshot; Git ancestry not asserted')
                tree=folder/'source'; tree.mkdir(); files=snapshot_tree(checkout,tree); record['files']=files
                record['snapshot_sha256']=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
                record['bundled_resource_inventory']=resource_inventory(checkout,location,record['commit'])
                includes=source.get('include',[])
                record['evidence_selection']='manifest_includes' if includes else 'initial_heuristic'
                candidates=[f for f in files if not includes or any(Path(f['path']).match(pattern) for pattern in includes)]
                candidates.sort(key=lambda f:(0 if Path(f['path']).name.lower() in ('readme.md','pyproject.toml','setup.py','requirements.txt','environment.yml','description') else 1,f['size']))
                text=[]; remaining=160000
                for f in candidates[:80]:
                    if Path(f['path']).suffix == '.ipynb':
                        from .notebooks import notebook_evidence
                        try:
                            cells=notebook_evidence(tree/f['path'],f['path'],min(remaining,35000))
                            text.extend(cells); remaining-=sum(len(c['text']) for c in cells)
                        except BioPackError as exc:
                            record['warnings'].append(f'{exc.code}: {exc}. Raw notebook retained; other source evidence remains available.')
                        continue
                    content=(tree/f['path']).read_text(encoding='utf-8',errors='replace'); content=content[:min(remaining,35000)]
                    if not content: break
                    text.append({'file':f['path'],'sha256':f['sha256'],'text':content,'truncated':len(content)<f['size']}); remaining-=len(content)
                record['evidence']=text; record['source_dir']=str(tree.resolve())
            else:
                target=folder/('paper.pdf' if kind=='pdf' else 'document.txt')
                if location.startswith('https://'): download(location,target)
                else: shutil.copyfile(resolve(manifest.parent,location),target)
                record['snapshot_sha256']=sha256(target)
                if kind=='pdf':
                    record.update(extract_pdf(target)); record['evidence']=[{'file':'paper.pdf','page':p['page'],'text':p['text'][:12000]} for p in record['pages']][:60]
                    settings=config.get('method_knowledge',{})
                    if settings.get('enabled',True):
                        from biopack.packaging.knowledge import link_paper
                        custom=None
                        if settings.get('catalog_file'):
                            custom=json.loads(resolve(manifest.parent,settings['catalog_file']).read_text(encoding='utf8'))
                            require(isinstance(custom.get('methods'),list),'E_KNOWLEDGE','Knowledge file needs a methods list')
                        linked=link_paper(record,folder/'knowledge',settings,config.get('goal',''),custom)
                        record['method_knowledge']=linked;knowledge_links.append(linked)
                        write_json(folder/'method-knowledge.json',linked)
                        for item in linked['methods']:
                            if item['repository_status']!='release_resolved':continue
                            release=item['resolved'];key=repository_key(release['repository'])
                            if key in known:
                                item.update(repository_status='already_supplied',repository_source_id=known[key]);continue
                            if not settings.get('follow_repositories',config.get('follow_paper_repositories',True)):
                                item.update(repository_status='not_followed',reason='Knowledge repository following disabled by explicit policy');continue
                            if len(pending)>=12:
                                item.update(repository_status='not_followed',reason='Total source budget reached');continue
                            new_id=f'{sid}_kb_{item["method_id"].removeprefix("M-")}'
                            link={'method_id':item['method_id'],'method_name':item['method_name'],'paper_source_id':sid,
                                  'paper_version':item['paper_versions'][0],'paper_evidence':item['evidence'],
                                  'catalog_version':linked['catalog']['version'],'latest_catalog_version':item['latest_version'],
                                  'installation':release['installation'],'versioned_source_docs':release['versioned_source_docs'],
                                  'runtime_version_claims':[claim for claim in linked['runtime_version_claims'] if any(claim['page']==e['page'] and claim['quote'] in e['quote'] for e in item['evidence'] if e.get('paper_version'))]}
                            pending.append({'id':new_id,'kind':'repository','url':release['repository'],'revision':release['commit'],'transport':'archive',
                                            'knowledge_match':link,'discovered_from':{'paper_source_id':sid,'kind':'knowledge_method','evidence':item['evidence']}})
                            known[key]=new_id;item.update(repository_status='scheduled',repository_source_id=new_id)
                    for candidate in paper_repository_candidates(record):
                        candidate['paper_source_id']=sid
                        key=repository_key(candidate['url'])
                        if key in known:
                            candidate.update(status='already_supplied',repository_source_id=known[key])
                        elif not candidate['primary_link_evidence']:
                            candidate.update(status='not_followed',reason='Cited dependency or ambiguous link; no primary implementation evidence')
                        elif not config.get('follow_paper_repositories',True):
                            candidate.update(status='not_followed',reason='Automatic paper repository following disabled')
                        elif len(pending)>=12 or sum(bool(s.get('discovered_from')) for s in pending)>=4:
                            candidate.update(status='not_followed',reason='Bounded source-following budget reached')
                        else:
                            new_id=f'{sid}_repo_{hashlib.sha256(key.encode()).hexdigest()[:8]}'
                            pending.append({'id':new_id,'kind':'repository','url':candidate['url'],'revision':'HEAD','transport':'archive','discovered_from':{'paper_source_id':sid,'evidence':candidate['evidence']}})
                            known[key]=new_id
                            candidate.update(status='scheduled',repository_source_id=new_id)
                        discoveries.append(candidate)
                else: record['evidence']=[{'file':'document.txt','text':target.read_text(encoding='utf-8',errors='replace')[:100000]}]
            write_json(folder/'source.json',record)
        except Exception as exc:
            record.update(status='failed',error={'code':getattr(exc,'code','E_SOURCE'),'message':str(exc)})
            write_json(folder/'source.json',record)
        records.append(record)
    # Mere co-submission is never a claim of shared implementation.
    relationships=[{'from':a['source_id'],'to':b['source_id'],'relation':'unresolved','evidence':[]} for i,a in enumerate(records) for b in records[i+1:]]
    for item in discoveries:
        if item['status']=='scheduled':
            source=next(s for s in records if s['source_id']==item['repository_source_id'])
            item['status']='resolved' if source['status']=='resolved' else 'fetch_failed'
            item['commit']=source.get('commit')
            if source.get('error'): item['error']=source['error']
    for linked in knowledge_links:
        for item in linked['methods']:
            if item['repository_status']=='scheduled':
                resolved=next(s for s in records if s['source_id']==item['repository_source_id'])
                item.update(repository_status='resolved' if resolved['status']=='resolved' else 'fetch_failed',resolved_commit=resolved.get('commit'))
            elif item['repository_status']=='already_supplied':
                supplied=next(s for s in records if s['source_id']==item['repository_source_id'])
                release=item['resolved']
                if supplied.get('commit')!=release['commit']:
                    conflict={'status':'conflict','paper_version':item['paper_versions'][0],'expected_commit':release['commit'],'actual_commit':supplied.get('commit'),'paper_source_id':linked['paper_source_id']}
                    supplied.setdefault('paper_version_conflicts',[]).append(conflict)
                    item.update(version_alignment='supplied_revision_conflict',error=conflict)
                else:
                    supplied['knowledge_match']={'method_id':item['method_id'],'method_name':item['method_name'],'paper_source_id':linked['paper_source_id'],'paper_version':item['paper_versions'][0],'paper_evidence':item['evidence'],'installation':release['installation'],'versioned_source_docs':release['versioned_source_docs'],'runtime_version_claims':[c for c in linked['runtime_version_claims'] if any(c['page']==e['page'] and c['quote'] in e['quote'] for e in item['evidence'] if e.get('paper_version'))]}
        write_json(output/linked['paper_source_id']/'method-knowledge.json',linked)
    for record in records:write_json(output/record['source_id']/'source.json',record)
    report={'version':'0.5.0','sources':records,'relationships':relationships,'repository_discovery':discoveries,'method_knowledge':knowledge_links,'policy':'Untrusted evidence; bounded literal code-link and verified knowledge release following; no code executed during discovery'}
    write_json(output/'sources.json',report); return report,config
