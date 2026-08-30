"""Compatibility shim for the root-canonical run module."""

from importlib.util import module_from_spec as _module_from_spec
from importlib.util import spec_from_file_location as _spec_from_file_location
from pathlib import Path as _Path

_ROOT = _Path(__file__).resolve().parents[1]
_SOURCE = _ROOT / "run.py"
_SPEC = _spec_from_file_location("_event_hunter_root_run", _SOURCE)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(f"Unable to load root run implementation")
_IMPL = _module_from_spec(_SPEC)
_SPEC.loader.exec_module(_IMPL)
for _name, _value in vars(_IMPL).items():
    if _name not in {"__name__", "__loader__", "__package__", "__spec__", "__file__"}:
        globals()[_name] = _value

if __name__ == "__main__":
    import runpy as _runpy
    _runpy.run_path(str(_ROOT / "run.py"), run_name="__main__")
