import copy
import json
from biopack.packaging.execution_context import available_environment, measured_base, semantics
from biopack.packaging.native_python import public_context


def inventory():
    return dict(status='passed',image_id='sha256:'+'a'*64,python='3.11.19',python_executable='/usr/bin/python',
        python_packages={'numpy':'1.26.4','anndata':'0.10.8'},r_packages={'limma':'3.62.2'},
        platform={'os':'linux','architecture':'amd64'},coverage={'python':'complete_metadata'},scope='metadata only')


def test_context_uses_measured_versions_not_historical_bridge_or_secrets():
    inv=inventory();inv['api_key']='not-public';before=copy.deepcopy(inv)
    context=public_context('public goal',{'os':'linux','token':'not-public'},base_inventory=inv)
    assert inv==before and 'api_key' not in context['base_environment'] and 'token' not in context['target']
    env=available_environment({'packaging_context':context})
    assert env['status']=='measured' and env['python']=='3.11.19'
    assert env['pip']==['anndata==0.10.8','numpy==1.26.4']
    context['base_environment']['python_packages']['numpy']='changed'
    assert inv['python_packages']['numpy']=='1.26.4'


def test_unmeasured_classification_does_not_claim_installed_packages():
    env=available_environment({})
    assert env['status']=='not_measured' and env['python'] is None and env['pip']==[]


def test_probe_resolves_tag_to_actual_immutable_image(monkeypatch):
    from biopack import process
    from biopack.packaging import environments
    seen=[]
    monkeypatch.setattr(process,'check_output',lambda argv,**kw:json.dumps([{'Id':inventory()['image_id']}]))
    monkeypatch.setattr(environments,'probe',lambda image:seen.append(image) or inventory())
    assert measured_base('local-tag')['image_id']==inventory()['image_id']
    assert seen==[inventory()['image_id']]


def test_resource_caps_and_numeric_representation_are_distinct_public_semantics():
    policy=semantics()
    assert 'execution.cpus' in policy['resource_caps']
    assert 'one-worker method remains valid with execution.cpus=4' in policy['algorithm_settings']
    assert 'never round estimated counts' in policy['representation']
