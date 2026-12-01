"""New development attempt after source policy/native pin preparation failed.

Preserves the old attempt, scientific request, independent reference and comparator.
No adapter is edited or supplied by this preparation step.
"""
from pathlib import Path
from datetime import datetime, timezone
import sys, shutil, yaml
ROOT=Path(__file__).resolve().parents[1]
CORE=ROOT/'.development/gpb-0.8.4rc12'
sys.path.insert(0,str(CORE))
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def main():
    base=ROOT/'artifacts/gpb-capability-execution-20261130'
    old=base/'historical-paper-selection-01';new=base/'historical-paper-selection-02'
    old_lock=read_json(old/'lock.json');verify_files(old_lock['files'])
    checks=read_json(base/'rc12-engineering-01/report-02.json')['steps']
    require(len(checks)>=2 and all(x['returncode']==0 for x in checks[:2]),'E_TEST','Engineering regression/catalog incomplete')
    require(read_json(base/'rc12-engineering-01/independent-install.json')['status']=='passed','E_WHEEL','Independent installation incomplete')
    new.mkdir(exist_ok=False)
    for item in old.iterdir():
        if item.is_file() and item.name!='lock.json':shutil.copyfile(item,new/item.name)
    manifest=yaml.safe_load((new/'sources.yaml').read_text())
    for source in manifest['sources']:
        if 'path' in source:source['path']=source['path'].replace(str(old),str(new))
    manifest['method_knowledge']={'enabled':True,'follow_repositories':False}
    (new/'sources.yaml').write_text(yaml.safe_dump(manifest,allow_unicode=True,sort_keys=False),encoding='utf8')
    driver=ROOT/'evaluation/run_historical_paper_package_20261130_v2.py'
    require(driver.is_file(),'E_SOURCE','New bounded driver missing')
    files={}
    for name,digest in old_lock['files'].items():
        path=Path(name)
        if path.is_relative_to(ROOT/'.development/gpb-0.8.4rc11'):
            path=CORE/path.relative_to(ROOT/'.development/gpb-0.8.4rc11')
        elif path.is_relative_to(old):path=new/path.relative_to(old)
        elif path.name=='run_historical_paper_package_20261130.py':path=driver
        files[str(path)]=sha256(path)
    for p in (CORE/'biopack').rglob('*.py'):
        if '_resources' not in p.parts:files[str(p)]=sha256(p)
    files[str(Path(__file__))]=sha256(__file__)
    for p in new.iterdir():
        if p.is_file():files[str(p)]=sha256(p)
    lock={**old_lock,'files':files,'created_utc':datetime.now(timezone.utc).isoformat(),'controller':'0.8.4rc12',
          'parent_selection':str(old/'lock.json'),'parent_selection_sha256':sha256(old/'lock.json'),
          'development_change':'Respect source following and explicit bridge policy; resolve source dependency ranges only to satisfying measured immutable native versions. Original algorithm, request, interface and references unchanged.',
          'prior_attempt':str(Path('D:/BioPack/gpb-capability-study-20261130/historical-paper-attempt-01/report.json'))}
    write_json(new/'lock.json',lock);print(str(new),sha256(new/'lock.json'))


if __name__=='__main__':main()
