"""Standalone accepted-bundle execution and public Linux CLI infrastructure check."""
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

ORIGIN=Path(__file__).resolve().parents[1]
SOURCE=ORIGIN/'.development/gpb-0.8.4rc3'
sys.path.insert(0,str(SOURCE));os.environ['BIOPACK_ROOT']=str(SOURCE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.validation import validate_inputs,validate_output
from biopack.registry import register_bundle
from evaluation.experiment_judge import native_bulk
from evaluation.formal_portable_launcher_checks import stop_owned


def main():
    out=ORIGIN/'artifacts/gpb-next-stage-20261129/portable-check-01';out.mkdir(exist_ok=False)
    record=dict(status='running',human_activity='not_run',runs=[],driver_sha256=sha256(__file__))
    save=lambda:write_json(out/'report.json',record);save()
    try:
        # Only the CLI support is mirrored; public target adapters are absent.
        packet=Path('D:/BioPack/human-linux-20261129-01');cli=out/'human-cli';cli.mkdir()
        shutil.copyfile(packet/'workbench.py',cli/'workbench.py');shutil.copytree(packet/'common/runtime',cli/'common/runtime');shutil.copytree(packet/'support',cli/'support')
        with process.runtime_session():
            cmd=['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec','python3','-B',process.linux_path(cli/'workbench.py'),'--help']
            with (out/'human-cli-linux.log').open('wb') as log:result=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=90)
            require(result.returncode==0,'E_CLI','Linux public CLI failed')
            record['human_support_check']=dict(status='passed_cli_import_only',external_clean_host='not_run',
                analysis=False,journal_started=False,helper_sha256=sha256(cli/'workbench.py'));save()
            bundle=Path('D:/BioPack/gpb-next-stage-20261129/glmgampoi-dtype-recovery-03/bundle.json')
            m=read_json(bundle);record['bundle_sha256']=sha256(bundle)
            files=read_json(bundle.parent/'checksums.json')
            for name,h in files.items():require(sha256(bundle.parent/name)==h,'E_CHECKSUM','Delivered file changed')
            record['delivered_checksums']=dict(status='passed',files=len(files));save()
            stage=out/'glm-launch';stage.mkdir()
            for name in ('bundle.json','run.py'):shutil.copyfile(bundle.parent/name,stage/name)
            tmp=stage/'tmp';tmp.mkdir()
            request=ORIGIN/'artifacts/gpb-core-completion-20261129/glmgampoi-native-qualification-01/inputs/bottomly_21_mice/request.json'
            dest=out/'glm-result'
            cmd=['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec','env','TMPDIR='+process.linux_path(tmp),
                'python3',process.linux_path(stage/'run.py'),'--bundle',process.linux_path(stage/'bundle.json'),
                '--request',process.linux_path(request),'--runtime','docker','--output',process.linux_path(dest)]
            tick=time.monotonic()
            with (out/'glm-launch.log').open('wb') as log:
                child=process.Popen(cmd,stdout=log,stderr=process.STDOUT)
                try:code=child.wait(timeout=read_json(request)['execution']['timeout_seconds']+180)
                except process.TimeoutExpired:
                    child.kill();child.wait();record['cleanup']=stop_owned(tmp);raise
            require(code==0,'E_EXECUTION','Portable launch failed')
            req=read_json(request);_,loaded=validate_inputs(req,request.parent);result=read_json(dest/'result.json')
            require(result['status']=='passed','E_EXECUTION','No successful analysis');validate_output(req,loaded,result['outputs']['core'],dest)
            ref=ORIGIN/'artifacts/gpb-prospective-20261129/selection-01/references/glmgampoi/bottomly_21_mice'
            comparison=native_bulk(dest,ref,{'effect':'lfc','statistic':'f_statistic','pvalue':'pval','padj':'adj_pval'})
            record['runs'].append(dict(status='passed',kind='real_full_input_standalone_docker',request_sha256=sha256(request),
                result_sha256=sha256(dest/'result.json'),comparison=comparison,elapsed_seconds=time.monotonic()-tick,
                scope='Linux launcher through selected WSL, E metadata mirror and existing immutable Docker image; not an external cold machine'))
            record['registration']=register_bundle(bundle)
            record.update(status='passed',bundle=str(bundle))
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_CHECK'),error=str(exc))
    save();print(record['status'],flush=True)


if __name__=='__main__':main()
