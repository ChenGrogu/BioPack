"""Post-study development checks; run only after all frozen queues terminate.

Fault containers are deliberately failing engineering fixtures, never analyses.
The two positive analyses use complete real counts and frozen native references.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from biopack import process
from biopack.common import read_json, write_json, sha256, require
from evaluation.experiment_judge import native_bulk

SSD = ROOT / 'artifacts/formal-recovery-20261126'
CHAIN = SSD / 'bulk-atac-complete-recovery-03'
IMAGE = 'sha256:14bb3f8055343e04f8674818a02dab772557fce171226c646d509d053bebef4c'
GATES = {
    'posthoc-prompt-parity-02/report.json': {'completed_posthoc_attempts_inspect_outcomes', 'interrupted_incomplete'},
    'multivi-first-step-diagnostics-01/report.json': {'first_step_diagnostics_complete', 'incomplete_diagnostics', 'blocked_diagnostics'},
    'portable-launcher-checks-03/report.json': {'passed_remaining_docker_standalone_only', 'incomplete'},
    'bulk-atac-portable-checks-01/report.json': {'passed_two_differential_standalone_checks', 'incomplete'},
}


def gates():
    records = {}
    for relative, allowed in GATES.items():
        path = SSD / relative
        require(path.is_file() and read_json(path).get('status') in allowed,
                'E_ACTIVE_STUDY', 'Frozen queue has not terminated: ' + relative)
        records[str(path)] = sha256(path)
    return records


def main(output):
    frozen_gates = gates()
    require(sha256(ROOT/'biopack/execution.py')=='ab8d7870745e3a0aa1deb710a988cd2ae690b902884d791a1030269501e87f3e',
            'E_DEVELOPMENT_VERSION','Candidate controller has not been activated')
    from biopack.execution import run
    from biopack.packaging.controller import run_bundle
    from evaluation.formal_serial_recovery_v3 import idle
    output = Path(output).resolve(); output.mkdir(parents=True, exist_ok=False)
    report = dict(status='running', started_utc=datetime.now(timezone.utc).isoformat(), gates=frozen_gates,
        driver_sha256=sha256(__file__), controller_sha256=sha256(ROOT / 'biopack/execution.py'),
        formal_primary_scores_changed=False, engineering_fault_cases=[], metadata_checks=[], analyses=[],
        new_independent_native_fits=0, model_calls=0, monetary_cost=None)
    def save(): write_json(output / 'report.json', report)
    save()
    os.environ['BIOPACK_JOB_ROOT'] = str(output / 'jobs')
    try:
        idle()
        with process.runtime_session():
            # Check R's actual semantics in the unchanged, measured environment.
            expression = r'a<-c("1.6-5","4.3.0.1","1.0.0","01.02-3","1.6-5");b<-c("1.6.5","4.3.0","1.0","1.2.3","1.6-4");for(i in seq_along(a))cat(a[i],b[i],as.integer(package_version(a[i])==package_version(b[i])),"\n",sep="\t")'
            command = ['docker','run','--rm','--read-only','--network','none','--user','65532:65532',
                       '--cap-drop','ALL','--security-opt','no-new-privileges','--memory','512m','--cpus','1',
                       '--tmpfs','/tmp:rw,size=16m,mode=1777','--entrypoint','Rscript',IMAGE,'--vanilla','-e',expression]
            probe = process.run(command, capture_output=True, timeout=60)
            (output / 'r-versions.stdout').write_bytes(probe.stdout)
            (output / 'r-versions.stderr').write_bytes(probe.stderr)
            require(probe.returncode == 0, 'E_VERSION_PROBE', 'Native R metadata probe failed')
            lines = [line.split() for line in probe.stdout.decode('ascii').splitlines() if line.strip()]
            require([line[-1] for line in lines] == ['1','0','1','1','0'], 'E_VERSION_PROBE', 'R numeric semantics differ from candidate')
            report['metadata_checks'].append(dict(name='native_R_version_equality', status='passed', image_id=IMAGE,
                returncode=probe.returncode, stdout_sha256=sha256(output / 'r-versions.stdout')))
            save()

            link_probe = '''import importlib.util,tempfile
from pathlib import Path
s=importlib.util.spec_from_file_location('probe','/probe.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
with tempfile.TemporaryDirectory(dir='/work') as d:
 root=Path(d);out=root/'outputs';out.mkdir();outside=root/'private';outside.write_bytes(b'untouched')
 (out/'result.json').symlink_to(outside)
 try:m.read_report(out,'result.json')
 except m.BioPackError:pass
 else:raise AssertionError('Read through an untrusted link')
 saved,parsed=m.preserve_reports(out);assert saved['result.json']['status']=='untrusted_path_not_read' and not parsed
 m.atomic_json(out/'result.json',{'status':'failed'});assert outside.read_bytes()==b'untouched' and not (out/'result.json').is_symlink()
 (out/'logs').symlink_to(root,target_is_directory=True)
 try:m.copy_runtime_log(out,outside)
 except m.BioPackError:pass
 else:raise AssertionError('Copied through an untrusted log directory')
print('passed Linux report and log symlink checks; zero scientific fits')
'''
            command = ['docker','run','--rm','--read-only','--network','none','--user','65532:65532',
                '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','512m',
                '--tmpfs','/work:rw,size=16m,mode=1777','--mount',
                'type=bind,source='+str(ROOT/'biopack/runtime_evidence.py')+',target=/probe.py,readonly',
                '--entrypoint','python',IMAGE,'-c',link_probe]
            probe = process.run(command,capture_output=True,timeout=60)
            (output/'linux-links.stdout').write_bytes(probe.stdout);(output/'linux-links.stderr').write_bytes(probe.stderr)
            require(probe.returncode==0,'E_PATH_TEST','Linux report/link check failed')
            report['metadata_checks'].append(dict(name='native_Linux_report_symlinks',status='passed',
                image_id=IMAGE,returncode=probe.returncode,stdout_sha256=sha256(output/'linux-links.stdout')))
            save()

            # This image only produces deliberately broken reports. No scientific algorithm runs.
            context = output / 'fault-context'; context.mkdir()
            code = '''import json,os,sys
from pathlib import Path
out=Path('/outputs');mode=os.environ['BIOPACK_TOOL']
if mode=='missing': sys.exit(127)
out.joinpath('provenance.json').write_text(json.dumps({'kind':'engineering_fault_fixture','native_process_returncode':42 if mode=='native_failed' else None}))
if mode=='malformed': out.joinpath('result.json').write_text('{invalid');sys.exit(0)
status='failed' if mode=='native_failed' else 'passed'
out.joinpath('result.json').write_text(json.dumps({'status':status,'outputs':{},'errors':[{'code':'E_NATIVE_FIXTURE','message':'deliberately injected native exit 42'}] if status=='failed' else []}))
sys.exit(9 if mode=='native_failed' else 17)
'''
            (context / 'probe.py').write_text(code, encoding='utf8')
            tag = 'biopack/controller-fault-base:development-01'
            process.run(['docker','tag',IMAGE,tag],check=True,timeout=30)
            (context / 'Dockerfile').write_text('FROM '+tag+'\nCOPY probe.py /opt/controller-fault-probe.py\nENTRYPOINT ["python","/opt/controller-fault-probe.py"]\n', encoding='utf8')
            fault_tag = 'biopack/controller-fault:development-01'
            with (output / 'fault-build.log').open('wb') as log:
                built = process.run(['docker','build','--network','none','-t',fault_tag,str(context)],stdout=log,stderr=process.STDOUT,timeout=120)
            require(built.returncode == 0,'E_BUILD','Engineering fault image build failed')
            fault_image = process.check_output(['docker','image','inspect',fault_tag,'--format','{{.Id}}'],text=True,timeout=30).strip()
            report['fault_image_id'] = fault_image
            request = CHAIN / 'matrices/all_nuclear/request.json'
            cid = read_json(request)['contract_id']
            for mode, code, rc in [('passed_nonzero','E_EXECUTION',17),('malformed','E_OUTPUT',0),
                                   ('missing','E_EXECUTION',127),('native_failed','E_NATIVE_FIXTURE',9)]:
                dest = output / ('fault-' + mode)
                result = run(mode,request,dest,'docker',fault_image,tool_record={'contract_id':cid,'assets':[]})
                require(result['status']=='failed' and result['errors'][0]['code']==code
                        and result['runtime_process_returncode']==rc and result['outputs']=={},
                        'E_FAULT_TEST','Unexpected failure classification')
                retained = result['original_runtime_reports']
                if mode=='missing': require(retained['result.json']['status']=='absent','E_FAULT_TEST','Invented report')
                else:
                    for name in ('result.json','provenance.json'):
                        require(sha256(dest / retained[name]['path'])==retained[name]['sha256'],'E_FAULT_TEST','Raw evidence changed')
                report['engineering_fault_cases'].append(dict(mode=mode,status='passed_expected_failure',
                    runtime_process_returncode=rc,result_sha256=sha256(dest/'result.json'),scientific_fits=0))
                save()

            # The accepted real edgeR implementation is unchanged; only host handling changes.
            bundle_path = Path('D:/BioPack/formal-study-20261125/portable-bulk-atac-complete-01/edger-atac-biological.bundle.json')
            original_prov = read_json(CHAIN / 'differential/all_nuclear/edger/singularity/provenance.json')
            helper = original_prov['runtime_helper_image_id']
            require(helper.startswith('sha256:') and len(helper)==71,'E_IMAGE','Missing measured SIF helper identity')
            for runtime in ('docker','singularity'):
                dest = output / ('edger-' + runtime); tick=time.monotonic()
                result = run_bundle(bundle_path,request,dest,runtime,helper if runtime=='singularity' else None)
                require(result['status']=='passed' and result['runtime_process_returncode']==0,'E_ANALYSIS','Real analysis failed')
                comparison = native_bulk(dest,CHAIN/'differential/all_nuclear/edger/original',
                    {'effect':'logFC','statistic':'F','pvalue':'PValue','padj':'FDR'})
                report['analyses'].append(dict(method='edgeR',runtime=runtime,status='passed',
                    request_sha256=sha256(request),image_id=IMAGE,comparison=comparison,
                    elapsed_seconds=time.monotonic()-tick,result_sha256=sha256(dest/'result.json')))
                save()
        report['status']='passed_development_runtime_checks'
    except Exception as exc:
        report.update(status='failed_development_runtime_checks',code=getattr(exc,'code','E_CHECK'),error=str(exc))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'])


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args();main(args.output)
