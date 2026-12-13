import hashlib,json
import pytest
from biopack.market.conda import recipe


def source():
    return {'package':'rsem','selected_version':'1.3.3','conda_distribution':{'attrs':{'build':'h123_1'},'md5':'abc'},
        'native_probes':[{'argv':['rsem-calculate-expression','--version'],'version_in_output':True,'diagnostic_version':'1.3.1'}]}


def test_different_diagnostic_does_not_change_pinned_package_version(tmp_path):
    src=source()
    with pytest.raises(ValueError,match='upstream evidence'):recipe({'source':src},'base')
    evidence=tmp_path/'upstream.pl';evidence.write_text('my $version = "RSEM v1.3.1";')
    src['native_probes'][0]['version_evidence']={'path':str(evidence),'sha256':hashlib.sha256(evidence.read_bytes()).hexdigest(),
        'explanation':'The pinned upstream release retains an older diagnostic string.'}
    result=recipe({'source':src},'base');config=json.loads(result['source.json'])
    assert config['version']=='1.3.3' and config['probes'][0]['diagnostic_version']=='1.3.1'
    assert 'rsem=1.3.3=h123_1' in result['Dockerfile']
    evidence.write_text('changed')
    with pytest.raises(ValueError,match='evidence changed'):recipe({'source':src},'base')
