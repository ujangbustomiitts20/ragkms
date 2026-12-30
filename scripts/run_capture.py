"""Cleanly start fresh backend (:8000) & frontend (:3001), run capture_manual_screenshots.py, and stop both cleanly."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]


def free_ports(ports: set[int]) -> None:
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            for conn in proc.net_connections(kind="inet"):
                if conn.laddr and conn.laddr.port in ports and conn.status == psutil.CONN_LISTEN:
                    proc.terminate()
        except Exception:
            pass
    time.sleep(1.0)


def wait_http(url: str, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    with httpx.Client(trust_env=False, timeout=2.0) as client:
        while time.time() < deadline:
            try:
                r = client.get(url)
                if r.status_code < 500:
                    return
            except Exception:
                pass
            time.sleep(0.5)
    raise RuntimeError(f"Service did not become ready at {url}")


def main() -> int:
    free_ports({8000, 3001})

    # Ensure Next.js standalone static assets are copied
    fe_dir = ROOT / "frontend"
    src_static = fe_dir / ".next" / "static"
    dst_static = fe_dir / ".next" / "standalone" / ".next" / "static"
    if src_static.exists():
        if dst_static.exists():
            shutil.rmtree(dst_static)
        shutil.copytree(src_static, dst_static)

    be = subprocess.Popen(
        [str(ROOT / "backend" / ".venv" / "bin" / "uvicorn"), "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(ROOT / "backend"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    fe = subprocess.Popen(
        [str(fe_dir / "node_modules" / ".bin" / "next"), "start", "-H", "127.0.0.1", "-p", "3001"],
        cwd=str(fe_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_http("http://127.0.0.1:8000/api/v1/system/health")
        wait_http("http://127.0.0.1:3001/")
        proc = subprocess.run(
            [str(ROOT / "backend" / ".venv" / "bin" / "python"), str(ROOT / "scripts" / "capture_manual_screenshots.py")],
            check=False,
        )
        return proc.returncode
    finally:
        for p in (fe, be):
            p.terminate()
        for p in (fe, be):
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()


if __name__ == "__main__":
    sys.exit(main())
