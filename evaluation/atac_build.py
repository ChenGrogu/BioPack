"""Auditable developer build of two workflows in one versioned environment."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json
import shutil
import time
import argparse
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.packaging.generator import make_context

root=ROOT/'artifacts/arena-atac-20261125'
parser=argparse.ArgumentParser();parser.add_argument('--attempt',type=int,default=2);args=parser.parse_args()
out=root/f'build-{args.attempt:02d}';require(not out.exists(),'E_OUTPUT_EXISTS','Keep prior build attempts');out.mkdir()
base='sha256:f5da1c7b03a8270463742957fdffe59464b23f4e55a8050e4273e50abac0ddba'
tag='biopack/atac-base:20261125'
process.run(['docker','tag',base,tag],check=True)
require(process.check_output(['docker','image','inspect',tag,'--format','{{.Id}}'],text=True).strip()==base,'E_IMAGE','Base changed')
cid='dimensionality_reduction/atac_insertion_embedding@1.0.0'
cap={'capability_id':'signac-lsi','contract_id':cid,'entrypoint':'Signac::RunTFIDF -> Signac::RunSVD',
     'source_ids':['signac-1.14.0'],'required_assets':[],'evidence':[{'file':'R/preprocessing.R; R/dimension_reduction.R','meaning':'matrix methods with explicit preprocessing and cell embedding'}]}
generated={'adapter_python':(ROOT/'adapters/atac_embedding/adapter.py').read_text(),
           'supporting_files':[{'path':'helpers/'+name,'content':(ROOT/'adapters/atac_embedding'/name).read_text()} for name in ('signac.R','snap.py')],
           'pip_requirements':[],'apt_packages':[],'install_commands':[],'algorithm_modified':False}
sources={'sources':[{'source_id':'signac-1.14.0','original':'https://cran.r-project.org/src/contrib/Archive/Signac/Signac_1.14.0.tar.gz','snapshot_sha256':sha256(root/'sources/Signac_1.14.0.tar.gz')},
                    {'source_id':'snapatac2-2.8.0','original':'https://pypi.org/project/snapatac2/2.8.0/','snapshot_sha256':sha256(root/'sources/snapatac2-2.8.0.tar.gz')}]}
context=out/'context'
record=make_context(context,cap,generated,sources,tag,target={'platform':'linux/amd64','network_at_runtime':False})
record.update(adapter='generated_adapter:signac',adapter_version='0.1.0',version='1.14.0',origin='developer_authored_upstream_adapter',
              original_package={'name':'Signac','version':'1.14.0'},adapter_auxiliary_files=['helpers/signac.R'],status='adapted_not_validated')
snap=json.loads(json.dumps(record));snap.update(tool_id='snapatac2-spectral',adapter='generated_adapter:snap',version='2.8.0',
               original_entrypoint='snapatac2.tl.spectral',original_package={'name':'snapatac2','version':'2.8.0','environment':'/opt/snap-env'},
               adapter_auxiliary_files=['helpers/snap.py'],source={'source_ids':['snapatac2-2.8.0'],'snapshots':[sources['sources'][1]]},
               evidence=[{'file':'python/snapatac2/tools/_embedding.py','meaning':'measured count matrix to cell spectral representation'}])
records=[record,snap];write_json(context/'tools/registry.json',{'tools':records});write_json(root/'registry.json',{'tools':records})
archives=context/'source-archives';archives.mkdir()
shutil.copyfile(root/'sources/Signac_1.14.0.tar.gz',archives/'Signac_1.14.0.tar.gz')
shutil.copyfile(root/'sources/snapatac2-2.8.0.tar.gz',archives/'snapatac2-2.8.0.tar.gz')
resolution=root/'environment-resolution-02'
require(read_json(resolution/'receipt.json')['status']=='passed','E_DEPENDENCIES','Dependency resolution incomplete')
shutil.copyfile(resolution/'snap-requirements.txt',context/'snap-requirements.txt')
shutil.copyfile(resolution/'pip-resolution.json',context/'pip-resolution.json')
apt=read_json(resolution/'apt-lock.json')
docker=[f'FROM {tag}','USER 0','ENV BIOPACK_ROOT=/opt/biopack PYTHONPATH=/opt/biopack PYTHONDONTWRITEBYTECODE=1 BIOPACK_INTERFACES_FILE=/opt/biopack/interfaces/active.json',
        'WORKDIR /opt/biopack','COPY . /opt/biopack/', 'RUN ["apt-get","update"]',
        'RUN '+json.dumps(['apt-get','install','-y','--no-install-recommends',*apt]),
        'RUN ["R","CMD","INSTALL","source-archives/Signac_1.14.0.tar.gz"]',
        'RUN ["python","-m","venv","/opt/snap-env"]',
        'RUN ["/opt/snap-env/bin/python","-I","-m","pip","install","--no-cache-dir","-r","snap-requirements.txt"]',
        'RUN ["/opt/snap-env/bin/python","-I","-m","pip","check"]',
        'RUN /opt/snap-env/bin/python -I -m pip freeze --all > /opt/biopack/installed-snap-requirements.txt',
        'RUN '+json.dumps(['Rscript','--vanilla','-e','stopifnot(as.character(packageVersion("Signac"))=="1.14.0"); p<-installed.packages(); write.table(p[,c("Package","Version","LibPath")],"/opt/biopack/installed-r-packages.tsv",sep="\t",quote=FALSE,row.names=FALSE)']),
        'RUN ["python","-m","pip","check"]','USER 65532:65532','WORKDIR /work','ENV BIOPACK_TOOL=signac-lsi','ENTRYPOINT ["biotool"]']
(context/'Dockerfile').write_text('\n'.join(docker)+'\n')
write_json(context/'context-manifest.json',{'files':[{'path':p.relative_to(context).as_posix(),'sha256':sha256(p)} for p in sorted(context.rglob('*')) if p.is_file() and p.name!='context-manifest.json']})
write_json(out/'protocol.json',{'base_image_id':base,'context_manifest_sha256':sha256(context/'context-manifest.json'),
 'plan_sha256':sha256(root/'development-plan.json'),'origin':'developer-authored; not autonomous packaging','source_report':sources,
 'dependency_isolation':'two Python environments inside one shared image; R separate library; no runtime downloads'})
shutil.copyfile(__file__,out/'driver.py')
write_json(out/'repair.json',{'previous_attempt':'build-01','kind':'installation_and_process_isolation',
 'reason':'inherited PYTHONPATH exposes BioPack metadata to the nested Python environment',
 'change':'Python -I for nested pip, metadata inventory, adapter and direct reference',
 'algorithm_changed':False,'validators_changed':False,'analysis_started_before_repair':False})
image='biopack/atac-development:20261125'
cmd=['docker','build','--progress','plain','--tag',image,str(context)]
t=time.monotonic()
with (out/'build.log').open('w',encoding='utf8') as log:
    completed=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=2400)
receipt={'status':'passed' if not completed.returncode else 'failed','returncode':completed.returncode,
         'elapsed_seconds':time.monotonic()-t,'command':cmd,'image_tag':image}
if not completed.returncode:
    inspect=json.loads(process.check_output(['docker','image','inspect',image],text=True))[0]
    receipt.update(image_id=inspect['Id'],image_size_bytes=inspect['Size'])
write_json(out/'receipt.json',receipt)
print(receipt)
raise SystemExit(completed.returncode)
