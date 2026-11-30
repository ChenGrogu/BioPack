"""Bind original Python dependencies to a measured, separate image interpreter.

This is an installation boundary, not a scientific interface or a method adapter.
Only controller/operator settings select the interpreter; source/model text cannot.
"""
import copy
import json
from pathlib import PurePosixPath
import re
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from biopack import process
from biopack.common import require,read_json,ROOT


def executable_path(value):
    require(isinstance(value,str) and re.fullmatch(r'/[A-Za-z0-9_./-]+',value)
        and '..' not in PurePosixPath(value).parts,'E_ENVIRONMENT','Native interpreter must be a safe absolute Linux path')
    return value


def probe(image, executable):
    executable=executable_path(executable)
    require(re.fullmatch(r'sha256:[a-f0-9]{64}',image or ''),'E_IMAGE','Immutable image ID required')
    from biopack.packaging.python_metadata import runtime_code
    code=runtime_code()+'import sys,platform,json;print(json.dumps(dict(executable=sys.executable,python=platform.python_version(),**installed_metadata())))'
    command=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
        '--security-opt','no-new-privileges','--memory','256m','--cpus','1','--pids-limit','64',
        '--entrypoint',executable,image,'-I','-c',code]
    p=process.run(command,capture_output=True,text=True,timeout=60)
    require(p.returncode==0,'E_ENVIRONMENT_PROBE','Native interpreter metadata probe failed: '+p.stderr[-1200:])
    result=json.loads(p.stdout)
    require(result['executable']==executable,'E_ENVIRONMENT','Native interpreter path differs from the requested binding')
    return dict(version='1.0.0',image_id=image,**result,scope='Installed metadata only; no scientific execution')


def checked_requirements(requirements, inventory):
    installed={canonicalize_name(k):v for k,v in inventory['packages'].items()}
    for raw in requirements:
        req=Requirement(raw)
        require(not req.url and not req.marker and not req.extras and len(req.specifier)==1
            and next(iter(req.specifier)).operator=='==' and '*' not in str(req.specifier),
            'E_DEPENDENCIES','Native requirements need one exact distribution pin without extras/markers: '+raw)
        actual=installed.get(canonicalize_name(req.name))
        require(actual is not None and req.specifier.contains(actual),'E_ENVIRONMENT','Native version absent or incompatible: '+raw)
    return list(requirements)


def bind(capability, inventory):
    declared=list(capability['environment']['pip'])
    installed={canonicalize_name(k):v for k,v in inventory['packages'].items()}
    pins={}
    for raw in declared:
        req=Requirement(raw)
        require(not req.url and not req.marker and not req.extras,'E_DEPENDENCIES','Native requirement cannot contain URL, extras or markers: '+raw)
        name=canonicalize_name(req.name);actual=installed.get(name)
        require(actual is not None and req.specifier.contains(actual,prereleases=True),'E_ENVIRONMENT','Native version absent or incompatible: '+raw)
        pins[name]=name+'=='+actual
    requirements=checked_requirements(list(pins.values()),inventory)
    require(requirements,'E_ENVIRONMENT','An explicit native environment requires declared distribution pins')
    return {**copy.deepcopy(inventory),'requirements':requirements,'declared_requirements':declared,
            'resolution':'All declared constraints checked against the immutable image inventory; exact measured pins used for generation and build verification'}


def split_requirements(requirements, binding):
    """Never drop a constraint: native pins are checked separately, other pins installed."""
    expected={canonicalize_name(Requirement(x).name):x for x in binding['requirements']}
    native=[];bridge=[]
    for raw in requirements:
        name=canonicalize_name(Requirement(raw).name)
        (native if name in expected else bridge).append(raw)
    require(set(expected)=={canonicalize_name(Requirement(x).name) for x in native},'E_DEPENDENCIES','Generated plan omitted native requirements')
    checked_requirements(native,binding)
    return bridge,native


def verify_inventory_files(generated, binding):
    """Check copied native metadata before building; never rewrite model code.

    Only JSON documents explicitly shaped as Python distribution inventories are
    checked here. This is not an interpreter for generated code and does not
    prove that arbitrary Python literals or later subprocesses use the binding.
    """
    installed={canonicalize_name(k):v for k,v in binding['packages'].items()}
    mismatches=[]
    for item in generated['supporting_files']:
        if not item['path'].endswith('.json'):continue
        try: value=json.loads(item['content'])
        except (ValueError,TypeError):continue  # Other JSON is not a native inventory.
        if not (isinstance(value,dict) and isinstance(value.get('python'),str)
                and isinstance(value.get('packages'),dict)
                and all(isinstance(k,str) and isinstance(v,str) for k,v in value['packages'].items())):continue
        expected={'python':binding['python']}
        actual={'python':value['python']}
        for name,version in value['packages'].items():
            key='packages.'+name
            expected[key]=installed.get(canonicalize_name(name))
            actual[key]=version
        for key in actual:
            if actual[key]!=expected[key]:
                mismatches.append(dict(path=item['path'],field=key,generated=actual[key],measured=expected[key]))
    require(not mismatches,'E_ENVIRONMENT_METADATA',
        'Generated native inventory conflicts with measured image metadata: '+json.dumps(mismatches[:20],ensure_ascii=True)+
        '. Read the controller-owned /opt/biopack/native-python-binding.json at runtime instead of copying an inventory; do not alter the native environment.')


def public_context(goal,target,native_inventory=None,base_inventory=None):
    # Never copy an arbitrary configuration dictionary, API key, or host inventory.
    result={'goal':goal,'target':{k:target[k] for k in ('os','architecture','device','offline','python_environment') if k in target}}
    from biopack.packaging.execution_context import semantics
    result['execution_semantics']=semantics()
    if base_inventory:
        result['base_environment']={k:copy.deepcopy(base_inventory[k]) for k in ('image_id','python','python_executable','python_packages','r_packages','platform','coverage','scope')}
    if native_inventory:
        result['native_python']={k:copy.deepcopy(native_inventory[k]) for k in ('version','image_id','executable','python','packages','scope')}
        result['dependency_policy']='environment.python selects the Python 3.11 protocol bridge, not the original method interpreter. environment.pip declares original method requirements in the separate measured native interpreter. Every constraint is checked there and resolved to its exact installed version; no upgrade or constraint is discarded. Generate only those exact native pins. They are not installed into the protocol bridge. Invoke original code through the native executable using a subprocess; bridge imports use its own existing versions.'
    return result


def protocol():
    return read_json(ROOT/'task_specs/protocol.schema.json')
