from biopack.market.families import select


def bases():
    return {'3.11':'plain-py311','allow_verified_python_family_fallback':True,'families':[
        {'python':'3.11','image':'numpy-py311','requires_any':['numpy'],'pins':{'numpy':'1.26.4'}},
        {'python':'3.11','python_full_version':'3.11.14','image':'torch251-py311',
         'requires_any':['torch'],'pins':{'torch':'2.5.1+cpu','numpy':'1.26.4'},'dependency_evidence':'measured-modern.json'},
        {'python':'3.8','python_full_version':'3.8.20','image':'torch160-py38',
         'requires_any':['torch'],'pins':{'torch':'1.6.0','numpy':'1.19.5'},'dependency_evidence':'measured-legacy.json'}]}


def test_original_framework_pin_can_use_measured_older_python():
    src={'requires_python':'>=3.7','requirements':['torch==1.6.0','numpy>=1.16']}
    assert select(src,'3.11',bases())=='torch160-py38'


def test_explicit_python_limit_rejects_legacy_framework_candidate():
    src={'requires_python':'>=3.9','requirements':['torch==1.6.0']}
    assert select(src,'3.11',bases())=='plain-py311'


def test_missing_measured_interpreter_or_evidence_cannot_enable_cross_generation():
    src={'requirements':['torch==1.6.0']}
    for key in ['dependency_evidence','python_full_version']:
        b=bases();b['families'][-1].pop(key)
        assert select(src,'3.11',b)=='plain-py311'


def test_python_conditional_pins_are_evaluated_in_each_candidate():
    src={'requires_python':'>=3.7','requirements':[
        'torch==1.6.0; python_version < "3.9"','torch==2.5.1; python_version >= "3.9"']}
    assert select(src,'3.11',bases())=='torch251-py311'


def test_full_python_version_constraint_and_marker_are_respected():
    b=bases();b['families'][-1]['python_full_version']='3.8.10'
    assert select({'requires_python':'>=3.8.12','requirements':['torch==1.6.0']},'3.11',b)=='plain-py311'
    src={'requirements':['torch==1.6.0; python_full_version >= "3.8.11"',
        'torch==0.4.0; python_full_version < "3.8.11"']}
    assert select(src,'3.11',b)=='plain-py311'


def test_dependency_conflict_and_gpu_local_version_not_ignored():
    assert select({'requirements':['torch==1.6.0','numpy>=1.20']},'3.11',bases())=='numpy-py311'
    assert select({'requirements':['torch==2.5.1+cu121']},'3.11',bases())=='plain-py311'


def test_legacy_configuration_keeps_existing_series_selection():
    b=bases();b.pop('allow_verified_python_family_fallback')
    assert select({'requirements':['torch==1.6.0']},'3.11',b)=='plain-py311'


def test_malformed_python_constraint_does_not_claim_shared_compatibility():
    assert select({'requires_python':'Python 3','requirements':['torch==1.6.0']},'3.11',bases())=='plain-py311'
