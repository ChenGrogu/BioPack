"""Complete-input guard around the unchanged featureCounts 2.0.8 adapter."""
import json
import re
import subprocess
from biopack.common import require


def verify_complete_counts(flagstat, assignments):
    """This profile declares proper, primary, mapped, duplicate-free pairs."""
    good=flagstat.get('QC-passed reads',{});bad=flagstat.get('QC-failed reads',{})
    keys=('total','primary','mapped','paired in sequencing','read1','read2','properly paired',
          'secondary','supplementary','duplicates','singletons','with mate mapped to a different chr')
    require(all(type(good.get(k)) is int and good[k]>=0 for k in keys),
            'E_ALIGNMENT_AUDIT','Malformed complete BAM flag audit')
    require(type(bad.get('total')) is int and bad['total']==0,
            'E_ALIGNMENT_AUDIT','QC-failed reads contradict the declared input')
    total=good['total'];pairs=good['read1']
    require(total>0 and pairs==good['read2'] and total==2*pairs and
            all(good[k]==total for k in ('primary','mapped','paired in sequencing','properly paired')) and
            all(good[k]==0 for k in ('secondary','supplementary','duplicates','singletons','with mate mapped to a different chr')),
            'E_ALIGNMENT_AUDIT','Complete BAM flags contradict proper primary same-chromosome pair declaration')
    require(assignments and all(type(v) is int and v>=0 for v in assignments.values()),
            'E_OUTPUT','Malformed native assignment totals')
    observed=sum(assignments.values())
    require(observed==pairs,'E_INCOMPLETE_READ',
            f'Native assignment summary covers {observed} pairs; independent full BAM scan counted {pairs}')
    return dict(expected_pairs=pairs,observed_pairs=observed,total_alignment_records=total)


def version_header(raw):
    # Build/compiler flags in later lines are not guaranteed to be UTF-8.
    # The scientific output is never decoded permissively.
    first=raw.splitlines()[0] if raw.splitlines() else b''
    require(re.fullmatch(rb'samtools [0-9][A-Za-z0-9.+_-]*',first) is not None,
            'E_VERSION','Malformed samtools version header')
    return first.decode('ascii')


def run(request,loaded,output):
    import csv
    import featurecounts_adapter
    command=['samtools','flagstat','-@',str(request['execution']['cpus']),'-O','json',str(loaded['alignment']['path'])]
    with (output/'logs/complete-input-flagstat.log').open('w') as log:
        result=subprocess.run(command,stdout=subprocess.PIPE,stderr=log,text=True,check=True,cwd='/work')
    flagstat=json.loads(result.stdout)
    (output/'complete-input-flagstat.json').write_text(json.dumps(flagstat,indent=2))
    version_result=subprocess.run(['samtools','--version'],capture_output=True,check=True)
    (output/'logs/samtools-version.stdout.bin').write_bytes(version_result.stdout)
    (output/'logs/samtools-version.stderr.bin').write_bytes(version_result.stderr)
    version=version_header(version_result.stdout)
    core,transformations=featurecounts_adapter.run(request,loaded,output)
    with (output/'native-counts.tsv.summary').open() as stream:
        rows=list(csv.reader(stream,delimiter='\t'))
    require(rows and len(rows[0])==2 and all(len(r)==2 for r in rows[1:]),'E_OUTPUT','Invalid assignment summary width')
    require(len({r[0] for r in rows[1:]})==len(rows)-1,'E_OUTPUT','Duplicate assignment status')
    totals={r[0]:int(r[1]) for r in rows[1:]}
    evidence=verify_complete_counts(flagstat,totals)
    (output/'complete-input-check.json').write_text(json.dumps(dict(status='passed',**evidence),indent=2))
    return core,[dict(operation='independent_complete_BAM_flag_audit',software=version,command=command,
                       purpose='Reject incomplete native pair accounting; no count modification or additional filtering',
                       **evidence),*transformations]
