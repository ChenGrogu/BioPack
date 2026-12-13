"""Install documented, unmodified source scripts that have no package metadata."""
import gzip,hashlib,io,json,re,tarfile
from pathlib import Path,PurePosixPath
from packaging.requirements import Requirement
from .oci import digest,write_json


def code_archive(source,selected,target):
    """Copy only explicitly reviewed regular source files, never model weights."""
    selected=set(selected)
    if not selected:raise ValueError('No reviewed source files')
    for name in selected:
        p=PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts or '\\' in name or not p.parts:
            raise ValueError('Unsafe source file')
        if p.suffix.lower() in ('.pt','.pth','.bin','.safetensors','.ckpt','.pkl','.h5ad','.rds','.qs','.npz','.npy'):
            raise ValueError('Weights and data must be managed as separate assets')
    records=[];seen=set()
    with tarfile.open(source,'r:gz') as original,Path(target).open('xb') as destination, \
         gzip.GzipFile(filename='',fileobj=destination,mode='wb',mtime=0) as compressed, \
         tarfile.open(fileobj=compressed,mode='w') as output:
        for item in original:
            p=PurePosixPath(item.name)
            if p.is_absolute() or '..' in p.parts or '\\' in item.name:raise ValueError('Unsafe source archive')
            relative=str(PurePosixPath(*p.parts[1:]))
            if relative not in selected:continue
            if not item.isfile() or relative in seen:raise ValueError('Selected source must be one regular file')
            seen.add(relative);data=original.extractfile(item).read()
            entry=tarfile.TarInfo(relative);entry.size=len(data);entry.mode=0o644;entry.mtime=0
            output.addfile(entry,io.BytesIO(data));records.append({'path':relative,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    if seen!=selected:raise ValueError('Reviewed source files are missing: '+str(sorted(selected-seen)))
    return {'original_archive_sha256':digest(source),'code_archive_sha256':digest(target),'files':records,
        'meaning':'Exact upstream bytes in a source-only archive; no scientific code changes'}


PYTHON_PROBE=r'''
import hashlib,importlib,json,pathlib,sys
try:
    import importlib.metadata as m
except ImportError:
    import importlib_metadata as m
config=json.loads(pathlib.Path('/opt/biopack-install/source.json').read_text())
root=pathlib.Path('/opt/biopack-method');sys.path.insert(0,str(root))
sys.path.insert(0,str(root/config.get('working_directory','.')))
for f in config['files']:
    assert hashlib.sha256((root/f['path']).read_bytes()).hexdigest()==f['sha256'], 'Scientific source file changed'
imports=[]
for name in config['modules']:
    module=importlib.import_module(name)
    location=pathlib.Path(module.__file__).resolve()
    assert root in location.parents, 'Probe imported a different distribution'
    imports.append({'module':name,'file':str(location)})
if not imports:raise RuntimeError('No actual script module checked')
print(json.dumps({'package':config['name'],'version':config['version'],'source_commit':config['commit'],
 'imports':imports,'packages':sorted([{'name':v.metadata['Name'],'version':v.version} for v in m.distributions()],key=lambda v:v['name'].lower()),
 'meaning':'Offline source-script import check; not scientific workflow qualification'}))
'''

R_INSTALL=r'''
library(jsonlite)
config <- fromJSON('/opt/biopack-install/source.json')
options(repos=BiocManager::repositories())
if (length(config$dependencies)) remotes::install_cran(config$dependencies,dependencies=NA,upgrade='never')
dir.create('/opt/biopack-method',showWarnings=FALSE)
untar('/opt/biopack-install/code.tar.gz',exdir='/opt/biopack-method')
'''

R_PROBE=r'''
library(jsonlite)
config <- fromJSON('/opt/biopack-install/source.json')
for (i in seq_len(nrow(config$files))) {
    path <- file.path('/opt/biopack-method',config$files$path[[i]])
    line <- system2('sha256sum',shQuote(path),stdout=TRUE)
    if (!length(line) || substr(line[[1]],1,64) != config$files$sha256[[i]]) stop('Scientific source file changed')
}
scope <- new.env(parent=globalenv())
for (file in config$source_files) sys.source(file.path('/opt/biopack-method',file),envir=scope)
for (name in config$functions) if (!exists(name,envir=scope,inherits=FALSE) || !is.function(get(name,envir=scope))) stop('Documented source function is unavailable')
if (!length(config$functions)) stop('No actual source function checked')
packages <- as.data.frame(installed.packages()[,c('Package','Version','LibPath')],stringsAsFactors=FALSE)
cat(toJSON(list(package=config$name,version=config$version,source_commit=config$commit,functions=config$functions,
 packages=packages,R=R.version.string,meaning='Offline source-script load check; not scientific workflow qualification'),auto_unbox=TRUE),'\n')
'''


def recipe(software,base):
    src=software['source'];spec=src['script_layout'];archive=Path(src['code_archive'])
    if digest(archive)!=src['code_archive_sha256']:raise ValueError('Reviewed source code archive changed')
    if not src.get('script_evidence') or not spec.get('entrypoints'):raise ValueError('Script installation needs documented entrypoints')
    is_r=src['installer']=='r_script';dependencies=src.get('requirements') or []
    if not isinstance(dependencies,list):raise ValueError('Explicit source dependency list required')
    config={'name':src['package'],'version':src.get('selected_version') or src['commit'],'commit':src['commit'],
        'files':src['code_manifest']['files'],'dependencies':dependencies,**spec}
    directory=spec.get('working_directory','.')
    if not isinstance(directory,str) or not re.fullmatch(r'\.|[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*',directory):
        raise ValueError('Unsafe source working directory')
    if directory!='.' and not any(f['path'].startswith(directory+'/') for f in config['files']):
        raise ValueError('Source working directory has no reviewed files')
    for module in config.get('modules',[]):
        if not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*',module):raise ValueError('Invalid import module')
    for name in config.get('functions',[]):
        if not re.fullmatch(r'[A-Za-z.][A-Za-z0-9_.]*',name):raise ValueError('Invalid R function name')
    for name in config.get('source_files',[]):
        if name not in {f['path'] for f in config['files']}:raise ValueError('Unreviewed R source file')
    files={'code.tar.gz':archive,'source.json':json.dumps(config)}
    common=[f'FROM {base}','USER root','WORKDIR /opt/biopack-install','COPY source.json ./']
    if is_r:
        if any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*',d) for d in dependencies):raise ValueError('Invalid R package dependency')
        files.update({'install.R':R_INSTALL,'probe.R':R_PROBE})
        common+=['COPY install.R probe.R ./','RUN --mount=type=bind,source=code.tar.gz,target=/opt/biopack-install/code.tar.gz Rscript install.R']
    else:
        for d in dependencies:
            if '\n' in d or '\r' in d or Requirement(d).url:raise ValueError('Unsafe script dependency')
        from .probe_support import dependencies as probe_dependencies
        files.update({'requirements.txt':'\n'.join([*dependencies,*probe_dependencies(src)])+'\n','probe.py':PYTHON_PROBE})
        common+=['ENV PYTHONPATH="" PYTHONNOUSERSITE=1','COPY requirements.txt probe.py ./',
            'RUN python -m pip install --no-cache-dir --report install-report.json -r requirements.txt && python -m pip check',
            'RUN --mount=type=bind,source=code.tar.gz,target=/opt/biopack-install/code.tar.gz mkdir -p /opt/biopack-method && tar -xzf code.tar.gz -C /opt/biopack-method']
    common+=['ENV HOME=/tmp TMPDIR=/tmp PYTHONDONTWRITEBYTECODE=1 NUMBA_CACHE_DIR=/tmp/numba MPLCONFIGDIR=/tmp/matplotlib',
        'WORKDIR /opt/biopack-method'+('' if directory=='.' else '/'+directory),
        'USER 65532:65532','ENTRYPOINT []','CMD ["'+('Rscript' if is_r else 'python')+'"]','']
    files['Dockerfile']='\n'.join(common);return files
