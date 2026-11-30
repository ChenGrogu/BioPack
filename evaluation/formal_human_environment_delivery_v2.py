"""Export the exact common warm environments after recorded analyses finish.

These are public starting environments, not another condition's generated
adapter. No human activity clock or success observation is created here.
"""
from pathlib import Path
import json
import re
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.arena import archive_source_ids
from biopack.packaging.controller import export_docker_archive
from evaluation.formal_serial_recovery_v3 import idle


def main():
    study = Path('D:/BioPack/formal-study-20261125')
    ssd = ROOT / 'artifacts/formal-recovery-20261126'
    out = ssd / 'human-environment-delivery-02'; out.mkdir(exist_ok=False)
    record = dict(status='waiting_for_recorded_analyses', images=[], human_measurements='not_run',
                  distribution='prepared_not_issued', driver_sha256=sha256(__file__),
                  scope='Exact shared warm bases and common SIF runtime/build helpers; no target adapter or hidden reference')
    write_json(out/'report.json', record); started=time.monotonic()
    try:
        gate = ssd/'portable-launcher-checks-02/report.json'
        while not gate.is_file() or read_json(gate)['status'] not in ('passed_docker_standalone_only','incomplete','blocked'):
            require(time.monotonic()-started<5*86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day prerequisite wait expired')
            time.sleep(10)
        idle()
        lock_path=study/'heldout-selection-01/lock.json'
        require(lock_path.is_file(), 'E_PREREQUISITE', 'No formal selection; do not issue guessed environments')
        lock=read_json(lock_path)
        binding=read_json(ssd/'human-casepack-binding-01/report.json')
        require(binding['status']=='prepared_not_issued', 'E_PACKET', 'Public human cases not bound to same formal lock')
        dest=study/'human-environments-02';dest.mkdir(exist_ok=False)
        groups={}
        for case in lock['cases']:
            groups.setdefault(case['base_image_id'],[]).append('method_base:'+case['id'])
        for field in ('sif_builder_image','singularity_helper'):
            groups.setdefault(lock[field],[]).append(field)
        require(shutil.disk_usage(dest).free>20*1024**3,'E_HOST_STORAGE','Insufficient data-volume reserve')
        record.update(status='exporting',automatic_lock_sha256=sha256(lock_path),upstream_report_sha256=sha256(gate),
                      eligible_cases=[c['id'] for c in lock['cases']],planned_families=lock['planned_families'],destination=str(dest))
        write_json(out/'report.json',record)
        with process.runtime_session():
            for number,(image,roles) in enumerate(groups.items(),1):
                idle();require(re.fullmatch(r'sha256:[a-f0-9]{64}',image),'E_IMAGE','Fixed image identity required')
                env=process.run(['docker','image','inspect','--format','{{json .Config.Env}}',image],capture_output=True,text=True,timeout=30)
                require(env.returncode==0,'E_IMAGE','Fixed public starting image missing')
                names=[v.partition('=')[0] for v in json.loads(env.stdout) or []]
                suspicious=[n for n in names if re.search(r'(TOKEN|SECRET|PASSWORD|CREDENTIAL|API_KEY)',n,re.I)]
                require(not suspicious,'E_PRIVATE_STATE','Sensitive-looking image environment key; retain locally, do not export')
                folder=dest/f'environment-{number}';folder.mkdir()
                row=dict(image_id=image,roles=roles,status='exporting',folder=folder.name,
                         environment_key_screen='No token/secret/password/credential/API_KEY-named Config.Env keys; not a full layer secret audit')
                record['images'].append(row);write_json(out/'report.json',record)
                receipt=export_docker_archive(image,folder,timeout=1800)
                _,identities=archive_source_ids(folder/'image.docker.tar')
                require(image in identities,'E_IMAGE','Archive does not identify the frozen base')
                row.update(status='passed_export_only',archive=receipt)
                write_json(out/'report.json',record)
        record.update(status='prepared_not_issued',elapsed_seconds_including_wait=time.monotonic()-started,
                      new_human_measurements=0,new_scientific_analyses=0)
        write_json(dest/'index.json',record)
        (dest/'README.md').write_text('''# 人工对照的相同起始环境

这些归档是正式自动组也获得的原方法基础环境，以及公共SIF构建/运行helper。不是任何一组生成的目标适配器，不包含隐藏参考输出。当前仅准备，尚未发给操作者，也没有记录人工耗时。

协调者先核对index.json中的SHA256，按roles分配病例、公共执行层和对应环境。目标Linux机用docker load -i environment-N/image.docker.tar载入。用docker image inspect确认固定sha256身份，再为方法基础镜像加一个本地构建标签；Dockerfile的BASE_IMAGE使用这个标签。不得用其他组完成的镜像作为起点。公共helper用于与自动组相同的SIF执行条件，不能将helper执行标为目标HPC裸机验证。

操作者在开始阅读和编写前亲自记录活动；保持原请求和输入字节不变，按照病例中的预算与断网分析要求完成工作。未通过原方法可行性检查的候选仍保留在总候选清单，未因此制造或替换人工病例。传输到另一台机器的时间、加载和准备记录由协调者真实采集，与操作者活动分开。
''',encoding='utf8')
        write_json(dest/'checksums.json',{p.name:sha256(p) for p in [dest/'index.json',dest/'README.md']})
    except Exception as exc:
        record.update(status='blocked',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
    write_json(out/'report.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()
