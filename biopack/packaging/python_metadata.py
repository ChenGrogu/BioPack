"""Read distribution metadata in both modern and historical native interpreters."""
import inspect


def installed_metadata():
    # This function is copied as plain source into an isolated native interpreter.
    # Keep it compatible with Python 3.7 and avoid controller imports/state.
    import re
    try:
        from importlib import metadata
        backend = 'importlib.metadata'
    except ImportError:
        try:
            import importlib_metadata as metadata
            backend = 'importlib_metadata'
        except ImportError:
            metadata = None
            import pkg_resources
            backend = 'pkg_resources'
    if metadata is None:
        rows = [(d.project_name, d.version) for d in pkg_resources.working_set]
    else:
        rows = [(d.metadata.get('Name'), d.version) for d in metadata.distributions()]
    packages = {}; seen = set(); shadowed = []
    for name, version in rows:
        if not name:
            continue
        canonical = re.sub(r'[-_.]+', '-', name).lower()
        if canonical in seen:
            shadowed.append({'name': name, 'version': version})
            continue
        seen.add(canonical)
        packages[name] = version
    return dict(packages=packages, metadata_backend=backend, shadowed_packages=shadowed)


def runtime_code():
    return inspect.getsource(installed_metadata)+'\n'
