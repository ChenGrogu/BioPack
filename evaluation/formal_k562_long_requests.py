"""Separate longer-budget development inputs; no change to heldout GM requests."""
from pathlib import Path
import copy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.validation import validate_inputs


def main():
    study=Path('D:/BioPack/formal-study-20261125')
    out=study/'macs3-k562-reference-selection-02';out.mkdir(exist_ok=False)
    rows=[]
    for name in ['ENCFF128WZG','ENCFF534DCE']:
        original=study/'bulk-atac-requests-02'/(name+'.json')
        old=read_json(original);new=copy.deepcopy(old);new['execution']['timeout_seconds']=7200
        check=copy.deepcopy(new);check['execution']['timeout_seconds']=old['execution']['timeout_seconds']
        require(check==old,'E_PROTOCOL','Only the explicitly declared development wall budget may change')
        p=out/(name+'.json');write_json(p,new);_,loaded=validate_inputs(new,out);del loaded
        rows.append(dict(file_id=name,request=str(p),request_sha256=sha256(p),status='passed',
                         original_request=str(original),original_request_sha256=sha256(original),
                         changed_fields=['execution.timeout_seconds']))
    write_json(out/'report.json',dict(status='passed',runs=rows,driver_sha256=sha256(__file__),
        reason='First complete K562 native fit reached the original3600s bound; new explicit7200s development budget retains the whole BAM, method and scientific settings.',
        previous_failure='macs3-streamed-original-references-01',formal_heldout=False,scientific_code_changed=False,
        new_independent_datasets=0,analysis_status='not_run'))


if __name__=='__main__':main()
