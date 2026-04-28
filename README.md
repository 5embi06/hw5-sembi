# hw5-sembi — `cron-explainer`

**Author:** Sivasembian Muthuvelan
**Course:** Generative AI, Week 5 (Build a Reusable AI Skill)

**📹 Video walkthrough:** `<paste your Zoom Cloud or unlisted YouTube link here>`

---

## What this skill does

`cron-explainer` is a project-level skill that turns a 5-field POSIX cron expression into:

1. A plain-English summary of what the schedule means
2. A field-by-field breakdown (minute / hour / day-of-month / month / day-of-week)
3. The next *N* projected run times in any IANA timezone (with weekday labels)

It also surfaces two common bug-class advisories: leap-year-only schedules (`0 0 29 2 *`) and the POSIX OR-semantics trap when both day-of-month and day-of-week are set.

The skill **declines** non-5-field formats — Quartz (6/7-field), AWS EventBridge, systemd `OnCalendar=`, and `@reboot`/`@yearly` macros — with a clear error rather than silently guessing.

## Why I chose this task

Cron is a category where LLMs are confidently wrong. Models can paraphrase a cron expression, but they routinely miscompute the next run time when the schedule involves:

- DST transitions
- Leap days
- The DOM/DOW OR-vs-AND semantics most engineers get wrong on first try
- Step expressions like `*/7` against a non-divisible range

The `croniter` library is a battle-tested implementation of POSIX cron arithmetic, so the right division of labor is: **the model does the language work (recognizing intent, picking timezones, formatting output, calling out gotchas), and the script does the math**. That is exactly the kind of task the assignment asks for — one where prose alone cannot reliably do the job.

This is also a skill I would actually keep in my dotfiles. Every time I deploy a cron job at ParaLeagle AI or in coursework I want to verify "yes, this fires when I think it does" without manually walking through fields.

## How to use

### Setup

```bash
pip install -r .agents/skills/cron-explainer/requirements.txt
```

### Direct script use

```bash
python .agents/skills/cron-explainer/scripts/explain_cron.py "0 9 * * 1-5" \
    --tz America/New_York --count 5
```

Output is JSON on stdout, exit code `0` on success, `2` on any validation error.

### Use through an agent (Claude Code)

From a project root that contains the `.agents/skills/cron-explainer/` folder, ask Claude Code things like:

- "What does `0 9 * * 1-5` mean and when does it next run? I'm in New York."
- "Will `0 0 29 2 *` actually fire this year?"
- "Explain this Quartz cron: `0 0 12 ? * MON-FRI`"

Claude Code reads `SKILL.md`, decides this skill applies, runs the script, and formats the JSON into a clean human response.

## What the script does

`scripts/explain_cron.py`:

- **Field-count gate:** rejects 6/7-field expressions and `@`-macros with specific `error_kind` codes (`non_standard_6_field`, `non_standard_7_field`, `macro_unsupported`)
- **Timezone validation:** uses `zoneinfo.ZoneInfo` so only valid IANA names pass
- **Syntactic validation:** `croniter.is_valid` before any computation
- **Field explanation:** hand-rolls plain-English descriptions for `*`, ranges (`1-5`), lists (`1,15,30`), steps (`*/15`, `8-18/2`), and named months/weekdays
- **Projection:** uses `croniter.get_next` to compute exactly N upcoming runs with weekday labels and a human-readable timestamp string
- **Advisory notes:** flags leap-year-only schedules and DOM-AND-DOW OR-trap automatically

The output is a single JSON object the agent parses — no fragile screen-scraping.

## Test cases (the three the assignment requires)

1. **Normal:** `"0 9 * * 1-5"` in `America/New_York` → "Every weekday at 9:00 AM ET" + 5 next runs.
2. **Edge:** `"0 0 29 2 *"` → projects only leap years (2028, 2032, 2036) and emits the leap-year advisory note.
3. **Decline / cautious:** `"0 0 12 ? * MON-FRI"` (Quartz 6-field with `?`) → `ok: false`, `error_kind: non_standard_6_field`, and the agent points the user at the Quartz/EventBridge docs instead of guessing a 5-field equivalent.

A bonus test (`"0 0 1 * 1"` in UTC) confirms the OR-trap advisory: next run is May 1 (Friday — by day-of-month) and the run after is May 4 (Monday — by day-of-week), proving the schedule fires on either condition.

## What worked well

- **Clean separation of concerns.** The model recognizes "this looks like a cron question," routes timezones, and formats the answer. The script does the date math. Neither side does the other's job.
- **Progressive disclosure.** `SKILL.md` is short (under 100 lines of body) and high-signal. `references/cron-syntax.md` is loaded only when the agent needs to disambiguate operators or explain non-POSIX formats. The script itself is "level 3" disclosure — the agent never sees its source unless it explicitly opens it.
- **Specific error codes.** `error_kind` lets the agent give a tailored response per failure mode (Quartz vs. macro vs. wrong field count vs. bad timezone) instead of one generic apology.

## What limitations remain

- 5-field POSIX cron only — `@reboot`, `@yearly`, etc. are deliberately rejected
- Projects from "now" only (no custom as-of timestamp)
- Doesn't catch semantically valid but unreachable expressions (e.g. `0 0 31 4 *`); `croniter` skips and the skill doesn't currently flag it
- IANA timezones only; abbreviations like `EST` happen to work in `zoneinfo` but are discouraged in the skill prompt because they're ambiguous (does `IST` mean Irish, Indian, or Israeli Standard Time?)

## Folder structure

```
hw5-sembi/
├── .agents/
│   └── skills/
│       └── cron-explainer/
│           ├── SKILL.md
│           ├── requirements.txt
│           ├── scripts/
│           │   └── explain_cron.py
│           └── references/
│               └── cron-syntax.md
└── README.md
```
