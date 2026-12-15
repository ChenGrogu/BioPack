"""Read-only project history, independent of the conversational context window."""
from pathlib import Path
import re

from fastapi import HTTPException

from biopack.common import BioPackError, require
from biopack.web import library

BUILD_TOOLS = ('packaging_submit', 'environment_build')


def overview(records):
    # Avoid collect(), which persists observations, and the 100-call context limit.
    with records.jobs.connect() as db:
        projects = {p['id']: dict(p, updated=p['created'], sources=[], builds=[])
                    for p in db.execute('SELECT id,title,created FROM wb_projects')}
        for item in db.execute('''
                SELECT project_id,title,created FROM wb_records r
                WHERE kind IN ('paper','repository') AND version=(
                    SELECT max(version) FROM wb_records WHERE id=r.id)
                ORDER BY created DESC'''):
            project = projects[item['project_id']]
            project['sources'].append(item['title'])
            project['updated'] = max(project['updated'], item['created'])
        for row in db.execute('''
                SELECT c.project_id,c.job_id AS id,c.tool,c.created,j.updated,j.status,
                       substr(json_extract(c.args,'$.goal'),1,240) AS goal
                FROM wb_calls c JOIN jobs j ON j.id=c.job_id
                WHERE c.tool IN (?,?) ORDER BY c.created DESC,c.id DESC''', BUILD_TOOLS):
            item = dict(row)
            project = projects[item.pop('project_id')]
            project['builds'].append(item)
            project['updated'] = max(project['updated'], item['updated'], item['created'])
    return sorted(projects.values(), key=lambda p: p['updated'], reverse=True)


def brief(job):
    # Include operational milestones only. No raw prompts, stderr, commands or host paths.
    events = []
    for event in job['events']:
        if event.get('stage') not in ('start','build','delivered','finish','reused_capability','shared_environment_split'):
            continue
        events.append({k: event[k] for k in ('stage','time','capability','attempt','returncode','status')
                       if k in event and isinstance(event[k], (int,float,str))})
    summary = job.get('summary') or {}
    capabilities = summary.get('capabilities') or {}
    problems = [summary, *(capabilities.values() if isinstance(capabilities, dict) else capabilities)]
    errors = []
    for problem in problems:
        if not isinstance(problem, dict):
            continue
        error = problem.get('error') or problem.get('reason')
        if isinstance(error, dict):
            error = ' · '.join(str(error[k]) for k in ('code','message') if error.get(k))
        if isinstance(error, str) and error.strip():
            line = error.strip().splitlines()[0][:350]
            if re.search(r'(?i)password|api[_ -]?key|authorization|bearer |token\s*[:=]|sk-[\w-]{12}', line):
                line = 'E_PRIVATE_DETAIL'
            errors.append(line)
    return dict(id=job['id'], status=job['status'], stage=job['stage'], updated=job['updated'],
                events=events[-12:], errors=errors[:3], responses=job['model_responses'],
                goal=job['payload'].get('goal',''), classified='classification' in job)


def deliveries(store, key, paths):
    # Match the actual bundle file, never a method's latest version or a similar name.
    bundles = {p for p in paths.values() if p.name == 'bundle.json'}
    registered = {Path(r['_bundle_path']):r for r in library.inventory(store)
                  if Path(r['_bundle_path']) in bundles} if bundles else {}
    folders = {p.parent:r for p,r in registered.items()}
    groups = {}
    for name, path in paths.items():
        if path.name not in ('image.docker.tar', 'image.sif', 'Dockerfile', 'Apptainer.def', 'build-context.zip', 'README.md', 'INPUT_OUTPUT.md', 'USAGE.md',
                             'bundle.json', 'interface.json', 'run.py', 'run-slurm.sh', 'environment-receipt.json'):
            continue
        row = folders.get(path.parent)
        if row:
            owner, filename = 'entry:' + row['entry_id'], path.name
            label = row['organization'].get('title') or row['default_title']
        else:
            owner, filename = key, name
            label = name.rsplit('/', 1)[0]
        group = groups.setdefault((owner,label), dict(owner=owner, title=label, files=[]))
        if not any(f['name'] == filename for f in group['files']):
            group['files'].append(dict(name=filename, size=path.stat().st_size))
    return list(groups.values())


def detail(service, project, key, artifact_map):
    service.records.job(project, key)
    with service.jobs.connect() as db:
        call = db.execute('SELECT tool FROM wb_calls WHERE project_id=? AND job_id=?', (project,key)).fetchone()
    require(call and call['tool'] in BUILD_TOOLS, 'E_PROJECT_SCOPE', '请选择本项目的封装记录。')
    result = brief(service.details(key))
    result['deliveries'] = []
    if result['status'] in ('passed','partial','failed','blocked','cancelled','interrupted'):
        try:
            result['deliveries'] = deliveries(service.jobs, key, artifact_map(key))
        except (BioPackError, OSError, KeyError, TypeError, ValueError, HTTPException):
            # A damaged historical delivery must not hide the attempt or its failure.
            result['files_unavailable'] = True
    return result
