"""Start or reconnect to the packaged loopback workbench without Electron."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import quote


def request(root, stop=False):
    info = json.loads((root / "connection.json").read_text(encoding="utf-8"))
    match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})", info["url"])
    if not match or not 1024 <= int(match[1]) <= 65535 or Path(info["data_dir"]).resolve() != root:
        raise RuntimeError("本地服务地址或工作目录不匹配，已停止。")
    client = http.client.HTTPConnection("127.0.0.1", int(match[1]), timeout=3)
    try:
        client.request("POST" if stop else "GET", "/api/desktop/" + ("stop" if stop else "status"),
                       headers={"Authorization": "Bearer " + info["token"]})
        response = client.getresponse()
        if response.status == 409:
            raise RuntimeError("有任务或写入正在进行，服务保持运行。请等待任务完成。")
        if response.status != 200:
            raise RuntimeError("本地服务拒绝连接，请检查数据目录的 connection.json。")
        status = json.loads(response.read())
        if not stop and (status["kind"] != "biopack-desktop-service" or
                         Path(status["data_dir"]).resolve() != root or not status["queue_alive"]):
            raise RuntimeError("工作台状态异常，请检查 service.log。")
        return info
    finally:
        client.close()


def probe(root):
    try:
        return request(root)
    except (FileNotFoundError, ConnectionRefusedError, ConnectionResetError, TimeoutError,
            http.client.RemoteDisconnected):
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("open", "stop", "serve"))
    args = parser.parse_args()
    root = Path(os.environ.get("BIOPACK_DESKTOP_DATA_DIR") or
                Path(os.environ["LOCALAPPDATA"]) / "BioPack").resolve()
    info = probe(root)
    if args.action == "stop":
        if info:
            request(root, stop=True)
            print("已请求停止空闲的本地服务。")
        else:
            print("本地服务未运行。")
        return
    if not info:
        root.mkdir(parents=True, exist_ok=True)
        base = Path(__file__).resolve().parent
        paths = [base / "python", base / "git" / "cmd",
                 Path(os.environ["LOCALAPPDATA"]) / "Programs/DockerDesktop/resources/bin",
                 Path(os.environ["ProgramFiles"]) / "Docker/Docker/resources/bin"]
        env = dict(os.environ, PATH=os.pathsep.join([str(p) for p in paths if p.is_dir()] + [os.environ["PATH"]]),
                   PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1")
        with (root / "service.log").open("ab") as log:
            child = subprocess.Popen([sys.executable, "-B", "-m", "biopack.desktop_service",
                                      "--data-dir", str(root)], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                     stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        deadline = time.monotonic() + 90
        while not (info := probe(root)):
            if time.monotonic() >= deadline or (child.poll() is not None and time.monotonic() > deadline - 80):
                raise RuntimeError(f"启动失败，请查看 {root / 'service.log'}")
            time.sleep(.35)
    print("BioPack 本地网页服务已就绪。关闭网页后任务仍会继续。")
    if args.action == "open":
        os.startfile(info["url"] + "/workbench.html#token=" + quote(info["token"], safe=""))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError, http.client.HTTPException) as error:
        print("BioPack:", error, file=sys.stderr)
        sys.exit(1)
