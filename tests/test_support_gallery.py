import json

from test_gallery_review import console, request  # noqa: F401 -- imported pytest fixture


def test_support_http_is_manual_and_csrf_guarded(console):  # noqa: F811 -- imported pytest fixture
    _data, base, _rev = console
    assert request(base, "/support")[0] == 200
    payload = {
        "action": "create",
        "actor": "TEST",
        "data": {
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify upload",
            "actual": "no download URL",
            "question": "Supported verification?",
        },
    }
    assert request(base, "/api/support", payload)[0] == 403
    token = json.loads(request(base, "/api/session")[1])["csrf_token"]
    headers = {
        "Content-Type": "application/json",
        "Origin": base,
        "X-CSRF-Token": token,
    }
    code, body = request(base, "/api/support", payload, headers)
    assert code == 200
    case = json.loads(body)
    assert case["status"] == "draft" and case["network_calls"] == 0
    assert len(json.loads(request(base, "/api/support")[1])) == 1
