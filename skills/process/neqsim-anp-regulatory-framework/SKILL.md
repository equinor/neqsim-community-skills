---
name: neqsim-anp-regulatory-framework
calculation_basis: "advisory"
version: "0.1.0"
description: "Map of the Brazilian ANP rules and regulations that govern oil and gas operations, with a verified-versus-recalled flag on every instrument: natural-gas specification (RANP 16/2008 to 982/2025), gas law, measurement, flaring and venting, offshore operational safety, decommissioning, biomethane, sanctions. USE WHEN: an agent must name, cite or apply an ANP regulation, decide which ANP rule governs a topic, or check the status of an ANP act before an engineering or compliance statement."
last_verified: "2026-12-07"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [regulation, anp, brazil, compliance, gas-quality, flaring, measurement, offshore-safety]
min_neqsim_version: "3.7.0"
---

# ANP Regulatory Framework (Brazil)

Gives agents a structured, honest picture of the ANP rule set: which act governs
which topic, which acts are confirmed from a primary or consolidated text, and which
are only recalled and must be checked before use. It prevents an agent from
presenting an unverified resolution number or limit as fact.

## When to Use

- Identify which ANP act governs a topic (gas quality, measurement, flaring, offshore safety, decommissioning, biomethane).
- Cite an ANP instrument with its status (in force, revised, revoked) and verification level.
- Trace the amendment chain of the natural-gas specification: Portaria 104/2002, RANP 16/2008, 7/2010, 8/2015, 828/2020, 982/2025.
- Decide whether a statement needs a primary-source check before it enters a report.

For numeric natural-gas limits use `neqsim-anp-natural-gas-specification`.

## Inputs

- A topic key (`gas_quality`, `gas_market`, `measurement`, `flaring_venting`, `offshore_safety`, `decommissioning`, `biomethane`, `sanctions`, `general`), an instrument id, or free-text words.
- Optional verification filter: `verified` or `recalled_verify`.

## Outputs

- Instrument records: type, number, date, title, topics, status, verification level and source.
- A one-line citation that carries a "recalled - verify" caveat when needed.
- The agent rules and the official sources for verification.

## Engineering Method

No calculation. The registry is a curated index with two verification levels:

- `verified`: number, title and role were read in a primary or consolidated source (the consolidated RANP 16/2008 text and the ANP news item announcing RANP 982/2025).
- `recalled_verify`: listed from general knowledge (Lei 14.134/2021 Nova Lei do Gas, Portaria ANP 249/2000 flaring and losses, Resolucao Conjunta ANP/INMETRO 1/2013 measurement, RANP 43/2007 SGSO, RANP 817/2020 decommissioning, RANP 886/2022 biomethane). Confirm number, current status and revisions before citing.

Division of authority to keep in mind: ANP sets product specifications and commercial and technical rules for the sector; emission and environmental limits belong to the environmental authority (IBAMA or the state agency), and the ANP gas specification explicitly defers to those limits for gas of a different specification (RANP 16/2008 art. 2).

## Python Usage Pattern

```python
from anp_regulatory_framework import AnpRegulations

registry = AnpRegulations()
registry.topics()
registry.list_instruments("gas_quality", "verified")   # the specification chain
registry.cite("ranp-982-2025")                         # citation with status
registry.cite("portaria-anp-249-2000")                 # carries the verify caveat
registry.search("flaring")
registry.agent_rules()
```

## Validation Checklist

- [ ] Every cited instrument shows its verification level.
- [ ] No numeric limit is taken from a `recalled_verify` instrument.
- [ ] The status of the act (in force, revised, revoked) is checked at the official sources.
- [ ] Environmental or tax requirements are routed to the competent authority, not attributed to ANP.
- [ ] The primary text (DOU or the ANP portal) is read before a compliance conclusion.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Old specification quoted | RANP 16/2008 cited as current | Use RANP 982/2025 and check the annex |
| Resolution number from memory used in a report | Recalled instrument not verified | Fetch the act and set it to `verified` in the registry |
| Emission limit attributed to ANP | Authority confusion | Cite the environmental authority |
| Consolidated mirror treated as final | Mirror lags amendments | Confirm in DOU or the ANP portal |

## Limitations

- The registry is not exhaustive and is not legal advice.
- `recalled_verify` entries may be outdated or wrong in detail; the first verification pass must update them.
- The RANP 982/2025 annex text was not retrieved when this registry was built.

## References

- ANP legislation: https://www.gov.br/anp/pt-br/acesso-a-informacao/legislacao
- Diario Oficial da Uniao: https://www.in.gov.br
- Resolucao ANP 16/2008 (consolidated): https://www.normasbrasil.com.br/norma/resolucao-16-2008_108978.html
- ANP news on the specification revision (2025-05-15): https://www.gov.br/anp/pt-br/canais_atendimento/imprensa/noticias-comunicados/gas-natural-anp-aprova-revisao-das-especificacoes-e-controles-de-qualidade
