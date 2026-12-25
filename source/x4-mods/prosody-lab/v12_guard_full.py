#!/usr/bin/env python3
"""Evaluate the fixed Praat tail-pitch guard for every common-short item x language.

Round 2's 300 sampled items per language are reused byte-for-byte; the remaining
2561 per language are evaluated here. Final selection policy:
  guarded and target reached on delivered Ogg -> guarded Ogg
  everything else -> unguarded question-reference Ogg
Outputs final selected short Ogg files under v12_work/selected/<lang>/.
"""
from __future__ import annotations

import csv
import json
import shutil
import sys
import time
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import build_sumika_mod as builder  # noqa: E402
import tail_pitch_guard as guard  # noqa: E402
from v12_question_worker import common_short_keys, WORK, QOGG  # noqa: E402

GUARD = WORK / "guard"
SELECTED = WORK / "selected"
LANGS = ["ja", "zh", "en"]


def main() -> int:
    keys, maps = common_short_keys()
    for d in (GUARD / "wav", GUARD / "reports", GUARD / "audio", SELECTED):
        d.mkdir(parents=True, exist_ok=True)
    r2 = json.loads((HERE / "round2" / "guard" / "results.json").read_text(encoding="utf-8"))
    r2_by = {(r["lang"], r["page"] + "/" + r["line"]): r for r in r2}
    missing_q = []
    for lang in LANGS:
        (GUARD / "wav" / lang).mkdir(parents=True, exist_ok=True)
        (GUARD / "reports" / lang).mkdir(parents=True, exist_ok=True)
        (GUARD / "audio" / lang).mkdir(parents=True, exist_ok=True)
        (SELECTED / lang).mkdir(parents=True, exist_ok=True)
        for key in keys:
            if not (QOGG / lang / f"{key.replace('/', '_')}.ogg").is_file():
                missing_q.append([lang, key])
    if missing_q:
        raise RuntimeError(f"synthesis incomplete: {len(missing_q)} missing question Ogg, first={missing_q[:5]}")
    # Original references were extracted in advance; zero-byte placeholders are absent from this folder.
    orig_audit = json.loads((WORK / "original_audit.json").read_text(encoding="utf-8"))
    unavailable = set(orig_audit["zero_byte"] + orig_audit["missing"])
    all_results = []
    summary = {}
    started_all = time.time()
    for lang in LANGS:
        started = time.time()
        rows = []
        for index, key in enumerate(keys, 1):
            page, line = key.split("/")
            fname = f"{page}_{line}"
            raw_q = QOGG / lang / f"{fname}.ogg"
            dest = SELECTED / lang / f"{fname}.ogg"
            if (lang, key) in r2_by:
                old = dict(r2_by[(lang, key)])
                old["key"] = key
                old["reused_round2"] = True
                shutil.copyfile(HERE / "round2" / "final_selected" / lang / f"{old['id']}.ogg", dest)
                if old["selection"] == "guarded_replaced":
                    ctrl_src = HERE / "round2" / "guard" / "audio" / lang / f"{old['id']}_resynth_control.ogg"
                    shutil.copyfile(ctrl_src, GUARD / "audio" / lang / f"{fname}_resynth_control.ogg")
                rows.append(old)
                continue
            gy, gsr = guard.read_wave(raw_q)
            before = guard.measure(gy, gsr)
            original_path = WORK / "original" / f"{fname}.ogg"
            if key in unavailable or not original_path.is_file() or original_path.stat().st_size == 0:
                original = {"f0_method": "praat_ac", "terminal_slope_st": None, "reference_unavailable": True}
            else:
                oy, osr = guard.read_wave(original_path)
                original = guard.measure(oy, osr)
            decision = guard.decide(before, original)
            row = {"id": fname, "key": key, "lang": lang, "page": page, "line": line,
                   "title_en": maps[lang][key].get("title_en", ""), "text": maps[lang][key]["tts_text"],
                   "before": before, "original": original, "decision": decision,
                   "selection": "question_original_untouched", "reused_round2": False}
            if decision["trigger"]:
                wav = GUARD / "wav" / lang / f"{fname}_guarded.wav"
                report_path = GUARD / "reports" / lang / f"{fname}.json"
                report = guard.correct(raw_q, original_path, wav, report_path, save_resynth_control=True)
                row.update({"guard_result_wav": report.get("after"), "reached_target_wav": report.get("reached_target", False),
                            "candidate_applied_wav": report.get("applied", False), "target_slope": report.get("target_slope"),
                            "depth_st": report.get("result", {}).get("depth_st"), "reduction_wav_st": report.get("reduction_measured_st"),
                            "guard_reason": report.get("reason")})
                if report.get("reached_target") and report.get("applied"):
                    builder.encode_ogg(wav.read_bytes(), dest, builder.FFMPEG)
                    ay, asr = guard.read_wave(dest)
                    after_ogg = guard.measure(ay, asr)
                    target = float(report["target_slope"])
                    ogg_reached = after_ogg["terminal_slope_st"] is not None and abs(after_ogg["terminal_slope_st"] - target) <= 0.6
                    row["after_ogg"] = after_ogg
                    row["reached_target_ogg"] = bool(ogg_reached)
                    if ogg_reached:
                        control_wav = Path(report["resynth_control_wav"])
                        control_ogg = GUARD / "audio" / lang / f"{fname}_resynth_control.ogg"
                        builder.encode_ogg(control_wav.read_bytes(), control_ogg, builder.FFMPEG)
                        cy, csr = guard.read_wave(control_ogg)
                        row.update({"selection": "guarded_replaced", "guard_written": True,
                                    "control_ogg": control_ogg.relative_to(WORK).as_posix(), "control": guard.measure(cy, csr),
                                    "selected_path": dest.relative_to(WORK).as_posix()})
                    else:
                        shutil.copyfile(raw_q, dest)
                        row["fallback_reason"] = "ogg_target_drift"
                else:
                    shutil.copyfile(raw_q, dest)
                    row["fallback_reason"] = "partial_improvement" if report.get("applied") else "rejected_no_safe_improvement"
            else:
                shutil.copyfile(raw_q, dest)
                row["fallback_reason"] = "original_reference_unavailable" if decision["reason"] == "unmeasurable_f0" else "not_triggered"
            (GUARD / "reports" / lang / f"{fname}.json").parent.mkdir(parents=True, exist_ok=True)
            if index % 25 == 0 or index == len(keys):
                print(f"[{lang}] {index}/{len(keys)} elapsed={time.time()-started:.0f}s new_guarded={sum(1 for x in rows if x['selection']=='guarded_replaced')}", flush=True)
            rows.append(row)
        # Save one language at a time; files are resumable at the individual-call cache level but this script is not auto-resumed.
        all_results.extend(rows)
        trig = [r for r in rows if r["decision"]["trigger"]]
        acc = [r for r in rows if r["selection"] == "guarded_replaced"]
        s = {
            "tested": len(rows), "triggered": len(trig), "guarded_replaced": len(acc),
            "fallback_partial_improvement": sum(r.get("fallback_reason") == "partial_improvement" for r in rows),
            "fallback_rejected": sum(r.get("fallback_reason") == "rejected_no_safe_improvement" for r in rows),
            "fallback_ogg_target_drift": sum(r.get("fallback_reason") == "ogg_target_drift" for r in rows),
            "not_triggered": sum(r.get("fallback_reason") == "not_triggered" for r in rows),
            "original_reference_unavailable": [r["key"] for r in rows if r.get("fallback_reason") == "original_reference_unavailable"],
            "kept_question_original": len(rows) - len(acc),
            "accepted_before_mean_st": round(mean([r["before"]["terminal_slope_st"] for r in acc]), 3) if acc else None,
            "accepted_after_mean_st": round(mean([r["after_ogg"]["terminal_slope_st"] for r in acc]), 3) if acc else None,
            "accepted_mean_reduction_st": round(mean([r["before"]["terminal_slope_st"] - r["after_ogg"]["terminal_slope_st"] for r in acc]), 3) if acc else None,
            "accepted_mean_depth_st": round(mean([r["depth_st"] for r in acc]), 3) if acc else None,
            "accepted_max_depth_st": round(max(r["depth_st"] for r in acc), 3) if acc else None,
            "accepted_target_abs_error_max_st": round(max(abs(r["after_ogg"]["terminal_slope_st"] - r["target_slope"]) for r in acc), 3) if acc else None,
        }
        summary[lang] = s
        (GUARD / f"results_{lang}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        print("LANG SUMMARY " + json.dumps({lang: s}, ensure_ascii=False), flush=True)
    fields = ["lang", "key", "page", "line", "text", "selection", "fallback_reason", "original_slope_st", "question_slope_st",
              "decision_excess_st", "target_slope", "guarded_slope_st", "depth_st", "reduction_st", "reused_round2"]
    with (GUARD / "results_all.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in all_results:
            w.writerow({"lang": r["lang"], "key": r["key"], "page": r["page"], "line": r["line"], "text": r["text"], "selection": r["selection"],
                        "fallback_reason": r.get("fallback_reason", ""), "original_slope_st": r["original"]["terminal_slope_st"],
                        "question_slope_st": r["before"]["terminal_slope_st"], "decision_excess_st": r["decision"].get("excess_st"),
                        "target_slope": r.get("target_slope", ""), "guarded_slope_st": r.get("after_ogg", {}).get("terminal_slope_st") if r["selection"] == "guarded_replaced" else "",
                        "depth_st": r.get("depth_st", "") if r["selection"] == "guarded_replaced" else "", "reduction_st": r.get("reduction_wav_st", "") if r["selection"] == "guarded_replaced" else "",
                        "reused_round2": r.get("reused_round2", False)})
    overall = {"tested": sum(s["tested"] for s in summary.values()), "triggered": sum(s["triggered"] for s in summary.values()),
               "guarded_replaced": sum(s["guarded_replaced"] for s in summary.values()),
               "kept_question_original": sum(s["kept_question_original"] for s in summary.values())}
    payload = {"version": "v1.2-working-selection", "scope": {"common_short_items": len(keys), "languages": LANGS, "tested": len(all_results), "long_items_keep_v1_1": len(maps["en"]) - len(keys)},
               "policy": {"trigger": "question terminal slope >= +1.0 st and excess over original >= +2.0 st", "target": "clamp(original+0.5,0,+1.0) st", "max_depth_st": guard.DEFAULT_MAX_DEPTH_ST,
                          "accept": "guarded reached target ±0.6 st on delivered Ogg", "fallback": "unguarded question-reference Ogg"},
               "overall": overall, "languages": summary, "elapsed_s": round(time.time() - started_all, 1)}
    (GUARD / "summary.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
