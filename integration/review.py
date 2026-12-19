"""Verify a slice receipt and optionally open its artifact in Bambu Studio.

Opening is not submission. This utility never uploads or starts a print.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def main():
    p = argparse.ArgumentParser()
    p.add_argument("receipt", type=Path)
    p.add_argument(
        "--open", action="store_true", help="Open validated artifact in Bambu Studio UI"
    )
    p.add_argument(
        "--slicer",
        type=Path,
        default=Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Bambu Studio"
        / "bambu-studio.exe",
    )
    args = p.parse_args()
    receipt = json.loads(args.receipt.read_text(encoding="utf-8-sig"))
    if (
        receipt.get("status") != "sliced_needs_review"
        or receipt.get("print_submitted") is not False
    ):
        raise ValueError("Receipt is not a local sliced review artifact")
    if receipt.get("artifact") != "review.3mf":
        raise ValueError("Expected review.3mf next to receipt")
    artifact = args.receipt.resolve().with_name("review.3mf")
    if hashlib.sha256(artifact.read_bytes()).hexdigest() != receipt["artifact_sha256"]:
        raise ValueError("Artifact changed since slicing; re-slice before review")
    result = {
        "state": "verified_for_review",
        "print_submitted": False,
        "artifact": str(artifact),
        "machine": receipt["machine"],
        "material": receipt["material"],
        "plate": receipt["plate"],
        "plates": receipt.get("plates", []),
        "review_actions": receipt.get("review_actions", []),
    }
    if args.open:
        studio = args.slicer.resolve()
        if not studio.is_file():
            raise RuntimeError("Bambu Studio is not installed at the configured path")
        subprocess.Popen([str(studio), str(artifact)], shell=False)
        result["state"] = "studio_launched_for_review"
        result["note"] = (
            "Launch requested; opening and physical submission are not verified"
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
