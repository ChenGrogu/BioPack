"""Manual reference environments, separate from heldout generated adapters.

These environments and installation recipes are evaluator preparation costs.
They are not silently supplied only to one experimental arm.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time
import urllib.request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require


def main(method,attempt):
    study=Path('D:/BioPack/formal-study-20261125');out=study/f'{method}-reference-environment-{attempt:02d}';out.mkdir(exist_ok=False);ctx=out/'context';ctx.mkdir()
    source_report=study/'heldout-source-review-01'/method/'resolved/sources.json';s=read_json(source_report)['sources'][0]
    source=Path(s['source_dir']);shutil.copytree(source,ctx/'source')
    base='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064';tag=f'biopack/reference-{method}:20261125-a{attempt:02d}'
    if method=='scpred':
        url='https://cran.r-project.org/src/contrib/Archive/harmony/harmony_0.1.1.tar.gz'
        with urllib.request.urlopen(url,timeout=60) as r:(ctx/'harmony_0.1.1.tar.gz').write_bytes(r.read())
        write_json(out/'harmony-source.json',dict(url=url,sha256=sha256(ctx/'harmony_0.1.1.tar.gz'),version='0.1.1',reason='Original scPred uses HarmonyMatrix do_pca/reference_values API; pin documented historical compatible API, no algorithm patch'))
        packages=['r-base-dev','build-essential','gfortran','r-cran-seurat','r-cran-caret','r-cran-ggbeeswarm','r-cran-mlmetrics','r-cran-kernlab','r-cran-proc','r-cran-pbapply','r-cran-cli','r-cran-crayon','r-cran-knitr','r-cran-cowplot','r-cran-rcpp','r-cran-rcpparmadillo','r-cran-rcppeigen','r-cran-dplyr','r-cran-rlang','r-cran-tidyr']
        (ctx/'inventory.R').write_text("stopifnot(as.character(packageVersion('scPred'))=='1.9.2',as.character(packageVersion('harmony'))=='0.1.1');library(scPred);library(Seurat);p<-installed.packages();write.table(p[,c('Package','Version','LibPath')],'/opt/reference-r-packages.tsv',sep='\\t',quote=FALSE,row.names=FALSE);writeLines(capture.output(sessionInfo()),'/opt/reference-r-session.txt')\n")
        docker='FROM '+base+'\nUSER 0\nCOPY source /opt/original-scpred\nCOPY harmony_0.1.1.tar.gz inventory.R /opt/\nRUN '+json.dumps(['apt-get','update'])+'\nRUN '+json.dumps(['apt-get','install','-y','--no-install-recommends',*packages])+'\nRUN R CMD INSTALL /opt/harmony_0.1.1.tar.gz\nRUN R CMD INSTALL /opt/original-scpred\nRUN Rscript --vanilla /opt/inventory.R\nRUN dpkg-query -W > /opt/reference-dpkg.tsv\nUSER 65532:65532\n'
        inventory=['reference-r-packages.tsv','reference-r-session.txt','reference-dpkg.tsv']
        scope='Native scPred reference training/prediction environment, not an adapter or a method accuracy result'
    else:
        # Only the native LDA workflow is prepared here. Missing optional package
        # dependencies are enumerated honestly; this is not whole-library support.
        pins=['numpy==1.26.4','scipy==1.12.0','pandas==1.5.0','matplotlib==3.6.3','lda==3.0.2','tmtoolkit==0.12.0','gensim==4.3.3','ray==2.40.0','pyranges==0.0.127','polars==0.20.31','pyarrow==17.0.0','scikit-learn==1.5.2','anndata==0.10.9','h5py==3.12.1','jsonschema==4.23.0','PyYAML==6.0.2','grpcio==1.68.1']
        (ctx/'requirements.txt').write_text('\n'.join(pins)+'\n')
        (ctx/'inventory.py').write_text("import importlib.metadata as m,json\nfrom pathlib import Path\nimport pycisTopic.lda_models,pycisTopic.cistopic_class\nPath('/opt/reference-python-packages.json').write_text(json.dumps({d.metadata['Name']:d.version for d in m.distributions()},indent=2))\n")
        docker='FROM '+base+'\nUSER 0\nCOPY source /opt/original-pycistopic\nCOPY requirements.txt inventory.py /opt/\nRUN python -m venv /opt/reference-env\nRUN /opt/reference-env/bin/python -m pip install --no-cache-dir --report /opt/reference-install.json -r /opt/requirements.txt\nRUN /opt/reference-env/bin/python -m pip install --no-cache-dir --no-deps /opt/original-pycistopic\nRUN /opt/reference-env/bin/python /opt/inventory.py\nRUN /opt/reference-env/bin/python -m pip check > /opt/reference-optional-dependency-gaps.txt; test -s /opt/reference-python-packages.json\nUSER 65532:65532\n'
        inventory=['reference-python-packages.json','reference-install.json','reference-optional-dependency-gaps.txt']
        scope='Native pycisTopic CGS LDA only. Optional other workflows may lack dependencies; report gaps, do not claim full library environment.'
    # Dockerfile FROM needs a local image reference, not a bare config/index ID.
    base_tag='biopack/reference-common-base:c080cf59db52b4b9'
    docker=docker.replace('FROM '+base+'\n','FROM '+base_tag+'\n',1)
    (ctx/'Dockerfile').write_text(docker,encoding='utf8')
    write_json(out/'protocol.json',dict(method=method,source_report_sha256=sha256(source_report),source_commit=s['commit'],base_image=base,
        scope=scope,driver_sha256=sha256(__file__),context_files={str(p.relative_to(ctx)):sha256(p) for p in ctx.rglob('*') if p.is_file()},adapter_authored=False,model_calls=0,manual_reference_preparation=True))
    row=dict(status='started',scope=scope,algorithm_modified=False,scientific_execution='not_run',source_commit=s['commit']);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',base,base_tag],check=True,timeout=60)
            cmd=['docker','build','--progress','plain','-t',tag,str(ctx)];row['command']=cmd
            with (out/'build.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=3600)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Native reference environment failed')
            info=json.loads(process.check_output(['docker','image','inspect',tag],text=True,timeout=60))[0]
            row.update(status='passed',image_id=info['Id'],image_size_bytes=info['Size'],image_tag=tag)
            for name in inventory:
                text=process.check_output(['docker','run','--rm','--network','none','--read-only','--entrypoint','cat',info['Id'],'/opt/'+name],text=True,timeout=60)
                (out/name).write_text(text,encoding='utf8')
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(out/'receipt.json',row);print(json.dumps(row,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('method',choices=['scpred','pycistopic']);p.add_argument('--attempt',type=int,default=1);a=p.parse_args();main(a.method,a.attempt)
