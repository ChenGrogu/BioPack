"""Deliver externally accepted original Full rows, with an additional Linux launch.

No source/adapter changes and no new onboarding claims. Large artifacts stay on D;
the launch uses an E metadata mirror and the already verified local Docker image.
"""
from datetime import datetime, timezone
import copy
import importlib
from pathlib import Path
import os
import shutil
import sys
import time

ORIGIN = Path(__file__).resolve().parents[1]
CONTROLLER = ORIGIN / '.development/gpb-prospective-084rc3'
sys.path.insert(0, str(CONTROLLER)); os.environ['BIOPACK_ROOT'] = str(CONTROLLER)
from biopack import process
from biopack.common import contract, read_json, write_json, sha256, require
from biopack.packaging.delivery import prepare_delivery
from biopack.packaging.environments import probe
from biopack.registry import register_bundle
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.experiment_judge import native_bulk
from evaluation.formal_portable_launcher_checks import stop_owned

BASE = ORIGIN / 'artifacts/gpb-prospective-20261129'
DEST = Path('D:/BioPack/gpb-prospective-delivery-20261129-02')


def copy_verified(source, target):
    source, target = Path(source), Path(target)
    require(not target.exists(), 'E_OUTPUT_EXISTS', 'Preserve existing delivery')
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    require(sha256(source) == sha256(target), 'E_CHECKSUM', 'Copy differs')


