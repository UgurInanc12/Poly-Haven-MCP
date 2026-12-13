import pytest
from pydantic import TypeAdapter, ValidationError


def test_catalog_search(monkeypatch):
    import catalog

    items = {
        "red_oak": {"name": "Red Oak", "type": 1, "categories": ["wood"]},
        "chair": {"name": "Chair", "type": 2, "tags": ["oak"]},
    }
    monkeypatch.setattr(catalog, "fetch", lambda path: items)
    results = catalog.search_assets("Oak RED", "textures", "wood")
    assert [r["id"] for r in results["items"]] == ["red_oak"]
    assert not catalog.search_assets("absent")["items"]


@pytest.mark.parametrize("bad", ["../escape", "a/b", "file?x", "", "x" * 130])
def test_invalid_id(bad):
    from catalog import AssetId

    with pytest.raises(ValidationError):
        TypeAdapter(AssetId).validate_python(bad)
