---
name: neqsim-plugin-status
calculation_basis: "advisory"
version: "0.1.0"
description: "Report installed and GitHub NeqSim plugin versions alongside common setup settings, without disclosing secrets. USE WHEN: a user asks which NeqSim plugins are installed, whether they are current, or for a concise plugin and settings status."
last_verified: "2026-12-07"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# NeqSim plugin and settings status

## When to Use

Use for a read-only status report of installed NeqSim plugins, their versions
in the public marketplace, and commonly used setup settings. It works without a
source checkout and for users of any organization. A plugin's presence does
not establish an employer, identity, account access, or entitlement.

## Inputs

- The current host, the plugin installations accessible to it, and the selected
  NeqSim CLI, if present.
- Optional network access to the public `equinor/neqsim-copilot-plugin`
  repository for a comparison with its `main` marketplace.

## Outputs

One concise text response containing:

1. A version table for discovered components: installed version per installation,
   version on GitHub `main`, and comparison status. Label unavailable or absent
   entries; do not invent versions. A version on `main` is not necessarily a
   published release.
2. The common NeqSim folder/template and VS Code plugin settings below, with
   resolved values or safe status as specified. State unavailable tools and
   errors rather than calling a missing value current.

## Engineering Method

1. **Find installed versions.** Inspect the `name` and `version` fields of
   each component's `plugin.json` under the VS Code marketplace installation
   `<user-home>/.vscode/agent-plugins/github.com/equinor/neqsim-copilot-plugin/`
   and the Copilot CLI installation
   `<user-home>/.copilot/installed-plugins/neqsim-copilot-plugin/`. Also inspect
   explicitly configured plugin locations when available. Resolve the home
   directory using the host OS, and distinguish installation locations when
   versions differ. Do not equate an on-disk manifest with a verified active
   session version; say when activation is unknown. A missing optional component
   is `not found`, not an error or proof that it is not installed elsewhere.
2. **Compare to GitHub.** If `gh` and access are available, read only the public
   marketplace with
   `gh api -H 'Accept: application/vnd.github.raw+json' 'repos/equinor/neqsim-copilot-plugin/contents/marketplace.json?ref=main'`.
   Extract the component names and versions dynamically. Do not send local settings,
   paths, logs, plugin inventories, credentials or confidential information in
   the request. If `gh` is unavailable, an available public web-fetch tool may
   read the marketplace URL in References instead. If access fails, report the
   comparison as unavailable and retain the local report. Never trigger an
   interactive sign-in.
3. **Read setup settings.** If the NeqSim CLI is available, run its read-only
   `--show-base-folder`, `--show-task-root`, `--show-document-root`, and
   `--show-report-template` commands. If `neqsim` is not on PATH, use the
   already selected interpreter with `-m neqsim_cli`, without changing the
   interpreter. Older versions may lack a command: report that command as
   unavailable without inferring the value. Report whether
   `NEQSIM_TASK_ROOT`, `NEQSIM_DOCUMENT_ROOT`, `NEQSIM_REPORT_TEMPLATE`,
   `NEQSIM_PYTHON`, and `NEQSIM_MCP_JAVA` are set; these are environment
   variables, not necessarily saved settings. The document root and template are
   optional. Label a resolved default separately from an explicitly saved value
   only when the CLI or settings evidence establishes that distinction.
4. **Read VS Code settings selectively.** When accessible, inspect only
   `chat.plugins.marketplaces` and `chat.pluginLocations` in the relevant user
   and workspace settings, respecting the host's supported settings format.
   Report presence and scope; do not claim which location is active without
   evidence. If settings cannot be parsed or a scope is unavailable, state that
   rather than guessing. Do not dump the settings file.
5. **Protect the output.** Filter command and settings results locally, before
   displaying or sharing them. By default show `set`, `unset`, `not found`, or
   `unavailable` for paths, interpreter locations and configuration values;
   never print credentials, tokens, private URLs, user names, hostnames, file
   shares or arbitrary environment variables. Show a path only when the user
   explicitly asks for it and it is safe to disclose. Do not transmit the report
   to any service, post it, or save it without the user's request.

## Python Usage Pattern

This advisory skill has no Python API or runtime installation requirements.

## Validation Checklist

- Cite the checked source and distinguish installed manifests from GitHub
  `main`; the newest release or loaded session may differ from both.
- Compare versions only when both values are known; never interpret an
  inaccessible source as up to date.
- Check that the output contains only permitted fields and no unredacted paths,
  URLs, credentials or other configuration values.

## Common Mistakes

- Treating an optional missing plugin as a failure or assuming its users belong
  to a particular organization.
- Reporting `main` as an installed version, an active version, or a release.
- Printing a whole settings file, raw environment or diagnostic log.

## Limitations

- This is a local read-only report, not a setup change, login, package update,
  internal-system discovery, or certification of compatibility.

## Related NeqSim functionality

Use `neqsim-setup` separately when the user wants to configure paths or run
health checks. This skill does not require an organization-specific profile
or run an engineering calculation.

## References

- [Public plugin marketplace](https://github.com/equinor/neqsim-copilot-plugin/blob/main/marketplace.json)
- [Plugin maintenance](https://github.com/equinor/neqsim-copilot-plugin/blob/main/docs/maintaining.md)
