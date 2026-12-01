"""Freeze the selected paper route before any scientific fit; no core edits."""
from pathlib import Path
from datetime import datetime, timezone
import os, sys, json
ROOT=Path(__file__).resolve().parents[1]; CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE)); os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import read_json, write_json, sha256
from biopack.interfaces.registry import validate_config, interface_scope
from biopack.validation import validate_inputs


def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/recent-bulk-protocol-03';out.mkdir(exist_ok=False)
    data=Path('D:/BioPack/gpb-capability-study-20261130/recent-bulk-input-01')
    descriptor=read_json(data/'preparation.json')['descriptor'];descriptor['path']=str(data/'counts.h5ad')
    parameters=dict(block_column='cell_line', condition_column='treatment', reference='Scramble', target='R6-Mo',
                    cpm_threshold=0.05, low_sample_count=6, filter_scope='all_input_samples', filter_rule='exclude_if_low_in_at_least')
    definition=dict(contract_id='differential_expression/blocked_bulk_lrt@1.0.0',name='Blocked bulk count likelihood-ratio comparison',domains=['bulk_rna'],
        goal='Fit a count likelihood-ratio model with an explicit fixed blocking factor. Retain every input feature, mark filtered features untested with null statistics. Effect is target minus reference conditional on observed blocks; do not infer additional donor replication.',
        inputs=[dict(role='matrix',type='bulk_rna_observed_counts')],
        parameters=dict(type='object',properties={
            **{k:dict(type='string',minLength=1) for k in ['block_column','condition_column','reference','target']},
            'cpm_threshold':dict(type='number',minimum=0),'low_sample_count':dict(type='integer',minimum=1),
            'filter_scope':dict(const='all_input_samples'),'filter_rule':dict(const='exclude_if_low_in_at_least')},
            required=list(parameters),additionalProperties=False),
        output=dict(format='tsv',semantic_type='blocked_bulk_lrt_results',filename='differential.tsv',obs='matrix.var',unit='log2_effect_and_likelihood_ratio',identity_column='feature_id',columns={
            'feature_id':dict(type='string',minLength=1),'tested':dict(type='boolean'),
            'log2_fold_change':dict(type=['number','null']),'log_cpm':dict(type=['number','null']),
            'likelihood_ratio':dict(type=['number','null'],minimum=0),'p_value':dict(type=['number','null'],minimum=0,maximum=1),
            'p_adjusted':dict(type=['number','null'],minimum=0,maximum=1)}),
        checks=[dict(kind='obs_columns',roles=['matrix'],keys=['cell_line','treatment','biological_unit','donor_id'])],
        basis=['https://doi.org/10.1038/s41467-025-67725-1','https://git.bioconductor.org/packages/edgeR'],
        limitations=['Draft declarative interface. Full-rank design, within-block replication, tested/null coupling and BH scope are separately frozen evaluation requirements; declarative structure checks alone do not establish these.',
                    'This case uses distinct organoid cultures from two cell lines; not sixteen independent donors.'])
    interfaces=dict(version='1.0.0',mode='custom',contracts=[definition],preferred_contracts=[definition['contract_id']])
    validate_config(interfaces);write_json(out/'interfaces.json',interfaces)
    request=dict(protocol_version='1.0.0',contract_id=definition['contract_id'],inputs={'matrix':descriptor},parameters=parameters,execution=dict(seed=0,cpus=1,memory_mb=4096,timeout_seconds=1800,network=False))
    write_json(out/'request.json',request)
    with interface_scope(interfaces):validate_inputs(request,out)
    from evaluation.gpb_recent_paper_reference import validate_design
    import anndata as ad
    obj=ad.read_h5ad(data/'counts.h5ad');_,design=validate_design(obj.obs,parameters);write_json(out/'design-preflight.json',design)
    environment=ROOT/'artifacts/gpb-capability-execution-20261130/recent-edger-environment-05/report.json'
    assert read_json(environment)['status']=='passed_environment_only'
    paths=[out/'request.json',out/'interfaces.json',out/'design-preflight.json',environment,data/'counts.h5ad',data/'preparation.json',
           ROOT/'evaluation/gpb_recent_paper_reference.py',ROOT/'evaluation/gpb_recent_paper_reference.R',ROOT/'evaluation/gpb_recent_paper_compare.py',Path(__file__)]
    lock=dict(prior_protocol='recent-bulk-protocol-02',change='Add Matrix/jsonlite I/O dependencies after pre-fit failure; scientific input, design, reference and tolerance unchanged',status='frozen_before_fit',created_utc=datetime.now(timezone.utc).isoformat(),paper_doi='10.1038/s41467-025-67725-1',
        image_id=read_json(environment)['image_id'],files=[dict(path=str(p.resolve()),sha256=sha256(p)) for p in paths],
        source_commit='3b722704f90ee983e89449f3ca9eac6cb9cb2561', source_version='edgeR4.0.2',
        analysis_selection='Complete deposited19417-gene/31-culture table for declared low-CPM filter; all16 treated cultures in the Scramble/R6-Mo arms for fixed-line contrast. No arbitrary gene or sample subsampling.',
        reconstruction=['Literal exclusion when CPM<0.05 in at least6 of31 samples; this ambiguous sentence is not silently inverted.',
                        'TMM and ~cell_line+treatment are explicit reconstructed settings because author executable design is unavailable.',
                        'Culture replicates are not paired by replicate number; line is the only observed blocking variable.'],
        not_claimed=['Exact author statistical result reproduction','Whole-paper reproduction','scRNA/pseudobulk route completion','Independent population donor effect'],
        comparison=dict(rtol=1e-6,atol=1e-8,feature_and_tested_mask='exact',nulls='required for every filtered gene',normalization_rtol=1e-7),
        resource_concurrency='Native qualification may overlap MultiVI4CPU and compiler2CPU; one CPU capped, not isolated performance timing',
        developer_intervention='Source recovery, environment dependency repair and prospective analysis-design reconstruction; not unseen automatic packaging')
    write_json(out/'lock.json',lock);print(str(out),flush=True)


if __name__=='__main__':main()
