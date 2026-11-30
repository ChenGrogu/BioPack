from evaluation.formal_classification import provisional_score


def test_empty_prediction_is_not_a_correct_scope_rejection():
    case={'category':'out_of_scope','expected_contracts':[]}
    assert provisional_score(case,{'capabilities':[]})['status']=='provisional_fail'
    assert provisional_score(case,{'capabilities':[{'status':'out_of_scope'}]})['status']=='provisional_pass'


def test_match_requires_exact_profile_and_real_evidence():
    case={'category':'compatible','expected_contracts':['t/p@2.0.0']}
    for c in [{'contract_id':'t/p@1.0.0','status':'matched','evidence':[{}]},
              {'contract_id':'t/p@2.0.0','status':'matched','evidence':[]}]:
        assert provisional_score(case,{'capabilities':[c]})['status']=='provisional_fail'
    assert provisional_score(case,{'capabilities':[{'contract_id':'t/p@2.0.0','status':'matched','evidence':[{'file':'real.py'}]}]})['status']=='provisional_pass'


def test_asset_and_ambiguity_cases_need_independent_review():
    for category in ['under_specified','resource_unavailable']:
        case={'category':category,'expected_contracts':[],'review_criteria':['review prerequisites']}
        assert provisional_score(case,{'capabilities':[{'status':'missing_assets'}]})['status']=='pending_independent_review'
