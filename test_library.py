import hashlib

import httpx
import pytest

import library

BASE = "https://dl.polyhaven.org/file/ph-assets/"
SELECTION = "gltf/1k/gltf"


def leaf(name="model.gltf", data=b"abc"):
    return {"url": BASE + name, "size": len(data), "md5": hashlib.md5(data).hexdigest()}


def test_verify_is_read_only(tmp_path):

    path = tmp_path / "rock" / SELECTION / "model.gltf"
    for data, status in [(None, "missing"), (b"abc", "verified"), (b"bad", "corrupt")]:
        if data is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        result = library.verify(tmp_path, "rock", SELECTION, leaf())
        assert result["files"] == [{"path": str(path), "status": status}]
        if data is None:
            assert not path.parent.exists()


@pytest.fixture(autouse=True)
def requests(monkeypatch):
    calls = []

    def respond(self, request):
        calls.append(request)
        return httpx.Response(200, content=b"abc")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    return calls


def test_store_gltf_once(tmp_path, requests):
    file = leaf("models/model.gltf")
    file["include"] = {"textures/map.jpg": leaf("original.jpg")}
    base = tmp_path / "rock" / SELECTION
    paths = [base / "model.gltf", base / "textures/map.jpg"]
    for action, status in [
        (library.store, "downloaded"),
        (library.store, "cached"),
        (library.verify, "verified"),
    ]:
        result = action(tmp_path, "rock", SELECTION, file)
        assert result["files"] == [{"path": str(p), "status": status} for p in paths]
        assert all(p.read_bytes() == b"abc" for p in paths)
    assert [str(r.url) for r in requests] == [file["url"], BASE + "original.jpg"]
    assert all("Poly-Haven-MCP" in r.headers["user-agent"] for r in requests)


@pytest.mark.parametrize("data", [b"ab", b"abcd", b"xyz"])
def test_bad_download_never_published(tmp_path, data):
    with pytest.raises(ValueError):
        library.store(tmp_path, "rock", SELECTION, leaf(data=data))
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


def test_redirect_not_followed(tmp_path, monkeypatch):
    calls = []

    def redirect(self, request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "https://example.com/"})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", redirect)
    with pytest.raises(ValueError):
        library.store(tmp_path, "rock", SELECTION, leaf())
    assert len(calls) == 1
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


@pytest.mark.parametrize(
    "url",
    [
        "http://dl.polyhaven.org/file/ph-assets/a",
        "https://dl.polyhaven.org.other/file/ph-assets/a",
        BASE + "../a",
        BASE + "%2e%2e/a",
        BASE + "a%2fb",
        BASE + "a?query",
        BASE + "CON.jpg",
    ],
)
def test_reject_untrusted_url(tmp_path, url, requests):
    with pytest.raises(ValueError):
        library.verify(tmp_path, "rock", SELECTION, dict(leaf(), url=url))
    assert not requests


@pytest.mark.parametrize(
    "name",
    [
        "../a",
        "C:/a",
        "a\\b",
        "a:b",
        "dir/NUL.txt",
        "com¹.bin",
        "a.",
        "a ",
        "/a",
        "a//b",
        "a*",
        "MODEL.GLTF",
    ],
)
def test_preflight_dependencies(tmp_path, name):
    with pytest.raises(ValueError):
        library.verify(tmp_path, "rock", SELECTION, dict(leaf(), include={name: leaf()}))


@pytest.mark.parametrize(
    "bad", [{"size": True}, {"size": -1}, {"md5": "x"}, {"include": []}, {"url": None}]
)
def test_invalid_metadata(tmp_path, bad):
    with pytest.raises(ValueError):
        library.verify(tmp_path, "rock", SELECTION, leaf() | bad)


@pytest.mark.parametrize(
    "asset, selection", [("../rock", SELECTION), ("a/b", SELECTION), ("rock", "../jpg")]
)
def test_unsafe_layout(tmp_path, asset, selection):
    with pytest.raises(ValueError):
        library.verify(tmp_path, asset, selection, leaf())


def test_corrupt_file_left_intact(tmp_path, requests):
    target = tmp_path / "rock" / SELECTION / "model.gltf"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"bad")
    assert library.store(tmp_path, "rock", SELECTION, leaf())["files"][0]["status"] == "corrupt"
    assert target.read_bytes() == b"bad"
    assert not requests


def test_reject_link_escape(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = cache / "rock"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        import _winapi

        _winapi.CreateJunction(str(outside), str(link))
    with pytest.raises(ValueError):
        library.verify(cache, "rock", SELECTION, leaf())


def test_non_file_target(tmp_path):
    (tmp_path / "rock" / SELECTION / "model.gltf").mkdir(parents=True)
    with pytest.raises(ValueError):
        library.verify(tmp_path, "rock", SELECTION, leaf())


def test_concurrent_file_not_replaced(tmp_path, monkeypatch):
    target = tmp_path / "rock" / SELECTION / "model.gltf"

    def race(self, request):
        target.write_bytes(b"existing")
        return httpx.Response(200, content=b"abc")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", race)
    with pytest.raises(ValueError):
        library.store(tmp_path, "rock", SELECTION, leaf())
    assert list(target.parent.iterdir()) == [target]
    assert target.read_bytes() == b"existing"


def test_dependency_cannot_be_a_parent_file(tmp_path, requests):
    file = dict(leaf(), include={"model.gltf/map.jpg": leaf("map.jpg")})
    with pytest.raises(ValueError):
        library.store(tmp_path, "rock", SELECTION, file)
    assert not requests


def test_oversized_stream_stops_immediately(tmp_path, monkeypatch):
    def chunks():
        yield b"abcd"
        pytest.fail("read past declared size")

    def respond(self, request):
        return httpx.Response(200, content=chunks())

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    with pytest.raises(ValueError):
        library.store(tmp_path, "rock", SELECTION, leaf())
    assert not any(p.is_file() for p in tmp_path.rglob("*"))
