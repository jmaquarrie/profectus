"""`profectus` admin CLI: user account and agent tokens.

profectus create-user --email you@example.com --name "Your Name"
profectus create-agent-token --agent scout
profectus list-agent-tokens
profectus revoke-agent-token <id>
profectus prepare-classes            # nightly: keep the next few classes ready
profectus send-morning-email         # daily: the Coach's morning email
"""

from __future__ import annotations

import argparse
import getpass
import sys
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.scopes import ROLE_SCOPES, AgentRole
from app.auth.service import issue_agent_token, revoke_agent_token, upsert_user
from app.config import get_settings
from app.db.session import make_engine, make_session_factory
from app.logging import configure_logging
from app.models.auth import AgentToken

if TYPE_CHECKING:
    from app.llm.client import LLMClient


def _session() -> Session:
    return make_session_factory(make_engine(get_settings().database_url))()


def cmd_create_user(args: argparse.Namespace) -> int:
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.", file=sys.stderr)
            return 1
    with _session() as db:
        try:
            user = upsert_user(db, email=args.email, name=args.name, password=password)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
    print(f"User ready: {user.email}")
    return 0


def cmd_create_agent_token(args: argparse.Namespace) -> int:
    role = AgentRole(args.agent)
    scopes = args.scopes.split(",") if args.scopes else None
    with _session() as db:
        try:
            row, plaintext = issue_agent_token(db, role=role, scopes=scopes, label=args.label)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
    print(f"Token id:  {row.id}\nAgent:     {row.agent}\nScopes:    {', '.join(row.scopes)}")
    print(f"\n{plaintext}\n\nStore this now; it is not shown again.")
    return 0


def cmd_list_agent_tokens(_: argparse.Namespace) -> int:
    with _session() as db:
        for t in db.scalars(select(AgentToken).order_by(AgentToken.created_at)):
            state = "revoked" if t.revoked_at else "active"
            used = t.last_used_at.isoformat(timespec="minutes") if t.last_used_at else "never"
            print(f"{t.id}  {t.agent:<10} {state:<8} used:{used}  {','.join(t.scopes)}")
    return 0


def cmd_revoke_agent_token(args: argparse.Namespace) -> int:
    with _session() as db:
        ok = revoke_agent_token(db, args.token_id)
    print("Revoked." if ok else "No active token with that id.")
    return 0 if ok else 1


def cmd_llm_ping(args: argparse.Namespace) -> int:
    import secrets

    from app.llm.agents import ROLES, Route
    from app.llm.client import DbCallRecorder, build_llm_client
    from app.llm.schemas import PingReply
    from app.llm.types import LLMError
    from app.services.agent_settings import routes

    settings = get_settings()
    factory = make_session_factory(make_engine(settings.database_url))
    with factory() as db:
        current = routes(db, settings)
    # Ping the default agent, or with --all every role's agent the way the app calls it.
    targets = [("default", Route())]
    if args.all:
        targets = [(r.key, current[r.key]) for r in ROLES]
    print(f"Calling Hermes at {settings.hermes_base_url} (provider={settings.hermes_provider}) ...")
    failed = 0
    for label, route in targets:
        ping_routing: dict[str, Route] = {"ping": route}
        client = build_llm_client(
            settings, recorder=DbCallRecorder(factory), routing=ping_routing.copy
        )
        nonce = secrets.token_hex(4)
        model = "its own model" if route.model == "agent" else "light tier"
        where = f"{label:<10} → agent {route.agent} ({model})"
        try:
            reply = client.structured(
                "system/ping", PingReply, variables={"nonce": nonce}, actor="cli", role="ping"
            )
        except LLMError as e:
            print(f"FAILED {where}: {e}", file=sys.stderr)
            failed += 1
            continue
        if not (reply.ok and reply.echo == nonce):
            print(f"FAILED {where}: unexpected reply {reply!r}", file=sys.stderr)
            failed += 1
            continue
        print(f"OK     {where}: valid JSON")
    return 1 if failed else 0


def _llm_and_session() -> tuple[LLMClient, Session]:
    from app.llm.client import DbCallRecorder, build_llm_client

    settings = get_settings()
    factory = make_session_factory(make_engine(settings.database_url))
    from app.services.agent_settings import routing_reader

    return (
        build_llm_client(
            settings, recorder=DbCallRecorder(factory), routing=routing_reader(factory, settings)
        ),
        factory(),
    )


def cmd_prepare_classes(args: argparse.Namespace) -> int:
    from app.services.class_prep import prepare_upcoming

    llm, db = _llm_and_session()
    with db:
        out = prepare_upcoming(db, llm, get_settings(), window=args.window)
    for title in out["prepared"]:
        print(f"prepared: {title}")
    for line in out["failed"]:
        print(f"FAILED: {line}", file=sys.stderr)
    if not out["prepared"] and not out["failed"]:
        print("Nothing to prepare: the next classes are ready.")
    return 1 if out["failed"] else 0


def cmd_send_morning_email(args: argparse.Namespace) -> int:
    from app.services.morning_email import send_morning_emails

    llm, db = _llm_and_session()
    settings = get_settings()
    with db:
        outcomes = send_morning_emails(
            db, settings, None if args.no_coach else llm, dry_run=args.dry_run, force=args.force
        )
    if not outcomes:
        print("No active courses: nothing to send.")
    for o in outcomes:
        if o.status == "dry_run":
            note = "" if settings.smtp_host else " (SMTP not configured)"
            print(f"--- {o.user}{note}\nSubject: {o.subject}\n\n{o.body}")
        else:
            print(f"{o.user}: {o.status}{f' ({o.error})' if o.error else ''}")
    return 1 if any(o.status == "failed" for o in outcomes) else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="profectus")
    sub = p.add_subparsers(dest="command", required=True)

    u = sub.add_parser("create-user", help="Create the learner account or reset its password")
    u.add_argument("--email", required=True)
    u.add_argument("--name", required=True)
    u.add_argument("--password-stdin", action="store_true", help="Read password from stdin")
    u.set_defaults(func=cmd_create_user)

    roles = ", ".join(f"{r.value} ({' '.join(sorted(ROLE_SCOPES[r]))})" for r in AgentRole)
    t = sub.add_parser("create-agent-token", help="Issue a token for a Hermes agent")
    t.add_argument("--agent", required=True, choices=[r.value for r in AgentRole], help=roles)
    t.add_argument("--scopes", help="Comma-separated subset of the role's default scopes")
    t.add_argument("--label")
    t.set_defaults(func=cmd_create_agent_token)

    sub.add_parser("list-agent-tokens").set_defaults(func=cmd_list_agent_tokens)

    r = sub.add_parser("revoke-agent-token")
    r.add_argument("token_id")
    r.set_defaults(func=cmd_revoke_agent_token)
    lp = sub.add_parser("llm-ping", help="Check the app → Hermes → Claude route")
    lp.add_argument("--all", action="store_true", help="Ping every role's Hermes agent")
    lp.set_defaults(func=cmd_llm_ping)
    pc = sub.add_parser("prepare-classes", help="Prepare the next classes of every active course")
    pc.add_argument("--window", type=int, help="How many upcoming classes to keep ready")
    pc.set_defaults(func=cmd_prepare_classes)
    me = sub.add_parser("send-morning-email", help="Send today's morning email (once a day)")
    me.add_argument("--dry-run", action="store_true", help="Print it instead of sending")
    me.add_argument("--force", action="store_true", help="Send even if already sent today")
    me.add_argument("--no-coach", action="store_true", help="Skip the Coach's note (no Hermes)")
    me.set_defaults(func=cmd_send_morning_email)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
