"""Freeze a new development replay without altering prior scientific evidence."""
from pathlib import Path
from datetime import datetime, timezone
import sys, os, shutil, yaml
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc13'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def main():
    art=ROOT/'artifacts/gpb-capability-execution-20261130'
    engineering=art/'rc13-release-check-01'
    require(all(x['returncode']==0 for x in read_json(engineering/'report.json')['steps']),'E_TEST','Candidate checks failed')
    require(read_json(engineering/'independent-install.json')['status']=='passed','E_TEST','Independent installation failed')
    acceptance=dict(status='passed_engineering_checks',version='0.8.4rc13',regression=dict(passed=933,skipped=2),catalog=read_json(engineering/'catalog.log'),independent_install=read_json(engineering/'independent-install.json'),production_unchanged='0.8.3',scientific_validation='separate per-attempt reports')
    write_json(engineering/'acceptance.json',acceptance)
    write_json(engineering/'checksums.json',{str(p.relative_to(engineering)):sha256(p) for p in engineering.rglob('*') if p.is_file() and p.name!='checksums.json'})
    for case,oldnum,newnum in [('recent','03','04'),('historical','02','03')]:
        parent=art/f'{case}-paper-selection-{oldnum}';dest=art/f'{case}-paper-selection-{newnum}'
        old=read_json(parent/'lock.json');verify_files(old['files']);dest.mkdir(exist_ok=False)
        for p in parent.iterdir():
            if p.is_file() and p.name not in ('lock.json','sources.yaml','config.yaml'):shutil.copy2(p,dest/p.name)
        manifest=yaml.safe_load((parent/'sources.yaml').read_text());config=yaml.safe_load((parent/'config.yaml').read_text())
        for source in manifest['sources']:
            if source.get('path') and Path(source['path']).parent==parent:source['path']=str(dest/Path(source['path']).name)
        secondary=art/'paper-compatibility-native-01'/case
        require(read_json(secondary/'report.json')['status']=='passed_native_qualification','E_REFERENCE','Secondary native analysis required')
        requests=[old['request'],str(secondary/'request.json')]
        references=[old['independent_reference'],str(secondary/'output')]
        for cid in manifest['validation_requests']:manifest['validation_requests'][cid]=requests
        if case=='recent':
            for source in manifest['sources']:
                if source['id']=='edger_paper_exact':source.pop('path');source['url']='https://git.bioconductor.org/packages/edgeR'
            goal=manifest['goal'].replace('Input is the full31 organoid culture by19417 gene integer read-count table.','Primary example is the full31 culture/19417 gene table; a second legal example contains every culture in both treatment arms. These example dimensions are NOT input requirements.')
            goal=goal.replace('Preserve all31 columns','Preserve all supplied columns').replace('cultures (16)','cultures').replace('all selected16 cultures','all selected cultures')
            start=goal.index('Source transport preparation is disclosed:');end=goal.index('Capability assessment must distinguish',start)
            goal=goal[:start]+'Use the supplied official Bioconductor Git URL at the pinned commit. Prior local-source workaround and failed attempts remain separate evidence.\n\n'+goal[end:]
        else:
            goal=manifest['goal'].replace('The full deposited input contains8569cells/20125genes across4donors and12technical library batches.','Primary example contains8569cells/20125genes across4donors and12technical libraries; additional example contains all1303cells from the complete fourth donor. Example dimensions, donor names and label names are NOT fixed prerequisites.')
            goal=goal.replace('Public primary_resolution is0.5 in this selected invocation.','Public primary_resolution comes from the request: examples use0.5, but other positive resolutions are legal; use the original Leiden implementation for any additional requested resolution, retaining the five original supplementary partitions.')
            goal+='\nUse installed old Numba API as actually available; configure NUMBA_NUM_THREADS before Python starts, without assuming newer set_num_threads exists. This compatibility instruction follows the retained previous automatic attempt; it changes no scientific method.'
            config['sif_tmpfs_mb']=8192
        manifest['goal']=goal+'\nThe adapter must process both validation requests and support legal inputs with other shapes or identities. Enforce scientific prerequisites and public parameter semantics, not equality to example cell/gene/sample counts or hardcoded cohort names. Do not chmod/chown host-backed scratch/output files; input/asset read-only mounts are enforced externally. Never read hidden independent results or change frozen specifications.'
        manifest['method_knowledge']={'enabled':False,'follow_repositories':False};config['method_knowledge']=dict(manifest['method_knowledge'])
        (dest/'sources.yaml').write_text(yaml.safe_dump(manifest,sort_keys=False,allow_unicode=True),encoding='utf8');(dest/'config.yaml').write_text(yaml.safe_dump(config,sort_keys=False,allow_unicode=True),encoding='utf8')
        # Carry scientific source/data/reference receipts forward unchanged, replacing
        # only the candidate controller, selection documents and experiment driver.
        files={p:h for p,h in old['files'].items() if '.development' not in Path(p).parts and Path(p).parent!=parent and not Path(p).name.startswith('run_')}
        additions=[ROOT/'evaluation/run_paper_reusable_package_20261130.py',Path(__file__),CORE/'pyproject.toml',CORE/'biopack/__init__.py']
        for directory in ['biopack','task_specs','data_types','extensions','tools','taxonomy']:
            additions += [p for p in (CORE/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc']
        additions += [p for p in dest.rglob('*') if p.is_file()]
        additions += [p for p in secondary.rglob('*') if p.is_file()]
        additions += [Path(read_json(secondary/'request.json')['inputs']['matrix']['path']),engineering/'acceptance.json',engineering/'checksums.json']
        for p in additions:files[str(p.resolve())]=sha256(p)
        lock={k:v for k,v in old.items() if k not in ('files','request','independent_reference')}
        lock.update(status='frozen_before_adapter_generation',created_utc=datetime.now(timezone.utc).isoformat(),controller='0.8.4rc13',parent_lock_sha256=sha256(parent/'lock.json'),requests=requests,independent_references=references,files=files,complete_inputs=2,
            change='Separately disclosed development replay: shape-independent reuse; same original algorithms, primary requests, interfaces, comparators and tolerances; exact source versions retained. Historical SIF temporary storage increased after recorded ENOSPC. Secondary inputs are complete biological cohorts, not independent studies.',
            human_intervention='Developer selected supplementary complete cohorts, corrected generation constraints and repaired controller; no manual edits to generated adapter; no unseen automatic claim')
        write_json(dest/'lock.json',lock);verify_files(files);print(case,sha256(dest/'lock.json'),flush=True)


if __name__=='__main__':main()
