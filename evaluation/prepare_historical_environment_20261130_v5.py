"""Qualify publication-era Scanpy scripts; no analysis or full-paper reproduction claim."""
from pathlib import Path
import os,sys,json,time,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require

def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/historical-environment-05';out.mkdir(exist_ok=False);ctx=out/'context';ctx.mkdir()
    source=Path('D:/BioPack/gpb-capability-study-20261130/historical-source-01');receipt=read_json(source/'receipt.json');shutil.copyfile(source/'scanpy-scripts.tar.gz',ctx/'scanpy-scripts.tar.gz')
    assets=Path('D:/BioPack/gpb-capability-study-20261130/historical-build-assets-01')
    for row in read_json(assets/'downloads.json'):
        require(row['status']=='downloaded' and sha256(assets/row['name'])==row['sha256'],'E_CHECKSUM','Historical build asset changed')
        shutil.copyfile(assets/row['name'],ctx/row['name'])
    ig=Path('D:/BioPack/gpb-capability-study-20261130/historical-build-assets-02');igr=read_json(ig/'download.json');require(sha256(ig/'igraph-0.8.0.tar.gz')==igr['sha256'],'E_CHECKSUM','igraph source changed');shutil.copyfile(ig/'igraph-0.8.0.tar.gz',ctx/'igraph-0.8.0.tar.gz')
    pins=['scanpy==1.4.3','anndata==0.6.19','numpy==1.17.5','scipy==1.2.3','pandas==0.25.3','h5py==2.9.0','matplotlib==3.1.3','scikit-learn==0.22.2.post1','statsmodels==0.10.2','umap-learn==0.3.10','numba==0.48.0','llvmlite==0.31.0','python-igraph==0.8.0','louvain==0.6.2','leidenalg==0.7.0','loompy==2.0.17','rpy2==3.2.7','cffi==1.14.0','adjustText==0.7.3','click==7.0','networkx==2.4','joblib==0.14.1','seaborn==0.10.0','patsy==0.5.1','packaging==20.3','setuptools==57.5.0','wheel==0.37.1']
    (ctx/'requirements.txt').write_text('\n'.join(pins)+'\n')
    dockerfile='''FROM biopack/paper2020-r-base:fixed
USER root
COPY openssl-1.1.1w.tar.gz Python-3.7.17.tar.xz /opt/historical-build/
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ make perl libffi-dev libxml2-dev zlib1g-dev libbz2-dev liblzma-dev libreadline-dev libsqlite3-dev pkg-config && rm -rf /var/lib/apt/lists/*
RUN cd /opt/historical-build && tar -xf openssl-1.1.1w.tar.gz && cd openssl-1.1.1w && ./config --prefix=/opt/legacy-openssl --openssldir=/etc/ssl shared && make -j2 && make install_sw
ENV LD_LIBRARY_PATH=/opt/legacy-python/lib:/opt/legacy-openssl/lib:$LD_LIBRARY_PATH
RUN cd /opt/historical-build && tar -xf Python-3.7.17.tar.xz && cd Python-3.7.17 && ./configure --prefix=/opt/legacy-python --with-openssl=/opt/legacy-openssl --enable-shared && make -j2 && make install
COPY igraph-0.8.0.tar.gz /opt/historical-build/
RUN cd /opt/historical-build && tar -xf igraph-0.8.0.tar.gz && cd igraph-0.8.0 && ./configure --prefix=/opt/legacy-igraph --disable-shared --enable-static CFLAGS="-fPIC -std=gnu99 -Wno-error=implicit-function-declaration -Wno-error=incompatible-pointer-types" && make -j2 && make install
ENV PKG_CONFIG_PATH=/opt/legacy-igraph/lib/pkgconfig
COPY requirements.txt scanpy-scripts.tar.gz /opt/historical-build/
RUN /opt/legacy-python/bin/python3.7 -m venv /opt/paper2020 && /opt/paper2020/bin/python -m pip install --no-cache-dir -r /opt/historical-build/requirements.txt && /opt/paper2020/bin/python -m pip install --no-cache-dir /opt/historical-build/scanpy-scripts.tar.gz
RUN /opt/paper2020/bin/python -c "import scanpy as sc, scanpy_scripts as ss; from rpy2.robjects.packages import importr; assert sc.__version__=='1.4.3'; h=importr('harmony'); assert callable(ss.lib.simple_default_pipeline); print('original_api_loaded')"
USER 65532:65532
'''
    (ctx/'Dockerfile').write_text(dockerfile,encoding='utf8')
    base='sha256:dee19e951da90bcde05c28ee529da66d47b84ee8d472f8a89e430269ed38c3cd'
    report=dict(status='running',purpose='Historical original environment qualification only',source=receipt,dependency_pins=pins,base_image_id=base,prior_attempt='historical-environment-04',repair='Original igraph0.8 C uses pre-C23 signatures. Compile with gnu99 and old-compatible warning severity, no source/algorithm changes. Separate build inputs to preserve unaffected compiler cache.',igraph_source=igr,build_assets=read_json(assets/'downloads.json'),selection='Scanpy1.4.3 paper-exact; scanpy-scripts last reachable commit before publication inferred; Python3.7/R compatibility environment reconstructed, not authors exact lock',dockerfile_sha256=sha256(ctx/'Dockerfile'));write_json(out/'report.json',report);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',base,'biopack/paper2020-r-base:fixed'],check=True,timeout=45)
            with (out/'build.log').open('wb') as log:r=process.run(['docker','build','--pull=false','--tag','biopack/paper2020-native:qualification05','--file',str(ctx/'Dockerfile'),str(ctx)],stdout=log,stderr=process.STDOUT,timeout=1800)
            report['build_returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Historical environment build failed')
            info=json.loads(process.check_output(['docker','image','inspect','biopack/paper2020-native:qualification05'],text=True,timeout=45))[0]
            from biopack.packaging.native_python import probe
            inv=probe(info['Id'],'/opt/paper2020/bin/python');write_json(out/'native-python-inventory.json',inv)
            report.update(status='passed_environment_only',image_id=info['Id'],inventory_sha256=sha256(out/'native-python-inventory.json'))
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_BUILD'),error=str(exc))
    report['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',report);print(report['status'],flush=True)
if __name__=='__main__':main()
