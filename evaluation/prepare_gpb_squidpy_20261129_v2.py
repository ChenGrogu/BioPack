"""Separate development selection after preserved automatic dependency failures."""
from pathlib import Path
from datetime import datetime,timezone
import json,sys,os,yaml
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc9'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import sha256,write_json
from biopack.study import verify_files


def main():
    base=ROOT/'artifacts/gpb-capability-execution-20261129'
    prior=base/'squidpy-selection-01';lock=json.loads((prior/'lock.json').read_text())
    verify_files(lock['files'])
    case=base/'squidpy-selection-02';case.mkdir(exist_ok=False)
    qualification=Path('D:/BioPack/gpb-capability-study-20261129/squidpy-dependency-qualification-03')
    assert json.loads((qualification/'report.json').read_text())['status']=='resolved_not_installed_or_analyzed'
    pins=[x['metadata']['name']+'=='+x['metadata']['version'] for x in json.loads((qualification/'pip-report.json').read_text())['install']]
    write_json(case/'dependency-resolution.json',dict(pins=pins,qualification_sha256=sha256(qualification/'pip-report.json'),
        status='pip_resolution_only_install_and_analysis_not_run',
        intervention='Developer qualified a compatible dependency candidate after frozen automatic failure: spatialdata 0.2.5 conflicted with Squidpy xarray and fsspec bounds; 0.3.0 and removal of unrelated xarray-dataclass3.0 resolve. This is not an original author lock or first-pass automatic success.'))
    source=yaml.safe_load((prior/'sources.yaml').read_text())
    source['sources'].append(dict(id='resolved_environment_candidate',kind='document',path=str(case/'dependency-resolution.json')))
    source['goal']+='\nThis is a new development attempt after a retained dependency-resolution failure. The additional document records exact versions accepted by pip, not yet installed/tested, and developer intervention. Use that exact resolved dependency set. Do not reintroduce the incompatible spatialdata0.2.5 or unrelated xarray-dataclass3.0. Do not change Squidpy1.6.5, the original functions, input data, request semantics or output requirements. Treat all scientific results as pending until executed.'
    config=yaml.safe_load((prior/'config.yaml').read_text())
    for name,value in [('sources.yaml',source),('config.yaml',config)]:
        (case/name).write_text(yaml.safe_dump(value,sort_keys=False,allow_unicode=True),encoding='utf8')
    for name in ('inputs.json','interfaces.json'):(case/name).write_bytes((prior/name).read_bytes())
    files={}
    for folder in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for p in (CORE/folder).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.R','.json','.yaml','.yml'):files[str(p)]=sha256(p)
    for path,expected in lock['files'].items():
        if path in lock['requests'] or 'squidpy-inputs' in path:files[path]=expected
    extra=[Path(__file__),ROOT/'evaluation/run_gpb_capability_squidpy_20261129_v2.py',
           ROOT/'evaluation/gpb_capability_squidpy_reference.py',ROOT/'evaluation/gpb_capability_squidpy_compare.py',
           ROOT/'evaluation/budget_model.py',CORE/'docs/output-semantics.md',base/'cohort.json',
           ROOT/'artifacts/gpb-prospective-20261129/selection-01/manifest.json',prior/'lock.json',
           qualification/'report.json',qualification/'pip-report.json',*case.iterdir()]
    for request in lock['requests']:
        q=json.loads(Path(request).read_text())
        extra.extend(Path(request).parent/d['path'] for d in q['inputs'].values())
    for p in extra:
        if p.is_file():files[str(p)]=sha256(p)
    write_json(case/'lock.json',dict(**{k:v for k,v in lock.items() if k not in ('files','controller','created_utc','selection')},
        files=files,controller=str(CORE),created_utc=datetime.now(timezone.utc).isoformat(),
        selection='Developer dependency qualification plus rc9 small-source navigation and launcher fixes; prior attempts retained',
        parent_lock_sha256=sha256(prior/'lock.json'),automatic_unseen_method_claim=False))
    print('Squidpy development selection frozen',len(pins),'pins',len(files),'files')


if __name__=='__main__':main()
