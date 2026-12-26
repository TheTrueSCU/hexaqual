"""Unit tests for pure-stdlib PEP 562 lazy export helpers."""

from __future__ import annotations

import pytest

from hexaqual.utils.lazy_exports import get_lazy_dir, resolve_lazy_export


def test_resolve_lazy_export_submodule_and_caching() -> None:
    """Verify resolving a submodule returns it and caches it in namespace."""
    namespace: dict[str, object] = {}
    exports: dict[str, tuple[str, str | None]] = {"json_mod": ("json", None)}

    loaded = resolve_lazy_export("json_mod", exports, "pkg.test", namespace)
    assert loaded.__name__ == "json"
    assert namespace["json_mod"] is loaded


def test_resolve_lazy_export_attribute_and_caching() -> None:
    """Verify resolving a module attribute returns it and caches it in namespace."""
    namespace: dict[str, object] = {}
    exports: dict[str, tuple[str, str | None]] = {"dumps": ("json", "dumps")}

    loaded = resolve_lazy_export("dumps", exports, "pkg.test", namespace)
    assert callable(loaded)
    assert namespace["dumps"] is loaded


def test_resolve_lazy_export_unknown_raises_attribute_error() -> None:
    """Verify unknown attribute names raise AttributeError naming the module."""
    with pytest.raises(AttributeError, match=r"module 'pkg\.test' has no attribute 'missing'"):
        resolve_lazy_export("missing", {}, "pkg.test", {})


def test_get_lazy_dir_includes_globals_and_exports() -> None:
    """Verify get_lazy_dir returns sorted union of namespace and lazy exports."""
    result = get_lazy_dir({"b_export": ("json", None)}, {"a_local": 1})
    assert result == ["a_local", "b_export"]


def test_adapters_testing_lazy_dir_and_getattr() -> None:
    """Verify hexaqual.adapters.testing exposes lazy exports via __dir__ and __getattr__."""
    from hexaqual.adapters import testing

    names = dir(testing)
    assert "SplitViewNarrator" in names
    assert "WebNarrator" in names
    assert testing.SplitViewNarrator is not None
    with pytest.raises(AttributeError, match="no attribute 'does_not_exist'"):
        _ = testing.does_not_exist
