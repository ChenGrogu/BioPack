"""Export terminal follow-up evidence and source without images or control state."""
import argparse
from pathlib import Path
import shutil
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.deliver_training_recovery_20261127 import copy_evidence_tree


def main(output):
    source=ROOT/'artifacts/native-followup-20261128';acceptance=read_json(source/'acceptance-01.json')
    require(acceptance['status']=='terminal_development_native_evidence','E_UPSTREAM','Terminal evidence summary required')
    dest=Path(output).resolve();dest.mkdir(parents=True,exist_ok=False)
    copy_evidence_tree(source,dest/'evidence')
    names=['native_followup_20261128.py','summarize_native_followup_20261128.py','deliver_native_followup_20261128.py',
        'build_profile_example_bank.py','verify_profile_example_bank.py','export_profile_examples.py',
        'pycistopic_development_20261128.py','tests/test_pycistopic_development_20261128.py',
        'tests/test_native_followup_20261128.py','tests/test_native_followup_summary.py','tests/test_profile_example_bank.py']
    for name in names:
        target=dest/'source/evaluation'/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/'evaluation'/name,target)
    document=(ROOT/'docs/native-followup-20261128.md').read_text(encoding='utf8')
    document=document.replace('[上一轮实施路径](next-experiments-20261127.md)','上一轮实施路径（工作区 docs/next-experiments-20261127.md）')
    (dest/'RESULTS.md').write_text(document,encoding='utf8')
    shutil.copyfile(source/'acceptance-01.json',dest/'acceptance.json')
    (dest/'README.md').write_text('''# 完整输入补验与接口例证：2026-11-28

本包是 BioPack 0.8.1 的开发评估源码和原方法补验证据增量，不是新方法镜像或安装包。
acceptance.json 分别记录原方法完整拟合、数值比较、例证复核、未运行阶段及未完成条件。
原正式比较、之前的参考结果和所有失败均保持原判定。

source/evaluation 保存本轮新增程序；evidence/frozen-source-snapshot-01 保存实验时绑定的 401 份源码及校验索引。
原始完整输入例证单独位于 D:/BioPack/profile-example-bank-20261128-03，交付归档见例证交付索引。
方法原镜像、完整原始输入以及未注册的模型 pickle 不重复放入本包；模型 pickle 未在控制端加载。
只复制明确的项目证据，不包含虚拟环境、控制端任务数据库、连接令牌或模型凭据。

RESULTS.md 保留工作区文档中的原路径，方便在已有项目中定位；这些路径不是本包运行依赖。指向上轮文档的相对链接转换为明文工作区路径。
本包内文件使用 checksums.json 的相对路径逐项校验。运行条件、原方法版本、限制和目录状态见证据中的冻结协议。
''',encoding='utf8')
    files={p.relative_to(dest).as_posix():dict(sha256=sha256(p),bytes=p.stat().st_size) for p in dest.rglob('*') if p.is_file()}
    write_json(dest/'checksums.json',files)
    archive=dest/'native-followup-supplement.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for name in sorted([*files,'checksums.json']):z.write(dest/name,name)
    import hashlib
    with zipfile.ZipFile(archive) as z:
        require(set(z.namelist())==set(files)|{'checksums.json'},'E_ARCHIVE','Unexpected archive payload')
        for name,entry in files.items():
            h=hashlib.sha256()
            with z.open(name) as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
            require(h.hexdigest()==entry['sha256'],'E_CHECKSUM','Archived evidence changed')
    receipt=dict(status='passed',archive=str(archive),sha256=sha256(archive),bytes=archive.stat().st_size,
        payload_files=len(files),source_summary_sha256=sha256(source/'acceptance-01.json'),new_images=0,new_fits_from_export=0)
    write_json(source/'delivery-01.json',receipt);print(receipt,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);main(parser.parse_args().output)
