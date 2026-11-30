"""Measure native Linux temporary storage without changing frozen transports.

Docker read-only containers otherwise inherit a read-only /tmp. A declared
anonymous /tmp volume belongs to each --rm container, not the controller and
not its Windows-mounted work directory. No scientific code is changed.
"""
from pathlib import Path
import json
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.controller import convert_sif

STUDY=Path('D:/BioPack/formal-study-20261125')
BUILDER='sha256:12b1b490beaba0ecbd7dc8fdac17af0f9eb5d027a6717af66198b4a0fb83b6d1'
HELPER='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'
PROBE="""import json,mmap,os,socket,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory(prefix='biopack-scratch-',dir='/tmp') as folder:
 p=Path(folder);s=socket.socket(socket.AF_UNIX);s.bind(str(p/'unix.sock'));s.close()
 with (p/'mapped').open('w+b') as f:
  f.truncate(1048576)
  with mmap.mmap(f.fileno(),0) as m:m[:8]=b'BIOPACK!';assert m[:8]==b'BIOPACK!'
 mounts=[line.split()[2] for line in Path('/proc/mounts').read_text().splitlines() if line.split()[1]=='/tmp']
 print(json.dumps(dict(status='passed',uid=os.getuid(),unix_socket=True,memory_mapped_file_bytes=1048576,linux_tmp_mount_filesystems=mounts,scientific_analysis=False)))
"""


def main():
    out=STUDY/'native-scratch-environments-01';out.mkdir(exist_ok=False)
    inventory=read_json(STUDY/'heldout-environment-inventory-01/report.json');rows=[]
    with process.runtime_session():
        for inv in inventory['runs']:
            family=inv['family'];dest=out/family;dest.mkdir();ctx=dest/'context';ctx.mkdir();start=time.monotonic()
            base=inv['image_id'];base_tag='biopack/scratch-parent:'+base.split(':')[1][:16];tag='biopack/native-scratch:'+family+'-01'
            row=dict(family=family,status='not_run',parent_image_id=base,scientific_code_changed=False,
                     temporary_storage='Docker per-container anonymous /tmp volume, automatically removed with --rm; no disk quota claimed',
                     available_equally_to_all_comparison_arms=True)
            try:
                info=json.loads(process.check_output(['docker','image','inspect',base],timeout=45))[0]
                require(info['Id']==base,'E_IMAGE','Base mismatch');process.run(['docker','tag',base,base_tag],check=True,timeout=45)
                dockerfile='FROM '+base_tag+'\nUSER 0\nRUN chmod 1777 /tmp\nVOLUME ["/tmp"]\nUSER 65532:65532\n'
                (ctx/'Dockerfile').write_text(dockerfile,encoding='utf8');row['dockerfile_sha256']=sha256(ctx/'Dockerfile')
                with (dest/'build.log').open('w',encoding='utf8') as log:
                    p=process.run(['docker','build','--network','none','--progress','plain','-t',tag,str(ctx)],stdout=log,stderr=process.STDOUT,timeout=120)
                require(p.returncode==0,'E_BUILD','Scratch environment build failed')
                info=json.loads(process.check_output(['docker','image','inspect',tag],timeout=45))[0];row.update(image_id=info['Id'],image_size_bytes=info['Size'])
                require('/tmp' in info['Config'].get('Volumes',{}),'E_RUNTIME','Missing declared scratch volume')
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','512m','--entrypoint','python',info['Id'],'-c',PROBE]
                p=process.run(cmd,capture_output=True,timeout=60);(dest/'docker.stdout').write_bytes(p.stdout);(dest/'docker.stderr').write_bytes(p.stderr)
                require(p.returncode==0,'E_RUNTIME','Native Linux scratch probe failed');row['docker_probe']=json.loads(p.stdout);row['status']='passed'
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_RUNTIME'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
            write_json(out/'report.json',dict(status='running',runs=rows));print(family,row['status'],flush=True)
        candidate=next(r for r in rows if r['family']=='pycistopic');require(candidate['status']=='passed','E_UPSTREAM','Ray-native candidate not ready')
        image_dir=out/'pycistopic/images';image_dir.mkdir()
        sif_record=convert_sif(candidate['image_id'],image_dir,dict(sif_builder_image=BUILDER,build_timeout_seconds=1800,sif_tmpfs_mb=4096))
        require(sif_record['sif']['status']=='passed','E_SIF','Scratch environment SIF export incomplete')
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
             '--security-opt','seccomp=unconfined','--cpus','1','--memory','2048m','--tmpfs','/tmp:rw,exec,size=4g','--entrypoint','singularity',
             '--mount',f'type=bind,source={image_dir / "image.sif"},target=/sif/image.sif,readonly',HELPER,
             'exec','--userns','--containall','--cleanenv','--no-home','--no-eval','/sif/image.sif','python','-c',PROBE]
        tick=time.monotonic();p=process.run(cmd,capture_output=True,timeout=600)
        (out/'pycistopic/sif.stdout').write_bytes(p.stdout);(out/'pycistopic/sif.stderr').write_bytes(p.stderr)
        native=dict(status='passed' if p.returncode==0 else 'failed',returncode=p.returncode,elapsed_seconds=time.monotonic()-tick,
                    command=cmd,artifacts=sif_record,direct_host_hpc='not_run',scientific_analysis=False)
        if p.returncode==0:native['probe']=json.loads(p.stdout)
    write_json(out/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) and native['status']=='passed' else 'incomplete',
        runs=rows,sif_transport_probe=native,driver_sha256=sha256(__file__),no_generated_heldout_adapters=True,
        scope='Transport calibration only: native Linux Unix socket and mmap in temporary storage. Does not count as LDA, method fidelity or heldout onboarding. Prior controller source/requests/interfaces unchanged.'))
    print(native['status'],flush=True)


if __name__=='__main__':main()
