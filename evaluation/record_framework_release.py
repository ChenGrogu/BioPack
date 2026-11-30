"""Collect real regression and figure receipts without changing scientific status."""
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET
import zipfile
from biopack.common import ROOT,read_json,write_json,sha256
from biopack.packaging.evidence import build_index,related_records


def test_receipt(path):
    tests=list(ET.parse(path).getroot().iter('testcase'))
    return {'path':str(path),'total':len(tests),'passed':sum(not any(t.find(k) is not None for k in ('failure','error','skipped')) for t in tests),
            'failed':sum(t.find('failure') is not None or t.find('error') is not None for t in tests),
            'skipped':sum(t.find('skipped') is not None for t in tests)}


def main():
    trial=Path('D:/BioPack/contract-planning-20261124/trial-2')
    job=read_json(trial/'workbench-import.json')
    state=read_json(Path(job['workbench'])/'jobs'/job['job_id']/'output/state.json')
    out=ROOT/'artifacts/framework-relations-check'
    build_index(read_json(trial/'selected-sources.json'),out,read_json(trial/'classification.json'),state)
    relations=related_records(out,'capability:scanpy_rna_counts_qc',depth=1)
    assert relations['integrity']=='checksum_verified'
    assert next(n for n in relations['nodes'] if n['kind']=='validation_record')['body']['status']=='blocked'
    write_json(out/'relations.json',relations)
    write_json(out/'origin.json',{'scope':'New index of historical development records; no model or analysis rerun',
                                'trial':str(trial),'classification_sha256':sha256(trial/'classification.json')})
    fig=ROOT/'figures/framework';shutil.copyfile(ROOT/'docs/framework.yaml',fig/'framework.yaml')
    archive=ROOT/'artifacts/BioPack-framework-publication.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(fig.iterdir()):
            if p.is_file():z.write(p,p.name)
    ui=read_json(ROOT/'artifacts/framework-ui/acceptance.json')
    wheel=Path('D:/BioPack/framework-20261124/dist/biopack_rna_atac-0.7.1-py3-none-any.whl')
    data={'version':'0.7.1','date':'2026-11-24','software':'passed','architecture':'version-aware RAG + lightweight relationship store + executable contract engine',
          'regression':test_receipt(ROOT/'artifacts/framework-regression.xml'),
          'subsequent_checks':test_receipt(ROOT/'artifacts/framework-relations-regression.xml'),
          'web':{**ui,'relationship_query':'passed; actual imported record; read-only'},
          'relation_query':{'status':'passed','nodes':len(relations['nodes']),'edges':len(relations['edges']),'scope':'historical development evidence re-indexed',
                            'evidence':'artifacts/framework-relations-check/relations.json'},
          'figure':{'status':'passed','languages':['en','zh'],'formats':['svg','pdf','png','tiff'],
                    'export_checks':'figures/framework/export-qa.json','archive':str(archive),'archive_sha256':sha256(archive)},
          'wheel':{'status':'built','path':str(wheel),'sha256':sha256(wheel),
                   'installed_check':read_json(Path('D:/BioPack/framework-20261124/wheel-check/acceptance.json')),
                   'installed_relationship_query':read_json(Path('D:/BioPack/framework-20261124/wheel-check/relations.json'))['integrity']},
          'model_calls_this_update':0,'new_oci_build':'not_run','new_sif_build':'not_run','container_execution':'blocked',
          'block_reason':'Existing Docker host storage failure; no new scientific execution claimed',
          'scientific_fidelity':'not_run','publication_holdout':'not_run',
          'manual_interventions':['Developer implemented relation API/CLI/UI and graph receipt checks',
                                  'Developer authored and visually reviewed an architecture schematic; no statistical data used']}
    assert data['regression']['failed']==data['subsequent_checks']['failed']==0
    write_json(ROOT/'artifacts/framework-acceptance.json',data)
    main_receipt=read_json(ROOT/'acceptance.json')
    main_receipt['framework_architecture']={'version':'0.7.1','software':'passed','figure':'passed',
      'container_execution':'blocked','evidence':'artifacts/framework-acceptance.json','figure_source':'figures/framework/render_framework.py'}
    write_json(ROOT/'acceptance.json',main_receipt)
    print({'status':'passed','tests':data['regression']['passed'],'subsequent_tests':data['subsequent_checks']['passed'],'archive':str(archive)})


if __name__=='__main__':main()
