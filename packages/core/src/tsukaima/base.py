"""Shared building blocks for the contract models."""

import json
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal, Self
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import url2pathname

from jsonschema import Draft202012Validator, SchemaError
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from referencing import Registry, Resource
from referencing.exceptions import NoSuchResource
from referencing.jsonschema import DRAFT202012

SCHEMA_VERSION = 1
HASH_PREFIX_CHARS = 16

Slug = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")]
Text = Annotated[str, StringConstraints(min_length=1)]
Week = Annotated[str, StringConstraints(pattern=r"^\d{4}-W(0[1-9]|[1-4]\d|5[0-3])$")]
Language = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]+)*$")]
MarkerKind = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]*$")]
MediaType = Annotated[str, StringConstraints(pattern=r"^[a-z]+/[a-z0-9.+-]+$")]
BuiltinVisualKind = Literal["image", "chart", "text"]
BUILTIN_VISUAL_KINDS: tuple[str, ...] = ("image", "chart", "text")
PositiveInt = Annotated[int, Field(gt=0)]


def _check_relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if not path.parts or path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
        raise ValueError(f"path must be relative and stay inside its directory: {value!r}")
    return value


RelativePath = Annotated[str, AfterValidator(_check_relative_path)]


class ContractError(ValueError):
    """A contract file is missing, invalid, or inconsistent with another contract."""


class Contract(BaseModel):
    """Base class for every contract model."""

    model_config = ConfigDict(extra="forbid")

    @classmethod
    def from_file(cls, path: Path) -> Self:
        return cls.model_validate_json(path.read_bytes())


class VersionedContract(Contract):
    """A contract stored as its own file."""

    schema_version: Literal[1]

    @model_validator(mode="before")
    @classmethod
    def _supported_version(cls, data: Any) -> Any:
        if isinstance(data, dict) and "schema_version" in data:
            version = data["schema_version"]
            if type(version) is not int or version != SCHEMA_VERSION:
                raise ValueError(
                    f"unsupported {cls.__name__} schema_version {version!r}; "
                    f"this release of tsukaima supports {SCHEMA_VERSION}"
                )
        return data


def ensure_unique(values: list, label: str) -> None:
    seen = set()
    for value in values:
        if value in seen:
            raise ValueError(f"duplicate {label}: {value!r}")
        seen.add(value)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def check_json_schema(
    schema: dict,
    label: str,
    *,
    base_path: Path | None = None,
    root: Path | None = None,
) -> None:
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise ValueError(f"invalid {label}: {exc.message}") from exc
    if base_path is not None:
        try:
            _ensure_schema_refs(schema, base_path, root or base_path.parent)
        except ValueError as exc:
            raise ValueError(f"invalid {label}: {exc}") from exc


def json_schema_errors(
    schema: dict,
    instance: Any,
    *,
    base_path: Path | None = None,
    root: Path | None = None,
) -> list[str]:
    validator = _schema_validator(schema, base_path=base_path, root=root)
    errors = validator.iter_errors(instance)
    return [f"{e.json_path}: {e.message}" for e in sorted(errors, key=lambda e: e.json_path)]


def resolve_schema(
    schema: dict,
    *,
    base_path: Path | None = None,
    root: Path | None = None,
) -> dict:
    """Return `schema` with local and in-root `$ref` targets expanded."""
    resolved = _resolve_schema_node(
        schema,
        schema,
        base_path,
        root or (base_path.parent if base_path else None),
        {},
        set(),
    )
    if not isinstance(resolved, dict):
        raise ValueError("schema must resolve to an object")
    return resolved


def _schema_validator(
    schema: dict, *, base_path: Path | None, root: Path | None
) -> Draft202012Validator:
    if base_path is None:
        return Draft202012Validator(schema)
    resolved_root = (root or base_path.parent).resolve()
    base = base_path.resolve()
    _ensure_schema_refs(schema, base, resolved_root)
    document = dict(schema)
    document["$id"] = base.as_uri()

    def retrieve(uri: str) -> Resource:
        path = _ref_file(uri, resolved_root)
        contents = read_json(path)
        if not isinstance(contents, dict):
            raise NoSuchResource(ref=uri)
        loaded = dict(contents)
        loaded["$id"] = path.as_uri()
        return DRAFT202012.create_resource(loaded)

    registry = Registry(retrieve=retrieve).with_resource(
        base.as_uri(), DRAFT202012.create_resource(document)
    )
    return Draft202012Validator(document, registry=registry)


