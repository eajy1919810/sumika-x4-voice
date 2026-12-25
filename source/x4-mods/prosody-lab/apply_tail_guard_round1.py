#!/usr/bin/env python3
"""Apply tail_pitch_guard to the 75 question-reference short utterances and build an A/B page."""
from __future__ import annotations

import html
import json
import shutil
import sys
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import build_sumika_mod as builder  # noqa: E402
import tail_pitch_guard as guard  # noqa: E402

OUT = HERE / "round1"
GUARD = OUT / "tail_guard"
MANIFEST = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
LANGS = ["ja", "zh", "en"]


def main() -> int:
    results = []
    for lang in LANGS:
        (GUARD / "wav" / lang).mkdir(parents=True, exist_ok=True)
        (GUARD / "reports" / lang).mkdir(parents=True, exist_ok=True)
        (GUARD / "audio" / lang).mkdir(parents=True, exist_ok=True)
        for item in MANIFEST["items"]:
            item_id = item["id"]
            generated_path = OUT / "audio" / lang / "question" / f"{item_id}.ogg"
            original_path = OUT / "original" / f"{item_id}.ogg"
            gy, gsr = guard.read_wave(generated_path)
            oy, osr = guard.read_wave(original_path)
            before = guard.measure(gy, gsr)
            original = guard.measure(oy, osr)
            decision = guard.decide(before, original, guard.DEFAULT_RISE_ST, guard.DEFAULT_EXCESS_ST, guard.DEFAULT_MARGIN_ST)
            row = {"lang": lang, "id": item_id, "text": item["texts"][lang], "page": item["page"], "line": item["line"],
                   "before": before, "original": original, "decision": decision}
            if decision["trigger"]:
                raw_copy = GUARD / "audio" / lang / "question" / f"{item_id}.ogg"
                raw_copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(generated_path, raw_copy)
                wav = GUARD / "wav" / lang / f"{item_id}_guarded.wav"
                report_path = GUARD / "reports" / lang / f"{item_id}.json"
                report = guard.correct(generated_path, original_path, wav, report_path, save_resynth_control=True)
                control_wav = Path(report["resynth_control_wav"])
                control_ogg = GUARD / "audio" / lang / f"{item_id}_resynth_control.ogg"
                guarded_ogg = GUARD / "audio" / lang / f"{item_id}_guarded.ogg"
                builder.encode_ogg(control_wav.read_bytes(), control_ogg, builder.FFMPEG)
                cy, csr = guard.read_wave(control_ogg)
                report["control_ogg"] = guard.measure(cy, csr)
                if report["applied"]:
                    builder.encode_ogg(wav.read_bytes(), guarded_ogg, builder.FFMPEG)
                    # Measure the actual delivered Ogg file.
                    ay, asr = guard.read_wave(guarded_ogg)
                    report["after_ogg"] = guard.measure(ay, asr)
                    row.update({"guarded_ogg": guarded_ogg.relative_to(OUT).as_posix(), "control_ogg": control_ogg.relative_to(OUT).as_posix(),
                                "after": report["after_ogg"], "control": report["control_ogg"],
                                "depth_st": report["result"]["depth_st"], "iterations": report["result"]["iteration"],
                                "reached_target": report["reached_target"]})
                    print(f"[GUARD] {lang}/{item_id} {before['terminal_slope_st']:+.2f} -> {report['after_ogg']['terminal_slope_st']:+.2f} st (orig {original['terminal_slope_st']:+.2f}, depth {report['result']['depth_st']:.2f}st, reached={report['reached_target']})", flush=True)
                else:
                    row.update({"guarded_ogg": None, "control_ogg": control_ogg.relative_to(OUT).as_posix(),
                                "rejected_candidate": report.get("after"), "rejected_depth_st": report.get("result", {}).get("depth_st"),
                                "rejected_reason": report.get("reason", "insufficient_safe_improvement")})
                    print(f"[REJECT] {lang}/{item_id} no safe improvement within {guard.DEFAULT_MAX_DEPTH_ST}st cap (raw {before['terminal_slope_st']:+.2f}); kept raw question take", flush=True)
            else:
                print(f"[KEEP ] {lang}/{item_id} {decision['reason']} (gen {before['terminal_slope_st']}, orig {original['terminal_slope_st']})", flush=True)
            results.append(row)
    (GUARD / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {}
    for lang in LANGS:
        all_rows = [r for r in results if r["lang"] == lang]
        triggered_all = [r for r in all_rows if r["decision"]["trigger"]]
        triggered = [r for r in all_rows if r["decision"]["trigger"] and "after" in r]
        rejected = [r for r in all_rows if r["decision"]["trigger"] and "after" not in r]
        before_vals = [r["before"]["terminal_slope_st"] for r in triggered]
        after_vals = [r["after"]["terminal_slope_st"] for r in triggered]
        ctrl_vals = [r["control"]["terminal_slope_st"] for r in triggered if r["control"]["terminal_slope_st"] is not None]
        orig_vals = [r["original"]["terminal_slope_st"] for r in triggered]
        summary[lang] = {
            "tested": len(all_rows), "triggered": len(triggered_all), "applied": len(triggered),
            "reached_target_count": sum(bool(r.get("reached_target")) for r in triggered),
            "partial_improvement_count": sum(not r.get("reached_target") for r in triggered),
            "unmeasurable_original": [r["id"] for r in all_rows if r["decision"]["reason"] == "unmeasurable_f0"],
            "before_mean_st": round(mean(before_vals), 2) if triggered else None,
            "control_mean_st": round(mean(ctrl_vals), 2) if ctrl_vals else None,
            "after_mean_st": round(mean(after_vals), 2) if triggered else None,
            "original_mean_st": round(mean(orig_vals), 2) if triggered else None,
            "mean_reduction_st": round(mean(before_vals) - mean(after_vals), 2) if triggered else None,
            "median_reduction_st": round(median([b - a for b, a in zip(before_vals, after_vals)]), 2) if triggered else None,
            "before_max_st": round(max(before_vals), 2) if triggered else None,
            "after_max_st": round(max(after_vals), 2) if triggered else None,
            "still_rising_after_count": sum(a >= 1.0 for a in after_vals),
            "triggered_ids": [r["id"] for r in triggered],
            "rejected_ids": [r["id"] for r in rejected],
        }
    (GUARD / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    # Listening page: only modified items, with a Praat-resynthesis control to expose possible artifacts.
    css = """
body{font-family:Segoe UI,'Microsoft YaHei',sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px}h1{margin:0 0 8px}h2{margin-top:30px;border-bottom:1px solid #334155;padding-bottom:6px}.note{color:#94a3b8;line-height:1.65;max-width:1250px}.rules{background:#172033;border:1px solid #334155;padding:12px;border-radius:8px;margin:12px 0}.badge{display:inline-block;padding:2px 8px;border-radius:8px;background:#1e293b;margin:2px;font-size:12px}table{border-collapse:collapse;width:100%;margin-top:10px;table-layout:fixed}td,th{border:1px solid #334155;padding:8px;vertical-align:top}th{background:#1e293b}.text{font-weight:700;font-size:15px}.meta{font-size:12px;color:#94a3b8}.audio{width:100%;height:34px}.metric{font-size:12px;color:#7dd3fc;line-height:1.5}.rowok{background:#10221c}.reg{font-size:11px;color:#fbbf24}.big{font-size:26px;font-weight:800;color:#fbbf24}.summary td,.summary th{font-size:12px;text-align:right}.summary td:first-child,.summary th:first-child{text-align:left}
"""
    e = html.escape
    parts = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>问句参考 · 尾音音高限幅器 Round 1</title><style>'+css+'</style></head><body>',
             '<h1>问句参考短语音 · 确定性尾音音高限幅器</h1>',
             '<div class="note">只处理问句参考中“尾音实际上升 ≥1 半音，且比同一句 X4 原声的尾音走势高 ≥2 半音”的短语音。比较用相对走势（首尾四分位有声帧），不是把纯夏绝对频率和原版男女声硬比。测量改用对短促高音更稳的 Praat 自相关基频；修改仅作用于 Praat PitchTier 最后 45% 的有声点，用 overlap-add 重新合成。</div>',
             '<div class="rules"><b>固定规则：</b> 触发 = 生成尾音斜率 ≥ +1.0 st 且 (生成尾音 − 原版尾音) ≥ +2.0 st；目标 = 原版尾音 +0.5 st，但限制在 [0, +1.0] st，即只压掉不自然的上扬，不强制压成原版那样深的降调。噪声门/阈值不随文件改变。</div>',
             '<div><span class="badge">红线：请先听“未改音高 Praat 重合成对照”，判断是否有机器感；再听“压尾后”是否更自然</span></div>',
             f'<div class="note">安全上限：末端最大弯曲深度 {guard.DEFAULT_MAX_DEPTH_ST:.1f} 半音；最小可接受改善 {guard.DEFAULT_MIN_IMPROVEMENT_ST:.1f} 半音。达不到安全改善的极短句不会输出劣化版本，继续保留问句原始音频并列为需重新生成。</div>']
    for lang, title in [("ja","日本語"),("zh","中文"),("en","English")]:
        s = summary[lang]
        parts.append(f'<h2>{title} · 触发 {s["triggered"]}/{s["tested"]} · 已压低 {s["applied"]} · 达标 {s["reached_target_count"]} · 部分改善 {s["partial_improvement_count"]} · 保守跳过 {len(s["rejected_ids"])}</h2>')
        parts.append(f'<div class="note">已压低集平均尾音：修改前 {s["before_mean_st"]:+.2f} st；Praat未改音高对照 {s["control_mean_st"]:+.2f} st；限幅后 <b>{s["after_mean_st"]:+.2f} st</b>；原版 {s["original_mean_st"]:+.2f} st。平均压低 {s["mean_reduction_st"]:.2f} st。修改后仍≥+1st：{s["still_rising_after_count"]} 条。达到目标=最终尾音落在 [原版+0.5半音] 再夹在[0,+1]半音的目标 ±0.6st；“部分改善”=在8st安全弯曲上限内已压低≥0.5st但未完全到目标，仍需重点试听。</div>')
        rows = [r for r in results if r["lang"] == lang and "after" in r]
        parts.append('<table><thead><tr><th style="width:220px">ID / 文本 / 原版尾音</th><th>问句参考 · 原始</th><th>Praat 重合成对照（不改音高）</th><th>Praat 尾音限幅后</th></tr></thead><tbody>')
        for r in rows:
            def cell(label, path, slope, extra=""):
                return f'<td><div class="reg">{label}</div><audio class="audio" controls preload="none" src="{path}"></audio><div class="metric">尾音斜率 {slope:+.2f} st{extra}</div></td>'
            parts.append(f'<tr><td><div class="text">{r["id"]} · {e(r["text"])}</div><div class="meta">{r["page"]}/{r["line"]} · 原版尾音 {r["original"]["terminal_slope_st"]:+.2f} st</div></td>')
            parts.append(cell("问句原始 Ogg", f'audio/{lang}/question/{r["id"]}.ogg', r["before"]["terminal_slope_st"]))
            control_rel = Path(r["control_ogg"]).relative_to("tail_guard").as_posix()
            guarded_rel = Path(r["guarded_ogg"]).relative_to("tail_guard").as_posix()
            parts.append(cell("Praat对照 Ogg", control_rel, r["control"]["terminal_slope_st"]))
            status = "达标" if r.get("reached_target") else "部分改善 · 到安全上限"
            parts.append(cell(f"压尾后 Ogg · {status}", guarded_rel, r["after"]["terminal_slope_st"], f' · F0中位 {r["after"]["f0_median_hz"]:.0f}Hz'))
            parts.append('</tr>')
        parts.append('</tbody></table>')
        if s["unmeasurable_original"]:
            parts.append(f'<div class="note">原版该句 F0 无法可靠估计，按规则不自动处理：{", ".join(s["unmeasurable_original"])}。</div>')
        if s["rejected_ids"]:
            parts.append(f'<div class="note">触发但未通过安全收敛检查，需重新生成/换参考而非交付劣化：{", ".join(s["rejected_ids"])}。</div>')
    parts.append('<h2>汇总</h2><div class="note">详细每条阈值/前后指标在 tail_guard/results.json；每句分析报告在 tail_guard/reports/&lt;lang&gt;/&lt;id&gt;.json。</div></body></html>')
    (GUARD / "index.html").write_text("\n".join(parts), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
