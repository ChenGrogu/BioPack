"""Evidence gates only; these fixtures never claim a scientific container run."""
import pytest
from biopack.common import read_json, write_json, sha256, BioPackError
from evaluation.recovered_arena_increment import accepted_trial


def fixture(root):
    root.mkdir(); attempt = root / 'attempt'; attempt.mkdir()
    requests = []
    for i in range(2):
        path = root / f'request-{i}.json'; write_json(path, {'id': i}); requests.append(str(path))
    lock = root / 'lock.json'
    write_json(lock, dict(cases=[dict(id='method', contract_id='task/profile@1.0.0', requests=requests)], singularity_helper='immutable'))
    tool = attempt / 'tool.json'; write_json(tool, dict(contract_id='task/profile@1.0.0', image='pinned'))
    state = attempt / 'state.json'; write_json(state, dict(tool=str(tool), image_id='pinned', human_interventions=[]))
    rows = []
    for runtime in ('docker', 'singularity-helper'):
        for i, request in enumerate(requests):
            output = attempt / f'{runtime}-{i}'; output.mkdir()
            core = output / 'core.tsv'; core.write_text('test fixture only\n', encoding='utf8')
            write_json(output / 'result.json', dict(status='passed', outputs={'core':dict(path=core.name, sha256=sha256(core))}))
            rows.append(dict(runtime=runtime, request=request, request_sha256=sha256(request), status='passed', output=str(output)))
    judge = root / 'judge.json'
    write_json(judge, dict(status='passed', fidelity='passed', budget_compliant=True, attempt_state_sha256=sha256(state), runs=rows))
    write_json(root / 'report.json', dict(status='completed_development_replays', heldout=False, lock_sha256=sha256(lock),
        attempts=[dict(case='method',status='passed',external_judge=str(judge),external_judge_sha256=sha256(judge),output=str(attempt))]))
    return root


def replace_judge(root, change):
    path = root / 'judge.json'; doc = read_json(path); change(doc); write_json(path, doc)
    report = read_json(root / 'report.json'); report['attempts'][0]['external_judge_sha256'] = sha256(path)
    write_json(root / 'report.json', report)


def test_accepts_complete_evidence_and_retains_reused_files(tmp_path):
    root = fixture(tmp_path / 'replay'); result = accepted_trial(root, 'method')
    assert len(result['output_files']) == 8


def test_rejects_failed_fidelity_even_if_summary_says_passed(tmp_path):
    root = fixture(tmp_path / 'replay'); replace_judge(root, lambda j: j.update(fidelity='failed'))
    with pytest.raises(BioPackError, match='External fidelity'): accepted_trial(root, 'method')


def test_rejects_duplicate_request_instead_of_two_real_inputs(tmp_path):
    root = fixture(tmp_path / 'replay')
    def change(j): j['runs'][1]['request_sha256'] = j['runs'][0]['request_sha256']
    replace_judge(root, change)
    with pytest.raises(BioPackError) as error: accepted_trial(root, 'method')
    assert error.value.code == 'E_REQUEST'


def test_rejects_modified_scientific_output(tmp_path):
    root = fixture(tmp_path / 'replay'); (root / 'attempt/docker-0/core.tsv').write_text('changed')
    with pytest.raises(BioPackError) as error: accepted_trial(root, 'method')
    assert error.value.code == 'E_CHECKSUM'


def test_rejects_adapter_changes_after_external_judgment(tmp_path):
    root = fixture(tmp_path / 'replay'); path = root / 'attempt/state.json'; state = read_json(path)
    state['image_id'] = 'other'; write_json(path, state)
    with pytest.raises(BioPackError) as error: accepted_trial(root, 'method')
    assert error.value.code == 'E_FROZEN'
