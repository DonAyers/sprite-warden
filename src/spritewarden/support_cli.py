"""Local manual-support CLI. Never connects to Discord or any provider."""

import argparse
import json
import sqlite3
from pathlib import Path

from .learning.db import LearningDB
from .learning.support import SupportCases


def manage(
    project,
    action,
    *,
    case_id=None,
    data=None,
    actor=None,
    expected_version=None,
    db=None,
):
    store = SupportCases(db or LearningDB(), project)
    data = data or {}
    if action == "list":
        return store.list()
    if action == "show":
        return store.get(case_id)
    if action == "create":
        return store.create(data, actor=actor)
    if action == "posted":
        return store.mark_posted(
            case_id, data["url"], actor=actor, expected_version=expected_version
        )
    if action == "reply":
        return store.import_reply(
            case_id, data, actor=actor, expected_version=expected_version
        )
    if action == "propose":
        return store.propose(
            case_id, data, actor=actor, expected_version=expected_version
        )
    if action == "resolve":
        return store.resolve(
            case_id, data["reason"], actor=actor, expected_version=expected_version
        )
    if action == "erase":
        return store.erase(case_id, actor=actor, expected_version=expected_version)
    raise ValueError("unknown manual support action")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="warden support",
        description="Draft questions, record manual posts, import replies and propose improvements; no network",
    )
    parser.add_argument("--project", default=".")
    parser.add_argument(
        "--db", help="Optional explicit learning DB; defaults to existing learning DB"
    )
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("case_id")
    for action in ("create", "posted", "reply", "propose", "resolve", "erase"):
        p = sub.add_parser(action)
        if action != "create":
            p.add_argument("case_id")
            p.add_argument("--version", type=int, required=True)
        if action not in ("erase",):
            p.add_argument(
                "--input", required=True, help="JSON request; no arbitrary fetches"
            )
        p.add_argument("--by", required=True)
    args = parser.parse_args(argv)
    try:
        data = {}
        if getattr(args, "input", None):
            path = Path(args.input)
            if path.stat().st_size > 32000:
                raise ValueError("support input exceeds 32 KB")
            data = json.loads(path.read_text(encoding="utf-8"))
        result = manage(
            args.project,
            args.action,
            case_id=getattr(args, "case_id", None),
            data=data,
            actor=getattr(args, "by", None),
            expected_version=getattr(args, "version", None),
            db=LearningDB(args.db) if args.db else None,
        )
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error):
        print(
            json.dumps(
                {
                    "error": "Invalid local support request. Check required fields, source link, permissions and current case revision.",
                    "network_calls": 0,
                }
            )
        )
        return 2
