"""Development-only shared SingleR/scmap image, no automatic onboarding claim."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.packaging.generator import make_context

def main(attempt):
    study=Path('D:/BioPack/formal-study-20261125');dest=study/f'scrna-shared-build-{attempt:02d}';dest.mkdir(exist_ok=False)
    base='sha256:f5da1c7b03a8270463742957fdffe59464b23f4e55a8050e4273e50abac0ddba'
    base_tag='biopack/formal-scrna-base:20261125';process.run(['docker','tag',base,base_tag],check=True)
    source=Path('D:/BioPack/arena-annotation-20261125/downloads-02/scmap_1.28.0.tar.gz')
    pins=read_json(study/'scmap-resolve-02/apt-lock.json')
    cap={'capability_id':'scmap-reference','contract_id':'cell_annotation/reference_transfer@1.0.0','entrypoint':'scmap::selectFeatures -> indexCluster -> scmapCluster','source_ids':['scmap-1.28.0'],'required_assets':[],'evidence':[{'file':'R/CoreMethods.R; R/AllGenerics.R','meaning':'500 reference-selected features, cluster medians and native similarity consensus with abstention'}]}
    generated={'adapter_python':(ROOT/'adapters/scmap/adapter.py').read_text(encoding='utf-8'),'supporting_files':[{'path':'helpers/run_scmap.R','content':(ROOT/'adapters/scmap/run_scmap.R').read_text(encoding='utf-8')},{'path':'helpers/run_singler.R','content':(ROOT/'adapters/singler/run_singler.R').read_text(encoding='utf-8')}],'pip_requirements':[],'apt_packages':pins,'install_commands':[['R','CMD','INSTALL','source-archives/scmap_1.28.0.tar.gz'],['Rscript','--vanilla','-e','stopifnot(as.character(packageVersion("scmap"))=="1.28.0",as.character(packageVersion("SingleR"))=="2.8.0");p<-installed.packages();write.table(p[,c("Package","Version","LibPath")],"/opt/biopack/installed-r-packages.tsv",sep="\\t",quote=FALSE,row.names=FALSE)']],'algorithm_modified':False}
    sources={'sources':[{'source_id':'scmap-1.28.0','original':'https://bioconductor.posit.co/packages/3.20/bioc/src/contrib/scmap_1.28.0.tar.gz','commit':'2214cd6','snapshot_sha256':sha256(source)}]}
    context=dest/'context';tool=make_context(context,cap,generated,sources,base_tag)
    (context/'source-archives').mkdir();shutil.copyfile(source,context/'source-archives'/source.name)
    shutil.copyfile(ROOT/'adapters/singler/adapter.py',context/'singler_adapter.py')
    tool.update(version='1.28.0',adapter_version='0.1.0',origin='developer_authored_upstream_adapter',original_package={'name':'scmap','version':'1.28.0'},adapter_auxiliary_files=['helpers/run_scmap.R'])
    single=read_json(ROOT/'artifacts/arena-singler-20261125/tool.json');single['adapter']='singler_adapter:run'
    write_json(context/'tools/registry.json',{'tools':[tool,single]});write_json(dest/'tools.json',{'tools':[tool,single]})
    write_json(context/'context-manifest.json',{'files':[{'path':str(p.relative_to(context)).replace('\\','/'),'sha256':sha256(p)} for p in sorted(context.rglob('*')) if p.is_file() and p.name!='context-manifest.json']})
    tag=f'biopack/formal-scrna-shared:20261125-a{attempt:02d}';cmd=['docker','build','--progress','plain','--tag',tag,str(context)]
    row={'stage':'development_build','origin':'developer_authored','base_image_id':base,'source_sha256':sha256(source),'context_sha256':sha256(context/'context-manifest.json'),'command':cmd,'status':'started','model_calls':0};write_json(dest/'receipt.json',row);start=time.monotonic()
    try:
        with (dest/'build.log').open('w',encoding='utf-8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=1800)
        row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Build failed; see preserved log')
        info=json.loads(process.check_output(['docker','image','inspect',tag],text=True))[0]
        row.update(status='passed',image_id=info['Id'],image_size_bytes=info['Size'],image_tag=tag)
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);main(p.parse_args().attempt)
