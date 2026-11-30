"""Include the executable catalog in wheels; no checkout path at runtime."""
from pathlib import Path
import shutil
from setuptools import setup
from setuptools.command.build_py import build_py

class BuildWithCatalog(build_py):
    def run(self):
        super().run()
        root=Path(__file__).parent; destination=Path(self.build_lib)/'biopack/_resources'
        for name in ('task_specs','data_types','taxonomy','tools','interfaces','agent'):
            shutil.copytree(root/name,destination/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        if (root/'extensions').exists(): shutil.copytree(root/'extensions',destination/'extensions',dirs_exist_ok=True)
        shutil.copytree(root/'examples/fixtures',destination/'examples/fixtures',dirs_exist_ok=True)
        if (root/'examples/irena').exists():
            shutil.copytree(root/'examples/irena',destination/'examples/irena',dirs_exist_ok=True)
        if (root/'examples/interfaces').exists():
            shutil.copytree(root/'examples/interfaces',destination/'examples/interfaces',dirs_exist_ok=True)
        if (root/'examples/atac-insertions').exists():
            shutil.copytree(root/'examples/atac-insertions',destination/'examples/atac-insertions',dirs_exist_ok=True)
        (destination/'docs').mkdir(parents=True,exist_ok=True)
        shutil.copyfile(root/'docs/output-semantics.md',destination/'docs/output-semantics.md')
        shutil.copyfile(root/'docs/core-interfaces.md',destination/'docs/core-interfaces.md')
        for name in ('requirements.lock','pyproject.toml'):
            shutil.copyfile(root/name,destination/name)
        (destination/'runtimes').mkdir(exist_ok=True)
        shutil.copyfile(root/'runtimes/Dockerfile',destination/'runtimes/Dockerfile')
        # Packaging uses trusted runtime source, separate from generated files.
        shutil.copytree(root/'biopack',destination/'biopack',dirs_exist_ok=True,ignore=shutil.ignore_patterns('_resources','__pycache__','*.pyc'))

setup(cmdclass={'build_py':BuildWithCatalog})
