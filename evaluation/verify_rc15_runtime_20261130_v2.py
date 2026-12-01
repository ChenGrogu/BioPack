"""Real WSL path/build/read checks; these are engineering, not omics analyses."""
from pathlib import Path
import json,os,sys,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc15'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import sha256,write_json,read_json,require
from biopack.packaging.runtime_diagnostics import missing_wsl_context


def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/rc15-runtime-check-02';out.mkdir(exist_ok=False)
    report=dict(status='running',scientific_analysis=False,production_changed=False,steps=[])
    def save():write_json(out/'report.json',report)
    def call(name,args):
        tick=time.monotonic();r=process.run(args,capture_output=True,timeout=180)
        (out/(name+'.stdout.bin')).write_bytes(r.stdout);(out/(name+'.stderr.bin')).write_bytes(r.stderr)
        report['steps'].append(dict(name=name,returncode=r.returncode,elapsed_seconds=time.monotonic()-tick));save()
        require(r.returncode==0,'E_ENGINEERING',name+' failed');return r.stdout.decode('utf8',errors='replace')
    save()
    try:
        prior=Path('D:/BioPack/gpb-capability-study-20261130/wnn-attempt-03/package/methods/paired_rna_atac_wnn/attempt-a9f96583')
        log=(prior/'build.log').read_text(encoding='utf8',errors='replace')
        diagnostic=missing_wsl_context(prior/'context',log)
        require(diagnostic is not None and diagnostic['runtime_path_currently_readable'] is True,'E_ENGINEERING','Expected real recorded failure and recovered read-only stat')
        write_json(out/'recorded-failure-diagnostic.json',diagnostic)
        report['recorded_failure']=dict(log=str(prior/'build.log'),sha256=sha256(prior/'build.log'),stat_ran=True,original_failure_reclassified_as_method_error=False)
        context=out/'context with spaces';context.mkdir();(context/'marker.json').write_text('{"engineering_probe":"rc15-runtime-transport"}\n')
        base='sha256:18185bd3c60389a9a94d58e67356857a540be6388cb58e843faaf3b190ad3591'
        base_tag='biopack/engineering-runtime-base:rc15-20261130-02'
        call('tag-local-base',['docker','tag',base,base_tag])
        require(call('inspect-base',['docker','image','inspect',base_tag,'--format','{{.Id}}']).strip()==base,'E_ENGINEERING','Base tag differs')
        (context/'Dockerfile').write_text('FROM '+base_tag+'\nCOPY marker.json /opt/biopack-runtime-marker.json\n')
        tag='biopack/engineering-runtime-check:rc15-20261130-02'
        call('build',['docker','build','--network','none','-t',tag,str(context)])
        image=call('inspect',['docker','image','inspect',tag,'--format','{{.Id}}']).strip()
        code='import json; d=json.load(open("/opt/biopack-runtime-marker.json")); assert d["engineering_probe"]=="rc15-runtime-transport"; print(json.dumps(d))'
        output=call('run',['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python',image,'-c',code])
        require(json.loads(output)['engineering_probe']=='rc15-runtime-transport','E_ENGINEERING','Container marker differs')
        report.update(status='passed_engineering_runtime_checks',image_id=image,scope='Actual offline Docker build and nonroot execution from a spaced Windows path, plus actual WSL stat of a previously failing context; no scientific capability or new runtime portability claim')
    except Exception as exc:report.update(status='failed',error=str(exc))
    save();print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':
    with process.runtime_session():main()
