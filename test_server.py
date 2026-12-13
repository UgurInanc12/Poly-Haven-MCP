import pytest


def fixture_files(path):
    return {
        "gltf": {
            "1k": {
                "gltf": {
                    "size": 10,
                    "url": "main",
                    "md5": "a" * 32,
                    "include": {"mesh.bin": {"size": 5, "url": "child", "md5": "b" * 32}},
                }
            }
        },
        "colorchart": {"size": 30, "url": "chart", "md5": "c" * 32},
    }


def test_options(monkeypatch):
    import server

    monkeypatch.setattr(server, "fetch", fixture_files)
    files = server.list_files("chair")["items"]
    assert {f["selection"]: f["bytes"] for f in files} == {"gltf/1k/gltf": 15, "colorchart": 30}


def test_budget_includes_dependencies(monkeypatch):
    import server

    monkeypatch.setattr(server, "fetch", fixture_files)
    with pytest.raises(ValueError, match="budget"):
        server.download_asset("chair", ["gltf/1k/gltf"], max_bytes=14)


def test_no_partial_write_for_invalid_selection(monkeypatch):
    import server

    monkeypatch.setattr(server, "fetch", fixture_files)
    with pytest.raises(ValueError, match="selection"):
        server.download_asset("chair", ["colorchart", "unknown"])


def test_preview_rejects_non_image(monkeypatch):
    import httpx

    import server

    monkeypatch.setattr(server, "request", lambda url: httpx.Response(200, content=b"oops"))
    with pytest.raises(ValueError, match="preview"):
        server.preview_asset("chair")


def test_empty_page(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, "ROOT", tmp_path)
    assert server.list_local_assets()["items"] == []
