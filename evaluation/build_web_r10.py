"""Build the Web R10 handoff from a clean source snapshot and the pinned R9 runtime.

Run with Python 3.11+ and uv. The output directory must be new. Neither a
running workbench nor the Python environment used for the build is modified.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
import tarfile
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "BioPack-Web-r10.8"
R9 = ROOT / "dist/BioPack-Web-r9.zip"
R9_SHA = "03d9965e97e97fd46d1b68e6a79c5e71ea3d40e660090196d07c552d95aad1a4"
SITE = "python/Lib/site-packages/"
FILES = (
    "pyproject.toml", "setup.py", "requirements.lock", "README.md", "README.zh-CN.md",
    "AGENTS.md", "config.example.yaml", "agent.config.example.yaml", "agent.api.config.example.yaml",
    "Start-BioPack.cmd", "Install-BioPack.cmd", "scripts/install.ps1", "scripts/install.sh",
    "scripts/start-console.ps1", "scripts/start-console.sh", "scripts/web-local.py",
    "docs/output-semantics.md", "docs/core-interfaces.md", "docs/engineering-release.md",
    "docs/delivery-status.md", "docs/studio-r9-guide.zh-CN.md", "docs/getting-started.md",
    "examples/quickstart-sources.yaml", "examples/method-market/selected-100.json",
    "evaluation/build_web_r10.py", "evaluation/check_remote_ssh.py", "evaluation/check_ssh_password.py",
    "biopack/advisor/data/catalog.json", "biopack/market/published.json", "scripts/import_published_images.py",
    "biopack/advisor/data/dependency-evidence.json", "biopack/conversion/runtime.json",
)
TREES = {
    "biopack": {".py", ".R", ".html", ".css", ".js", ".svg"},
    "agent": {".py", ".json"}, "interfaces": {".yaml"},
    "runtimes": {".md", ".sh"}, "evaluation/tests": {".py"},
    **{name: {".json"} for name in ("tools", "taxonomy", "data_types", "extensions")},
    **{name: {".json", ".h5ad", ".tsv", ".bed", ".yaml"} for name in
       ("task_specs", "examples/fixtures", "examples/irena", "examples/interfaces", "examples/atac-insertions")},
}
PRIVATE = {
    ".codebuddy", ".codebuddy.json", ".workbuddy", ".workbuddy.json", ".codex", ".ssh",
    "auth.json", "connection.json", "model-settings.json", "model-credentials", "token",
    "credentials", "credentials.json", "token.json", "tokens.json", "secrets.json", "accounts.json",
    "node_modules", "venv", "__pycache__", "pyvenv.cfg", "state", "runtime-jobs", "uploads",
    "studio-targets.json", "bundles.json", "installed.json", "core.json", "service.lock", "jobs",
}


def private(name):
    return (name.startswith(".") or name.lower() in PRIVATE
            or name.lower().endswith((".db", ".sqlite", ".sqlite3", ".pyc", ".pyo", ".pem", ".key")))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def snapshot(source):
    paths = {ROOT / name for name in FILES}
    for pattern in ("*r10*.md", "workbuddy.zh-CN.md"):
        paths.update((ROOT / "docs").glob(pattern))
    for tree, suffixes in TREES.items():
        for here, dirs, files in os.walk(ROOT / tree):
            base = Path(here)
            dirs[:] = [d for d in dirs if not private(d) and d != "_resources"
                       and (base / d).resolve() == base / d and not (base / d / "pyvenv.cfg").exists()]
            for name in files:
                if private(name):
                    continue
                if Path(name).suffix in suffixes or (tree == "runtimes" and name.startswith("Dockerfile")):
                    paths.add(base / name)
    for path in sorted(paths):
        if path.resolve() != path or not path.is_file() or any(map(private, path.relative_to(ROOT).parts)):
            raise ValueError(f"Missing or linked source file: {path}")
        dest = source / path.relative_to(ROOT)
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(path, dest)
    return len(paths)


def build_wheel(source, temp, version):
    uv = shutil.which("uv") or ROOT / ".bootstrap/uv.exe"
    # SSH reuses installations by wheel digest. Normalize ZIP timestamps to
    # avoid creating a spurious new deployment when the sources are identical.
    env = dict(os.environ, SOURCE_DATE_EPOCH="315532800")
    subprocess.run([uv, "build", "--quiet", "--wheel", "--python", sys.executable, "--out-dir",
                    temp, source], cwd=temp, env=env, check=True)
    wheel = temp / f"biopack_rna_atac-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            if any(map(private, Path(name).parts)):
                raise ValueError(f"Unexpected private state inside wheel: {name}")
        init = z.read("biopack/__init__.py").decode()
        if not re.search(rf"""__version__\s*=\s*['"]{re.escape(version)}['"]""", init):
            raise ValueError("BioPack version differs from pyproject.toml")
        for name in ("static/studio.html", "static/builds.js", "static/builds.css", "remote.py", "_remote_setup.py", "_remote_python.py",
                     "_ssh_askpass.py", "targets.py", "core_setup.py"):
            z.getinfo("biopack/web/" + name)
        z.getinfo("biopack/_resources/taxonomy/extensions.json")
        for name in ("market/published.json", "market/pull.py", "web/market.py", "web/static/market.js", "web/static/market.css"):
            z.getinfo("biopack/" + name)
    return wheel


