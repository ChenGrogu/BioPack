from biopack.market.catalogue import python_metadata


def test_setup_dictionary_retains_dynamic_dependency_uncertainty():
    text="""from setuptools import setup
import platform
config={'name':'example','version':'1.0','install_requires':['numpy']+([] if platform.system()=='Darwin' else ['torch'])}
if __name__=='__main__': setup(**config)
"""
    row=python_metadata({'setup.py':text})
    assert row['name']=='example' and row['version']=='1.0'
    assert row['requirements'] is None


def test_setup_literal_dictionary():
    row=python_metadata({'setup.py':"config={'name':'example','version':'1.0','install_requires':['numpy==1.26.4']}\nsetup(**config)"})
    assert row['requirements']==['numpy==1.26.4']


def test_setup_dynamic_name_is_not_executed(tmp_path):
    target=tmp_path/'should-not-exist'
    text="from pathlib import Path\nconfig={'name':Path("+repr(str(target))+ ").write_text('executed'),'version':'1.0'}\nsetup(**config)"
    assert python_metadata({'setup.py':text}) is None
    assert not target.exists()
