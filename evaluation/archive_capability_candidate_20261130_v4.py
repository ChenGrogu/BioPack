"""Archive the tested candidate without private state or changing frozen runs."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json,shutil,tomllib,zipfile
ROOT=Path(__file__).resolve().parents[1]


def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    source=Path('D:/BioPack/gpb-capability-study-20261130/engineering-0.8.4rc16');checks=ROOT/'artifacts/gpb-capability-execution-20261130/rc16-release-check-01'
    accepted=json.loads((checks/'acceptance.json').read_text());assert accepted['status']=='passed_engineering_checks'
    version=tomllib.loads((source/'pyproject.toml').read_text())['project']['version'];assert version=='0.8.4rc16'
    module=importlib.util.spec_from_file_location('release_exclusions',ROOT/'scripts/make-release.py');policy=importlib.util.module_from_spec(module);module.loader.exec_module(policy)
    files=[source/n for n in policy.ROOT_FILES if (source/n).is_file()]
    for name in policy.DIRECTORIES:
        files += [p for p in (source/name).rglob('*') if p.is_file() and policy.included(p,source)]
    files=sorted(set(files));manifest={p.relative_to(source).as_posix():digest(p) for p in files}
    out=Path('D:/BioPack/gpb-capability-study-20261130/candidate-source-04');out.mkdir(exist_ok=False)
    archive=out/f'biopack-{version}-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in manifest:z.write(source/name,f'biopack-{version}/'+name)
    with zipfile.ZipFile(archive) as z:
        assert len(z.infolist())==len(manifest)
        for name,h in manifest.items():assert hashlib.sha256(z.read(f'biopack-{version}/'+name)).hexdigest()==h
    wheel=next((checks/'dist').glob('*.whl'));shutil.copyfile(wheel,out/wheel.name)
    (out/'source-manifest.json').write_text(json.dumps(dict(version=version,files=manifest),indent=2),encoding='utf8')
    for name in ('acceptance.json','tests-final.log','tests-source-runtime.log','installed-registration.json'):
        shutil.copyfile(checks/name,out/name)
    install_checks=ROOT/'artifacts/gpb-capability-execution-20261130/rc16-install-check-02'
    for name in ('independent-install.json','installed_catalog.log','installed_version_examples.log'):
        shutil.copyfile(install_checks/name,out/name)
    shutil.copyfile(checks/'independent-install.json',out/'prior-independent-install-failed.json')
    (out/'INSTALL.md').write_text('''# BioPack 0.8.4rc16 工程候选

此包冻结通过949项检查和独立安装的rc16控制程序，在登记前检查环境元数据，防止失败登记覆盖默认方法；保留WSL目录诊断、R/S3函数定位与来源上下文规则。生产网页0.8.3未替换。它不是14方法实验全部完成或论文投稿终稿。

解压源码后可使用 Install-BioPack.cmd / Start-BioPack.cmd（Windows）或 scripts/install.sh / scripts/start-console.sh（Linux）。也可在独立环境安装wheel：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'biopack_rna_atac-0.8.4rc16-py3-none-any.whl[web,agent,mcp]'
.venv/bin/biopack catalog check
.venv/bin/biopack doctor
.venv/bin/biopack web --port 8766 --state-dir ./biopack-preview --connection-file ./biopack-preview/connection.json --open
```

控制端安装/构建需要网络；交付方法镜像离线分析无需模型。使用自己的模型连接配置，包中不含凭据、连接令牌、任务数据库或虚拟环境。网页请用启动器生成的本机授权链接进入。

acceptance.json记录949项软件回归、目录和独立安装检查。目录95个profile均为draft，37个含输入规则，0个完整validated。科学结果、两种容器构建和各运行时状态另存方法证据，不能以本软件测试代替。

源码为候选构建时的精确公共文件快照，source-manifest.json逐文件校验。后续实验补充和最终交付使用新的快照，当前运行及历史失败不被改写。
''',encoding='utf8')
    receipt=dict(status='passed_archive_integrity',created_utc=datetime.now(timezone.utc).isoformat(),version=version,files=len(manifest),source_archive=dict(path=archive.name,sha256=digest(archive),size_bytes=archive.stat().st_size),wheel=dict(path=wheel.name,sha256=digest(out/wheel.name)),source_manifest_sha256=digest(out/'source-manifest.json'),production_deployed=False,scientific_completion='see independent per-method records',private_state_included=False)
    (out/'delivery.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
    (out/'checksums.json').write_text(json.dumps({p.name:digest(p) for p in out.iterdir() if p.is_file()},indent=2),encoding='utf8')
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':main()