def payload_from_r9(outer, payload, wheel, receipt):
    hashes = {}
    with (zipfile.ZipFile(io.BytesIO(outer.read("Web.dat"))) as old, zipfile.ZipFile(wheel) as wh,
          zipfile.ZipFile(payload, "x", zipfile.ZIP_DEFLATED, compresslevel=3) as new):
        def put(name, data):
            if name in hashes:
                raise ValueError(f"Duplicate payload file: {name}")
            hashes[name] = hashlib.sha256(data).hexdigest()
            new.writestr(name, data)

        for name, expected in json.loads(old.read("files.json")).items():
            if name.startswith((SITE + "biopack/", SITE + "biopack_rna_atac-")) or name in {
                "web-release.json", "wheel-receipt.json"
            }:
                continue
            data = old.read(name)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"R9 payload checksum mismatch: {name}")
            if name == "python-packages.json":
                packages = json.loads(data)
                for package in packages:
                    if package["name"] == "biopack-rna-atac":
                        package["version"] = receipt["version"]
                data = json.dumps(packages, indent=2).encode()
            if name == "web-local.py":
                # The old launcher would silently connect the user to a running R9 service.
                anchor = b'    if args.action == "stop":'
                if data.count(anchor) != 1:
                    raise ValueError("Unrecognized R9 launcher")
                guard = f'''    if info and info.get("version") != "{receipt["version"]}":
        raise RuntimeError("当前工作区仍在运行其他版本。请等待任务结束，用原版本的 Stop-BioPack.cmd 停止空闲服务。")
'''
                data = data.replace(anchor, guard.encode() + anchor)
            put(name, data)
        for name in wh.namelist():
            if not name.endswith("/"):
                put(SITE + name, wh.read(name))
        put("web-release.json", json.dumps(receipt, indent=2).encode())
        put("wheel-receipt.json", json.dumps({"file": wheel.name, "sha256": receipt["wheel_sha256"],
                                               "version": receipt["version"]}, indent=2).encode())
        new.writestr("files.json", json.dumps(hashes, indent=2))
    return len(hashes)


