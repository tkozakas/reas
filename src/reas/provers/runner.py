import contextlib
import math
import os
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from reas.provers.szs import CONCLUSIVE, mace4_status, parse_status

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

POLL_SECONDS = 0.02


@dataclass
class AtpResult:
    status: str
    seconds: float
    stdout: str


def find_binary(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise SystemExit(
            f"{name} not found on PATH. Install it and add its directory to PATH (see README)."
        )
    return path


def tool_version(name: str) -> str:
    out = subprocess.run(
        [find_binary(name), "--version"], capture_output=True, text=True, check=False
    ).stdout
    return out.splitlines()[0].strip() if out.strip() else ""


def _vampire_cmd(path: Path, mode: str, limit: float) -> list[str]:
    exe = find_binary("vampire")
    seconds = f"{limit:g}"
    if mode == "casc":
        return [exe, "--mode", "casc", "-t", seconds, str(path)]
    if mode == "casc_sat":
        return [exe, "--mode", "portfolio", "--schedule", "casc_sat", "-t", seconds, str(path)]
    if mode == "fmb":
        # Without -updr off Vampire can finish in preprocessing and print no finite model.
        return [exe, "-sa", "fmb", "-updr", "off", "-t", seconds, str(path)]
    raise ValueError(mode)


def _eprover_cmd(path: Path, limit: float) -> list[str]:
    # E's own limit is whole CPU seconds, so the wall-clock kill in _run enforces the real one.
    cmd = [find_binary("eprover"), "--auto", f"--cpu-limit={math.ceil(limit)}", "-s", str(path)]
    # A capped E run ends with ResourceOut instead of being killed by the cluster node.
    if memory := os.environ.get("REAS_E_MEMORY_MB"):
        cmd.append(f"--memory-limit={memory}")
    return cmd


def _spawn(cmd: list[str]) -> subprocess.Popen[str]:
    return subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True
    )


def _kill(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def _is_timeout(status: str, seconds: float, limit: float) -> bool:
    return status not in CONCLUSIVE and seconds >= limit - min(1.0, limit / 10)


def _run(cmd: list[str], limit: float, status_of: Callable[[str], str] = parse_status) -> AtpResult:
    start = time.monotonic()
    proc = _spawn(cmd)
    try:
        out, _ = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        _kill(proc)
        return AtpResult("Timeout", time.monotonic() - start, "")
    seconds = time.monotonic() - start
    status = status_of(out)
    if _is_timeout(status, seconds, limit):
        status = "Timeout"
    return AtpResult(status, seconds, out)


def run_vampire(tptp_path: Path, mode: str, limit: float) -> AtpResult:
    return _run(_vampire_cmd(tptp_path, mode, limit), limit)


def run_vampire_fmb(tptp_path: Path, limit: float) -> AtpResult:
    return _run(_vampire_cmd(tptp_path, "fmb", limit), limit)


def run_mace4(tptp_path: Path, limit: float) -> AtpResult:
    converted = subprocess.run(
        [find_binary("tptp_to_ladr")],
        input=tptp_path.read_text(),
        capture_output=True,
        text=True,
        check=False,
    )
    ladr_path = tptp_path.with_suffix(".in")
    ladr_path.write_text(converted.stdout)
    try:
        cmd = [find_binary("mace4"), "-t", str(math.ceil(limit)), "-f", str(ladr_path)]
        # Mace4 exits on its own limit, so the wall-clock kill only needs a little slack.
        return _run(cmd, limit + 5, mace4_status)
    finally:
        ladr_path.unlink(missing_ok=True)


def run_e(tptp_path: Path, limit: float) -> AtpResult:
    return _run(_eprover_cmd(tptp_path, limit), limit)


def race_vampire(tptp_path: Path, limit: float) -> AtpResult:
    start = time.monotonic()
    procs = [_spawn(_vampire_cmd(tptp_path, m, limit)) for m in ("casc", "casc_sat")]
    outputs: dict[int, str] = {}
    try:
        while True:
            alive = False
            for i, proc in enumerate(procs):
                if proc.poll() is None:
                    alive = True
                    continue
                if i not in outputs:
                    outputs[i] = proc.stdout.read() if proc.stdout else ""
                    status = parse_status(outputs[i])
                    if status in CONCLUSIVE:
                        return AtpResult(status, time.monotonic() - start, outputs[i])
            if not alive or time.monotonic() - start > limit:
                break
            time.sleep(POLL_SECONDS)
    finally:
        for proc in procs:
            _kill(proc)
            if proc.stdout:
                proc.stdout.close()
    seconds = time.monotonic() - start
    return AtpResult("Timeout" if _is_timeout("", seconds, limit) else "GaveUp", seconds, "")


@contextlib.contextmanager
def with_tptp_file(tptp: str) -> Iterator[Path]:
    fd, name = tempfile.mkstemp(suffix=".p", prefix="vm_")
    path = Path(name)
    with os.fdopen(fd, "w") as f:
        f.write(tptp)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)
