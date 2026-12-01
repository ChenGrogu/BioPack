"""Build the fixed original CLI environment, not an adapter or analysis result."""
from pathlib import Path
import os,sys,json,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import write_json,sha256,require
from biopack.packaging.environments import probe

def main():
    out=Path('D:/BioPack/gpb-capability-study-20261130/deeptools-environment-03');out.mkdir(parents=True,exist_ok=False)
    ctx=out/'context';ctx.mkdir()
    image='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064'
    dockerfile='''FROM biopack/deeptools-core:fixed
USER root
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev zlib1g-dev && rm -rf /var/lib/apt/lists/*
RUN python -m venv --system-site-packages /opt/deeptools && /opt/deeptools/bin/python -m pip install --no-cache-dir deepTools==3.5.6 numpy==2.2.6 scipy==1.15.3
ENV PATH=/opt/deeptools/bin:$PATH
RUN python -c "import importlib.metadata as m; assert m.version('deeptools')=='3.5.6'; import deeptools.bamCoverage, pysam, pyBigWig"
USER 65532:65532
'''
    (ctx/'Dockerfile').write_text(dockerfile,encoding='utf8');start=time.monotonic()
    report=dict(status='running',purpose='Original environment qualification only; no analysis',prior_attempts=['deeptools-environment-01','deeptools-environment-02'],repair='Install compiler and zlib headers for original deeptoolsintervals C extension; scientific source unchanged',base_image_id=image,dockerfile_sha256=sha256(ctx/'Dockerfile'))
    write_json(out/'report.json',report)
    try:
        with process.runtime_session():
            process.run(['docker','tag',image,'biopack/deeptools-core:fixed'],check=True,timeout=45)
            with (out/'build.log').open('wb') as log:
                r=process.run(['docker','build','--pull=false','--tag','biopack/deeptools-native:3.5.6','--file',str(ctx/'Dockerfile'),str(ctx)],stdout=log,stderr=process.STDOUT,timeout=1800)
            require(r.returncode==0,'E_BUILD','Original environment build failed')
            info=json.loads(process.check_output(['docker','image','inspect','biopack/deeptools-native:3.5.6'],text=True,timeout=45))[0]
            inv=probe(info['Id']);write_json(out/'software-inventory.json',inv)
            report.update(status='passed_environment_only',image_id=info['Id'],image_size_bytes=info['Size'],inventory_sha256=sha256(out/'software-inventory.json'))
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_BUILD'),error=str(exc))
    report['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',report);print(report['status'],flush=True)

if __name__=='__main__':main()
