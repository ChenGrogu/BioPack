"""Calibrate bounded SIF compression from an existing immutable OCI archive.

Only builder compression is changed. No scientific image contents, protocol,
adapter or source method changes. The resulting helper is available equally to
all prospective experimental arms before their final freeze.
"""
from pathlib import Path
import json
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.controller import convert_sif
from evaluation.formal_native_scratch import STUDY,BUILDER,HELPER,PROBE
from evaluation import native_container


def main():
    out=STUDY/'bounded-sif-calibration-01';out.mkdir(exist_ok=False)
    ctx=out/'context';ctx.mkdir();tag='biopack/bounded-sif-builder:01'
    wrapper='''#!/usr/bin/env python3
import os,sys
args=sys.argv[1:]
if args and args[0]=='build':
    args=args[:1]+['--mksquashfs-args','-processors 2 -mem 512M']+args[1:]
os.execvp('apptainer',['apptainer',*args])
'''
    (ctx/'bounded-sif.py').write_text(wrapper,encoding='utf8')
    (ctx/'Dockerfile').write_text('FROM biopack/sif-builder-pinned:bounded01\nUSER 0\nCOPY bounded-sif.py /usr/local/bin/bounded-sif.py\nRUN chmod 755 /usr/local/bin/bounded-sif.py\nUSER 65532:65532\nENTRYPOINT ["python", "/usr/local/bin/bounded-sif.py"]\n',encoding='utf8')
    record=dict(status='running',driver_sha256=sha256(__file__),base_converter=BUILDER,
        compressor=dict(processors=2,memory_limit='512M',whole_converter_cgroup_limit='not_applied'),
        scientific_analysis=False,formal_heldout=False,scientific_code_changed=False,
        context_files={p.name:sha256(p) for p in ctx.iterdir()})
    write_json(out/'report.json',record);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',BUILDER,'biopack/sif-builder-pinned:bounded01'],check=True,capture_output=True,timeout=45)
            with (out/'build.log').open('w',encoding='utf8') as log:
                p=native_container.run(['docker','run','--rm','--network','none','--entrypoint','apptainer',BUILDER,'--version'],log,60,{})
                require(p.returncode==0,'E_VERSION','Converter version query failed')
            with (out/'helper-build.log').open('w',encoding='utf8') as log:
                p=process.run(['docker','build','--network','none','-t',tag,str(ctx)],stdout=log,stderr=process.STDOUT,timeout=180)
            require(p.returncode==0,'E_BUILD','Bounded compression helper build failed')
            info=json.loads(process.check_output(['docker','image','inspect',tag],timeout=45))[0]
            record.update(builder_image_id=info['Id'],builder_size_bytes=info['Size'])
            images=out/'images';images.mkdir()
            parent=STUDY/'native-scratch-environments-01/pycistopic/images'
            export=read_json(parent/'export.json');require(sha256(parent/'image.docker.tar')==export['sha256'],'E_CHECKSUM','Existing OCI changed')
            os.link(parent/'image.docker.tar',images/'image.docker.tar')
            write_json(images/'export.json',export)
            record['oci_reuse']=dict(source=str(parent),archive_sha256=export['sha256'],transport='same-volume immutable hardlink')
            write_json(out/'report.json',record)
            result=convert_sif(export['image_id'],images,dict(sif_builder_image=info['Id'],build_timeout_seconds=1800,sif_tmpfs_mb=4096))
            record['artifacts']=result;write_json(out/'report.json',record)
            require(result['sif']['status']=='passed','E_SIF','Bounded native SIF conversion failed')
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                 '--security-opt','no-new-privileges','--security-opt','seccomp=unconfined','--cpus','1','--memory','2048m',
                 '--tmpfs','/tmp:rw,exec,size=4g','--entrypoint','singularity','--mount',
                 f'type=bind,source={images / "image.sif"},target=/sif/image.sif,readonly',HELPER,
                 'exec','--userns','--containall','--cleanenv','--no-home','--no-eval','/sif/image.sif','python','-c',PROBE]
            probe={};record['sif_temporary_storage_probe']=probe
            with (out/'sif-probe.log').open('w',encoding='utf8') as log:
                p=native_container.run(cmd,log,600,probe)
            probe.update(status='passed' if p.returncode==0 else 'failed',returncode=p.returncode,log_sha256=sha256(out/'sif-probe.log'))
            require(p.returncode==0,'E_RUNTIME','Native SIF scratch probe failed')
            record.update(status='passed',direct_host_hpc='not_run',method_fidelity='not_run')
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_BUILD'),error=str(exc))
    record['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()
