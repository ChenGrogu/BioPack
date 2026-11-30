from copy import deepcopy

from evaluation.formal_heldout_summary import summarize


def complete_records():
    state=dict(case='method',arm='full',status='delivered_pending_external_judge',
               lock_sha256='a'*64,human_interventions=[],model_observed=dict(calls=2,input_tokens=120,output_tokens=40,usage_missing_calls=[]),
               attempts=[dict(build=dict(returncode=0),tests=[dict(status='passed')]*2)],winning_attempt=0,
               sif_tests=[dict(status='passed')]*2,artifacts=dict(docker_archive=dict(status='passed'),sif=dict(status='passed')))
    judge=dict(case='method',arm='full',status='passed',lock_sha256='a'*64,
               human_interventions=[],fidelity='passed',budget_compliant=True,planned=4,runs=[dict(status='passed')]*4,
               software_versions=[dict(status='passed')])
    supervisor=dict(lock_sha256='a'*64,status='worker_finished',returncode=0)
    return state,judge,supervisor


def test_delivery_without_external_fidelity_is_not_a_pass():
    state,_,supervisor=complete_records()
    row=summarize('method','full',dict(status='passed'),state,{},supervisor)
    assert not row['complete_automatic_delivery']
    assert row['external_passes'] is None


def test_missing_measurements_are_not_zero():
    row=summarize('method','full',dict(status='blocked_prerequisite'))
    assert row['calls'] is None and row['code_generation_attempts'] is None
    assert row['monetary_cost'] is None and not row['complete_automatic_delivery']


def test_bound_four_checks_pass_without_intervention():
    row=summarize('method','full',dict(status='passed'),*complete_records())
    assert row['complete_automatic_delivery'] and row['external_passes']==4
    assert row['build_successes']==1


def test_wrong_lock_and_assisted_result_are_rejected():
    state,judge,supervisor=complete_records()
    changed=deepcopy(judge);changed['lock_sha256']='b'*64
    assert not summarize('method','full',dict(status='passed'),state,changed,supervisor)['complete_automatic_delivery']
    state['human_interventions']=['manual adapter edit']
    assert not summarize('method','full',dict(status='passed'),state,judge,supervisor)['complete_automatic_delivery']


def test_timeout_and_cross_case_evidence_cannot_pass():
    state,judge,supervisor=complete_records()
    supervisor['status']='timed_out'
    assert not summarize('method','full',dict(status='passed'),state,judge,supervisor)['complete_automatic_delivery']
    supervisor['status']='worker_finished';judge['case']='different'
    assert not summarize('method','full',dict(status='passed'),state,judge,supervisor)['complete_automatic_delivery']


def test_archive_status_without_sif_execution_cannot_pass():
    state,judge,supervisor=complete_records();state['sif_tests']=[]
    assert not summarize('method','full',dict(status='passed'),state,judge,supervisor)['complete_automatic_delivery']


def test_missing_usage_or_image_receipt_cannot_pass():
    state,judge,supervisor=complete_records();state['model_observed']['usage_missing_calls']=[1]
    assert not summarize('method','full',dict(status='passed'),state,judge,supervisor)['complete_automatic_delivery']
    state['model_observed']['usage_missing_calls']=[];state['artifacts']['sif']['status']='not_run'
    assert not summarize('method','full',dict(status='passed'),state,judge,supervisor)['complete_automatic_delivery']
