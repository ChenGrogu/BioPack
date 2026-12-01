"""Independent original scGPT public API call; never imports the generated adapter."""
import argparse
from pathlib import Path
import hashlib,json,time,os
os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('HF_HUB_OFFLINE','1')
os.environ.setdefault('TRANSFORMERS_OFFLINE','1')
import anndata as ad
import numpy as np
import torch
import scgpt
from scgpt.tasks import embed_data
from scgpt.utils import set_seed


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--request',required=True);p.add_argument('--assets',required=True);p.add_argument('--output',required=True);args=p.parse_args()
    req=json.loads(Path(args.request).read_text());out=Path(args.output);out.mkdir(exist_ok=True)
    path=Path(args.request).parent/req['inputs']['matrix']['path'];assert sha(path)==req['inputs']['matrix']['sha256']
    a=ad.read_h5ad(path);d=req['inputs']['matrix'];a.X=(a.X if d['layer']=='X' else a.layers[d['layer']]).copy()
    names=list(a.obs_names);assert scgpt.__version__=='0.2.4' and torch.cuda.is_available()
    torch.set_num_threads(1);set_seed(req['execution']['seed'])
    assets=Path(args.assets)/'scgpt';start=time.monotonic();torch.cuda.synchronize()
    embedded=embed_data(a,assets,gene_col='index',max_length=1200,batch_size=req['parameters']['batch_size'],obs_to_save=['sample_id'],device=torch.device('cuda'),use_fast_transformer=False,return_new_adata=False)
    torch.cuda.synchronize();elapsed=time.monotonic()-start
    x=np.asarray(embedded.obsm['X_scGPT']);assert list(embedded.obs_names)==names and x.shape==(len(names),512) and np.isfinite(x).all()
    np.save(out/'embedding.npy',x,allow_pickle=False)
    (out/'ids.json').write_text(json.dumps(names))
    (out/'receipt.json').write_text(json.dumps(dict(status='passed_original_api',scgpt=scgpt.__version__,torch=torch.__version__,device=torch.cuda.get_device_name(0),shape=list(x.shape),api_elapsed_seconds=elapsed,model_load_seconds=None,inference_only_seconds=None,timing_scope='embed_data includes native model construction/loading and inference',weights={p.name:sha(p) for p in assets.iterdir() if p.is_file()},input_sha256=sha(path),seed=req['execution']['seed'],batch_size=req['parameters']['batch_size'],max_length=1200,use_fast_transformer=False),indent=2))

if __name__=='__main__':main()
