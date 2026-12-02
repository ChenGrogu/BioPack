"""Explicit tabular RNA and model-bundle types, independent of method names.

Tables are scanned in chunks; only identities and declared metadata are retained.
Model ZIPs are inspected as bytes, never unpickled or imported on the controller.
"""
import csv
import hashlib
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import numpy as np
import pandas as pd
from biopack.common import require, BioPackError


def schemas():
    text = {'type': 'string', 'minLength': 1}
    sha = {'type': 'string', 'pattern': '^[a-f0-9]{64}$'}
    result = {}
    for name, fmt, scale, spatial in (
        ('rna_counts_csv', 'csv', 'raw_counts', False),
        ('rna_counts_tsv', 'tsv', 'raw_counts', False),
        ('spatial_rna_counts_csv', 'csv', 'raw_counts', True),
        ('spatial_rna_log2_csv', 'csv', 'log2', True),
    ):
        props = {'path': text, 'sha256': sha, 'format': {'const': fmt},
                 'semantic_type': {'const': name}, 'modality': {'const': 'rna'},
                 'scale': {'const': scale}, 'axis': {'const': 'observations_by_features'},
                 'observation_unit': {'enum': ['cell', 'nucleus', 'spot', 'biological_sample']},
                 'unit': {'const': 'count' if scale == 'raw_counts' else 'log2_expression'},
                 'species': text, 'feature_namespace': text, 'feature_version': text,
                 'normalization': text, 'identity_column': {'type': 'string'},
                 'sample_id_column': text,
                 'feature_columns': {'type': 'array', 'items': text, 'minItems': 1, 'uniqueItems': True},
                 'metadata_columns': {'type': 'array', 'items': text, 'uniqueItems': True}}
        if spatial:
            props.update(coordinate_columns={'type': 'array', 'items': text, 'minItems': 2, 'maxItems': 3, 'uniqueItems': True},
                         coordinate_system=text, coordinate_unit=text, coordinate_status={'const': 'observed'})
        result[name] = {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}
    props = {'path': text, 'sha256': sha, 'format': {'const': 'zip'},
             'semantic_type': {'const': 'model_bundle'}, 'model_id': text, 'model_version': text,
             'source_revision': text, 'feature_namespace': text, 'feature_version': text,
             'species': text, 'scale': text, 'unit': {'const': 'model_artifact'}}
    result['model_bundle'] = {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}
    return result


@dataclass
class TableAxes:
    path: Path
    obs: pd.DataFrame
    var_names: pd.Index
    obsm: dict

    @property
    def obs_names(self): return self.obs.index

    @property
    def n_obs(self): return len(self.obs)


def table_input(path, descriptor):
    delimiter = ',' if descriptor['format'] == 'csv' else '\t'
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        header = next(csv.reader(stream, delimiter=delimiter), [])
    require(header and len(header) == len(set(header)), 'E_ID', 'Missing or duplicate table column names')
    key = descriptor['identity_column']; sample = descriptor['sample_id_column']
    features = descriptor['feature_columns']; coords = descriptor.get('coordinate_columns', [])
    metadata = list(dict.fromkeys([key, sample, *descriptor['metadata_columns'], *coords]))
    require(not set(features) & set(metadata), 'E_SEMANTICS', 'Feature and metadata columns overlap')
    require(set([*features, *metadata]) == set(header), 'E_METADATA', 'Every table column must be explicitly assigned a feature or metadata role')
    # pandas renames blank headers; use explicit original names after validating them.
    seen = set(); frames = []; positions = []
    for chunk in pd.read_csv(path, sep=delimiter, names=header, header=0, dtype=str, keep_default_na=False, chunksize=4096):
        identities = chunk[key].tolist()
        require(all(v.strip() for v in identities) and len(set(identities)) == len(identities)
                and not seen.intersection(identities), 'E_ID', 'Empty or duplicate table object IDs')
        seen.update(identities)
        require(chunk[sample].str.strip().ne('').all(), 'E_METADATA', 'Missing biological sample identity')
        try:
            values = chunk[features].astype(float).to_numpy()
            coordinates = chunk[coords].astype(float).to_numpy() if coords else None
        except ValueError as exc:
            raise BioPackError('E_SCALE','Non-numeric table expression or coordinates') from exc
        require(np.isfinite(values).all() and (values >= 0).all(), 'E_SCALE', 'Expression must be finite and nonnegative')
        if descriptor['scale'] == 'raw_counts':
            require(np.equal(values, np.floor(values)).all(), 'E_SCALE', 'Raw counts must be integers')
        if coords:
            require(np.isfinite(coordinates).all(), 'E_COORDINATES', 'Coordinates must be finite')
            positions.append(coordinates)
        frame = chunk[metadata].copy(); frame.index = pd.Index(identities); frame['sample_id'] = chunk[sample].to_numpy()
        frames.append(frame)
    require(frames, 'E_INPUT', 'Empty expression table')
    return TableAxes(Path(path), pd.concat(frames), pd.Index(features),
                     {'spatial': np.concatenate(positions)} if coords else {}), None


def model_bundle(path, descriptor=None):
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist(); names = [i.filename for i in infos]
        require(len(names) == len(set(names)) and 'manifest.json' in names, 'E_MODEL_BUNDLE', 'Model bundle needs a unique manifest.json')
        for info in infos:
            member = PurePosixPath(info.filename)
            require(not member.is_absolute() and '..' not in member.parts and '\\' not in info.filename
                    and ':' not in info.filename and ((info.external_attr >> 16) & 0o170000) != 0o120000,
                    'E_MODEL_BUNDLE', 'Unsafe model-bundle member')
        require(archive.getinfo('manifest.json').file_size <= 1_000_000, 'E_MODEL_BUNDLE', 'Model manifest too large')
        manifest = json.loads(archive.read('manifest.json'))
        required = {'version', 'model_id', 'model_version', 'source_revision', 'feature_namespace', 'feature_version', 'species', 'scale', 'features', 'files'}
        require(isinstance(manifest, dict) and set(manifest) == required and manifest['version'] == '1.0.0', 'E_MODEL_BUNDLE', 'Invalid model manifest fields/version')
        features = manifest['features']
        require(isinstance(features, list) and features and all(isinstance(f, str) and f.strip() for f in features)
                and len(features) == len(set(features)), 'E_FEATURES', 'Model feature order must contain unique IDs')
        files = manifest['files']
        require(isinstance(files, list) and files and all(isinstance(f, dict) and set(f) == {'path', 'sha256', 'role'} for f in files), 'E_MODEL_BUNDLE', 'Invalid model file inventory')
        require({'checkpoint', 'configuration'} <= {f['role'] for f in files}, 'E_MODEL_BUNDLE', 'Checkpoint and configuration both required')
        require(len({f['path'] for f in files}) == len(files) and {f['path'] for f in files} == set(names) - {'manifest.json'}, 'E_MODEL_BUNDLE', 'Inventory must cover all bundled files exactly')
        for item in files:
            digest = hashlib.sha256()
            with archive.open(item['path']) as stream:
                while block := stream.read(1024 * 1024): digest.update(block)
            require(digest.hexdigest() == item['sha256'], 'E_CHECKSUM', 'Model asset checksum mismatch: ' + item['path'])
        if descriptor:
            for key in required & set(descriptor):
                require(manifest[key] == descriptor[key], 'E_SEMANTICS', 'Model manifest mismatch: ' + key)
        return TableAxes(Path(path), pd.DataFrame(index=pd.Index([], dtype=str)), pd.Index(features), {}), manifest
