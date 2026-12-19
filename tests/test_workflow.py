import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import trimesh
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def run(script, *args, cwd):
    return subprocess.run(
        [sys.executable, ROOT / script, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
    )


async def check_mcp():
    server = StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "integration/server.py")]
    )
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        tools = (await session.list_tools()).tools
        assert [tool.name for tool in tools] == ["prepare_slice"]
        assert tools[0].inputSchema["properties"]["run_slicer"]["default"] is False


class Workflow(unittest.TestCase):
    def test_mcp_contract(self):
        asyncio.run(asyncio.wait_for(check_mcp(), timeout=30))

    def test_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run("examples/stencil.py", cwd=tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            mesh = trimesh.load_mesh(Path(tmp) / "work/stencil.stl")
            self.assertTrue(mesh.is_volume)
            self.assertEqual(mesh.body_count, 1)
            self.assertEqual(mesh.extents.round(2).tolist(), [247, 215, 1])
            self.assertNotEqual(
                run("examples/stencil.py", "--tab", "30", cwd=tmp).returncode, 0
            )

    def test_review_rejects_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "review.3mf"
            artifact.write_bytes(b"example")
            receipt = Path(tmp) / "receipt.json"
            receipt.write_text(
                json.dumps(
                    dict(
                        status="sliced_needs_review",
                        print_submitted=False,
                        artifact=artifact.name,
                        artifact_sha256=hashlib.sha256(
                            artifact.read_bytes()
                        ).hexdigest(),
                        machine="test",
                        material="test",
                        plate="test",
                    )
                )
            )
            self.assertEqual(
                run("integration/review.py", receipt, cwd=tmp).returncode, 0
            )
            artifact.write_bytes(b"changed")
            self.assertIn(
                "Artifact changed",
                run("integration/review.py", receipt, cwd=tmp).stderr,
            )
