import pytest
from biopack.market.conda import select_site_distribution


def metadata(url):
    return {'home':url,'files':[{'version':'2.0','labels':['main'],'basename':'linux-64/example-2.0-0.conda',
        'attrs':{'subdir':'linux-64','build':'h123_0','build_number':0},'sha256':'a'*64}]}


def test_official_site_exact_path_and_platform():
    data=metadata('http://lab.example/tools/method/')
    assert select_site_distribution(data,'https://lab.example/tools/method','2.0')['version']=='2.0'
    with pytest.raises(ValueError,match='Exact selected version'):
        select_site_distribution(data,'https://lab.example/tools/method','1.0')


@pytest.mark.parametrize('url',[
    'https://lab.example/tools/other','https://lab.example','https://lab.example.attacker.test/tools/method',
    'https://attacker@lab.example/tools/method','https://lab.example/tools/method?next=other',
    'https://github.com','https://pypi.org',
])
def test_site_lookup_rejects_ambiguous_or_different_identity(url):
    with pytest.raises(ValueError,match='website identity'):
        select_site_distribution(metadata('https://lab.example/tools/method'),url,'2.0')


def test_registry_root_is_not_a_software_identity():
    with pytest.raises(ValueError):select_site_distribution(metadata('https://github.com'),'https://github.com','2.0')
