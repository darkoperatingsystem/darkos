# GitHub settings to change at go-public time

Owner: `bsommers`. Repository: `darkoperatingsystem/darkos`. Default branch: `main`.

This page is a checklist for the repository owner. Nothing here has been applied.
The commands are for the owner to run, in the order given, after the release
gate passes (sensitive-content scan on the full history, license file added,
`scripts/local_ci.sh` green on the release commit).

## Current state

Snapshot read on 2026-12-19 with read-only `gh api` calls. The account has
admin rights on the repository.

| Setting | Current value | Notes |
|---|---|---|
| Visibility | `private` | Go public last, after the history scan. |
| Description | not set | |
| Topics | none | |
| Homepage | not set | Set it to the Pages URL once the site is live. |
| License | none (`license: null`) | No `LICENSE` file in the tree. Owner decision needed. |
| Issues | enabled | Issue forms in `.github/ISSUE_TEMPLATE/`. |
| Discussions | disabled | `SUPPORT.md` routes questions to issues. Keep off unless you want it. |
| Wiki | disabled | Keep off. Docs live in the tree. |
| Projects | enabled | Not used by the release. |
| Pages | not enabled (404) | `.github/workflows/pages.yml` deploys `site/` with the Pages build type `workflow`. |
| Merge methods | merge commit, squash and rebase all allowed | Stacked PRs need merge commits (see below). |
| Auto-merge | disabled | Keep disabled (FACTORY_INSTRUCTIONS section 6.2). |
| Update branch button | disabled | Optional. |
| Delete branch on merge | disabled | See the caution below. |
| Actions | enabled, all actions allowed, SHA pinning not required | The one workflow is SHA-pinned already. |
| Default `GITHUB_TOKEN` permission | read | Good. |
| Actions can approve PR reviews | no | Good. |
| Secret scanning | disabled (404) | |
| Push protection | not enabled | |
| Dependabot alerts | disabled (403 on the alerts list) | |
| Dependabot security updates | disabled | Optional. |
| Private vulnerability reporting | not enabled (404) | |
| Code scanning | not enabled | Optional. |
| Branch protection or rulesets on `main` | none. Rulesets and protection return 403 on a private Free repo. | Needs a public repo or a paid plan. |
| Collaborators | `bsommers` only | |
| Labels | GitHub defaults plus `accessibility` | The forms use `bug`, `enhancement`, `documentation`, which exist. |

## Settings to change, in order

### 1. Description, topics, homepage

Draft description (edit to match the final README):

```bash
gh repo edit darkoperatingsystem/darkos \
  --description "DarkOS: a deterministic, lights-out software factory that runs AI coding agents through planned, gated, auditable builds"
```

Suggested topics:

```bash
gh repo edit darkoperatingsystem/darkos --add-topic python,uv,ai-agents,software-factory,orchestration,cli,rust,llm
```

After the Pages site is live (see step 8):

```bash
gh repo edit darkoperatingsystem/darkos --homepage "https://darkoperatingsystem.github.io/darkos/"
```

### 2. Merge methods and branch cleanup

Stacked PRs need merge commits. Squash and rebase rewrite the history that the
stack depends on. Disable them:

```bash
gh repo edit darkoperatingsystem/darkos \
  --enable-merge-commit=true \
  --enable-squash-merge=false \
  --enable-rebase-merge=false \
  --enable-auto-merge=false
```

Caution on `--delete-branch-on-merge`. When a PR's base branch is deleted, GitHub
closes the PRs stacked on it, and they cannot be reopened. Leave this off while
any stack is open. Turn it on once no open PR uses another PR's branch as its base:

```bash
# Only when no open PR has a feature branch as its base:
gh repo edit darkoperatingsystem/darkos --delete-branch-on-merge=true
```

### 3. Secret scanning and push protection

Free on a public repository. On a private repository it needs GitHub Advanced
Security, so enable it after step 5 if the repo is still private.

```bash
gh repo edit darkoperatingsystem/darkos --enable-advanced-security \
  --enable-secret-scanning --enable-secret-scanning-push-protection
```

Confirm afterwards: `gh api repos/darkoperatingsystem/darkos/secret-scanning/alerts` should
return a list, not a 404.

### 4. Dependabot alerts (and optionally security updates)

Dependabot version updates come from `.github/dependabot.yml`, so they need no
setting. Alerts are a repository setting:

```bash
gh api -X PUT repos/darkoperatingsystem/darkos/vulnerability-alerts
# Optional: open automatic fix PRs for vulnerable dependencies
gh api -X PUT repos/darkoperatingsystem/darkos/automated-security-fixes
```

