from pathlib import PureWindowsPath,PurePosixPath
import shlex
from evaluation.index_capability_delivery_20261130_v2 import example_relative_path

def test_windows_generated_index_addresses_the_linux_example_with_spaces():
    root=PureWindowsPath('D:/BioPack/a method')
    request=root/'examples'/'complete cohort'/'request.json'
    relative=example_relative_path(request,root)
    command=f'python3 run.py --request "{relative}" --output results/example'
    arguments=shlex.split(command,posix=True)
    value=arguments[arguments.index('--request')+1]
    # This is the filesystem layout after copying the bundle onto Linux.
    files={PurePosixPath('examples/complete cohort/request.json')}
    assert PurePosixPath(value) in files
    assert PurePosixPath(value).parts==('examples','complete cohort','request.json')
