"""Checksum-verified, read-only resources required by an upstream namespace."""
import json
from pathlib import Path
import re
from .oci import digest


def resources(source, allowed_root=None):
    manifest = source.get('runtime_asset_manifest')
    if not manifest:
        if source.get('r_bioc_file_cache'):
            raise ValueError('Bioconductor cache requires a pinned resource manifest')
        return []
    path = Path(manifest)
    if allowed_root is not None and not path.resolve().is_relative_to(Path(allowed_root).resolve()):
        raise ValueError('Resource manifest is outside the campaign asset directory')
    if path.is_symlink() or digest(path) != source.get('runtime_asset_manifest_sha256'):
        raise ValueError('Resource manifest changed')
    rows = json.loads(path.read_text(encoding='utf8'))['files']
    if not isinstance(rows, list) or not rows:
        raise ValueError('Empty resource manifest')
    seen = set(); result = []
    for row in rows:
        if not isinstance(row,dict):raise ValueError('Resource file descriptor must be an object')
        name = row.get('name', '')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]*', name) or name in seen:
            raise ValueError('Invalid or duplicate resource filename')
        seen.add(name); file = path.parent / name
        if file.is_symlink() or not file.is_file() or file.resolve().parent != path.parent.resolve():
            raise ValueError('Resource must be a regular file beside its manifest')
        if not re.fullmatch(r'[0-9a-f]{64}', row.get('sha256', '')) or digest(file) != row['sha256']:
            raise ValueError('Resource checksum mismatch: ' + name)
        result.append({'name': name, 'sha256': row['sha256'], 'bytes': file.stat().st_size,
                       'host_path': str(file.resolve()), 'container_path': '/assets/' + name})
    return result


def bind_arguments(rows):
    return [arg for row in rows for arg in ['-v', row['host_path'] + ':' + row['container_path'] + ':ro']]


def usage_mount(source, record):
    """Use the verified manifest for the mount actually tested by the probe."""
    if not record.get('runtime_assets'):
        return '', ''
    cache = record.get('import_cache')
    if cache:
        folder = '/tmp/.cache/' + cache['directory']
        pin = cache['sha256']
    else:
        folder = '/assets'
        pin = source['runtime_asset_manifest_sha256']
    files = record['runtime_assets']['files']
    if not files or any(row['container_path'] != folder + '/' + row['name'] for row in files):
        raise ValueError('Usage mount does not match verified files')
    return f'-v "$PWD/assets:{folder}:ro" ', pin


def import_cache(software, asset_root, settings):
    """Bind only pinned, verified files in an upstream library's offline cache."""
    key = software['software_id']
    config = settings.get('market_import_caches', {}).get(key)
    if config is None:
        return []
    src = software['source']
    if src.get('runtime_asset_manifest') or src.get('installer') != 'python_github':
        raise ValueError('Incompatible or overlapping import cache')
    subdir = config['directory']
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]*', subdir):
        raise ValueError('Invalid cache directory')
    pins = {'runtime_asset_manifest': config['manifest'],
            'runtime_asset_manifest_sha256': config['sha256']}
    rows = resources(pins, asset_root)
    path = Path(config['manifest'])
    data = json.loads(path.read_bytes())
    if (not src.get('commit') or data.get('software_id') != key
            or data.get('commit') != src['commit'] or digest(path) != config['sha256']):
        raise ValueError('Cache manifest does not match the software revision')
    return [{**item, 'container_path': '/tmp/.cache/' + subdir + '/' + item['name']}
            for item in rows]


def cache_config(source, rows):
    spec = source.get('r_bioc_file_cache')
    if not spec:
        return None
    package = spec.get('package', '')
    directory = spec.get('subdirectory', '')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*', package) or not re.fullmatch(r'[A-Za-z0-9_-]+', directory):
        raise ValueError('Invalid Bioconductor resource cache location')
    files = {row['name']: row for row in rows}; entries = []; seen = set()
    for item in spec.get('resources', []):
        name = item.get('resource_name', '')
        if not isinstance(name, str) or not name or any(c in name for c in '\0\r\n') or name in seen:
            raise ValueError('Invalid or duplicate Bioconductor resource name')
        seen.add(name)
        if item.get('file') not in files:
            raise ValueError('Cache references an unverified resource')
        row = files[item['file']]
        entries.append({'resource_name': name, 'path': row['container_path'], 'sha256': row['sha256']})
    if not entries:
        raise ValueError('Empty Bioconductor resource cache specification')
    return {'package': package, 'subdirectory': directory, 'resources': entries}


R_STARTUP = r'''
local({
    config <- jsonlite::fromJSON('/opt/biopack-install/cache-resources.json', simplifyVector=FALSE)
    cache <- file.path(tools::R_user_dir(config$package, which='cache'), config$subdirectory)
    for (item in config$resources) {
        if (!file.exists(item$path)) stop('Missing required resource: ', item$path)
        actual <- digest::digest(file=item$path, algo='sha256', serialize=FALSE)
        if (!identical(actual, item$sha256)) stop('Resource checksum mismatch: ', item$path)
    }
    bfc <- BiocFileCache::BiocFileCache(cache, ask=FALSE)
    for (item in config$resources) {
        hits <- BiocFileCache::bfcquery(bfc, query=item$resource_name, field='rname', exact=TRUE)
        if (nrow(hits) > 1L) stop('Duplicate cached resource: ', item$resource_name)
        if (nrow(hits) == 1L) {
            actual <- digest::digest(file=hits$rpath[[1]], algo='sha256', serialize=FALSE)
            if (!identical(actual, item$sha256)) stop('Cached resource checksum mismatch: ', item$resource_name)
        } else {
            BiocFileCache::bfcadd(bfc, rname=item$resource_name, fpath=item$path, rtype='local', action='copy')
        }
    }
})
'''