def export(row, case):
    verdict_path = Path(row['external_judge']); verdict = read_json(verdict_path)
    require(sha256(verdict_path) == row['external_judge_sha256'], 'E_CHECKSUM', 'Verdict changed')
    require(verdict['status'] == verdict['fidelity'] == 'passed' and verdict['budget_compliant'], 'E_ACCEPTANCE', 'External acceptance required')
    require(len(verdict['runs']) == 4 and all(r['status'] == 'passed' for r in verdict['runs']), 'E_ACCEPTANCE', 'Four original-method comparisons required')
    source = Path(row['output']); state = read_json(source / 'state.json')
    require(sha256(source / 'state.json') == verdict['attempt_state_sha256'], 'E_CHECKSUM', 'State changed')
    require(not state['human_interventions'], 'E_INTERVENTION', 'Manual adapter changes present')
    tool = copy.deepcopy(read_json(state['tool']))
    require(tool['image'] == state['image_id'] and not tool['assets'], 'E_IMAGE', 'Wrong image or undeclared asset transfer')
    folder = DEST / row['case']; folder.mkdir(parents=True, exist_ok=False)
    artifacts = copy.deepcopy(state['artifacts'])
    migration = read_json(source / 'image-storage-migration.json')
    require(migration['status'] == 'passed', 'E_ARCHIVE', 'Image migration incomplete')
    for kind in ('docker_archive', 'sif'):
        artifact = artifacts[kind]
        src = next(Path(f['path']) for f in migration['files'] if f['sha256'] == artifact['sha256'])
        require(sha256(src) == artifact['sha256'], 'E_CHECKSUM', 'Archived image changed')
        target = folder / src.name
        try: os.link(src, target); storage = 'same_volume_hardlink_not_independent_backup'
        except OSError: copy_verified(src, target); storage = 'verified_copy'
        require(sha256(target) == artifact['sha256'], 'E_CHECKSUM', 'Delivered image changed')
        artifact.update(path=target.name, storage=storage)
    for name, path in [('external-judge.json', verdict_path), ('state.json', source / 'state.json'),
                       ('tool.json', Path(state['tool'])), ('image-storage-migration.json', source / 'image-storage-migration.json')]:
        copy_verified(path, folder / 'evidence' / name)
    source_report = read_json(case['source_report'])
    for item in source_report['sources']:
        if not item.get('source_dir'): continue
        for descriptor in item.get('files', []):
            relative = Path(descriptor['path'])
            if relative.name not in ('LICENSE','LICENSE.md','LICENSE.txt','COPYING','README.md'): continue
            original = Path(item['source_dir']) / relative
            require(sha256(original) == descriptor['sha256'], 'E_CHECKSUM', 'Source documentation changed')
            copy_verified(original, folder / 'source-documentation' / item['source_id'] / relative)
    generated = source / f"repair-{state['winning_attempt']:02d}/context"
    copy_verified(generated / 'generated_adapter.py', folder / 'adapter-source/generated_adapter.py')
    for helper in (generated / 'helpers').rglob('*'):
        if helper.is_file(): copy_verified(helper, folder / 'adapter-source/helpers' / helper.relative_to(generated / 'helpers'))
    write_json(folder / 'interface.json', contract(tool['contract_id']))
    if tool.get('execution_plan'): write_json(folder / 'execution-plan.json', tool['execution_plan'])
    inventory = probe(state['image_id']); write_json(folder / 'software-inventory.json', inventory)
    bundle = dict(bundle_version='1.0.0', contract_id=tool['contract_id'], contract_lifecycle=contract(tool['contract_id'])['lifecycle'],
        tool=tool, image_id=state['image_id'], assets=[], artifacts=artifacts, software_inventory=inventory,
        build_target=case['target'], generation=dict(requested_model='gpt-6-astra', actual_provider_model=state.get('actual_provider_model'),
            model_observed=state.get('model_observed'), manual_adapter_modifications=[], source='2026-11-29 source-first original Full attempt',
            limits='Warm native environment; developer prepared reference and parameter policy; not a whole-paper reproduction'),
        validation=dict(interface_and_execution='passed', scientific_fidelity='passed', docker='passed', singularity='passed',
            apptainer='not_run', standalone_launcher='not_run', request_count=2, actual_analysis_runs=4,
            runtime_scope='SingularityCE in offline nonroot Linux Docker helper; direct host/HPC not_run'),
        original_software_version_probes=verdict['software_versions'], evidence=dict(external_judge='evidence/external-judge.json', sha256=sha256(verdict_path)))
    for request in case['requests']:
        request = Path(request); req = read_json(request); data = folder / 'examples' / request.parent.name
        copy_verified(request, data / 'request.json')
        for desc in req['inputs'].values():
            relative = Path(desc['path'])
            require(not relative.is_absolute() and '..' not in relative.parts, 'E_PATH', 'Portable input required')
            require(sha256(request.parent / relative) == desc['sha256'], 'E_CHECKSUM', 'Input changed')
            copy_verified(request.parent / relative, data / relative)
    if row['case'] == 'pyscn':
        preparation=Path('D:/BioPack/formal-study-20261125/annotation-data-02/preparation.json')
        details=read_json(preparation)['original_data_preparation']
        assay_fields=('scale','source_files','source_sha256','annotation_sha256','source_cell_count','retained_cell_count','retained_gene_count','qc','normalization','query_labels_used_in_qc')
        write_json(folder/'data-preparation.json',dict(preparation_sha256=sha256(preparation),
            reference=details['reference'],queries=details['initial_queries'],genes=details['genes'],
            assays={name:{k:v for k,v in assay.items() if k in assay_fields} for name,assay in details['assays'].items()},
            note='The complete standardized inputs include prior documented QC and per-query gene intersection. No additional sampling in this packaging round. Evaluator-only query labels are not included.'))
    write_json(folder / 'bundle.json', bundle); prepare_delivery(folder / 'bundle.json')
    examples = [Path(p).parent.name for p in case['requests']]
    with (folder / 'README.md').open('a', encoding='utf8') as f:
        f.write('\n## 本包实际用法与验证范围\n\n两个 examples 子目录包含完整标准化真实输入与原请求，未额外抽样。\n')
        if row['case'] == 'pyscn':
            f.write('PySingleCellNet 参考训练与查询注释作为一个完整用法。输入为实测 RNA、library10000 的自然 log1p 表达 h5ad；参考 obs.label 提供标签。不得把原始 counts、ATAC gene activity 或预测 RNA 直接充当该输入。参考侧 HVG2000、1000 棵树；原生 rand 类保留为 unassigned。core.tsv 按查询顺序提供 object_id、label、assignment_status、score、score_kind。分发版本 0.1.4 并不唯一，使用 bundle 中的固定 commit。\n')
            f.write('数据来自 Baron（参考供体 1–3）、Muraro 和 Segerstolpe。完整标准化输入已经过原数据准备中记录的 QC、去除重复符号和每对数据的基因交集，并非未经处理的全部原始数据。Muraro 源数据为 Poisson 校正转录本估计值，没有取整冒充原始计数。具体转换和源文件校验值见 data-preparation.json。Muraro 查询为 2461 × 16595，Segerstolpe 查询为 2209 × 18924；两者参考均为 7266 个细胞。\n')
        f.write(f'\n```bash\npython3 run.py --request examples/{examples[0]}/request.json --runtime docker --output results/docker\npython3 run.py --request examples/{examples[1]}/request.json --runtime singularity --output results/sif\n```\n\n已验收两输入 × Docker/SingularityCE helper；Apptainer 和直接 HPC 未验收。单个代表性完整用法通过不等于仓库所有功能通过。独立启动器结果见 evidence/standalone.json。\n')
    return folder


