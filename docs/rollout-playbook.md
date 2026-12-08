# Rollout playbook

What we actually did, in order. Kept here so the next team doing something similar
doesn't start from zero.

## Phase 0: shadow mode (weeks 1-2)

- 2 teams, 6-7 devs who volunteered.
- Outputs delivered after `json.loads`, full validation run afterwards and logged.
- Goal was to get a baseline, not to protect anyone yet. That turned out to be naive
  (see INC-0001).

## Phase 1: enforced guardrails (week 3+)

- Parser + schema + policy enforced. Prompt pinned.
- Same 2 teams. We wanted a full week of `malformed_returned == 0` before adding anyone.

## Phase 2: gradual expansion (weeks 4-8)

- Roughly one new team per week, added to `pilot.teams` via PR.
- Weekly report (`codemod-rollout-report`) posted in the migration channel. Three
  numbers only: malformed returned, active devs, PRs per dev.
- Prompts and harness stayed private. Teams that wanted more filed exceptions.

## What we looked at to decide "safe and not slower"

- **Safety:** malformed outputs returned to developers. Has to be 0.
- **Speed:** merged PRs per developer per week for pilot devs. Can't drop.
- **Adoption:** active devs and teams per week. Should go up on its own.
- Error logs by code, to see which failure shapes are still common.

If safety holds but velocity drops, the guardrails are too strict or the retries are
too slow. If velocity holds but malformed goes up, stop and pin.

## Stakeholders

Most of the pushback we expected never came, mostly because the pilot was small and
every conversation started with the weekly numbers. Engineering managers cared about
velocity, security cared about the policy checks and the exception process, staff
engineers cared about the architecture tests. Each group got the part of the report
they cared about.
