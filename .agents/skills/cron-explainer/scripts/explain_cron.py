#!/usr/bin/env python3
"""
explain_cron.py — Validate a 5-field POSIX cron expression, explain each field
in plain English, and project the next N scheduled runs in a chosen IANA timezone.

This is the deterministic core of the `cron-explainer` skill. The agent calling
this script is responsible for natural-language framing; this script is
responsible for being correct.

Usage:
    python explain_cron.py "0 9 * * 1-5" --tz America/New_York --count 5
    python explain_cron.py "0 0 29 2 *" --count 3
    python explain_cron.py "0 0 12 ? * MON-FRI"   # rejected as 6-field/Quartz

Output: JSON to stdout. Exit code 0 on success, 2 on any validation error.
"""

import argparse
import json
import sys
from datetime import datetime

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover  (Python <3.9)
    print(json.dumps({
        "ok": False,
        "error_kind": "python_too_old",
        "error": "Python 3.9+ required (needs the zoneinfo module)."
    }))
    sys.exit(2)

try:
    from croniter import croniter, CroniterBadCronError
except ImportError:
    print(json.dumps({
        "ok": False,
        "error_kind": "missing_dependency",
        "error": "Missing dependency `croniter`. Install with: pip install croniter"
    }))
    sys.exit(2)