def offline_files(dest, source, wheel, wheels, base, version):
    """Build from a trusted, preloaded OS + locked Python/R dependency layer."""
    sys.path.insert(0, str(ROOT))
    from biopack import process
    linux = dest / 'linux-wheels.zip'
    with zipfile.ZipFile(linux, 'x') as z:
        for path in sorted(wheels.glob('*.whl')):
            if path.is_symlink() or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.+-]*\.whl', path.name):
                raise ValueError('Unexpected wheel path')
            z.write(path, path.name)
    if not re.fullmatch(r'[a-z0-9][a-z0-9./:_-]+', base):
        raise ValueError('Invalid dependency image')
    # Allow only the selected wheel and its own build resources into Docker.
    context = source.parent / 'core-input'
    context.mkdir()
    shutil.copyfile(wheel, context / wheel.name)
    with zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            if name.startswith('biopack/_resources/'):
                rel = name.split('/', 2)[2]
                path = context / rel
                if not path.resolve().is_relative_to(context):
                    raise ValueError(name)
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(z.read(name))
    dockerfile = (context/'runtimes/Dockerfile').read_text(encoding='utf8')
    suffix = dockerfile[dockerfile.index('COPY pyproject.toml'):]
    suffix = suffix.replace('RUN pip install --no-deps .',
        f'COPY {wheel.name} /tmp/\nRUN pip install --no-index --no-deps /tmp/{wheel.name} && pip check')
    (context/'Dockerfile').write_text(
        f'FROM {base}\nRUN echo "{sha(source/"requirements.lock")}  /opt/biopack/requirements.lock" | sha256sum -c -\n'
        + suffix, encoding='utf8')
    tag = 'biopack/core:studio-' + uuid.uuid4().hex
    process.run(['docker', 'build', '--network=none', '-t', tag, str(context)], check=True, timeout=1200)
    core = dest / 'linux-core.tar'
    with core.open('xb') as stream:
        process.run(['docker', 'save', tag], stdout=stream, check=True, timeout=1200)
    with tarfile.open(core, 'r:') as tar:
        record, = json.load(tar.extractfile('manifest.json'))
        config = tar.extractfile(record['Config']).read()
        meta = json.loads(config)
        if record['RepoTags'] != [tag] or (meta['os'], meta['architecture']) != ('linux', 'amd64'):
            raise ValueError('Unexpected Docker archive')
        index_id = None
        if 'index.json' in tar.getnames():
            descriptor, = json.load(tar.extractfile('index.json'))['manifests']
            index_id = descriptor['digest']
            # Bind the descriptor chain to the exact linux/amd64 configuration.
            for _ in range(3):
                digest = descriptor['digest']
                if not re.fullmatch('sha256:[0-9a-f]{64}', digest):
                    raise ValueError('Invalid OCI digest')
                raw = tar.extractfile('blobs/sha256/' + digest[7:]).read()
                if 'sha256:' + hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError('Incorrect OCI digest')
                node = json.loads(raw)
                if 'config' in node:
                    if node['config']['digest'] != 'sha256:' + hashlib.sha256(config).hexdigest():
                        raise ValueError('OCI and Docker configurations differ')
                    break
                descriptor, = [d for d in node['manifests'] if d.get('platform', {}).get('os') == 'linux'
                               and d['platform'].get('architecture') == 'amd64']
            else:
                raise ValueError('Unexpected nested OCI descriptors')
    manifest = dest / 'offline.json'
    manifest.write_text(json.dumps(dict(version=version, wheel=sha(wheel), deps=sha(linux), core=sha(core),
                        tag=tag, index_id=index_id, image_id='sha256:' + hashlib.sha256(config).hexdigest()), indent=2), encoding='utf8')
    return manifest, linux, core


