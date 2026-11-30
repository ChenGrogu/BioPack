"""Regression for a real zero-exit, truncated native-counting failure."""
import importlib.util
from pathlib import Path
import pytest
from biopack.common import BioPackError

spec=importlib.util.spec_from_file_location('complete_counter',Path(__file__).resolve().parents[2]/'adapters/featurecounts_complete/adapter.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def flagstat():
    # Counts from the complete ENCFF534DCE producer audit; no analysis is run here.
    return {'QC-passed reads':dict(total=228475404,primary=228475404,mapped=228475404,
        **{'paired in sequencing':228475404,'read1':114237702,'read2':114237702,'properly paired':228475404,
           'secondary':0,'supplementary':0,'duplicates':0,'singletons':0,'with mate mapped to a different chr':0}),
        'QC-failed reads':{'total':0}}


def test_observed_partial_count_is_rejected_even_when_native_exit_was_zero():
    with pytest.raises(BioPackError,match='71552998') as error:
        module.verify_complete_counts(flagstat(),{'Assigned':32051480,'Unassigned_NoFeatures':39501518})
    assert error.value.code=='E_INCOMPLETE_READ'


def test_complete_pair_accounting_is_not_sum_of_region_overlaps():
    result=module.verify_complete_counts(flagstat(),{'Assigned':52012635,'Unassigned_NoFeatures':62225067})
    assert result['expected_pairs']==result['observed_pairs']==114237702


def test_contradictory_full_flags_are_rejected_without_filtering():
    doc=flagstat();doc['QC-passed reads']['secondary']=1
    with pytest.raises(BioPackError) as error:module.verify_complete_counts(doc,{'Assigned':114237702})
    assert error.value.code=='E_ALIGNMENT_AUDIT'


@pytest.mark.parametrize('assignments',[{}, {'Assigned':-1},{'Assigned':114237702.0}])
def test_missing_or_invalid_assignment_totals_are_rejected(assignments):
    with pytest.raises(BioPackError):module.verify_complete_counts(flagstat(),assignments)
