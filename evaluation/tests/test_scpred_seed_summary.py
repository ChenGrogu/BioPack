"""Missing native probabilities must not become invented seed agreement."""
import pandas as pd
import pytest
from evaluation.summarize_recovered_scpred_seeds import pairwise_observation


def table(scores):
    return pd.DataFrame(dict(object_id=['a','b','c'], label=['A','','B'],
        assignment_status=['assigned','unassigned','assigned'], score=scores,
        score_kind=['scpred_class_probability' if v else 'not_available' for v in scores]))


def test_partial_missing_scores_keep_separate_denominator():
    result=pairwise_observation(table(['0.8','','0.9']),table(['0.7','0.3','']))
    assert result['query_count']==result['identical_label_and_assignment_count']==3
    assert result['jointly_available_score_count']==1
    assert result['left_missing_score_count']==result['right_missing_score_count']==1
    assert result['maximum_absolute_native_score_difference']==pytest.approx(.1)


def test_no_jointly_available_score_does_not_claim_zero_difference():
    result=pairwise_observation(table(['','','']),table(['','','']))
    assert result['jointly_available_score_count']==0
    assert result['maximum_absolute_native_score_difference'] is None


def test_reordered_cells_are_rejected_before_comparison():
    a=table(['.8','.2','.9']); b=a.iloc[::-1].reset_index(drop=True)
    with pytest.raises(Exception,match='identity/order differs'):
        pairwise_observation(a,b)
