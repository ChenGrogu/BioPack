"""Group the pinned source into user-facing workflows, not exported functions."""
from pathlib import Path
from biopack.common import read_json,write_json,require
from biopack.packaging.model import Model
from biopack.packaging.schemas import obj,array,USAGE,S
from biopack.packaging.planner import validate_evidence

root=Path(__file__).resolve().parents[1];base=root/'artifacts/method-workspace'
path=root/'artifacts/web-console/method-manuals/ff2936e944691b256ab0409d.json'
manual=read_json(path);report=read_json(base/'whole-method-discovery/selected-sources.json')
source=next(s for s in report['sources'] if s.get('source_id')=='paper0_repo_ff2936e9')
config=read_json(base/'full-method-model-config.json');config.update(max_calls=1,timeout_seconds=240)
model=Model(config,base/'mainstream-usages/model')
result=model.ask('mainstream_usages',{'instruction':'用户只需要论文和仓库介绍的主流完整用法，不要逐函数拆分。将 Tangram 整理为最多 3 个用户目标：空间映射、空间表达预测、细胞类型空间定位（如证据不支持则不要强行补足）。细胞/聚类/约束模式是映射内部选项；预处理、评估、绘图、调参不单独建标签。steps 要用中文清楚写准备什么、做什么、结果怎样解释，必要时给简短原生调用说明，不能声称公共适配器均已完成。每个 usage 关联已有 capability_id 并提供逐字可核实的证据。',
    'source':{k:source[k] for k in ('source_id','original','commit','evidence')},
    'capabilities':[{'capability_id':c['capability_id'],'name':c['name'],'rationale':c['rationale']} for c in manual['capabilities']]},obj({'usages':array(USAGE),'notes':array(S)}))
require(1<=len(result['usages'])<=3,'E_PLAN','Expected at most three principal workflows')
ids={c['capability_id'] for c in manual['capabilities']}
for u in result['usages']:
    require(u['capability_ids'] and set(u['capability_ids'])<=ids,'E_PLAN','Unknown workflow capability')
    require(u['source_ids']==[source['source_id']],'E_PLAN','Unknown workflow source')
    validate_evidence(u['evidence'],report['sources'])
    linked=[c for c in manual['capabilities'] if c['capability_id'] in u['capability_ids']]
    u['execution_notes']='主要原生步骤已在两份合成输入上执行；并非所有模式、参数组合与辅助步骤均已验证。只有细胞级空间映射已提供网页一键标准适配器。'
manual['usages']=result['usages'];manual['priority_goal']='优先空间映射；展示论文和仓库的主流完整用法，不逐函数拆分。'
write_json(base/'mainstream-usages/grouping.json',result);write_json(path,manual)
print([(u['name'],len(u['capability_ids'])) for u in result['usages']])
