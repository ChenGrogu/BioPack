"""Read-only audit of the completed native feasibility run, not packaging acceptance."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files


def main(output):
    import anndata as ad
    import numpy as np
    import pandas as pd
    folder = ROOT/'artifacts/training-recovery-20261127/pycistopic-low-overhead-05'
    report, protocol = read_json(folder/'report.json'), read_json(folder/'protocol.json')
    require(report['status']=='native_fit_completed_not_packaging_acceptance'
            and report['completed_scientific_fits']==1, 'E_UPSTREAM', 'Complete native fit required')
    require(sha256(folder/'protocol.json')==report['protocol_sha256'], 'E_CHECKSUM', 'Protocol changed')
    verify_files(protocol['files']); verify_files(report['traces'])
    mounts = [s for s in report['command'] if s.startswith('type=bind,source=') and s.endswith(',target=/inputs,readonly')]
    require(len(mounts)==1, 'E_PATH', 'Unique frozen input mount required')
    inputs = Path(mounts[0][len('type=bind,source='):-len(',target=/inputs,readonly')])
    request_path=inputs/'atac_request.json'; request=read_json(request_path)
    receipt=read_json(folder/'output/receipt.json')
    require(receipt['status']=='passed' and sha256(request_path)==receipt['request_sha256']==protocol['request_sha256'],
            'E_CHECKSUM', 'Native input request binding differs')
    input_path=inputs/Path(request['inputs']['matrix']['path']).name
    reference_path=folder/'output/reference.tsv'; parameter_path=folder/'output/native-parameters.tsv'
    require(sha256(input_path)==protocol['input_sha256']==request['inputs']['matrix']['sha256'], 'E_CHECKSUM', 'Full input changed')
    require(sha256(reference_path)==receipt['reference_sha256'] and
            sha256(folder/'code/pycistopic_original.py')==receipt['script_sha256'], 'E_CHECKSUM', 'Native output or script changed')
    a=ad.read_h5ad(input_path, backed='r')
    try:
        table=pd.read_csv(reference_path, sep='\t', index_col=0)
        require(table.index.is_unique and table.index.equals(a.obs_names), 'E_ID', 'Native cell order differs')
        require(table.shape==(a.n_obs,request['parameters']['n_components']) and
                (a.n_obs,a.n_vars)==(receipt['cells'],receipt['regions']), 'E_SHAPE', 'Native dimensions differ')
    finally:
        a.file.close()
    values=table.to_numpy(); require(np.isfinite(values).all() and (values>=0).all(), 'E_OUTPUT', 'Invalid native topic probability')
    np.testing.assert_allclose(values.sum(axis=1),1,rtol=1e-6,atol=1e-8)
    parameters=pd.read_csv(parameter_path,sep='\t',index_col=0,dtype=str)['Parameter'].to_dict()
    require(int(parameters['n_iter'])==protocol['n_iter']==150 and
            int(parameters['n_topics'])==request['parameters']['n_components'] and
            int(parameters['random_state'])==request['execution']['seed'], 'E_PARAMETER', 'Native settings differ')
    workers=list((folder/'output').glob('worker-*.jsonl')); require(len(workers)==1,'E_TRACE','One original model required')
    events=[json.loads(line) for line in workers[0].read_text().splitlines()]
    completed=[e['invocation'] for e in events if e['event']=='return' and e['function']=='_sample_topics']
    require(completed==list(range(150)) and any(e['event']=='worker_finished' for e in events), 'E_TRACE', 'Sampling or worker completion is incomplete')
    dest=Path(output).resolve(); require(not dest.exists(),'E_OUTPUT_EXISTS','Preserve previous audit')
    paths=[Path(__file__),folder/'report.json',folder/'protocol.json',folder/'output/receipt.json',request_path,
           input_path,reference_path,parameter_path,workers[0]]
    write_json(dest,dict(status='passed_native_output_audit',new_scientific_fits=0,packaging_acceptance=False,
        files={str(p):sha256(p) for p in paths},cells=len(table),topics=table.shape[1],regions=receipt['regions'],
        cell_ids_and_order='exact',completed_sampling_iterations=len(completed),native_parameters=parameters,
        minimum_topic_probability=float(values.min()),maximum_topic_probability=float(values.max()),
        maximum_probability_sum_error=float(np.abs(values.sum(axis=1)-1).max()),
        native_model_pickle_loaded=False,second_input='not_run_under_new_budget',
        limitation='One complete observed native call on full input; no generated adapter, runtime substitution or biological accuracy claim.'))
    print(dest)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);main(parser.parse_args().output)
