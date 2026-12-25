from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from math import isfinite


@dataclass(frozen=True)
class AntiSurgeRecycleResult:
    needs_chart_generation: bool
    in_surge: bool
    surge_margin_fraction: float
    recommended_recycle_flow: float
    total_suction_flow: float
    recycle_warning: str
    neqsim_available: bool
    assumptions: tuple[str, ...]
    surge_margin_after_recycle_fraction: float
    next_iteration_recycle_flow: float


class AntiSurgeRecycleModel:
    """Educational anti-surge recycle planning placeholder.

    Calculates the recycle flow that brings a centrifugal compressor to the wanted
    margin above its surge flow, and says whether a compressor chart (with surge and
    stonewall curves) must first be generated. The single proportional step of
    NeqSim's anti-surge ``Calculator`` (``runAntiSurgeCalc``) is reported separately
    as ``next_iteration_recycle_flow``. It is screening-only logic, not an anti-surge
    control design.
    """

    def __init__(
        self,
        min_surge_margin: float = 0.10,
        step_fraction: float = 0.5,
        max_step_fraction: float = 0.25,
        far_from_surge_factor: float = 1.2,
    ) -> None:
        self._require_positive("min_surge_margin", min_surge_margin)
        self._require_positive("step_fraction", step_fraction)
        self._require_positive("max_step_fraction", max_step_fraction)
        if far_from_surge_factor <= 1.0:
            raise ValueError("far_from_surge_factor must be greater than 1.0")
        self.min_surge_margin = min_surge_margin
        self.step_fraction = step_fraction
        self.max_step_fraction = max_step_fraction
        self.far_from_surge_factor = far_from_surge_factor

    def plan(
        self,
        *,
        inlet_flow: float,
        surge_flow: float,
        chart_provided: bool = True,
        current_recycle: float = 0.0,
    ) -> AntiSurgeRecycleResult:
        """Plan the anti-surge recycle for one operating point.

        Args:
            inlet_flow: net forward volumetric flow at suction conditions in m3/h,
                without recycle.
            surge_flow: surge-limit flow at the operating head in m3/h. When no
                vendor chart is available this is the surge flow read from the
                generated surge curve.
            chart_provided: ``False`` if no vendor compressor chart is available,
                in which case a chart (with surge and stonewall curves) must be
                generated before the surge flow is known.
            current_recycle: existing recycle volumetric flow in m3/h. It is part of
                the present surge margin, and does not change the recycle needed.
        """
        self._require_positive("inlet_flow", inlet_flow)
        self._require_positive("surge_flow", surge_flow)
        self._require_non_negative("current_recycle", current_recycle)

        current_suction = inlet_flow + current_recycle
        surge_margin = (current_suction - surge_flow) / surge_flow
        in_surge = current_suction <= surge_flow

        control_flow = (1.0 + self.min_surge_margin) * surge_flow
        recommended_recycle = max(0.0, control_flow - inlet_flow)
        if recommended_recycle <= 1.0e-9 * control_flow:
            recommended_recycle = 0.0
        if in_surge:
            warning = "surge"
        elif recommended_recycle > 0.0:
            warning = "recycle"
        else:
            warning = "ok"

        total_suction = inlet_flow + recommended_recycle
        margin_after = (total_suction - surge_flow) / surge_flow

        return AntiSurgeRecycleResult(
            needs_chart_generation=not chart_provided,
            in_surge=in_surge,
            surge_margin_fraction=round(surge_margin, 4),
            recommended_recycle_flow=round(recommended_recycle, 4),
            total_suction_flow=round(total_suction, 4),
            recycle_warning=warning,
            neqsim_available=find_spec("neqsim") is not None,
            surge_margin_after_recycle_fraction=round(margin_after, 4),
            next_iteration_recycle_flow=round(
                self._next_iteration_recycle(
                    current_suction, surge_flow, current_recycle
                ),
                4,
            ),
            assumptions=(
                "Educational screening placeholder only.",
                "Surge margin is (inlet_flow + recycle - surge_flow) / surge_flow.",
                (
                    "Recommended recycle is (1 + min_surge_margin) * surge_flow - "
                    "inlet_flow, never below zero."
                ),
                (
                    "next_iteration_recycle_flow is one step of NeqSim's iterative "
                    "Calculator loop, not the recycle that is needed."
                ),
                (
                    "The surge flow is held constant; on a real chart it moves a little "
                    "with the recycle."
                ),
                "Surge flow must be taken at the operating head and speed.",
                (
                    "If no vendor chart is given, generate a chart (with surge and "
                    "stonewall curves) in NeqSim before reading the surge flow."
                ),
                (
                    "Move to validated NeqSim compressor curves, the anti-surge "
                    "Calculator/Recycle loop, and API 617 review for real design."
                ),
            ),
        )

    def _next_iteration_recycle(
        self, current_suction: float, surge_flow: float, current_recycle: float
    ) -> float:
        """One capped proportional step of NeqSim's anti-surge Calculator loop."""
        if current_suction > self.far_from_surge_factor * surge_flow:
            return 0.0
        max_step = self.max_step_fraction * max(current_suction, surge_flow)
        raw_step = self.step_fraction * (surge_flow - current_suction)
        return max(0.0, current_recycle + max(-max_step, min(max_step, raw_step)))

    @staticmethod
    def _require_finite(name: str, value: float) -> None:
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")

    @classmethod
    def _require_positive(cls, name: str, value: float) -> None:
        cls._require_finite(name, value)
        if value <= 0.0:
            raise ValueError(f"{name} must be positive")

    @classmethod
    def _require_non_negative(cls, name: str, value: float) -> None:
        cls._require_finite(name, value)
        if value < 0.0:
            raise ValueError(f"{name} must be non-negative")
