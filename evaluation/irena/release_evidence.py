from pathlib import Path
import re,shutil
from biopack.common import read_json,write_json,sha256,catalog

root=Path(__file__).resolve().parents[2];delivery=root/'artifacts/irena-delivery'
report=read_json(root/'artifacts/irena-workflow-acceptance.json')
portable=root/'artifacts/irena-portable-docker-01/workflow.json'
assert read_json(portable)['status']=='passed'
report['portable_launcher']={'status':'passed','runtime':'docker','evidence':str(portable.relative_to(root)),
    'target_dependencies':'Python 3.11 standard library plus container runtime; no BioPack/pip/model/network'}
job=read_json(root/'artifacts/irena-web-workflow-job.json')['job_id']
web=root/'artifacts/web-console/jobs'/job/'completion.json'
assert read_json(web)['status']=='passed'
report['web_workflow']={'status':'passed','job_id':job,'evidence':str(web.relative_to(root)),
    'browser_log':'artifacts/irena-web-workflow-browser.log','small_data_only':True}
# The launchers exercise the same payload, even though relocated request paths
# naturally change the outer request hash. Byte-identical cross-runtime tests
# are separately recorded in runtime_comparison.
for case,folder in [('portable',portable.parent),('web',web.parent/'output')]:
    for stage in ('trajectory','modules','grn','refinement','module_network'):
        result=read_json(folder/stage/'result/result.json')
        reference=read_json(root/'artifacts/irena-workflow-docker-01'/stage/'result/result.json')
        assert result['outputs']['core']['sha256']==reference['outputs']['core']['sha256']
report['launcher_core_results_equal']='passed'
report['dependencies']={'evidence':'artifacts/irena-r-dependencies.log','text':(root/'artifacts/irena-r-dependencies.log').read_text(encoding='utf-8')}
report['failed_attempts']=[
    {'stage':'original_R_trajectory','reason':'Monocle requires removed igraph nei API','repair':'Pin upstream igraph 1.6.0'},
    {'stage':'runtime_build_01','reason':'Build context omitted catalog example resources','evidence':'artifacts/irena-runtime-01/build.log','repair':'Include required package resources; runtime02 built'},
    {'stage':'sif_conversion_01','reason':'4 GiB scratch exhausted','evidence':'artifacts/irena-delivery/artifacts.attempt1.json','repair':'8 GiB scratch, same archive'},
    {'stage':'reference_comparison_harness','reason':'Initially compared pending second run, then did not handle specified JSON null for Inf','evidence':'artifacts/irena-reference-comparison.harness-null-error.json','repair':'Wait for completed reference; explicit contract null mapping; no tolerance or reference-result change'}]
write_json(root/'artifacts/irena-workflow-acceptance.json',report)
acceptance=read_json(root/'acceptance.json')
log=(root/'artifacts/irena-fix-tests-final.log').read_text(encoding='utf-8',errors='replace')
counts=re.search(r'(\d+) passed, (\d+) skipped',log);assert counts
acceptance['latest_regression']={'status':'passed','passed':int(counts[1]),'skipped':int(counts[2]),'log':'artifacts/irena-fix-tests-final.log','skip_reason':'Pre-existing RNA+ATAC scientific adapter gap'}
acceptance['irena_scRNA_core']={'status':'passed','scope':report['scope'],'evidence':'artifacts/irena-workflow-acceptance.json','automatic_unseen_method':'not_run'}
acceptance['catalog_current']=read_json(root/'artifacts/catalog-check-0.3.1.json')
write_json(root/'acceptance.json',acceptance)
(delivery/'README.md').write_text('''# IReNA scRNA-only offline development bundle

Five typed tasks: trajectory, gene modules, expression GRN, motif filtering,
TF/module statistics. Fixed upstream commit 7441264a37676f6e3e2eb34f6e2419e4eb1007a5.
Real PBMC example; human GRCh38 chr20 reference subset only. Four new draft
contracts and the adapters were developer-authored, not automatic unseen-method success.

On Linux, with Python 3.11+ and a container runtime:

```bash
python3 run_workflow.py --runtime docker --output /results/irena-docker
python3 run_workflow.py --runtime apptainer --output /results/irena-apptainer
python3 run_workflow.py --runtime singularity --output /results/irena-ce
```

No BioPack installation, pip, model credentials or analysis network needed.
Copy the full directory and use new output directories. Image files in the five
method directories are hard links to one shared pair of artifacts; preserve hard
links when copying to avoid duplicate disk use. The delivery tar preserves them.

Requests are under example/. Each node has its own standard contract, result.json,
provenance.json, logs and core output. workflow.json only connects checked outputs.
See methods/*/bundle.json and evidence/ for source, assets, identities and separate
execution/fidelity states. Do not run arbitrary whole-genome data against the
chr20-only motif reference. Edit standard per-node input descriptors for other
compatible data; h5ad file type alone is insufficient to establish compatibility.

Two predefined real PBMC subsets passed comparison against independent original
R calls. Docker and native Apptainer/SingularityCE helper runs passed. Bare-metal
Linux/HPC, full genome, original paper dataset, optional plotting/GO and biological
accuracy are not validated. Full catalog and publication acceptance remain incomplete.
''',encoding='utf-8')
evidence=delivery/'evidence';evidence.mkdir(exist_ok=True)
for name in ('irena-workflow-acceptance.json','irena-reference-comparison.json','irena-r-dependencies.log','catalog-check-0.3.1.json'):
    shutil.copyfile(root/'artifacts'/name,evidence/name)
shutil.copyfile(root/'docs/irena-scrna.md',evidence/'scientific-scope.md')
rows=['# Generated catalogue','', '| Contract | Domain | Priority | Lifecycle | Content validators |','|---|---|---|---|---|']
for spec in catalog():rows.append('| '+spec['contract_id']+' | '+', '.join(spec['domains'])+' | '+spec['priority']+' | '+spec['lifecycle']+' | '+('input/output' if all(spec['validators'].values()) else 'incomplete')+' |')
(root/'docs/catalog.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
print({'portable':'passed','web':'passed','regression':acceptance['latest_regression']['passed'],'catalog_profiles':len(catalog())})
