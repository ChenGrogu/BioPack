import ast
from biopack.market.probe_support import dependencies
from biopack.market.install import PROBE,python_recipe
from biopack.market.native_source import PROBE as NATIVE_PROBE
from biopack.market.script_recipe import PYTHON_PROBE


def test_python37_probes_retain_installation_checks_and_have_a_metadata_backport():
    for code in [PROBE,NATIVE_PROBE,PYTHON_PROBE]:
        ast.parse(code,feature_version=(3,7))
        assert 'except ImportError:\n    import importlib_metadata as m' in code
        assert 'm.distributions()' in code
    assert 'Declared native dependency unavailable' in PROBE
    assert 'Original source changed' in NATIVE_PROBE
    assert 'Scientific source file changed' in PYTHON_PROBE


def test_backport_only_added_for_selected_legacy_generation():
    assert dependencies({'requires_python':'>=3.7,<3.8'})==['importlib-metadata==6.7.0']
    for requirement in [None,'>=3.7','>=3.8,<3.9','>=3.11,<3.12']:
        assert dependencies({'requires_python':requirement})==[]
    files=python_recipe({'source':{'package':'example','installer':'pypi','selected_version':'1.0','requires_python':'>=3.7,<3.8'}},'legacy:fixed')
    assert files['requirements.txt']=='example==1.0\nimportlib-metadata==6.7.0\n'
