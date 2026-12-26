"""Run the print worker in a separate process and collect its result."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from ..paths import resource_root


class PrintError(RuntimeError):
    pass


@dataclass
class PrintJob:
    html: Path
    pdf: Path
    page: tuple[float, float]
    margins: tuple[float, float, float, float]


def worker_command(job_file: Path) -> list[str]:
    if getattr(sys, "frozen", False):  # packaged app re-invokes itself as the worker
        return [sys.executable, "--print-worker", str(job_file)]
    return [sys.executable, "-m", "app.render.print_worker", str(job_file)]


def print_html(jobs: list[PrintJob], work_dir: Path, timeout_s: int = 300) -> dict:
    """Print every job with QtWebEngine. Raises PrintError on failure."""
    job_file = work_dir / "print-jobs.json"
    result_file = work_dir / "print-result.json"
    job_file.write_text(json.dumps({
        "jobs": [{"html": str(j.html), "pdf": str(j.pdf), "page": list(j.page), "margins": list(j.margins)}
                 for j in jobs],
        "result": str(result_file), "timeout_s": timeout_s}), encoding="utf-8")
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env["PYTHONPATH"] = str(resource_root()) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(worker_command(job_file), cwd=str(resource_root()), env=env,
                          capture_output=True, text=True, timeout=timeout_s + 60)
    if not result_file.exists():
        raise PrintError("The page renderer stopped unexpectedly.\n" + (proc.stderr or "")[-2000:])
    result = json.loads(result_file.read_text(encoding="utf-8"))
    if not result.get("ok"):
        raise PrintError(result.get("error") or "Printing failed.")
    missing = [str(j.pdf) for j in jobs if not j.pdf.exists()]
    if missing:
        raise PrintError("Expected output was not produced: " + ", ".join(missing))
    return result
