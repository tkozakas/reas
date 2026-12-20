import re
import shutil
import subprocess
import textwrap
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reas.checking.result import CheckResult
from reas.checking.whitelist import check_whitelist, strip_fences
from reas.fol.lean import PROOF_PLACEHOLDER
from reas.provers.runner import find_binary, tool_version

if TYPE_CHECKING:
    from reas.config import Settings

ERROR_LINE = re.compile(r"proof\.lean:(\d+):\d+: error")
PLATFORM = re.compile(r", [^,]+-[^,]+-[^,]+(?=, commit)")


@dataclass(frozen=True)
class LeanRun:
    ok: bool
    output: str
    seconds: float
    timed_out: bool


def find_lean() -> str:
    return find_binary("lean")


def lean_available() -> bool:
    return shutil.which("lean") is not None


def lean_version() -> str:
    # The platform names the machine, not the tool, so it stays out of the record.
    return PLATFORM.sub("", tool_version("lean"))


def build_file(lean_statement: str, block: str) -> str:
    body = textwrap.indent(textwrap.dedent(strip_fences(block)).strip("\n"), "  ")
    return lean_statement.replace(PROOF_PLACEHOLDER, body)


def run_lean(source: str, name: str, settings: Settings) -> LeanRun:
    start = time.monotonic()
    settings.lean_out_dir.mkdir(parents=True, exist_ok=True)
    path = settings.lean_out_dir / f"{re.sub(r'[^A-Za-z0-9_]', '_', name)}.lean"
    path.write_text(source)
    try:
        proc = subprocess.run(
            [find_lean(), str(path)],
            capture_output=True,
            text=True,
            timeout=settings.check_timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        message = f"Lean did not finish within {settings.check_timeout} seconds."
        return LeanRun(ok=False, output=message, seconds=_since(start), timed_out=True)
    out = (proc.stdout + proc.stderr).replace(str(path), "proof.lean")
    ok = (
        proc.returncode == 0
        and ERROR_LINE.search(out) is None
        and "declaration uses `sorry`" not in out
    )
    return LeanRun(ok=ok, output=out, seconds=_since(start), timed_out=False)


def check_proof(
    formula_id: str,
    lean_statement: str,
    block: str,
    settings: Settings,
    attempt: int | str = 0,
) -> CheckResult:
    start = time.monotonic()
    rejection = check_whitelist(block)
    if rejection:
        return CheckResult(ok=False, category="whitelist", message=rejection, seconds=_since(start))
    run = run_lean(build_file(lean_statement, block), f"{formula_id}_{attempt}", settings)
    seconds = _since(start)
    if run.timed_out:
        return CheckResult(ok=False, category="timeout", message=run.output, seconds=seconds)
    if run.ok:
        return CheckResult(ok=True, category="ok", message=run.output, seconds=seconds)
    out = run.output
    if re.search(r"error: (unexpected|expected)\b", out):
        category = "syntax"
    elif "unsolved goals" in out:
        category = "unsolved"
    else:
        category = "type"
    return CheckResult(ok=False, category=category, message=out.strip(), seconds=seconds)


def _since(start: float) -> float:
    return time.monotonic() - start
