"""Post-hoc visualization of terminal records; no fitting or new acceptance rule."""
import argparse
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, require, sha256, write_json
from biopack.study import verify_files


def main(output):
    import anndata as ad
    import numpy as np
    import pandas as pd
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    base = ROOT / 'artifacts/training-recovery-20261127/multivi-complete-01'
    report_path, protocol_path = base / 'report.json', base / 'protocol.json'
    report, protocol = read_json(report_path), read_json(protocol_path)
    require(report['status'] == 'completed_observation' and report['completed_scientific_fits'] == 2,
            'E_UPSTREAM', 'Two terminal original calls required')
    require(sha256(protocol_path) == report['protocol_sha256'], 'E_CHECKSUM', 'Observation protocol changed')
    verify_files(protocol['files'])
    files = {str(p): sha256(p) for p in (Path(__file__), report_path, protocol_path)}
    curves = []
    modes = {}
    for row in report['runs']:
        require(row['status'] == 'completed_observed_original_call', 'E_EVIDENCE', 'Incomplete original call')
        verify_files(row['output_files'])
        files.update(row['output_files'])
        modes[row['mode']] = Path(row['output'])
        seen = set()
        with (Path(row['output']) / 'events.jsonl').open(encoding='utf8') as stream:
            for line in stream:
                event = json.loads(line)
                if event['event'] == 'on_validation_epoch_end' and not event['sanity_checking']:
                    epoch = event['epoch']
                    require(epoch not in seen, 'E_TRACE', 'Duplicate validation epoch')
                    seen.add(epoch)
                    curves.append(dict(mode=row['mode'], epoch_zero_based=epoch,
                        validation_reconstruction_loss=event['snapshot']['metrics']['reconstruction_loss_validation']))
    embedding_path = modes['biotool'] / 'embedding.h5ad'
    observed_path = modes['reference'] / 'reference.tsv'
    historical_path = Path(protocol['historical_reference']) / 'reference.tsv'
    for path in (embedding_path, observed_path, historical_path): files[str(path)] = sha256(path)
    actual = ad.read_h5ad(embedding_path)
    observed = pd.read_csv(observed_path, sep='\t', index_col=0)
    historical = pd.read_csv(historical_path, sep='\t', index_col=0)
    require(actual.obs_names.equals(observed.index) and actual.obs_names.equals(historical.index),
            'E_ID', 'Original observation order differs')
    values = np.asarray(actual.X, dtype=float)
    require(values.shape == observed.shape == historical.shape and
            all(np.isfinite(v).all() for v in (values, observed.to_numpy(), historical.to_numpy())),
            'E_OUTPUT', 'Invalid representation shape or values')
    errors = pd.DataFrame(dict(object_id=actual.obs_names,
        observed_reference=np.abs(values-observed.to_numpy()).max(axis=1),
        historical_reference=np.abs(values-historical.to_numpy()).max(axis=1)))
    table = pd.DataFrame(curves)
    dest = Path(output).resolve(); dest.mkdir(parents=True, exist_ok=False)
    table.to_csv(dest/'validation-loss.tsv', sep='\t', index=False)
    errors.to_csv(dest/'per-cell-coordinate-difference.tsv', sep='\t', index=False)
    plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':8, 'pdf.fonttype':42, 'svg.fonttype':'none'})
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.9))
    fig.subplots_adjust(left=.095, right=.98, bottom=.31, top=.77, wspace=.36)
    for mode, label, color, style in (
            ('biotool', 'Observed adapter', '#356998', '-'),
            ('reference', 'Observed original', '#C37435', '--')):
        selected = table[table['mode'] == mode]
        axes[0].plot(selected.epoch_zero_based+1, selected.validation_reconstruction_loss,
                     label=label, color=color, linestyle=style, linewidth=1.2)
    axes[0].set(xlabel='Completed validation epoch', ylabel='Validation reconstruction loss')
    axes[0].set_title('A  Recorded training trajectories', loc='left', fontsize=9, fontweight='bold')
    axes[0].legend(frameon=False, fontsize=7, loc='upper right')
    y = np.arange(1, len(errors)+1) / len(errors)
    for column, label, color in (
            ('observed_reference', 'Versus observed original', '#356998'),
            ('historical_reference', 'Versus historical original', '#C37435')):
        axes[1].step(np.sort(errors[column]), y, where='post', label=label, color=color, linewidth=1.3)
    axes[1].set(xlabel='Maximum absolute coordinate difference\nper cell',
                ylabel='Cumulative fraction of cells', ylim=(0, 1.03))
    axes[1].set_title('B  Adapter output comparisons', loc='left', fontsize=9, fontweight='bold')
    axes[1].legend(frameon=False, fontsize=7, loc='lower right')
    for ax in axes:
        ax.spines[['top','right']].set_visible(False)
        ax.grid(axis='y', alpha=.18, linewidth=.5)
    fig.text(.035, .96, 'Full-input MultiVI observation', fontsize=12, fontweight='bold', va='top')
    fig.text(.035, .895, f'{len(errors):,} cells; {values.shape[1]} latent coordinates; two instrumented original calls', fontsize=8)
    fresh = report['fidelity']['status']; old = report['historical_reference_comparison']['status']
    fig.text(.035, .15, f'Frozen comparison: observed pair {fresh}; historical original {old}.', fontsize=8)
    fig.text(.035, .095, 'Instrumentation may affect execution; these traces do not establish a causal explanation.', fontsize=7.5)
    fig.text(.035, .045, 'Post-hoc description. No modified threshold, biological accuracy claim or acceptance promotion.', fontsize=7.5)
    for ext in ('pdf','svg','png'): fig.savefig(dest / ('multivi-observation.'+ext), dpi=300, facecolor='white')
    plt.close(fig)
    (dest/'caption.md').write_text(
        'Full-input MultiVI diagnostic, not a biological method ranking. Panel A shows the recorded '
        'validation reconstruction loss, the metric monitored by the original early-stopping callback, '
        'for the observed adapter and independent original entrypoints. Epochs are plotted one-based; '
        'raw event indices remain zero-based in the source table. Panel B shows empirical cumulative '
        'distributions of the largest absolute latent-coordinate difference per cell between the '
        'observed adapter and either the observed original or the unchanged historical original output. '
        'All comparisons preserve exact cell order and the complete input. The original numerical '
        'acceptance rules remain unchanged; this plot neither substitutes a new reference nor establishes '
        'biological accuracy. Observer imports and metric getters may affect execution, so agreement '
        'under instrumentation does not establish uninstrumented reproducibility or identify the cause '
        'of the historical discrepancy. No new fit was performed to create this figure.\n', encoding='utf8')
    shutil.copyfile(__file__, dest/'plot_source.py')
    write_json(dest/'provenance.json', dict(status='descriptive_terminal_observation', new_scientific_fits=0,
        acceptance_promoted=False, matplotlib_version=matplotlib.__version__, sources=files,
        maximum_absolute_coordinate_errors={key:float(errors[key].max()) for key in errors.columns if key!='object_id'},
        frozen_comparison_statuses=dict(observed_pair=fresh, historical_reference=old),
        outputs={p.name:sha256(p) for p in dest.iterdir() if p.is_file()}))
    print(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    main(parser.parse_args().output)
