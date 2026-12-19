"""Local stdio MCP: local slice preparation.

No printer mutation, upload, temperature, motion or print-start tool exists.
Subprocess commands are fixed argument lists, never shell commands.
"""

from pathlib import Path
from typing import Literal, Any
import json
import os
import subprocess
import sys
import uuid

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations


ROOT = Path(__file__).resolve().parents[1]
mcp = FastMCP(
    "Bambu Fabricator",
    instructions="Offline slicing. Physical printing requires separate human review and is not exposed.",
)


def run_script(script, args, timeout):
    try:
        # Child scripts never read user input. Inheriting stdio MCP's input
        # handle on Windows can stall subprocess creation/communication.
        result = subprocess.run(
            [sys.executable, str(ROOT / script), *args],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        # Only parse the structured receipt. Never return child stderr or raw logs.
        receipt = json.loads(result.stdout.strip().splitlines()[-1])
        return result.returncode, receipt
    except (subprocess.TimeoutExpired, OSError, ValueError, IndexError):
        raise RuntimeError(
            "Local operation failed or timed out; inspect local setup"
        ) from None


def input_stl(path):
    candidate = (ROOT / path).resolve()
    try:
        relative = candidate.relative_to(ROOT)
    except ValueError:
        raise ValueError(
            "STL must be inside project outputs, work or projects"
        ) from None
    if not relative.parts or relative.parts[0] not in ("outputs", "work", "projects"):
        raise ValueError("STL must be inside project outputs, work or projects")
    if candidate.suffix.lower() != ".stl" or not candidate.is_file():
        raise ValueError("Expected an existing STL file")
    return candidate


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, openWorldHint=False
    )
)
def prepare_slice(
    stl_path: str,
    material: Literal[
        "pla-basic", "pla-matte", "petg-basic", "petg-hf", "petg-translucent"
    ],
    plate: Literal["textured-pei", "smooth-pei"],
    run_slicer: bool = False,
) -> dict[str, Any]:
    """Create local P1S 0.4 mm profiles/receipt; optionally slice to review 3MF. Never uploads or prints.

    STL must be inside this project's outputs, work or projects directory.
    Material and plate must reflect the intended physical setup.
    """
    source = input_stl(stl_path)
    output = ROOT / "work/mcp-jobs" / uuid.uuid4().hex
    args = [
        str(source),
        "--material",
        material,
        "--plate",
        plate,
        "--output",
        str(output),
        "--timeout",
        "180",
    ]
    if not run_slicer:
        args.append("--prepare-only")
    code, result = run_script("slicing/prepare.py", args, 195)
    return {
        "status": result.get("status", "failed"),
        "operation_ok": code == 0,
        "receipt": str(output / "receipt.json"),
        "review_required": True,
        "print_submitted": False,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
