"""Inspect/build a fixed native environment, not an adapter or automatic success."""
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import time
import urllib.request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require

BASE='sha256:bc62e21e0d86539a307676db839ee1750cef55215594f65bd3b458a39897a7a6'
COMMIT='cadcedbc6fc82651f99448077858821b47295272'


def main():
    out=ROOT/'artifacts/gpb-core-completion-20261129/glmgampoi-native-environment-02';out.mkdir(exist_ok=False)
    record=dict(status='inspecting',started_utc=datetime.now(timezone.utc).isoformat(),base_image=BASE,
        method='glmGamPoi',version='1.18.0',commit=COMMIT,adapter_generated=False,scientific_analysis='not_run',
        purpose='Developer source/version/native-feasibility preparation; not heldout automatic packaging',
        driver_sha256=sha256(__file__),
        previous_attempt='01 failed before scientific analysis: readonly container lacked writable TMPDIR; configure private bounded tmpfs')
    save=lambda:write_json(out/'report.json',record)
    save();start=time.monotonic()
    try:
        with process.runtime_session():
            r=process.run(['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
                '--tmpfs','/tmp:rw,size=64m','-e','TMPDIR=/tmp','-e','HOME=/tmp',
                '--entrypoint','Rscript',BASE,'--vanilla','-e',
                'cat(R.version.string,intToUtf8(10));p<-installed.packages();write.table(p[,c("Package","Version")],row.names=FALSE,sep=intToUtf8(9))'],capture_output=True,text=True,timeout=60)
            (out/'base-inventory.txt').write_text(r.stdout,encoding='utf8');(out/'inspection.stderr').write_text(r.stderr,encoding='utf8')
            require(r.returncode==0,'E_ENVIRONMENT','Native R inspection failed')
            record['base_inventory_sha256']=sha256(out/'base-inventory.txt')
            context=out/'build-context';context.mkdir()
            url=f'https://codeload.github.com/const-ae/glmGamPoi/tar.gz/{COMMIT}'
            with urllib.request.urlopen(url,timeout=60) as response:(context/'glmGamPoi-source.tar.gz').write_bytes(response.read())
            # Source tar is data, not controller instructions; no repository
            # installer is run on the host. R package build occurs in Docker.
            import tarfile
            with tarfile.open(context/'glmGamPoi-source.tar.gz') as tar:
                member=next(m for m in tar.getmembers() if m.name.endswith('/DESCRIPTION'))
                description=tar.extractfile(member).read()
            original=ROOT/'artifacts/gpb-implementation-20261129/source-screen-01/glmGamPoi/DESCRIPTION'
            require(description==original.read_bytes(),'E_SOURCE','Pinned source differs from screened DESCRIPTION')
            install='''options(timeout=600, repos=c(BioCsoft="https://bioconductor.org/packages/3.20/bioc",BioCann="https://bioconductor.org/packages/3.20/data/annotation",BioCexp="https://bioconductor.org/packages/3.20/data/experiment",CRAN="https://cloud.r-project.org"))
stopifnot(getRversion()>="4.4.0",getRversion()<"4.5.0")
d<-read.dcf("/tmp/glm-source/DESCRIPTION")
deps<-unique(trimws(sub(" *[(].*$","",unlist(strsplit(paste(d[1,c("Depends","Imports","LinkingTo")],collapse=","),",")))))
deps<-setdiff(deps,c("R",""));installed<-rownames(installed.packages());missing<-setdiff(deps,installed)
if(length(missing))install.packages(missing,Ncpus=2)
status<-system2(file.path(R.home("bin"),"R"),c("CMD","INSTALL","--no-docs","--no-html","/tmp/glm-source"))
stopifnot(status==0L,as.character(packageVersion("glmGamPoi"))=="1.18.0")
p<-installed.packages();write.table(p[,c("Package","Version")],"/opt/glmgampoi-installed.tsv",sep=intToUtf8(9),row.names=FALSE,quote=FALSE)
'''
            (context/'install.R').write_text(install,encoding='utf8')
            dockerfile=f'''FROM {BASE}
USER root
ENV TMPDIR=/tmp
COPY glmGamPoi-source.tar.gz /tmp/source.tar.gz
COPY install.R /tmp/install.R
RUN mkdir /tmp/glm-source && tar -xzf /tmp/source.tar.gz -C /tmp/glm-source --strip-components=1 && Rscript --vanilla /tmp/install.R
USER 65532:65532
'''
            (context/'Dockerfile').write_text(dockerfile,encoding='utf8')
            plan=dict(base_image=BASE,source_url=url,source_sha256=sha256(context/'glmGamPoi-source.tar.gz'),
                requested_version='1.18.0',files={p.name:sha256(p) for p in context.iterdir()},
                timeout_seconds=1800,build_network='dependency installation only',analysis_network=False,
                dependency_policy='Reuse measured base; install missing Bioconductor 3.20 dependencies; capture exact final versions. Build is not claimed fully lockfile-reproducible.')
            write_json(out/'plan.json',plan);record.update(status='building',plan_sha256=sha256(out/'plan.json'));save()
            iid=out/'image-id.txt'
            with (out/'build.log').open('w',encoding='utf8') as log:
                r=process.run(['docker','build','--progress','plain','--iidfile',str(iid),str(context)],stdout=log,stderr=process.STDOUT,timeout=1800)
            require(r.returncode==0 and iid.is_file(),'E_BUILD','Native environment build failed; retain log')
            image=iid.read_text().strip()
            r=process.run(['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--entrypoint','cat',image,'/opt/glmgampoi-installed.tsv'],capture_output=True,text=True,timeout=60)
            require(r.returncode==0,'E_INVENTORY','Final native inventory unavailable')
            (out/'installed.tsv').write_text(r.stdout,encoding='utf8')
            record.update(status='built_native_environment_not_analysis',image_id=image,inventory_sha256=sha256(out/'installed.tsv'))
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_ENVIRONMENT'),error=str(exc))
    record.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat());save();print(record['status'],flush=True)


if __name__=='__main__':main()
