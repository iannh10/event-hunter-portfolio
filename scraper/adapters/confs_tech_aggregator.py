"""Compatibility shim for the root-canonical adapters.confs_tech_aggregator module."""

from importlib import import_module as _import_module
from importlib.util import module_from_spec as _module_from_spec
from importlib.util import spec_from_file_location as _spec_from_file_location
from pathlib import Path as _Path
import sys as _sys

_ROOT = _Path(__file__).resolve().parents[2]
_PACKAGE = "_event_hunter_root_adapters"
if _PACKAGE not in _sys.modules:
    _SPEC = _spec_from_file_location(
        _PACKAGE, _ROOT / "adapters" / "__init__.py",
        submodule_search_locations=[str(_ROOT / "adapters")],
    )
    if _SPEC is None or _SPEC.loader is None:
        raise ImportError("Unable to load root adapters package")
    _IMPL_PACKAGE = _module_from_spec(_SPEC)
    _sys.modules[_PACKAGE] = _IMPL_PACKAGE
    _SPEC.loader.exec_module(_IMPL_PACKAGE)
_IMPL = _import_module(f"{_PACKAGE}.confs_tech_aggregator")
for _name, _value in vars(_IMPL).items():
    if not _name.startswith("__"):
        globals()[_name] = _value
