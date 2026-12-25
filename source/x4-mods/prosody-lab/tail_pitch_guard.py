#!/usr/bin/env python3
"""Deterministic terminal-pitch limiter for short GPT-SoVITS utterances (Praat).

Measurement uses Praat's autocorrelation pitch tracker (robust for short,
high-pitched anime voices). When the generated ending is actually rising and
is clearly higher than the same X4 line's original English voice contour, the
final voiced portion of the Praat PitchTier is bent downward smoothly and
resynthesized with Praat overlap-add. Rules and smoothing are fixed.

Run with the bundled GPT-SoVITS Python (parselmouth, numpy, soundfile).
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
import parselmouth
import soundfile as sf

DEFAULT_RISE_ST = 1.0
DEFAULT_EXCESS_ST = 2.0
DEFAULT_MARGIN_ST = 0.5
DEFAULT_TARGET_MIN_ST = 0.0
DEFAULT_TARGET_MAX_ST = 1.0
DEFAULT_MAX_DEPTH_ST = 8.0
DEFAULT_MIN_IMPROVEMENT_ST = 0.5
STEP_S = 0.005
PITCH_FLOOR = 65.0
PITCH_CEILING = 520.0


def read_wave(path: Path):
    y, sr = sf.read(str(path), dtype="float64", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    return np.ascontiguousarray(y, dtype="float64"), sr


def pitch_values(y: np.ndarray, sr: int) -> np.ndarray:
    snd = parselmouth.Sound(values=np.asarray(y, dtype=np.float64), sampling_frequency=float(sr))
    pitch = snd.to_pitch_ac(time_step=STEP_S, pitch_floor=PITCH_FLOOR, pitch_ceiling=PITCH_CEILING)
    values = pitch.selected_array["frequency"]
    return values[values > 0]


def terminal_slope(values: np.ndarray) -> float | None:
    if len(values) < 4:
        return None
    k = max(1, len(values) // 4)
    first = float(np.median(values[:k]))
    last = float(np.median(values[-k:]))
    if first <= 0 or last <= 0:
        return None
    return float(12.0 * np.log2(last / first))


def measure(y: np.ndarray, sr: int) -> dict:
    values = pitch_values(y, sr)
    slope = terminal_slope(values)
    rms = float(np.sqrt(np.mean(y * y))) if len(y) else 0.0
    return {
        "f0_method": "praat_ac",
        "voiced_frames": int(len(values)),
        "f0_median_hz": round(float(np.median(values)), 1) if len(values) else None,
        "terminal_slope_st": round(slope, 3) if slope is not None else None,
        "rms_dbfs": round(20 * math.log10(max(rms, 1e-9)), 3),
        "duration_s": round(len(y) / sr, 4),
    }


def decide(generated: dict, original: dict, rise_st: float = DEFAULT_RISE_ST, excess_st: float = DEFAULT_EXCESS_ST,
           margin_st: float = DEFAULT_MARGIN_ST, target_min_st: float = DEFAULT_TARGET_MIN_ST,
           target_max_st: float = DEFAULT_TARGET_MAX_ST) -> dict:
    sg = generated.get("terminal_slope_st")
    so = original.get("terminal_slope_st")
    if sg is None or so is None:
        return {"trigger": False, "reason": "unmeasurable_f0", "generated_slope": sg, "original_slope": so}
    excess = sg - so
    trigger = bool(sg >= rise_st and excess >= excess_st)
    return {
        "trigger": trigger,
        "reason": "rising_and_clearly_above_original" if trigger else "within_tolerance",
        "generated_slope": round(sg, 3), "original_slope": round(so, 3), "excess_st": round(excess, 3),
        # Only flatten excess rise to neutral; never force the female Sumika voice
        # to copy the original (often lower/male) speaker's deep terminal fall.
        "target_slope": round(min(target_max_st, max(target_min_st, so + margin_st)), 3),
    }


def _ramp_tier(src_text: str, destination: Path, depth_st: float, tail_fraction: float) -> tuple[Path, int, float]:
    lines = src_text.splitlines()
    idx = [i for i, line in enumerate(lines) if re.match(r"^\s+value\s*=", line)]
    n = len(idx)
    if n < 2:
        raise RuntimeError("pitch tier contains too few points")
    tail_count = max(2, int(round(n * tail_fraction)))
    start = n - tail_count
    for rank in range(tail_count):
        u = rank / max(1, tail_count - 1)
        smooth = u * u * (3.0 - 2.0 * u)
        i = idx[start + rank]
        prefix, old = lines[i].split("=", 1)
        new_value = max(45.0, float(old.strip()) * (2.0 ** ((-depth_st * smooth) / 12.0)))
        lines[i] = prefix + "= " + f"{new_value:.10f}"
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return destination, tail_count, 0.0


def correct(generated_path: Path, original_path: Path, out_wav: Path, out_report: Path,
            *, rise_st: float = DEFAULT_RISE_ST, excess_st: float = DEFAULT_EXCESS_ST,
            margin_st: float = DEFAULT_MARGIN_ST, tail_fraction: float = 0.45,
            tolerance_st: float = 0.6, max_iter: int = 5, save_resynth_control: bool = False,
            target_min_st: float = DEFAULT_TARGET_MIN_ST, target_max_st: float = DEFAULT_TARGET_MAX_ST,
            max_depth_st: float = DEFAULT_MAX_DEPTH_ST, min_improvement_st: float = DEFAULT_MIN_IMPROVEMENT_ST) -> dict:
    y, sr = read_wave(generated_path)
    y_orig, sr_orig = read_wave(original_path)
    before = measure(y, sr)
    original = measure(y_orig, sr_orig)
    decision = decide(before, original, rise_st, excess_st, margin_st, target_min_st, target_max_st)
    report = {
        "generated": str(generated_path), "original": str(original_path),
        "policy": {"rise_st": rise_st, "excess_st": excess_st, "margin_st": margin_st,
                   "target_min_st": target_min_st, "target_max_st": target_max_st,
                   "max_depth_st": max_depth_st, "min_improvement_st": min_improvement_st,
                   "tail_fraction": tail_fraction, "tolerance_st": tolerance_st, "f0_method": "praat_ac"},
        "before": before, "original_measure": original, "decision": decision, "applied": False,
    }
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    out_report.parent.mkdir(parents=True, exist_ok=True)
    if not decision["trigger"]:
        out_report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
    target = float(decision["target_slope"])
    delta = max(0.0, float(before["terminal_slope_st"]) - target)
    snd = parselmouth.Sound(values=y, sampling_frequency=float(sr))
    man = parselmouth.praat.call(snd, "To Manipulation", STEP_S, PITCH_FLOOR, PITCH_CEILING)
    pt = parselmouth.praat.call(man, "Extract pitch tier")
    tier_base = out_report.with_suffix(".tier_base.txt")
    parselmouth.praat.call(pt, "Save as text file", str(tier_base))
    base_text = tier_base.read_text(encoding="utf-8")
    n_points = sum(1 for line in base_text.splitlines() if re.match(r"^\s+value\s*=", line))
    rms0 = float(np.sqrt(np.mean(y * y)))

    def normalized(sig: np.ndarray) -> np.ndarray:
        sig = np.asarray(sig, dtype=np.float64).reshape(-1)
        rms = float(np.sqrt(np.mean(sig * sig))) or 1.0
        sig = sig * (rms0 / rms)
        peak = float(np.max(np.abs(sig)))
        if peak > 0.985:
            sig = sig * (0.985 / peak)
        return sig

    # Praat overlap-add resynthesis of the untouched tier is an artifact control.
    ctrl_raw = parselmouth.praat.call(man, "Get resynthesis (overlap-add)")
    control = normalized(ctrl_raw.values)
    report["resynth_control_measure"] = measure(control, sr)
    if save_resynth_control:
        ctrl_path = out_wav.with_name(out_wav.stem + "_resynth_control.wav")
        sf.write(str(ctrl_path), control, sr, subtype="PCM_16")
        report["resynth_control_wav"] = str(ctrl_path)
    depth = min(max_depth_st, delta / 0.76)
    best = None
    trials = []
    for iteration in range(1, max_iter + 1):
        mod_path, tail_count, _ = _ramp_tier(base_text, out_report.with_suffix(f".tier_mod{iteration}.txt"), depth, tail_fraction)
        new_tier = parselmouth.Data.read(str(mod_path))
        parselmouth.praat.call([man, new_tier], "Replace pitch tier")
        raw = parselmouth.praat.call(man, "Get resynthesis (overlap-add)")
        shaped = normalized(raw.values)
        after = measure(shaped, sr)
        slope_after = after["terminal_slope_st"]
        residual = None if slope_after is None else slope_after - target
        trial = {"iteration": iteration, "depth_st": round(float(depth), 3), "after": after, "residual": residual}
        trials.append(trial)
        if best is None or (residual is not None and abs(residual) < abs(best["residual"] if best["residual"] is not None else 999)):
            best = trial
            best_wave = shaped
        if residual is not None and abs(residual) <= tolerance_st:
            break
        if residual is None:
            break
        # More downward bend is needed when the measured ending is still above target.
        next_depth = min(max_depth_st, max(0.0, depth + residual * 1.05))
        if abs(next_depth - depth) < 0.05:
            break
        depth = next_depth
    report["trials"] = trials
    report["tail_tier_points"] = int(round(n_points * tail_fraction))
    report["pitch_tier_total_points"] = n_points
    if best is None:
        report["applied"] = False
        report["reason"] = "no_valid_resynthesis_trial"
        out_report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
    best_after = measure(best_wave, sr)
    improvement = float(before["terminal_slope_st"]) - float(best_after["terminal_slope_st"])
    reached = best_after["terminal_slope_st"] is not None and abs(best_after["terminal_slope_st"] - target) <= tolerance_st
    applied = improvement >= min_improvement_st
    report.update({"applied": applied, "reached_target": bool(reached), "target_slope": target, "result": best,
                   "after": best_after, "reduction_measured_st": round(improvement, 3),
                   "engine": "praat_overlap_add"})
    if applied:
        sf.write(str(out_wav), best_wave, sr, subtype="PCM_16")
        report["out_wav"] = str(out_wav)
    else:
        report["reason"] = "insufficient_safe_improvement_at_depth_cap"
    out_report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Fixed-rule terminal pitch limiter using Praat")
    ap.add_argument("--generated", required=True, type=Path)
    ap.add_argument("--original", required=True, type=Path)
    ap.add_argument("--out-wav", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--rise-st", type=float, default=DEFAULT_RISE_ST)
    ap.add_argument("--excess-st", type=float, default=DEFAULT_EXCESS_ST)
    ap.add_argument("--margin-st", type=float, default=DEFAULT_MARGIN_ST)
    ap.add_argument("--target-min-st", type=float, default=DEFAULT_TARGET_MIN_ST)
    ap.add_argument("--target-max-st", type=float, default=DEFAULT_TARGET_MAX_ST)
    ap.add_argument("--max-depth-st", type=float, default=DEFAULT_MAX_DEPTH_ST)
    ap.add_argument("--min-improvement-st", type=float, default=DEFAULT_MIN_IMPROVEMENT_ST)
    ap.add_argument("--tail-fraction", type=float, default=0.45)
    ap.add_argument("--resynth-control", action="store_true")
    a = ap.parse_args()
    report = correct(a.generated, a.original, a.out_wav, a.report, rise_st=a.rise_st, excess_st=a.excess_st,
                     margin_st=a.margin_st, tail_fraction=a.tail_fraction, save_resynth_control=a.resynth_control,
                     target_min_st=a.target_min_st, target_max_st=a.target_max_st,
                     max_depth_st=a.max_depth_st, min_improvement_st=a.min_improvement_st)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
