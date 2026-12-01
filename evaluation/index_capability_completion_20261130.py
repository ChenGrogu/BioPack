"""Immutable checkpoint of measured engineering results and ongoing experiments."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json

ROOT=Path(__file__).resolve().parents[1]
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        while chunk:=stream.read(1048576):h.update(chunk)
    return h.hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--checkpoint',required=True);a=parser.parse_args()
    root=ROOT/'artifacts/gpb-capability-execution-20261130';out=root/a.checkpoint;out.mkdir(exist_ok=False)
    paths={
        'squidpy_standalone':root/'squidpy-portable-launcher-01/report.json',
        'multivi_sif':root/'multivi-sif-01/report.json',
        'wnn_attempt':Path('D:/BioPack/gpb-capability-study-20261130/wnn-attempt-02/report.json'),
        'deeptools_attempt':Path('D:/BioPack/gpb-capability-study-20261130/deeptools-attempt-01/report.json'),
        'recent_paper_environment':root/'recent-edger-environment-05/report.json',
        'recent_paper_original':root/'recent-bulk-native-02/report.json',
        'historical_environment':root/'historical-environment-05/report.json',
        'host_mount_recovery':root/'d-mount-recovery-01/report.json'}
    rows={}
    for name,p in paths.items():
        if not p.is_file():rows[name]={'status':'not_run','expected_report':str(p)};continue
        value=json.loads(p.read_text(encoding='utf8'));snapshot=out/(name+'.json');snapshot.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        rows[name]={'status':value['status'],'source_report':str(p),'snapshot':snapshot.name,'sha256':digest(snapshot)}
    engineering=[]
    for name in ['rc10-pytest.log','rc10-catalog.log','rc10-install.log','rc10-installed-catalog.log','rc10-dist/biopack_rna_atac-0.8.4rc10-py3-none-any.whl']:
        p=root/name;assert p.is_file();engineering.append({'path':str(p),'sha256':digest(p),'size_bytes':p.stat().st_size})
    report=dict(status='partial_in_progress',created_utc=datetime.now(timezone.utc).isoformat(),production_version='0.8.3',candidate_version='0.8.4rc10',
        scope=dict(groups=6,selected_method_families=14,excluded_this_round=['single_cell_foundation_models','human_packaging_control']),
        engineering=dict(status='passed',pytest_passed=895,pytest_skipped=2,catalog_profiles=95,input_rule_profiles=37,validated_profiles=0,
                         isolated_wheel_install='passed',evidence=engineering),
        experiments=rows,
        capability_baseline=dict(complete=11,selected=14,source='artifacts/gpb-capability-execution-20261129/progress-07/progress.json',meaning='Existing complete mainstream workflows, not automatic onboarding success rate'),
        claims=dict(whole_paper_reproduction=False,unseen_automatic_success_added=False,all_methods_complete=False,monetary_cost='not_collected'),
        remaining=['Finish queued WNN/deepTools and MultiVI delivery with actual reference comparisons','Finish two selected paper routes, preserving missing-author-information limits','Reconcile method/attempt timing and failure denominators','Build final source/wheel/configuration/launcher/checksum release','Generate figures2/3 and GPB manuscript from final evidence'])
    (out/'acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    files=[p for p in out.iterdir() if p.is_file()]
    (out/'checksums.sha256').write_text(''.join(digest(p)+'  '+p.name+'\n' for p in sorted(files)),encoding='utf8')
    print(str(out/'acceptance.json'))

if __name__=='__main__':main()
