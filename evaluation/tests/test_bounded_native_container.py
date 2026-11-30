import pytest
from biopack.common import BioPackError
from evaluation.bounded_native_container import guarded_command

IMAGE = 'sha256:' + 'a' * 64


def test_arguments_remain_literal_and_original_program_is_retained():
    original = ['docker', 'run', '--network', 'none', '--entrypoint', 'python', IMAGE,
                '/code/original.py', 'literal $(value); space']
    result = guarded_command(original, 120)
    assert result == ['docker', 'run', '--network', 'none', '--entrypoint', '/usr/bin/timeout', IMAGE,
                      '--signal=TERM', '--kill-after=15s', '120s', 'python', '/code/original.py', 'literal $(value); space']
    assert original[5] == 'python'


@pytest.mark.parametrize('deadline', [0, -1, True, 1.5])
def test_invalid_deadline_rejected(deadline):
    with pytest.raises(BioPackError, match='integer deadline'):
        guarded_command(['docker', 'run', '--entrypoint', 'python', IMAGE, '-V'], deadline)


def test_ambiguous_entrypoint_not_guessed():
    with pytest.raises(BioPackError, match='Explicit Docker entrypoint'):
        guarded_command(['docker', 'run', IMAGE, 'python', '-V'], 5)
