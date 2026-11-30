"""Target-aware distribution sources, independent of task or method names."""
import json
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version
from biopack.common import ROOT, read_json, require, sha256

# Protocol dependencies in a fresh analysis interpreter. Explicit method/paper
# pins override these tested defaults; no installed controller distribution is
# copied into this venv, so its numpy==2.x requirement cannot force an upgrade.
ISOLATED_PROTOCOL_REQUIREMENTS=['jsonschema==4.23.0','PyYAML==6.0.2','packaging==24.2',
    'numpy==1.26.4','scipy==1.11.4','pandas==2.2.3','scikit-learn==1.6.1','anndata==0.10.8']

def isolated_requirements(requirements):
    chosen={canonicalize_name(Requirement(r).name):r for r in ISOLATED_PROTOCOL_REQUIREMENTS}
    chosen.update({canonicalize_name(Requirement(r).name):r for r in requirements})
    return list(chosen.values())

def version_receipt_code(requirements):
    from biopack.packaging.python_metadata import runtime_code
    return (runtime_code()+'import json,sys,re; from packaging.requirements import Requirement; '
            f'reqs=[Requirement(r) for r in {requirements!r}]; '
            'normalize=lambda n:re.sub(r"[-_.]+","-",n).lower(); '
            'inventory=installed_metadata(); packages={normalize(k):v for k,v in inventory["packages"].items()}; '
            'versions={r.name:packages[normalize(r.name)] for r in reqs}; '
            'assert all(r.specifier.contains(versions[r.name]) for r in reqs), versions; '
            'print(json.dumps({"python":sys.version,"executable":sys.executable,"installed_versions":versions,"metadata_backend":inventory["metadata_backend"],"status":"passed"},sort_keys=True))')

def python_compatible(requirement,actual='3.11.18'):
    """Accept version constraints, never free-form annotations or guessed interpreters."""
    from packaging.specifiers import SpecifierSet,InvalidSpecifier
    import re
    from biopack.common import BioPackError
    if re.fullmatch(r'\d+\.\d+(?:\.\d+)?',requirement):
        return actual==requirement or actual.startswith(requirement+'.')
    try:return SpecifierSet(requirement).contains(actual)
    except InvalidSpecifier as exc:raise BioPackError('E_PLAN','environment.python must contain only a version or PEP 440 constraint; put explanations in system_notes: '+requirement) from exc

def install_plan(requirements,target):
    path=ROOT/'agent/dependency-sources.json'
    rules=read_json(path)['rules'];remaining=list(requirements);steps=[]
    for rule in rules:
        if not all(target.get(k)==v for k,v in rule['target'].items()):continue
        names=set(map(canonicalize_name,rule['packages']))
        selected=[r for r in remaining if canonicalize_name(Requirement(r).name) in names]
        if not selected:continue
        for raw in selected:
            req=Requirement(raw)
            pins=[Version(s.version) for s in req.specifier if s.operator=='==' and '*' not in s.version]
            require(len(pins)==1 and (pins[0].local is None or pins[0].local==rule['local_version']),
                    'E_DEPENDENCY_TARGET','Pinned distribution conflicts with target source: '+raw)
        steps.append({**rule,'requirements':selected})
        remaining=[r for r in remaining if r not in selected]
    if remaining:steps.append({'id':'pypi','index_url':'https://pypi.org/simple','requirements':remaining})
    return {'policy_version':'1.0.0','policy_sha256':sha256(path),'target':target,'steps':steps,
            'scope':'Distribution selection only; original package versions and algorithms preserved'}

def docker_install_lines(plan):
    lines=[]
    # Target-specific distributions are installed first. A later ==public-version
    # requirement retains its compatible +cpu local build under PEP 440.
    for step in plan['steps']:
        # Base-image user-site settings must not put dependencies in /work or
        # another mutable HOME that the runtime mounts over.
        command=['python','-m','pip','--isolated','install','--no-user','--no-cache-dir','--index-url',step['index_url']]
        if step.get('local_version'):command+=['--force-reinstall']
        lines.append('RUN '+json.dumps(command+step['requirements']))
    return lines

def verification_code(plan):
    checks=[]
    for step in plan['steps']:
        if not step.get('local_version'):continue
        for raw in step['requirements']:
            checks.append((Requirement(raw).name,step['local_version']))
    forbidden=sorted({p for s in plan['steps'] for p in s.get('forbidden_distribution_prefixes',[])})
    return (
        'import importlib.metadata as m; '
        f'checks={checks!r}; forbidden={forbidden!r}; '
        'versions={name:m.version(name) for name,_ in checks}; '
        'assert all(versions[n].endswith("+"+suffix) for n,suffix in checks), versions; '
        'unexpected=[d.metadata["Name"] for d in m.distributions() if any(d.metadata["Name"].lower().replace("_","-").startswith(p) for p in forbidden)]; '
        'assert not unexpected, ("Target-incompatible distributions",unexpected); '
        'print({"verified_distribution_variants":versions})'
    )
