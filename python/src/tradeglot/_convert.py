"""Between JSON and the generated dataclasses. Unknown fields are ignored, so additions never break."""
from __future__ import annotations

import types
from dataclasses import fields, is_dataclass
from datetime import datetime
from decimal import Decimal
from functools import cache
from typing import Any, TypeVar, Union, get_args, get_origin, get_type_hints

from .errors import TradeGlotError

T = TypeVar("T")


@cache  # one plan per dataclass
def _plan(kind: Any) -> tuple[tuple[str, str, Any], ...]:
    hints = get_type_hints(kind)
    return tuple((f.name, f.metadata.get("wire", f.name), hints[f.name]) for f in fields(kind))


def read(kind: type[T], data: Any) -> T:
    """``data`` as the dataclass ``kind``; an answer of another shape is a TradeGlotError."""
    try:
        result: T = _read(kind, data)
        return result
    except (TypeError, ValueError, ArithmeticError, AttributeError) as e:
        raise TradeGlotError(f"the answer does not look like {kind.__name__}: {e}") from e


def _read(kind: Any, v: Any) -> Any:
    if v is None or kind is Any:
        return v
    origin = get_origin(kind)
    if origin in (Union, types.UnionType):
        return _read(next(k for k in get_args(kind) if k is not type(None)), v)
    if origin is list:
        if not isinstance(v, list):
            raise TypeError("expected a list")
        return [_read(get_args(kind)[0], x) for x in v]
    if kind is Decimal:
        return Decimal(v)
    if kind is datetime:
        return datetime.fromisoformat(v)
    if is_dataclass(kind) and isinstance(kind, type):
        return kind(**{name: _read(hint, v[wire]) for name, wire, hint in _plan(kind) if wire in v})
    return v


def write(value: Any) -> dict[str, Any]:
    """A request dataclass as JSON values: decimals as plain text, empty fields left out."""
    out = {wire: getattr(value, name) for name, wire, _ in _plan(type(value))}  # type: ignore[arg-type]
    return {k: format(v, "f") if isinstance(v, Decimal) else v for k, v in out.items() if v is not None}
