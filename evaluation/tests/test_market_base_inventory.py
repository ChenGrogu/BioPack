import pytest
from biopack.market.base_inventory import exact_dependency_pins
from biopack.market.families import select


def test_indirect_triton_conflict_rejects_incompatible_cuda_base():
    inventory={'python':'3.11','packages':{'torch':{'version':'2.5.1+cu121','requires':['triton==3.1.0; sys_platform == "linux"','numpy>=1.24']},
        'triton':{'version':'3.1.0','requires':[]},'numpy':{'version':'1.26.4','requires':[]}}}
    pins=exact_dependency_pins(inventory,{'torch':'2.5.1+cu121'})
    assert pins=={'torch':'2.5.1+cu121','triton':'3.1.0'}
    bases={'3.11':'','families':[{'python':'3.11','image':'cuda-new','requires_any':['torch'],'pins':pins},
        {'python':'3.11','image':'cuda-compatible','requires_any':['torch'],'pins':{'torch':'2.1.1+cu121','triton':'2.1.0'}}]}
    assert select({'requirements':['torch>=2','triton>=2,<3']},'3.11',bases)=='cuda-compatible'


def test_base_metadata_must_match_actual_versions():
    inventory={'python':'3.11','packages':{'torch':{'version':'2.5.1+cu121','requires':['triton==3.1.0']},'triton':{'version':'2.1.0','requires':[]}}}
    with pytest.raises(ValueError,match='violates exact dependency'):exact_dependency_pins(inventory,{'torch':'2.5.1+cu121'})
    with pytest.raises(ValueError,match='differs from its inventory'):exact_dependency_pins(inventory,{'torch':'2.1.1+cu121'})


def test_platform_extras_and_local_version_equality_are_preserved():
    inventory={'python':'3.11','packages':{'torchvision':{'version':'0.16.1+cu121','requires':['torch==2.1.1','windows-extra==1; sys_platform == "win32"','optional==1; extra == "docs"']},
        'torch':{'version':'2.1.1+cu121','requires':[]}}}
    assert exact_dependency_pins(inventory,{'torchvision':'0.16.1+cu121'})=={'torchvision':'0.16.1+cu121','torch':'2.1.1+cu121'}
