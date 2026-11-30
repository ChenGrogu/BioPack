import copy
import pytest
from biopack import catalog_examples as ce
from biopack.common import contract, BioPackError

CID='cell_annotation/reference_transfer@2.0.0'


def test_installed_examples_have_content_and_exact_outcomes():
    result=ce.verify()
    assert result['status']=='passed'
    assert result['total']==18 and result['profiles_checked']==3
    assert result['scientific_fits']==result['container_analyses']==0
    assert any(r['phase']=='output' and r['expected']=='rejected' for r in result['checks'])


@pytest.mark.parametrize('name',['../outside','C:/private/key','\\\\host\\share\\key'])
def test_example_cannot_read_outside_package(tmp_path,name):
    with pytest.raises(BioPackError):ce.contained(tmp_path,name)


def test_changed_example_manifest_fails_closed():
    entry=copy.deepcopy(contract(CID)['examples'][0]);entry['sha256']='0'*64
    with pytest.raises(BioPackError,match='manifest changed'):ce.validate_example(entry,CID)


def test_example_cannot_change_interface():
    with pytest.raises(BioPackError,match='interface differs'):
        ce.validate_example(contract(CID)['examples'][0],'unrelated/task@1.0.0')


def test_output_rejection_must_reach_output_phase(monkeypatch):
    entry=next(e for e in contract(CID)['examples'] if e['path'].endswith('invalid_output.case.json'))
    def reject(*args):raise BioPackError('E_OUTPUT','input failure with same code must not count')
    monkeypatch.setattr(ce,'validate_inputs',reject)
    result=ce.validate_example(entry,CID)
    assert result['observed']=='rejected' and result['code']=='E_OUTPUT' and not result['correct']


def test_profile_without_examples_reports_blocked():
    # Select an existing unimplemented family; do not fabricate a registration.
    from biopack.common import catalog
    spec=next(s for s in catalog() if not s.get('examples'))
    result=ce.verify(spec['contract_id'])
    assert result['status']=='blocked' and result['total']==0
