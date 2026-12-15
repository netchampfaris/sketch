---
name: brief
description: Decides whether a new Sketch prototype request is clear enough to build, and if not, asks at most two short rounds of questions with a recommended answer each, then builds and states its assumptions. Use before create_prototype or the first build of a new screen, app or feature, especially when the request is thin ("make me a dashboard", "a CRM", "an app for my gym"). Skip it for changes to an existing prototype.
---

# Checking the brief

A good prototype needs three things. A generic one is missing at least one.

1. **What it is**: a leave tracker, an invoice list.
2. **Who uses it**: a role or a kind of person, "HR managers at a 40-person company".
3. **The one job**: what they come to get done, "approve leave without opening each request".

## Count before asking

Read the request, the conversation so far and any attached file. Lines like
`Build:`, `For:` and `Job:`, a named role, and a task verb ("approve", "chase",
"find", "compare") all count. If all three are covered, ask nothing.

**Skip this skill entirely** when the person is changing an existing prototype,
says "just build it" or "don't ask", or nobody can answer (you run unattended
or as a subagent). Build with defaults and state them.

**Never ask** what was already said, or what you can find out: an existing
prototype's files, an app's doctypes when you are in its repo, components,
names, sample data, colours.

## Round 1: at most 3 questions

- One message, at most 3 questions, usually 1 or 2. Who first, then the job.
- Each question has 2 to 4 answers guessed from this request, the likeliest
  first and marked as your recommendation, even "what is it?". Use the client's question tool if it
  has one; otherwise a short numbered list.
- Ask about phone vs. desktop, roles, or situations (first use, hundreds of
  items, errors, view-only) only when the request hints they matter.
- End with: "Or say *just build it* and I'll go with my recommendations."

```
Two quick questions before I build:
1. Who will use this?
   a) Gym members booking classes (recommended)  b) Front-desk staff  c) The owner
2. What's the one thing they come to do?
   a) Book tonight's class in two taps (recommended)  b) Track attendance  c) Sell memberships
Or say "just build it" and I'll go with my recommendations.
```

## Round 2: only for an open product decision

If the answers still leave a real product-design decision open, one that would
change the screens you build (one screen or a flow, who approves, what the
main unit is), ask up to 3 more in the same form. A fuzzy idea ("something so
support stops losing promises") usually needs this round: offer 2 or 3
directions as answers, plus "Build them as options to compare" (see the
`variants` skill).

Never a third round. Partial answers are fine: default the rest.

## Then build

Don't ask for approval. State what you assumed in one line and start:

> Building a class-booking app for gym members, built around booking tonight's
> class: schedule plus class detail, phone first, with First use and Many items
> as demo states.

Defaults when the person doesn't care: the likeliest user and job; a main screen
plus one detail view; desktop with the phone layout checked (phone first when
the job happens on the move); First use, Many items and Long text as
`useDemoState` states.

At `commit`, `prompt` is the original request word for word, then each answer
on its own line.
