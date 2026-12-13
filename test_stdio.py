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


async def exercise(root: Path, live: bool):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("server.py"))],
        env={"POLYHAVEN_DIR": str(root)},
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        assert {tool.name for tool in (await client.list_tools()).tools} == TOOLS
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
            result = await client.call_tool(tool, {**args, "selections": [key]})
            assert not result.isError, result.content
            file = result.structuredContent["selections"][key]["files"][0]
            assert file["status"] == status and Path(file["path"]).is_relative_to(root)
        assert (await client.call_tool("list_local_assets", {})).structuredContent["total"] == 1


def test_stdio(tmp_path):
    asyncio.run(exercise(tmp_path, False))


@pytest.mark.skipif(os.getenv("POLYHAVEN_LIVE") != "1", reason="requires Poly Haven API")
def test_live(tmp_path):
    asyncio.run(exercise(tmp_path, True))
