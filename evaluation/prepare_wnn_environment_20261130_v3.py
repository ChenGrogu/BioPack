"""Compose measured compatible R packages from two immutable existing images."""
from pathlib import Path
import json,sys,time,os
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.environments import probe


def main():
    source=ROOT/'artifacts/gpb-capability-execution-20261130/wnn-environment-review-01'
    out=Path('D:/BioPack/gpb-capability-study-20261130/wnn-environment-03');out.mkdir(parents=True,exist_ok=False)
    ctx=out/'context';ctx.mkdir()
    a=read_json(source/'seurat.json');b=read_json(source/'signac.json');extra=read_json(source/'required-extra-packages.json')
    require(a['version']==b['version'] and not read_json(source/'report.json')['version_conflicts'],'E_ENVIRONMENT','Incompatible R metadata')
    lines=['FROM biopack/wnn-signac-source:fixed AS signac','FROM biopack/wnn-seurat-source:fixed','USER root','ENV R_LIBS_USER=/usr/local/lib/R/site-library']
    for x in extra:
        package=x['Package'];p=x['LibPath']+'/'+package
        require(package.replace('.','').isalnum() and p.startswith(('/usr/lib/R/','/usr/local/lib/R/')),'E_PATH','Unexpected package path')
        lines.append('COPY --from=signac '+p+' '+p)
    checks={x['Package']:x['Version'] for x in extra};checks.update(Seurat='5.2.1',SeuratObject='5.0.2')
    code='library(Seurat);library(Signac);'+''.join('stopifnot(packageVersion('+json.dumps(k)+')==package_version('+json.dumps(v)+'));' for k,v in checks.items())+'cat("environment_load_passed\\n")'
    lines += ['RUN '+json.dumps(['Rscript','--vanilla','-e',code]),'USER 65532:65532']
    (ctx/'Dockerfile').write_text('\n'.join(lines)+'\n',encoding='utf8')
    report=dict(status='running',purpose='Environment reuse/API loading only; no WNN analysis',prior_attempts=['wnn-environment-01','wnn-environment-02'],compatibility_change='Set R_LIBS_USER to system site library so WNN uses Seurat5, leaving original scPred4 environment untouched; compare R versions with package_version to preserve equivalent dash/dot notation',sources=[a['image_id'],b['image_id']],copied_packages=extra,source_metadata_sha256=sha256(source/'report.json'),dockerfile_sha256=sha256(ctx/'Dockerfile'))
    write_json(out/'report.json',report);start=time.monotonic()
    try:
        for img,tag in [(a['image_id'],'biopack/wnn-seurat-source:fixed'),(b['image_id'],'biopack/wnn-signac-source:fixed')]:
            process.run(['docker','tag',img,tag],check=True,timeout=45)
        with process.runtime_session(),(out/'build.log').open('wb') as log:
            r=process.run(['docker','build','--pull=false','--network','none','--tag','biopack/wnn-native:5.2.1-signac1.14.0','--file',str(ctx/'Dockerfile'),str(ctx)],stdout=log,stderr=process.STDOUT,timeout=1800)
        require(r.returncode==0,'E_BUILD','Environment composition failed')
        img=json.loads(process.check_output(['docker','image','inspect','biopack/wnn-native:5.2.1-signac1.14.0'],text=True,timeout=45))[0]
        inventory=probe(img['Id']);write_json(out/'software-inventory.json',inventory)
        report.update(status='passed_environment_only',image_id=img['Id'],image_size_bytes=img['Size'],inventory_sha256=sha256(out/'software-inventory.json'))
    except Exception as exc:report.update(status='failed',error=str(exc),code=getattr(exc,'code','E_ENVIRONMENT'))
    report['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',report);print(report['status'],flush=True)


if __name__=='__main__':main()
