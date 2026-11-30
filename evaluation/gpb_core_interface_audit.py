"""Audit frozen core interfaces and exercise prospective, undeployed checks.

Uses complete real files and explicitly labelled single-field fault copies.
No scientific method, frozen validator, catalogue or historical output is edited.
"""
import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import h5py
import numpy as np
from biopack.common import ROOT, read_json, write_json, sha256, require, contract, plugin
from biopack.validation import validate_inputs
from evaluation.verify_profile_example_bank import contained
from evaluation.build_profile_example_bank import PROFILES

BANK = Path('D:/BioPack/profile-example-bank-20261128-03')


def prospective_checks(request, loaded):
    """Candidate additional checks; NOT registered or used for prior acceptance."""
    for role, desc in request['inputs'].items():
        obj = loaded[role][0]
        meta = obj.uns.get('biopack', {})
        # Legacy RNA files do not include these optional fields. Never invent
        # their origin, but reject an explicit contradictory declaration.
        for key in ('semantic_type', 'axis'):
            if key in meta:
                require(str(meta[key]) == desc[key], 'E_SEMANTICS', 'Explicit file/request mismatch: ' + key)
        if desc.get('modality') == 'rna' and 'evidence_kind' in meta:
            require(meta['evidence_kind'] == 'measured', 'E_SEMANTICS', 'Measured RNA cannot carry a prediction/estimate declaration')
        require(all(isinstance(x, str) and bool(x.strip()) for x in obj.obs.sample_id),
                'E_ID', 'Sample IDs must be nonempty strings')


def verify_bindings(bank, manifest):
    for name, expected in manifest['files'].items():
        require(sha256(contained(bank, name)) == expected, 'E_CHECKSUM', 'Example changed: ' + name)
    for name, expected in manifest['engine_files'].items():
        namespace, relative = name.split('/', 1)
        require(namespace in ('code', 'resources'), 'E_ENGINE_VERSION', 'Unknown engine namespace')
        base = ROOT/'biopack' if namespace == 'code' else ROOT
        require(sha256(contained(base, relative)) == expected, 'E_ENGINE_VERSION', 'Frozen check changed: ' + name)


def absolute_request(bank, case):
    path=contained(bank,case['request'])
    require(sha256(path)==case['request_sha256'],'E_CHECKSUM','Request changed')
    req=read_json(path)
    for d in req['inputs'].values():d['path']=str((path.parent/d['path']).resolve())
    return req


def change_file(source, target, fault):
    shutil.copyfile(source,target)
    with h5py.File(target,'r+') as f:
        if fault=='empty_sample_id':
            sample=f['obs/sample_id']
            if isinstance(sample,h5py.Group):
                category=int(sample['codes'][0]);sample['categories'][category]=''
            else:sample[0]=''
        else:
            key,value={'declared_prediction':('evidence_kind','predicted'),
                       'wrong_semantic_type':('semantic_type','predicted_rna'),
                       'wrong_axis':('axis','features_by_observations')}[fault]
            meta=f['uns/biopack']
            if key in meta:del meta[key]
            ds=meta.create_dataset(key,data=value,dtype=h5py.string_dtype('utf-8'))
            ds.attrs['encoding-type']='string';ds.attrs['encoding-version']='0.2.0'


def evaluate(req, base):
    row={'frozen_result':'not_run','candidate_result':'not_run'}
    try:
        _,loaded=validate_inputs(req,base)
        row.update(frozen_result='accepted',frozen_code=None)
    except Exception as exc:
        row.update(frozen_result='rejected' if getattr(exc,'code',None) else 'execution_error',
                   frozen_code=getattr(exc,'code',None),frozen_error=str(exc))
        row.update(candidate_result=row['frozen_result'],candidate_code=row['frozen_code'])
        return row
    try:
        prospective_checks(req,loaded);row.update(candidate_result='accepted',candidate_code=None)
    except Exception as exc:
        row.update(candidate_result='rejected' if getattr(exc,'code',None) else 'execution_error',
                   candidate_code=getattr(exc,'code',None),candidate_error=str(exc))
    return row


