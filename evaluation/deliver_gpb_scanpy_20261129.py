"""Create a new portable delivery from terminal evidence without editing the old bundle."""
from pathlib import Path
from datetime import datetime,timezone
import copy,json,shutil,sys,os
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc9'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import read_json,write_json,sha256,require,contract
from biopack.packaging.delivery import prepare_delivery


def main():
    base=ROOT/'artifacts/gpb-capability-execution-20261129'
    recovery=base/'scanpy-recovery-01/report.json';record=read_json(recovery)
    require(record['status']=='passed_complete_workflow_development_recovery','E_EVIDENCE','Recovery incomplete')
    comparisons=[r for r in record['runs'] if r['stage'] in ('docker_fidelity','singularity_fidelity')]
    require(len(comparisons)==4 and all(r['status']=='passed' for r in comparisons),'E_EVIDENCE','Four independent comparisons required')
    original=Path(record['bundle']);bundle=copy.deepcopy(read_json(original));old=original.parent
    out=Path('D:/BioPack/gpb-capability-study-20261129/portable-scanpy-01');out.mkdir(exist_ok=False)
    evidence=out/'evidence';evidence.mkdir()
    evidence_files={'recovery-report.json':recovery,'recovery-lock.json':base/'scanpy-recovery-01/lock.json',
                    'original-bundle.json':original,'native-reference.py':ROOT/'evaluation/gpb_capability_scanpy_reference.py',
                    'comparator-v2.py':ROOT/'evaluation/gpb_capability_scanpy_compare_v2.py'}
    for p in base.glob('scanpy-attempt-*/report.json'):evidence_files[p.parent.name+'-report.json']=p
    for name,p in evidence_files.items():
        require(p.is_file(),'E_EVIDENCE','Missing evidence: '+str(p));shutil.copyfile(p,evidence/name)
    for kind in ('docker_archive','sif'):
        info=bundle['artifacts'][kind];p=old/info['path']
        require(sha256(p)==info['sha256'],'E_CHECKSUM','Original image changed')
        shutil.copyfile(p,out/info['path'])
    for name in ('software-inventory.json','execution-plan.json','input-preflight.json','interface.json'):
        if (old/name).is_file():shutil.copyfile(old/name,out/name)
    if not (out/'interface.json').exists():write_json(out/'interface.json',contract(bundle['contract_id']))
    for name in ('task_specs','data_types','taxonomy','extensions','interfaces'):
        for p in (CORE/name).rglob('*'):
            if p.is_file() and p.suffix in ('.json','.yaml','.yml'):
                target=out/'specification'/p.relative_to(CORE);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    lock=read_json(base/'scanpy-selection-02/lock.json')
    for i,rp in enumerate(lock['requests']):
        rp=Path(rp);target=out/'examples'/str(i);target.mkdir(parents=True)
        shutil.copyfile(rp,target/'request.json')
        for descriptor in read_json(rp)['inputs'].values():
            require(not Path(descriptor['path']).is_absolute() and '..' not in Path(descriptor['path']).parts,'E_PATH','Example needs portable relative inputs')
            src=rp.parent/descriptor['path'];dst=target/descriptor['path'];dst.parent.mkdir(parents=True,exist_ok=True)
            require(sha256(src)==descriptor['sha256'],'E_CHECKSUM','Input changed');shutil.copyfile(src,dst)
    bundle['bundle_version']='1.0.1-development-recovery'
    bundle['validation'].update(scientific_fidelity='passed',singularity='passed',apptainer='not_run',
        standalone_launcher='not_run',runtime_scope='Docker and nonroot offline native SingularityCE helper; direct HPC not_run',
        data_kind='two_complete_public_captures',actual_analysis_runs=4)
    bundle['artifacts']['sif']['execution']['singularity']='passed'
    bundle['development_recovery']=dict(parent_bundle_sha256=sha256(original),
        dependency_intervention='Developer-qualified compatible installation pins before attempt05; original Scanpy source and algorithms unchanged',
        evaluator_intervention=record['manual_interventions'],first_pass_automatic_success=False,
        recovery_evidence='evidence/recovery-report.json',recovery_evidence_sha256=sha256(recovery))
    bundle['evidence_inventory']={name:sha256(p) for name,p in evidence_files.items()}
    bundle['preparation']=dict(assembled_utc=datetime.now(timezone.utc).isoformat(),new_builds=0,new_analyses=0,
        original_bundle_preserved=str(original),driver_sha256=sha256(__file__))
    write_json(out/'bundle.json',bundle);prepare_delivery(out/'bundle.json')
    with (out/'README.md').open('a',encoding='utf8') as f:
        f.write('''
## Scanpy 1.11.2 的实际范围

完整用法：原始 UMI counts → QC 指标 → 总量归一化/log1p → HVG → scale/PCA → 邻域/Leiden → UMAP → 群体 marker。
核心结果 clusters.tsv，附 analysis.h5ad 和 markers.tsv；不包含 FASTQ、训练、细胞注释或样本条件差异推断。
两份完整公开输入分别有 10,970 和 11,898 个细胞。Docker 与非 root、断网 SingularityCE helper 的四次结果均通过原方法比较；直接 HPC 和 Apptainer 尚未执行。
这是开发依赖修复及独立比较程序修复后的交付，保留此前失败，不计首次自动成功。新便携启动器的单独执行状态见 bundle.json。

在干净 Linux 的本目录运行：
```bash
python3 run.py --request examples/0/request.json --runtime docker --output results/docker-0
python3 run.py --request examples/0/request.json --runtime singularity --output results/sif-0
```
''')
    write_json(out/'checksums.json',{p.relative_to(out).as_posix():sha256(p) for p in out.rglob('*') if p.is_file()})
    report=dict(status='assembled_verified_not_standalone_executed',bundle=str(out/'bundle.json'),bundle_sha256=sha256(out/'bundle.json'),
        checksums_sha256=sha256(out/'checksums.json'),original_bundle_sha256=sha256(original),new_analyses=0,new_builds=0)
    write_json(base/'scanpy-portable-01.json',report);print(report['status'],out)


if __name__=='__main__':main()
