"""Command line for running an instance: ``python -m app.cli <command>``.

    check    read config.json and events.json the way the site does and say
             everything that is wrong or doubtful, including which models of
             each event's chain do not cover the event. Exit code 1 on errors.
    init     copy the bundled config.json and events.json into the data
             directory (EFW_DATA_DIR, or the directory given), if not there yet.
    schema   print the JSON Schema of config.json.
    fetch    one pass of the native model worker in the foreground: which
             models the open events need, which runs are new, what they cost.
             --dry-run only says what it would fetch.
    longrange  one pass of the long-range refresher in the foreground: which
             events need an outlook, and fetching what is missing or old
             (ECMWF EC46/SEAS5, the regime chart, the NAO, ERA5 climates).
    climate  one pass of the climate view's refresher in the foreground:
             ERA5 then and now and the climate models for every event's
             place, whatever is missing (fetched once, kept for good).
    freshness  ask every upstream the cheapest question that would show it
             stopped, moved or went stale: the Open-Meteo models, the
             warning feeds, the change feeds (app/weather/freshness.py). Exit code 1
             when something needs a look; --json for scripts.
    password admin|furcaster
             set the admin's or the furcasters' password (asked twice, never
             shown); stored as a hash in auth.json in the data directory.
             --off closes the furcasters' page until a new one is set.
    mail     say whether the site can send email (mail.env, app/signup/mail.py).
             --to ADDRESS sends the letter to a con there, with made-up
             details, to see that it arrives and how it looks.

In the container: ``docker compose exec <service> python -m app.cli check``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

from app import config


def _print(kind: str, message: str) -> None:
    print(f"  {kind:<7} {message}")


def _check_events(path: Path, default_chain) -> Dict[str, int]:
    from app.cons import events  # noqa: PLC0415 - importing it reads the catalogue's settings
    from app.providers import catalogue, recommend  # noqa: PLC0415

    counts = {"errors": 0, "warnings": 0}
    print(f"events: {path}")
    if not path.exists():
        _print("ERROR", "file not found")
        counts["errors"] += 1
        return counts
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        _print("ERROR", f"not valid JSON: {exc}")
        counts["errors"] += 1
        return counts

    seen = set()
    for index, raw in enumerate(data.get("events") or []):
        label = raw.get("slug") or f"entry {index + 1}"
        try:
            event = events._parse_event(raw)
        except events.CatalogueError as exc:
            _print("ERROR", f"{exc} -- left out of the overview")
            counts["errors"] += 1
            continue
        if event.slug in seen:
            _print("ERROR", f"{label}: slug used twice -- the second is left out")
            counts["errors"] += 1
            continue
        seen.add(event.slug)

        notes: List[str] = []
        if event.sample:
            notes.append(
                "sample: not a partner"
                + ("; shows the coming days until its forecast opens" if event.stand_in() else "")
            )
        if event.sources_error:
            _print("ERROR", f"{label}: {event.sources_error} -- the default chain is used instead")
            counts["errors"] += 1
        chain = event.sources or default_chain or recommend.automatic(event.latitude, event.longitude, event.country)
        for warning in chain.warnings():
            _print("WARN", f"{label}: {warning}")
            counts["warnings"] += 1

        covering = []
        for link in chain.forecast:
            model = catalogue.get(link.model)
            if model.family == "dwd_mosmix":
                covering.append(model.id)  # decided by the station lookup at run time
                continue
            ok, reason = model.covers(event.latitude, event.longitude)
            if ok:
                covering.append(model.id)
            else:
                notes.append(f"{model.id} skipped: {reason}")
        if not covering:
            _print("ERROR", f"{label}: no model of its chain covers {event.latitude}, {event.longitude}")
            counts["errors"] += 1
        for link in chain.probability:
            ok, reason = catalogue.get(link.model).covers(event.latitude, event.longitude)
            if not ok:
                notes.append(f"{link.model} skipped: {reason}")

        models = " → ".join(l.model for l in chain.forecast)
        _print("ok", f"{label}: {models}" + (f"; probability {', '.join(l.model for l in chain.probability)}" if chain.probability else ""))
        for note in notes:
            _print("info", f"{label}: {note}")
    return counts


def _admin_choice():
    """What the admin chose under Forecast models: (the chain by hand or None,
    whether "Automatic"). A check never creates the admin's database."""
    from app import content  # noqa: PLC0415
    from app.cons import instance  # noqa: PLC0415

    if not content.path().exists():
        return None, False
    return instance.sources(), instance.automatic()


