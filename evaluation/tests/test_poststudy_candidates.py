import importlib.util
import json
from pathlib import Path
import pytest


def module(name):
    import importlib
    return importlib.import_module({'execution': 'biopack.execution', 'runtime_evidence': 'biopack.runtime_evidence', 'feedback': 'biopack.packaging.feedback', 'r_versions': 'biopack.packaging.r_versions', 'environments': 'biopack.packaging.environments', 'source_identity': 'biopack.method_docs', 'method_library': 'biopack.web.method_library'}[name])


versions, feedback, evidence = (module(name) for name in ('r_versions', 'feedback', 'runtime_evidence'))


@pytest.mark.parametrize('a,b,equal', [
    ('1.6-5', '1.6.5', True), ('4.3.0.1', '4.3.0', False),
    ('1.0.0', '1.0', True), ('01.02-3', '1.2.3', True),
    ('1.6-5', '1.6-4', False), ('1..2', '1..2', False),
    ('v1.2', '1.2', False), ('1.2rc1', '1.2', False), ('1', '1.0', False),
])
def test_numeric_r_versions(a, b, equal):
    assert versions.r_versions_equal(a, b) is equal


def test_feedback_is_metadata_only(tmp_path):
    p = tmp_path / 'request.json'
    p.write_text(json.dumps({'contract_id': 'annotation/reference@1.0.0', 'inputs': {
        'query': {'path': 'does-not-exist.h5ad', 'normalization': 'library_size_10000_natural_log1p_after_unique_gene_symbol_mapping',
                  'scale': 'log1p_normalized', 'api_key': 'secret', 'sample_id': 'private-person',
                  'labels': ['hidden-truth'], 'species': {'nested_secret': 'do-not-send'}}}}))
    result = feedback.input_descriptors([p])
    encoded = json.dumps(result)
    assert 'library_size_10000_natural_log1p_after_unique_gene_symbol_mapping' in encoded
    assert all(s not in encoded for s in ('does-not-exist', 'private-person', 'hidden-truth', 'secret', 'do-not-send'))
    assert result['requests'][0]['omitted_values']


def test_failure_preserves_exact_reports(tmp_path):
    raw = b'{"status": "failed", "errors": [{"code":"E_NATIVE", "message":"native exit 9"}]}\n'
    (tmp_path / 'result.json').write_bytes(raw)
    (tmp_path / 'provenance.json').write_bytes(b'{broken json')
    saved, parsed = evidence.preserve_reports(tmp_path)
    evidence.atomic_json(tmp_path / 'result.json', {'status': 'failed', 'runtime_process_returncode': 1})
    assert (tmp_path / saved['result.json']['path']).read_bytes() == raw
    assert parsed['result.json']['errors'][0]['code'] == 'E_NATIVE'
    assert (tmp_path / saved['provenance.json']['path']).read_bytes() == b'{broken json'
    assert saved['provenance.json']['metadata_parse'] == 'invalid_json_raw_preserved'


def test_missing_reports_do_not_imply_native_execution(tmp_path):
    saved, parsed = evidence.preserve_reports(tmp_path)
    assert saved['result.json']['status'] == saved['provenance.json']['status'] == 'absent'
    assert parsed == {}


def test_no_success_promotion_from_preserved_report(tmp_path):
    (tmp_path / 'result.json').write_text('{"status":"passed"}')
    saved, parsed = evidence.preserve_reports(tmp_path)
    evidence.atomic_json(tmp_path / 'result.json', {'status': 'failed', 'errors': [{'code': 'E_OUTPUT'}], 'outputs': {}, 'inner_reports': saved})
    assert parsed['result.json']['status'] == 'passed'
    assert json.loads((tmp_path / 'result.json').read_text())['status'] == 'failed'


def test_runtime_log_bytes_and_return_code_are_distinct(tmp_path):
    output = tmp_path / 'outputs'; output.mkdir()
    log = tmp_path / 'runtime.log'; raw = b'wrapper exit 17\x00\xff\n'; log.write_bytes(raw)
    (output / 'result.json').write_text('{"status":"failed", "errors":[{"message":"native status unavailable"}]}')
    saved, _ = evidence.preserve_reports(output, log)
    assert (output / saved['runtime.log']['path']).read_bytes() == raw
    assert saved['runtime.log']['sha256'] == evidence.digest(log)


@pytest.mark.parametrize('raw', ['[]', '{broken', 'null'])
def test_malformed_report_is_rejected_but_preservable(tmp_path, raw):
    (tmp_path / 'result.json').write_text(raw)
    with pytest.raises(Exception): evidence.read_report(tmp_path, 'result.json')
    saved, _ = evidence.preserve_reports(tmp_path)
    assert (tmp_path / saved['result.json']['path']).read_text() == raw


def test_symlink_report_is_not_read_or_written_through(tmp_path):
    outside = tmp_path / 'outside.json'; outside.write_text('{"private":"untouched"}')
    output = tmp_path / 'outputs'; output.mkdir()
    link = output / 'result.json'
    try: link.symlink_to(outside)
    except OSError: pytest.skip('Operator environment cannot create symlinks')
    with pytest.raises(Exception): evidence.read_report(output, 'result.json')
    saved, parsed = evidence.preserve_reports(output)
    assert saved['result.json']['status'] == 'untrusted_path_not_read' and not parsed
    evidence.atomic_json(link, {'status': 'failed'})
    assert outside.read_text() == '{"private":"untouched"}'
    assert not link.is_symlink()


@pytest.mark.parametrize('a,b', [
    ('https://bioconductor.org/packages/edgeR/', 'https://bioconductor.posit.co/packages/3.20/bioc/src/contrib/edgeR_4.4.2.tar.gz'),
    ('https://cran.r-project.org/src/contrib/Archive/Signac/Signac_1.14.0.tar.gz','https://cran.r-project.org/?package=Signac'),
    ('https://pypi.org/project/snapatac2/2.8.0/','https://pypi.org/project/snapatac2/'),
])
def test_official_package_identity_ignores_version_not_package(a,b):
    identity = module('source_identity').source_identity
    assert identity({'url':a}) == identity({'snapshots':[{'original':b}]})
    assert identity({'url':a}) is not None


def test_source_display_identity_does_not_merge_unrelated_origins():
    identity = module('source_identity').source_identity
    assert identity({'url':'https://untrusted.example/packages/edgeR/'}) is None
    assert identity({'snapshots':[{'original':'https://bioconductor.org/packages/edgeR/'},
                                  {'original':'https://bioconductor.org/packages/limma/'}]}) is None
    assert identity({'url':'https://github.com/OWNER/Repo.git'}) == 'https://github.com/owner/repo'
    assert identity({'url':'https://bioconductor.org.evil.example/packages/edgeR/'}) is None
