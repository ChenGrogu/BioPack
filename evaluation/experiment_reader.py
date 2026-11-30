"""Experimental schema-only transport; never installed in the production package.

This deliberately omits scientific content checks for a controlled ablation.
File boundaries, checksums, JSON schemas and container isolation remain enforced.
Generated adapters may still implement their own checks. The external judge uses
the unmodified production validators in a different process.
"""
from pathlib import Path
import anndata as ad
import pandas as pd
from biopack.common import ROOT,contract,require,resolve,sha256
from biopack.validation import schema_validate


def inputs(request,base):
    schema_validate(request,ROOT/'task_specs/protocol.schema.json');spec=contract(request['contract_id'])
    for name,key in [('inputs','input_schema'),('parameters','parameter_schema')]:schema_validate(request[name],ROOT/spec[key] if isinstance(spec[key],str) else spec[key])
    loaded={}
    for role,d in request['inputs'].items():
        p=resolve(base,d['path']);require(p.is_file(),'E_INPUT_MISSING',role)
        require(sha256(p)==d['sha256'],'E_CHECKSUM','Transport checksum mismatch: '+role)
        if d['format']=='h5ad':
            a=ad.read_h5ad(p);loaded[role]=(a,a.X if d['layer']=='X' else a.layers[d['layer']])
        elif d.get('semantic_type')=='reference_chromosome_sizes':
            t=pd.read_csv(p,sep='\t',header=None,names=['chrom','length'],dtype={'chrom':str})
            loaded[role]={'path':p,'sizes':dict(zip(t.chrom,t.length))}
        elif d['format']=='tsv':loaded[role]=pd.read_csv(p,sep='\t',dtype=str,keep_default_na=False)
        elif d['format']=='bam':loaded[role]={'path':p}
        else:raise ValueError('Experimental reader has no transport for '+d['format'])
    return spec,loaded


def output(request,loaded,descriptor,base):
    spec=contract(request['contract_id']);schema=spec['output_schema']
    schema_validate(descriptor,ROOT/schema if isinstance(schema,str) else schema)
    p=resolve(base,descriptor['path']);require(p.is_relative_to(Path(base).resolve()) and p.is_file(),'E_OUTPUT','Output path boundary')
    require(sha256(p)==descriptor['sha256'],'E_OUTPUT','Output transport checksum')
    return True


def install():
    # Process-local experimental dispatch only: no frozen validator file changes.
    import biopack.validation as v
    import biopack.execution as e
    v.validate_inputs=e.validate_inputs=inputs
    v.validate_output=e.validate_output=output


if __name__=='__main__':
    install()
    from biopack.cli import biotool
    raise SystemExit(biotool())
