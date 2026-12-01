"""Archive the exact tested public source manifest and verify every ZIP member."""
from pathlib import Path
import hashlib
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require

base=ROOT/'artifacts/gpb-core-completion-20261129';check=base/'wheel-check-01'
report=read_json(check/'report.json');require(report['status']=='passed_candidate_install_and_full_file_checks','E_PREREQUISITE','Installed candidate checks required')
source=ROOT/'.development/gpb-0.8.4rc3';manifest=read_json(check/'source-manifest.json')
out=base/'delivery';out.mkdir(exist_ok=False);archive=out/'biopack-0.8.4rc3-source.zip'
for name,digest in manifest['files'].items():
    parts=Path(name).parts
    require(not Path(name).is_absolute() and '..' not in parts,'E_PATH','Archive source must be relative')
    require(not any(p in ('connection.json','auth.json','.env','.venv','.runtime','artifacts') or p.endswith(('.sqlite','.sqlite3','.db')) for p in parts),
        'E_SECRET','Controller/private state excluded')
    require(sha256(source/name)==digest,'E_FROZEN','Tested source changed')
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for name in sorted(manifest['files']):z.write(source/name,'biopack-0.8.4rc3/'+name)
with zipfile.ZipFile(archive) as z:
    require(len(z.infolist())==len(manifest['files']),'E_ARCHIVE','Archive member count differs')
    for name,digest in manifest['files'].items():
        require(hashlib.sha256(z.read('biopack-0.8.4rc3/'+name)).hexdigest()==digest,'E_ARCHIVE','Archive content mismatch')
wheel=Path(report['wheel'])
write_json(out/'checksums.json',dict(status='passed_archive_integrity',version='0.8.4rc3',files=len(manifest['files']),
    source_archive=dict(path=archive.name,sha256=sha256(archive),bytes=archive.stat().st_size),
    wheel=dict(path=str(wheel),sha256=sha256(wheel),bytes=wheel.stat().st_size),
    source_manifest_sha256=sha256(check/'source-manifest.json'),production_deployed=False,method_images='not_newly_built_by_this_catalogue_increment'))
print('verified archive',len(manifest['files']),sha256(archive),flush=True)
