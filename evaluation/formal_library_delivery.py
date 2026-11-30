"""Register accepted real-data components without rebuilding scientific images.

New metadata receipts preserve original deliveries and failures. Inventory
probes are not analyses; hardlinks are not independent backups.
"""
import argparse
import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.packaging.environments import probe
from biopack.registry import register_bundle

SSD=ROOT/'artifacts/formal-recovery-20261126'
STUDY=Path('D:/BioPack/formal-study-20261125')


def terminal_reports():
    expected={
        'posthoc-prompt-parity-02/report.json':{'completed_posthoc_attempts_inspect_outcomes','interrupted_incomplete'},
        'multivi-first-step-diagnostics-01/report.json':{'first_step_diagnostics_complete','incomplete_diagnostics','blocked_diagnostics'},
        'portable-launcher-checks-03/report.json':{'passed_remaining_docker_standalone_only','incomplete'},
        'bulk-atac-portable-checks-01/report.json':{'passed_two_differential_standalone_checks','incomplete'},
    }
    result={}
    for path,states in expected.items():
        source=SSD/path;require(source.is_file() and read_json(source)['status'] in states,'E_ACTIVE_STUDY','Frozen queue still active: '+path)
        result[str(source)]=sha256(source)
    return result


def link_or_copy(source,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    try:os.link(source,target);mode='same_volume_hardlink'
    except OSError:shutil.copyfile(source,target);mode='copy'
    require(sha256(source)==sha256(target),'E_CHECKSUM','Delivery copy differs')
    return mode


def accepted_initial_rows(rows,method,image):
    accepted=[r for r in rows if r.get('execution_status')=='passed']
    require(all(r['method']==method for r in rows),'E_EVIDENCE','Mixed method evidence')
    require(len(accepted)==6 and all(r.get('status')=='passed_byte_integrity' and r.get('image_id')==image for r in accepted),
            'E_EVIDENCE','Expected six accepted original executions')
    identities={(r['dataset'],r['runtime']) for r in accepted}
    datasets={r['dataset'] for r in accepted}
    require(len(datasets)==3 and identities=={(d,r) for d in datasets for r in ('docker','singularity-helper')},
            'E_EVIDENCE','Missing or repeated dataset/runtime evidence')
    return accepted


def main(output):
    gates=terminal_reports()
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    report=dict(status='preparing',created_utc=datetime.now(timezone.utc).isoformat(),gates=gates,
        driver_sha256=sha256(__file__),environments=[],methods=[],new_scientific_fits=0,new_images_built=0,
        human_measurements=0,hardlinks_are_not_independent_backups=True,formal_primary_scores_changed=False)
    def save():write_json(output/'delivery-index.json',report)
    save()
    try:
        launchers=read_json(SSD/'portable-launcher-checks-03/report.json')
        launcher_rows={r['method']:r for r in launchers['carried_runs']+launchers['runs']}
        bulk_launchers={r['method']:r for r in read_json(SSD/'bulk-atac-portable-checks-01/report.json')['runs']}
        chain=read_json(SSD/'bulk-atac-complete-recovery-03/report.json')
        require(chain['status']=='passed','E_EVIDENCE','Complete bulk ATAC chain not accepted')
        folders=sorted((STUDY/'portable-initial-methods-01').glob('environment-*'))+[STUDY/'portable-bulk-atac-complete-01']
        inventories={}
        with process.runtime_session():
            for number,source in enumerate(folders,1):
                destination=output/('environment-'+str(number));destination.mkdir()
                # Retain original files and image bytes; only new bundle metadata below changes.
                for path in source.rglob('*'):
                    if path.is_file():link_or_copy(path,destination/path.relative_to(source))
                bundles=sorted(source.glob('*.bundle.json'))
                image_ids={read_json(p)['image_id'] for p in bundles}
                require(len(image_ids)==1,'E_IMAGE','Environment contains different images')
                image=next(iter(image_ids));inventory=probe(image);inventories[image]=inventory
                write_json(destination/'software-inventory.json',inventory)
                report['environments'].append(dict(image_id=image,folder=destination.name,
                    software_inventory_sha256=sha256(destination/'software-inventory.json'),inventory_status='measured_not_analysis'))
                for original in bundles:
                    bundle=copy.deepcopy(read_json(original));method=bundle['tool']['tool_id']
                    evidence_path=original.parent/bundle['evidence']['path']
                    require(sha256(evidence_path)==bundle['evidence']['sha256'],'E_CHECKSUM','Original evidence changed')
                    evidence=read_json(evidence_path)
                    if number<=3:
                        rows=accepted_initial_rows(evidence['runs'],method,image)
                        launch=launcher_rows[method]
                        require(launch['status']=='passed' and launch['comparison']['status']=='passed'
                            and launch['bundle_sha256']==sha256(original),'E_EVIDENCE','Standalone/native comparison not accepted')
                        require(sha256(Path(launch['output'])/'result.json')==launch['result_sha256'],'E_CHECKSUM','Launcher result changed')
                        validation=dict(interface_and_execution='passed',docker='passed',singularity='passed',apptainer='not_run',
                            scientific_fidelity='passed',standalone_launcher='passed',data_kind='complete_public_inputs',
                            request_hashes=sorted({r['request']['sha256'] for r in rows}))
                        scope=dict(runtime='Docker WSL and native SingularityCE in nonroot offline Docker helper; direct host/HPC not_run; Apptainer not_run for these complete inputs',
                            original_method='Independent comparison on the recorded standalone input; other study comparisons remain in their reports',
                            launch=launch,recorded_requests=[r['request'] for r in rows],
                            earlier_failed_rows=[r for r in evidence['runs'] if r.get('execution_status')!='passed'])
                    else:
                        validation={**bundle['validation'],'interface_and_execution':'passed','data_kind':'complete_public_inputs',
                            'request_hashes':[]}
                        scope=dict(runtime=bundle['runtime_scope'],source_report_sha256=sha256(evidence_path),
                            original_method='Complete chain report and direct SIF comparisons retained',direct_hpc='not_run')
                        if method!='featurecounts-atac-paired':
                            short=method.split('-')[0];launch=bulk_launchers[short]
                            require(launch['status']=='passed' and launch['comparison']['status']=='passed'
                                and launch['bundle_sha256']==sha256(original),'E_EVIDENCE','Bulk launcher comparison not accepted')
                            validation.update(standalone_launcher='passed',request_hashes=[launch['request_sha256']]);scope['launch']=launch
                        else:validation['standalone_launcher']='not_run'
                    bundle.update(validation=validation,software_inventory=inventory,
                        build_target={'os':'linux','architecture':'amd64','device':'cpu','python_environment':inventory['python_environment']},
                        source_delivery={'bundle_sha256':sha256(original),'path':str(original),'metadata_only_update':True},
                        runtime_scope=scope['runtime'])
                    bundle['tool']['image']=image
                    bundle['tool']['runtime_validation']={k:validation[k] for k in ('docker','singularity','apptainer')}
                    bundle['tool']['status']='adapted_with_recorded_validation'
                    # Replace the metadata leaf, not the source hardlink.
                    target=destination/original.name;temporary=destination/(original.name+'.new')
                    write_json(temporary,bundle);os.replace(temporary,target)
                    write_json(destination/'evidence'/(method+'.library-scope.json'),scope)
                    record=register_bundle(target)
                    report['methods'].append(dict(tool_id=method,bundle=str(target),bundle_sha256=sha256(target),
                        source_bundle_sha256=sha256(original),image_id=image,validation=validation,registration=record['status']))
                    save()
        report['status']='registered_accepted_components_with_measured_inventories'
    except Exception as exc:
        report.update(status='incomplete',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();main(a.output)
