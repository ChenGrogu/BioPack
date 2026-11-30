import pytest
from biopack.common import BioPackError
from evaluation.formal_runtime_memory_recovery import memory_configuration


def test_add_only_wsl2_memory_and_preserve_other_sections():
    source = '[wsl2]\r\nswap=4GB\r\n[experimental]\r\nautoMemoryReclaim=gradual\r\n'
    assert memory_configuration(source) == '[wsl2]\r\nmemory=24GB\r\nswap=4GB\r\n[experimental]\r\nautoMemoryReclaim=gradual\r\n'


def test_replace_existing_cap_without_changing_other_settings():
    source = '[wsl2]\nmemory=16GB\nswap=4GB\nnetworkingMode=nat\n'
    assert memory_configuration(source) == source.replace('memory=16GB', 'memory=24GB')


@pytest.mark.parametrize('source', ['[wsl2]\nmemory=16GB\nmemory=8GB\n', '[other]\nmemory=16GB\n', '[wsl2]\n[wsl2]\n'])
def test_reject_ambiguous_configuration(source):
    with pytest.raises(BioPackError): memory_configuration(source)
