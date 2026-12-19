import os
from pathlib import Path

import pytest

import server
from test_server import fixture_files


@pytest.fixture
def projects(tmp_path, monkeypatch):
    roots = [tmp_path / "root-a", tmp_path / "root-b"]
    projects = [root / name for root, name in zip(roots, ("first", "second"))]
    for project in projects:
        project.mkdir(parents=True)
    monkeypatch.setenv("POLYHAVEN_PROJECT_ROOTS", os.pathsep.join(map(str, roots)))
    monkeypatch.setattr(server, "fetch", fixture_files)
    return roots, projects


@pytest.mark.parametrize(
    ("api", "cache_call"),
    [("download_asset", "store"), ("verify_asset", "verify")],
)
def test_download_and_verify_route_to_project(api, cache_call, projects, tmp_path, monkeypatch):
    _, (first, second) = projects
    default = tmp_path / "default"
    default.mkdir()
    monkeypatch.setattr(server, "ROOT", default)
    calls = []

    def fake(root, asset_id, selection, file):
        calls.append((Path(root).resolve(), asset_id, selection))
        return {"files": []}

    monkeypatch.setattr(server, cache_call, fake)
    for project in (first, second):
        result = getattr(server, api)("chair", ["colorchart"], project_dir=str(project))
        assert result["selections"] == {"colorchart": {"files": []}}
    getattr(server, api)("chair", ["colorchart"])

    assert calls == [
        ((first / "PolyHaven").resolve(), "chair", "colorchart"),
        ((second / "PolyHaven").resolve(), "chair", "colorchart"),
        (default.resolve(), "chair", "colorchart"),
    ]


def test_list_local_assets_isolated_by_project(projects, tmp_path, monkeypatch):
    _, (first, second) = projects
    for project, name in ((first, "first-only"), (second, "second-only")):
        (project / "PolyHaven" / name).mkdir(parents=True)
    default = tmp_path / "default"
    (default / "default-only").mkdir(parents=True)
    monkeypatch.setattr(server, "ROOT", default)

    def items(**kwargs):
        return [
            (item["id"], Path(item["path"]).resolve())
            for item in server.list_local_assets(**kwargs)["items"]
        ]

    assert items(project_dir=str(first)) == [
        ("first-only", (first / "PolyHaven" / "first-only").resolve())
    ]
    assert items(project_dir=str(second)) == [
        ("second-only", (second / "PolyHaven" / "second-only").resolve())
    ]
    assert items() == [("default-only", (default / "default-only").resolve())]


def test_project_roots_are_read_dynamically(tmp_path, monkeypatch):
    root_a, root_b = tmp_path / "root-a", tmp_path / "root-b"
    project_a, project_b = root_a / "a", root_b / "b"
    (project_a / "PolyHaven" / "asset-a").mkdir(parents=True)
    (project_b / "PolyHaven" / "asset-b").mkdir(parents=True)

    def ids(project):
        result = server.list_local_assets(project_dir=str(project))
        return [item["id"] for item in result["items"]]

    monkeypatch.setenv("POLYHAVEN_PROJECT_ROOTS", str(root_a))
    assert ids(project_a) == ["asset-a"]
    with pytest.raises(ValueError):
        ids(project_b)

    monkeypatch.setenv("POLYHAVEN_PROJECT_ROOTS", os.pathsep.join((str(root_a), str(root_b))))
    assert ids(project_b) == ["asset-b"]

    monkeypatch.setenv("POLYHAVEN_PROJECT_ROOTS", str(root_b))
    with pytest.raises(ValueError):
        ids(project_a)


@pytest.mark.parametrize("api", ["download_asset", "verify_asset", "list_local_assets"])
@pytest.mark.parametrize("case", ["outside", "relative", "traversal", "missing", "file", "unset"])
def test_rejects_invalid_project_dirs(api, case, projects, tmp_path, monkeypatch):
    roots, (first, _) = projects
    outside = tmp_path / f"{roots[0].name}-outside"
    outside.mkdir()
    missing = roots[0] / "missing"
    not_dir = roots[0] / "file"
    not_dir.write_text("not a directory", encoding="utf-8")

    if case == "outside":
        project_dir = str(outside)
    elif case == "relative":
        monkeypatch.chdir(first.parent)
        project_dir = first.name
    elif case == "traversal":
        project_dir = str(roots[0] / ".." / outside.name)
    elif case == "missing":
        project_dir = str(missing)
    elif case == "file":
        project_dir = str(not_dir)
    else:
        project_dir = str(first)
        monkeypatch.delenv("POLYHAVEN_PROJECT_ROOTS", raising=False)

    def no_cache_call(*args, **kwargs):
        raise AssertionError("cache accessed for rejected project_dir")

    monkeypatch.setattr(server, "store", no_cache_call)
    monkeypatch.setattr(server, "verify", no_cache_call)
    with pytest.raises(ValueError):
        if api == "list_local_assets":
            server.list_local_assets(project_dir=project_dir)
        else:
            getattr(server, api)("chair", ["colorchart"], project_dir=project_dir)


def test_rejects_redirected_library(projects, tmp_path):
    _, (first, _) = projects
    target = tmp_path / "elsewhere"
    target.mkdir()
    link = first / "PolyHaven"
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="link"):
        server.list_local_assets(project_dir=str(first))