FIELD_NAMES = ["minute", "hour", "day_of_month", "month", "day_of_week"]
MONTH_NAMES = [
    None, "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
DOW_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _explain_token(token: str, field: str) -> str:
    """Plain-English description of one cron token within one field."""
    label = field.replace("_", " ")

    if token == "*":
        return f"every {label}"

    # Step: */N or A/N or A-B/N
    if "/" in token:
        base, step = token.split("/", 1)
        if base == "*":
            return f"every {step} {label}{'s' if not label.endswith('s') else ''}"
        if "-" in base:
            a, b = base.split("-", 1)
            return f"every {step} {label}s in range {a}-{b}"
        return f"every {step} {label}s starting at {base}"

    # List: A,B,C
    if "," in token:
        return f"{label} in [{token}]"

    # Range: A-B
    if "-" in token:
        a, b = token.split("-", 1)
        if field == "month":
            return f"{MONTH_NAMES[int(a)]} through {MONTH_NAMES[int(b)]}"
        if field == "day_of_week":
            return f"{DOW_NAMES[int(a) % 7]} through {DOW_NAMES[int(b) % 7]}"
        return f"{label} {a} through {b}"

    # Single value
    if field == "month":
        return f"in {MONTH_NAMES[int(token)]}"
    if field == "day_of_week":
        return f"on {DOW_NAMES[int(token) % 7]}"
    return f"{label} = {token}"


def _summarize(field_explanations: dict) -> str:
    """One-sentence summary of the whole schedule.

    Heuristic — not exhaustive, but covers the common shapes well.
    The agent can rephrase this; it's a starting point.
    """
    m = field_explanations["minute"]["raw"]
    h = field_explanations["hour"]["raw"]
    dom = field_explanations["day_of_month"]["raw"]
    mon = field_explanations["month"]["raw"]
    dow = field_explanations["day_of_week"]["raw"]

    parts = []

    # Time of day
    if m.isdigit() and h.isdigit():
        parts.append(f"at {int(h):02d}:{int(m):02d}")
    elif m == "*" and h == "*":
        parts.append("every minute")
    elif m.startswith("*/") and h == "*":
        parts.append(f"every {m[2:]} minutes")
    elif m == "0" and h == "*":
        parts.append("every hour on the hour")
    else:
        parts.append(f"minute={m}, hour={h}")

    # Day of week / day of month
    if dow != "*" and dom == "*":
        parts.append(field_explanations["day_of_week"]["explained"])
    elif dom != "*" and dow == "*":
        parts.append(f"on {field_explanations['day_of_month']['explained']}")
    elif dow != "*" and dom != "*":
        parts.append(
            f"when day-of-month matches ({dom}) OR day-of-week matches ({dow}) — POSIX cron treats these as OR, not AND"
        )

    # Month
    if mon != "*":
        parts.append(field_explanations["month"]["explained"])

    return ", ".join(parts).capitalize() + "."


def _field_count_check(expr: str):
    """Reject non-5-field formats with a specific error code."""
    fields = expr.strip().split()
    if len(fields) == 6:
        return (
            "non_standard_6_field",
            "6-field cron (with seconds) is not supported. This looks like Quartz, "
            "Spring `@Scheduled`, or AWS EventBridge format. This skill handles "
            "only 5-field POSIX cron (minute hour day-of-month month day-of-week).",
        )
    if len(fields) == 7:
        return (
            "non_standard_7_field",
            "7-field cron (Quartz with year) is not supported. Use a 5-field "
            "POSIX cron expression.",
        )
    if expr.strip().startswith("@"):
        return (
            "macro_unsupported",
            f"Cron macros like '{fields[0]}' (@reboot, @yearly, @daily, etc.) are "
            "not yet supported by this skill. Convert to a literal 5-field expression.",
        )
    if len(fields) != 5:
        return (
            "wrong_field_count",
            f"Expected 5 fields (minute hour day-of-month month day-of-week), got "
            f"{len(fields)}.",
        )
    return None


def explain(expr: str, tz_name: str = "UTC", count: int = 5) -> dict:
    expr = expr.strip()
    if not expr:
        return {"ok": False, "error_kind": "empty", "error": "Empty expression.", "expression": expr}

    issue = _field_count_check(expr)
    if issue:
        return {"ok": False, "error_kind": issue[0], "error": issue[1], "expression": expr}

    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return {
            "ok": False,
            "error_kind": "bad_timezone",
            "error": (
                f"Unknown timezone '{tz_name}'. Use IANA names like "
                "'America/New_York', 'Europe/London', 'Asia/Kolkata'."
            ),
            "expression": expr,
        }

    if not croniter.is_valid(expr):
        return {
            "ok": False,
            "error_kind": "invalid_expression",
            "error": "Cron expression failed syntactic validation.",
            "expression": expr,
        }

    if count < 1 or count > 100:
        return {
            "ok": False,
            "error_kind": "bad_count",
            "error": "count must be between 1 and 100.",
            "expression": expr,
        }

    fields = expr.split()
    field_explanations = {
        FIELD_NAMES[i]: {"raw": fields[i], "explained": _explain_token(fields[i], FIELD_NAMES[i])}
        for i in range(5)
    }

    now = datetime.now(tz)
    try:
        itr = croniter(expr, now)
        next_runs = []
        for _ in range(count):
            run_dt = itr.get_next(datetime)
            # croniter returns naive-local in many configs; force tz-aware.
            if run_dt.tzinfo is None:
                run_dt = run_dt.replace(tzinfo=tz)
            next_runs.append({
                "iso": run_dt.isoformat(),
                "weekday": DOW_NAMES[(run_dt.weekday() + 1) % 7],  # weekday(): Mon=0, we want Sun=0
                "human": run_dt.strftime("%a, %b %d, %Y — %I:%M %p %Z").replace(" 0", " "),
            })
    except (CroniterBadCronError, ValueError) as e:
        return {
            "ok": False,
            "error_kind": "computation_failed",
            "error": str(e),
            "expression": expr,
        }

    # Surface specific gotchas as advisory notes (not errors).
    notes = []
    if fields[2] == "29" and fields[3] == "2":
        notes.append("Runs only occur in leap years (Feb 29).")
    if fields[2] != "*" and fields[4] != "*":
        notes.append(
            "Both day-of-month and day-of-week are set. POSIX cron treats this as OR, "
            "not AND — the job fires when EITHER field matches."
        )

    return {
        "ok": True,
        "expression": expr,
        "timezone": tz_name,
        "current_time": now.isoformat(),
        "summary": _summarize(field_explanations),
        "fields": field_explanations,
        "next_runs": next_runs,
        "notes": notes,
    }


def main() -> None:
    p = argparse.ArgumentParser(
        description="Explain and project a 5-field POSIX cron expression.",
    )
    p.add_argument("expression", help='Cron expression, e.g. "0 9 * * 1-5"')
    p.add_argument(
        "--tz", default="UTC",
        help="IANA timezone, e.g. 'America/New_York' (default: UTC)",
    )
    p.add_argument(
        "--count", type=int, default=5,
        help="How many upcoming runs to compute (default: 5, max 100)",
    )
    args = p.parse_args()

    result = explain(args.expression, tz_name=args.tz, count=args.count)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result.get("ok") else 2)


if __name__ == "__main__":
    main()
