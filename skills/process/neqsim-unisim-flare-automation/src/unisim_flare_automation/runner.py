"""Drive UniSim Flare through its COM server.

UniSim Flare R510 registers ``UniSimFlare.Application`` for 32-bit clients only, so the run is a
generated Windows PowerShell script executed with the 32-bit host
(``%WINDIR%\\SysWOW64\\WindowsPowerShell\\v1.0\\powershell.exe``). The script:

1. opens the copied project (``OpenModel([ref] path)``);
2. optionally replaces the active scenario by a saved ``.scn`` file (BinaryFormatter
   deserialisation plus ``Scenarios[0].Copy([ref] scenario)``; the COM scenario collection
   only exposes the active scenario);
3. writes the network edge list from the ``ConObject`` connections of valves, tees, connectors,
   separators and the tip (collection ``Item(i)`` returns the same object for every index and
   the pipe collection cannot be enumerated, so pipes are found through their neighbours);
4. sets relieving pressures and mass-flow overrides and solves once per rate factor, stepping
   from the first factor (start high and step down: a cold start at a low rate often fails);
5. writes per-pipe results from the scenario ``SegRes`` collection and per-source results from
   ``SourceData`` after each converged solve.

Dialogs of the Flare COM server are answered by ``desktop_dialog_guard`` (skill
neqsim-desktop-dialog-guard) and listed in ``dialogs.txt`` in the output folder.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import warnings
from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

POWERSHELL_32 = (
    Path(os.environ.get("WINDIR", r"C:\Windows"))
    / "SysWOW64"
    / "WindowsPowerShell"
    / "v1.0"
    / "powershell.exe"
)

_SCRIPT = r"""param([string]$RequestPath)
$ErrorActionPreference = 'Continue'
$req = Get-Content -Raw -Path $RequestPath | ConvertFrom-Json
$out = [string]$req.output_dir
New-Item -ItemType Directory -Force $out | Out-Null
$app = New-Object -ComObject UniSimFlare.Application
$app.Visible = $false
$f = [string]$req.project
$app.OpenModel([ref]$f)
$scn = @($app.Scenarios)[0]
if ($req.scenario_file) {
    $bf = New-Object System.Runtime.Serialization.Formatters.Binary.BinaryFormatter
    $fs = [IO.File]::OpenRead([string]$req.scenario_file)
    try { $src = $bf.Deserialize($fs) } finally { $fs.Close() }
    $scn.Copy([ref]$src)
}
function Has($obj, $name) { return ($obj -ne $null) -and ($obj.PSObject.Properties[$name] -ne $null) }
# ---- network edges
$edges = @()
foreach ($coll in 'ReliefValves', 'ControlValves', 'Tees', 'Connectors', 'Tips', 'HorizontalSeparators', 'VerticalSeparators') {
    $items = @()
    try { $items = @($app.$coll) } catch {}
    foreach ($u in $items) {
        $nm = $u.itemName.Trim()
        for ($k = 0; $k -le [int]$u.ConCount; $k++) {
            $o = $null; $role = $null
            try { $o = $u.ConObject($k) } catch {}
            try { $role = $u.ConName($k) } catch {}
            if ($o) { $edges += [pscustomobject]@{ From = $nm; FromType = $coll; Slot = $k; Role = $role; To = $o.itemName.Trim(); ToType = $o.GetType().Name } }
        }
    }
}
$edges | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path $out 'network_edges.csv')
# ---- sources
$scaled = @()
foreach ($coll in 'ReliefValves', 'ControlValves') {
    foreach ($u in @($app.$coll)) {
        $sd = $u.SourceData; $nm = $u.itemName.Trim()
        if (Has $req.mass_flow_override_kgh $nm) { $sd.MassFlow = [double]$req.mass_flow_override_kgh.$nm }
        if ($sd.Ignored -ne 0) { continue }
        if ($coll -ne 'ReliefValves') { continue }
        $use = ($req.scaled_sources.Count -eq 0) -or ($req.scaled_sources -contains $nm)
        if (-not $use) { continue }
        if (Has $req.relieving_pressure_bara $nm) { $sd.PresIn = [double]$req.relieving_pressure_bara.$nm }
        elseif ($req.relieving_pressure_all_bara) { $sd.PresIn = [double]$req.relieving_pressure_all_bara }
        $base = $sd.MassFlow
        if ($req.base_mass_flow_kgh) { $base = [double]$req.base_mass_flow_kgh }
        $scaled += [pscustomobject]@{ U = $u; Base = $base; Name = $nm }
    }
}
$log = @()
function Solve-At([double]$fac) {
    foreach ($s in $scaled) { $s.U.SourceData.MassFlow = [double]($s.Base * $fac) }
    $scn.CalculateMe = $true
    $app.Solver.Start()
    $t0 = Get-Date
    while ($app.Solver.IsActive -and ((Get-Date) - $t0).TotalSeconds -lt [double]$req.timeout_s) { Start-Sleep -Milliseconds 300 }
    return [bool]$scn.Done
}
$lastOk = $null
foreach ($fac in $req.factors) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $ok = Solve-At ([double]$fac)
    $sub = 0
    if ((-not $ok) -and ($lastOk -ne $null)) {
        # re-establish the last converged state, then approach the target in halving steps
        [void](Solve-At $lastOk)
        $cur = [double]$lastOk; $step = ([double]$fac - $cur) / 2.0
        while (([math]::Abs([double]$fac - $cur) -gt 1e-9) -and ($sub -lt [int]$req.max_substeps)) {
            $next = $cur + $step
            if ((($step -gt 0) -and ($next -gt [double]$fac)) -or (($step -lt 0) -and ($next -lt [double]$fac))) { $next = [double]$fac }
            if (Solve-At $next) { $cur = $next } else { [void](Solve-At $cur); $step = $step / 2.0 }
            $sub++
        }
        $ok = ([math]::Abs([double]$fac - $cur) -le 1e-9) -and [bool]$scn.Done
    }
    $tag = ('f{0:0.000}' -f [double]$fac)
    $log += [pscustomobject]@{ factor = $fac; done = $ok; solve_s = [math]::Round($sw.Elapsed.TotalSeconds, 1); substeps = $sub }
    if (-not $ok) {
        if ($lastOk -ne $null) { [void](Solve-At $lastOk) }
        continue
    }
    $lastOk = [double]$fac
    $rows = @()
    foreach ($sr in $scn.SegRes) {
        if ($sr.IsClear) { continue }
        $w = $sr.MassFlow; if ($w -eq 0) { continue }
        $rev = $w -lt 0
        $pipe = $null; try { $pipe = $sr.GetOwner() } catch {}
        $mach = @(); $pres = @(); $ptot = @(); $spl = @(); $rv2 = @(); $vel = @(); $tmp = @()
        for ($i = 0; $i -le 5; $i++) {
            try {
                $m = $sr.MachNo($i); if ($m -le -1000) { continue }
                $mach += [math]::Abs($m); $pres += $sr.PresProp($i); $ptot += $sr.PresTotal($i); $spl += $sr.SoundPowerLevel($i)
                $rv2 += [math]::Abs($sr.RhoV2($i)); $vel += [math]::Abs($sr.Velocity($i)); $tmp += $sr.Temp($i)
            } catch {}
        }
        if ($rev) { [array]::Reverse($pres); [array]::Reverse($ptot); [array]::Reverse($tmp) }
        $rows += [pscustomobject]@{
            Pipe = $sr.Key.Trim(); W_kgh = [math]::Abs($w); Reversed = $rev; MW = $sr.molwt; dP_bar = $sr.PresDrop; Noise_dB = $sr.Noise; ProbNoise = $sr.ProbNoise
            Len_m = $(if ($pipe) { $pipe.length }); Nominal = $(if ($pipe) { $pipe.Nominal.Trim() }); Wall_mm = $(if ($pipe) { $pipe.Thickness }); Sched = $(if ($pipe) { $pipe.Schedule.Trim() })
            MachMax = $(if ($mach) { ($mach | Measure-Object -Maximum).Maximum }); P_in = $(if ($pres) { $pres[0] }); P_out = $(if ($pres) { $pres[-1] })
            Ptot_in = $(if ($ptot) { $ptot[0] }); Ptot_out = $(if ($ptot) { $ptot[-1] }); SPLmax = $(if ($spl) { ($spl | Measure-Object -Maximum).Maximum })
            RhoV2Max = $(if ($rv2) { ($rv2 | Measure-Object -Maximum).Maximum }); VelMax = $(if ($vel) { ($vel | Measure-Object -Maximum).Maximum }); T_in = $(if ($tmp) { $tmp[0] })
        }
    }
    $rows | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path $out "pipes_$tag.csv")
    $srcRows = @()
    foreach ($coll in 'ReliefValves', 'ControlValves') {
        foreach ($u in @($app.$coll)) {
            $sd = $u.SourceData; if ($sd.Ignored -ne 0) { continue }
            $srcRows += [pscustomobject]@{ Type = $coll; Name = $u.itemName.Trim(); Scaled = [bool](($scaled | Where-Object { $_.Name -eq $u.itemName.Trim() }) -ne $null)
                Mass_kgh = $sd.MassFlow; Pin_bara = $sd.PresIn; T_C = $sd.TempIn; MW = $sd.molwt; k = $sd.k; Z = $sd.Z; SPL_dB = $sd.SoundPowerLevel
                InletDp_bar = $sd.TotalPresDrop; BP_total_bara = $sd.PresTotalCalc; BP_static_bara = $sd.PresCalc; BP_allow_bara = $sd.PresAllow }
        }
    }
    $srcRows | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path $out "sources_$tag.csv")
}
$log | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path $out 'run_log.csv')
"""


@dataclass
class FlareRunRequest:
    """Inputs for one scenario run.

    Attributes:
        project: path to the copied ``.usf`` project (never the original).
        output_dir: folder for the CSV results.
        scenario_file: saved ``.scn`` to load, or None to use the active scenario.
        factors: rate factors on the base relief rate, solved in this order (start at the file rate
            and step down by 10-20 %).
        scaled_sources: relief valves whose rate is scaled; empty means every active relief valve.
        relieving_pressure_bara: per-source relieving pressure overrides.
        relieving_pressure_all_bara: relieving pressure for every scaled source.
        base_mass_flow_kgh: base rate for every scaled source; default is the rate in the scenario.
        mass_flow_override_kgh: fixed mass-flow overrides by source name (applied before scaling).
        timeout_s: maximum wait per solve.
        max_substeps: solves allowed to reach a factor that fails from the previous converged factor
            (halving steps from the last converged state).
    """

    project: str
    output_dir: str
    scenario_file: str | None = None
    factors: list[float] = field(default_factory=lambda: [1.0])
    scaled_sources: list[str] = field(default_factory=list)
    relieving_pressure_bara: dict[str, float] = field(default_factory=dict)
    relieving_pressure_all_bara: float | None = None
    base_mass_flow_kgh: float | None = None
    mass_flow_override_kgh: dict[str, float] = field(default_factory=dict)
    timeout_s: float = 600.0
    max_substeps: int = 12

    def validate(self) -> None:
        """Check the request.

        Raises:
            ValueError: if a value is out of range.
        """
        if not self.factors or any(f <= 0 for f in self.factors):
            raise ValueError("factors must be a non-empty list of positive numbers")
        # same rounding as the result file names written by the run script (.NET rounds half away from zero)
        tags = [
            str(Decimal(repr(float(f))).quantize(Decimal("0.001"), ROUND_HALF_UP))
            for f in self.factors
        ]
        if len(set(tags)) != len(tags):
            twice = sorted({t for t in tags if tags.count(t) > 1})
            raise ValueError(
                "factors must stay distinct at three decimals, because the result files are named "
                f"pipes_f<factor>.csv with three decimals; these collide: {', '.join(twice)}"
            )
        if (
            self.relieving_pressure_all_bara is not None
            and self.relieving_pressure_all_bara <= 0
        ):
            raise ValueError("relieving_pressure_all_bara must be positive")
        for name, value in self.mass_flow_override_kgh.items():
            if value <= 0:
                raise ValueError(f"mass flow override for {name!r} must be positive")
        if self.max_substeps < 0:
            raise ValueError("max_substeps must be zero or positive")


def build_run_script() -> str:
    """Return the PowerShell script that performs a run (reads its request from JSON)."""
    return _SCRIPT


class FlareRunner:
    """Run a :class:`FlareRunRequest` with the 32-bit PowerShell host."""

    def __init__(self, powershell: str | Path = POWERSHELL_32) -> None:
        """Create a runner.

        Args:
            powershell: path to the 32-bit Windows PowerShell executable.
        """
        self.powershell = Path(powershell)

    def run(self, request: FlareRunRequest) -> list[dict[str, str]]:
        """Run the request and return the run log (factor, done, solve_s).

        Args:
            request: run inputs.

        Returns:
            One row per factor.

        Raises:
            RuntimeError: if the 32-bit PowerShell host is missing or the run fails.
        """
        request.validate()
        if not self.powershell.exists():
            raise RuntimeError(
                f"32-bit PowerShell not found at {self.powershell}; UniSim Flare COM needs a 32-bit client on Windows"
            )
        out = Path(request.output_dir)
        out.mkdir(parents=True, exist_ok=True)
        script = out / "_run_flare.ps1"
        script.write_text(build_run_script(), encoding="utf-8")
        req_file = out / "_request.json"
        req_file.write_text(json.dumps(asdict(request), indent=1), encoding="utf-8")
        timeout = (
            request.timeout_s * len(request.factors) * (request.max_substeps + 2) + 300
        )
        proc = subprocess.Popen(
            [
                str(self.powershell),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-RequestPath",
                str(req_file),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        guard = _start_dialog_guard(proc.pid, out)
        try:
            _, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            _, stderr = proc.communicate()
        finally:
            if guard is not None:
                guard.stop()
                (out / "dialogs.txt").write_text(
                    "\n".join(guard.report_lines()), encoding="utf-8"
                )
        log = out / "run_log.csv"
        if not log.exists():
            raise RuntimeError(
                f"UniSim Flare run failed (exit {proc.returncode}): {(stderr or '')[-2000:]}"
            )
        with open(log, newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))


def _start_dialog_guard(host_pid: int, out: Path):
    """Answer UniSim Flare dialogs so a COM call cannot hang (skill neqsim-desktop-dialog-guard).

    The Flare COM server (UniSimFlare.exe) is not a child of the PowerShell host, so it is
    watched by image name. Returns None when the guard package is not installed.
    """
    try:
        from desktop_dialog_guard import watch
    except ImportError:
        warnings.warn(
            "desktop_dialog_guard is not installed: UniSim Flare dialogs are not answered "
            "(install the neqsim-desktop-dialog-guard skill)",
            stacklevel=3,
        )
        return None
    return watch(
        host_pid,
        images=["UniSimFlare.exe"],
        rules=[(r"save (the )?changes|do you want to save", ("No",))],
        allowed_dirs=[str(out)],
        name="FLARE",
    )
