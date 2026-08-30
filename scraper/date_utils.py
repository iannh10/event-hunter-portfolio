"""Compatibility shim for the root-canonical date_utils module."""

from importlib.util import module_from_spec as _module_from_spec
from importlib.util import spec_from_file_location as _spec_from_file_location
from pathlib import Path as _Path

_ROOT = _Path(__file__).resolve().parents[1]
_SOURCE = _ROOT / "date_utils.py"
_SPEC = _spec_from_file_location("_event_hunter_root_date_utils", _SOURCE)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(f"Unable to load root date_utils implementation")
_IMPL = _module_from_spec(_SPEC)
_SPEC.loader.exec_module(_IMPL)
for _name, _value in vars(_IMPL).items():
    if _name not in {"__name__", "__loader__", "__package__", "__spec__", "__file__"}:
        globals()[_name] = _value
