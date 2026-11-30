import builtins
import json
from types import SimpleNamespace
import pytest
from biopack.packaging.python_metadata import installed_metadata, runtime_code
from biopack.packaging.dependencies import version_receipt_code


@pytest.fixture
def metadata_imports(monkeypatch):
    original=builtins.__import__
    def setup(backend, versions=(('Tool_Name','1.2'),('tool-name','9.9'))):
        distributions=[SimpleNamespace(metadata={'Name':name},version=version) for name,version in versions]
        module=SimpleNamespace(distributions=lambda:distributions)
        def wrapped(name, globals=None, locals=None, fromlist=(), level=0):
            if name=='importlib' and 'metadata' in fromlist:
                if backend=='stdlib':return SimpleNamespace(metadata=module)
                raise ImportError('Python 3.7 has no stdlib metadata')
            if name=='importlib_metadata':
                if backend=='backport':return module
                raise ImportError('No backport installed')
            if name=='pkg_resources':
                if backend=='none':raise ImportError('No metadata reader installed')
                return SimpleNamespace(working_set=[SimpleNamespace(project_name=n,version=v) for n,v in versions])
            return original(name,globals,locals,fromlist,level)
        monkeypatch.setattr(builtins,'__import__',wrapped)
    return setup


@pytest.mark.parametrize('backend,expected',[('stdlib','importlib.metadata'),('backport','importlib_metadata'),('legacy','pkg_resources')])
def test_historical_readers_preserve_first_distribution_precedence(metadata_imports,backend,expected):
    metadata_imports(backend)
    result=installed_metadata()
    assert result['packages']=={'Tool_Name':'1.2'}
    assert result['metadata_backend']==expected and len(result['shadowed_packages'])==1


def test_missing_reader_fails_closed(metadata_imports):
    metadata_imports('none')
    with pytest.raises(ImportError):installed_metadata()


def test_native_build_receipt_supports_legacy_but_rejects_wrong_pin(metadata_imports,capsys):
    metadata_imports('legacy')
    exec(version_receipt_code(['tool-name==1.2']),{})
    assert json.loads(capsys.readouterr().out)['installed_versions']=={'tool-name':'1.2'}
    with pytest.raises(AssertionError):exec(version_receipt_code(['tool-name==9.9']),{})
    with pytest.raises(KeyError):exec(version_receipt_code(['absent==1.0']),{})


def test_embedded_code_compiles_under_python37_grammar():
    import ast
    ast.parse(runtime_code(),feature_version=(3,7))
    ast.parse(version_receipt_code(['tool-name==1.2']),feature_version=(3,7))
