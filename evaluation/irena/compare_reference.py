"""Compare two predeclared real-data cases with independent upstream R calls."""
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import read_json, write_json, sha256

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = read_json(ROOT / 'evaluation/irena/reference_protocol.json')


def close(a, b):
    np.testing.assert_allclose(a, b, rtol=PROTOCOL['rtol'], atol=PROTOCOL['atol'])


def edge_compare(actual, expected, columns):
    expected = expected.rename(columns=columns).set_index(['tf_id', 'target_id']).sort_index()
    actual = actual.set_index(['tf_id', 'target_id']).sort_index()
    assert actual.index.equals(expected.index), 'Network edge identities differ'
    close(actual.score, expected.score)


def compare(case):
    original = ROOT / f'artifacts/irena-reference-{case:02d}'
    workflow = ROOT / f'artifacts/irena-workflow-docker-{case:02d}'
    report = {'case': case, 'reference_script_sha256': sha256(ROOT / PROTOCOL['reference_script']),
              'protocol_sha256': sha256(ROOT / 'evaluation/irena/reference_protocol.json'), 'checks': []}
    def check(name, fn):
        try:
            fn()
            report['checks'].append({'stage': name, 'status': 'passed'})
        except Exception as exc:
            report['checks'].append({'stage': name, 'status': 'failed', 'error': str(exc)})
    def trajectory():
        a = ad.read_h5ad(workflow / 'trajectory/result/core.h5ad')
        ref = pd.read_csv(original / 'cells.tsv', sep='\t', index_col=0)
        assert set(a.obs_names) == set(ref.index)
        close(a.obs.Pseudotime, ref.loc[a.obs_names, 'Pseudotime'])
        req = read_json(workflow / 'trajectory/request.json')
        raw = ad.read_h5ad(req['inputs']['matrix']['path'])
        assert a.obs_names.equals(raw.obs_names) and a.var_names.equals(raw.var_names)
        assert (sparse.csr_matrix(a.X) - sparse.csr_matrix(raw.X)).nnz == 0
    def modules():
        a = ad.read_h5ad(workflow / 'modules/result/core.h5ad')
        ref = pd.read_csv(original / 'modules.tsv', sep='\t', index_col=0)
        assert set(a.var_names) == set(ref.index)
        ref = ref.loc[a.var_names]
        assert list(a.var.module_id.astype(str)) == list(ref.KmeansGroup.astype(str))
        close(a.X.T, ref.loc[:, a.obs_names].to_numpy())
    def grn():
        edge_compare(pd.read_csv(workflow / 'grn/result/core.tsv', sep='\t'),
                     pd.read_csv(original / 'all_candidate_edges.tsv', sep='\t'),
                     {'regulatoryGene': 'tf_id', 'targetGene': 'target_id', 'weight': 'score'})
    def refinement():
        a = pd.read_csv(workflow / 'refinement/result/core.tsv', sep='\t')
        # The original tutorial filters importance before motifs. The DAG applies
        # the same threshold at the module-analysis node. Compare that shared set.
        edge_compare(a[a.score > 0.0002], pd.read_csv(original / 'refined_edges.tsv', sep='\t'),
                     {'TF': 'tf_id', 'Target': 'target_id', 'Weight': 'score'})
    def module_network():
        a = read_json(workflow / 'module_network/result/core.json')
        ref = pd.read_csv(original / 'TF_module_regulation.tsv', sep='\t', index_col=0)
        stats = pd.read_csv(original / 'Cor_TFs.tsv', sep='\t', index_col=0)
        expected = {}
        for row in ref.itertuples():
            target = row.TargetGroup.removeprefix('Group')
            sign = 1 if row.RegulationType == 'Positive' else -1
            expected[(row.TF, str(row.TFGroup), target, sign)] = (
                row.LogFDR, stats.loc[row.TF, ('P' if sign == 1 else 'N') + 'fdr' + target])
        actual = {(r['tf_id'], r['source_module'], r['target_module'], r['sign']):
                  (r['tf_wide_log_fdr'], r['adjusted_p']) for r in a['tf_module_links']}
        assert actual.keys() == expected.keys()
        for key in expected:
            # The output contract specified JSON null for nonfinite log-p before
            # these runs. Check that mapping explicitly, never coerce to zero.
            if np.isfinite(expected[key][0]): close(actual[key][0], expected[key][0])
            else: assert actual[key][0] is None
            close(actual[key][1], expected[key][1])
        mm = pd.read_csv(original / 'intramodular_network.tsv', sep='\t', index_col=0)
        assert len(a['module_links']) == len(mm)
        for row, other in zip(a['module_links'], mm.itertuples()):
            assert (row['source_module'], row['target_module'], row['sign']) == (
                str(other.TFGroup), str(other.TargetGroup), 1 if other.Regulation == 'Positive' else -1)
            close([row['mean_correlation'], row['p_value'], row['negative_log10_adj_p']],
                  [other.Correlation, other.Pvalue, other.NlogFdr])
    for name, fn in [('trajectory', trajectory), ('modules', modules), ('grn', grn),
                     ('refinement', refinement), ('module_network', module_network)]: check(name, fn)
    report['status'] = 'passed' if all(c['status'] == 'passed' for c in report['checks']) else 'failed'
    write_json(workflow / 'reference-comparison.json', report)
    return report


if __name__ == '__main__':
    reports = [compare(case) for case in (1, 2)]
    write_json(ROOT / 'artifacts/irena-reference-comparison.json', {'protocol': PROTOCOL, 'cases': reports})
    for report in reports: print(report)
    raise SystemExit(0 if all(r['status'] == 'passed' for r in reports) else 1)
