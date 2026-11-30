import pytest
from evaluation.formal_bulk_atac_delivery import validate_stages


def evidence():
    protocol = {'samples': ['a', 'b', 'c', 'd'], 'views': ['nuclear', 'autosomes']}
    stages = ['build_complete_input_guard', 'oci_and_native_sif', 'assemble_complete_views']
    stages += ['count_' + s + '_' + r for s in protocol['samples'] for r in ('docker', 'singularity')]
    stages += ['native_count_c', 'native_count_d']
    stages += [v + '_' + m + '_' + r for v in protocol['views'] for m in ('pydeseq2', 'edger')
               for r in ('docker', 'singularity', 'native')]
    return dict(status='passed', original_count_references_reused=[dict(sample='a'), dict(sample='b')],
                runs=[dict(stage=s, status='passed') for s in stages]), protocol


@pytest.mark.parametrize('corruption', ['missing', 'duplicate', 'failed', 'unreused', 'running'])
def test_no_premature_delivery_claim(corruption):
    report, protocol = evidence()
    validate_stages(report, protocol)
    if corruption == 'missing': report['runs'].pop()
    elif corruption == 'duplicate': report['runs'][-1] = report['runs'][0].copy()
    elif corruption == 'failed': report['runs'][-1]['status'] = 'failed'
    elif corruption == 'unreused': report['original_count_references_reused'].pop()
    else: report['status'] = 'running'
    with pytest.raises(Exception):
        validate_stages(report, protocol)
