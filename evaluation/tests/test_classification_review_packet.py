import json
import pytest
from biopack.common import write_json, sha256, BioPackError
from evaluation.classification_review_packet import prepare, safe_relative


def test_review_packet_omits_labels_predictions_and_controller_state(tmp_path):
    src = tmp_path / 'upstream'; src.mkdir(); (src / 'README.md').write_text('Actual source evidence')
    source = tmp_path / 'sources.json'
    write_json(source, {'sources': [{'source_id': 'method', 'source_dir': str(src), 'original': 'https://example.org/official',
        'credential': 'PRIVATE_SENTINEL', 'model_prediction': 'SECRET_PREDICTION',
        'files': [{'path': 'README.md', 'sha256': sha256(src / 'README.md')}]}]})
    lock = tmp_path / 'lock.json'
    write_json(lock, {'files': {str(source): sha256(source)}, 'target': {'device': 'cpu'}, 'cases': [
        {'id': 'expected_missing_assets', 'category': 'HIDDEN_GOLD_LABEL', 'expected_contracts': ['HIDDEN_CONTRACT'],
         'goal': 'Use the requested method', 'source_report': str(source)}]})
    out = tmp_path / 'packet'; result = prepare(lock, out)
    assert result['cases'] == 1
    all_text = '\n'.join(p.read_text(encoding='utf8') for p in out.rglob('*') if p.is_file())
    for secret in ['PRIVATE_SENTINEL', 'SECRET_PREDICTION', 'HIDDEN_GOLD_LABEL', 'HIDDEN_CONTRACT', 'expected_missing_assets', str(src)]:
        assert secret not in all_text
    assert json.loads((out / 'case-01/review.json').read_text())['status'] == 'not_run'
    with pytest.raises(BioPackError): prepare(lock, out)


@pytest.mark.parametrize('path', ['../secret', 'C:/secret', '/etc/passwd', '..\\secret'])
def test_review_packet_rejects_path_escape(path):
    with pytest.raises(BioPackError): safe_relative(path)
