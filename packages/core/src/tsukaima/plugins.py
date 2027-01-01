"""Load Python code that a topic ships inside its own directory."""

import hashlib
import importlib
import sys
import types
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from pydantic import StringConstraints, TypeAdapter, ValidationError

from tsukaima.base import HASH_PREFIX_CHARS, ContractError

EntryPoint = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)*:[A-Za-z_]\w*$")
]


def _topic_package(topic_dir: Path) -> str:
    """Expose `topic_dir` as a uniquely named package so relative imports work."""
    root = topic_dir.resolve()
    name = "_tsukaima_topic_" + hashlib.sha256(str(root).encode()).hexdigest()[:HASH_PREFIX_CHARS]
    if name not in sys.modules:
        package = types.ModuleType(name)
        package.__path__ = [str(root)]
        sys.modules[name] = package
    return name


def load_function(topic_dir: Path, entry: str) -> Callable[..., Any]:
    """Import the callable named by `entry`, written as `package.module:name`."""
    module_name, attr = entry.split(":")
    try:
        module = importlib.import_module(f"{_topic_package(topic_dir)}.{module_name}")
        function = getattr(module, attr)
    except (ImportError, AttributeError) as exc:
        raise ContractError(f"cannot load {entry}: {exc}") from exc
    if not callable(function):
        raise ContractError(f"cannot load {entry}: it is not callable")
    return function


def validate_result[T](adapter: TypeAdapter[T], result: Any, label: str) -> T:
    """Validate what topic code returned."""
    try:
        return adapter.validate_python(result)
    except ValidationError as exc:
        raise ContractError(f"{label} returned an invalid result: {exc}") from exc


def call_function[T](topic_dir: Path, entry: str, context: Any, adapter: TypeAdapter[T]) -> T:
    """Call the function named by `entry` with `context` and validate its result."""
    function = load_function(topic_dir, entry)
    try:
        result = function(context)
    except Exception as exc:
        raise ContractError(f"{entry} failed: {exc}") from exc
    return validate_result(adapter, result, entry)
