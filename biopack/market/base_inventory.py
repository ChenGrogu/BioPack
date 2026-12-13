"""Read exact dependency constraints from the installed shared runtime itself."""
import json
from pathlib import Path
from packaging.requirements import Requirement
from packaging.markers import default_environment
from packaging.utils import canonicalize_name
from .oci import read_json,write_json,digest


PROBE='''import json,sys
try:
 import importlib.metadata as m
except ImportError:
 try:
  import importlib_metadata as m
 except ImportError:
  m=None
if m is not None:
 packages={d.metadata['Name']:{'version':d.version,'requires':d.requires or []} for d in m.distributions()}
else:
 import pkg_resources
 packages={d.project_name:{'version':d.version,'requires':[str(r) for r in d.requires()]} for d in pkg_resources.working_set}
print(json.dumps({'python':'.'.join(map(str,sys.version_info[:2])),
 'python_full_version':'.'.join(map(str,sys.version_info[:3])), 'packages':packages}))
'''


def exact_dependency_pins(inventory,pins):
    """Add only exact transitive constraints of pinned distributions, not all installed packages."""
    packages={canonicalize_name(k):v for k,v in inventory['packages'].items()}
    result={canonicalize_name(k):v for k,v in pins.items()};pending=list(result)
    environment=default_environment();series=inventory['python']
    environment.update(python_version=series,python_full_version=inventory.get('python_full_version',series+'.0'),sys_platform='linux',
        platform_system='Linux',os_name='posix',platform_machine='x86_64',extra='')
    while pending:
        name=pending.pop();distribution=packages.get(name)
        if not distribution or distribution['version']!=result[name]:raise ValueError('Pinned base package differs from its inventory: '+name)
        for text in distribution.get('requires',[]):
            req=Requirement(text)
            if req.marker and not req.marker.evaluate(environment):continue
            specs=list(req.specifier)
            if req.url or len(specs)!=1 or specs[0].operator!='==' or '*' in specs[0].version:continue
            key=canonicalize_name(req.name);actual=packages.get(key)
            if not actual or not req.specifier.contains(actual['version'],prereleases=True):
                raise ValueError('Installed base violates exact dependency: '+text)
            if key not in result:result[key]=actual['version'];pending.append(key)
    return result


def observe(image,folder):
    from .install import inspect,run_command
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);actual=inspect(image)
    target=folder/'inventory.json'
    if target.exists():
        previous=read_json(target)
        if previous['image_id']!=actual['Id']:raise ValueError('Shared base tag changed since inventory observation')
        return previous
    run_command(['docker','run','--rm','--network','none','--read-only','--tmpfs','/tmp:size=64m',
        '--entrypoint','python',actual['Id'],'-c',PROBE],folder/'inventory.log',{},separate_stderr=True)
    measured=json.loads((folder/'inventory.log').read_text(encoding='utf8'))
    record={**measured,'image_id':actual['Id'],'image_reference':image,'scope':'Installed versions and dependency metadata, not scientific execution',
        'log_sha256':digest(folder/'inventory.log')}
    write_json(target,record);return record
