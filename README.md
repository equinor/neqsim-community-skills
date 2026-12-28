# NeqSim Community Skills

> **Related repositories:** [NeqSim](https://github.com/equinor/neqsim) &nbsp;·&nbsp; You are here: **NeqSim Community Skills** &nbsp;·&nbsp; [NeqSim Community Agents](https://github.com/equinor/neqsim-community-agents) (agents that combine these skills)

NeqSim Community Skills is a public, open-source starting point for community-contributed skills that support [NeqSim](https://github.com/equinor/neqsim) users, AI agents, students, researchers, and engineers.

A skill is a small, self-contained knowledge package. It can contain:

- `SKILL.md` agent guidance with YAML frontmatter
- optional Python implementation code
- examples using public inputs
- pytest tests
- documentation and references
- a validation checklist

This repository is for public knowledge only. Do not add proprietary methods, confidential data, internal tag names, private URLs, company-specific standards, unpublished correlations, or production design rules.

Company-specific skills belong in private enterprise repositories instead of this public community repository. See the main NeqSim [Enterprise Agent and Skill Repositories](https://github.com/equinor/neqsim/blob/master/docs/integration/enterprise_agent_skill_repos.md) guide for the paired enterprise skills/agents setup and Engineering Harness install/discovery configuration.

## Relationship to NeqSim

[NeqSim is a library for calculation of fluid behavior, phase equilibrium and process simulation](https://github.com/equinor/neqsim). It provides the thermodynamic and process simulation engine. This repository provides community skills that can guide agents and users when applying open workflows around NeqSim.

The main NeqSim repository documents the skill workflow in the [Skills Guide](https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md) and lists public community entries in [`community-skills.yaml`](https://github.com/equinor/neqsim/blob/master/community-skills.yaml).

Community skills can be discovered and installed with the NeqSim CLI:

```bash
neqsim skill list                    # browse the catalog
neqsim skill install <skill-name>    # install a skill
neqsim skill publish user/repo-name  # publish yours by creating a draft PR
neqsim skill sync-packages           # install any deferred Python packages
neqsim skill ensure <skill-name>     # install one skill's package on first use
```

Skills that ship a Python package are installed editable, so re-running
`neqsim skill install --all --force` only re-runs pip for a skill whose
`pyproject.toml` changed. Add `--no-pip` to skip package installs entirely and
run `neqsim skill sync-packages` afterwards.

> **`neqsim` not recognized?** Without administrator rights the console script
> often does not land on PATH. Replace `neqsim` with `python -m neqsim_cli`
> (`python3 -m neqsim_cli` on macOS/Linux) in every command above — the arguments
> are identical. Run it from the same environment you installed into.

For this multi-skill repository, each skill is cataloged by a path such as `skills/process/neqsim-separator-modelling/SKILL.md`.

## Skill Catalog

[Onshore pipeline design study](skills/process/neqsim-onshore-pipeline-design/SKILL.md) organizes
route evidence and scenarios across location class, hydrotest, restraint, B31 design, fracture and
route checks. It is an advisory workflow around runtime-discovered native Java capabilities;
source factors, failed checks, specialist referrals and review status remain explicit.

The complete source of truth is [`community-skills.yaml`](community-skills.yaml). The catalog covers these public domains:

| Domain | Folder | Skills |
| --- | --- | ---: |
| Developer tools | [skills/devtools](skills/devtools) | 2 |
| Engineering data | [skills/engineering-data](skills/engineering-data) | 4 |
| Environment | [skills/environment](skills/environment) | 3 |
| Field development | [skills/field-development](skills/field-development) | 24 |
| Flow assurance | [skills/flow-assurance](skills/flow-assurance) | 12 |
| PVT | [skills/pvt](skills/pvt) | 9 |
| Process | [skills/process](skills/process) | 49 |
| Reporting | [skills/reporting](skills/reporting) | 5 |
| Safety | [skills/safety](skills/safety) | 12 |
| Subsea | [skills/subsea](skills/subsea) | 19 |
| Subsurface | [skills/subsurface](skills/subsurface) | 19 |

Representative skills include:

| Skill | Catalog name | Purpose |
| --- | --- | --- |
| [skills/devtools/neqsim-skill-maintenance](skills/devtools/neqsim-skill-maintenance) | `neqsim-skill-maintenance` | Dependency-aware maintenance of one skill per PR |
| [skills/devtools/neqsim-plugin-status](skills/devtools/neqsim-plugin-status) | `neqsim-plugin-status` | Privacy-conscious plugin version and settings status |
| [skills/process/neqsim-labyrinth-seal-study](skills/process/neqsim-labyrinth-seal-study) | `neqsim-labyrinth-seal-study` | Compressor seal XML inputs, unit conversion and checks before leakage calculations |
| [skills/process/neqsim-separator-modelling](skills/process/neqsim-separator-modelling) | `neqsim-separator-modelling` | Educational gas/liquid separator screening indicators |
| [skills/pvt/neqsim-e300-fluid-io](skills/pvt/neqsim-e300-fluid-io) | `neqsim-e300-fluid-io` | Eclipse E300 fluid import/export and public water-parameter handling |
| [skills/flow-assurance/neqsim-produced-water-scale-screening](skills/flow-assurance/neqsim-produced-water-scale-screening) | `neqsim-produced-water-scale-screening` | Public produced-water brine builder and scale screening |
| [skills/flow-assurance/neqsim-meg-loop](skills/flow-assurance/neqsim-meg-loop) | `neqsim-meg-loop` | MEG loop sizing: lean MEG rate to a hydrate margin, rich MEG, reboiler duty, salt build-up and reclaimer slipstream |
| [skills/flow-assurance/neqsim-ccs-transport-chain](skills/flow-assurance/neqsim-ccs-transport-chain) | `neqsim-ccs-transport-chain` | CO2 pipeline-to-injector chain: single-phase and water margins, impurities, blowdown dry ice, bottom-hole vs fracture pressure |
| [skills/flow-assurance/neqsim-co2-corrosion-profile](skills/flow-assurance/neqsim-co2-corrosion-profile) | `neqsim-co2-corrosion-profile` | NORSOK M-506 Rev. 2 CO2 corrosion along a flowline, wall loss vs allowance, dense-phase CO2 and NeqSim materials review |
| [skills/flow-assurance/neqsim-fluid-commingling-compatibility](skills/flow-assurance/neqsim-fluid-commingling-compatibility) | `neqsim-fluid-commingling-compatibility` | Blend-sweep screening of two commingled fluids (asphaltene, gas breakout, hydrate, sour gas) |
| [skills/process/neqsim-active-learning-surrogate](skills/process/neqsim-active-learning-surrogate) | `neqsim-active-learning-surrogate` | Active-learning surrogate of a NeqSim flowsheet; learns where a capacity limit binds |
| [skills/process/neqsim-teg-dehydration-modeling](skills/process/neqsim-teg-dehydration-modeling) | `neqsim-teg-dehydration-modeling` | Runnable NeqSim TEG dehydration flowsheet guidance |
| [skills/safety/neqsim-vacuum-collapse-screening](skills/safety/neqsim-vacuum-collapse-screening) | `neqsim-vacuum-collapse-screening` | Public cooldown and external-pressure screening for blocked-in vessels |
| [skills/subsea/neqsim-subsea-3d-illustration](skills/subsea/neqsim-subsea-3d-illustration) | `neqsim-subsea-3d-illustration` | Four-well design, field views and annotated subsea equipment |
| [skills/visualization/neqsim-engineering-3d-illustration](skills/visualization/neqsim-engineering-3d-illustration) | `neqsim-engineering-3d-illustration` | 3D process, equipment and solved-field illustrations |
| [skills/process/neqsim-process-plant-3d-design](skills/process/neqsim-process-plant-3d-design) | `neqsim-process-plant-3d-design` | Modular 3D concept design from a NeqSim process model |
| [skills/visualization/neqsim-reservoir-to-topside-3d-illustration](skills/visualization/neqsim-reservoir-to-topside-3d-illustration) | `neqsim-reservoir-to-topside-3d-illustration` | One 3D picture from the reservoir to the inlet separator with calculated results |
| [skills/subsea/neqsim-subsea-layout-geometry](skills/subsea/neqsim-subsea-layout-geometry) | `neqsim-subsea-layout-geometry` | Public subsea layout geometry and step-out screening |
| [skills/environment/neqsim-energy-emissions-screening](skills/environment/neqsim-energy-emissions-screening) | `neqsim-energy-emissions-screening` | Field-life energy and CO2-equivalent emissions screening |
| [skills/reporting/neqsim-final-report-writing-style](skills/reporting/neqsim-final-report-writing-style) | `neqsim-final-report-writing-style` | Selects `prose_english` or `standard_engineering_english` for final reports only |

These skills are intentionally simple and public. They are suitable for learning, testing agent workflows, and demonstrating repository structure. They are not design tools.

## Install and Run

Users do not need `uv` to install or run skills. For example, install a skill
with pip in your Python environment:

```bash
python -m pip install -e skills/process/neqsim-separator-modelling
python skills/process/neqsim-separator-modelling/examples/basic_separator_screening.py
```

The aggregate package supports Python 3.11 or newer. Individual skill packages
specify their own Python and dependency requirements.
In particular, the optional Completor integration needs Python 3.11–3.13;
the aggregate runtime test extra only installs it on those versions.
The NeqSim CLI installation described above also does not require `uv`.

### Repository development

For repository development and validation, use Python 3.11 or newer and `uv`.
See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and checks.

The Python examples do not require confidential data. They detect whether the optional `neqsim` Python package is available and fall back to public placeholder logic when it is not installed.

## How Agents Use Skills

Agents read `SKILL.md` files when a task matches the skill description and `USE WHEN` trigger. A good skill gives the agent:

- clear trigger conditions
- expected inputs and outputs
- public engineering assumptions
- Python usage patterns
- validation checks
- common mistakes and limitations

Installed community skills are typically stored under `~/.neqsim/skills/<name>/SKILL.md`.
VS Code users should export generated discovery copies to their personal `~/.copilot/skills` folder (the folder VS Code and the GitHub Copilot CLI scan for user-global skills):

```bash
neqsim skill install <name> --target vscode
neqsim skill doctor
```

Use `--target generic` for tool-neutral agents that read `~/.neqsim/export/generic/manifest.json`.

## Using a Skill in a Harness

A *harness* is any small driver program (a test, a script, a CLI, or the main NeqSim repo's task workflow) that loads a skill's Python package and calls it directly. Each skill ships an installable package, so a harness only needs the package name and the documented `evaluate` contract.

1. Install the skill package (from this repo or after `neqsim skill install <name>`):

   ```bash
   python -m pip install -e skills/flow-assurance/neqsim-hydrate-margin-check
   ```

2. Import the model and call it from your harness:

   ```python
   # harness.py — runs a community skill from anywhere, including the neqsim main repo
   from hydrate_margin_check import HydrateMarginModel

   model = HydrateMarginModel(min_margin=3.0)
   result = model.evaluate(
       operating_temperature=15.0,        # deg C
       hydrate_equilibrium_temperature=8.0,  # deg C (from a validated NeqSim hydrate calc)
   )

   print(result.hydrate_margin_c, result.margin_warning)
   for note in result.assumptions:
       print("assumption:", note)
   ```

3. Feed the inputs from a validated NeqSim calculation. In the main NeqSim repo, compute the hydrate equilibrium temperature with NeqSim, then pass it into the skill as `hydrate_equilibrium_temperature`. The skill stays a thin, testable screening layer on top of the physics.

The same pattern works for every skill: read its `SKILL.md` for the package name and the `evaluate` keyword arguments, install the package, then call it. Because each skill is a normal Python package, a harness can compose several skills in one run and surface their combined assumptions and limitations for human review.

### Automatic discovery via the Engineering Harness

This repository publishes a machine-readable catalog, [`community-skills.yaml`](community-skills.yaml), so a runtime can discover every skill without scanning each `SKILL.md` by hand. The [Engineering Harness](https://github.com/equinor/engineering-harness) lists this repo as a default plugin source and imports it with:

```powershell
engineering-harness plugins sync      # imports community skills (public, no token)
```

Each catalog entry maps to a harness `Skill` (name, description, `recommended_tools: [neqsim]`, tags, `trust: community`). The harness then loads these skills alongside its own examples, so a workflow launched from the main NeqSim repo can reference them by canonical `neqsim-*` name.

## Contribute

Not sure which repository a contribution belongs in? See the NeqSim [Where Does This Go? placement guide](docs/where-does-this-go.md) for core vs. community vs. enterprise and skill vs. agent.

Start from [templates/skill-template](templates/skill-template), then add your skill under the most relevant domain folder in [skills](skills). Follow [CONTRIBUTING.md](CONTRIBUTING.md) and the standards in [docs/skill-standard.md](docs/skill-standard.md).

Every contribution must:

- use public, reproducible examples
- include `SKILL.md`, `README.md`, `pyproject.toml`, `src`, `examples`, and `tests`
- include pytest coverage for Python logic
- document limitations clearly
- avoid confidential or company-specific information

## Public Limitations

Community skills are not a substitute for validated NeqSim models, peer-reviewed methods, project design bases, or qualified engineering judgment. Use validated NeqSim methods and appropriate review for production work, safety-critical decisions, and formal design.
