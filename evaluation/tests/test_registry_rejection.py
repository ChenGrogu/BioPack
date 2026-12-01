"""A rejected image inventory must not change the user's current method list."""
from pathlib import Path
import os
import pytest
from biopack.common import read_json, write_json, BioPackError
from biopack.registry import register_bundle


@pytest.mark.parametrize('inventory', [
    {'path':'software-inventory.json','sha256':'b'*64},
    {'image_id':'sha256:'+'b'*64,'status':'passed'},
])
def test_inventory_rejection_preserves_current_method(tmp_path, inventory):
    sidecar=Path(os.environ['BIOPACK_BUNDLE_REGISTRY'])
    previous={'tool_id':'registry-rejection-example','bundle':str(tmp_path/'older/bundle.json')}
    write_json(sidecar,{'tools':[previous],'history':[previous]})
    original=sidecar.read_bytes()
    bundle=tmp_path/'new/bundle.json'
    write_json(bundle,{'tool':{'tool_id':previous['tool_id'],'contract_id':'test/test@1.0.0'},
        'validation':{'interface_and_execution':'passed'},'image_id':'sha256:'+'a'*64,'software_inventory':inventory})
    with pytest.raises(BioPackError,match='Software inventory belongs'):
        register_bundle(bundle)
    assert sidecar.read_bytes()==original
    assert not Path(os.environ['BIOPACK_ENVIRONMENT_REGISTRY']).exists()


def test_valid_inventory_preserves_history(tmp_path):
    sidecar=Path(os.environ['BIOPACK_BUNDLE_REGISTRY'])
    previous={'tool_id':'registry-success-example','bundle':str(tmp_path/'older/bundle.json')}
    write_json(sidecar,{'tools':[previous],'history':[previous]})
    bundle=tmp_path/'new/bundle.json';image_id='sha256:'+'a'*64
    write_json(bundle,{'tool':{'tool_id':previous['tool_id'],'contract_id':'test/test@1.0.0'},
        'contract_id':'test/test@1.0.0','validation':{'interface_and_execution':'passed'},
        'image_id':image_id,'software_inventory':{'image_id':image_id,'status':'passed'}})
    assert register_bundle(bundle)['status']=='passed'
    saved=read_json(sidecar)
    assert [row['bundle'] for row in saved['tools']]==[str(bundle.resolve())]
    assert {row['bundle'] for row in saved['history']}=={previous['bundle'],str(bundle.resolve())}
