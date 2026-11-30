"""Independent original MACS3 CLI; no adapter or BioPack imports."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while b:=f.read(8*1024**2):h.update(b)
    return h.hexdigest()


def main(request,bam,output):
    req=json.loads(request.read_text());output.mkdir(exist_ok=True,parents=True)
    assert digest(bam)==req['inputs']['alignment']['sha256']
    version=subprocess.check_output(['macs3','--version'],text=True).strip();assert version=='macs3 3.0.3',version
    params=req['parameters']
    cmd=['macs3','callpeak','-t',str(bam),'-f','BAMPE','-g',str(params['effective_genome_size']),'-q',str(params['qvalue']),'--keep-dup','all','-n','native','--outdir',str(output)]
    # Native BAMPE uses measured fragment spans; no insertion-site shifts or
    # single-end extension. The producer already removed duplicates.
    with (output/'macs3.log').open('w') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    peaks=output/'native_peaks.narrowPeak';assert peaks.is_file()
    (output/'receipt.json').write_text(json.dumps(dict(status='passed',version=version,command=cmd,request_sha256=digest(request),input_sha256=digest(bam),
        reference_script_sha256=digest(__file__),native_peaks_sha256=digest(peaks),peak_count=sum(1 for x in peaks.read_text().splitlines() if x.strip()),
        scope='Independent native execution before adapter generation; not yet a fidelity comparison. Full declared primary nuclear alignment domain.'),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('request',type=Path);p.add_argument('bam',type=Path);p.add_argument('output',type=Path);a=p.parse_args();main(a.request,a.bam,a.output)