def build(out, python_dir=None, wheels=None, base=None):
    if out.exists():
        raise FileExistsError(f"Choose a new output directory: {out}")
    if sha(R9) != R9_SHA:
        raise ValueError("Expected the original verified BioPack-Web-r9.zip")
    out.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        temp = Path(work)
        source, payload = temp / "source", temp / "Web.dat"
        dest = temp / RELEASE
        dest.mkdir()
        count = snapshot(source)
        version = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
        with zipfile.ZipFile(dest / f"{RELEASE}-source.zip", "x", zipfile.ZIP_DEFLATED) as z:
            for path in sorted(source.rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(source))
        wheel = build_wheel(source, temp, version)
        shutil.copyfile(wheel, dest / wheel.name)
        # Keep Linux CPython outside Web.dat and outside the Docker build context.
        runtime = runpy.run_path(str(source / "biopack/web/_remote_python.py"))
        portable = dest / runtime["ARCHIVE"]
        portable.write_bytes(runtime["read_archive"](python_dir or R9.parent))
        receipt = {"release": RELEASE, "version": version, "wheel": wheel.name, "wheel_sha256": sha(wheel),
                   "linux_python": portable.name, "linux_python_sha256": sha(portable),
                   "linux_python_url": runtime["URL"],
                   "base_runtime_archive_sha256": R9_SHA, "source_files": count, "scope": "engineering build"}
        extras = offline_files(dest, source, wheel, wheels, base, version) if wheels else ()
        if extras:
            receipt['offline_sha256'] = sha(extras[0])
        guide = f"""BioPack Web R10.8 · {version} · Windows x64

完整解压 {RELEASE}.zip，双击 Start-BioPack.cmd。保留 Web.dat、.whl 和 cpython-*.tar.gz 文件。
若旧版工作台正在运行，请等任务完成后用旧包的 Stop-BioPack.cmd 停止空闲服务。请保留原数据目录。
侧栏可选择本机目录或已信任的 Linux SSH 服务器。首次连接前请核对服务器主机密钥。
服务器需要 Git 和 Docker Linux 引擎。完整包请保留 offline.json、linux-wheels.zip 和 linux-core.tar。
完整包在 x86_64 Linux（glibc）使用独立 Python 和离线依赖。精简包需要软件源和镜像仓库网络。
本机封装前会校验并按需导入 linux-core.tar。请先启动 Docker Linux 引擎。
左栏「封装记录」可按项目查看历次封装、简要日志和镜像文件。请切换到保存项目的工作区。
在远程工作区选择 Codex Desktop 并保存，可用本机桌面客户端自带引擎处理模型请求。保持本机服务和 SSH 在线，重新连接后请再次保存。
详见 linux-deployment-r10.zh-CN.md。
附带的 CPython 来自 {runtime["URL"]}，许可证见其归档内的 LICENSE.txt 及相关授权文件。
在镜像库的「基础镜像」中打开「下载设置」，选择目录和源。按需下载后可单独导入 Docker。
模型账号、SIF 运行时和转换组件需另行准备。请勿分享 connection.json、令牌或密钥。
从源码安装时，安装说明及示例见 README.md。启动前将 BIOPACK_DEPLOY_WHEEL 设为同版 wheel 的绝对路径。
"""
        (dest / "README.txt").write_text(guide, encoding="utf-8-sig")
        with zipfile.ZipFile(R9) as old, zipfile.ZipFile(dest / f"{RELEASE}.zip", "x") as z:
            files = payload_from_r9(old, payload, wheel, receipt)
            script = old.read("Web.ps1").decode("utf-8-sig")
            startup = f"""$hash = '{sha(payload)}'
if ($Action -in 'open','serve') {{
    $env:BIOPACK_DEPLOY_WHEEL = Join-Path $here '{wheel.name}'
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $env:BIOPACK_DEPLOY_WHEEL).Hash -ne '{sha(wheel)}') {{
        throw '部署文件校验失败，请完整解压同一版本的 ZIP。'
    }}
}}"""
            startup += "\n$env:BIOPACK_OFFLINE_SHA256 = '" + receipt.get('offline_sha256', '') + "'"
            for asset in extras:
                z.write(asset, asset.name)
            script, n = re.subn(r"(?m)^\$hash = '[0-9a-f]{64}'", startup, script)
            if n != 1:
                raise ValueError("Unrecognized Web.ps1")
            z.writestr("Web.ps1", script.encode("utf-8-sig"))
            z.write(payload, payload.name)
            z.write(wheel, wheel.name)
            z.write(portable, portable.name)
            for name in ("Start-BioPack.cmd", "Stop-BioPack.cmd", "Setup-Docker.cmd"):
                z.writestr(name, old.read(name))
            for doc in (source / "docs").glob("*.md"):
                if "r10" in doc.name or doc.name in {"workbuddy.zh-CN.md", "studio-r9-guide.zh-CN.md"}:
                    z.write(doc, doc.name)
                    shutil.copyfile(doc, dest / doc.name)
            z.write(dest / "README.txt", "README.txt")
            z.writestr("web-release.json", json.dumps(receipt, indent=2))
        receipt.update(payload_files=files, payload_sha256=sha(payload))
        (dest / "build.json").write_text(json.dumps(receipt, indent=2), encoding="utf8")
        sums = "".join(f"{sha(p)}  {p.name}\n" for p in sorted(dest.iterdir()))
        (dest / "SHA256SUMS").write_text(sums, encoding="utf8", newline="\n")
        dest.rename(out)
    print(out, json.dumps(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / RELEASE)
    parser.add_argument("--python-dir", type=Path, help="Directory containing the pinned Linux CPython archive")
    parser.add_argument("--offline-wheels", type=Path, help="Complete Linux x86_64 CPython 3.11 wheelhouse")
    parser.add_argument("--base-image", help="Trusted local image ending at the locked Python/R dependencies")
    args = parser.parse_args()
    if bool(args.offline_wheels) != bool(args.base_image):
        parser.error('Specify both --offline-wheels and --base-image')
    build(args.output.resolve(), args.python_dir, args.offline_wheels, args.base_image)
