# GitHub merge queue for roc-ops/Portrayal

Research for #1965 (map #1961, "Pull requests that don't hurt"). Read on
2026-11-30. Local facts are from `origin/main` at a689367b1. GitHub facts are
from docs.github.com and are quoted. Where these notes infer something the docs
do not state, they say so.

## Answer

**Not as the repository stands: the queue is not available on it.**
`roc-ops` is a personal account, not an organization, and GitHub offers merge
queues only to repositories that organizations own. Once the repository has an
organization owner (see "The blocker" below), the queue works with the
required checks `lint` and `build` on GitHub-hosted runners, and Actions costs
nothing in a public repository. Turning it on means adding a `merge_group`
trigger, plus a `build` that a pull request can report without the full suite
(see "Keeping pull request runs light").

What it would replace:

| Today | With a merge queue |
| --- | --- |
| The `full-gates` label (the full run on each pull request's head) | **Replaced.** The full run happens on the `merge_group` ref instead. |
| The second full run (the train's dispatched run on top of the label runs) | **Replaced.** Each queue entry gets one full run, on the tree that will land. |
| `.github/merge-train.py` (combined branch, one run, merges in order) | **Replaced** for building, testing and ordering. **Not replaced** for its readiness checks (`REVIEW: approve`, `**Door:**`, `OWNER DECISION`). |
| The merge agent | **Shrinks.** It still has to check readiness, and then it runs `gh pr merge`, which only adds the pull request to the queue. It no longer waits for runs or orders merges. |

Cost per batch: there are no Actions minutes to pay for in a public
repository. Wall-clock time is about one full run (31 to 42 min) when the
queue builds all of a batch's entries side by side. A failed entry is taken
out of the queue, and the entries behind it are rebuilt without it, which
costs one more full run of wall-clock time.

## The blocker: the owner is a personal account

- `gh api users/roc-ops` returns `"type": "User"`, and
  `gh api repos/roc-ops/Portrayal` returns `owner.type: "User"` with no
  `organization`. `gh api users/roc-ops/orgs` is empty.
- GitHub: "Pull request merge queues are available in any public repository
  owned by an organization, or in private repositories owned by organizations
  using GitHub Enterprise Cloud."
  ([Managing a merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue),
  the product callout at the top of the page)
- `docs/merging.md` already says the same thing ("It is not available here
  because the repository belongs to a personal account"). The ticket's premise
  of "a public org repo" is wrong.

There are two ways to get an organization owner. Both are one-way, both are
owner decisions, and neither is in this ticket's scope:

1. **Convert `roc-ops` into an organization.** The name stays the same, so no
   URL changes. You first need a new personal account to sign in with,
   because the converted account can no longer sign in. The `gh` login that
   the agents use today is `roc-ops` itself, and it is the repository's only
   collaborator, so every agent credential would have to move.
   ([Converting a user into an organization](https://docs.github.com/en/account-and-profile/how-tos/account-management/converting-a-user-into-an-organization))
2. **Rename the personal account, create an organization called `roc-ops`,
   and transfer the repository to it.** GitHub's docs describe this route as
   the way to keep the name. A transfer keeps the issues, pull requests,
   secrets and webhooks, and it redirects the old links. ("All links to the
   previous repository location are automatically redirected".)
   ([Transferring a repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository))

Not checked: how either route affects the npm release workflow's provenance
(#526) and the portrayal-site repository's references.

## Current protection (read-only)

`gh api repos/roc-ops/Portrayal/branches/main/protection`:

- Required checks are `lint` and `build`, both from app 15368 (GitHub
  Actions), with `strict: false`. A branch does not have to be up to date.
- `enforce_admins: true`. No approving reviews are required (count 0).
- `gh api repos/roc-ops/Portrayal/rulesets` returns `[]`, so no rulesets are
  set.
- The only merge method allowed is a merge commit. Squash and rebase are off.

The queue can be configured from classic branch protection ("Require merge
queue") or from a ruleset (rule `merge_queue`). Both offer the same settings
([About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches#require-merge-queue);
[REST: rules](https://docs.github.com/en/rest/repos/rules)). One limit: "A
merge queue cannot be enabled with branch protection rules that use wildcard
characters (`*`) in the branch name pattern." That does not affect `main`.

## How the queue runs checks

- "You **must** use the `merge_group` event to trigger your GitHub Actions
  workflow when a pull request is added to a merge queue … Otherwise, status
  checks will not be triggered … The merge will fail as the required status
  check will not be reported. The `merge_group` event is separate from the
  `pull_request` and `push` events."
  ([Events that trigger workflows: merge_group](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#merge_group))
  The only activity type is `checks_requested`. `GITHUB_SHA` and
  `GITHUB_REF` are the merge group's own (the ref is a temporary
  `gh-readonly-queue/main/...` branch).
- "Merge queue and pull requests checks are coupled and configured under
  branch protection rules or rulesets." (Managing a merge queue.) **There is
  one list of required checks for both events.** You cannot require
  `light suite` on a pull request and `build` only in the queue.
- "Once a pull request has passed all required branch protection checks, a
  user with write access to the repository can add the pull request to the
  queue." (Managing a merge queue.) **So both `lint` and `build` must already
  be satisfied on the pull request before it can join the queue,** and the
  queue then needs them reported again on the merge group.
- `workflow_dispatch` checks never count for a pull request or a ruleset. The
  events whose checks count are `push`, `pull_request`,
  `pull_request_review`, `pull_request_target`, `deployment` and
  `deployment_status`, and "Merge queues require the separate `merge_group`
  event."
  ([Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks))
  This is the same lesson gates.yml records from #1398.

## Keeping pull request runs light

**Does each required check name have to be reported on both events?** Yes, as
a satisfied check on the pull request and as a real result on the merge group.
"Satisfied" includes skipped: "Successful check statuses are `success`,
`skipped`, and `neutral`", and "A job is skipped by a conditional → The job
reports 'Success'." (Troubleshooting required status checks.) Two other cases
behave differently. A workflow that does not run at all (filtered by path or
branch) leaves the check "Pending", which blocks the merge. A job skipped
because a job it `needs` failed "may not block merging".

Today a light pull request run names its verdict `light suite` and reports no
`build`. Under the queue that pull request could never be enqueued, and
`gh pr merge` would turn on auto-merge and wait for a check that never comes.
The design that follows from the docs (an inference, to be prototyped):

1. Add `merge_group: { types: [checks_requested], branches: [main] }` to
   `on:` (this is the change #1054 asks for).
2. On a pull request, a job with the **static** name `build` and
   `if: github.event_name == 'merge_group'` (or "tier is full") is skipped. It
   reports Success, so the pull request can be enqueued after its light run.
   This is exactly the "skipped `build` reads as passing" behaviour that
   gates.yml guards against on drafts (#867). Here that behaviour is
   acceptable only because "Require merge queue" plus `enforce_admins` leave
   the queue as the only way into `main`, and the queue runs the real `build`.
3. On `merge_group`, the existing tier expression already picks **full**: it
   is `event_name != 'pull_request' || …`. The `dist`, `tests` and `build`
   conditions exclude only `push` and drafts, so the full suite runs. The
   verdict job must keep `if: !cancelled()` and its "every job passed" step,
   so that a failed shard fails `build` rather than skipping it. A skip would
   read as a pass in the queue too.
4. Use a static job name for the required check. The current job is named by
   an expression (`needs.dist.outputs.tier == 'full' && 'build' || 'light
   suite'`), and the docs do not say what name a job reports when it is skipped
   before its `needs` outputs exist. Test it in a prototype rather than assume.

Other places in gates.yml that would need the event added (from reading the
file; not exhaustive):

- `lint`'s "devicelock against the base" passes on any event other than
  `pull_request`. On `merge_group` it should compare with the commit's first
  parent too.
- `HEAD_SHA: github.event.pull_request.head.sha` and `PR:` in the `test time`
  and `test budget` steps are empty on `merge_group`. Those steps also look up
  "the newest merged pull request's" run, and that run would now be a
  merge-group run.
- The concurrency group includes `github.ref`, which is unique for each merge
  group, so queue runs do not cancel each other. Removing or reordering an
  entry makes GitHub rebuild it anyway.

## Queue settings that matter here

From Managing a merge queue and the REST `merge_queue` rule parameters:

- **Merge method:** merge, rebase or squash. Use merge, to keep today's
  `--merge`.
- **Build concurrency** (`max_entries_to_build`, 1 to 100): "the maximum
  number of `merge_group` webhooks to dispatch … throttling the total amount
  of concurrent CI builds."
- **Only merge non-failing pull requests** (`grouping_strategy`): ALLGREEN
  means "the merge commit … for each PR in the group must pass all required
  checks". HEADGREEN means "only the commit at the head of the merge group …
  must pass", which forgives an intermittent failure on an earlier entry.
- **Merge limits** (min and max group size, 1 to 100, plus a wait time of 0
  to 360 min): "Merge limits do not combine `merge_group` **builds**. Merge
  limits only affect merges to the base branch once one or more
  `merge_group` has satisfied build checks."
- **Status check timeout** (`check_response_timeout_minutes`, 1 to 360). After
  that, a check that has not reported counts as failed. The longest recent
  full run was 42 min, so 60 to 90 min would do.

## Cost per batch

Measured: the last eight nightly full runs, 2026-11-23 to 2026-11-30, took
28 to 42 min of wall-clock time. On run 46382195262 (30.8 min) the jobs
summed to **about 86 runner-minutes**: `dist` 11.2, `lint` 5.8, the four
`tests` shards 14.0 to 19.1 each, and `build` 0.3.

- **Money: none.** "Standard GitHub-hosted runners in public repositories"
  are free and do not use up included minutes
  ([GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)).
  Larger runners are billed even in public repositories.
- **Builds:** the docs' examples give each entry its own merge group
  (`main/pr-1` holds #1, `main/pr-2` holds #1 and #2), and merge limits "do
  not combine" builds. A batch of k pull requests therefore costs **k full
  runs, about 86k runner-minutes**, all free. Not confirmed in the docs:
  whether the queue puts several pull requests into one build when build
  concurrency is lower than the queue length. A one-week trial would show it.
- **Wall-clock time:** with build concurrency of k or more, the k builds run
  side by side and the batch lands in about one full run, **about 30 to
  45 min**. With build concurrency 1 the builds run one after another, k × 30
  to 45 min.
- **Runner ceiling:** a full run uses up to 6 jobs at once (lint, dist, and
  the 4 shards overlapping lint). GitHub's limit on concurrent standard hosted
  jobs is 20 on Free, 40 on Pro and 60 on Team
  ([Actions limits](https://docs.github.com/en/actions/reference/limits)). On
  a Free organization, about three full queue builds fit at once, alongside
  the light pull request runs, before jobs start to wait. Set build
  concurrency to about 3.
- **Compared with today:** a set of k pull requests through the train costs k
  `full-gates` runs plus one train run, k+1 full runs. In wall-clock time
  that is the label runs, then the train run (about 20 min, per
  `merge-train.py`), then the agent's merges: roughly two full runs end to
  end, before the agent's own time. The queue makes it about one full run,
  with no agent waiting.

## A failing batch

From Managing a merge queue, "Failing CI":

- An entry with "failed required status checks or conflicts with the base
  branch … will be removed from the queue. The pull request timeline will
  display the reason."
- The entries behind it are rebuilt without it. In GitHub's example, #1 fails,
  `main/pr-2` is recreated "to only contain changes from the target branch
  and pull request #2", and that is merged "without pull request #1
  included." The price is one more full run (30 to 45 min) for everything
  behind the failed entry. Nothing is merged until a build passes, as with
  the train.
- Other reasons for removal: a timeout ("Timed out awaiting a successful CI
  result"), removal by hand, and "Branch protection failure that could not
  automatically be resolved".
- With HEADGREEN, a failed earlier entry does not remove anything if the
  group's head passes. That suits a flaky shard, but a real conflict between
  #1 and #2 is not caught if the head passes.
- Jumping to the top "will cause a full rebuild of all in-progress pull
  requests". Each jump costs another full run for everything in the queue.

## What the queue does not do for this repository

- **Readiness gates in comments.** The queue knows only about required checks
  and reviews. A `REVIEW: approve` comment, the `**Door:**` line and an
  `OWNER DECISION: approve` comment cannot be turned into a required check
  from a comment: `issue_comment` is not among the events whose checks count
  (Troubleshooting required status checks). They stay with the merge agent,
  which checks them before it runs `gh pr merge`. The other route is
  GitHub's own approving reviews (`pull_request_review` checks do count).
  That one needs a reviewer account other than the author, and every agent
  signs in as the same account today.
- **The nightly full run on `main`.** It stays. A runner image or a
  dependency can still move under an unchanged tree.
- **Enqueuing early.** "If the pull request can't be added to the queue
  immediately, GitHub enables auto-merge and adds the pull request to the
  queue when requirements are met, even if **Allow auto-merge** is disabled"
  ([Merging a pull request with a merge queue](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/incorporating-changes-from-a-pull-request/merging-a-pull-request-with-a-merge-queue)).
  `gh pr merge` behaves the same way. To enqueue only when the pull request
  can join right away, the docs point to the GraphQL `enqueuePullRequest`
  mutation, which returns an error instead of waiting.

## Open questions for the map

1. Owner decision: convert `roc-ops`, or rename and transfer. This is the
   prerequisite for everything else here.
2. ALLGREEN or HEADGREEN. That depends on how flaky the full suite is on
   hosted runners.
3. A prototype on a throwaway organization repository to confirm three
   things: how a skipped `build` that is required behaves on a pull request,
   whether builds combine when concurrency is lower than the queue length,
   and what the devicelock first-parent logic sees on a `gh-readonly-queue`
   commit.