def main():
    batch_path = BASE / 'batch-01/batch.json'; batch = read_json(batch_path)
    require(batch['status'] == 'completed_four_frozen_attempts', 'E_PREREQUISITE', 'Original batch is active')
    replay = BASE / 'inherited-replay-batch-01/batch.json'
    require(replay.exists() and read_json(replay)['status'] == 'completed_two_development_attempts', 'E_PREREQUISITE', 'Finish separately frozen replay first')
    lock = read_json(BASE / 'selection-01/lock.json'); verify_files(lock['files'])
    out = BASE / 'portable-delivery-02'; out.mkdir(exist_ok=False)
    record = dict(status='running', runs=[], created_utc=datetime.now(timezone.utc).isoformat(), batch_sha256=sha256(batch_path),
                  new_model_calls=0, new_builds=0, primary_scores_changed=False, monetary_cost=None,
                  driver_sha256=sha256(__file__),prior_delivery_failure_sha256=sha256(BASE/'portable-delivery-01/report.json'),
                  archive_restore_sha256=sha256(BASE/'archive-restore-01/report.json'))
    save = lambda: write_json(out / 'report.json', record)
    save()
    registry = Path.home() / '.biopack/bundles.json'; before = read_json(registry)
    write_json(out / 'registry-before.json', before)
    old_paths = {r['bundle'] for r in before.get('history', []) + before['tools'] if r.get('bundle')}
    with process.runtime_session():
        require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(), 'E_ACTIVE_JOB', 'Serial execution only')
        for attempt in batch['attempts']:
            if attempt['arm'] != 'full' or attempt['status'] != 'passed': continue
            row = dict(case=attempt['case'],status='running'); record['runs'].append(row); save()
            try:
                case = next(c for c in lock['cases'] if c['id'] == attempt['case'])
                folder = export(attempt, case); row['bundle'] = str(folder / 'bundle.json'); save()
                # Test the unchanged portable launcher from E; D is not assumed WSL-bindable.
                stage = out / attempt['case'] / 'launch'; stage.mkdir(parents=True)
                for name in ('run.py','bundle.json'): copy_verified(folder / name, stage / name)
                temporary = stage / 'tmp'; temporary.mkdir()
                request = Path(case['requests'][0]); output = out / attempt['case'] / 'result'
                if attempt['case']=='pyscn':
                    # Reuse the literal request already executed by the previous arena.
                    # Only path layout differs from native qualification; verify every other field.
                    old_request=Path('D:/BioPack/formal-study-20261125/heldout-public-inputs-01/scpred/1/request.json')
                    old=read_json(old_request);current=read_json(request)
                    old_science=copy.deepcopy(old);current_science=copy.deepcopy(current)
                    for value in (old_science,current_science):
                        for desc in value['inputs'].values():desc.pop('path')
                    require(old_science==current_science,'E_INPUT','Historical arena request differs beyond paths')
                    historical=ORIGIN/'artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json'
                    history=read_json(historical)
                    require(history['all_cells_passed_independent_fidelity'] is True,'E_EVIDENCE','Historical arena acceptance incomplete')
                    prior_runs=[r for r in history['rows'] if r['request_sha256']==sha256(old_request)]
                    require(len({r['method'] for r in prior_runs})==3 and len(prior_runs)==6,'E_EVIDENCE','Expected three methods and two runtimes for the literal request')
                    for prior in prior_runs:
                        require(prior['status']==prior['independent_fidelity']=='passed','E_EVIDENCE','Historical comparison failed')
                        require(sha256(Path(prior['result_path'])/'result.json')==prior['result_sha256'],'E_CHECKSUM','Historical result changed')
                    shared=stage/'shared-arena-input';copy_verified(old_request,shared/'request.json')
                    for role,desc in old['inputs'].items():
                        require(sha256(request.parent/current['inputs'][role]['path'])==desc['sha256'],'E_CHECKSUM','Shared arena inputs differ')
                        copy_verified(request.parent/current['inputs'][role]['path'],shared/desc['path'])
                    row['same_request_arena']=dict(historical_request_sha256=sha256(old_request),historical_acceptance_sha256=sha256(historical),
                        historical_acceptance=str(historical),qualification_request_sha256=sha256(request),difference_from_qualification='Paths only; same input hashes, parameters and execution')
                    row['same_request_arena']['prior_methods']=sorted({r['method'] for r in prior_runs})
                    request=shared/'request.json'
                command = ['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec','env',
                    'TMPDIR='+process.linux_path(temporary),'python3',process.linux_path(stage / 'run.py'),
                    '--bundle',process.linux_path(stage / 'bundle.json'),'--request',process.linux_path(request),
                    '--output',process.linux_path(output),'--runtime','docker']
                row.update(command=command, request_sha256=sha256(request), tested_bundle_sha256=sha256(stage/'bundle.json'),
                    runner_sha256=sha256(stage/'run.py'), launch_scope='E metadata mirror, verified installed image; not cold archive load or direct D mount')
                save(); tick=time.monotonic()
                with (out / (attempt['case']+'.launcher.log')).open('wb') as log:
                    child = process.Popen(command, stdout=log, stderr=process.STDOUT)
                    try: returncode = child.wait(timeout=read_json(request)['execution']['timeout_seconds']+180)
                    except process.TimeoutExpired:
                        child.kill(); child.wait(); row['cleanup']=stop_owned(temporary); raise
                require(returncode == 0, 'E_EXECUTION', 'Standalone launcher failed')
                req=read_json(request); _, loaded=validate_inputs(req, request.parent); receipt=read_json(output/'result.json')
                require(receipt['status']=='passed','E_EXECUTION','Missing successful result')
                validate_output(req,loaded,receipt['outputs']['core'],output); del loaded
                ref=case['references'][0]; verify_files(ref['files']); comparator=case['comparator']
                if comparator['kind']=='native_bulk': comparison=native_bulk(output,ref['path'],comparator['columns'])
                else:
                    module,name=comparator['entrypoint'].split(':');comparison=getattr(importlib.import_module(module),name)(output,ref['path'])
                row.update(status='passed',comparison=comparison,elapsed_seconds=time.monotonic()-tick, result_sha256=sha256(output/'result.json'))
                write_json(folder/'evidence/standalone.json',row)
                bundle=read_json(folder/'bundle.json');bundle['validation']['standalone_launcher']='passed'
                bundle['tool'].update(status='adapted_with_recorded_validation',runtime_validation={k:bundle['validation'][k] for k in ('docker','singularity','apptainer')})
                bundle['standalone_receipt']=dict(path='evidence/standalone.json',sha256=sha256(folder/'evidence/standalone.json'),metadata_only_update=True)
                write_json(folder/'bundle.json',bundle)
                delivery=read_json(folder/'delivery.json');delivery.update(bundle_sha256=sha256(folder/'bundle.json'),launcher_validation='evidence/standalone.json')
                write_json(folder/'delivery.json',delivery)
                row['registration']=register_bundle(folder/'bundle.json')
                write_json(folder/'checksums.json',{p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and p.name!='checksums.json'})
            except Exception as exc: row.update(status='failed',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
            save();print(row['case'],row['status'],flush=True)
    after=read_json(registry); new_paths={r['bundle'] for r in after.get('history',[])+after['tools'] if r.get('bundle')}
    require(old_paths <= new_paths,'E_PRESERVATION','Previous bundles disappeared')
    record.update(status='passed' if record['runs'] and all(r['status']=='passed' for r in record['runs']) else 'incomplete',
                  prior_bundle_versions_preserved=len(old_paths),ended_utc=datetime.now(timezone.utc).isoformat())
    save()


if __name__ == '__main__': main()