### 5. Visibility (go public)

Only after the full-history secret scan is clean, the license is added, and the
release tag is pushed. Making the repository public publishes all of its history.

```bash
gh repo edit darkoperatingsystem/darkos --visibility public --accept-visibility-change-consequences
```

### 6. Private vulnerability reporting

Enable it after the repo is public. Check the current state first:

```bash
gh api repos/darkoperatingsystem/darkos/private-vulnerability-reporting        # 404 today
gh api -X PUT repos/darkoperatingsystem/darkos/private-vulnerability-reporting \
  -H "Accept: application/vnd.github+json"
```

`SECURITY.md` links to `https://github.com/darkoperatingsystem/darkos/security/advisories/new`.
That link works only after this step.

### 7. Branch protection on `main` (ruleset)

Blocked on the current plan while the repo is private (HTTP 403). Apply it after
step 5, or after a plan upgrade. Push the initial release commits to `main`
before enabling this, so the bootstrap push is not rejected.

The ruleset requires a pull request to merge, blocks force-pushes and deletion,
and gives the owner a bypass for emergencies. It requires zero approvals because
the maintainer is the only reviewer. It adds no required status checks because
hosted CI is off.

```bash
gh api -X POST repos/darkoperatingsystem/darkos/rulesets --input - <<'JSON'
{
  "name": "protect-main",
  "target": "branch",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
  "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
  "rules": [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {"type": "pull_request", "parameters": {
      "required_approving_review_count": 0,
      "dismiss_stale_reviews_on_push": true,
      "require_code_owner_review": false,
      "require_last_push_approval": false,
      "required_review_thread_resolution": false
    }}
  ]
}
JSON
```

Notes:

- `actor_id: 5` is the repository admin role. Remove `bypass_actors` if you want
  the rule to bind the owner too.
- Set `require_code_owner_review` to `true` only when a second maintainer exists;
  `.github/CODEOWNERS` routes everything to `@bsommers`.
- Do not require status checks named after local gates. Hosted CI is off, and
  `scripts/local_ci.sh` is the gate that counts.
- Do not remove the admin bypass (the equivalent of `enforce_admins`) until the
  release commits are on `main`.

### 8. GitHub Pages

`.github/workflows/pages.yml` deploys `site/public` with the workflow build type.
Enable Pages once, then run the workflow manually to check it:

```bash
gh api -X POST repos/darkoperatingsystem/darkos/pages -f build_type=workflow
gh api repos/darkoperatingsystem/darkos/pages --jq '{html_url, build_type, status}'
gh workflow run pages.yml -R darkoperatingsystem/darkos
```

On a private repo, Pages needs a paid plan. Enable it after step 5.

### 9. Actions hardening

Current: all actions allowed, SHA pinning not required. Every `uses:` line in
`pages.yml` is already pinned to a full SHA, and those SHAs were checked against
their tags on 2026-12-19. Requiring pins prevents future drift:

```bash
gh api -X PUT repos/darkoperatingsystem/darkos/actions/permissions \
  -F enabled=true -f allowed_actions=all -F sha_pinning_required=true
```

The default `GITHUB_TOKEN` is already read-only and workflow approvals are already
off. Leave both as they are.

### 10. Owner decisions that are not `gh` settings

- **License.** There is no `LICENSE` file, so `license` is `null`. Choose a
  license, add the full text as `LICENSE`, and make the manifest match. Confirm
  with the owner before adding one.
- **Contact placeholders.** `CODE_OF_CONDUCT.md` and `SECURITY.md` contain
  `[DECISION NEEDED]` markers for an enforcement or fallback contact and a
  response target. Replace them before going public.
- **Discussions.** Left off. Turn on with `gh repo edit darkoperatingsystem/darkos --enable-discussions`
  only if you want a Q&A channel; `SUPPORT.md` would then need a link.

## Verification after the changes

```bash
gh repo view darkoperatingsystem/darkos --json visibility,description,repositoryTopics,homepageUrl,licenseInfo,mergeCommitAllowed,squashMergeAllowed,rebaseMergeAllowed,deleteBranchOnMerge
gh api repos/darkoperatingsystem/darkos/private-vulnerability-reporting
gh api repos/darkoperatingsystem/darkos/vulnerability-alerts -i | head -1        # 204 when enabled
gh api repos/darkoperatingsystem/darkos/rulesets --jq '.[].name'
gh api repos/darkoperatingsystem/darkos/pages --jq '.html_url'
```
