"""
Scanning Module – thin wrappers around Checkov and Trivy CLI tools.   (OBJ-2)
"""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path


class ScannerExecutionError(RuntimeError):
    """A scanner could not run or returned output that could not be parsed."""


async def _run_json(command: list[str], tool: str, timeout: int = 300) -> dict | list:
    if not shutil.which(command[0]):
        raise ScannerExecutionError(f"{tool} is not installed or not on PATH")
    try:
        proc = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise ScannerExecutionError(f"{tool} exceeded the {timeout}s timeout") from exc
    except OSError as exc:
        raise ScannerExecutionError(f"Unable to start {tool}: {exc}") from exc
    if not stdout.strip():
        if proc.returncode:
            message = stderr.decode(errors="replace").strip()
            raise ScannerExecutionError(f"{tool} exited {proc.returncode}: {message}")
        return {}
    try:
        result = json.loads(stdout)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = stderr.decode(errors="replace").strip()
        raise ScannerExecutionError(f"{tool} returned invalid JSON: {message}") from exc
    # Checkov uses exit code 1 for failed checks; Trivy also uses it with --exit-code.
    if proc.returncode not in (0, 1):
        message = stderr.decode(errors="replace").strip()
        raise ScannerExecutionError(f"{tool} exited {proc.returncode}: {message}")
    if not isinstance(result, dict | list):
        raise ScannerExecutionError(f"{tool} returned unexpected JSON ({type(result).__name__})")
    return result


async def run_checkov(target_dir: Path) -> dict | list:
    """
    Run `checkov -d <target_dir> -o json --quiet` and return parsed JSON.
    Requires checkov to be installed in the Python environment.
    """
    return await _run_json(["checkov", "-d", str(target_dir), "-o", "json", "--quiet"], "Checkov")


async def run_trivy(target_dir: Path) -> dict | list:
    """
    Run `trivy config <target_dir> --format json` and return parsed JSON.
    Requires trivy binary on PATH (install via package manager or Docker).
    """
    return await _run_json(["trivy", "config", str(target_dir), "--format", "json"], "Trivy")
