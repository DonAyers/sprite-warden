import json

from spritewarden.learning.db import LearningDB
from spritewarden.learning.support import SupportCases


def test_manual_post_and_reply_require_version_and_keep_claim_unverified(tmp_path):
    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    case = store.create(
        {
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify upload",
            "actual": "no URL",
            "question": "Is a download endpoint supported?",
        },
        actor="TEST",
    )
    posted = store.mark_posted(
        case["id"],
        "https://discord.com/channels/1/2/3",
        actor="TEST",
        expected_version=1,
    )
    assert posted["status"] == "awaiting_reply"
    answer = store.import_reply(
        case["id"],
        {
            "text": "There is no upload download; confirm the saved rotation.",
            "source_url": "https://discord.com/channels/1/2/4",
            "claimed_role": "provider_staff",
            "permission_confirmed": True,
        },
        actor="TEST",
        expected_version=2,
    )
    assert (
        answer["status"] == "answered"
        and answer["replies"][0]["evidence_state"] == "reported_unverified"
    )
    assert answer["replies"][0]["role_verified"] is False
    assert not db.list_proposals() and not db.list_strategies()
    import pytest

    with pytest.raises(ValueError, match="version"):
        store.mark_posted(
            case["id"],
            "https://discord.com/channels/1/2/5",
            actor="TEST",
            expected_version=1,
        )


def test_reply_proposal_enters_existing_review_queue_without_policy_changes(tmp_path):
    from spritewarden.learning.proposals import review

    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    case = store.create(
        {
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify upload",
            "actual": "no URL",
            "question": "Supported verification?",
        },
        actor="TEST",
    )
    case = store.mark_posted(
        case["id"],
        "https://discord.com/channels/1/2/3",
        actor="TEST",
        expected_version=1,
    )
    case = store.import_reply(
        case["id"],
        {
            "text": "Confirm saved pixels instead.",
            "source_url": "https://discord.com/channels/1/2/4",
            "permission_confirmed": True,
        },
        actor="TEST",
        expected_version=2,
    )
    case = store.propose(
        case["id"],
        {
            "what": "Support unavailable upload readback",
            "how": "Add explicit gap declaration; test mandatory saved-rotation confirmation",
            "why": "Cannot fetch upload pixels",
        },
        actor="TEST",
        expected_version=3,
    )
    proposal = db.get_proposal(case["proposal_id"])
    assert proposal.status == "open" and proposal.kind == "change_param"
    assert proposal.evidence["automatic_application"] is False
    assert proposal.evidence["evidence_state"] == "reported_unverified"
    review(db, proposal.id, True)
    assert not db.list_strategies()
    assert store.get(case["id"])["status"] == "proposed"


def test_case_can_include_sanitized_recorded_failure(tmp_path):
    from spritewarden.learning.models import Episode

    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    episode = db.insert_episode(
        Episode(
            provider="pixellab",
            operation="inpaint",
            outcome="rejected",
            reason="zero opaque pixels",
            params={"api_key": "DO_NOT_SAVE_THIS", "input": "C:/Users/Don/private.png"},
            cost_usd=0.2,
        )
    )
    case = store.create(
        {
            "provider": "pixellab",
            "operation": "inpaint",
            "goal": "repair arm",
            "actual": "blank",
            "question": "What context is needed?",
            "episode_id": episode,
        },
        actor="TEST",
    )
    assert case["episode_id"] == episode
    assert "zero opaque pixels" in case["draft"]
    assert (
        "DO_NOT_SAVE_THIS" not in json.dumps(case)
        and "C:/Users/Don" not in case["draft"]
    )


def test_manual_resolution_does_not_claim_tested_and_erase_removes_case(tmp_path):
    import pytest

    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    case = store.create(
        {
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify",
            "actual": "missing",
            "question": "supported route?",
        },
        actor="TEST",
    )
    case = store.resolve(
        case["id"],
        "Handled manually; no tested claim",
        actor="TEST",
        expected_version=1,
    )
    assert case["status"] == "resolved" and case["resolution_verified"] is False
    store.erase(case["id"], actor="TEST", expected_version=2)
    with pytest.raises(ValueError, match="not found"):
        store.get(case["id"])


