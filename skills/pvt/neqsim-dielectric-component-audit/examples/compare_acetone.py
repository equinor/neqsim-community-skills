"""Compare the issue #4334 acetone polynomial with the cached pure-liquid references."""

from dielectric_component_audit.audit import epsilon, read_cache

acetone = next(item for item in read_cache()["liquids"] if item["name"] == "acetone")
current = epsilon((-19.2905, 29814.5, -0.019678, 0.013189, 0.031144))
print(
    f"Acetone at 298.15 K: issue #4334 {current:.2f}, "
    f"CRAFT-ε {acetone['epsilon']:.2f}, measured {acetone['measured']:.2f}"
)
