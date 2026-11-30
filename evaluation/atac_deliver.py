"""Deliver and register only evidence-backed ATAC development workflows."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require,contract
from biopack.packaging.controller import convert_sif
from biopack.packaging.delivery import prepare_delivery
from biopack.packaging.environments import probe,inventory_code
from biopack.registry import register_bundle
from biopack.interfaces.registry import schema_value
from atac_round import protocol,ROOT_RUN
from atac_compare import compare

def export(root):
    p=protocol(root)
    require(read_json(root/'reference-accepted-02.json')['status']=='passed','E_REFERENCE','Reference checks incomplete')
    out=root/'delivery';out.mkdir(exist_ok=True)
    helpers=read_json(ROOT/'artifacts/arena-annotation-recovery-20261125/sif-helpers.json')
    return convert_sif(p['image_id'],out,{'sif_builder_image':helpers['apptainer'],'sif_tmpfs_mb':8192,'build_timeout_seconds':1200})

def bundles(root):
    p=protocol(root);delivery=root/'delivery'
    docker=read_json(root/'docker-attempt-01/report.json');reference=read_json(root/'reference-accepted-02.json');sif=read_json(root/'sif-attempt-01/report.json')
    require(all(r['status']=='passed' for r in (docker,reference,sif)),'E_VALIDATION','Do not register incomplete analyses')
    inventory=probe(p['image_id'])
    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--tmpfs','/tmp:rw,size=64m',
         '-e','HOME=/tmp','--entrypoint','/opt/snap-env/bin/python',p['image_id'],'-I','-c',inventory_code()]
    measured=process.run(cmd,capture_output=True,text=True,timeout=90)
    require(measured.returncode==0,'E_INVENTORY',measured.stderr[-1000:])
    nested=json.loads(measured.stdout)
    require(nested['python_packages'].get('snapatac2')=='2.8.0','E_INVENTORY','Snap environment version differs')
    require('biopack-rna-atac' not in nested['python_packages'],'E_ENVIRONMENT','Protocol metadata leaked into isolated environment')
    inventory['additional_python_environments']={'/opt/snap-env':nested}
    inventory['additional_environment_indexing']='Measured here; current generic reuse matcher indexes primary Python only. Do not claim automatic Snap venv reuse.'
    write_json(delivery/'software-inventory.json',inventory)
    spec=contract('dimensionality_reduction/atac_insertion_embedding@1.0.0')
    write_json(delivery/'interface.json',spec)
    for relative in ('task_specs/dimensionality_reduction/atac_insertion_embedding','examples/atac-insertions'):
        shutil.copytree(ROOT/relative,delivery/relative,dirs_exist_ok=True)
    for relative in ('task_specs/protocol.schema.json','data_types/atac_insertion_counts.schema.json'):
        target=delivery/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/relative,target)
    data=delivery/'validation-inputs';data.mkdir(exist_ok=True)
    for req in map(Path,p['datasets']):shutil.copytree(req.parent,data/req.parent.name,dirs_exist_ok=True)
    # The web library discovers top-level example requests. Keep bytes unchanged.
    shutil.copyfile(data/'atac_pbmc_500_nextgem/request.json',data/'pbmc.json')
    shutil.copyfile(data/'atac_pbmc_500_nextgem/counts.h5ad',data/'counts.h5ad')
    artifacts=read_json(delivery/'image-artifacts.json');rows=[]
    for tool,name in zip(p['tools'],('signac','snapatac2')):
        bundle={'bundle_version':'1.0.0','tool':tool,'contract_id':tool['contract_id'],'image_id':p['image_id'],'assets':[],
          'artifacts':artifacts,'build_target':{'os':'linux','architecture':'amd64','device':'cpu','offline':True},
          'software_inventory':inventory,'interface_configuration':{'version':'1.0.0','mode':'defaults','contracts':[]},
          'validation':{'interface_and_execution':'passed','scientific_fidelity':'passed','docker':'passed','apptainer':'passed','singularity':'passed',
                        'data_kind':'public_real_small_subset',
                        'request_count':2,'request_hashes':[sha256(Path(q)) for q in p['datasets']],
                        'scope':'128-cell 4000-region subsets from human PBMC and mouse brain; one seed',
                        'runtime_scope':'Docker in WSL; native SIF inside non-root offline Linux Docker helpers; direct host/HPC not_run'},
          'generation':{'provider':'developer','model':None,'model_calls':0,'model_cost':None,
                        'adapter_sha256':sha256(ROOT/'adapters/atac_embedding/adapter.py'),
                        'human_modifications':['Developer-authored adapter and scientific interface','Compiler installation and isolated Python invocation repair; algorithms unchanged','New direct Snap reference attempt with exact sparse int32-to-float64 conversion; first frozen script/failures retained']},
          'frozen_protocol_sha256':sha256(root/'analysis-protocol.json')}
        path=delivery/(name+'.bundle.json');require(not path.exists(),'E_OUTPUT_EXISTS','Keep bundle versions');write_json(path,bundle)
        prepare_delivery(path);shutil.copyfile(delivery/'delivery.json',delivery/(name+'.delivery.json'))
        rows.append(register_bundle(path))
    (delivery/'README.md').write_text('''# ATAC 同接口开发实验包

Signac 1.14.0 LSI 与 SnapATAC2 2.8.0 spectral 共用一份 image.docker.tar 和一份原生 image.sif。
Linux amd64 CPU，分析断网、非 root；镜像内部包含固定程序，不调用大模型。
保留本目录全部文件；宿主只需 Python 3.11+ 标准库和所选容器运行时。

```bash
python3 run.py --bundle signac.bundle.json --request validation-inputs/atac_pbmc_500_nextgem/request.json --runtime docker --output results/signac
python3 run.py --bundle snapatac2.bundle.json --request validation-inputs/atac_pbmc_500_nextgem/request.json --runtime docker --output results/snapatac2
python3 run.py --bundle signac.bundle.json --request validation-inputs/atac_pbmc_500_nextgem/request.json --runtime apptainer --output results/signac-sif
python3 run.py --bundle snapatac2.bundle.json --request validation-inputs/atac_pbmc_500_nextgem/request.json --runtime singularity --output results/snapatac2-ce
```

新输出目录必须为空。请求和输入完全相同，只有 bundle 改变。输出 embedding.h5ad、result.json、provenance.json 和 logs/。
计数必须是原始插入位点计数，有固定区域身份、组装、计数来源和版本。不能将 fragments、二值、TF–IDF 或 gene activity 改名提交。
详情见 interface.json；软件版本含主 Python、R、系统包和 /opt/snap-env 的独立清单。
当前通用环境匹配器只索引主 Python 环境，不能据此承诺自动复用嵌套 Snap 环境。

两种 SIF 运行时的证据来自非 root、离线 Docker Linux helper；未验证目标 HPC 策略。目标必须允许所用网络隔离和资源限制。
这是两个真实小数据集、单种子的开发实验，没有独立细胞标签准确率、全包覆盖或自动保留集成功声明。
''',encoding='utf8')
    write_json(root/'registration.json',{'status':'passed','rows':rows})
    return {'status':'passed','registered':len(rows)}

def standalone(root):
    p=protocol(root);delivery=root/'delivery';out=root/'standalone-check-01';require(not out.exists(),'E_OUTPUT_EXISTS','Keep standalone checks');out.mkdir()
    rows=[]
    for method,tool in [('signac','signac-lsi'),('snapatac2','snapatac2-spectral')]:
        dest=out/method;dest.mkdir()
        cmd=['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec','python3',
             process.linux_path(delivery/'run.py'),'--bundle',process.linux_path(delivery/(method+'.bundle.json')),
             '--request',process.linux_path(delivery/'validation-inputs/atac_pbmc_500_nextgem/request.json'),
             '--output',process.linux_path(dest/'results'),'--runtime','docker']
        start=time.monotonic();row={'tool':tool,'command':cmd,'status':'not_run'}
        try:
            with (dest/'runtime.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            row['returncode']=r.returncode;require(r.returncode==0,'E_RUNTIME','Standalone failed')
            reference=next(r['output'] for r in read_json(root/'reference-accepted-02.json')['runs'] if r['tool']==tool and r['dataset']=='atac_pbmc_500_nextgem')
            row['comparison']=compare(dest/'results',reference);row['status']='passed'
        except Exception as exc:row.update(status='failed',error=str(exc),code=getattr(exc,'code','E_EXECUTION'))
        row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
    result={'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','runs':rows,'independent_fits_added':0}
    write_json(out/'report.json',result);return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['export','bundles','standalone']);args=parser.parse_args()
    result=globals()[args.phase](ROOT_RUN);print({k:v for k,v in result.items() if k!='runs'})
