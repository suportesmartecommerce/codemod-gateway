import json

import pytest

from codemod_gateway.guardrails import ErrorCode, MalformedOutputError, extract_json

OBJ = {"schema_version": "1.0", "summary": "s", "changes": []}


def code_of(text):
    with pytest.raises(MalformedOutputError) as exc:
        extract_json(text)
    return exc.value.code


def test_raw_object():
    assert extract_json(json.dumps(OBJ)).extraction == "raw"


def test_fenced_block():
    out = extract_json(f"```json\n{json.dumps(OBJ)}\n```")
    assert out.extraction == "fenced"
    assert out.payload == OBJ


def test_object_inside_prose():
    out = extract_json(f"Here you go:\n{json.dumps(OBJ)}\nThanks")
    assert out.extraction == "embedded"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("", ErrorCode.EMPTY_OUTPUT),
        ("no json here", ErrorCode.NOT_JSON),
        ("[1, 2]", ErrorCode.NOT_OBJECT),
        ('{"a": 1, "a": 2}', ErrorCode.DUPLICATE_KEY),
        ('{"a": NaN}', ErrorCode.NON_FINITE_NUMBER),
        ('{"a": 1} and {"b": 2}', ErrorCode.AMBIGUOUS_JSON),
        ("```json\n{}\n```\n```json\n{}\n```", ErrorCode.AMBIGUOUS_JSON),
    ],
)
def test_rejections(text, expected):
    assert code_of(text) == expected


def test_truncated_object_does_not_fall_back_to_nested_one():
    # regression: the scanner used to pick up the inner change object
    text = 'Result: {"summary": "x", "changes": [{"path": "src/a.py"}], "conf'
    assert code_of(text) == ErrorCode.NOT_JSON


def test_duplicate_key_inside_fence():
    assert code_of('```json\n{"a": 1, "a": 1}\n```') == ErrorCode.DUPLICATE_KEY


def test_size_limit():
    with pytest.raises(MalformedOutputError) as exc:
        extract_json(json.dumps({"a": "x" * 100}), max_bytes=50)
    assert exc.value.code == ErrorCode.TOO_LARGE
