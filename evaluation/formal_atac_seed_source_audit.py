"""Read the pinned installed implementation; never rerun or alter a seed fit."""
from datetime import datetime, timezone
from pathlib import Path
import json
import base64
import sys
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require


def main():
    dest = ROOT/'artifacts/formal-recovery-20261126/atac-seed-source-audit-02'
    dest.mkdir(exist_ok=False)
    seed = dest.parent/'atac-seed-sensitivity-01/analysis/report.json'
    runs = read_json(seed)['runs']
    image = 'sha256:4435a848bd2ff0f2f14307c5e5760437fdc37958baede5eaf70f3d67d5c6eeb8'
    record = dict(status='running_source_inspection', captured_utc=datetime.now(timezone.utc).isoformat(),
                  image_id=image, driver_sha256=sha256(__file__), source_report_sha256=sha256(seed),
                  new_scientific_fits=0, frozen_experiment_changes=False, provenance=[], commands=[])
    write_json(dest/'report.json', record)
    for row in runs:
        path=Path(row['output'])/'provenance.json'; prov=read_json(path)
        require(prov['image']==image, 'E_IMAGE', 'Unexpected seed-study image')
        helper='signac.R' if 'signac' in row['method'] else 'snap.py'
        expected=prov['adapter_auxiliary_sha256']['helpers/'+helper]
        record['provenance'].append(dict(path=str(path), sha256=sha256(path),
            method=row['method'], seed=prov['requested_resources']['seed'], helper_sha256=expected))
    # Only inspect installed code. No data mounts, scientific fit, task credentials
    # or inherited host environment enter these small read-only containers.
    r_code='''cat("Signac=",as.character(packageVersion("Signac")),"\\nirlba=",as.character(packageVersion("irlba")),"\\n",sep="")
cat("BEGIN RunSVD.default\\n"); dput(getS3method("RunSVD","default",envir=asNamespace("Signac")))
cat("BEGIN irlba\\n"); dput(irlba::irlba)
'''
    py_code='''import inspect, importlib.metadata, snapatac2.tools._embedding as m
print("snapatac2="+importlib.metadata.version("snapatac2"))
print(inspect.getsource(m))
'''
    with process.runtime_session():
        helper_code='import pathlib,base64,json; print(json.dumps({n:base64.b64encode((pathlib.Path("/opt/biopack/helpers")/n).read_bytes()).decode() for n in ("signac.R","snap.py")}))'
        for executable, code, filename in [('python',helper_code,'executed-helpers.json'),('Rscript',r_code,'installed-signac-irlba.R'),('/opt/snap-env/bin/python',py_code,'installed-snapatac2.py')]:
            args=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
                  '--cpus','1','--memory','2048m','--cap-drop','ALL','--security-opt','no-new-privileges',
                  '--tmpfs','/tmp:rw,size=64m','--entrypoint',executable,image,
                  '-e' if executable=='Rscript' else '-c',code]
            result=process.run(args,capture_output=True,text=True,timeout=120)
            (dest/filename).write_text(result.stdout,encoding='utf8')
            (dest/(filename+'.stderr')).write_text(result.stderr,encoding='utf8')
            record['commands'].append(dict(argv=args,returncode=result.returncode,output=filename,sha256=sha256(dest/filename)))
            write_json(dest/'report.json',record)
            require(result.returncode==0,'E_SOURCE','Installed source inspection failed')
    for name, content in read_json(dest/'executed-helpers.json').items():
        target=dest/name;target.write_bytes(base64.b64decode(content))
        expected={r['helper_sha256'] for r in record['provenance'] if ('signac' in r['method'])==name.startswith('signac')}
        require(expected=={sha256(target)},'E_SOURCE','Fixed-image helper differs from actual run provenance')
    source_dir=dest/'upstream';source_dir.mkdir()
    urls={
        'signac-1.14.0.R':'https://raw.githubusercontent.com/stuart-lab/signac/1.14.0/R/dimension_reduction.R',
        'snapatac2-v2.8.0.py':'https://raw.githubusercontent.com/scverse/SnapATAC2/v2.8.0/snapatac2-python/python/snapatac2/tools/_embedding.py',
        'snapatac2-tree.json':'https://api.github.com/repos/scverse/SnapATAC2/git/trees/v2.8.0?recursive=1'}
    record['upstream']=[]
    for name,url in urls.items():
        req=urllib.request.Request(url,headers={'User-Agent':'BioPack-source-audit'})
        with urllib.request.urlopen(req,timeout=45) as response: content=response.read()
        p=source_dir/name;p.write_bytes(content)
        record['upstream'].append(dict(url=url,file=name,sha256=sha256(p)))
    tree=read_json(source_dir/'snapatac2-tree.json')
    record['snapatac2_tag_commit']=tree['sha']
    record['rust_source_candidates']=[x['path'] for x in tree['tree'] if x['path'].endswith('.rs') and any(t in x['path'] for t in ('embedding','spectral'))]
    record['status']='source_captured_pending_interpretation'
    write_json(dest/'report.json',record)
    print(json.dumps(dict(output=str(dest),status=record['status'],rust_source_candidates=record['rust_source_candidates'])))


if __name__=='__main__':main()
