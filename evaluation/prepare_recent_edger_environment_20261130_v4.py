"""Build paper-exact edgeR4.0.2 from official versioned Git after missing archives."""
from pathlib import Path
import os,sys,json,time,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import write_json,sha256,require
from biopack.packaging.environments import probe

def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/recent-edger-environment-04';out.mkdir(exist_ok=False);ctx=out/'context';ctx.mkdir()
    archive=Path('D:/BioPack/gpb-capability-study-20261130/recent-edger-source-03/edgeR-4.0.2-source.tar');shutil.copyfile(archive,ctx/'edgeR-source.tar')
    base='biopack/formal-bulk-shared:20261125-a01'
    with process.runtime_session():info=json.loads(process.check_output(['docker','image','inspect',base],text=True,timeout=45))[0]
    image=info['Id'];process.run(['docker','tag',image,'biopack/recent-bulk-base:fixed'],check=True,timeout=45)
    df='''FROM biopack/paper2020-r-base:fixed AS rcpp_source
FROM biopack/recent-bulk-base:fixed
USER root
COPY edgeR-source.tar /opt/recent-build/edgeR-source.tar
COPY --from=rcpp_source /usr/lib/R/site-library/Rcpp /opt/recent-r-lib/Rcpp
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ make gfortran libblas-dev liblapack-dev && rm -rf /var/lib/apt/lists/*
ENV R_LIBS_USER=/opt/recent-r-lib
RUN mkdir -p /opt/recent-r-lib && cd /opt/recent-build && tar -xf edgeR-source.tar && R CMD INSTALL --no-test-load -l /opt/recent-r-lib /opt/recent-build/edgeR
RUN Rscript --vanilla -e "library(edgeR);stopifnot(packageVersion('edgeR')==package_version('4.0.2'));print(sessionInfo())"
USER 65532:65532
'''
    (ctx/'Dockerfile').write_text(df,encoding='utf8')
    report=dict(status='running',prior_attempt='recent-edger-environment-03',repair='Retain Rcpp reuse; add BLAS/LAPACK/Fortran development libraries required by original edgeR linker. No algorithm or source changes',rcpp_source_image='sha256:dee19e951da90bcde05c28ee529da66d47b84ee8d472f8a89e430269ed38c3cd',scope='Environment qualification only; data analysis not_run',version='4.0.2',source_repository='https://git.bioconductor.org/packages/edgeR',source_commit='3b722704f90ee983e89449f3ca9eac6cb9cb2561',source_sha256=sha256(archive),paper_doi='10.1038/s41467-025-67725-1',base_image_id=image,dependency_policy='Paper-exact original edgeR source, compatible measured supporting packages and reconstructed R environment; authors full lock unavailable',dockerfile_sha256=sha256(ctx/'Dockerfile'));write_json(out/'report.json',report);start=time.monotonic()
    try:
        with process.runtime_session(),(out/'build.log').open('wb') as log:
            r=process.run(['docker','build','--pull=false','-t','biopack/recent-edger-native:4.0.2','-f',str(ctx/'Dockerfile'),str(ctx)],stdout=log,stderr=process.STDOUT,timeout=1800)
        report['build_returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Paper edgeR environment failed')
        with process.runtime_session():
            img=json.loads(process.check_output(['docker','image','inspect','biopack/recent-edger-native:4.0.2'],text=True,timeout=45))[0];inv=probe(img['Id'])
        require(inv['r_packages']['edgeR']=='4.0.2','E_VERSION','Default edgeR version mismatch');write_json(out/'software-inventory.json',inv)
        report.update(status='passed_environment_only',image_id=img['Id'],image_size_bytes=img['Size'],inventory_sha256=sha256(out/'software-inventory.json'))
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_BUILD'),error=str(exc))
    report['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',report);print(report['status'],flush=True)
if __name__=='__main__':main()
