"""Assemble measured engineering delivery; publication remains incomplete.

No model calls or scientific execution. Existing immutable trials are copied,
never reclassified; large images remain in their registered delivery folder.
"""
from collections import Counter
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from biopack.common import read_json,write_json,sha256,require

SSD=ROOT/'artifacts/formal-recovery-20261126'
STUDY=Path('D:/BioPack/formal-study-20261125')
OUT=Path('D:/BioPack/releases/BioPack-0.8.1-20261126-03')


def main():
    OUT.mkdir(parents=True,exist_ok=False)
    evidence={}
    for key,relative in {
        'primary':'heldout-batch-plan-04/batch.json',
        'primary_and_development_index':'delivery-evidence-index-02/report.json',
        'posthoc':'posthoc-terminal-summary-01/report.json',
        'bulk_atac':'bulk-atac-complete-recovery-03/report.json',
        'bulk_atac_launchers':'bulk-atac-portable-checks-01/report.json',
        'initial_launchers':'portable-launcher-checks-03/report.json',
        'runtime_repair':'controller-repair-runtime-02/report.json',
        'runtime_repair_prior_failure':'controller-repair-runtime-01/report.json',
        'wheel':'controller-wheel-081-check-02/report.json',
        'wheel_prior_driver_failure':'controller-wheel-081-01/report.json',
        'web':'web-upgrade-081-01/report.json',
        'web_browser':'web-upgrade-081-01/browser-report.json',
        'examples':'library-examples-081-01/report.json',
        'interchangeability':'interchangeability-audit-01/report.json',
        'multivi_first_step':'multivi-first-step-diagnostics-01/report.json',
        'resource_observations':'resource-summary-terminal-02/report.json',
    }.items():
        path=SSD/relative;doc=read_json(path)
        evidence[key]={'path':str(path),'sha256':sha256(path),'status':doc['status']}
    require(evidence['runtime_repair']['status']=='passed_development_runtime_checks','E_EVIDENCE','Runtime checks incomplete')
    require(evidence['wheel']['status']=='passed_build_and_independent_install','E_EVIDENCE','Independent installation incomplete')
    require(evidence['web']['status']=='passed' and evidence['web_browser']['status']=='passed','E_EVIDENCE','Web checks incomplete')
    library_path=STUDY/'registered-library-081-01/delivery-index.json';library=read_json(library_path)
    require(library['status']=='registered_accepted_components_with_measured_inventories' and len(library['methods'])==9,'E_EVIDENCE','Library incomplete')
    evidence['library']={'path':str(library_path),'sha256':sha256(library_path),'status':library['status']}
    xml=SSD/'controller-repair-regression-01.xml';suite=ET.parse(xml).getroot().find('testsuite')
    require(suite is not None and int(suite.attrib['failures'])==0 and int(suite.attrib['errors'])==0,'E_TEST','Regression failed')
    counts={k:int(suite.attrib[k]) for k in ('tests','failures','errors','skipped')}
    counts['passed']=counts['tests']-counts['failures']-counts['errors']-counts['skipped']
    methods=[]
    for entry in library['methods']:
        path=Path(entry['bundle']);bundle=read_json(path)
        require(sha256(path)==entry['bundle_sha256'],'E_CHECKSUM','Registered bundle changed')
        methods.append(dict(tool_id=entry['tool_id'],version=bundle['tool']['version'],contract_id=bundle['contract_id'],
            definition_lifecycle='draft',bundle=str(path),bundle_sha256=sha256(path),image_id=bundle['image_id'],
            artifacts=bundle['artifacts'],validation=entry['validation'],runtime_scope=bundle['runtime_scope'],
            original_method_evidence=bundle['evidence'],software_inventory_sha256=sha256(path.parent/'software-inventory.json')))
    batch=read_json(SSD/'heldout-batch-plan-04/batch.json')
    primary=dict(Counter(row['status'] for row in batch['attempts']))
    require(primary=={'passed':4,'failed':5,'blocked_prerequisite':3},'E_EVIDENCE','Unexpected primary denominator')
    wheel=read_json(SSD/'controller-wheel-081-check-02/report.json')
    # Verify the installed/tested wheel carries the active production source.
    with zipfile.ZipFile(wheel['wheel']) as z:
        verified=[]
        import hashlib
        for source in (ROOT/'biopack').rglob('*'):
            if not source.is_file() or '__pycache__' in source.parts or source.suffix=='.pyc' or '_resources' in source.parts:continue
            name=source.relative_to(ROOT).as_posix()
            require(hashlib.sha256(z.read(name)).hexdigest()==sha256(source),'E_WHEEL_SOURCE','Wheel differs from production: '+name)
            verified.append(name)
    historical=ROOT/'artifacts/acceptance-before-081.json'
    if historical.exists():
        require(sha256(historical)==read_json(ROOT/'acceptance.json')['earlier_acceptance']['sha256'],
                'E_CHECKSUM','Historical acceptance changed')
    else:shutil.copyfile(ROOT/'acceptance.json',historical)
    acceptance=dict(version='0.8.1',created_utc=datetime.now(timezone.utc).isoformat(),
        engineering={'status':'passed','regression':counts,'regression_xml_sha256':sha256(xml),'wheel_source_files_verified':len(verified),
                     'wheel_sha256':wheel['wheel_sha256'],'actual_runtime_checks':evidence['runtime_repair'],'browser':evidence['web']},
        catalogue=wheel['installed_result']['catalog'],
        publication={'status':'blocked','reason':'Real human controls and independent classification review pending; scientific failures remain recorded',
                     'human_measurements':0,'independent_reviews':0,'primary_planned':12,'primary_started':9,'primary_outcomes':primary,
                     'posthoc_exposed_methods':3,'posthoc_combined_with_primary':False,'full_system_superiority_established':False,
                     'monetary_model_cost':None,'direct_host_hpc':'not_run'},
        unresolved=[{'item':'MultiVI second complete input original-method agreement','status':'failed'},
                    {'item':'pycisTopic original-method feasibility on two complete inputs within fixed budgets','status':'blocked'},
                    {'item':'three planned Full automatic arena increments','status':'blocked'},
                    {'item':'full profile lifecycle validation','status':'not_run','validated_count':0},
                    {'item':'scATAC fixed-region counting and TSS/FRiP formal coverage','status':'not_run'},
                    {'item':'direct target HPC and complete-input Apptainer validation','status':'not_run'}],
        methods=methods,evidence=evidence,
        earlier_acceptance={'path':'artifacts/acceptance-before-081.json','sha256':sha256(historical)},
        preservation={'original_trials_and_failures_unchanged':True,'development_activation':str(ROOT/'.development/controller-repair-01/activation.json'),
                      'jobs_unchanged':24,'new_scientific_algorithms':False},
        delivery={'source_wheel_and_paper_directory':str(OUT),'method_images_and_inputs':str(library_path.parent),
                  'large_archives_are_not_in_source_zip':True,'hardlinks_are_not_independent_backups':True})
    write_json(ROOT/'acceptance.json',acceptance);write_json(ROOT/'artifacts/engineering-081-acceptance.json',acceptance)
    # Keep the paper package and evidence separate from runtime credentials/state.
    paper=OUT/'paper-materials';paper.mkdir();(paper/'docs').mkdir()
    for path in sorted((ROOT/'docs').glob('manuscript-*.md')):shutil.copyfile(path,paper/'docs'/path.name)
    for name in ['formal-protocol-amendments.md','gpb-format-notes.md','operator-handoff.md','human-baseline.md','release-0.8.1.md']:
        shutil.copyfile(ROOT/'docs'/name,paper/'docs'/name)
    shutil.copyfile(ROOT/'research/manuscript-references-20261126/manuscript-03/references.bib',paper/'references.bib')
    for directory in ['manuscript-framework-03','publication-evidence-final-machine-03','publication-method-inventory-02',
                      'publication-data-manifest-01','posthoc-terminal-summary-01','delivery-evidence-index-02','resource-summary-terminal-02']:
        shutil.copytree(SSD/directory,paper/directory)
    shutil.copyfile(ROOT/'evaluation/formal_publication_evidence_v3.py',paper/'plot_figure2.py')
    shutil.copyfile(ROOT/'figures/framework/render_research_arena.py',paper/'plot_figure1.py')
    plot_source=paper/'plot_figure2.py'
    plot_source.write_text(plot_source.read_text('utf8').replace(
        'from evaluation.formal_checkpoint import REPORTS',
        'REPORTS = {}  # Collection is disabled in this standalone snapshot export.'),encoding='utf8')
    # The exported manuscript has a different directory structure from the source checkout.
    manuscript=paper/'docs/manuscript-working-draft.md'
    manuscript.write_text(manuscript.read_text('utf8').replace(
        'bibliography: ../research/manuscript-references-20261126/manuscript-03/references.bib',
        'bibliography: ../references.bib'),encoding='utf8')
    (paper/'README.md').write_text('''# Paper materials, BioPack 0.8.1

This is an experimental working manuscript, not a submission-ready paper.
Real human controls and independent classification review remain unperformed.
The complete primary comparison includes failures and blocked prerequisites.

Start with docs/manuscript-working-draft.md and references.bib. Figure 1 is in
manuscript-framework-03; Figure 2 and its exact source tables are in
publication-evidence-final-machine-03. TIFF exports are 600 dpi. PDF/SVG are
provided for editing; use the target journal's accepted submission format.

To regenerate both figures from the captured results, install the accompanying
BioPack wheel and matplotlib==3.11.2, then run `python replot.py --output NEW_DIR`.
This reads the included snapshot; it does not rerun analyses or contact a model.
The original plotting scripts also retain their repository-specific collection
entry points; use replot.py for this standalone materials folder.

Machine paths inside evidence reports record original provenance. They do not
imply that large input files, images or all earlier experiment directories are
inside this ZIP. Those are separately indexed by the engineering delivery.
''',encoding='utf8')
    (paper/'replot.py').write_text('''from pathlib import Path
import argparse,importlib.util,json
root=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=False)
def module(name):
 s=importlib.util.spec_from_file_location(name,root/(name+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
module('plot_figure1').draw(a.output/'figure1')
dest=a.output/'figure2';dest.mkdir()
record=json.loads((root/'publication-evidence-final-machine-03/evidence.json').read_text('utf8'))
(dest/'evidence.json').write_text(json.dumps(record),encoding='utf8')
module('plot_figure2').plot(dest,record)
print('Figures recreated from recorded source data; zero new analyses')
''',encoding='utf8')
    with zipfile.ZipFile(OUT/'BioPack-0.8.1-paper-materials.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as zipped:
        for path in sorted(paper.rglob('*')):
            if path.is_file():zipped.write(path,path.relative_to(paper).as_posix())
    wheel_target=OUT/Path(wheel['wheel']).name;shutil.copyfile(wheel['wheel'],wheel_target)
    shutil.copyfile(ROOT/'acceptance.json',OUT/'acceptance.json')
    shutil.copyfile(ROOT/'docs/release-0.8.1.md',OUT/'START-HERE.md')
    write_json(OUT/'image-and-example-index.json',{'status':'existing_deliveries_indexed_not_new_builds',
        'library_root':str(library_path.parent),'methods':methods,'examples_evidence':evidence['examples']})
    spec=importlib.util.spec_from_file_location('release_builder',ROOT/'scripts/make-release.py')
    builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
    receipt=builder.build_release(ROOT,OUT)
    files={path.name:{'sha256':sha256(path),'size_bytes':path.stat().st_size} for path in OUT.iterdir() if path.is_file()}
    write_json(OUT/'checksums.json',{'version':'0.8.1','files':files,'source':receipt,
        'scope':'Source/wheel/manuscript/evidence indexes; image bytes and complete inputs at separately indexed library root'})
    write_json(SSD/'delivery-081-final-03.json',{'status':'engineering_delivered_publication_pending_humans',
        'directory':str(OUT),'checksum_index_sha256':sha256(OUT/'checksums.json'),'source':receipt,
        'wheel_sha256':sha256(wheel_target),'primary_outcomes':primary,'human_measurements':0,'independent_reviews':0})
    print(json.dumps({'status':'engineering_delivered_publication_pending_humans','directory':str(OUT),'source':receipt}))


if __name__=='__main__':main()
