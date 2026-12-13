# Poly Haven MCP

Find a texture, compare its preview with another candidate and download the exact maps you need. This independent [MCP](https://modelcontextprotocol.io/) server talks to [Poly Haven](https://polyhaven.com) over HTTPS. No API key, Blender plug-in, Unreal project or listening port required.

## Run with uv

Install [uv](https://docs.astral.sh/uv/), then run:

```sh
git clone https://github.com/UgurInanc12/Poly-Haven-MCP.git
cd Poly-Haven-MCP
uv sync --locked --no-dev
```

Register a **stdio** server in your MCP client. Use absolute paths on your machine, not the example paths below. The server waits for MCP messages, so there is no interactive prompt.

```json
{
  "mcpServers": {
    "polyhaven": {
      "command": "uv",
      "args": ["--directory", "/path/to/Poly-Haven-MCP", "run", "--locked", "--no-dev", "server.py"],
      "env": {"POLYHAVEN_DIR": "/path/to/asset-library"}
    }
  }
}
```

For Hermes, use `hermes mcp add polyhaven --command /absolute/path/to/.venv/bin/python --args /absolute/path/to/server.py` and then `hermes mcp test polyhaven`. On Windows use `.venv/Scripts/python.exe`. Without `POLYHAVEN_DIR`, files go in `assets/` beside `server.py`. Use a dedicated, trusted local folder, not a game engine auto-import directory.

## Example: a wood tabletop

Ask your client: *Find wood table textures on Poly Haven. Show two previews. Tell me the size of the 1k base color, DirectX normal and roughness maps before saving anything.*

| Tool | Example arguments |
| --- | --- |
| `search_assets` | `{"query":"wood table","kind":"textures","limit":5}` |
| `preview_asset` | `{"asset_id":"wood_table_001"}` returns an inline JPEG |
| `get_asset_details` | `{"asset_id":"wood_table_001"}` includes original metadata and source |
| `list_files` | `{"asset_id":"wood_table_001","resolution":"1k"}` |
| `download_asset` | `{"asset_id":"wood_table_001","selections":["Diffuse/1k/jpg","nor_dx/1k/jpg","Rough/1k/jpg"]}` |
| `verify_asset` | Use the same ID and selections to compare local bytes with upstream |
| `list_local_assets` | `{}` lists asset folders offline, not proof of completeness |

Search accepts `all`, `textures`, `models` and `hdris`, with an optional exact `category`. Use `offset` and `limit` (up to 50) to page through results. Preserve ID and selection case. For models try `ArmChair_01` with `gltf/1k/gltf`; for lighting try `sunset_jhbcentral` with `hdri/1k/hdr`. Use the live file list as the authority. Choose `nor_gl` for OpenGL or `nor_dx` for DirectX where available. Files are not converted, imported or executed.

## Storage and trust

Use a filesystem that supports hard links, such as NTFS or ext4. The downloader accepts direct `dl.polyhaven.org/file/ph-assets/` links with simple ASCII paths only. Some auxiliary files with encoded names may be listed but rejected at download time.

- Only `download_asset` writes assets. Keep client approval enabled. Each call accepts up to 24 selections for one asset. The manifest byte budget includes dependencies and cache hits. Default: 256 MiB. Raise `max_bytes` explicitly for larger sets (8 GiB maximum).
- The client cannot specify arbitrary download URLs or output paths. Size and MD5 check transfer integrity, not authenticity. Treat downloaded projects and external metadata as untrusted. Never enable embedded scripts solely on the basis of a checksum.
- Metadata may be cached for up to five minutes. Earlier successful downloads can remain if a later file fails. Run `verify_asset` before import; move aside any damaged local file before downloading it again. The server does not delete your library.

## Development

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

Set `POLYHAVEN_LIVE=1` to also run a real stdio client against Poly Haven. It fetches catalog metadata, a preview and a 1k JPEG into a temporary test library. The default tests do not require a network connection.

## License and credits

Code: [MIT](LICENSE). Assets come from [Poly Haven](https://polyhaven.com) under [CC0](https://polyhaven.com/license). Follow the [live API conditions](https://polyhaven.com/our-api) and show Poly Haven as the source in downstream interfaces. This project is not affiliated with or endorsed by Poly Haven.
