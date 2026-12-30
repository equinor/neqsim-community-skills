"""Cite the ANP instruments that govern gas quality and flaring."""

from anp_regulatory_framework import AnpRegulations

registry = AnpRegulations()
for instrument in registry.list_instruments("gas_quality", "verified"):
    print(registry.cite(instrument["id"]))

print()
for instrument in registry.search("flaring"):
    print(registry.cite(instrument["id"]))