def check(args: argparse.Namespace) -> int:
    from app import imprint  # noqa: PLC0415
    from app.providers import catalogue, sources  # noqa: PLC0415
    from app.providers.catalogue import CatalogueError  # noqa: PLC0415

    errors = warnings = 0
    report: Dict[str, Any] = {}
    settings = config.load_settings(args.config, report)
    print(f"config: {report.get('path')} (version {settings.config_version})")
    for message in report.get("migrated", []):
        _print("info", message)
    for key in report.get("unknown", []):
        _print("WARN", f"unknown key {key!r} is ignored")
        warnings += 1
    for message in report.get("warnings", []):
        _print("WARN", message)
        warnings += 1
    for message in report.get("problems", []):
        _print("ERROR", message)
        errors += 1

    lacking = imprint.missing(settings.imprint)
    if imprint.started(settings.imprint) and lacking:
        shown = "shown as a draft" if settings.imprint.draft else "not published"
        _print("WARN", f"imprint: {', '.join(lacking)} missing or still a placeholder -- {shown}")
        warnings += 1
    elif settings.imprint.draft:
        _print("WARN", "imprint: still marked as a draft")
        warnings += 1

    try:
        catalogue.models()
    except CatalogueError as exc:
        _print("ERROR", f"model catalogue: {exc}")
        return 1

    # In the order the site itself goes by (providers/chain.py default_sources):
    # the admin's choice, then config.json, then automatic (None here).
    origin = "config.json"
    try:
        default_chain = sources.parse(settings.sources, "config.json sources") if settings.sources else None
    except CatalogueError as exc:
        _print("ERROR", f"{exc} -- MOSMIX alone is used instead, unless the admin chose the models")
        errors += 1
        default_chain = sources.DEFAULT
    by_hand, automatic = _admin_choice()
    if by_hand or automatic:
        default_chain, origin = by_hand, "set in the admin"
    _print("ok", "default chain: " + (
        f"{' → '.join(l.model for l in default_chain.forecast)} ({origin})" if default_chain else "automatic, by region"
    ))

    events_path = Path(args.events) if args.events else config.resolve_file(settings.events.file)
    counts = _check_events(events_path, default_chain)
    errors += counts["errors"]
    warnings += counts["warnings"]

    print(f"{errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


def init(args: argparse.Namespace) -> int:
    target = Path(args.directory) if args.directory else config.data_dir()
    if target is None:
        print("No data directory: give one, or set EFW_DATA_DIR.")
        return 2
    target.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", "events.json"):
        destination = target / name
        if destination.exists() and not args.force:
            print(f"kept     {destination} (exists; --force replaces it)")
            continue
        shutil.copyfile(config.ROOT / name, destination)
        print(f"written  {destination}")
    return 0


def schema(args: argparse.Namespace) -> int:
    json.dump(config.Settings.model_json_schema(), sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


def fetch(args: argparse.Namespace) -> int:
    import logging  # noqa: PLC0415

    from app import worker  # noqa: PLC0415

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    needs = worker.plan()
    if not needs:
        print("No open event uses a native DWD model: nothing to fetch.")
        return 0
    for model_id, need in needs.items():
        print(f"{model_id}: {', '.join(sorted(need.labels.values()))}; needed {need.lead_h} h ahead")
    print()
    report = worker.cycle(dry_run=args.dry_run, say=print)
    failed = False
    for entry in report:
        run = entry.get("run")
        when = run.strftime("%Y-%m-%d %H UTC") if hasattr(run, "strftime") else "-"
        extra = ""
        if "estimate_mb" in entry:
            extra = f", steps 0-{entry['last_step']}, ~{entry['estimate_mb']} MB"
        if entry["action"] == "fetched":
            extra += f" (got {entry['size_mb']} MB, {entry['files']} files, {entry['seconds']} s)"
        if entry.get("detail"):
            extra += f" -- {entry['detail']}"
        print(f"  {entry['model']:<12} {entry['action']:<12} {when}{extra}")
        failed = failed or entry["action"] == "error"
    return 1 if failed else 0


def climate_cmd(args: argparse.Namespace) -> int:
    import logging  # noqa: PLC0415

    from app import climate  # noqa: PLC0415
    from app.climate import data  # noqa: PLC0415

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    places = climate.places()
    if not places:
        print("No event with real dates: nothing to fetch.")
        return 0
    for event in places:
        print(f"{event.slug}: {data.window_of(event).name}")
    print()
    done = data.cycle(say=print)
    if not done:
        print("Everything is there.")
    return 1 if any("FAILED" in line for line in done) else 0


def longrange_cmd(args: argparse.Namespace) -> int:
    import logging  # noqa: PLC0415

    from app.longrange import state  # noqa: PLC0415

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    targets = state.wanted()
    if not targets:
        print("No event has days beyond the hourly forecast: nothing to fetch.")
        return 0
    for target in targets:
        dates = target["dates"]
        print(f"{target['event'].slug}: {dates[0]} to {dates[-1]}")
    print()
    done = state.cycle(say=print)
    if not done:
        print("Everything is fresh.")
    return 1 if any("FAILED" in line for line in done) else 0


def password_cmd(args: argparse.Namespace) -> int:
    import getpass  # noqa: PLC0415

    from app import auth  # noqa: PLC0415

    if args.off:
        if args.role != "furcaster":
            print("Only the furcasters' password can be switched off.", file=sys.stderr)
            return 2
        auth.clear_password("furcaster")
        print(f"The furcasters' page is closed until a new password is set ({auth.path()}).")
        return 0
    if args.stdin:
        first = second = sys.stdin.readline().rstrip("\n")
    else:
        first = getpass.getpass(f"New {args.role} password (at least {auth.MIN_LENGTH} characters): ")
        second = getpass.getpass("Again: ")
    if first != second:
        print("The two did not match. Nothing changed.", file=sys.stderr)
        return 1
    try:
        auth.set_password(args.role, first)
    except ValueError as exc:
        print(f"Not set: {exc}.", file=sys.stderr)
        return 1
    print(f"Set. Anyone logged in as {args.role} before is logged out. ({auth.path()})")
    return 0


def freshness_cmd(args: argparse.Namespace) -> int:
    from app.weather import freshness  # noqa: PLC0415

    report = freshness.run(say=(lambda _m: None) if args.json else (lambda m: print(f"  ... {m}", file=sys.stderr)))
    print(json.dumps(report, indent=1, default=str) if args.json else freshness.text(report))
    return 1 if report["problems"] else 0


def mail_cmd(args: argparse.Namespace) -> int:
    from app.signup import letters, mail  # noqa: PLC0415
    from app.config import settings  # noqa: PLC0415

    c = mail.conf()
    if not mail.ready():
        lacking = [f"MAIL_{key.upper()}" for key in ("host", "user", "password", "from") if not c[key]]
        if not settings.site.public_url.startswith("https://"):
            lacking.append("site.public_url (https://...)")
        print(f"No email is sent. Missing: {', '.join(lacking)}.")
        return 1
    print(f"Set up: {c['from']} through {c['host']}:{c['port'] or 587}.")
    if not args.to:
        return 0
    sample = {"name": "Furry Meet", "start": "2027-05-13", "end": "2027-05-16"}
    letter = letters.request_link(sample, f"{settings.site.public_url.rstrip('/')}/add-event", args.lang, 60, bool(c["reply_to"]))
    mail.run_now = True
    sent = []
    mail.send(args.to, letter, "a test", sent.append)
    print("Sent." if sent == [True] else "Not sent: the reason is above.")
    return 0 if sent == [True] else 1


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    p_check = commands.add_parser("check", help="validate config.json, events.json and the model chains")
    p_check.add_argument("--config", help="config.json to read (default: the one the site reads)")
    p_check.add_argument("--events", help="events.json to read (default: the one the site reads)")
    p_check.set_defaults(run=check)

    p_init = commands.add_parser("init", help="seed a data directory with the bundled files")
    p_init.add_argument("directory", nargs="?", help="default: EFW_DATA_DIR")
    p_init.add_argument("--force", action="store_true", help="replace files that exist")
    p_init.set_defaults(run=init)

    p_schema = commands.add_parser("schema", help="print the JSON Schema of config.json")
    p_schema.set_defaults(run=schema)

    p_fetch = commands.add_parser("fetch", help="fetch the native model runs the open events need")
    p_fetch.add_argument("--dry-run", action="store_true", help="only say what would be fetched")
    p_fetch.set_defaults(run=fetch)

    p_long = commands.add_parser("longrange", help="fetch what the long-range outlook needs")
    p_long.set_defaults(run=longrange_cmd)

    p_clim = commands.add_parser("climate", help="fetch what the climate view needs")
    p_clim.set_defaults(run=climate_cmd)

    p_fresh = commands.add_parser("freshness", help="check every upstream for silence, staleness and moves")
    p_fresh.add_argument("--json", action="store_true", help="the whole report as JSON")
    p_fresh.set_defaults(run=freshness_cmd)

    p_pass = commands.add_parser("password", help="set the admin's or the furcasters' password")
    p_pass.add_argument("role", choices=["admin", "furcaster"])
    p_pass.add_argument("--off", action="store_true", help="furcaster only: no password, page closed")
    p_pass.add_argument("--stdin", action="store_true", help="read it from one line of stdin (scripts)")
    p_pass.set_defaults(run=password_cmd)

    p_mail = commands.add_parser("mail", help="whether the site can send email; --to sends a test")
    p_mail.add_argument("--to", help="your own address, for a test letter")
    p_mail.add_argument("--lang", choices=["en", "de"], default="en")
    p_mail.set_defaults(run=mail_cmd)

    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
