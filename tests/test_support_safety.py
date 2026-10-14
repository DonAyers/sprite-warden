import json

import pytest

from spritewarden.learning.db import LearningDB
from spritewarden.learning.models import Strategy
from spritewarden.learning.support import SupportCases


def draft(store):
    return store.create(
        {
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify",
            "actual": "missing",
            "question": "Supported route?",
        },
        actor="TEST",
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/sk-REVIEWFAKESECRET",
        "https://example.com/sk%2DREVIEWFAKESECRET",
    ],
)
def test_sensitive_source_link_is_rejected_without_rewriting(tmp_path, url):
    store = SupportCases(LearningDB(tmp_path / "learning.db"), tmp_path)
    case = draft(store)
    case = store.mark_posted(
        case["id"],
        "https://discord.com/channels/1/2/3",
        actor="TEST",
        expected_version=1,
    )
    with pytest.raises(ValueError, match="sensitive"):
        store.import_reply(
            case["id"],
            {"text": "Shared reply", "source_url": url, "permission_confirmed": True},
            actor="TEST",
            expected_version=2,
        )
    assert store.get(case["id"])["replies"] == []


def test_copied_guidance_metadata_is_sanitized(tmp_path):
    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    db.upsert_strategy(
        Strategy(
            id="local-test",
            scope_key="pixellab|upload|C:/Users/Don/private/art.png|unknown",
            what="Verify",
            how="Readback",
            why="Contract",
            status="active",
        )
    )
    case = draft(store)
    assert "C:/Users/Don" not in json.dumps(case)
    assert "[local-path]" in case["existing_guidance"][0]["scope_key"]


def test_cli_database_failure_returns_generic_json(tmp_path, capsys):
    from spritewarden.support_cli import main

    assert main(["--project", str(tmp_path), "--db", str(tmp_path), "list"]) == 2
    error = json.loads(capsys.readouterr().out)
    assert "error" in error and str(tmp_path) not in error["error"]


def test_mcp_database_failure_returns_generic_json(tmp_path, monkeypatch):
    monkeypatch.setenv("SPRITEWARDEN_LEARNING_DB", str(tmp_path))
    from spritewarden.server.mcp_server import manage_support_case

    error = manage_support_case(str(tmp_path), "list")
    assert "error" in error and str(tmp_path) not in error["error"]
