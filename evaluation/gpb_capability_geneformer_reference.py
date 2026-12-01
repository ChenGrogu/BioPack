"""Independent official Geneformer V1 tokenizer and embedding call, in a container."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pickle
import random
import time

os.environ.setdefault('HF_HUB_OFFLINE', '1')
os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')
import anndata as ad
import numpy as np
import torch
import geneformer
from geneformer import TranscriptomeTokenizer, EmbExtractor


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    for name in ('request', 'assets', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    req = json.loads(Path(args.request).read_text())
    out = Path(args.output); out.mkdir(exist_ok=True)
    source = Path(args.request).parent / req['inputs']['matrix']['path']
    assert sha(source) == req['inputs']['matrix']['sha256']
    a = ad.read_h5ad(source)
    layer = req['inputs']['matrix']['layer']
    a.X = (a.X if layer == 'X' else a.layers[layer]).copy()
    ids = list(a.obs_names)
    assets = Path(args.assets) / 'geneformer'
    dictionaries = assets / 'gene_dictionaries_30m'
    # Official V1 constructors resolve these resource constants. Only asset locations change.
    for key, filename in {
        'GENE_MEDIAN_FILE_30M': 'gene_median_dictionary_gc30M.pkl',
        'TOKEN_DICTIONARY_FILE_30M': 'token_dictionary_gc30M.pkl',
        'ENSEMBL_MAPPING_FILE_30M': 'ensembl_mapping_dict_gc30M.pkl',
        'ENSEMBL_DICTIONARY_FILE_30M': 'gene_name_id_dict_gc30M.pkl',
    }.items():
        setattr(geneformer, key, dictionaries / filename)
    with (dictionaries / 'gene_name_id_dict_gc30M.pkl').open('rb') as f:
        names = pickle.load(f)
    with (dictionaries / 'ensembl_mapping_dict_gc30M.pkl').open('rb') as f:
        aliases = pickle.load(f)
    with (dictionaries / 'token_dictionary_gc30M.pkl').open('rb') as f:
        vocabulary = pickle.load(f)
    ensembl = [names.get(g, '') for g in a.var_names]
    mapped = [aliases.get(str(g).upper(), '') for g in ensembl]
    used = [g in vocabulary for g in mapped]
    audit = [dict(feature_id=str(g), used=u, mapped_id=str(m) if u else '')
             for g, u, m in zip(a.var_names, used, mapped)]
    a.var['ensembl_id'] = ensembl
    a.obs['n_counts'] = np.asarray(a.X.sum(axis=1)).ravel()
    a.obs['object_id'] = ids
    inp = out / 'tokenizer-input'; inp.mkdir()
    tokenized = out / 'tokenized'; tokenized.mkdir()
    a.write_h5ad(inp / 'counts.h5ad')
    assert torch.cuda.is_available(), 'Original Geneformer implementation requires CUDA'
    seed = req['execution']['seed']
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)
    torch.set_num_threads(1)
    started = time.monotonic()
    tokenizer = TranscriptomeTokenizer(custom_attr_name_dict={'object_id': 'object_id'},
                                      nproc=1, chunk_size=128, model_version='V1',
                                      collapse_gene_ids=True, use_h5ad_index=False)
    tokenizer.tokenize_data(inp, tokenized, 'cells', file_format='h5ad')
    tokenization_seconds = time.monotonic() - started
    extractor = EmbExtractor(model_type='Pretrained', num_classes=0, emb_mode='cell',
                             cell_emb_style='mean_pool', filter_data=None, max_ncells=None,
                             emb_layer=-1, emb_label=['object_id'],
                             forward_batch_size=req['parameters']['batch_size'],
                             nproc=1, summary_stat=None, model_version='V1')
    torch.cuda.synchronize(); started = time.monotonic()
    frame = extractor.extract_embs(assets / 'Geneformer-V1-10M', tokenized / 'cells.dataset',
                                   out, 'native')
    torch.cuda.synchronize(); api_seconds = time.monotonic() - started
    assert len(frame) == len(ids) and frame.object_id.is_unique
    assert set(frame.object_id) == set(ids)
    values = frame.set_index('object_id').loc[ids].to_numpy()
    assert values.shape == (len(ids), 256) and np.isfinite(values).all()
    np.save(out / 'embedding.npy', values, allow_pickle=False)
    (out / 'ids.json').write_text(json.dumps(ids))
    (out / 'feature-audit.json').write_text(json.dumps(audit))
    (out / 'receipt.json').write_text(json.dumps(dict(
        status='passed_original_api', model='Geneformer-V1-10M',
        source_commit='1f7fbae4e469a5f4f1af8c111a529cfe1b3829f5',
        torch=torch.__version__, device=torch.cuda.get_device_name(0),
        shape=list(values.shape), tokenization_seconds=tokenization_seconds,
        api_elapsed_seconds=api_seconds, model_load_seconds=None, inference_only_seconds=None,
        timing_scope='extract_embs includes native model loading and inference',
        assets={p.relative_to(assets).as_posix(): sha(p) for p in assets.rglob('*') if p.is_file()},
        input_sha256=sha(source), seed=seed, batch_size=req['parameters']['batch_size'],
        pooling='native cell mean_pool, emb_layer=-1, V1, maximum 2048 ranked genes',
        identity='Explicit object_id restores native length-sorted output to original order',
        n_counts='Total original counts before gene mapping/filtering',
        asset_location_binding='Original public module resource constants redirected to verified offline assets; algorithm unchanged'
    ), indent=2))


if __name__ == '__main__':
    main()
