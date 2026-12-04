"""Pull exactly one JSON object out of model output, or fail.

Written after INC-0001. Rules:
  - never ask the model to fix its own output
  - never guess between two candidates
  - duplicate keys and NaN/Infinity are errors (json.loads would silently
    keep the last key / accept NaN)

Accepted, in this order: whole text is JSON, one ```json fence, one object
somewhere in prose. Everything else raises MalformedOutputError.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from codemod_gateway.guardrails.errors import ErrorCode, MalformedOutputError

DEFAULT_MAX_BYTES = 512_000

_FENCE_RE = re.compile(r"```[ \t]*(?:json|JSON)?[ \t]*\r?\n(.*?)```", re.DOTALL)

Extraction = Literal["raw", "fenced", "embedded"]


@dataclass(frozen=True)
class ParsedOutput:
    payload: dict[str, Any]
    extraction: Extraction


class _DuplicateKeyError(ValueError):
    pass


class _NonFiniteError(ValueError):
    pass


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKeyError(key)
        out[key] = value
    return out


def _reject_constant(token: str) -> Any:
    raise _NonFiniteError(token)


_DECODER = json.JSONDecoder(
    object_pairs_hook=_reject_duplicates,
    parse_constant=_reject_constant,
)


def _loads_strict(text: str) -> Any:
    obj, end = _DECODER.raw_decode(text)
    if text[end:].strip():
        raise json.JSONDecodeError("trailing data", text, end)
    return obj


def _translate(exc: Exception) -> MalformedOutputError:
    if isinstance(exc, _DuplicateKeyError):
        return MalformedOutputError(ErrorCode.DUPLICATE_KEY, f"duplicate key {exc.args[0]!r}")
    if isinstance(exc, _NonFiniteError):
        return MalformedOutputError(
            ErrorCode.NON_FINITE_NUMBER, f"non-finite number {exc.args[0]!r}"
        )
    return MalformedOutputError(ErrorCode.NOT_JSON, str(exc))


def _as_object(value: Any, extraction: Extraction) -> ParsedOutput:
    if not isinstance(value, dict):
        raise MalformedOutputError(
            ErrorCode.NOT_OBJECT, f"top-level JSON value is {type(value).__name__}, not object"
        )
    return ParsedOutput(payload=value, extraction=extraction)


def _embedded_objects(text: str) -> list[Any]:
    # The first "{" has to start a valid object. If we skipped it, a truncated
    # outer object would let us pick up one of its nested objects instead.
    first = text.find("{")
    if first == -1:
        return []
    try:
        obj, idx = _DECODER.raw_decode(text, first)
    except json.JSONDecodeError as exc:
        raise MalformedOutputError(
            ErrorCode.NOT_JSON, f"invalid or truncated JSON at char {first}"
        ) from exc
    found = [obj]
    while (start := text.find("{", idx)) != -1:
        try:
            obj, idx = _DECODER.raw_decode(text, start)
        except json.JSONDecodeError:
            idx = start + 1
            continue
        found.append(obj)
    return found


def extract_json(output: str, *, max_bytes: int = DEFAULT_MAX_BYTES) -> ParsedOutput:
    if output is None or not output.strip():
        raise MalformedOutputError(ErrorCode.EMPTY_OUTPUT, "model returned no content")
    if len(output.encode("utf-8")) > max_bytes:
        raise MalformedOutputError(ErrorCode.TOO_LARGE, f"output exceeds {max_bytes} bytes")

    text = output.strip()

    # plain JSON
    try:
        return _as_object(_loads_strict(text), "raw")
    except (_DuplicateKeyError, _NonFiniteError) as exc:
        raise _translate(exc) from exc
    except json.JSONDecodeError:
        pass

    # ```json ... ```
    fences = _FENCE_RE.findall(text)
    if len(fences) > 1:
        raise MalformedOutputError(
            ErrorCode.AMBIGUOUS_JSON, f"found {len(fences)} fenced blocks; expected exactly one"
        )
    if len(fences) == 1:
        try:
            return _as_object(_loads_strict(fences[0].strip()), "fenced")
        except (json.JSONDecodeError, _DuplicateKeyError, _NonFiniteError) as exc:
            raise _translate(exc) from exc

    # "Sure! Here is the result: {...}"
    try:
        candidates = _embedded_objects(text)
    except (_DuplicateKeyError, _NonFiniteError) as exc:
        raise _translate(exc) from exc
    objects = [c for c in candidates if isinstance(c, dict)]
    if not objects:
        raise MalformedOutputError(ErrorCode.NOT_JSON, "no JSON object found in output")
    if len(objects) > 1:
        raise MalformedOutputError(
            ErrorCode.AMBIGUOUS_JSON, f"found {len(objects)} JSON objects; expected exactly one"
        )
    return ParsedOutput(payload=objects[0], extraction="embedded")
