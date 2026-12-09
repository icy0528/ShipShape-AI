"""Response envelope contract tests."""

from __future__ import annotations

from starlette.requests import Request

from app.core.responses import error_envelope, success_envelope


def make_request(request_id: str = "req-123") -> Request:
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [],
            "query_string": b"",
            "scheme": "http",
            "server": ("testserver", 80),
            "client": ("testclient", 50000),
        }
    )
    request.state.request_id = request_id
    return request


def test_success_envelope_shape() -> None:
    body = success_envelope({"value": 1}, request=make_request())

    assert body["success"] is True
    assert body["data"] == {"value": 1}
    assert body["error"] is None
    assert body["meta"]["request_id"] == "req-123"


def test_error_envelope_shape() -> None:
    body = error_envelope(
        code="not_found",
        message="missing",
        details=[{"field": "id", "message": "required"}],
        request=make_request("req-456"),
    )

    assert body["success"] is False
    assert body["data"] is None
    assert body["error"] == {
        "code": "not_found",
        "message": "missing",
        "details": [{"field": "id", "message": "required"}],
    }
    assert body["meta"]["request_id"] == "req-456"


def test_envelope_without_request_has_null_request_id() -> None:
    body = success_envelope()
    assert body["meta"]["request_id"] is None
