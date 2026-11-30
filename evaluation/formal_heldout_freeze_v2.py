"""Apply the prospectively declared feasibility policy without hiding failures.

Only path spelling/storage changes in public requests. Inputs, scientific
parameters, native references and external tolerances are unchanged.
"""
from pathlib import Path
import ast
import copy
import json
import os
import random
import re
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.validation import validate_inputs
from evaluation.experiment_freeze import freeze
from evaluation.formal_heldout_prepare import prepare,STUDY,FAMILIES,ARMS

SSD=ROOT/'artifacts/formal-recovery-20261126'
TERMINAL={'passed','failed','incomplete','blocked','not_run'}


def portable_request(source,destination):
    source=Path(source).resolve();destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=False);inputs=destination/'inputs';inputs.mkdir()
    original=read_json(source);request=copy.deepcopy(original);receipts=[]
    for role,desc in request['inputs'].items():
        require(re.fullmatch('[A-Za-z0-9_]+',role),'E_PATH','Unsafe public input role')
        for key,checksum_key,suffix in [('path','sha256',''),('index','index_sha256','.index')]:
            if not desc.get(key):continue
            src=(source.parent/desc[key]).resolve();expected=desc.get(checksum_key) or sha256(src)
            require(sha256(src)==expected,'E_CHECKSUM','Public input changed')
            dst=inputs/(role+(suffix or src.suffix));mode='verified_copy'
            if src.drive.lower()==dst.resolve().drive.lower():
                try:os.link(src,dst);mode='same_volume_hardlink'
                except OSError:shutil.copyfile(src,dst)
            else:shutil.copyfile(src,dst)
            require(sha256(dst)==expected,'E_CHECKSUM','Portable input differs')
            desc[key]=dst.relative_to(destination).as_posix()
            receipts.append(dict(role=role,field=key,original=str(src),portable=str(dst),sha256=expected,storage=mode,bytes=dst.stat().st_size))
    # Only physical path fields may differ, not scale/unit/model/limits/hash.
    restored=copy.deepcopy(request)
    for role,desc in original['inputs'].items():
        for key in ('path','index'):
            if key in desc:restored['inputs'][role][key]=desc[key]
    require(restored==original,'E_PROTOCOL','Path migration modified scientific request')
    path=destination/'request.json';write_json(path,request);validate_inputs(request,path.parent)
    receipt=dict(status='passed',source_request=str(source),source_request_sha256=sha256(source),
                 request=str(path),request_sha256=sha256(path),only_path_fields_changed=True,inputs=receipts,
                 hardlinks_are_not_independent_backups=True)
    write_json(destination/'path-migration.json',receipt)
    return path


def public_casepack(case,root,budgets,selection_manifest_sha):
    out=root/case['id'];out.mkdir(parents=True,exist_ok=False)
    sources=read_json(case['source_report']);source_rows=[]
    for src in sources['sources']:
        row={k:src[k] for k in ('source_id','kind','url','original','requested_revision','commit','version','status','evidence') if k in src}
        row['files']=[]
        for f in src.get('files',[]):
            p=Path(src['source_dir'])/f['path'];require(sha256(p)==f['sha256'],'E_CHECKSUM','Public pinned source changed')
            q=out/'sources'/src['source_id']/f['path']
            require(q.resolve().is_relative_to((out/'sources').resolve()),'E_PATH','Source file escapes public packet')
            q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
            row['files'].append(dict(path=q.relative_to(out).as_posix(),sha256=f['sha256']))
        source_rows.append(row)
    write_json(out/'sources.json',dict(sources=source_rows))
    # All interface files are public normative material, not hidden reference
    # scripts/results. Copy only these explicit allowlisted trees.
    for folder in ('task_specs','data_types','taxonomy','interfaces','extensions'):
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.json','.yaml','.yml'):
                q=out/p.relative_to(ROOT);q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
    shutil.copyfile(ROOT/'docs/output-semantics.md',out/'output-semantics.md')
    shutil.copyfile(ROOT/'evaluation/human_baseline_log.py',out/'human_baseline_log.py')
    api=None
    for node in ast.parse((ROOT/'evaluation/experiment_onboarding.py').read_text(encoding='utf8')).body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='API' for t in node.targets):api=ast.literal_eval(node.value)
    require(api,'E_PROTOCOL','Shared public adapter API unavailable')
    (out/'adapter-api.txt').write_text(api,encoding='utf8')
    write_json(out/'environment-inventory.json',case['base_inventory'])
    requests=[]
    for i,p in enumerate(case['requests'],1):
        # Copy the already-frozen relative layout, so operator and all automatic
        # arms receive byte-identical request JSON and input files.
        src=Path(p).parent;dest=out/'data'/str(i);dest.mkdir(parents=True)
        for q in src.rglob('*'):
            if not q.is_file() or q.name=='path-migration.json':continue
            target=dest/q.relative_to(src);target.parent.mkdir(parents=True,exist_ok=True)
            try:os.link(q,target)
            except OSError:shutil.copyfile(q,target)
            require(sha256(q)==sha256(target),'E_CHECKSUM','Human public bytes differ')
        requests.append(dict(path=(dest/'request.json').relative_to(out).as_posix(),sha256=sha256(p)))
    files={p.relative_to(out).as_posix():sha256(p) for p in out.rglob('*') if p.is_file()}
    manifest=dict(status='prepared_not_issued_to_operator',case=case['id'],contract_id=case['contract_id'],goal=case['goal'],
                  target=case['target'],budgets=budgets,base_image_id=case['base_image_id'],requests=requests,files=files,
                  selection_manifest_sha256=selection_manifest_sha,reference_answers_included=False,
                  adapters_from_other_arms_included=False,credentials_included=False,
                  environment_delivery='Pinned image currently available on study daemon; transport archive delivery separately recorded',
                  human_measurements='not_run_waiting_real_operators',assistance='no_code_generation_llm; human_plus_llm must be separate')
    write_json(out/'manifest.json',manifest)
    (out/'README.md').write_text('''# 人工独立封装病例\n\n本病例尚未交给操作者，未产生人工测量。先由研究协调者安排隔离工作目录和相同基础镜像。\n\n请按 manifest.json 的目标、固定来源、公共接口和预算完成适配，保留所有尝试、命令、构建/分析日志及补丁。原软件运行于 Linux CPU；分析断网、非 root。两个 data/*/request.json 必须原样使用；只从外部选择镜像与输出目录。adapter-api.txt 是自动组也收到的公共约定。\n\n主人工组不得使用代码生成大模型；如实际使用，另列 human_plus_llm。操作者本人运行 human_baseline_log.py start/event/report 记录真实活动，不回填估计时间。停止或预算耗尽后交付源码、Docker 归档、原生 SIF、版本表、命令和活动日志，由独立验收程序判定。不要查看其他组适配器或参考结果。共享输入硬链接不是额外备份；分析挂载只读，不编辑输入。\n''',encoding='utf8')
    # README carries instructions only and is included in the final public index.
    manifest['files']['README.md']=sha256(out/'README.md');write_json(out/'manifest.json',manifest)
    return dict(case=case['id'],manifest=str(out/'manifest.json'),sha256=sha256(out/'manifest.json'),status=manifest['status'])


