import hashlib
import re
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

import httpx

from catalog import HEADERS

_BASE = "https://dl.polyhaven.org/file/ph-assets/"
_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{kind}{n}" for kind in ("COM", "LPT") for n in range(10)
}


def _status(path, file):
    if not path.exists():
        return "missing"
    if not path.is_file():
        raise ValueError(f"Not a regular file: {path}")
    if path.stat().st_size != file["size"]:
        return "corrupt"
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "md5").hexdigest()
    return "verified" if digest == file["md5"].lower() else "corrupt"


def verify(root: Path, asset_id: str, selection: str, file: dict) -> dict:
    return _process(root, asset_id, selection, file, None)


def _relative(name):
    if not isinstance(name, str):
        raise TypeError("Expected a relative path")
    for part in name.split("/"):
        if (
            not re.fullmatch(r"[a-zA-Z0-9_(). -]{1,255}", part)
            or part.endswith((".", " "))
            or part.partition(".")[0].rstrip().upper() in _DEVICES
        ):
            raise ValueError(f"Unsafe path: {name!r}")
    return Path(name)


def _filename(item):
    if not isinstance(item, dict):
        raise TypeError("Invalid file entry")
    url, size, md5 = item.get("url"), item.get("size"), item.get("md5")
    if not isinstance(url, str) or not url.startswith(_BASE):
        raise ValueError("Untrusted Poly Haven download URL")
    if (
        type(size) is not int
        or size < 0
        or not isinstance(md5, str)
        or not re.fullmatch(r"[0-9a-fA-F]{32}", md5)
    ):
        raise ValueError("Invalid size or MD5")
    return _relative(url.removeprefix(_BASE)).name


def _paths(root, asset_id, selection, file):
    if not isinstance(file, dict) or not isinstance(file.get("include", {}), dict):
        raise TypeError("Invalid file metadata")
    if not isinstance(asset_id, str) or "/" in asset_id:
        raise ValueError("Invalid asset ID")
    base = root.resolve() / _relative(asset_id) / _relative(selection)
    files = [(base / _filename(file), file)]
    for name, item in file.get("include", {}).items():
        _filename(item)
        files.append((base / _relative(name), item))
    targets = {PureWindowsPath(path.relative_to(base)) for path, _ in files}
    if len(targets) != len(files) or any(targets.intersection(p.parents) for p in targets):
        raise ValueError("Conflicting cache paths")
    for path, _ in files:
        if path.resolve() != path or path.is_symlink():
            raise ValueError(f"Unexpected link in cache: {path}")
    return files


def _download(client, path, item):
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5()
    size = 0
    with client.stream("GET", item["url"]) as response:
        response.raise_for_status()
        with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as output:
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > item["size"]:
                    raise ValueError(f"Oversized download: {path.name}")
                digest.update(chunk)
                output.write(chunk)
            if size != item["size"] or digest.hexdigest() != item["md5"].lower():
                raise ValueError(f"Size or MD5 mismatch: {path.name}")
            output.close()
            path.hardlink_to(output.name)


def store(root: Path, asset_id: str, selection: str, file: dict) -> dict:
    with httpx.Client(
        headers=HEADERS,
        follow_redirects=False,
        trust_env=False,
        timeout=60,
    ) as client:
        return _process(root, asset_id, selection, file, client)


def _process(root, asset_id, selection, file, client):
    entries = []
    try:
        for path, item in _paths(root, asset_id, selection, file):
            status = _status(path, item)
            if client is not None and status == "missing":
                _download(client, path, item)
                status = "downloaded"
            elif client is not None and status == "verified":
                status = "cached"
            entries.append({"path": str(path), "status": status})
    except (httpx.HTTPError, httpx.InvalidURL, OSError, RuntimeError, TypeError) as exc:
        raise ValueError(f"Cache access failed: {exc}") from exc
    return {"files": entries}
