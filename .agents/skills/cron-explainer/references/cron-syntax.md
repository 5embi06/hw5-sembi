# Cron syntax quick reference

Read this file when the user asks about advanced operators, edge cases, or
non-POSIX cron formats. It is **not** loaded by default — only when the agent
has a question that `SKILL.md` doesn't already answer.

## Field positions

```
┌───────────── minute (0-59)
│ ┌─────────── hour (0-23)
│ │ ┌───────── day of month (1-31)
│ │ │ ┌─────── month (1-12, or JAN-DEC)
│ │ │ │ ┌───── day of week (0-6, Sunday=0; many implementations also accept 7=Sunday)
│ │ │ │ │
* * * * *
```

## Operators

| Symbol | Meaning | Example |
|--------|---------|---------|
| `*`    | every value in the field's range | `* * * * *` (every minute) |
| `,`    | list separator | `0 8,12,17 * * *` (8am, noon, 5pm) |
| `-`    | inclusive range | `0 9-17 * * 1-5` (every hour 9-5, weekdays) |
| `/`    | step | `*/15 * * * *` (every 15 min); `0 8-18/2 * * *` (every 2h, 8-18) |

## Common gotchas the agent should call out

1. **DOM and DOW are OR'd, not AND'd.** `0 0 1 * 1` means "midnight on the 1st of any month, OR any Monday" — *not* "Mondays that fall on the 1st." If both fields are non-`*`, surface this loudly.

2. **Sunday is 0 in POSIX cron.** Most implementations also accept `7` for Sunday, but `0` is canonical.

3. **No timezone field.** Cron runs in whatever timezone the daemon is configured for. Always state the timezone explicitly when communicating about a schedule. Many production incidents come from a dev assuming "midnight" = their local midnight.

4. **DST transitions:**
   - Spring-forward: jobs scheduled in the skipped hour don't run that day.
   - Fall-back: jobs may run twice depending on implementation.
   - The `croniter` library this skill uses fires once per logical local time.

5. **Feb 29 (`0 0 29 2 *`):** Only fires in leap years. The script flags this.

6. **Unreachable expressions:** `0 0 31 4 *` is syntactically valid but never fires (April has no 31st). `croniter` skips silently. The skill does not currently flag this — note it as a limitation if relevant.

## Common patterns (cheat sheet)

| Expression          | Meaning                                |
|---------------------|----------------------------------------|
| `0 * * * *`         | Every hour, on the hour                |
| `*/15 * * * *`      | Every 15 minutes                       |
| `0 9 * * 1-5`       | 9 AM, weekdays                         |
| `0 0 * * 0`         | Midnight every Sunday                  |
| `0 0 1 * *`         | Midnight, first of every month         |
| `0 0 1 1 *`         | New Year's Day midnight                |
| `30 2 * * *`        | 2:30 AM daily (good for batch jobs)    |
| `0 9-17 * * 1-5`    | Every hour, business hours, weekdays   |
| `0 0,12 * * *`      | Midnight and noon every day            |

## Non-standard formats this skill rejects (and what they are)

| Format | Shape | Tell-tales | Where it's used |
|--------|-------|-----------|-----------------|
| **Quartz**            | 6-field `s m h dom mon dow` or 7-field with year | Has `?`, `L`, `W`, `#` operators; 6+ fields | Java, Spring `@Scheduled`, Quartz Scheduler |
| **AWS EventBridge**   | 6-field with `?` for DOM or DOW (mutually exclusive) | Uses `L` for last day of month | AWS scheduled rules |
| **systemd OnCalendar**| Word-based: `Mon..Fri *-*-* 09:00:00` | Looks nothing like cron | systemd `.timer` units |
| **Macros**            | `@reboot`, `@yearly`, `@daily`, `@hourly` | Starts with `@` | Most cron daemons (vixie-cron) |

When the user pastes one of these, do not guess at a 5-field equivalent silently — explain what they have and either (a) ask if they want help converting, or (b) point them to the right docs.
