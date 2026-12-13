"""Fixed conversion templates. Execute this module inside the conversion image.

The common representation is a selected matrix plus aligned observation/feature
metadata and same-shape layers. Other object components are reported, never
silently represented as measured expression. No model code is executed here.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import anndata as ad
import numpy as np
import pandas as pd
from scipy import io, sparse


VERSION = '1.0.1'


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def identities(values, name):
    values = list(map(str, values))
    check(all(v and '\x00' not in v for v in values) and len(values) == len(set(values)), name + ' must be nonempty and unique')
    return values


def frame_json(frame):
    cols = []
    for name in frame.columns:
        s = frame[name]
        check(isinstance(s, pd.Series), 'Duplicate metadata columns')
        kind = 'categorical' if isinstance(s.dtype, pd.CategoricalDtype) else ('datetime' if pd.api.types.is_datetime64_any_dtype(s) else str(s.dtype))
        values = []
        for v in s:
            if isinstance(v, (list, dict, np.ndarray, tuple)):
                raise ValueError('Metadata column requires an explicit conversion rule: ' + str(name))
            if pd.isna(v):
                values.append(None)
            elif isinstance(v, (str, int, float, bool, np.number, np.bool_)):
                values.append(v.item() if hasattr(v, 'item') else v)
            elif isinstance(v, pd.Timestamp):
                values.append(v.isoformat())
            else:
                raise ValueError('Metadata column requires an explicit conversion rule: ' + str(name))
        col = {'name': str(name), 'dtype': kind, 'values': values}
        if kind == 'categorical':
            check(all(isinstance(v, str) for v in s.cat.categories), 'Numeric categorical metadata needs an explicit mapping: ' + str(name))
            col.update(categories=list(s.cat.categories), ordered=bool(s.cat.ordered))
        cols.append(col)
    return {'index': identities(frame.index, 'Metadata IDs'), 'index_name':frame.index.name, 'columns': cols}


def frame_read(value):
    index = identities(value['index'], 'Metadata IDs')
    result = pd.DataFrame(index=index)
    result.index.name = value.get('index_name')
    for col in value['columns']:
        check(col['name'] not in result and len(col['values']) == len(index), 'Metadata columns or lengths conflict')
        values = col['values']
        if col['dtype'] == 'categorical':
            values = pd.Categorical(values, categories=col['categories'], ordered=col.get('ordered', False))
        elif col['dtype'] == 'datetime':
            values = pd.to_datetime(values)
        elif col['dtype'] in ('bool', 'boolean'):
            values = pd.array(values, dtype='boolean' if None in values else 'bool')
        elif col['dtype'].startswith(('int', 'uint', 'Int', 'UInt', 'float', 'Float')):
            # Preserve missing integer metadata without replacing missing values.
            dtype = col['dtype']
            if None in values and dtype.startswith(('int', 'uint')):
                dtype = dtype[0].upper() + dtype[1:]
            values = pd.array(values, dtype=dtype)
        result[col['name']] = values
    return result


def matrix_check(x, semantics):
    check(x is not None and len(x.shape) == 2 and min(x.shape) > 0, 'Select an existing, nonempty matrix')
    values = x.data if sparse.issparse(x) else np.asarray(x).ravel()
    check(np.isfinite(values).all(), 'Matrix contains non-finite values')
    if semantics.get('scale') == 'raw_counts':
        check((values >= 0).all() and np.equal(values, np.floor(values)).all(), 'Raw counts must be nonnegative integers')
        check(semantics.get('normalization', 'none') == 'none', 'Counts cannot be labelled normalized')


def semantics_merge(existing, supplied):
    result = {str(k): str(v) for k, v in (existing or {}).items() if isinstance(v, (str, int, float))}
    for k, v in supplied.items():
        check(k not in result or result[k] == v, 'Cannot overwrite existing scientific meaning: ' + k)
        result[k] = v
    return result


def inspect_h5ad(path):
    a = ad.read_h5ad(path, backed='r')
    try:
        return {'format': 'h5ad', 'object_class': 'AnnData', 'shape': list(a.shape),
                'axis': 'observations_by_features', 'layers': (['X'] if a.X is not None else []) + ['layers/' + str(k) for k in a.layers],
                'obs_columns': [str(k) for k in a.obs.columns], 'var_columns': [str(k) for k in a.var.columns],
                'semantics': dict(a.uns.get('biopack', {})),
                'additional_components': {'obsm': list(a.obsm), 'obsp': list(a.obsp), 'raw': a.raw is not None, 'uns_keys': list(a.uns)},
                'id_status': 'unique' if a.obs_names.is_unique and a.var_names.is_unique else 'duplicate',
                'biological_semantics': 'preserved declaration; not inferred from file extension'}
    finally:
        a.file.close()


def inspect_csv(path, delimiter=None):
    sep = delimiter or ('\t' if path.suffix.lower() == '.tsv' else ',')
    with path.open(encoding='utf-8-sig', newline='') as stream:
        rows = csv.reader(stream, delimiter=sep)
        header = next(rows)
        preview = [next(rows, []) for _ in range(5)]
    return {'format': path.suffix.lower().lstrip('.'), 'object_class': 'table', 'columns': header,
            'column_types': ['unknown'] + ['numeric' if all(not r or _number(r[i]) for r in preview if i < len(r)) else 'text' for i in range(1, len(header))],
            'layers': ['X'], 'axis': 'unknown', 'semantics': {}, 'requires': ['ID column', 'matrix direction', 'feature columns or long-table mapping', 'data scale']}


def _number(value):
    try:
        return bool(np.isfinite(float(value)))
    except (ValueError, TypeError):
        return False


def r_call(action, source, folder, spec):
    config = folder / 'r-spec.json'
    write(config, spec)
    result = subprocess.run(['Rscript', '--vanilla', str(Path(__file__).with_name('bridge.R')),
                             action, str(source), str(folder), str(config)], capture_output=True, text=True)
    check(result.returncode == 0, 'R conversion: ' + result.stderr[-4000:])


def inspect(path):
    suffix = path.suffix.lower()
    if suffix == '.h5ad':
        return inspect_h5ad(path)
    if suffix in ('.csv', '.tsv'):
        return inspect_csv(path)
    check(suffix in ('.rds', '.qs'), 'Supported files: CSV, TSV, h5ad, RDS, QS')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        r_call('inspect', path, folder, {})
        return read(folder / 'inspection.json')


def export_bridge(a, folder, spec, losses=None):
    folder.mkdir(parents=True, exist_ok=True)
    semantics = semantics_merge(a.uns.get('biopack', {}), spec.get('semantics', {}))
    layer = spec.get('layer', 'X')
    key = layer.removeprefix('layers/')
    x = a.X if layer == 'X' else a.layers[key]
    identities(a.obs_names, 'Observation IDs'); identities(a.var_names, 'Feature IDs')
    matrix_check(x, semantics)
    write(folder / 'obs.json', frame_json(a.obs)); write(folder / 'var.json', frame_json(a.var))
    layers = {}
    for i, (name, value) in enumerate([('X', x), *list(a.layers.items())]):
        matrix_check(value, {})
        filename = f'matrix-{i}.mtx'
        exchange = sparse.coo_matrix(value)
        # The pinned SciPy writer corrupts float32 text with precision=17.
        # Widening the sparse values is exact; the source dtype is kept below.
        if exchange.dtype.kind == 'f': exchange = exchange.astype(np.float64)
        io.mmwrite(folder / filename, exchange, symmetry='general', precision=17)
        layers[name] = {'file': filename, 'dtype': str(value.dtype)}
    embeddings = {}
    for i, (name, value) in enumerate(a.obsm.items()):
        value = value.toarray() if sparse.issparse(value) else np.asarray(value)
        check(value.ndim == 2 and value.dtype.kind in 'fiu', 'Only numeric 2D embeddings have a standard conversion: ' + name)
        filename = f'embedding-{i}.csv'; np.savetxt(folder / filename, value, delimiter=',', fmt='%.17g')
        embeddings[name] = filename
    omitted = list(losses or [])
    omitted += ['uns/' + k for k in a.uns if k not in ('biopack', 'biopack_conversion')]
    omitted += ['obsp/' + k for k in a.obsp] + ['varm/' + k for k in a.varm] + ['varp/' + k for k in a.varp]
    if a.raw is not None: omitted.append('raw')
    if omitted:
        check(spec.get('allow_omissions', False), 'Unmapped components require explicit consent: ' + ', '.join(omitted))
    write(folder / 'manifest.json', {'version': VERSION, 'axis': 'observations_by_features', 'shape': list(a.shape),
          'selected_layer': layer, 'semantics': semantics, 'matrices': layers, 'embeddings': embeddings, 'omitted_components': omitted})


def import_bridge(folder):
    m = read(folder / 'manifest.json')
    check(m['axis'] == 'observations_by_features', 'Invalid interchange orientation')
    matrices = {}
    for name, record in m['matrices'].items():
        filename = (folder / record['file']).resolve()
        check(filename.is_relative_to(folder.resolve()), 'Invalid matrix path')
        x = io.mmread(filename).tocsr()
        dtype = record.get('dtype', 'float64')
        check(dtype in ('int8', 'int16', 'int32', 'int64', 'uint8', 'uint16', 'uint32', 'uint64', 'float32', 'float64'), 'Unsupported matrix storage type')
        if dtype.startswith(('int', 'uint')):
            check(np.equal(x.data, np.floor(x.data)).all(), 'Conversion would round matrix values')
            bounds = np.iinfo(dtype)
            check(((x.data >= bounds.min) & (x.data <= bounds.max)).all(), 'Conversion would overflow integer storage')
        restored = x.astype(dtype)
        check(np.equal(restored.data, x.data).all(), 'Stored matrix type cannot preserve values exactly; dtype metadata may be stale')
        matrices[name] = restored
    a = ad.AnnData(matrices.pop('X'), obs=frame_read(read(folder / 'obs.json')), var=frame_read(read(folder / 'var.json')))
    for name, value in matrices.items(): a.layers[name] = value
    for name, file in (m.get('embeddings') or {}).items():
        path = (folder / file).resolve(); check(path.is_relative_to(folder.resolve()), 'Invalid embedding path')
        a.obsm[name] = np.loadtxt(path, delimiter=',', ndmin=2)
    a.uns['biopack'] = m.get('semantics') or {}
    return a, m


def csv_read(path, spec):
    sep = spec.get('delimiter') or ('\t' if path.suffix.lower() == '.tsv' else ',')
    with path.open(encoding='utf-8-sig', newline='') as stream:
        header = next(csv.reader(stream, delimiter=sep))
    check(len(header) == len(set(header)), 'Duplicate CSV header columns')
    frame = pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False)
    mode = spec.get('table_layout', 'wide')
    if mode == 'long':
        obs, var, value = (spec.get(k) for k in ('observation_column', 'feature_column', 'value_column'))
        check(all(k and k in frame for k in (obs, var, value)), 'Select observation, feature and value columns')
        check(not frame.duplicated([obs, var]).any(), 'Duplicate observation-feature pairs; choose an explicit scientific aggregation elsewhere')
        check(spec.get('long_missing') == 'zero' or len(frame) == frame[obs].nunique()*frame[var].nunique(), 'Sparse long tables require an explicit declaration that absent pairs are zero')
        observations = identities(frame[obs].drop_duplicates(), 'Observation IDs'); features = identities(frame[var].drop_duplicates(), 'Feature IDs')
        oi = pd.Index(observations).get_indexer(frame[obs]); vi = pd.Index(features).get_indexer(frame[var])
        x = sparse.csr_matrix((pd.to_numeric(frame[value]).to_numpy(), (oi, vi)), shape=(len(observations), len(features)))
        return ad.AnnData(x, obs=pd.DataFrame(index=observations), var=pd.DataFrame(index=features))
    identity = spec.get('id_column') or header[0]
    check(identity in frame, 'ID column absent')
    frame = frame.set_index(identity)
    features = spec.get('feature_columns') or list(frame.columns)
    metadata = spec.get('metadata_columns') or []
    check(set(features).isdisjoint(metadata) and set(features + metadata) == set(frame.columns), 'Every non-ID column must be explicitly classified as values or metadata')
    identities(frame.index, 'Row IDs'); identities(features, 'Column IDs')
    numeric = frame[features].apply(pd.to_numeric, errors='raise')
    x = sparse.csr_matrix(numeric.to_numpy())
    axis = spec.get('axis')
    check(axis in ('observations_by_features', 'features_by_observations'), 'Declare CSV matrix orientation')
    meta = frame[metadata].copy()
    if axis == 'features_by_observations':
        return ad.AnnData(x.T.tocsr(), obs=pd.DataFrame(index=features), var=meta)
    return ad.AnnData(x, obs=meta, var=pd.DataFrame(index=features))


def csv_write(a, path, spec, manifest):
    # A dense text format is written one row at a time, never densifying the full matrix.
    axis = spec.get('output_axis', 'observations_by_features')
    check(axis in ('observations_by_features', 'features_by_observations'), 'Invalid output direction')
    x = sparse.csr_matrix(a.X if axis == 'observations_by_features' else a.X.T)
    row_ids, column_ids = (a.obs_names, a.var_names) if axis == 'observations_by_features' else (a.var_names, a.obs_names)
    check(x.shape[0] * x.shape[1] <= spec.get('max_csv_values', 500_000_000), 'CSV would be too large; keep sparse h5ad/RDS/QS or request an explicit limit')
    sep = '\t' if path.suffix.lower() == '.tsv' else ','
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, delimiter=sep); writer.writerow(['id', *column_ids])
        for i, identity in enumerate(row_ids):
            writer.writerow([identity, *x.getrow(i).toarray().ravel().tolist()])
    # CSV cannot hold multiple layers/metadata; preserve those in an explicit sidecar.
    sidecar = path.with_suffix(path.suffix + '.metadata.json')
    a.write_h5ad(path.parent / 'companion.h5ad', compression='gzip')
    write(sidecar, {'version': VERSION, 'matrix_sha256': sha(path), 'axis': axis, 'obs': frame_json(a.obs), 'var': frame_json(a.var),
                    'semantics': manifest['semantics'], 'selected_layer': manifest.get('selected_layer', 'X'),
                    'additional_data': 'companion.h5ad', 'companion_sha256':sha(path.parent / 'companion.h5ad')})


def convert(source, output, spec):
    check(not output.exists(), 'Output directory must be new; input is never overwritten')
    output.mkdir(parents=True)
    fmt = spec['output_format']; check(fmt in ('h5ad', 'csv', 'tsv', 'rds', 'qs'), 'Unsupported output format')
    with tempfile.TemporaryDirectory() as tmp:
        bridge = Path(tmp)
        if source.suffix.lower() in ('.rds', '.qs'):
            r_call('export', source, bridge, spec)
            a, manifest = import_bridge(bridge)
            a.uns['biopack'] = semantics_merge(a.uns.get('biopack', {}), spec.get('semantics', {}))
            matrix_check(a.X, a.uns['biopack']); manifest['semantics'] = dict(a.uns['biopack']); write(bridge / 'manifest.json', manifest)
        else:
            a = ad.read_h5ad(source) if source.suffix.lower() == '.h5ad' else csv_read(source, spec)
            sidecar = spec.get('sidecar_path')
            if sidecar:
                meta = read(sidecar); check(meta['matrix_sha256'] == sha(source), 'CSV sidecar belongs to a different matrix')
                obs, var = frame_read(meta['obs']), frame_read(meta['var'])
                check(list(obs.index) == list(a.obs_names) and list(var.index) == list(a.var_names), 'CSV metadata order mismatch')
                a.obs, a.var = obs, var; a.uns['biopack'] = meta['semantics']
                if spec.get('companion_path'):
                    companion=Path(spec['companion_path'])
                    check(sha(companion)==meta.get('companion_sha256'), 'CSV companion checksum mismatch')
                    full=ad.read_h5ad(companion)
                    check(list(full.obs_names)==list(a.obs_names) and list(full.var_names)==list(a.var_names), 'CSV companion identities mismatch')
                    check((sparse.csr_matrix(full.X) != sparse.csr_matrix(a.X)).nnz == 0, 'CSV companion values mismatch')
                    a=full
            export_bridge(a, bridge, spec)
            a, manifest = import_bridge(bridge)
        target = output / ('converted.' + fmt)
        if spec.get('output_layer'):
            name=spec['output_layer']
            check(name not in a.layers or (sparse.csr_matrix(a.layers[name]) != sparse.csr_matrix(a.X)).nnz==0, 'Named output layer conflicts with an existing layer')
            a.layers[name]=a.X.copy()
        if fmt == 'h5ad': a.write_h5ad(target, compression='gzip')
        elif fmt in ('csv', 'tsv'): csv_write(a, target, spec, manifest)
        else:
            for matrix in [a.X,*a.layers.values()]:
                values=matrix.data if sparse.issparse(matrix) else np.asarray(matrix).ravel()
                if values.dtype.kind in 'iu':check((np.abs(values.astype(np.float64))<=2**53).all(),'R double storage cannot exactly preserve integers above 2^53')
            r_call('import', target, bridge, {**spec, 'output_path': str(target)})
        receipt = {'status': 'passed', 'converter_version': VERSION, 'source_sha256': sha(source), 'source_format': source.suffix.lstrip('.'),
                   'output_format': fmt, 'shape': list(a.shape), 'semantics': manifest['semantics'], 'axis': 'observations_by_features',
                   'selected_layer': manifest.get('selected_layer', 'X'), 'layers': list(a.layers), 'obs_columns': list(a.obs), 'var_columns': list(a.var),
                   'omitted_components': manifest.get('omitted_components', []), 'normalization_applied': False, 'id_repair': False,
                   'matrix_storage':str(a.X.dtype), 'r_sparse_storage':'R numeric sparse matrices use double precision' if fmt in ('rds','qs') or source.suffix.lower() in ('.rds','.qs') else None,
                   'files': [{'path': p.name, 'sha256': sha(p), 'bytes': p.stat().st_size} for p in output.iterdir() if p.is_file()]}
        write(output / 'conversion.json', receipt)
        return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['inspect', 'convert'])
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--spec', type=Path)
    args = parser.parse_args()
    if args.action == 'inspect': write(args.output, inspect(args.input))
    else: convert(args.input, args.output, read(args.spec))


if __name__ == '__main__': main()
