"""Pin historical native APIs, without editing scPred's scientific source."""
from pathlib import Path
import json
import sys
import time
import urllib.request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125');out=study/'scpred-reference-environment-04';out.mkdir(exist_ok=False)
    ctx=out/'context';ctx.mkdir();base=read_json(study/'scpred-reference-environment-03/receipt.json')['image_id']
    pins=[('Matrix','1.6-5'),('SeuratObject','4.1.4'),('Seurat','4.3.0.1')];sources=[]
    for package,version in pins:
        name=f'{package}_{version}.tar.gz';url=f'https://cran.r-project.org/src/contrib/Archive/{package}/{name}'
        with urllib.request.urlopen(url,timeout=120) as r:(ctx/name).write_bytes(r.read())
        sources.append(dict(package=package,version=version,url=url,sha256=sha256(ctx/name)))
    write_json(out/'sources.json',sources)
    (ctx/'inventory.R').write_text("library(scPred);library(Seurat);stopifnot(as.character(packageVersion('scPred'))=='1.9.2',as.character(packageVersion('harmony'))=='0.1.1',as.character(packageVersion('Seurat'))=='4.3.0.1',as.character(packageVersion('SeuratObject'))=='4.1.4',as.character(packageVersion('Matrix'))=='1.6.5');p<-installed.packages();write.table(p[,c('Package','Version','LibPath')],'/opt/reference-r-packages.tsv',sep='\\t',quote=FALSE,row.names=FALSE);writeLines(capture.output(sessionInfo()),'/opt/reference-r-session.txt')\n")
    tag='biopack/reference-scpred:20261126-a04';base_tag='biopack/reference-scpred-base:ec19b24f2a275a79'
    lines=['FROM '+base_tag,'USER 0','COPY . /opt/legacy-reference/','ENV R_LIBS_USER=/opt/scpred-r-lib','RUN mkdir -p /opt/scpred-r-lib']
    for package,version in pins:lines+=['RUN '+json.dumps(['R','CMD','INSTALL','-l','/opt/scpred-r-lib',f'/opt/legacy-reference/{package}_{version}.tar.gz'])]
    lines+=['RUN Rscript --vanilla /opt/legacy-reference/inventory.R','USER 65532:65532']
    (ctx/'Dockerfile').write_text('\n'.join(lines)+'\n')
    write_json(out/'protocol.json',dict(base_image_id=base,source_files=sources,driver_sha256=sha256(__file__),
        original_scpred_changed=False,algorithm_changed=False,reason='Native scPred project_query positional GetAssayData(new,"data") is incompatible with SeuratObject5 argument order; historical dependency environment, not a source patch',
        previous_reference_attempt='scpred-original-references-01',scientific_execution='not_run'))
    row=dict(status='started',scientific_execution='not_run',manual_reference_preparation=True);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',base,base_tag],check=True,timeout=60)
            cmd=['docker','build','--progress','plain','-t',tag,str(ctx)];row['command']=cmd
            with (out/'build.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=3600)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Historical native dependencies failed')
            image=json.loads(process.check_output(['docker','image','inspect',tag],text=True,timeout=60))[0]
            row.update(status='passed',image_id=image['Id'],image_size_bytes=image['Size'],source_commit='af5492e778b076e529c20462c92aacd06c75bdc0')
            for name in ['reference-r-packages.tsv','reference-r-session.txt']:
                text=process.check_output(['docker','run','--rm','--network','none','--read-only','--entrypoint','cat',image['Id'],'/opt/'+name],text=True,timeout=60)
                (out/name).write_text(text,encoding='utf8')
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(out/'receipt.json',row);print(row,flush=True)


if __name__=='__main__':main()
