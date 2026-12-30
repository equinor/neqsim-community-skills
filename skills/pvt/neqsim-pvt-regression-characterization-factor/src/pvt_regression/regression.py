"""Weighted multi-target regression of a characterization factor.

All functions are public, deterministic, and dependency-free. The forward model
is injected: it maps a candidate factor to a mapping of predicted quantities
keyed by target name. This follows the usual PVT regression practice of fitting
EOS/characterization parameters to measured PVT experiment values with
per-target weights, and NeqSim's characterization plus PVT-simulation workflow.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class RegressionTarget:
    """A single measured regression target.

    :ivar name: identifier that the forward model uses for this quantity (for
        example ``"saturation_pressure"``, ``"gor"``, ``"sto_density"``).
    :ivar measured: measured value (in the forward model's units).
    :ivar weight: relative weight (higher = higher priority). Default 1.0.
    """

    name: str
    measured: float
    weight: float = 1.0


def weighted_ssr(
    predicted: Mapping[str, float],
    targets: Sequence[RegressionTarget],
) -> float:
    """Return the weighted sum of squared relative residuals.

    Each residual is ``(predicted - measured) / measured`` so quantities with
    different magnitudes and units contribute comparably. Missing predictions or
    zero measured values raise, so silent mismatches are avoided.

    :param predicted: mapping of target name to predicted value.
    :param targets: measured targets with weights.
    :returns: the weighted sum of squared relative residuals (non-negative).
    :raises ValueError: if a target is missing from ``predicted``, a measured
        value is zero or non-finite, a weight is invalid, or the objective
        is non-finite.
    """
    total = 0.0
    for target in targets:
        if target.weight < 0.0 or not math.isfinite(target.weight):
            raise ValueError(
                f"weight for {target.name} must be non-negative and finite"
            )
        if target.name not in predicted:
            raise ValueError(f"predicted value for target '{target.name}' is missing")
        if target.measured == 0.0 or not math.isfinite(target.measured):
            raise ValueError(
                f"measured value for target '{target.name}' must be non-zero and finite"
            )
        value = float(predicted[target.name])
        if not math.isfinite(value):
            raise ValueError(
                f"predicted value for target '{target.name}' is non-finite"
            )
        rel = (value - target.measured) / target.measured
        if not math.isfinite(rel):
            raise ValueError(f"relative residual for '{target.name}' is non-finite")
        total += target.weight * rel * rel
    if not math.isfinite(total):
        raise ValueError("weighted objective is non-finite")
    return total


@dataclass(frozen=True)
class RegressionResult:
    """Result of a characterization-factor regression.

    :ivar factor: the fitted split / characterization factor.
    :ivar objective: the weighted sum of squared relative residuals at ``factor``.
    :ivar residuals: per-target relative residual at ``factor``.
    :ivar predicted: per-target predicted value at ``factor``.
    :ivar iterations: number of golden-section iterations performed.
    :ivar converged: whether the refined interval shrank below the tolerance;
        not a statement of fit quality or global optimality.
    :ivar at_lower_bound: fitted factor is within tol of the original low bound.
    :ivar at_upper_bound: fitted factor is within tol of the original high bound.
    :ivar objective_span: max minus min objective across the evaluated factors.
    :ivar factor_sensitive: objective_span exceeds the dimensionless
        sensitivity_tol. This is a sampled diagnostic, not an identifiability proof.
    """

    factor: float
    objective: float
    residuals: dict[str, float]
    predicted: dict[str, float]
    iterations: int
    converged: bool
    at_lower_bound: bool | None = None
    at_upper_bound: bool | None = None
    objective_span: float | None = None
    factor_sensitive: bool | None = None


def regress_characterization_factor(
    forward_model: Callable[[float], Mapping[str, float]],
    targets: Sequence[RegressionTarget],
    low: float,
    high: float,
    tol: float = 1.0e-4,
    max_iter: int = 100,
    *,
    grid_points: int = 0,
    sensitivity_tol: float = 1.0e-12,
) -> RegressionResult:
    """Regress one characterization factor against weighted PVT/separator targets.

    Golden-section search assumes a unimodal objective on its bracket. An
    optional uniform grid (including both original endpoints) selects a bracket
    around the best sampled factor before local refinement. Neither method
    guarantees the global optimum for multimodal objectives.

    :param forward_model: deterministic callable mapping a factor to predictions.
    :param targets: measured targets with weights.
    :param low: finite lower bound of the factor search interval.
    :param high: finite upper bound, must exceed low.
    :param tol: absolute tolerance on the factor interval width. Default 1e-4.
    :param max_iter: positive maximum number of iterations. Default 100.
    :param grid_points: 0 disables pre-scan; otherwise at least 3 samples.
    :param sensitivity_tol: non-negative finite threshold for sampled objective
        variation (weighted squared relative residuals). Default 1e-12.
    :returns: fitted factor, residuals and numerical search diagnostics.
    :raises ValueError: for invalid inputs or a non-finite target/objective
        at any evaluated factor, including the endpoints. Narrow the bounds
        to a physically valid region if the forward model fails.
    """
    width = high - low
    if not math.isfinite(width) or width <= 0.0:
        raise ValueError("high must be greater than low with finite interval width")
    if tol <= 0.0 or not math.isfinite(tol):
        raise ValueError("tol must be a positive finite number")
    if not isinstance(max_iter, int) or max_iter <= 0:
        raise ValueError("max_iter must be a positive integer")
    if not isinstance(grid_points, int) or (grid_points != 0 and grid_points < 3):
        raise ValueError("grid_points must be zero or an integer of at least 3")
    if sensitivity_tol < 0.0 or not math.isfinite(sensitivity_tol):
        raise ValueError("sensitivity_tol must be non-negative and finite")
    if not targets:
        raise ValueError("at least one regression target is required")

    samples: dict[float, tuple[float, dict[str, float]]] = {}

    def objective(factor: float) -> float:
        if factor not in samples:
            try:
                raw = forward_model(factor)
                value = weighted_ssr(raw, targets)
                predicted = {target.name: float(raw[target.name]) for target in targets}
            except ValueError as exc:
                raise ValueError(
                    f"invalid objective at factor {factor!r}: {exc}"
                ) from exc
            samples[factor] = (value, predicted)
        return samples[factor][0]

    center = low + width / 2.0
    objective(low)
    objective(high)
    a, b = low, high
    if grid_points:
        grid = [low + width * (i / (grid_points - 1)) for i in range(grid_points)]
        grid[-1] = high
        values = [objective(factor) for factor in grid]
        best = min(range(grid_points), key=lambda i: (values[i], abs(grid[i] - center)))
        a = grid[max(0, best - 1)]
        b = grid[min(grid_points - 1, best + 1)]

    inv_phi = (math.sqrt(5.0) - 1.0) / 2.0
    c = b - inv_phi * (b - a)
    d = a + inv_phi * (b - a)
    fc = objective(c)
    fd = objective(d)
    iterations = 0
    converged = b - a < tol
    while not converged and iterations < max_iter:
        iterations += 1
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - inv_phi * (b - a)
            fc = objective(c)
        else:
            a, c, fc = c, d, fd
            d = a + inv_phi * (b - a)
            fd = objective(d)
        converged = b - a < tol

    objective(a + (b - a) / 2.0)
    # Include original endpoints and all sampled points, so a monotone
    # objective returns its actual bound and a grid minimum is not lost.
    factor = min(samples, key=lambda x: (samples[x][0], abs(x - center)))
    value, predicted = samples[factor]
    objectives = [sample[0] for sample in samples.values()]
    span = max(objectives) - min(objectives)
    residuals = {
        target.name: (predicted[target.name] - target.measured) / target.measured
        for target in targets
    }
    return RegressionResult(
        factor=factor,
        objective=value,
        residuals=residuals,
        predicted=predicted,
        iterations=iterations,
        converged=converged,
        at_lower_bound=factor - low <= tol,
        at_upper_bound=high - factor <= tol,
        objective_span=span,
        factor_sensitive=span > sensitivity_tol,
    )
