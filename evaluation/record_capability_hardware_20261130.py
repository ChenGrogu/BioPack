"""Read-only runtime snapshot; no analysis, host reconfiguration or peak claims."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from biopack import process


def decode(raw):
    # WSL emits localized UTF-16 diagnostics on Windows while its Linux stdout
    # is UTF-8. Keep both original byte streams as the authoritative evidence.
    return raw.decode('utf-16-le' if b'\0' in raw[:100] else 'utf-8',errors='replace')


def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/hardware-snapshot-02'
    out.mkdir(exist_ok=False)
    distribution=process.wsl_distribution()
    assert distribution=='BioPack-Annotation-20261125'
    prefix=['wsl.exe','--distribution',distribution,'--user','biopack','--exec']
    commands={'linux_cpu':prefix+['lscpu','--json'],
        'linux_memory':prefix+['cat','/proc/meminfo'],
        'linux_kernel':prefix+['uname','-srmo'],
        'docker_version':['docker','version','--format','{{json .}}']}
    records={}
    for name,command in commands.items():
        result=process.run(command,capture_output=True,timeout=30)
        for stream in ('stdout','stderr'):
            (out/(name+'.'+stream)).write_bytes(getattr(result,stream))
        records[name]=dict(argv=command,returncode=result.returncode,
            stdout=decode(result.stdout),stderr=decode(result.stderr))
    report=dict(status='recorded_host_snapshot' if all(r['returncode']==0 for r in records.values()) else 'partial',
        created_utc=datetime.now(timezone.utc).isoformat(),records=records,
        scope='Snapshot during ongoing analysis, not per-job peaks. Selected runs use CPU regardless of detected GPUs.',
        earlier_snapshot='hardware-snapshot-01/runtime.json retained; text-mode stderr decoding failed for localized WSL diagnostics',
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'checksums.json').write_text(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()},indent=2)+'\n',encoding='utf8')
    print(report['status'])


if __name__=='__main__':main()
