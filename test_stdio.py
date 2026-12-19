"""Exercise the MCP transport. Live checks are opt-in and use a temporary library."""

import asyncio
import base64
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

TOOLS = {
    "search_assets",
    "preview_asset",
    "get_asset_details",
    "list_files",
    "download_asset",
    "verify_asset",
    "list_local_assets",
}


async def exercise(root: Path, live: bool, *, legacy: bool = False):
    project = root / "Project with spaces"
    project.mkdir()
    fallback = root / "fallback"
    env = {"POLYHAVEN_DIR": str(fallback)}
    if legacy:
        (fallback / "old_asset").mkdir(parents=True)
    else:
        env["POLYHAVEN_PROJECT_ROOTS"] = str(root)
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("server.py"))],
        env=env,
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools = {t.name: t.inputSchema for t in (await client.list_tools()).tools}
        assert set(tools) == TOOLS
        for name in ("download_asset", "verify_asset", "list_local_assets"):
            assert "project_dir" in tools[name]["properties"]
            assert "project_dir" not in tools[name].get("required", [])
        local = {"project_dir": str(project)}
        if legacy:
            library = await client.call_tool("list_local_assets", {})
            assert library.structuredContent["items"][0]["id"] == "old_asset"
            assert (await client.call_tool("list_local_assets", local)).isError
            return
        assert (await client.call_tool("list_local_assets", local)).structuredContent["total"] == 0
        assert not (project / "PolyHaven").exists()
        rejected = await client.call_tool("list_local_assets", {"project_dir": str(root.parent)})
        assert rejected.isError
        invalid = await client.call_tool("get_asset_details", {"asset_id": "../bad"})
        assert invalid.isError
        assert (await client.call_tool("list_local_assets", {})).structuredContent["total"] == 0
        if not live:
            return
        args = {"asset_id": "wood_table_001"}
        search = await client.call_tool(
            "search_assets", {"query": "wood_table_001", "kind": "textures"}
        )
        assert search.structuredContent["items"][0]["id"] == args["asset_id"]
        info = await client.call_tool("get_asset_details", args)
        assert info.structuredContent["info"]["type"] == 1
        image = (await client.call_tool("preview_asset", args)).content[0]
        assert image.mimeType == "image/jpeg" and base64.b64decode(image.data).startswith(
            b"\xff\xd8"
        )
        options = await client.call_tool("list_files", {**args, "resolution": "1k"})
        key = "Diffuse/1k/jpg"
        assert key in {f["selection"] for f in options.structuredContent["items"]}
        for tool, status in [
            ("download_asset", "downloaded"),
            ("download_asset", "cached"),
            ("verify_asset", "verified"),
        ]:
            result = await client.call_tool(tool, {**args, **local, "selections": [key]})
            assert not result.isError, result.content
            file = result.structuredContent["selections"][key]["files"][0]
            assert file["status"] == status and Path(file["path"]).is_relative_to(
                project / "PolyHaven"
            )
        assert (await client.call_tool("list_local_assets", local)).structuredContent["total"] == 1
        assert (await client.call_tool("list_local_assets", {})).structuredContent["total"] == 0


def test_legacy_library(tmp_path):
    asyncio.run(exercise(tmp_path, False, legacy=True))


def test_stdio(tmp_path):
    asyncio.run(exercise(tmp_path, False))


@pytest.mark.skipif(os.getenv("POLYHAVEN_LIVE") != "1", reason="requires Poly Haven API")
def test_live(tmp_path):
    asyncio.run(exercise(tmp_path, True))
