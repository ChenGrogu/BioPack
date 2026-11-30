"""Development check: re-evaluate all functional modes from an already pinned source.

Does not relabel the earlier, deliberately narrow successful packaging job.
"""
from pathlib import Path
from biopack.common import read_json,write_json
from biopack.interfaces.registry import interface_scope
from biopack.packaging.model import Model
from biopack.packaging.planner import select_evidence,discover
from biopack.method_docs import write_manual

root=Path(__file__).resolve().parents[1]
out=root/'artifacts/method-workspace/whole-method-discovery'
out.mkdir(parents=True,exist_ok=True)
source=root/'artifacts/web-console/jobs/f9a9d24bb979460082f1915277f82e1b/output/selected-sources.json'
report=read_json(source)
goal='完整盘点 Tangram 当前固定源码中的分析功能。用户优先细胞级空间映射，但聚类级映射、约束映射、基因表达投影、细胞类型投影、分割对象分配、评估、交叉验证、正则化与参数调优、辅助特征选择和可视化均须保留文档与状态；不能因未被重点点名而省略，也不能把单个函数通过说成整个方法已完成。区分分析功能与内部辅助函数。保持同一方法身份，按功能标签呈现，逐项说明前置数据和输出。'
model=Model(read_json(root/'artifacts/method-workspace/full-method-model-config.json'),out/'model')
with interface_scope({'version':'1.0.0','mode':'auto','contracts':[]}):
    report=select_evidence(model,report,goal);write_json(out/'selected-sources.json',report)
    result=discover(model,report,goal,{'os':'linux','device':'cpu','offline':True})
    result['development_scope']='Reused pinned source; discovery and interface proposals only, no new method execution claimed'
    write_json(out/'classification.json',result)
    write_manual(out,result,report,goal)
    print([(c['capability_id'],c['status']) for c in result['capabilities']])
