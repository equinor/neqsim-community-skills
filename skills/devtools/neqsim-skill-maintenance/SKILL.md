---
name: neqsim-skill-maintenance
calculation_basis: "advisory"
version: "0.1.0"
description: "Maintain one skill at a time across the NeqSim plugin ecosystem, checking upstream dependencies, repository gates and plugin delivery. USE WHEN: updating an existing skill or its dependencies and preparing a focused pull request."
last_verified: "2026-12-04"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Skill maintenance

## When to Use

Use for a requested update to one skill, including dependency updates, API changes,
tests and documentation. This is a developer workflow, not a runtime installer.
It covers skills delivered by the NeqSim plugin marketplace, including core,
community and other configured source repositories.

## Inputs

- One skill name and the requested change, or permission to investigate its dependencies.
- The plugin marketplace checkout or its authoritative source manifest, plus access to
  the skill's source repository and its base branch.
- The repository instructions, dependency indexes, credentials and review permissions
  already available to the user. Do not collect secrets.

## Outputs

- One reviewable change for one skill, with necessary directly related tests, metadata,
  documentation and lockfile changes.
- A dependency report: declared and resolved versions, newest compatible candidate,
  source and date checked, changes made or rejected and why.
- Exact validation commands and results, unresolved blockers, and, only if authorized,
  a pull request in the source repository.

## Engineering Method

1. **Find the source.** Read the plugin marketplace's build manifests and maintenance
   documentation; resolve the skill name to its actual source checkout and manifest.
   The plugin's copied skills are generated artifacts, not the source of truth. If
   there are multiple matches, inaccessible repositories or no checkout, report the
   ambiguity or blocker rather than guessing or editing the plugin copy. A plugin
   installation alone does not provide the source checkout or developer tools.
2. **Protect the workspace.** Read the source repository's instructions and check
   branch, base, staged, unstaged and untracked changes. Do not overwrite another
   person's changes. Use a clean branch or a separate worktree when needed. Do not
   switch branches, stage unrelated files, commit, push or open a PR without the
   appropriate user authorization.
3. **Inventory dependencies.** Inspect the selected skill's manifest and code,
   optional extras, lockfiles, constraints and any configured shared runtime that
   actually supplies it. Distinguish declared bounds from resolved versions.
   Search the configured package indexes or upstream release pages for current
   versions, including Git or repository references where applicable. Use the
   repository's package manager and existing authorized access; never send private
   package names or credentials to a public service. Record unavailable indexes or
   failed lookups as unknown, not as up to date. Consider supported Python/Java
   versions, transitive constraints, release notes, breaking API changes and plugin
   aggregate installation compatibility; the newest release is not always suitable.
   Read the owning repository's `requires-python`, the selected skill's Python
   bounds, CI version matrix and package-manager lock settings. Check the candidate
   dependency and its transitive dependencies against every supported version and
   platform that the skill or plugin promises, including optional extras and
   conditional markers. Do not silently raise the Python minimum or drop an existing
   version; report incompatible candidates and retain a compatible version unless
   an explicit scope change is approved.
4. **Update one skill.** Make the smallest compatible change, adapting code and tests
   where upstream APIs changed. Update its version, metadata and catalog as required
   by that repository, and regenerate a shared lockfile using its documented targeted
   package-manager operation. Inspect every resulting lockfile and catalog change.
   If a dependency upgrade forces changes to another skill, unrelated package updates
   or a broader migration, stop and report the conflict; do not broaden the PR.
