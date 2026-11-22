# Lessons learned

Institutional memory for whoever next touches this stack, distilled from the
AoC runtime recovery/redesign work in November 2026. Not a how-to-change
guide (see [CLAUDE.md][] for that) and not user-facing docs (see
[README.md][] for that) — this is what broke, what's fragile, and what to
check before trusting a deploy. Related lessons about the Paperclip
*application* (company/agent behavior, the AoC solver's own design) live in
`pcc-aoc-solver-scala/AGENTS.md`; this file is the infrastructure side.

## This stack is not the source of truth for anything except infrastructure shape

Worth stating explicitly, because it's easy to blur: this repo defines *what
AWS resources should exist* (ECS services/task defs, RDS, EFS, secrets,
networking). It is not, and should never become, a place that tracks
*application* state — which AoC day/part is solved, what image digest is
"the right one" for a given point in history, or anything about company/agent
data. That all lives in Paperclip's own Postgres DB, the `scala3-aoc` GitHub
repo, or the AoC website — see `pcc-aoc-solver-scala/AGENTS.md`'s "where is
the source of truth" section for the fuller version of this problem on the
application side. On the infra side, the one concrete instance of this that
bit us:

- **The deployed `aoc_runtime_image` digest lives only in
  `Pulumi.paperclip.yaml`, which is gitignored.** There is no
  version-controlled record of "what image is actually live" — only
  `pulumi config get aoc_runtime_image` (local) or inspecting the live ECS
  task definition (AWS) can tell you. If this stack is ever managed by more
  than one person/machine, that's a real gap: nothing in git tells you
  whether the deployed image matches current `pcc-aoc-solver-scala` `main`.
  Worth considering whether the digest should be surfaced as a Pulumi stack
  output (readable without `config get`) or recorded in a changelog at
  deploy time, as part of any refactor.

## Deploy workflow gotchas

- **`pulumi preview`/`pulumi up` need `AWS_PROFILE` set explicitly** — they
  fail with "No valid credential sources found" otherwise, even when `aws`
  CLI commands in the same shell work fine (those were invoked with
  `--profile roland`/`AWS_PROFILE` already). This isn't obvious from any
  error message pointing at profile config; just always export
  `AWS_PROFILE=roland` (or whatever the operator's profile is) before any
  Pulumi command against this stack.
- **A digest-only `aoc_runtime_image` config change always previews as
  `+-1 to replace` on the task definition** (create replacement → replace →
  delete original), plus an update on the ECS service. That's expected and
  correct for any image change, not a sign of unrelated drift — don't be
  alarmed by the "replace" verb; it's how Pulumi's AWS provider has to
  express an immutable task-definition revision bump.
- **`pulumi up` returning success does not mean the new tasks are live
  yet.** The service's deployment goes through a rollout
  (`deployments[?status==PRIMARY].rolloutState`) that takes a few minutes
  (observed 2–3.5 minutes across several redeploys this session, old and
  new task definitions coexisting with `running: 1` each until the old one
  drains). Any automation that redeploys and then immediately exercises the
  new code will likely hit the *old* running container. Poll
  `aws ecs describe-services --cluster paperclip --services
  paperclip-aoc-runtime --query 'deployments[?status==\`PRIMARY\`].rolloutState'`
  until `COMPLETED` before trusting a fresh behavior change.
- **EFS persists across a task-definition replacement.** Redeploying a new
  image does *not* reset `aocRuntimeFilesystem` — any staged workspace state
  (stale git checkouts, leftover run directories) survives a redeploy
  unchanged. Don't assume "redeploy" gives you a clean slate for anything
  living on that volume; see `pcc-aoc-solver-scala/AGENTS.md`'s staged-
  workspace section for how badly stale/diverged that state can get in
  practice.
- **The controller service (`paperclip-service`) can restart on its own,
  independent of anything this stack's operator does.** Observed a restart
  mid-session (new task starting, old one draining) with no corresponding
  `pulumi up` from this side. Any script talking to the Paperclip API should
  tolerate a transient 503 with a retry/backoff, not treat it as fatal —
  this is routine ECS behavior, not a sign of a broken deploy.
- **The two-stage AoC runtime deploy (repository first, then service once an
  image digest is configured) was not exercised from scratch this
  session** — every redeploy this session started from an already-existing
  repository and service. If a refactor needs to stand this up fresh (e.g.
  recreating the whole stack), treat that path as unverified and test it
  deliberately rather than assuming it still works as documented in
  `CLAUDE.md`.

## ECS Exec, if you need to inspect the live runtime filesystem

(Fuller version, with recovery recipes, in `pcc-aoc-solver-scala/AGENTS.md`
under "Working with the platform" — summarized here since it's specifically
about resources this stack provisions.)

- `aws ecs execute-command` sessions run as a different user than the
  container's actual `paperclip` user, which trips git's "detected dubious
  ownership" on any repo under `/workspaces`. Set `HOME=/tmp` and
  `git config --global --add safe.directory <path>` per session before
  doing anything else.
- Interactive exec sessions silently truncate on large output (progress
  bars, multi-commit `git log -p`, paged output) — `Cannot perform start
  session: EOF` mid-command, with no indication whether the command itself
  actually finished or not before the session dropped. Use `--no-pager`,
  `GIT_PAGER=cat`, and extract one thing at a time rather than large ranges.
- An ad-hoc exec session has no GitHub credentials (`gh auth status` reports
  logged out) — the real per-run `GH_TOKEN` is injected by Paperclip only
  for orchestrated agent runs, never for a manually-started exec session.
  Don't try to `git push` from inside one; recover content via
  `git format-patch` and push from a real, already-authenticated clone
  instead.

[CLAUDE.md]: CLAUDE.md
[README.md]: README.md
