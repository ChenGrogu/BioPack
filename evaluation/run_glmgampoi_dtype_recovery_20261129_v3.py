"""Explicit developer serialization repair; never rewrite the frozen failure."""
from pathlib import Path
import difflib
import os
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.development/gpb-0.8.4rc3'))
os.environ['BIOPACK_ROOT'] = str(ROOT / '.development/gpb-0.8.4rc3')
from biopack import process
from biopack.common import read_json, write_json, sha256, require, contract
from biopack.execution import run
from biopack.packaging.controller import convert_sif
from biopack.packaging.delivery import prepare_delivery
from biopack.packaging.environments import probe
from biopack.study import verify_files
from evaluation.experiment_judge import native_bulk
from evaluation.experiment_storage import run_with_receipt


def main():
    old = ROOT / 'artifacts/gpb-prospective-20261129/batch-01/glmgampoi__full'
    state = read_json(old / 'state.json')
    lock_path = ROOT / 'artifacts/gpb-prospective-20261129/selection-01/lock.json'
    lock = read_json(lock_path); verify_files(lock['files'])
    case = next(c for c in lock['cases'] if c['id'] == 'glmgampoi')
    out = ROOT / 'artifacts/gpb-next-stage-20261129/glmgampoi-dtype-recovery-03'
    out.mkdir(exist_ok=False)
    ctx = out / 'context'; ctx.mkdir(); (ctx / 'helpers').mkdir()
    record = dict(status='running', prior_state_sha256=sha256(old/'state.json'), lock_sha256=sha256(lock_path),
                  driver_sha256=sha256(__file__), model_calls=0, automatic_success=False,
                  intervention='Developer-edited Python/R numeric interchange; original glm_gp/test_de formulas, source and parameters unchanged',
                  runs=[], build='not_run', sif_build='not_run', scientific_fidelity='not_run',
                  historical_acceptance_changed=False, monetary_cost=None)
    save = lambda: write_json(out/'report.json', record)
    save(); started=time.monotonic()
    try:
        origin = old / 'repair-00/context'
        patches=[]
        py=(origin/'generated_adapter.py').read_text(encoding='utf8')
        repaired=py.replace("    # C-order samples-by-genes bytes are column-major genes-by-samples in R.", """    # Preserve the selected input's storage class across Python/R. This is a
    # representation repair, not rounding or a change in the scientific scale.
    source_dtype = str(matrix.dtype)
    r_storage = 'integer' if np.issubdtype(matrix.dtype, np.integer) else 'double'
    if r_storage == 'integer':
        require((values <= np.iinfo(np.int32).max).all(), 'E_DTYPE',
                'Integer source exceeds R integer range; do not silently change solver representation')
    # C-order samples-by-genes bytes are column-major genes-by-samples in R.""")
        repaired=repaired.replace("'samples': adata.obs_names.tolist(), 'genes': adata.var_names.tolist(),", "'source_dtype': source_dtype, 'r_storage': r_storage,\n        'samples': adata.obs_names.tolist(), 'genes': adata.var_names.tolist(),")
        repaired=repaired.replace("'encoding': 'little-endian float64',", "'encoding': 'little-endian float64 wire; restore declared R storage', 'source_dtype': source_dtype, 'r_storage': r_storage,")
        rr=(origin/'helpers/glmgampoi_run.R').read_text(encoding='utf8')
        fixed=rr.replace("stopifnot(length(y) == ns*ng)", """stopifnot(length(y) == ns*ng)
stopifnot(m$r_storage %in% c('integer', 'double'))
if (m$r_storage == 'integer') {
  stopifnot(all(is.finite(y)), all(y >= 0), all(y == floor(y)), all(y <= .Machine$integer.max))
  y <- as.integer(y)
}
stopifnot(typeof(y) == m$r_storage)
writeLines(c(paste0('source_dtype=', m$source_dtype), paste0('r_storage=', typeof(y))), file.path(out, 'numeric-representation.txt'))""")
        for name, before, after in [('generated_adapter.py',py,repaired),('helpers/glmgampoi_run.R',rr,fixed)]:
            require(before!=after,'E_PATCH','Expected serialization change missing')
            (ctx/name).write_text(after,encoding='utf8')
            patches.extend(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='old/'+name,tofile='new/'+name))
        (out/'serialization.patch').write_text(''.join(patches),encoding='utf8')
        tool=read_json(state['tool']);tool.update(adapter_version='0.2.1-dtype-recovery',origin='model_generated_then_developer_serialization_repair')
        write_json(ctx/'registry.json',{'tools':[tool]})
        (ctx/'Dockerfile').write_text('FROM biopack/glmgampoi-dtype-parent:20261129-03'+'\nUSER 0\nCOPY generated_adapter.py /opt/biopack/generated_adapter.py\nCOPY helpers/glmgampoi_run.R /opt/biopack/helpers/glmgampoi_run.R\nCOPY registry.json /opt/biopack/tools/registry.json\nUSER 65532:65532\n',encoding='utf8')
        record['context_files']={p.relative_to(ctx).as_posix():sha256(p) for p in ctx.rglob('*') if p.is_file()};save()
        with process.runtime_session():
            require(not process.check_output(['docker','ps','-q'],text=True,timeout=180).strip(),'E_ACTIVE_JOB','Serial analysis required')
            check=process.run(['docker','image','inspect',state['image_id']],capture_output=True,timeout=30)
            if check.returncode:
                migration=read_json(old/'image-storage-migration.json')
                archive=next(Path(f['path']) for f in migration['files'] if f['sha256']==state['artifacts']['docker_archive']['sha256'])
                require(sha256(archive)==state['artifacts']['docker_archive']['sha256'],'E_CHECKSUM','Old archive changed')
                with archive.open('rb') as stream, (out/'restore.log').open('wb') as log:
                    process.run(['docker','load'],stdin=stream,stdout=log,stderr=process.STDOUT,timeout=300,check=True)
                record['restored_base_archive']=str(archive);save()
            process.run(['docker','tag',state['image_id'],'biopack/glmgampoi-dtype-parent:20261129-03'],check=True,timeout=30)
            with (out/'build.log').open('wb') as log:
                process.run(['docker','build','--network','none','--iidfile',str(out/'image-id.txt'),str(ctx)],stdout=log,stderr=process.STDOUT,timeout=600,check=True)
            image=(out/'image-id.txt').read_text().strip();tool['image']=image
            write_json(out/'tool.json',tool);record.update(build='passed',image_id=image);save()
            jobs=out/'runtime-jobs';os.environ['BIOPACK_JOB_ROOT']=str(jobs)
            for backend in ('docker','singularity'):
                if backend=='singularity':
                    artifacts=convert_sif(image,out/'images',{'sif_builder_image':lock['sif_builder_image'],'build_timeout_seconds':900})
                    record.update(artifacts=artifacts,sif_build=artifacts['sif']['status']);save()
                    require(artifacts['sif']['status']=='passed','E_SIF','Conversion failed')
                for i,request in enumerate(case['requests']):
                    verify_files(lock['files']);dest=out/backend/str(i)
                    row=dict(runtime=backend,request=request,request_sha256=sha256(request),output=str(dest),status='running');record['runs'].append(row);save()
                    try:
                        result=run_with_receipt(run,jobs,tool['tool_id'],request,dest,backend,tool_record=tool,
                            image=image if backend=='docker' else str(out/'images/image.sif'),
                            runtime_helper=lock['singularity_helper'] if backend=='singularity' else None)
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors')))
                        row.update(interface='passed',result_sha256=sha256(dest/'result.json'),
                            numeric_representation=(dest/'numeric-representation.txt').read_text())
                        row['comparison']=native_bulk(dest,case['references'][i]['path'],case['comparator']['columns'])
                        row['status']='passed'
                    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_COMPARE'),error=str(exc))
                    save()
            require(len(record['runs'])==4 and all(r['status']=='passed' for r in record['runs']),'E_FIDELITY','Four comparisons did not pass')
            record['scientific_fidelity']='passed';save()
            delivery=Path('D:/BioPack/gpb-next-stage-20261129/glmgampoi-dtype-recovery-03');delivery.mkdir(parents=True,exist_ok=False)
            for name in ('image.docker.tar','image.sif'):
                shutil.copyfile(out/'images'/name,delivery/name)
                require(sha256(delivery/name)==sha256(out/'images'/name),'E_CHECKSUM','Delivery changed')
            shutil.copytree(ctx,delivery/'adapter-source')
            shutil.copyfile(out/'serialization.patch',delivery/'serialization.patch')
            for request in map(Path,case['requests']):
                data=delivery/'examples'/request.parent.name;data.mkdir(parents=True)
                shutil.copyfile(request,data/'request.json')
                for desc in read_json(request)['inputs'].values():
                    relative=Path(desc['path']);require(not relative.is_absolute() and '..' not in relative.parts,'E_PATH','Nonportable input')
                    shutil.copyfile(request.parent/relative,data/relative)
                    require(sha256(data/relative)==desc['sha256'],'E_CHECKSUM','Input changed')
            inventory=probe(image);write_json(delivery/'software-inventory.json',inventory)
            bundle=dict(bundle_version='1.0.0',contract_id=tool['contract_id'],contract_lifecycle=contract(tool['contract_id'])['lifecycle'],
                tool=tool,image_id=image,assets=[],artifacts=record['artifacts'],software_inventory=inventory,
                build_target=case['target'],generation=dict(model_calls=0,manual_adapter_modifications=['serialization.patch'],automatic_success=False),
                validation=dict(interface_and_execution='passed',scientific_fidelity='passed',docker='passed',singularity='passed',apptainer='not_run',direct_host_sif='not_run',
                    runtime_scope='Nonroot offline Docker; native SingularityCE inside nonroot Docker helper',request_count=2,actual_analysis_runs=4))
            write_json(delivery/'bundle.json',bundle);prepare_delivery(delivery/'bundle.json')
            (delivery/'REPAIR.md').write_text('Developer serialization repair: preserve input integer storage in R. Original glmGamPoi 1.18.0 formulas, parameters, frozen inputs/references and rtol=1e-6, atol=1e-8 unchanged. Two full standardized real datasets, two runtimes. Not an automatic success; original failed attempt retained. R integer range is explicit. No proof for arbitrary dtype/platform.\n',encoding='utf8')
            record.update(status='passed_development_recovery',bundle=str(delivery/'bundle.json'),bundle_sha256=sha256(delivery/'bundle.json'))
        verify_files(lock['files'])
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_RECOVERY'),error=str(exc))
    record['elapsed_seconds']=time.monotonic()-started;save()
    if record.get('bundle'):
        delivery=Path(record['bundle']).parent;shutil.copyfile(out/'report.json',delivery/'recovery-evidence.json')
        write_json(delivery/'checksums.json',{p.relative_to(delivery).as_posix():sha256(p) for p in delivery.rglob('*') if p.is_file() and p.name!='checksums.json'})
    print(record['status'],flush=True)


if __name__=='__main__':main()
