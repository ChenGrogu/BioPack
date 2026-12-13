"""Verify additional catalogue methods in an already installed package image.

Bindings never modify the installation attempt or create a duplicate image.
They establish entrypoint availability, not scientific validation.
"""
import json,re,time,uuid
from pathlib import Path
from .oci import read_json,write_json,digest

PROBE=r'''
import hashlib,importlib,inspect,json,pathlib,sys
import importlib.metadata as metadata
package,version,targets=sys.argv[1:]
assert metadata.version(package)==version, 'Installed package version changed'
results=[]
for target in json.loads(targets):
    parts=target.split('.'); value=importlib.import_module(parts[0])
    for name in parts[1:]:value=getattr(value,name)
    assert callable(value), 'Registered method entrypoint is not callable'
    original=inspect.unwrap(value)
    path=inspect.getsourcefile(original)
    assert path and pathlib.Path(path).is_file(), 'Python entrypoint source unavailable'
    results.append({'entrypoint':target,'signature':str(inspect.signature(value)),
        'source_file':path,'source_sha256':hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest(),
        'decorator_unwrapped':original is not value})
print(json.dumps({'package':package,'version':version,'entrypoints':results,
    'meaning':'Entrypoint availability only; no scientific workflow validation'}))
'''

R_PROBE=r'''
args <- commandArgs(trailingOnly=TRUE)
package <- args[[1]]; version <- args[[2]]
if (as.character(utils::packageVersion(package)) != version) stop('Installed package version changed')
targets <- jsonlite::fromJSON(args[[3]])
results <- lapply(targets, function(target) {
    parts <- strsplit(target, '::', fixed=TRUE)[[1]]
    if (length(parts) != 2L || parts[[1]] != package) stop('Invalid R namespace binding')
    value <- getExportedValue(package, parts[[2]])
    if (!is.function(value)) stop('Registered method entrypoint is not callable')
    body_file <- tempfile('entrypoint-')
    writeLines(capture.output(dput(body(value))), body_file, useBytes=TRUE)
    checksum <- system2('sha256sum', body_file, stdout=TRUE)
    if (length(checksum) != 1L || !is.null(attr(checksum, 'status'))) stop('Function checksum failed')
    checksum <- strsplit(checksum, ' ', fixed=TRUE)[[1]][[1]]
    if (!grepl('^[0-9a-f]{64}$', checksum)) stop('Invalid function checksum')
    unlink(body_file)
    list(entrypoint=target, signature=paste(deparse(formals(value)), collapse=' '),
         function_body_sha256=checksum, namespace=environmentName(environment(value)))
})
cat(jsonlite::toJSON(list(package=package,version=version,entrypoints=results,
    meaning='Exported R function availability only; no scientific workflow validation'),auto_unbox=TRUE),'\n')
'''


def language(source):
    inferred='r' if source.get('installer') in ('cran','bioconductor','r_github','r_script') else 'python'
    declared=source.get('entrypoint_language',inferred)
    if declared not in ('python','r') or declared!=inferred:
        raise ValueError('Entrypoint language must match the source installer')
    return declared


def entrypoints(source):
    values=source.get('package_entrypoints')
    if not isinstance(values,list) or not values or any(not isinstance(v,str) for v in values) or len(values)!=len(set(values)):
        raise ValueError('Unique explicit package entrypoints required')
    if language(source)=='r':
        if any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*::[A-Za-z][A-Za-z0-9._]*',v)
               or v.split('::')[0]!=source.get('package') for v in values):
            raise ValueError('Invalid public R namespace entrypoint')
    elif any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+',v) for v in values):
        raise ValueError('Invalid public package entrypoint')
    if not source.get('entrypoint_evidence'):raise ValueError('Entrypoint source evidence required')
    return values


def probe_arguments(source,targets):
    if language(source)=='r':
        return ['Rscript','-e',R_PROBE,source['package'],source['selected_version'],json.dumps(targets)]
    return ['python','-c',PROBE,source['package'],source['selected_version'],json.dumps(targets)]


