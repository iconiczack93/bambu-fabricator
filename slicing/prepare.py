"""Local-only P1S slicing. No network, credentials, upload, or print commands."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile
import xml.etree.ElementTree as ET

MACHINE = "Bambu Lab P1S 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL X1C"
MATERIALS = {
    "pla-basic": "Bambu PLA Basic @BBL P1S 0.4 nozzle",
    "petg-translucent": "Bambu PETG Translucent @BBL X1C",
    "pla-matte": "Bambu PLA Matte @BBL P1S 0.4 nozzle",
    "petg-basic": "Bambu PETG Basic @BBL X1C",
    "petg-hf": "Bambu PETG HF @BBL P1S 0.4 nozzle",
}
PLATES = {"textured-pei": "Textured PEI Plate", "smooth-pei": "High Temp Plate"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_profile(root, kind, name, chain=()):
    if name in chain:
        raise ValueError("Profile inheritance cycle: " + name)
    path = root / kind / (name + ".json")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    merged = {}
    if data.get("inherits"):
        merged.update(resolve_profile(root, kind, data["inherits"], chain + (name,)))
    for included in data.get("include", []):
        merged.update(resolve_profile(root, kind, included, chain + (name,)))
    merged.update(data)
    merged.pop("inherits", None)
    merged.pop("include", None)
    return merged


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "input", type=Path, help="STL geometry, millimetres; orientation is preserved"
    )
    p.add_argument("--material", required=True, choices=MATERIALS)
    p.add_argument("--plate", required=True, choices=PLATES)
    p.add_argument(
        "--output", required=True, type=Path, help="New job directory (must not exist)"
    )
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument(
        "--slicer",
        type=Path,
        default=Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Bambu Studio"
        / "bambu-studio.exe",
    )
    p.add_argument("--prepare-only", action="store_true")
    p.add_argument("--profiles", type=Path, help="Path to the BBL profiles directory")
    args = p.parse_args()
    args.slicer = args.slicer.resolve()
    args.input = args.input.resolve()
    args.output = args.output.resolve()
    if (
        args.input.suffix.lower() != ".stl"
        or not args.input.is_file()
        or args.input.stat().st_size < 84
    ):
        p.error(
            "Expected a nonempty STL file; use STL to avoid inherited project settings."
        )
    if not args.slicer.is_file() or not 1 <= args.timeout <= 900:
        p.error("Missing slicer or timeout outside 1..900 seconds")
    root = args.profiles or args.slicer.parent / "resources" / "profiles" / "BBL"
    profiles = {
        kind: resolve_profile(root, kind, name)
        for kind, name in [
            ("machine", MACHINE),
            ("process", PROCESS),
            ("filament", MATERIALS[args.material]),
        ]
    }
    if profiles["machine"].get("nozzle_diameter") != ["0.4"]:
        raise ValueError("Unexpected installed nozzle profile")
    if MACHINE not in profiles["filament"].get("compatible_printers", []):
        raise ValueError(
            "Installed material profile does not list this P1S as compatible"
        )
    profiles["process"]["curr_bed_type"] = PLATES[args.plate]
    args.output.mkdir(parents=True, exist_ok=False)
    files = {}
    for kind, data in profiles.items():
        files[kind] = args.output / (kind + ".json")
        files[kind].write_text(json.dumps(data, indent=2), encoding="utf-8")
    artifact = args.output / "review.3mf"
    command = [
        str(args.slicer),
        "--load-settings",
        str(files["machine"]) + ";" + str(files["process"]),
        "--load-filaments",
        str(files["filament"]),
        "--curr-bed-type",
        PLATES[args.plate],
        "--arrange",
        "1",
        "--slice",
        "0",
        "--debug",
        "2",
        "--export-3mf",
        str(artifact),
        str(args.input),
    ]
    receipt = {
        "status": "prepared",
        "input": args.input.name,
        "input_sha256": digest(args.input),
        "machine": MACHINE,
        "process": PROCESS,
        "material": MATERIALS[args.material],
        "plate": PLATES[args.plate],
        "slicer": args.slicer.name,
        "profile_sha256": {k: digest(v) for k, v in files.items()},
        "review_required": True,
        "review_actions": [],
        "print_submitted": False,
    }
    started = time.monotonic()
    try:
        if not args.prepare_only:
            with (
                (args.output / "stdout.log").open("wb") as out,
                (args.output / "stderr.log").open("wb") as err,
            ):
                result = subprocess.run(
                    command,
                    cwd=args.slicer.parent,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    timeout=args.timeout,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            receipt["exit_code"] = result.returncode
            if result.returncode:
                raise RuntimeError("Slicer exited with code " + str(result.returncode))
            if not artifact.is_file() or not zipfile.is_zipfile(artifact):
                raise RuntimeError(
                    "Slicer returned without a valid 3MF; do not treat exit zero as slicing success"
                )
            with zipfile.ZipFile(artifact) as z:
                if z.testzip() is not None:
                    raise RuntimeError("3MF failed archive integrity check")
                gcode = [
                    n
                    for n in z.namelist()
                    if n.endswith(".gcode") and z.getinfo(n).file_size > 0
                ]
                if not gcode:
                    raise RuntimeError("3MF contains no nonempty G-code plate")
                actual = json.loads(z.read("Metadata/project_settings.config"))
                expected = {
                    "printer_settings_id": MACHINE,
                    "nozzle_diameter": ["0.4"],
                    "print_settings_id": PROCESS,
                    "curr_bed_type": PLATES[args.plate],
                    "filament_settings_id": [MATERIALS[args.material]],
                }
                if any(actual.get(k) != v for k, v in expected.items()):
                    raise RuntimeError(
                        "Exported 3MF settings differ from requested settings"
                    )
                nozzle_types = actual.get("nozzle_type")
                if nozzle_types is not None and (
                    not isinstance(nozzle_types, list)
                    or not nozzle_types
                    or any(n != "stainless_steel" for n in nozzle_types)
                ):
                    raise RuntimeError(
                        "Exported nozzle material differs from the expected stainless steel profile"
                    )
                receipt["nozzle_type"] = nozzle_types
                if nozzle_types is None:
                    receipt["review_actions"] = [
                        "No nozzle material in export. Check the installed nozzle before printing."
                    ]
                info = ET.fromstring(z.read("Metadata/slice_info.config"))
                plates = []
                for plate in info.findall("plate"):
                    metadata = {
                        e.get("key"): e.get("value") for e in plate.findall("metadata")
                    }
                    if metadata.get("outside") != "false":
                        raise RuntimeError(
                            "Could not verify model lies within build area"
                        )
                    plates.append(
                        {
                            "metadata": metadata,
                            "warnings": [e.attrib for e in plate.findall("warning")],
                        }
                    )
                receipt["plates"] = plates
                if not plates:
                    raise RuntimeError("3MF contains no plate review metadata")
                if any(
                    w.get("msg") == "bed_temperature_too_high_than_filament"
                    for plate in plates
                    for w in plate["warnings"]
                ):
                    receipt["review_actions"] += [
                        "Enclosure ventilation: Bambu warns of possible nozzle clogging with this filament and heated bed in a closed enclosure. Open the front door and/or remove the upper glass before printing, as directed by Bambu Studio."
                    ]
                    receipt["warning_source"] = (
                        "https://github.com/bambulab/BambuStudio/blob/master/src/slic3r/GUI/Plater.cpp"
                    )
            receipt.update(
                status="sliced_needs_review",
                artifact=artifact.name,
                artifact_sha256=digest(artifact),
                gcode_entries=gcode,
            )
    except (
        RuntimeError,
        subprocess.TimeoutExpired,
        OSError,
        ValueError,
        KeyError,
        zipfile.BadZipFile,
        ET.ParseError,
    ) as exc:
        receipt.update(status="failed", error=str(exc))
    receipt["elapsed_seconds"] = round(time.monotonic() - started, 2)
    (args.output / "receipt.json").write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": receipt["status"],
                "receipt": str(args.output / "receipt.json"),
                "error": receipt.get("error"),
            }
        )
    )
    return 1 if receipt["status"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
