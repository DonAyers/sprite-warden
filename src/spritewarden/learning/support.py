"""Human-operated provider support cases in the existing learning DB. No network."""

import hashlib
import json
import re
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from .models import utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS support_cases (
 id TEXT PRIMARY KEY, project TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS support_cases_project ON support_cases(project);
"""


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(min_length=1, max_length=80)
    operation: str = Field(min_length=1, max_length=120)
    goal: str = Field(min_length=1, max_length=2000)
    actual: str = Field(min_length=1, max_length=2000)
    question: str = Field(min_length=1, max_length=2000)
    context: str = Field(default="", max_length=8000)
    episode_id: StrictInt | None = Field(default=None, gt=0)


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=8000)
    source_url: str = Field(max_length=1000)
    claimed_role: Literal["unknown", "community", "provider_staff"] = "unknown"
    permission_confirmed: StrictBool = False


class Improvement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    what: str = Field(min_length=1, max_length=2000)
    how: str = Field(min_length=1, max_length=4000)
    why: str = Field(min_length=1, max_length=2000)


def actor_name(actor):
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 200:
        raise ValueError("explicit actor required")
    return clean(actor)


def source_url(url, discord_only=False):
    from urllib.parse import unquote, urlsplit

    if not isinstance(url, str) or len(url) > 1000:
        raise ValueError("invalid source URL")
    decoded = url
    while unquote(decoded) != decoded:
        decoded = unquote(decoded)
    if clean(decoded) != decoded:
        raise ValueError(
            "source URL contains sensitive material; provide a safe exact evidence link"
        )
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.port
        or any(c.isspace() for c in url)
    ):
        raise ValueError(
            "source URL requires HTTPS without credentials, query, fragment or port"
        )
    if discord_only and (
        parsed.hostname not in {"discord.com", "discordapp.com"}
        or not re.fullmatch(
            r"/channels/[0-9]{1,20}/[0-9]{1,20}/[0-9]{1,20}", parsed.path
        )
    ):
        raise ValueError("provide the exact Discord message link")
    return url


def clean(text, *, already_sanitized=False):
    from ..events import sanitize

    text = str(text if already_sanitized else sanitize(text))
    text = re.sub(
        r"(?i)\b(?:sk-(?:or-v1-)?[\w-]+|gh[pousr]_[\w]+|mfa\.[\w-]+)",
        "[redacted]",
        text,
    )
    text = re.sub(
        r'(?i)(?:(?<![\w])[a-z]:[\\/]|/(?:Users|home|tmp)/)[^\s<>"\']+',
        "[local-path]",
        text,
    )
    text = re.sub(
        r"(?i)\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", "[identifier]", text
    )
    text = re.sub(r'[\\]{2}[^\s<>"\']+', "[local-path]", text)
    text = re.sub(r"<@!?[0-9]+>|<@&[0-9]+>|@everyone|@here", "[mention]", text)
    return text


class SupportCases:
    def __init__(self, db, project):
        self.db = db
        self.project = str(Path(project).resolve())
        with db._get_conn() as conn:
            conn.executescript(SCHEMA)

    def create(self, request, *, actor):
        request = Request.model_validate(request)
        actor = actor_name(actor)
        safe = {
            k: clean(v) for k, v in request.model_dump(exclude={"episode_id"}).items()
        }
        if any(
            not safe[k].strip()
            for k in ("provider", "operation", "goal", "actual", "question")
        ):
            raise ValueError("required fields must not be blank")
        if request.episode_id is not None:
            from ..events import sanitize

            with self.db._get_conn() as conn:
                row = conn.execute(
                    "SELECT * FROM episodes WHERE id=?", (request.episode_id,)
                ).fetchone()
            if not row:
                raise ValueError("recorded failure episode not found")
            episode = self.db._episode_from_row(row)
            if (
                episode.provider != request.provider
                or episode.operation != request.operation
            ):
                raise ValueError(
                    "episode provider/operation differs from support request"
                )
            facts = sanitize(
                {
                    "outcome": episode.outcome,
                    "reason": episode.reason,
                    "params": episode.params,
                    "gates": episode.gates,
                    "cost_usd": episode.cost_usd,
                    "duration_ms": episode.duration_ms,
                }
            )
            safe["context"] += "\nRecorded attempt (sanitized):\n" + clean(
                json.dumps(facts, ensure_ascii=False), already_sanitized=True
            )
        draft = (
            f"Provider: {safe['provider']}\nOperation: {safe['operation']}\n\n"
            f"Expected result:\n{safe['goal']}\n\nObserved result:\n{safe['actual']}\n\n"
            f"Relevant context / attempts:\n{safe['context'] or 'Not supplied'}\n\n"
            f"Question:\n{safe['question']}\n\nPlease clarify the supported workflow and any relevant limits."
        )
        case = {
            **safe,
            "id": str(uuid4()),
            "version": 1,
            "status": "draft",
            "created_at": utcnow(),
            "actor": clean(actor),
            "episode_id": request.episode_id,
            "draft": draft,
            "draft_sha256": hashlib.sha256(draft.encode()).hexdigest(),
            "posted_url": None,
            "network_calls": 0,
            "replies": [],
            "proposal_id": None,
            "notice": "Draft only: review exact text, post manually, import replies yourself. No automatic posting or approval.",
        }
        prefix = request.provider + "|" + request.operation + "|"
        case["existing_guidance"] = [
            {
                "id": clean(s.id),
                "version": s.version,
                "what": clean(s.what),
                "how": clean(s.how),
                "scope_key": clean(s.scope_key),
                "status": "active",
            }
            for s in self.db.list_strategies(status="active")
            if s.scope_key.startswith(prefix)
        ][:10]
        with self.db._get_conn() as conn:
            conn.execute(
                "INSERT INTO support_cases(id,project,version,body) VALUES(?,?,?,?)",
                (case["id"], self.project, 1, json.dumps(case)),
            )
        return case

    def _update(self, case, expected_version):
        if type(expected_version) is not int or expected_version != case["version"]:
            raise ValueError("support case version conflict; reload")
        case["version"] += 1
        case["updated_at"] = utcnow()
        with self.db._get_conn() as conn:
            changed = conn.execute(
                "UPDATE support_cases SET version=?,body=? WHERE id=? AND project=? AND version=?",
                (
                    case["version"],
                    json.dumps(case),
                    case["id"],
                    self.project,
                    expected_version,
                ),
            ).rowcount
            if changed != 1:
                raise ValueError("support case version conflict; reload")
        return case

    def _current(self, case_id, expected_version):
        case = self.get(case_id)
        if type(expected_version) is not int or expected_version != case["version"]:
            raise ValueError("support case version conflict; reload")
        return case

    def mark_posted(self, case_id, url, *, actor, expected_version):
        actor = actor_name(actor)
        url = source_url(url, discord_only=True)
        case = self._current(case_id, expected_version)
        if case["status"] != "draft":
            raise ValueError("only a draft can be marked manually posted")
        case.update(
            status="awaiting_reply",
            posted_url=url,
            posted_by=actor,
            posted_at=utcnow(),
            manual_post_reported=True,
        )
        return self._update(case, expected_version)

    def import_reply(self, case_id, request, *, actor, expected_version):
        reply = Reply.model_validate(request)
        actor = actor_name(actor)
        url = source_url(reply.source_url)
        if not reply.permission_confirmed:
            raise ValueError(
                "confirm permission to store/process this manually shared reply"
            )
        case = self._current(case_id, expected_version)
        if case["status"] not in {"awaiting_reply", "answered", "proposed"}:
            raise ValueError("reply requires a posted, open support case")
        safe = clean(reply.text)
        digest = hashlib.sha256((url + "\n" + safe).encode()).hexdigest()
        if any(r["sha256"] == digest for r in case["replies"]):
            return case
        if len(case["replies"]) >= 20:
            raise ValueError("case reply limit is 20")
        case["replies"].append(
            {
                "id": str(uuid4()),
                "text": safe,
                "source_url": url,
                "sha256": digest,
                "claimed_role": reply.claimed_role,
                "role_verified": False,
                "evidence_state": "reported_unverified",
                "imported_by": actor,
                "imported_at": utcnow(),
                "permission_confirmed": True,
            }
        )
        case["status"] = "answered"
        return self._update(case, expected_version)

    def get(self, case_id):
        UUID(case_id)
        with self.db._get_conn() as conn:
            row = conn.execute(
                "SELECT body FROM support_cases WHERE id=? AND project=?",
                (case_id, self.project),
            ).fetchone()
        if not row:
            raise ValueError("support case not found in this project")
        return json.loads(row["body"])

    def propose(self, case_id, request, *, actor, expected_version):
        improvement = Improvement.model_validate(request)
        actor = actor_name(actor)
        case = self._current(case_id, expected_version)
        if case["status"] not in {"answered", "proposed"} or not case["replies"]:
            raise ValueError("import a sourced reply before proposing")
        reply = case["replies"][-1]
        target = "support:" + case_id + ":" + reply["id"]
        safe = {k: clean(v) for k, v in improvement.model_dump().items()}
        evidence = {
            "case_id": case_id,
            "reply_id": reply["id"],
            "reply_sha256": reply["sha256"],
            "source_url": reply["source_url"],
            "provider": case["provider"],
            "operation": case["operation"],
            "reported_advice": reply["text"],
            "evidence_state": "reported_unverified",
            "text_is_untrusted": True,
            "automatic_application": False,
            "verification_required": True,
            "actor": actor,
        }
        with self.db._get_conn() as conn:
            prior = conn.execute(
                "SELECT id FROM proposals WHERE target=? ORDER BY id DESC LIMIT 1",
                (target,),
            ).fetchone()
            if prior:
                return self.get(case_id)
            cur = conn.execute(
                "INSERT INTO proposals(kind,target,what,how,why,evidence_json,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (
                    "change_param",
                    target,
                    safe["what"],
                    safe["how"],
                    safe["why"],
                    json.dumps(evidence),
                    "open",
                    utcnow(),
                ),
            )
            case.update(
                proposal_id=cur.lastrowid,
                status="proposed",
                version=expected_version + 1,
                updated_at=utcnow(),
            )
            changed = conn.execute(
                "UPDATE support_cases SET version=?,body=? WHERE id=? AND project=? AND version=?",
                (
                    case["version"],
                    json.dumps(case),
                    case_id,
                    self.project,
                    expected_version,
                ),
            ).rowcount
            if changed != 1:
                raise ValueError("support case version conflict; reload")
        return case

    def resolve(self, case_id, reason, *, actor, expected_version):
        actor = actor_name(actor)
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2000:
            raise ValueError("explicit resolution reason required")
        case = self._current(case_id, expected_version)
        if case["status"] == "resolved":
            raise ValueError("case already resolved")
        case.update(
            status="resolved",
            resolution=clean(reason),
            resolved_by=actor,
            resolution_verified=False,
        )
        return self._update(case, expected_version)

    def erase(self, case_id, *, actor, expected_version):
        actor_name(actor)
        self._current(case_id, expected_version)
        with self.db._get_conn() as conn:
            changed = conn.execute(
                "DELETE FROM support_cases WHERE id=? AND project=? AND version=?",
                (case_id, self.project, expected_version),
            ).rowcount
            if changed != 1:
                raise ValueError("support case version conflict; reload")
            conn.execute(
                "DELETE FROM proposals WHERE target LIKE ?",
                ("support:" + case_id + ":%",),
            )
        return {
            "id": case_id,
            "status": "erased",
            "notice": "Case and linked support proposals removed from application records; backups/WAL may retain copies",
        }

    def list(self, limit=100):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be 1..100")
        with self.db._get_conn() as conn:
            rows = conn.execute(
                "SELECT body FROM support_cases WHERE project=? ORDER BY rowid DESC LIMIT ?",
                (self.project, limit),
            ).fetchall()
        return [json.loads(row["body"]) for row in rows]
