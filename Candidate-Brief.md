# Build assessment: Student Issue Triage Copilot (30-minute build)

*Applied AI PM, Learning · 30 minutes to build · 20 minutes to present · use any AI tools you like*

## The situation

We run coding courses for thousands of students across many universities. Every week, issues come in from several places:
- in-app feedback,
- IDE reports,
- instructor tickets,
- program-ops tickets,
- emails.

Today a person reads each issue and decides three things: what it is, how urgent it is, and which team should fix it. Many issues **miss their deadline**, go to **the wrong team**, or **come back** after being "fixed".

**Your job: build a working tool that triages these issues.** Treat it as release 1 of a real product.

## What you get (in this folder)

| File | What it is |
|---|---|
| `issues.csv` | 60 issues: `issue_id, channel, reported_at, reporter_role, university, course, raw_text` |
| `taxonomy.md` | Issue categories and sub-categories, and the team that owns each |
| `priority_policy.md` | Which queue an issue goes to, the P0–P4 points score, deadlines and one override rule |

## What to build

**Core (aim to finish this)**

For every issue, your tool outputs:
1. **category and sub-category** (from `taxonomy.md`);
2. **queue:** Resolution, Initiatives, Route out or Close;
3. **priority and deadline**, with **the points for each check** and whether the override applied;
4. **owner team**;
5. **a one-line summary**.

It must also work on **new** issues, not only these 60. Show us: paste a new one in, or upload a file.

**Stretch (pick any; depth beats breadth)**
- **Duplicates:** group reports of the same problem. Grouping changes the "reach" points.
- **Dashboard:** counts by queue, category and priority; P0 items in order.
- **Self-check:** how do you know your tool is right? Label 10 by hand and measure.
- **Human in the loop:** a reviewer can correct a label, and the correction is kept.
- **Uncertain cases:** what your tool does when it can't tell.

## Rules

- **Any tool is fine:** Claude, ChatGPT, Cursor, Lovable, Bolt, v0, Replit, n8n, Python, or a spreadsheet with AI. **A simple tool that works beats an impressive one that doesn't.**
- The policy and taxonomy are the rules. If you think a rule is wrong, follow it anyway and tell us why.
- Keep your **chat or prompt history**. We'll look at it.
- **Before rejoining, send:**
  - a **link** (a deployed app, a repo or a shared sheet) *or* a 3-minute screen recording;
  - your **output file** (the 60 issues with your labels, as CSV or a sheet);
  - a **one-page note** covering what you built, the key decisions, what you left out and why, and what you'd build next.

## When you rejoin (20 minutes)

1. **Demo (5 min):** run it live, including on one new issue we give you.
2. **Decisions (10 min):**
   - How did you start, and what did you plan before prompting?
   - Where was the AI wrong, and how did you catch it?
   - Walk through 2 issues you found hard.
3. **Next release (5 min):** if the support team started using this on Monday, how would you know in 2 weeks whether it's working?
