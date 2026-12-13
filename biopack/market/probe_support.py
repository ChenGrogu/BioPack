"""Dependencies used by BioPack's installation checks, separate from method code."""
from packaging.specifiers import SpecifierSet


# Verified against the released wheel member list and the installed RECORD.
# Metadata-only entries may be skipped ONLY for this exact wheel, and the
# named public functions must resolve in the same offline check.
WHEEL_ENTRYPOINTS = {
    '12c1fa121d0ad237465fdad544d5cbe611ad411b5ca89218c6bb68da0723d60c': {
        'package': 'tangram-sc', 'version': '1.0.4', 'module': 'tangram',
        'metadata_only': ['data', 'figures'],
        'callables': ['map_cells_to_space', 'project_genes'],
    }
}


def wheel_evidence(source):
    if source.get('installer') != 'pypi':
        return {}
    for item in source.get('distribution_files') or []:
        checksum = item.get('digests', {}).get('sha256')
        rule = WHEEL_ENTRYPOINTS.get(checksum)
        if (rule and source.get('package') == rule['package']
                and source.get('selected_version') == rule['version']
                and item.get('filename', '').endswith('.whl')):
            return {**rule, 'sha256': checksum}
    return {}


def dependencies(source):
    requirement=source.get('requires_python')
    if not requirement:return []
    spec=SpecifierSet(requirement)
    if spec.contains('3.7.17') and not any(spec.contains(v+'.99') for v in ['3.8','3.9','3.10','3.11','3.12','3.13']):
        return ['importlib-metadata==6.7.0']
    return []
