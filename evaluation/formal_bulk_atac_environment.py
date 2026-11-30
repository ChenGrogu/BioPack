"""Native BAM/interval preparation tools; no heldout peak-caller adapter."""
from pathlib import Path
import json
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import write_json,sha256,require


def main():
    root=Path('D:/BioPack/formal-study-20261125');dest=root/'bulk-atac-environment-build-01';dest.mkdir(exist_ok=False);ctx=dest/'context';ctx.mkdir()
    base='biopack/formal-bulk-base:20261125';tag='biopack/formal-atac-cli:20261125-a01'
    (ctx/'Dockerfile').write_text('FROM '+base+'\nUSER root\nRUN apt-get update && apt-get install -y --no-install-recommends samtools bedtools subread && dpkg-query -W > /opt/atac-cli-dpkg.tsv\nUSER 65532:65532\n')
    row=dict(status='started',source_image_id='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064',dockerfile_sha256=sha256(ctx/'Dockerfile'),scope='Environment for native filtering, union intervals and counting; not heldout peak-call packaging',model_calls=0,analysis='not_run');start=time.monotonic()
    try:
        with process.runtime_session():
            cmd=['docker','build','--progress','plain','-t',tag,str(ctx)];row['command']=cmd
            with (dest/'build.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=1200)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','See environment build log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0];row.update(status='passed',image_id=info['Id'],image_tag=tag,image_size_bytes=info['Size'])
            packages=process.check_output(['docker','run','--rm','--network','none','--entrypoint','cat',info['Id'],'/opt/atac-cli-dpkg.tsv'],text=True);(dest/'dpkg.tsv').write_text(packages)
            for name,args in [('samtools',['samtools','--version']),('bedtools',['bedtools','--version']),('featureCounts',['featureCounts','-v'])]:
                q=process.run(['docker','run','--rm','--network','none','--entrypoint',args[0],info['Id'],*args[1:]],capture_output=True,text=True,timeout=60);write_json(dest/(name+'-version.json'),dict(returncode=q.returncode,stdout=q.stdout,stderr=q.stderr))
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))


if __name__=='__main__':main()
