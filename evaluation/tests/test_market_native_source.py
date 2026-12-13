import hashlib,json
import pytest
from biopack.market.native_source import recipe,usage_command


def source(tmp_path):
    p=tmp_path/'code.tar.gz';p.write_bytes(b'reviewed archive')
    return {'source':{'package':'native-method','selected_version':'1.0','commit':'a'*40,
        'code_archive':str(p),'code_archive_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
        'code_manifest':{'files':[{'path':'src/a.cpp','sha256':'b'*64}]},'script_evidence':{'path':'review.json'},
        'requirements':['numpy<2'],'native_build':{'commands':[['make','-j2']],
            'system_packages':['libfftw3-dev'],'probes':[{'argv':['bin/method','--help'],'exit_codes':[0],'contains':'usage'}]}}}


def test_native_source_build_is_container_only(tmp_path):
    files=recipe(source(tmp_path),'biopack/base:fixed')
    assert 'RUN python build.py' in files['Dockerfile']
    assert 'USER 65532:65532' in files['Dockerfile']
    assert 'WORKDIR /work\n' in files['Dockerfile']
    assert 'PYTHONPATH=/opt/biopack-method' in files['Dockerfile']
    assert 'PYTHONNOUSERSITE=1' in files['Dockerfile']
    assert json.loads(files['source.json'])['build_commands']==[['make','-j2']]
    assert 'Original source changed' in files['probe.py']
    assert "timeout=p.get('timeout_seconds')" in files['probe.py']


@pytest.mark.parametrize('limit',[0,-1,True,1.5,'60'])
def test_native_probe_rejects_invalid_explicit_timeout(tmp_path,limit):
    item=source(tmp_path);item['source']['native_build']['probes'][0]['timeout_seconds']=limit
    with pytest.raises(ValueError,match='probe timeout'):recipe(item,'biopack/base:fixed')


def test_native_probe_preserves_requested_execution_limit(tmp_path):
    item=source(tmp_path);item['source']['native_build']['probes'][0]['timeout_seconds']=120
    files=recipe(item,'biopack/base:fixed')
    assert json.loads(files['source.json'])['probes'][0]['timeout_seconds']==120


@pytest.mark.parametrize('change',[
    lambda s:s.update(script_evidence=None),
    lambda s:s.update(code_archive_sha256='0'*64),
    lambda s:s['native_build'].update(commands=[['make\nmalicious']]),
    lambda s:s['native_build'].update(system_packages=['libx;curl']),
    lambda s:s['native_build'].update(probes=[{'argv':['x'],'exit_codes':[0],'contains':''}]),
])
def test_native_build_rejects_missing_evidence_and_invalid_recipe(tmp_path,change):
    item=source(tmp_path);change(item['source'])
    with pytest.raises(ValueError):recipe(item,'biopack/base:fixed')


def test_native_usage_absolute_paths_and_quoting():
    import shlex
    s={'native_usage_argv':['bash','/opt/biopack-method/build/GSEA-dist/gsea-cli.sh','an argument with spaces']}
    assert shlex.split(usage_command(s))==s['native_usage_argv']
    assert usage_command({'native_build':{'probes':[{'argv':['java','-jar','dist/tool.jar']}]}})=='java -jar /opt/biopack-method/dist/tool.jar'
    assert usage_command({'native_build':{'probes':[{'argv':['bin/method','--help']}]}}).startswith('/opt/biopack-method/bin/method ')


@pytest.mark.parametrize('argv',[['bash','script\nother'],['java','-jar'],[1]])
def test_native_usage_rejects_malformed_arguments(argv):
    with pytest.raises(ValueError):usage_command({'native_usage_argv':argv})


def test_pinned_build_inputs_are_read_only_and_exclude_host_paths(tmp_path):
    item=source(tmp_path);archive=tmp_path/'dependency.tar.gz';archive.write_bytes(b'pinned dependency')
    checksum=hashlib.sha256(archive.read_bytes()).hexdigest()
    item['source']['native_build']['build_inputs']=[{'name':archive.name,'path':str(archive),
        'sha256':checksum,'source_url':'https://example.org/pinned-source.tar.gz'}]
    files=recipe(item,'biopack/base:fixed')
    assert files['build-input-dependency.tar.gz']==archive
    assert '--mount=type=bind,source=build-input-dependency.tar.gz,target=/opt/biopack-build-inputs/dependency.tar.gz' in files['Dockerfile']
    assert str(tmp_path) not in files['source.json']
    assert 'Pinned build input changed' in files['build.py']
    archive.write_bytes(b'changed dependency')
    with pytest.raises(ValueError,match='Pinned build input changed'):recipe(item,'biopack/base:fixed')


@pytest.mark.parametrize('name',['../escape','a,b','x\nRUN other'])
def test_build_input_names_cannot_change_mount_arguments(tmp_path,name):
    item=source(tmp_path)
    item['source']['native_build']['build_inputs']=[{'name':name,'path':'unused','sha256':'a'*64,'source_url':'public'}]
    with pytest.raises(ValueError,match='build input name'):recipe(item,'biopack/base:fixed')
