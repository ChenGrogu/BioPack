"""Direct upstream bamCoverage reference, unavailable to the adapter generator."""
import argparse,json,subprocess,os,importlib.metadata
from pathlib import Path
import pysam

def main():
    p=argparse.ArgumentParser();p.add_argument('--request',required=True);p.add_argument('--output',required=True);args=p.parse_args()
    r=json.loads(Path(args.request).read_text());out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    bam=out/'input.bam';bam.symlink_to('/inputs/alignment.bam')
    pysam.index('-@','1',str(bam))
    cmd=['bamCoverage','--bam',str(bam),'--outFileName',str(out/'native.bedGraph'),'--outFileFormat','bedgraph',
         '--binSize',str(r['parameters']['bin_size']),'--numberOfProcessors',str(r['execution']['cpus']),
         '--normalizeUsing','None','--samFlagInclude','3','--samFlagExclude','3844']
    subprocess.run(cmd,check=True)
    (out/'native-version.json').write_text(json.dumps(dict(deepTools=importlib.metadata.version('deepTools'),command=cmd,input_sha256=r['inputs']['alignment']['sha256'],meaning='Unnormalized aligned read overlap; neither extendReads nor ATACshift applied'),indent=2))
    bam.unlink();(out/'input.bam.bai').unlink()

if __name__=='__main__':main()