def main():
    policy_path=SSD/'heldout-feasibility-policy-01/policy.json';policy=read_json(policy_path)
    require(policy['planned_families']==FAMILIES and policy['planned_arms']==ARMS and policy['planned_rows']==12,'E_PROTOCOL','Prospective family/arm selection changed')
    prepare(attempt=3,final=False)
    preparation=STUDY/'heldout-preparation-03';readiness=read_json(preparation/'readiness.json')
    require(all(r['status'] in TERMINAL for r in readiness['cases']),'E_PREREQUISITE','Wait for all final native feasibility outcomes')
    manifest=read_json(preparation/'manifest.candidate.json');eligible={c['id'] for c in manifest['cases']}
    require(eligible,'E_PREREQUISITE','No eligible method; all planned rows remain blocked')
    selection=STUDY/'heldout-selection-01';selection.mkdir(exist_ok=False)
    manifest.update(eligibility_policy=dict(path=str(policy_path),sha256=sha256(policy_path)),
                    planned_families=FAMILIES,planned_rows=12,eligible_families=sorted(eligible),
                    feasibility=readiness['cases'],source_selection='All four prospectively selected families retained; final native feasibility failures blocked, never replaced',
                    request_transport='Portable relative forward-slash inputs; exact input bytes and every non-path field unchanged before freeze',
                    human_reference_status='not_run_waiting_real_operators',independent_curator_status='pending_real_reviewer')
    order=[dict(case=f,arm=a,status='not_run' if f in eligible else 'blocked_prerequisite') for f in FAMILIES for a in ARMS]
    random.Random(20261126).shuffle(order);manifest['execution_order']=order
    policy_files={str(policy_path):sha256(policy_path),str(preparation/'readiness.json'):sha256(preparation/'readiness.json'),
                  str(Path(__file__).resolve()):sha256(__file__),str(ROOT/'evaluation/formal_heldout_batch_v3.py'):sha256(ROOT/'evaluation/formal_heldout_batch_v3.py')}
    for row in readiness['cases']:
        p=Path(row['native_reference_report']);policy_files[str(p)]=sha256(p)
    for case in manifest['cases']:
        paths=[]
        for i,p in enumerate(case['requests'],1):
            q=portable_request(p,STUDY/'heldout-public-inputs-01'/case['id']/str(i));paths.append(str(q))
            policy_files[str(q.parent/'path-migration.json')]=sha256(q.parent/'path-migration.json')
        case['requests']=paths
    # The normal freezer validates actual bytes/semantics and all immutable
    # external references; the policy does not bypass any of these checks.
    for case in manifest['cases']:
        for ref in case['references']:ref['files'].update(policy_files)
    write_json(selection/'manifest.json',manifest)
    result=freeze(selection/'manifest.json',selection/'lock.json')
    packets=[];human=STUDY/'human-casepacks-01'
    for case in manifest['cases']:packets.append(public_casepack(case,human,manifest['budgets'],sha256(selection/'manifest.json')))
    write_json(human/'index.json',dict(status='prepared_not_issued',cases=packets,planned_rows=12,planned_families=FAMILIES,
        blocked_families=[r for r in readiness['cases'] if r['family'] not in eligible],human_measurements='not_run',reference_results_included=False))
    write_json(selection/'preparation-receipt.json',dict(status='passed',freeze=result,eligible_families=len(eligible),planned_families=4,
        planned_rows=12,eligible_attempts=3*len(eligible),blocked_rows=12-3*len(eligible),human_casepack_index=str(human/'index.json'),
        human_casepack_index_sha256=sha256(human/'index.json')))
    return selection/'lock.json'


if __name__=='__main__':print(main(),flush=True)
