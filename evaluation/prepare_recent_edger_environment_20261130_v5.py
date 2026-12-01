"""Add measured format I/O packages to the unchanged qualified edgeR image."""
from pathlib import Path
import os,sys,json,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.environments import probe


def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/recent-edger-environment-05';out.mkdir(exist_ok=False)
    ctx=out/'context';ctx.mkdir();parent=read_json(out.parent/'recent-edger-environment-04/report.json')['image_id']
    donor='sha256:dee19e951da90bcde05c28ee529da66d47b84ee8d472f8a89e430269ed38c3cd'
    df='''FROM biopack/paper2020-r-base:fixed AS io_source
FROM biopack/recent-edger-base:4.0.2-fixed
USER root
COPY --from=io_source /opt/scpred-r-lib/Matrix /opt/recent-r-lib/Matrix
COPY --from=io_source /usr/lib/R/site-library/jsonlite /opt/recent-r-lib/jsonlite
RUN Rscript --vanilla -e "library(edgeR);library(Matrix);library(jsonlite);stopifnot(packageVersion('edgeR')==package_version('4.0.2'));print(sessionInfo())"
USER 65532:65532
'''
    (ctx/'Dockerfile').write_text(df)
    report=dict(status='running',scope='Environment and file I/O qualification only',prior_attempt='recent-bulk-native-01',repair='First original call failed before fit: Matrix missing; inventory also showed missing jsonlite. Reuse measured I/O packages from same-R image; frozen scientific reference unchanged.',parent_image_id=parent,io_source_image_id=donor,source_version='edgeR4.0.2',source_commit='3b722704f90ee983e89449f3ca9eac6cb9cb2561',dockerfile_sha256=sha256(ctx/'Dockerfile'))
    write_json(out/'report.json',report);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',parent,'biopack/recent-edger-base:4.0.2-fixed'],check=True,timeout=45)
            with (out/'build.log').open('wb') as log:r=process.run(['docker','build','--pull=false','-t','biopack/recent-edger-native:qualification05',str(ctx)],stdout=log,stderr=process.STDOUT,timeout=300)
            require(r.returncode==0,'E_BUILD','I/O layer build failed')
            img=json.loads(process.check_output(['docker','image','inspect','biopack/recent-edger-native:qualification05'],text=True,timeout=45))[0];inventory=probe(img['Id']);write_json(out/'software-inventory.json',inventory)
        require(inventory['r_packages']['edgeR']=='4.0.2','E_VERSION','Changed scientific version')
        report.update(status='passed_environment_only',image_id=img['Id'],image_size_bytes=img['Size'],inventory_sha256=sha256(out/'software-inventory.json'))
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_BUILD'),error=str(exc))
    report['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',report);print(report['status'])


if __name__=='__main__':main()
