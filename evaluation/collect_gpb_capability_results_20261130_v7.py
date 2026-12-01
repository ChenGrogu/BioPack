"""Reconcile the fixed 14-family capability cohort without inventing success rates.

Writes additive snapshots and plotting tables. Historical failure results remain
separate from later developer-assisted completion. Null timings stay null.
"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,copy,csv,hashlib,json
ROOT=Path(__file__).resolve().parents[1]
DATA=Path('D:/BioPack')
_JSON_BYTES={}


def json_bytes(path):
    key=str(Path(path).resolve())
    if key not in _JSON_BYTES:_JSON_BYTES[key]=Path(key).read_bytes()
    return _JSON_BYTES[key]


def read(path):return json.loads(json_bytes(path).decode('utf8'))


def digest(path):
    if Path(path).suffix=='.json':return hashlib.sha256(json_bytes(path)).hexdigest()
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def evidence(path):return {'path':str(path),'sha256':digest(path)}


def source_failure_duration(report):
    """A measured failed endpoint is distinct from a qualified delivery."""
    if report.get('status')!='failed' or not report.get('source_submitted_utc') or not report.get('ended_utc'):
        return None
    start=datetime.fromisoformat(report['source_submitted_utc'])
    end=datetime.fromisoformat(report['ended_utc'])
    if start.tzinfo is None or end.tzinfo is None or end<=start:
        raise ValueError('Invalid recorded source/failure timestamps')
    return (end-start).total_seconds()


def complete_workflow(report,expected_inputs=2):
    if report.get('status')!='passed_complete_workflow':return False
    runs=report.get('runs',[])
    for stage in ('docker_fidelity','singularity_fidelity'):
        rows=[r for r in runs if r.get('stage')==stage]
        if len(rows)!=expected_inputs or any(r.get('status')!='passed' for r in rows):return False
        if len({r.get('dataset') for r in rows})!=expected_inputs:return False
    return True


def group_counts(methods):
    names=[m['method'] for m in methods]
    if len(names)!=len(set(names)):raise ValueError('Duplicate method family would inflate denominator')
    counts={}
    for m in methods:
        c=counts.setdefault(m['group'],{'selected':0,'complete':0});c['selected']+=1;c['complete']+=int(m['ability']=='passed')
    for row in counts.values():row['completion_fraction']=row['complete']/row['selected']
    return counts


def timing_rows(report,path,method):
    rows=[]
    for key in ('source_to_validated_delivery_seconds','source_to_delivery_seconds','total_elapsed_seconds','elapsed_seconds','queue_wait_seconds','recovery_elapsed_seconds'):
        if report.get(key) is not None:
            rows.append(dict(method=method,stage=key,status=report.get('status'),seconds=report[key],dataset=None,report=str(path),row_pointer='/'+key))
    for block in ('phases','runs'):
        for i,r in enumerate(report.get(block,[])):
            seconds=r.get('elapsed_seconds',r.get('wall_seconds'))
            if seconds is None:continue
            rows.append(dict(method=method,stage=r.get('stage',r.get('runtime','recorded_run')),status=r.get('status'),seconds=seconds,
                             dataset=r.get('dataset',r.get('request')),report=str(path),row_pointer=f'/{block}/{i}',
                             reused_from=r.get('reused_from'),timing_scope=r.get('timing_scope')))
    return rows


def original_runtime_rows(report,method):
    """Read actual container timers; never derive elapsed time from file mtimes."""
    rows=[]
    for run in report.get('runs',[]):
        if not run.get('output'):continue
        path=Path(run['output'])/'provenance.json'
        if not path.exists():continue
        if run.get('provenance_sha256') and digest(path)!=run['provenance_sha256']:
            raise ValueError('Audited provenance changed: '+str(path))
        p=read(path)
        if p.get('runtime_elapsed_seconds') is None:continue
        status=read(path.with_name('result.json')).get('status')
        rows.append(dict(method=method,runtime=p.get('runtime'),seconds=p['runtime_elapsed_seconds'],status=status,
            dataset=run.get('dataset',run.get('request')),request_sha256=p.get('request_sha256'),
            requested_cpus=p.get('requested_resources',{}).get('cpus'),requested_memory_mb=p.get('requested_resources',{}).get('memory_mb'),
            scope=p.get('runtime_scope'),provenance=str(path),sha256=digest(path)))
    return rows


def write_csv(path,rows,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)


def usage_metrics(usage):
    calls=usage.get('calls',[])
    inputs=[];outputs=[];cached=[];elapsed=[];complete=True
    for call in calls:
        u=call.get('usage') or {}
        for values,key,alias in [(inputs,'input_tokens','prompt_tokens'),(outputs,'output_tokens','completion_tokens')]:
            value=u.get(key,u.get(alias))
            if type(value) is int and value>=0:values.append(value)
            else:complete=False
        value=u.get('cached_input_tokens')
        if type(value) is int and value>=0:cached.append(value)
        value=call.get('elapsed_seconds')
        if type(value) in (int,float) and value>=0:elapsed.append(value)
    return dict(model_calls=len(calls),model_cost=usage.get('cost'),usage_complete=complete,
        known_input_tokens=sum(inputs),known_output_tokens=sum(outputs),
        known_cached_input_tokens=sum(cached) if cached else None,
        model_elapsed_seconds=sum(elapsed) if len(elapsed)==len(calls) else None)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--wnn-attempt',required=True);parser.add_argument('--deeptools-attempt',required=True);a=parser.parse_args();out=Path(a.output);out.mkdir(exist_ok=False)
    current=ROOT/'artifacts/gpb-capability-execution-20261130'
    baseline_path=ROOT/'artifacts/gpb-capability-execution-20261129/progress-07/progress.json';baseline=read(baseline_path)
    methods=copy.deepcopy(baseline['methods']);assert len(methods)==baseline['denominator']==14
    for row in methods:
        for ref in row['evidence']:
            if digest(ref['path'])!=ref['sha256']:raise ValueError('Baseline evidence changed: '+ref['path'])
    lookup={r['method']:r for r in methods}
    intervention=current/'wsl-d-remount-02/report.json'
    if intervention.exists():
        lookup['Seurat WNN']['host_interventions']=[evidence(intervention)]
        lookup['Seurat WNN']['notes'].append('WSL D mount restored during development after Windows-readable paths became unavailable in WSL; no WSL/Docker restart or scientific edit.')
    for name,kind,attempt in [('Seurat WNN','wnn',a.wnn_attempt),('deepTools','deeptools',a.deeptools_attempt)]:
        path=DATA/f'gpb-capability-study-20261130/{kind}-attempt-{attempt}/report.json'
        if not path.exists():continue
        record=read(path);row=lookup[name];row['evidence'].append(evidence(path));row['latest_attempt_status']=record['status']
        row['version']=record.get('version');row['notes'].append('Development-assisted environment qualification; fixed inputs and original comparisons; not an unseen automatic success.')
        if complete_workflow(record):
            row.update(ability='passed',docker='passed',singularity='passed',original_method_comparison='passed',bundle=record['bundle'])
            row['source_to_validated_delivery_seconds']=record['source_to_validated_delivery_seconds']
        elif record['status']=='passed_complete_workflow':raise ValueError('Incomplete evidence behind passed workflow')
        elif record['status']=='failed':row['ability']='failed'
    multivi_path=current/'multivi-sif-01/report.json'
    if multivi_path.exists():
        record=read(multivi_path);row=lookup['MultiVI'];row['evidence'].append(evidence(multivi_path));row['latest_attempt_status']=record['status']
        runs=record.get('runs',[])
        if record['status']=='passed_development_portability' and len(runs)==2 and all(r.get('status')=='passed' and r.get('comparison',{}).get('status')=='passed' for r in runs):
            row.update(ability='passed',singularity='passed',original_method_comparison='passed_development_reference',historical_original_method_comparison='failed')
            row['historical_notes']=row['notes'];row['notes']=[]
            row['notes'].append('Later frozen unobserved native reference used for second input; historical comparison remains failed. No automatic first-pass credit.')
    # Link the current portable assembly while retaining the original analysis
    # bundles and notes in the historical evidence. No new fit is implied.
    for method,label in [('Tangram','tangram'),('MultiVI','multivi'),('Seurat WNN','wnn'),('deepTools','deeptools')]:
        delivery=current/f'{label}-delivery-01/report.json'
        if delivery.exists():
            record=read(delivery);row=lookup[method];row['evidence'].append(evidence(delivery))
            row['portable_assembly_status']=record['status']
            if record['status'] in ('passed','passed_artifact_assembly'):
                bundle=Path(record['bundle']);assert digest(bundle)==record['bundle_sha256']
                if row.get('bundle'):row['original_analysis_bundle']=row['bundle']
                row['bundle']=str(bundle)
    # New example bundles reuse accepted algorithms and images; they do not add
    # scientific successes or automatic attempts to the cohort.
    for delivery in (current/'featurecounts-example-delivery-01/report.json',current/'legacy-example-delivery-01/report.json',current/'legacy-example-delivery-02/report.json'):
        if not delivery.exists():continue
        record=read(delivery)
        entries=record.get('methods',[dict(record,method='featureCounts')])
        for entry in entries:
            row=lookup[entry['method']];row['evidence'].append(evidence(delivery))
            row['portable_example_status']=entry['status']
            if entry['status']=='passed_artifact_assembly':
                bundle=Path(entry['bundle']);assert digest(bundle)==entry['bundle_sha256']
                if row.get('bundle'):row['original_analysis_bundle']=row['bundle']
                row['bundle']=str(bundle)
    # The accepted bundle is authoritative for interface identity. Older
    # progress reports predated these interface fields; do not leave CSV blanks.
    for row in methods:
        if row.get('bundle'):
            bundle=read(row['bundle'])
            if row.get('contract_id'):assert row['contract_id']==bundle['contract_id']
            row['contract_id']=bundle['contract_id']
    # All requested families remain in the denominator, including failed/not-run.
    counts=group_counts(methods)
    assert len(counts)==6 and sum(c['selected'] for c in counts.values())==14
    attempts=[];timings=[];snapshots=[];runtimes=[]
    bases=[ROOT/'artifacts/gpb-capability-execution-20261129',DATA/'gpb-capability-study-20261129',DATA/'gpb-capability-study-20261130']
    prefixes={'scanpy':'Scanpy','squidpy':'Squidpy','wnn':'Seurat WNN','deeptools':'deepTools','recent-paper':'Recent paper case','historical-paper':'Historical paper case'}
    for base in bases:
        for prefix,method in prefixes.items():
            paths=list(base.glob(prefix+'-attempt-*/report.json'))
            paths += [p for p in base.glob(prefix+'-attempt-*/report-derived-20261130.json') if not (p.parent/'report.json').exists()]
            for path in sorted(paths):
                record=read(path);item=dict(attempt=path.parent.name,method=method,status=record['status'],code=record.get('code'),error=record.get('error'),
                    source_to_delivery_seconds=record.get('source_to_validated_delivery_seconds',record.get('source_to_delivery_seconds')),
                    source_to_terminal_failure_seconds=source_failure_duration(record),
                    failure_duration_basis='Recorded ended_utc minus source_submitted_utc; excludes pre-source queue' if source_failure_duration(record) is not None else None,
                    total_elapsed_seconds=record.get('total_elapsed_seconds',record.get('elapsed_seconds')),queue_wait_seconds=record.get('queue_wait_seconds'),
                    scope='development_assisted; not a held-out automatic trial',attempt_type=record.get('attempt_type','development_source_packaging'),recovery_elapsed_seconds=record.get('recovery_elapsed_seconds'),**evidence(path))
                usage=path.parent/'package/model/usage.json'
                if usage.exists():
                    item.update(usage_metrics(read(usage)))
                    item['usage_evidence']=evidence(usage)
                budget=path.parent/'package/model/experiment-budget.json'
                if budget.exists():
                    b=read(budget);item['model_budget_evidence']=evidence(budget)
                    item['model_budget_limits']=b['limits'];item['model_budget_observed']=b.get('observed')
                    item['model_budget_enforcement']=b.get('enforcement')
                supervisor=path.parent/'supervisor.json'
                if supervisor.exists():
                    s=read(supervisor);item['supervisor_evidence']=evidence(supervisor)
                    item['whole_job_wall_limit_seconds']=s.get('max_wall_seconds')
                    item['supervisor_status']=s.get('status')
                attempts.append(item);timings.extend(timing_rows(record,path,method));runtimes.extend(original_runtime_rows(record,method))
                name=f'{base.name}-{path.parent.name}.json';target=out/name;target.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
                snapshots.append({'original':str(path),'snapshot':name,'sha256':digest(target)})
    # Timing evidence for previously accepted methods is retained separately. It
    # must not be interpreted as a new source-to-container packaging attempt.
    seen_reports={r['report'] for r in timings}
    for row in methods:
        paths=[Path(e['path']) for e in row['evidence'] if Path(e['path']).name=='report.json']
        if row.get('bundle'):
            bpath=Path(row['bundle']);b=read(bpath);ref=b.get('evidence')
            if isinstance(ref,dict) and (ref.get('path') or ref.get('external_judge')):
                p=bpath.parent/ref.get('path',ref.get('external_judge'))
                if digest(p)!=ref['sha256']:raise ValueError('Recorded bundle evidence changed')
                paths.append(p)
        for path in paths:
            if str(path) in seen_reports:continue
            record=read(path);timings.extend(timing_rows(record,path,row['method']));runtimes.extend(original_runtime_rows(record,row['method']));seen_reports.add(str(path))
    runtimes=list({r['provenance']:r for r in runtimes}.values())
    native_qualifications=[]
    for path in sorted((DATA/'gpb-capability-study-20261130').glob('wnn-resource-native-*/report.json')):
        native=read(path)
        native_qualifications.append(dict(status=native['status'],dataset=native.get('dataset'),
            elapsed_seconds=native.get('elapsed_seconds'),new_native_fits=native.get('new_native_fits'),
            environment=native.get('environment'),scope=native.get('scope'),**evidence(path)))
        timings.extend(timing_rows(native,path,'Seurat WNN additional native resource qualification'))
    artifact_deliveries=[]
    for path in sorted(current.glob('*delivery-*/report.json')):
        record=read(path)
        artifact_deliveries.append(dict(delivery=path.parent.name,status=record['status'],code=record.get('code'),
            error=record.get('error'),new_scientific_runs=record.get('new_scientific_runs'),**evidence(path)))
    report=dict(status='measured_capability_snapshot',created_utc=datetime.now(timezone.utc).isoformat(),baseline=evidence(baseline_path),
        selected_attempts={'wnn':a.wnn_attempt,'deeptools':a.deeptools_attempt},collector_sha256=digest(__file__),denominator=14,complete=sum(r['ability']=='passed' for r in methods),groups=counts,methods=methods,
        automatic_success_rate=None,automatic_success_rate_reason='This cohort combines historical implementations and developer-assisted follow-up; it was not a homogeneous frozen autonomous experiment.',
        attempt_rows=len(attempts),attempts=attempts,snapshots=snapshots,additional_native_qualifications=native_qualifications,artifact_deliveries=artifact_deliveries,
        timing_policy='Each timing has an original report and row pointer. Different endpoints, cold preparation, warm reuse, queue and native reference fits must not be averaged or double-counted. Missing measurements remain null.',
        excluded=['single_cell_foundation_models','human_packaging_control'],production_version='0.8.3',validated_profiles=0)
    (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    write_csv(out/'methods.csv',methods,['group','method','workflow','version','contract_id','ability','docker','singularity','original_method_comparison','historical_original_method_comparison','portable_assembly_status','bundle'])
    write_csv(out/'attempts.csv',attempts,['method','attempt','attempt_type','status','code','recovery_elapsed_seconds','source_to_delivery_seconds','source_to_terminal_failure_seconds','failure_duration_basis','total_elapsed_seconds','queue_wait_seconds','model_calls','model_elapsed_seconds','known_input_tokens','known_cached_input_tokens','known_output_tokens','usage_complete','model_cost','scope','path','sha256'])
    write_csv(out/'timings.csv',timings,['method','stage','status','seconds','dataset','report','row_pointer','reused_from','timing_scope'])
    write_csv(out/'analysis-runtimes.csv',runtimes,['method','runtime','seconds','status','dataset','request_sha256','requested_cpus','requested_memory_mb','scope','provenance','sha256'])
    write_csv(out/'additional-native-qualifications.csv',native_qualifications,['status','dataset','elapsed_seconds','new_native_fits','environment','scope','path','sha256'])
    write_csv(out/'artifact-deliveries.csv',artifact_deliveries,['delivery','status','code','error','new_scientific_runs','path','sha256'])
    (out/'checksums.sha256').write_text(''.join(digest(p)+'  '+p.name+'\n' for p in sorted(out.iterdir()) if p.is_file()),encoding='utf8')
    print(json.dumps({'complete':report['complete'],'denominator':14,'attempts':len(attempts),'timing_rows':len(timings),'output':str(out)}))


if __name__=='__main__':main()
