from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,write_json,sha256

out=ROOT/'artifacts/gpb-core-completion-20261129/r-base-inventory-01';out.mkdir(exist_ok=False)
images={'annotation':'sha256:85e4563643a937b80d9e88b441f5349ba29e13a2f2d374ec41cae15a78d1558c',
        'atac':'sha256:4435a848bd2ff0f2f14307c5e5760437fdc37958baede5eaf70f3d67d5c6eeb8'}
rows=[]
with process.runtime_session():
    for name,image in images.items():
        r=process.run(['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
            '--tmpfs','/tmp:rw,size=64m','-e','TMPDIR=/tmp','-e','HOME=/tmp','--entrypoint','Rscript',image,'--vanilla','-e',
            'cat(R.version.string,intToUtf8(10));p<-installed.packages();write.table(p[,c("Package","Version")],row.names=FALSE,quote=FALSE,sep=intToUtf8(9))'],
            capture_output=True,text=True,timeout=60)
        file=out/(name+'.tsv');file.write_text(r.stdout,encoding='utf8');(out/(name+'.stderr')).write_text(r.stderr,encoding='utf8')
        row=dict(name=name,image=image,returncode=r.returncode,inventory_sha256=sha256(file));rows.append(row)
        print(name,r.returncode,r.stdout[:100],flush=True)
write_json(out/'report.json',dict(status='inspected_native_versions',rows=rows,scientific_analysis='not_run'))
