"""Real Codex checks on previously pinned Tangram evidence; not a new source-fetch claim."""
import copy
from pathlib import Path
import time
from biopack.common import read_json,write_json,contract
from biopack.packaging.model import Model
from biopack.packaging.planner import discover
from biopack.interfaces.registry import interface_scope,active_config
from biopack.interfaces.resolution import resolve_interfaces
from biopack.interfaces.fixtures import create_requests

root=Path(__file__).resolve().parents[1]
folder=root/'artifacts/interfaces-live-codex'
folder.mkdir(exist_ok=False)
source_path=root/'artifacts/web-console/jobs/eff801b9d0c046269f638af79e3a94df/output/selected-sources.json'
sources=read_json(source_path)
for source in sources['sources']:
    if source['kind']=='pdf':source['evidence']=[e for e in source['evidence'] if e.get('page') in (1,14)]
    else:source['evidence']=[e for e in source['evidence'] if e['file'] in ('README.md','setup.py','tangram/__init__.py','tangram/mapping_utils.py','tangram/mapping_optimizer.py')]
write_json(folder/'source-selection.json',{'original':str(source_path),'policy':'Developer selected focused evidence from a previous pinned snapshot. Source bytes unchanged. This is a development interface-resolution experiment, not a fully autonomous PDF-fetch benchmark.','source_ids':[s['source_id'] for s in sources['sources']]})
model=Model({'provider':'codex','model':'gpt-6-astra','max_calls':3,'timeout_seconds':420,'max_prompt_chars':350000},folder/'model')
started=time.monotonic();report={'status':'running','source_snapshot_reused':True,'human_interventions':['Focused selection of already captured source evidence','Test goal restricted to the base cell-to-location mapping mode'],'docker':'not_run','sif':'not_run','scientific_fidelity':'not_run'}
try:
    with interface_scope({'version':'1.0.0','mode':'defaults','contracts':[]}):
        result=discover(model,sources,'仅识别 Tangram map_cells_to_space 的基础 cells 模式这个完整功能，输入实测单细胞和空间 RNA counts，小规模 CPU，使用全部共享基因，不包含 constrained/cluster、表达投影、可视化和其他下游功能。核对新默认 spatial_mapping/cell_to_location 接口是否科学兼容；所有结论必须有精确源码证据。',{'device':'cpu','os':'linux','offline':True})
        write_json(folder/'default-classification.json',result)
        candidates=[c for c in result['capabilities'] if c['status']=='matched' and c['contract_id']=='spatial_mapping/cell_to_location@1.0.0']
        report['default_matching']='passed' if candidates else 'failed'
        if candidates:
            cap=copy.deepcopy(candidates[0]);cap.update(status='needs_contract_extension',contract_id=None)
            config={'version':'1.0.0','mode':'custom','description':'保持已核实 Tangram 基础 cells 模式的科学输入输出。我的公共输入角色必须叫 cells 和 spots，输出文件 placement.h5ad，行是 cells 的细胞 ID，列是 spots 的空间位置 ID，值为每个细胞的映射概率且行和为 1。请创建工具无关的新 profile（不要使用 Tangram 作为 task/profile 名），字段和输出文件按此要求，counts/tissue/物种/共享基因约束不变。','contracts':[]}
            with interface_scope(config):
                custom=resolve_interfaces(model,{'capabilities':[cap]},sources)
                write_json(folder/'custom-resolution.json',custom)
                final=active_config();write_json(folder/'custom-interface.json',final)
                matched=custom['capabilities'][0]['status']=='matched'
                if matched:
                    spec=contract(custom['capabilities'][0]['contract_id'])
                    assert {x['role'] for x in spec['inputs']}=={'cells','spots'}
                    assert spec['outputs']['core']['filename']=='placement.h5ad'
                    paths=create_requests(spec,folder/'custom-fixtures')
                    report['custom_interface']={'status':'passed','contract_id':spec['contract_id'],'sha256':spec['interface_sha256'],'input_roles':['cells','spots'],'output_file':'placement.h5ad','synthetic_positive_inputs':len(paths),'negative_checksum':'rejected','actual_analysis':'not_run'}
                else:report['custom_interface']={'status':'failed','decisions':custom['interface_resolution']}
    report['status']='passed' if report['default_matching']=='passed' and report.get('custom_interface',{}).get('status')=='passed' else 'failed'
except Exception as exc:report.update(status='failed',error={'code':getattr(exc,'code','E_EXPERIMENT'),'message':str(exc)})
finally:
    report.update(elapsed_seconds=time.monotonic()-started,model_usage=model.usage,cost=None)
    write_json(folder/'acceptance.json',report)
    print(report,flush=True)