def test_cli_and_gallery_route_expose_manual_support(tmp_path, capsys):
    from spritewarden.support_cli import main

    request = tmp_path / "request.json"
    request.write_text(
        json.dumps(
            {
                "provider": "pixellab",
                "operation": "upload",
                "goal": "verify",
                "actual": "no download",
                "question": "Supported workflow?",
            }
        )
    )
    assert (
        main(
            [
                "--project",
                str(tmp_path),
                "--db",
                str(tmp_path / "learning.db"),
                "create",
                "--input",
                str(request),
                "--by",
                "TEST",
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "draft"
    from pathlib import Path

    import spritewarden

    assert (Path(spritewarden.__file__).parent / "gallery/static/support.html").exists()


def test_draft_surfaces_matching_active_guidance_without_republishing_it(tmp_path):
    from spritewarden.learning.models import Strategy

    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    db.upsert_strategy(
        Strategy(
            id="test-active",
            scope_key="pixellab|upload|sprite|unknown",
            what="Verify final result",
            how="Read back saved pixels",
            why="No upload download",
            status="active",
        )
    )
    case = store.create(
        {
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify",
            "actual": "missing",
            "question": "Supported route?",
        },
        actor="TEST",
    )
    assert case["existing_guidance"][0]["id"] == "test-active"
    assert "Read back saved pixels" not in case["draft"]


def test_support_mcp_is_explicit_local_operation(tmp_path, monkeypatch):
    monkeypatch.setenv("SPRITEWARDEN_NO_LEARN", "1")
    monkeypatch.setenv("SPRITEWARDEN_LEARNING_DB", str(tmp_path / "learning.db"))
    from spritewarden.server.mcp_server import manage_support_case

    case = manage_support_case(
        str(tmp_path),
        "create",
        data={
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify",
            "actual": "no download",
            "question": "Supported route?",
        },
        actor="TEST",
    )
    assert case["status"] == "draft" and case["network_calls"] == 0
    assert (
        manage_support_case(str(tmp_path), "show", case_id=case["id"])["id"]
        == case["id"]
    )


def test_reply_local_paths_and_secrets_are_removed_from_database(tmp_path):
    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    case = store.create(
        {
            "provider": "pixellab",
            "operation": "upload",
            "goal": "verify",
            "actual": "missing",
            "question": "Supported route?",
        },
        actor="TEST",
    )
    case = store.mark_posted(
        case["id"],
        "https://discord.com/channels/1/2/3",
        actor="TEST",
        expected_version=1,
    )
    case = store.import_reply(
        case["id"],
        {
            "text": r"Advice: \\private-server\hidden\art.png /home/don/secret.png",
            "source_url": "https://discord.com/channels/1/2/4",
            "permission_confirmed": True,
        },
        actor="TEST",
        expected_version=2,
    )
    with db._get_conn() as conn:
        body = conn.execute(
            "SELECT body FROM support_cases WHERE id=?", (case["id"],)
        ).fetchone()["body"]
    assert "private-server" not in body and "/home/don" not in body


def test_support_draft_redacts_before_persisting_and_never_posts(tmp_path):
    db = LearningDB(tmp_path / "learning.db")
    store = SupportCases(db, tmp_path)
    result = store.create(
        {
            "provider": "pixellab",
            "operation": "inpaint",
            "goal": "repair rear arm",
            "actual": "empty result",
            "question": "What supported context is needed?",
            "context": "api_key=DO_NOT_SAVE_THIS C:\\Users\\Don\\private\\art.png upload:11111111-1111-4111-8111-111111111111",
        },
        actor="TEST",
    )
    assert result["status"] == "draft"
    assert "DO_NOT_SAVE_THIS" not in json.dumps(result)
    assert "C:\\Users\\Don" not in result["draft"]
    assert "11111111-1111" not in result["draft"]
    assert result["network_calls"] == 0 and result["posted_url"] is None
    assert not db.list_proposals()
