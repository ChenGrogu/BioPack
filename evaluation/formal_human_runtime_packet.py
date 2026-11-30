"""Common public runtime support for real operators; no target adapter answer.

The automatic builder supplies this same runtime source and public schemas.
The human packet must not force an operator to reconstruct the transport layer.
This is a supplement to the frozen method casepack, never a human measurement.
"""
from pathlib import Path
import shutil
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,write_json,sha256


def main():
    out=Path('D:/BioPack/formal-study-20261125/human-public-runtime-01');out.mkdir(exist_ok=False)
    runtime=out/'runtime';runtime.mkdir();files={}
    for folder in ('biopack','task_specs','data_types','taxonomy','interfaces','extensions'):
        for source in (ROOT/folder).rglob('*'):
            if not source.is_file() or '__pycache__' in source.parts or source.suffix=='.pyc':continue
            target=runtime/source.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
            files[source.relative_to(ROOT).as_posix()]=dict(sha256=sha256(target),original=str(source))
    write_json(runtime/'interfaces/active.json',dict(version='1.0.0',mode='defaults',contracts=[]))
    write_json(runtime/'tools/registry.json',dict(tools=[]))
    # No method-specific source, helper or adapter is supplied here. Operators
    # write these themselves and receive the same public native-method goal.
    (out/'Dockerfile.example').write_text('''ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER 0
ENV BIOPACK_ROOT=/opt/biopack PYTHONPATH=/opt/biopack PYTHONDONTWRITEBYTECODE=1 BIOPACK_INTERFACES_FILE=/opt/biopack/interfaces/active.json
WORKDIR /opt/biopack
COPY runtime/ /opt/biopack/
COPY operator_adapter.py /opt/biopack/operator_adapter.py
COPY operator_registry.json /opt/biopack/tools/registry.json
COPY helpers/ /opt/biopack/helpers/
USER 65532:65532
WORKDIR /work
ENTRYPOINT ["biotool"]
''',encoding='utf8')
    (out/'README.md').write_text('''# 人工组公共执行层\n\n这份材料与方法病例包配套；尚未发给操作者，不含人工耗时。自动构建器同样提供这里的公共运行代码和输入输出检查。它不包含scPred、limma–voom、pycisTopic或MACS3的待测适配器、隐藏参考输出，也不含控制端凭据。既有公共代码中的其他方法是共同软件基础，不能替代目标方法。\n\n1. 协调者先将本清单的原始文件校验值与正式lock核对，连同方法manifest一起冻结为操作者病例。使用同样的固定基础镜像，不拿其他实验条件生成的成功镜像作为起点。\n2. 操作者编写operator_adapter.py中的run(request, loaded, output)，调用真正的原软件。公共adapter-api.txt、方法goal和完整接口均在病例包。不要编辑runtime中的冻结检查。\n3. 编写operator_registry.json，结构为tools数组中的一个记录，包含tool_id、contract_id、adapter="operator_adapter:run"、adapter_version、package="biopack"（公共桥接程序）、原方法version、original_entrypoint、source和assets=[]。原生软件版本在适配器和外部验收中另查。若包含R脚本等资源，在adapter_auxiliary_files中列出helpers下的相对路径；空helpers目录也保留。方法-specific code由操作者自行编写，不预填答案。\n4. 参考Dockerfile.example，以病例中的base_image_id构建。分析时通过BIOPACK_TOOL选择tool_id；同一request.json与输入保持原样，输出目录由外部选择。Docker和原生SIF都使用biotool describe --json、validate --request以及run --request --output。\n5. 在真实活动开始前运行病例中的human_baseline_log.py start；活动切换和结束由本人记录。构建、试运行和失败日志一起保存，不倒填时间。提交工具记录、OCI归档、SIF、源码归档、版本清单与真实活动日志；不要运行或修改隐藏科学比较程序。\n\n当前归档是公共基础材料，不是完成的方法镜像。协议不要求重新发明调度器，也不把这份材料的生成耗时当作人工专家工作时间。\n''',encoding='utf8')
    record=dict(status='prepared_public_support_not_issued',driver_sha256=sha256(__file__),common_source_files=files,
                target_adapters_included=False,hidden_references_included=False,credentials_included=False,human_measurements='not_run',
                eligibility='Coordinator must verify against the final automatic lock before issuing; an earlier snapshot is not automatically equivalent')
    write_json(out/'manifest.json',record)
    with zipfile.ZipFile(out/'public-runtime.zip','x',compression=zipfile.ZIP_DEFLATED) as archive:
        for p in out.rglob('*'):
            if p.is_file() and p.name!='public-runtime.zip':archive.write(p,p.relative_to(out).as_posix())
    write_json(out/'archive-index.json',dict(path='public-runtime.zip',sha256=sha256(out/'public-runtime.zip'),bytes=(out/'public-runtime.zip').stat().st_size))
    print(out)


if __name__=='__main__':main()
