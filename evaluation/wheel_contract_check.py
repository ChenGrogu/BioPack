"""Check the installed wheel outside the checkout, using existing dependencies."""
import argparse
import contextlib
import io
from pathlib import Path
import biopack
from biopack.cli import main as cli
from biopack.common import ROOT, catalog, read_json, sha256, write_json
from biopack.packaging.contracts import obligations


def main():
    p=argparse.ArgumentParser();p.add_argument('--target',required=True);p.add_argument('--trial',required=True);p.add_argument('--output',required=True);args=p.parse_args()
    target=Path(args.target).resolve();trial=Path(args.trial).resolve();out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
    assert Path(biopack.__file__).resolve().is_relative_to(target)
    specs=list(catalog());assert len(specs)==81
    assert len([obligations(s) for s in specs])==81
    with contextlib.redirect_stdout(io.StringIO()):
        assert cli(['evidence','--job',str(trial),'--query','counts','--revision','not-captured','--output',str(out/'evidence.json')])==0
        assert cli(['plan-check','--plan',str(trial/'methods/scanpy_rna_counts_qc/execution-plan.json'),
                    '--interfaces',str(trial/'interface-configuration.json'),
                    '--request','D:/BioPack/paper-knowledge-20261124/data/qc-a.json',
                    '--request','D:/BioPack/paper-knowledge-20261124/data/qc-b.json','--output',str(out/'preflight.json')])==0
    assert not read_json(out/'evidence.json')['hits']
    css=target/'biopack/web/static/style.css'
    assert '#job-contract-evidence{min-width:0;overflow-wrap:anywhere}' in css.read_text(encoding='utf8')
    result={'status':'passed','version':biopack.__version__,'import_path':str(biopack.__file__),'resource_root':str(ROOT),'contracts_resolved':len(specs),
            'two_real_inputs':'passed','wrong_revision_fallback':False,'ui_style_sha256':sha256(css),
            'scope':'isolated wheel install target outside checkout; existing Python dependencies; not a clean OS or container test'}
    write_json(out/'acceptance.json',result);print(result)


if __name__=='__main__':main()
