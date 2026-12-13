"""Data conversion must preserve storage precision and reject stale metadata."""
import json
import pytest

np = pytest.importorskip('numpy')
ad = pytest.importorskip('anndata')
from scipy import sparse
from biopack.conversion import engine


def test_float32_exchange_roundtrip_keeps_values_and_dtype(tmp_path):
    a = ad.AnnData(sparse.csr_matrix(np.array([[0, 1.1], [2.2, 3.3]], dtype='float32')))
    a.layers['counts'] = sparse.csr_matrix([[0, 1], [2, 3]], dtype='int32')
    engine.export_bridge(a, tmp_path, {})
    for path in tmp_path.glob('*.mtx'):
        assert b'\0' not in path.read_bytes()
    b, _ = engine.import_bridge(tmp_path)
    assert b.X.dtype == a.X.dtype and (a.X != b.X).nnz == 0
    assert b.layers['counts'].dtype == np.dtype('int32')


def test_stale_integer_storage_metadata_is_rejected(tmp_path):
    a = ad.AnnData(sparse.csr_matrix([[0.0, 1.5]]))
    engine.export_bridge(a, tmp_path, {})
    manifest = engine.read(tmp_path / 'manifest.json')
    manifest['matrices']['X']['dtype'] = 'int32'
    engine.write(tmp_path / 'manifest.json', manifest)
    with pytest.raises(ValueError, match='round'):
        engine.import_bridge(tmp_path)


def test_float_storage_metadata_cannot_silently_round(tmp_path):
    a = ad.AnnData(sparse.csr_matrix([[0.0, 1.1]], dtype='float64'))
    engine.export_bridge(a, tmp_path, {})
    manifest = engine.read(tmp_path / 'manifest.json')
    manifest['matrices']['X']['dtype'] = 'float32'
    engine.write(tmp_path / 'manifest.json', manifest)
    with pytest.raises(ValueError, match='cannot preserve values exactly'):
        engine.import_bridge(tmp_path)
