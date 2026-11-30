"""Independent upstream calls for the independent additive bulk full-data development calibration; run in a container.

Does not import BioPack or the tested adapter. Numerical tolerances are inherited
from evaluation/direct_reference.py and fixed before this pilot's comparisons.
"""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess

import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--method', choices=['pydeseq2', 'edger'], required=True)
    p.add_argument('--request', type=Path, required=True)
    p.add_argument('--actual', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    req = json.loads(args.request.read_text())
    descriptor = req['inputs']['matrix']
    source = args.request.parent / descriptor['path']
    assert digest(source) == descriptor['sha256']
    a = ad.read_h5ad(source)
    x = a.layers[descriptor['layer']]
    counts = pd.DataFrame(x.toarray() if sparse.issparse(x) else x,
                          index=a.obs_names, columns=a.var_names).astype(int)
    contrast = req['parameters']['contrast']
    assert contrast['column'] == 'condition'
    receipt = {'method': args.method, 'status': 'failed', 'rtol': 1e-6, 'atol': 1e-8,
               'request_sha256': digest(args.request), 'input_sha256': digest(source),
               'reference_script_sha256': digest(__file__), 'columns': {},
               'scope': 'Same installed upstream version, independent direct call; not independent environment reconstruction'}
    try:
        if args.method == 'pydeseq2':
            from pydeseq2.dds import DeseqDataSet
            from pydeseq2.ds import DeseqStats
            receipt['version'] = importlib.metadata.version('pydeseq2')
            assert receipt['version'] == '0.5.2'
            metadata=a.obs.copy()
            for cov in req['parameters']['categorical_covariates']:
                metadata[cov]=pd.Categorical(metadata[cov],categories=sorted(set(metadata[cov])))
            metadata['condition']=pd.Categorical(metadata['condition'],categories=[contrast['denominator'],contrast['numerator']]+sorted(set(metadata['condition'])-{contrast['denominator'],contrast['numerator']}))
            model = DeseqDataSet(counts=counts, metadata=metadata, design='~'+' + '.join(req['parameters']['categorical_covariates']+['condition']),
                                refit_cooks=True, n_cpus=req['execution']['cpus'])
            model.deseq2()
            result = DeseqStats(model, contrast=['condition', contrast['numerator'], contrast['denominator']],
                               alpha=req['parameters']['alpha'], n_cpus=req['execution']['cpus'])
            result.summary()
            expected = result.results_df.loc[a.var_names]
            columns = {'effect': 'log2FoldChange', 'statistic': 'stat', 'pvalue': 'pvalue', 'padj': 'padj'}
        else:
            counts.T.to_csv(args.output/'counts.tsv', sep='\t')
            a.obs.to_csv(args.output/'samples.tsv', sep='\t')
            (args.output/'covariates.txt').write_text('\n'.join(req['parameters']['categorical_covariates']))
            script = Path(__file__).with_name('bulk_design_original.R')
            receipt['reference_r_sha256'] = digest(script)
            subprocess.run(['Rscript', str(script), str(args.output/'counts.tsv'), str(args.output/'samples.tsv'),
                            str(args.output/'native.tsv'), contrast['denominator'], contrast['numerator'],str(args.output/'covariates.txt')], check=True)
            receipt['version'] = '4.4.2'  # independently asserted inside the R process
            expected = pd.read_csv(args.output/'native.tsv', sep='\t', index_col=0)
            expected.index=expected.index.astype(str)
            expected=expected.loc[a.var_names]
            columns = {'effect': 'logFC', 'statistic': 'F', 'pvalue': 'PValue', 'padj': 'FDR'}
        expected.to_csv(args.output/'reference.tsv', sep='\t')
        actual = pd.read_csv(args.actual, sep='\t', dtype={'feature_id': str}).set_index('feature_id')
        np.testing.assert_array_equal(actual.index, a.var_names)
        assert actual.index.is_unique and actual.effect_kind.eq('log2_fold_change').all()
        for public, native in columns.items():
            left, right = actual[public].to_numpy(), expected[native].to_numpy()
            np.testing.assert_allclose(left, right, rtol=1e-6, atol=1e-8, equal_nan=True)
            finite = np.isfinite(left) & np.isfinite(right)
            receipt['columns'][public] = {'passed': True, 'max_absolute_difference': float(np.abs(left[finite]-right[finite]).max()) if finite.any() else None,
                                           'matching_null_count': int(np.isnan(right).sum())}
        statuses = np.where(expected[columns['padj']].notna(), 'tested', 'filtered_or_unestimable')
        np.testing.assert_array_equal(actual.test_status, statuses)
        receipt.update(status='passed', feature_count=len(actual), actual_sha256=digest(args.actual),
                       reference_sha256=digest(args.output/'reference.tsv'))
    except Exception as exc:
        receipt['error'] = str(exc)
        raise
    finally:
        (args.output/'comparison.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
