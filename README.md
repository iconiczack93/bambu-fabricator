![Bambu Fabricator • From a prompt to a sliced 3MF](assets/banner.png)

[![Checks](https://github.com/iconiczack93/bambu-fabricator/actions/workflows/checks.yml/badge.svg)](https://github.com/iconiczack93/bambu-fabricator/actions/workflows/checks.yml) &nbsp; **[Run the demo](#run-the-demo)** · **[Connect an agent](#connect-an-agent)** · **[Read the receipt](#read-the-receipt)**

I wanted to tell my coding agent *“put a tab on the other side so I can lift it with both hands”* and get a file I could actually open in Bambu Studio.

**Bambu Fabricator** handles the stretch between a model and the print button. Your agent writes or edits the geometry. Fabricator runs Bambu Studio locally, checks the sliced 3MF against your settings and hands it back for review. You decide when to print.

## One small change, all the way through

<table>
<tr><td width="35%" align="center"><img src="assets/stencil.svg" alt="Mint square stencil with two grip tabs and six openings forming a steaming coffee cup" width="270"></td>
<td>

**A stencil you can lift straight up**

A second grip makes a difference when you're trying to lift a stencil without dragging powder across the design. It also pushes the model close to the edge of the build plate.

The [example generator](examples/stencil.py) leaves a gap at the cup handle so its center stays attached. Change the size, grip length or thickness and regenerate both the STL and the SVG.

</td></tr></table>

| Local slice | Overall size | PLA Matte | Studio estimate | Supports |
|---|---|---|---|---|
| P1S · 0.4 mm · textured PEI | 247 × 215 × 1 mm | 50.28 g | 1 h 02 min | None |

These are results from a real offline slice. Physical fit and food contact suitability are untested. Use the SVG as a template on appropriate material for kitchen applications.

## Run the demo

Tested with Python 3.12 and Bambu Studio on Windows. The generator and tests can run without Studio. Slicing uses the installed BBL profiles. No printer login or AI key is required by this code.

~~~powershell
git clone https://github.com/iconiczack93/bambu-fabricator.git
cd bambu-fabricator
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python examples/stencil.py
& $python slicing/prepare.py work/stencil.stl --material pla-matte --plate textured-pei --output work/demo
& $python integration/review.py work/demo/receipt.json --open
~~~

**Try a change.** Run the generator with `--size 180 --tab 20 --thickness 1.2`. It replaces the example STL and SVG. Use a fresh output folder such as `work/demo-2` for each slice and review its receipt.

<details>
<summary><strong>Bring your own STL or change the printer settings</strong></summary>

Use a millimetre STL in the intended orientation. Studio arranges it on the plate. The standalone slice and review scripts use only the Python standard library.

| Setting | Accepted values |
|---|---|
| Machine | Bambu Lab P1S, 0.4 mm, standard 0.20 mm process |
| Material | `pla-basic`, `pla-matte`, `petg-basic`, `petg-hf`, `petg-translucent` |
| Plate | `textured-pei`, `smooth-pei` |
| Custom install | Pass `--slicer` to both commands and optionally `--profiles` to prepare |
| Profiles only | Add `--prepare-only` to skip slicing |

Studio must have the selected compatible preset. If profile resolution fails, check the BBL directory and preset names in [prepare.py](slicing/prepare.py).

</details>

## Connect an agent

For Codex, add this entry to your MCP configuration. Replace both example paths with absolute paths to the clone.

~~~toml
[mcp_servers.bambu_fabricator]
command = "C:/path/to/bambu-fabricator/.venv/Scripts/python.exe"
args = ["C:/path/to/bambu-fabricator/integration/server.py"]
tool_timeout_sec = 210
~~~

Open the repo in your agent, reconnect MCP and try this prompt.

> Run examples/stencil.py with a 190 mm square and two 18 mm tabs. Call prepare_slice with work/stencil.stl, pla-matte, textured-pei and run_slicer=true. Read the receipt and tell me the estimated grams, print time and any warnings.

The [stdio server](integration/server.py) exposes one tool, `prepare_slice`. Input files must live under `work/`, `outputs/` or `projects/` inside the clone. By default it only prepares profiles. Each call gets its own directory under `work/mcp-jobs/`.

## Read the receipt

- **prepared** — profiles resolved. No G-code yet.
- **sliced_needs_review** — the archive contains G-code and passed machine, diameter, process, filament, plate and build area checks. Review warnings and confirm the physical setup. Missing nozzle material is flagged for manual review.
- **failed** — inspect the error and local job logs before retrying. Early input or setup errors can stop before a receipt exists.

[Review](integration/review.py) compares the artifact's SHA-256 with the local receipt before opening it. Keep the receipt with its original 3MF. This detects changed files when the receipt is trusted.

### Scope and privacy

This release covers one filament per job. Photo conversion, AMS mapping, camera access and live monitoring are outside this repo. The tools have no print or upload command. Your agent and Bambu Studio have their own network settings. Keep local jobs private because logs and exports can contain paths and model data.

Run `python -m unittest discover -s tests -v` to check geometry, MCP discovery and rejection of a changed artifact. CI runs these checks without Studio or a printer.

Independent community project. Unaffiliated with Bambu Lab.
