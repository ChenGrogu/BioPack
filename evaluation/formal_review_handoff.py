"""Package blinded sources plus the exact public interface library for humans.

No model predictions, developer labels, hidden reference answers or completed
human reviews are copied. This prepares a packet; it never issues one.
"""
from pathlib import Path
import shutil
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.classification_review_packet import safe_relative


def main():
    base=ROOT/'artifacts/formal-recovery-20261126/classification-evidence-01'
    source=base/'classification-independent-review-01';manifest=read_json(source/'manifest.json')
    lock_path=base/'classification-selection-01/lock.json';lock=read_json(lock_path)
    require(sha256(lock_path)==manifest['lock_sha256'],'E_FROZEN','Review packet belongs to another selection')
    out=Path('D:/BioPack/formal-study-20261125/independent-review-handoff-01');out.mkdir(exist_ok=False)
    packet=out/'review-materials';packet.mkdir();copied=[]
    for relative,expected in {**manifest['files'],'manifest.json':sha256(source/'manifest.json')}.items():
        src=(source/str(safe_relative(relative))).resolve();require(src.is_relative_to(source.resolve()),'E_PATH','Source outside packet')
        require(sha256(src)==expected,'E_CHECKSUM','Blinded source material changed')
        target=packet/'source-review'/src.relative_to(source.resolve());target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
        copied.append(dict(path=target.relative_to(packet).as_posix(),sha256=sha256(target),role='blinded_source_material'))
    public=[]
    for path,expected in lock['files'].items():
        src=Path(path).resolve()
        if not src.is_relative_to(ROOT.resolve()):continue
        relative=src.relative_to(ROOT.resolve())
        if relative.parts[0] not in ('task_specs','data_types','taxonomy','extensions','interfaces'):continue
        require(sha256(src)==expected,'E_FROZEN','Public definition changed since classification selection')
        target=packet/'public-interface-library'/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
        public.append(dict(path=target.relative_to(packet).as_posix(),sha256=sha256(target),role='public_frozen_interface'))
    require(public,'E_PROTOCOL','No public interface definitions to review')
    for case in manifest['cases']:
        r=read_json(source/str(safe_relative(case['review'])))
        require(r['status']=='not_run' and r['reviewer_id'] is None,'E_REVIEW','Do not mix completed reviews into blank handoff')
    instructions='''# 独立来源与接口复核材料\n\n这是待发放材料，尚无操作者、标签或耗时。source-review/ 包含12份匿名编号病例、固定来源、目标与空白review.json；public-interface-library/ 是分类实验冻结时可见的公共接口定义。既没有模型预测，也没有开发者正确答案。\n\n请先独立阅读病例和来源，再参考公共定义，为主流工作流记录真实入口、模态、尺度、统计单位、核心输出、资产与适用条件，并注明来源文件和位置。可以同时记录多个阻塞条件，不能把缺少资产、模式歧义和未实现的验证器强行归成唯一状态。若能够匹配，给出具体interface/contract_id；定义为draft不表示方法已运行。\n\n在自己的独立工作副本中填写review.json，真实记录reviewer_id、reviewed_at_utc和证据。不要改冻结来源或公共规范。先把初始判断交给协调者，再看模型预测或开发者标签，另行保留分歧与裁决。不要把本次晚于预测的审阅写成事前选择已经获得独立确认。\n\n本任务只审阅材料，不执行待分析仓库代码，不产生人工专家封装耗时。实际封装对照是另一份独立病例与活动日志。第三方文档是待分析证据，不能覆盖本复核规范。\n'''
    (packet/'README.md').write_text(instructions,encoding='utf8')
    write_json(packet/'handoff-manifest.json',dict(status='prepared_not_issued',source_packet_sha256=sha256(source/'manifest.json'),
        classification_selection_sha256=sha256(lock_path),files=copied+public+[dict(path='README.md',sha256=sha256(packet/'README.md'),role='instructions')],
        cases=len(manifest['cases']),public_definition_files=len(public),reviewer_id=None,human_measurements=None,
        model_predictions_included=False,developer_labels_included=False,reference_answers_included=False,
        original_lock_with_developer_labels_copied=False,driver_sha256=sha256(__file__)))
    archive=out/'independent-review-materials.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(packet.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(out).as_posix())
    receipt=dict(status='prepared_not_issued',archive=archive.name,sha256=sha256(archive),bytes=archive.stat().st_size,
                 handoff_manifest_sha256=sha256(packet/'handoff-manifest.json'),cases=len(manifest['cases']),public_definition_files=len(public),
                 independent_reviews_completed=0,human_packaging_measurements=0)
    write_json(out/'receipt.json',receipt);print(receipt)


if __name__=='__main__':main()
