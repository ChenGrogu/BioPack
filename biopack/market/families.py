"""Conservative shared-layer selection from declared package constraints."""
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.markers import default_environment
from packaging.specifiers import SpecifierSet


def select(source, series, bases):
    fallback=bases[series]
    for reused in bases.get('verified_software_bases',[]):
        if (canonicalize_name(source.get('package',''))==canonicalize_name(reused['package'])
            and source.get('selected_version')==reused['version']
            and source.get('source_repository')==reused['source_repository']
            and series==reused['python']):return reused['image']
    requirements=source.get('requirements')
    if not isinstance(requirements,list) or not requirements:return fallback
    environment=default_environment()
    environment.update(python_version=series,python_full_version=series+'.0',
        sys_platform='linux',platform_system='Linux',os_name='posix',platform_machine='x86_64',extra='')
    # Multiline setup.cfg requirements commonly begin with a blank line. Blank
    # separators are not dependencies; malformed nonempty entries still reject
    # shared-layer selection rather than having their constraints discarded.
    if any(not isinstance(r,str) for r in requirements):return fallback
    try:parsed=[Requirement(r.strip()) for r in requirements if r.strip()]
    except (ValueError,TypeError):return fallback
    cross_python=bases.get('allow_verified_python_family_fallback',False)
    try:python_requirement=SpecifierSet(source.get('requires_python') or '') if cross_python else None
    except (ValueError,TypeError):return fallback
    candidates=[]
    for family in bases.get('families',[]):
        family_series=family['python'];full_version=family.get('python_full_version')
        if family_series!=series:
            # Cross-generation selection needs a measured interpreter, not a
            # guessed series or a tag. The package still undergoes installation
            # and offline checks; this selects a candidate, not a valid result.
            if not cross_python or not full_version or not family.get('dependency_evidence'):continue
        if cross_python and full_version and not python_requirement.contains(full_version,prereleases=True):continue
        candidate_environment={**environment,'python_version':family_series,
            'python_full_version':full_version or family_series+'.0'}
        active=[req for req in parsed if not req.marker or req.marker.evaluate(candidate_environment)]
        names={canonicalize_name(req.name) for req in active}
        needed={canonicalize_name(name) for name in family.get('requires_any',[])}
        excluded={canonicalize_name(name) for name in family.get('excludes',[])}
        if (needed and not names.intersection(needed)) or names.intersection(excluded):continue
        versions={canonicalize_name(k):v for k,v in family['pins'].items()}
        overlaps=0;conflict=False
        for req in active:
            version=versions.get(canonicalize_name(req.name))
            if version is None:continue
            overlaps+=1
            if req.url or (req.specifier and not req.specifier.contains(version,prereleases=True)):conflict=True;break
        if overlaps and not conflict:
            if not cross_python:return family['image']
            framework_names={'torch','torchvision','torchaudio','torchtext','tensorflow','tensorflow-cpu','tensorflow-gpu'}
            # A family that satisfies an explicit framework pin takes priority
            # over a NumPy-only family that cannot provide that framework.
            framework_coverage=len(names.intersection(versions).intersection(framework_names))
            candidates.append(((framework_coverage,family_series==series,overlaps),family['image']))
    if candidates:return max(candidates,key=lambda v:v[0])[1]
    return fallback
