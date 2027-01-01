"""Shared building blocks for the contract models."""

import json
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal, Self

from jsonschema import Draft202012Validator, SchemaError
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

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


def check_json_schema(schema: dict, label: str) -> None:
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise ValueError(f"invalid {label}: {exc.message}") from exc


def json_schema_errors(schema: dict, instance: Any) -> list[str]:
    errors = Draft202012Validator(schema).iter_errors(instance)
    return [f"{e.json_path}: {e.message}" for e in sorted(errors, key=lambda e: e.json_path)]