5. **Validate.** Run the selected skill's focused offline tests, manifest and catalog
   checks, relevant dependency resolution or aggregate plugin installation checks,
   and the source repository's documented pre-commit and CI gates. For example, the
   community skills repository documents `uv run pre-commit run` and `uv run pytest`;
   its CI also runs pre-commit on all files. Check current CI and focused tests.
   Other repositories can require `--all-files` or additional checks: read their
   instructions rather than assuming these commands apply. Pre-commit fixers can
   modify files; inspect the full diff and rerun checks after fixes. If a required
   check cannot run, report it as blocked. Run a bounded live test only for an
   affected integration when authorized access exists; never substitute it for
   offline tests or trigger an unsolicited login. Test on the supported Python
   versions specified by the repository's CI, especially its minimum, using its
   documented commands; identify missing interpreters or unavailable matrix jobs
   as unverified, not passing. In a worktree, run pre-commit
   directly without installing Git hooks: `pre-commit run --files <changed-files>`
   through the repository's documented environment, plus any required CI-wide run.
   Running individual checks directly can diagnose hook setup problems, but does not
   replace a required pre-commit run or authorize bypassing installed Git hooks.
6. **Enforce one skill per PR.** Compare the complete branch diff against the target
   base, including staged and unstaged work and untracked files. Only the chosen
   skill and the shared files strictly needed for it are allowed. A shared file must
   not contain changes to another skill. If the branch contains other changes or a
   formatter changes other skills, stop and isolate or resolve with the user; never
   delete or revert their work. Do not open a mixed-skill PR.
7. **Deliver.** Use the source repository's PR template, preserving its structure,
   and record each exact command and result. Do not claim that a source PR updates
   installed plugins: after merge, the marketplace must be rebuilt from the intended
   source revisions and published through its own reviewed release workflow. Do not
   rebuild over a dirty plugin checkout or publish without authorization.
8. **Clean up owned worktrees.** After changes are committed and any authorized
   push is verified, inspect the exact worktree's status, untracked and ignored
   files, and whether anyone else is using it. Remove only a clean worktree created
   for this task with `git worktree remove <path>` when it is no longer needed.
   Never force removal, delete user data or remove someone else's worktree; ask
   before removing a worktree with remaining files or changes. Report deferred cleanup.

Example: for `neqsim-example`, inspect that skill's `pyproject.toml`, compare its
declared requirements with its resolved lockfile and upstream releases, then update
only that skill and its necessary shared lockfile/catalog entries. A second skill
needing the same update gets a separate branch and PR.

## Python Usage Pattern

No Python API is provided. Run the package manager and validation commands from
the owning source checkout, using that repository's documented environment. A
dependency search is read-only; dependency resolution or lockfile regeneration may
need network access and should only be performed for the requested development work.
Do not install packages at skill runtime.

## Validation Checklist

- [ ] One uniquely identified source skill and base branch.
- [ ] Dependency sources, compatibility decisions and inaccessible sources recorded.
- [ ] Python bounds and supported-version CI matrix checked; unrun versions reported.
- [ ] One skill only in the complete PR diff; shared file changes are necessary and scoped.
- [ ] Focused tests, repository-required pre-commit and CI checks run and reported.
- [ ] Live checks reported separately from offline checks, or their absence explained.
- [ ] PR template and authorization respected; plugin release is a separate step.

## Common Mistakes

| Mistake | Correction |
|---|---|
| Updating generated plugin copies | Change the source skill, then follow the plugin release workflow |
| Treating a lower bound as the installed version | Inspect the relevant lockfile or resolved environment too |
| Upgrading all packages or skills together | Target one skill and inspect shared-file diffs |
| Treating a failed index lookup as current | Report the dependency as not checked |
| Assuming every repository has the same pre-commit scope | Follow the source repository's actual instructions and CI |
| Publishing while checks or scope are unresolved | Report the blocker and keep the PR unopened |

## Limitations

This guidance does not automate dependency discovery, guarantee compatibility or
authorize network, repository, credential or publishing access. A source change is
not available to plugin users until the marketplace is rebuilt and released. Private
repositories and package indexes may be unavailable; preserve their confidentiality.

## Related NeqSim Functionality

This advisory skill performs no NeqSim calculation. The NeqSim plugin builder collects
source skills into the marketplace; the owning repositories define their own validation
and release procedures.

## References

- [NeqSim plugin maintenance](https://github.com/equinor/neqsim-copilot-plugin/blob/main/docs/maintaining.md)
- [Community skills contribution guide](https://github.com/equinor/neqsim-community-skills/blob/main/CONTRIBUTING.md)