def verify(root,software,source,attempt_path):
    from .install import inspect as inspect_image,run_command
    root=Path(root);attempt_path=Path(attempt_path).resolve()
    if root.resolve() not in attempt_path.parents:raise ValueError('Attempt outside campaign')
    attempt=read_json(attempt_path);targets=entrypoints(source)
    if (attempt['software_id']!=software['software_id'] or attempt['status']!='installation_checked'
            or attempt.get('offline_probe')!='passed' or attempt.get('oci')!='passed'):
        raise ValueError('Binding requires matching completed installation and archive')
    source_path=Path(source['resolution_file'])
    if digest(source_path)!=source['resolution_sha256']:raise ValueError('Binding source record changed')
    binding=root/'bindings'/source['method_id']/str(time.time_ns());binding.mkdir(parents=True)
    row={'status':'running','started':time.time(),'method_id':source['method_id'],'name':source['name'],
        'software_id':software['software_id'],'image_id':attempt['image_id'],'variant':attempt.get('variant'),
        'installation_attempt':str(attempt_path),'installation_attempt_sha256':digest(attempt_path),
        'source_record':str(source_path),'source_sha256':source['resolution_sha256'],
        'entrypoints':targets,'language':language(source),'scientific_analysis':'not_run','standard_interface':'not_run','controller_sha256':digest(__file__)}
    write_json(binding/'result.json',row)
    try:
        actual=inspect_image(attempt['image_id'])
        if actual['Id']!=attempt['image_id']:raise ValueError('Installed image changed')
        run_command(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',
            '--security-opt','no-new-privileges','--tmpfs','/tmp:size=1g','--memory','6g','--cpus','2',
            '--name','biopack-binding-'+uuid.uuid4().hex[:12],actual['Id'],*probe_arguments(source,targets)],binding/'probe.log',{},separate_stderr=True)
        output=(binding/'probe.log').read_text(encoding='utf8')
        result=json.loads(next(line for line in reversed(output.splitlines()) if line.startswith('{')))
        if [e['entrypoint'] for e in result['entrypoints']]!=targets:raise ValueError('Incomplete entrypoint receipt')
        write_json(binding/'entrypoints.json',result);row.update(status='passed',entrypoint_receipt_sha256=digest(binding/'entrypoints.json'))
    except Exception as exc:row.update(status='failed',reason=f'{type(exc).__name__}: {exc}')
    row.update(finished=time.time(),seconds=time.time()-row['started']);write_json(binding/'result.json',row)
    return row


def records(root):
    """Return receipts whose pinned source and installation are still intact."""
    results=[]
    for path in (Path(root)/'bindings').glob('*/*/result.json'):
        row=read_json(path)
        if row['status']!='passed':continue
        try:
            if digest(row['installation_attempt'])!=row['installation_attempt_sha256']:continue
            if digest(row['source_record'])!=row['source_sha256']:continue
            if digest(path.parent/'entrypoints.json')!=row['entrypoint_receipt_sha256']:continue
        except (OSError,KeyError):continue
        result=read_json(path.parent/'entrypoints.json')
        if [e['entrypoint'] for e in result['entrypoints']]!=row['entrypoints']:continue
        results.append({**row,'record':str(path),'sha256':digest(path)})
    return results


def installed_method_ids(attempts,sources,bindings):
    """Do not count a grouped alias until its own image check has passed."""
    qualified=[a for a in attempts if a['status']=='installation_checked']
    result={m['method_id'] for a in qualified for m in a['methods']
        if not sources.get(m['method_id'],{}).get('package_entrypoints')}
    images={a['image_id'] for a in qualified}
    for binding in bindings:
        source=sources.get(binding['method_id'],{})
        if (binding['status']=='passed' and binding['image_id'] in images
                and binding['source_sha256']==source.get('resolution_sha256')):
            result.add(binding['method_id'])
    return result
