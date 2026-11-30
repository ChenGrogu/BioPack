"""Version metadata must not abort a complete scientific-input audit."""
import importlib.util
from pathlib import Path
import pytest
from biopack.common import BioPackError

spec = importlib.util.spec_from_file_location('counter_v2', Path(__file__).resolve().parents[2] / 'adapters/featurecounts_complete_v2/adapter.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_non_utf8_compiler_flags_do_not_break_ascii_version_header():
    assert module.version_header(b'samtools 1.21\nUsing htslib 1.21\nCompiler flags: \xab\xff\n') == 'samtools 1.21'


@pytest.mark.parametrize('raw', [b'', b'other-tool 1.21\n', b'samtools \xff\n', b'samtools unknown\n'])
def test_invalid_header_is_rejected_without_replacement_characters(raw):
    with pytest.raises(BioPackError) as exc:
        module.version_header(raw)
    assert exc.value.code == 'E_VERSION'