def run(output):
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    manifest=read_json(BANK/'manifest.json');verify_bindings(BANK,manifest)
    verification=read_json(BANK/'installed-wheel-verification-01.json')
    require(verification['manifest_sha256']==sha256(BANK/'manifest.json'),'E_EVIDENCE','Unbound earlier verification')
    report={'status':'running','created_utc':datetime.now(timezone.utc).isoformat(),
        'bank':str(BANK),'manifest_sha256':sha256(BANK/'manifest.json'),
        'historical_example_verification':{'path':str(BANK/'installed-wheel-verification-01.json'),
            'sha256':sha256(BANK/'installed-wheel-verification-01.json'),'status':verification['status'],
            'passed':verification['passed'],'total':verification['total']},
        'biological_fits':0,'controller_changed':False,'catalogue_changed':False,
        'frozen_validation_changed':False,'candidate_checks_deployed':False,
        'independent_review':'pending_real_reviewer','profiles':[],'cases':[],
        'audit_revision':'2: candidate supports categorical sample IDs; bulk empty sample ID expects the existing E_DESIGN, not E_ID. Revision 1 evidence retained.',
        'candidate_existing_input_checks':[]}
    save=lambda:write_json(out/'report.json',report)
    save()
    for case in manifest['cases']:
        if case['kind'] not in ('input_positive','input_negative'):continue
        req=absolute_request(BANK,case);checked=evaluate(req,BANK)
        checked.update(id=case['id'],expected=case['expected'],expected_error_code=case.get('expected_error_code'))
        checked['correct']=checked['candidate_result']==case['expected'] and (
            case['expected']=='accepted' or checked['candidate_code']==case['expected_error_code'])
        report['candidate_existing_input_checks'].append(checked);save()
    for cid,folder in PROFILES.items():
        spec=contract(cid);case=next(c for c in manifest['cases'] if c['kind']=='output' and c['contract_id']==cid)
        req=absolute_request(BANK,case)
        gaps=[]
        if not spec.get('examples'):gaps.append('Catalogue lacks portable example references; verified external bank exists')
        if not spec.get('error_codes'):gaps.append('Stable error-code index absent from specification')
        if not spec['outputs']['core'].get('field_types'):gaps.append('Per-field output type table absent from specification')
        for item in spec['inputs']:
            for key in ('format','organization','unit'):
                if not item.get(key):gaps.append('Input '+item['role']+' lacks explicit '+key+' in role documentation; inherited schema must be linked')
        for endpoint in spec['validators'].values():require(callable(plugin(endpoint)),'E_PLUGIN','Missing validator')
        report['profiles'].append({'contract_id':cid,'lifecycle':spec['lifecycle'],
            'spec_path':folder+'/spec.json','spec_sha256':sha256(ROOT/folder/'spec.json'),
            'documentation_gaps':gaps,'existing_validation_gaps':spec['validation_gaps'],
            'external_cases':dict(Counter(c['kind'] for c in manifest['cases'] if c['contract_id']==cid))})
        control=out/(cid.split('/')[0]+'__control');control.mkdir()
        write_json(control/'request.json',req)
        report['cases'].append({'id':control.name,'contract_id':cid,'kind':'unchanged_complete_real_input',
            'expected':'accepted','source_case':case['id'],**evaluate(req,control)})
        save()
        faults=['wrong_axis'] if cid.startswith('dimensionality_reduction/') else ['wrong_semantic_type','wrong_axis','declared_prediction','empty_sample_id']
        role='query' if 'query' in req['inputs'] else 'matrix'
        for fault in faults:
            dest=out/(cid.split('/')[0]+'__'+fault);dest.mkdir()
            modified=copy.deepcopy(req);d=modified['inputs'][role];original=Path(d['path'])
            target=dest/'diagnostic.h5ad';change_file(original,target,fault)
            d.update(path=str(target),sha256=sha256(target));write_json(dest/'request.json',modified)
            row={'id':dest.name,'contract_id':cid,'kind':'explicit_fault_copy_not_biological_observation',
                'expected':'rejected','expected_code':('E_DESIGN' if cid.startswith('differential_expression/') else 'E_ID') if fault=='empty_sample_id' else 'E_SEMANTICS',
                'source_case':case['id'],'source_sha256':sha256(original),'fault':fault,
                'request':str(dest/'request.json'),'request_sha256':sha256(dest/'request.json'),
                'fixture_sha256':d['sha256'],**evaluate(modified,dest)}
            report['cases'].append(row);save();print(row['id'],row['frozen_result'],row['candidate_result'],flush=True)
    for row in report['cases']:
        for mode in ('frozen','candidate'):
            row[mode+'_meets_diagnostic_expectation']=row[mode+'_result']==row['expected'] and (
                row['expected']=='accepted' or row[mode+'_code']==row['expected_code'])
    report.update(status='audit_completed_with_gaps',
        frozen_diagnostic_passed=sum(x['frozen_meets_diagnostic_expectation'] for x in report['cases']),
        candidate_diagnostic_passed=sum(x['candidate_meets_diagnostic_expectation'] for x in report['cases']),
        total_diagnostics=len(report['cases']),lifecycle_promotion=False,
        interpretation='New developer-defined fault probes, not a replacement for prior frozen endpoints. Candidate guards are not production validation.')
    save()
    lines=['# 三个主接口的定义与内容核查','',
        '冻结控制端和原结果未改；新增检查仅在评价脚本中试验，未部署或提升 validated。',
        f"新增诊断 {len(report['cases'])} 项；冻结规则符合预期 {report['frozen_diagnostic_passed']} 项，候选补充规则 {report['candidate_diagnostic_passed']} 项。",'',
        '| 接口 | 例证 | 需要整理的定义项 |','|---|---|---|']
    for row in report['profiles']:lines.append('| '+row['contract_id']+' | '+str(row['external_cases'])+' | '+'; '.join(row['documentation_gaps'])+' |')
    lines+=['','## 新增诊断','','| 诊断 | 原规则 | 候选规则 |','|---|---|---|']
    for row in report['cases']:lines.append('| '+row['id']+' | '+row['frozen_result']+' | '+row['candidate_result']+' |')
    lines+=['','负例是在完整真实文件副本中改变一个声明或身份字段，更新文件校验值后检查。未合成生物数据，未执行科学算法。原有 39 项通过记录保持其原含义；新发现的错误接纳不能被其覆盖。',
        '候选补充规则只检查明确矛盾，不从没有来源字段的旧 RNA 文件推断已证实其生物来源。今后仍需来源证据、版本化发布和回归。']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True)
    result=run(parser.parse_args().output);print(result['status'],flush=True)
