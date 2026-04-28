---
name: cron-explainer
description: Validates a 5-field POSIX cron expression, explains it in plain English, and computes the next N scheduled run times in a chosen IANA timezone. Use this skill whenever the user pastes a cron expression, asks "what does this cron mean", asks when a cron job will next run, wants to verify a schedule, or needs to debug a cron schedule that "isn't running when expected." Trigger this even when the user does not say the word "skill" or "cron" — any 5-field, space-separated string of digits/asterisks/slashes/commas/dashes (e.g. `0 9 * * 1-5`) is a strong signal. Also trigger when the user asks to convert a verbal schedule like "weekdays at 9am ET" into cron, since the script can verify the resulting expression by projecting it.
---

# cron-explainer

A skill for analyzing 5-field POSIX cron expressions: validating them, explaining what they mean in plain English, and computing the exact next N runs in a chosen timezone.

## When to use

Trigger this skill whenever the user:
- Pastes a cron expression (e.g. `0 9 * * 1-5`) and asks anything about it
- Asks "when will my cron job next run?" or "what does this schedule mean?"
- Wants to debug a schedule that "isn't running when expected"
- Asks to convert a verbal schedule (e.g. "weekdays at 9am ET") to cron
- Compares two cron expressions

Any 5-field, space-separated string of digits/asterisks/slashes/commas/dashes is a strong signal even if the user doesn't use the word "cron".

## When NOT to use

This skill handles **5-field POSIX cron only**. Do not use it for, and politely decline if the user pastes:
- 6-field cron with seconds (Quartz / Spring `@Scheduled`)
- 7-field Quartz cron (with year)
- AWS EventBridge cron (uses `?` and 1-indexed DOW)
- systemd `OnCalendar=` timers (different syntax entirely)
- Macros like `@reboot`, `@yearly`, `@hourly` (the script does not handle them today)

The script will detect 6/7-field formats and return a clear error. When this happens, explain the mismatch and point the user to the right tool (Quartz docs, AWS EventBridge docs, etc.) rather than guessing.

## Inputs

- **expression** (required): The cron string, e.g. `"0 9 * * 1-5"`
- **timezone** (optional): IANA timezone name, e.g. `"America/New_York"`. Default: `UTC`.
- **count** (optional): How many upcoming runs to project. Default: 5. Practical cap: 20.

If the user says "ET", "Eastern", "PT", "IST" etc., translate to the canonical IANA name (`America/New_York`, `America/Los_Angeles`, `Asia/Kolkata`) before calling the script.

## Workflow

1. Identify the cron expression in the user's message.
2. Identify a timezone if mentioned. If none is mentioned, default to UTC and **say so explicitly** in the response — cron without a timezone is a footgun.
3. Run the script:
   ```bash
   python .agents/skills/cron-explainer/scripts/explain_cron.py "<expression>" --tz <iana_tz> --count <n>
   ```
4. Parse the JSON output.
5. If `ok: false`, present the error clearly and suggest the right tool. Do not try to fix the expression silently.
6. If `ok: true`, present:
   - A one-sentence plain-English summary of the schedule
   - Each field broken down (minute / hour / day-of-month / month / day-of-week)
   - The next N runs formatted as a clean bulleted list in the user's timezone, with weekday labels

If the user asks anything outside the script's scope (advanced operators, Quartz format, OR-vs-AND semantics), consult `references/cron-syntax.md`.

## Expected output format

A short, scannable response like:

> **Schedule:** Every weekday at 9:00 AM Eastern Time.
>
> **Fields:**
> - minute `0` → minute = 0
> - hour `9` → hour = 9
> - day-of-month `*` → every day
> - month `*` → every month
> - day-of-week `1-5` → Monday through Friday
>
> **Next 5 runs (America/New_York):**
> - Mon, Apr 27, 2026 — 9:00 AM
> - Tue, Apr 28, 2026 — 9:00 AM
> - …

## Important checks the agent must apply

- **Always echo the timezone you used.** If you defaulted to UTC, say "(defaulting to UTC because no timezone was specified)".
- **DOM + DOW interaction:** if the expression has both day-of-month and day-of-week set to non-`*` values, note that POSIX cron treats these as **OR**, not AND. This is a common bug source.
- **Leap-year-only schedules:** if day-of-month is `29` and month is `2`, point out that runs only happen in leap years.
- **Don't "improve" the user's expression.** Explain what they have unless they ask for a rewrite.

## Limitations

- 5-field POSIX cron only (see "When NOT to use")
- No `@reboot` / `@yearly` macros
- Projects from current time only — no custom "as-of" timestamp
- IANA timezones only (`America/New_York`, not `EST`)
- Does not flag semantically valid but unreachable expressions (e.g. `0 0 31 4 *` — April has no 31st; `croniter` will simply skip)