def _ensure_schema_refs(
    schema: Any, base_path: Path, root: Path, seen: set[tuple[str, str]] | None = None
) -> None:
    visited = seen if seen is not None else set()
    if isinstance(schema, list):
        for item in schema:
            _ensure_schema_refs(item, base_path, root, visited)
        return
    if not isinstance(schema, dict):
        return
    ref = schema.get("$ref")
    if isinstance(ref, str):
        key = (str(base_path.resolve()), ref)
        if key not in visited:
            visited.add(key)
            target, target_base = _lookup_ref(
                schema_doc=None, ref=ref, base_path=base_path, root=root
            )
            if target_base is None:
                raise ValueError(f"schema $ref {ref} needs a base path")
            _ensure_schema_refs(target, target_base, root, visited)
    for key, value in schema.items():
        if key == "$ref":
            continue
        _ensure_schema_refs(value, base_path, root, visited)


def _lookup_ref(
    *,
    schema_doc: dict | None,
    ref: str,
    base_path: Path | None,
    root: Path | None,
) -> tuple[Any, Path | None]:
    parsed = urlparse(ref)
    if parsed.scheme in {"http", "https"}:
        raise ValueError(f"schema $ref must stay on disk: {ref}")
    if ref.startswith("#"):
        if schema_doc is None:
            if base_path is None:
                raise ValueError(f"schema $ref {ref} needs a base document")
            schema_doc = read_json(base_path)
            if not isinstance(schema_doc, dict):
                raise ValueError(f"schema file {base_path} must contain an object")
        return _pointer(schema_doc, parsed.fragment), base_path
    if base_path is None or root is None:
        raise ValueError(f"schema $ref {ref} needs a base path")
    target_uri = urljoin(base_path.resolve().as_uri(), ref)
    target_path = _ref_file(target_uri, root.resolve())
    document = read_json(target_path)
    fragment = urlparse(target_uri).fragment
    return _pointer(document, fragment), target_path


def _ref_file(uri: str, root: Path) -> Path:
    parsed = urlparse(uri)
    if parsed.scheme not in {"", "file"}:
        raise ValueError(f"schema $ref must stay on disk: {uri}")
    path = Path(url2pathname(unquote(parsed.path))).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"schema $ref leaves {root}: {uri}")
    if not path.is_file():
        raise ValueError(f"schema $ref target is missing: {path}")
    return path


def _pointer(document: Any, fragment: str) -> Any:
    if not fragment:
        return document
    if not fragment.startswith("/"):
        raise ValueError(f"unsupported schema pointer #{fragment}")
    current = document
    for raw in fragment.lstrip("/").split("/"):
        token = unquote(raw).replace("~1", "/").replace("~0", "~")
        if isinstance(current, list):
            current = current[int(token)]
        elif isinstance(current, dict) and token in current:
            current = current[token]
        else:
            raise ValueError(f"schema pointer #{fragment} was not found")
    return current


def _resolve_schema_node(
    node: Any,
    document: dict,
    base_path: Path | None,
    root: Path | None,
    cache: dict[tuple[str, str], Any],
    resolving: set[tuple[str, str]],
) -> Any:
    if isinstance(node, list):
        return [
            _resolve_schema_node(item, document, base_path, root, cache, resolving) for item in node
        ]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if isinstance(ref, str):
        key = (str(base_path.resolve()) if base_path else "", ref)
        if key in cache:
            resolved = cache[key]
        elif key in resolving:
            return {k: v for k, v in node.items() if k != "$ref"}
        else:
            resolving.add(key)
            target, target_base = _lookup_ref(
                schema_doc=document, ref=ref, base_path=base_path, root=root
            )
            target_doc = document
            if target_base is not None and (
                base_path is None or target_base.resolve() != base_path.resolve()
            ):
                loaded = read_json(target_base)
                if not isinstance(loaded, dict):
                    raise ValueError(f"schema file {target_base} must contain an object")
                target_doc = loaded
            resolved = _resolve_schema_node(target, target_doc, target_base, root, cache, resolving)
            resolving.remove(key)
            cache[key] = resolved
        extras = {
            extra_key: _resolve_schema_node(value, document, base_path, root, cache, resolving)
            for extra_key, value in node.items()
            if extra_key != "$ref"
        }
        if extras and isinstance(resolved, dict):
            return {**resolved, **extras}
        return resolved
    return {
        key: _resolve_schema_node(value, document, base_path, root, cache, resolving)
        for key, value in node.items()
    }
