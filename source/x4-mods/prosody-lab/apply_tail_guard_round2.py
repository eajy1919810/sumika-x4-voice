#!/usr/bin/env python3
"""Round 2: evaluate 300 short utterances x3 with Praat guard.

HUMAN-SELECTED POLICY:
* target-reached guarded take -> replace question-reference take
* partial improvement / rejected -> keep UNGUARDED question-reference take
* not triggered -> keep UNGUARDED question-reference take
Acceptance is verified again on the delivered Ogg, not only intermediate WAV.
"""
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

OUT = HERE / "round2"
GUARD = OUT / "guard"
FINAL = OUT / "final_selected"
MANIFEST = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
LANGS = ["ja", "zh", "en"]


def main() -> int:
    results = []
    for lang in LANGS:
        for p in (GUARD / "wav" / lang, GUARD / "reports" / lang, GUARD / "audio" / lang, FINAL / lang):
            p.mkdir(parents=True, exist_ok=True)
    total = len(MANIFEST["items"]) * len(LANGS)
    done = 0
    for lang in LANGS:
        for item in MANIFEST["items"]:
            rid = item["id"]
            done += 1
            raw_q = OUT / "audio" / "question" / lang / f"{rid}.ogg"
            orig_p = OUT / "original" / f"{rid}.ogg"
            gy, gsr = guard.read_wave(raw_q)
            before = guard.measure(gy, gsr)
            if orig_p.stat().st_size == 0:
                # One sampled line (20206/201) has only a zero-byte English marker
                # in the official archive. Never fabricate a reference contour:
                # conservatively keep the unguarded question-reference take.
                original = {"f0_method": "praat_ac", "terminal_slope_st": None, "reference_unavailable": True}
            else:
                oy, osr = guard.read_wave(orig_p)
                original = guard.measure(oy, osr)
            decision = guard.decide(before, original)
            selected_path = FINAL / lang / f"{rid}.ogg"
            row = {"id": rid, "lang": lang, "legacy_id": item.get("legacy_id"), "page": item["page"], "line": item["line"],
                   "title_en": item.get("title_en", ""), "text": item["texts"][lang], "before": before, "original": original,
                   "decision": decision, "selection": "question_original_untouched", "guard_written": False}
            if decision["trigger"]:
                wav = GUARD / "wav" / lang / f"{rid}_guarded.wav"
                report_path = GUARD / "reports" / lang / f"{rid}.json"
                report = guard.correct(raw_q, orig_p, wav, report_path, save_resynth_control=True)
                control_wav = Path(report["resynth_control_wav"])
                row.update({"guard_result_wav": report.get("after"), "reached_target_wav": report.get("reached_target", False),
                            "candidate_applied_wav": report.get("applied", False), "target_slope": report.get("target_slope"),
                            "depth_st": report.get("result", {}).get("depth_st"),
                            "reduction_wav_st": report.get("reduction_measured_st"), "guard_reason": report.get("reason")})
                if report.get("reached_target") and report.get("applied"):
                    # Encode directly to the delivered final path; then re-measure that actual Ogg.
                    builder.encode_ogg(wav.read_bytes(), selected_path, builder.FFMPEG)
                    ay, asr = guard.read_wave(selected_path)
                    after_ogg = guard.measure(ay, asr)
                    target = float(report["target_slope"])
                    ogg_reached = after_ogg["terminal_slope_st"] is not None and abs(after_ogg["terminal_slope_st"] - target) <= 0.6
                    row["after_ogg"] = after_ogg
                    row["reached_target_ogg"] = bool(ogg_reached)
                    if ogg_reached:
                        control_ogg = GUARD / "audio" / lang / f"{rid}_resynth_control.ogg"
                        builder.encode_ogg(control_wav.read_bytes(), control_ogg, builder.FFMPEG)
                        cy, csr = guard.read_wave(control_ogg)
                        row.update({"selection": "guarded_replaced", "guard_written": True,
                                    "control_ogg": control_ogg.relative_to(OUT).as_posix(), "control": guard.measure(cy, csr),
                                    "selected_path": selected_path.relative_to(OUT).as_posix()})
                    else:
                        shutil.copyfile(raw_q, selected_path)
                        row.update({"selection": "question_original_untouched", "fallback_reason": "ogg_target_drift"})
                else:
                    shutil.copyfile(raw_q, selected_path)
                    row["fallback_reason"] = "partial_improvement" if report.get("applied") else "rejected_no_safe_improvement"
            else:
                shutil.copyfile(raw_q, selected_path)
                row["fallback_reason"] = "original_reference_unavailable" if decision["reason"] == "unmeasurable_f0" else "not_triggered"
            if done % 25 == 0 or done == total:
                print(f"[{done}/{total}] {lang}/{rid} {row['selection']}", flush=True)
            results.append(row)
    (GUARD / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    # Flat CSV with the essential fields for analysis.
    import csv
    fields = ["id", "lang", "legacy_id", "page", "line", "title_en", "text", "selection", "fallback_reason",
              "original_slope_st", "question_slope_st", "decision_excess_st", "target_slope_st", "guarded_slope_st",
              "guarded_median_f0_hz", "depth_st", "reduction_st", "control_slope_st"]
    with (GUARD / "results.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in results:
            w.writerow({"id": r["id"], "lang": r["lang"], "legacy_id": r.get("legacy_id") or "", "page": r["page"], "line": r["line"], "title_en": r.get("title_en", ""),
                        "text": r["text"], "selection": r["selection"], "fallback_reason": r.get("fallback_reason", ""),
                        "original_slope_st": r["original"]["terminal_slope_st"], "question_slope_st": r["before"]["terminal_slope_st"],
                        "decision_excess_st": r["decision"].get("excess_st"), "target_slope_st": r.get("target_slope"),
                        "guarded_slope_st": r.get("after_ogg", {}).get("terminal_slope_st") if r.get("selection") == "guarded_replaced" else "",
                        "guarded_median_f0_hz": r.get("after_ogg", {}).get("f0_median_hz") if r.get("selection") == "guarded_replaced" else "",
                        "depth_st": r.get("depth_st") if r.get("selection") == "guarded_replaced" else "", "reduction_st": r.get("reduction_wav_st") if r.get("selection") == "guarded_replaced" else "",
                        "control_slope_st": r.get("control", {}).get("terminal_slope_st") if r.get("selection") == "guarded_replaced" else ""})
    summary = {}
    for lang in LANGS:
        rr = [r for r in results if r["lang"] == lang]
        trig = [r for r in rr if r["decision"]["trigger"]]
        acc = [r for r in rr if r["selection"] == "guarded_replaced"]
        partial = [r for r in trig if r.get("fallback_reason") == "partial_improvement"]
        rejected = [r for r in trig if r.get("fallback_reason") == "rejected_no_safe_improvement"]
        target_drift = [r for r in trig if r.get("fallback_reason") == "ogg_target_drift"]
        not_triggered = [r for r in rr if r.get("fallback_reason") == "not_triggered"]
        item = {
            "tested": len(rr), "triggered": len(trig), "trigger_pct": round(100*len(trig)/len(rr), 1),
            "guarded_replaced": len(acc), "accepted_pct_of_triggered": round(100*len(acc)/len(trig), 1) if trig else None,
            "fallback_partial_improvement": len(partial), "fallback_rejected": len(rejected), "fallback_ogg_target_drift": len(target_drift),
            "kept_question_original": len(rr) - len(acc), "not_triggered": len(not_triggered),
            "original_reference_unavailable": [r["id"] for r in rr if r.get("fallback_reason") == "original_reference_unavailable"],
            "trigger_before_mean_st": round(mean([r["before"]["terminal_slope_st"] for r in trig]), 2) if trig else None,
            "trigger_original_mean_st": round(mean([r["original"]["terminal_slope_st"] for r in trig]), 2) if trig else None,
            "accepted_before_mean_st": round(mean([r["before"]["terminal_slope_st"] for r in acc]), 2) if acc else None,
            "accepted_after_mean_st": round(mean([r["after_ogg"]["terminal_slope_st"] for r in acc]), 2) if acc else None,
            "accepted_mean_reduction_st": round(mean([r["before"]["terminal_slope_st"] - r["after_ogg"]["terminal_slope_st"] for r in acc]), 2) if acc else None,
            "accepted_mean_depth_st": round(mean([r["depth_st"] for r in acc]), 2) if acc else None,
            "accepted_max_depth_st": round(max(r["depth_st"] for r in acc), 2) if acc else None,
            "accepted_target_abs_error_max_st": round(max(abs(r["after_ogg"]["terminal_slope_st"] - r["target_slope"]) for r in acc), 3) if acc else None,
            "accepted_ids": [r["id"] for r in acc], "partial_ids": [r["id"] for r in partial], "rejected_ids": [r["id"] for r in rejected],
            "drift_ids": [r["id"] for r in target_drift],
        }
        summary[lang] = item
    overall = {"tested": sum(x["tested"] for x in summary.values()), "triggered": sum(x["triggered"] for x in summary.values()),
               "guarded_replaced": sum(x["guarded_replaced"] for x in summary.values()),
               "fallback_partial_improvement": sum(x["fallback_partial_improvement"] for x in summary.values()),
               "fallback_rejected": sum(x["fallback_rejected"] for x in summary.values()), "kept_question_original": sum(x["kept_question_original"] for x in summary.values())}
    payload = {"round": 2, "policy": {"human_feedback": "Only target-reached guarded takes sound better. Partial improvement sounds less natural than original rising question take; use unguarded question reference original.", "acceptance": "trigger AND safe guard reached target ±0.6st on delivered Ogg", "fallback": "unguarded question-reference take", "target_slope": "clamp(original_slope + 0.5, 0.0, 1.0)", "trigger": "question terminal slope >= +1.0 st AND excess over same-line original >= +2.0 st", "max_depth_st": guard.DEFAULT_MAX_DEPTH_ST}, "overall": overall, "languages": summary}
    (GUARD / "summary.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # ---------- Listening/report page ----------
    css = """
body{font-family:Segoe UI,'Microsoft YaHei',sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:22px}h1{margin:0 0 8px}h2{margin-top:30px;border-bottom:1px solid #334155;padding-bottom:7px}.note{color:#94a3b8;line-height:1.65;max-width:1300px}.policy{background:#172033;border:1px solid #3b82f6;border-radius:8px;padding:12px 16px;margin:12px 0}.badge{display:inline-block;padding:3px 9px;border-radius:9px;margin:2px;background:#1e293b;font-size:12px}.ok{color:#4ade80}.raw{color:#fbbf24}.warn{color:#fca5a5}table{border-collapse:collapse;width:100%;margin:10px 0;table-layout:fixed}th,td{border:1px solid #334155;padding:7px;vertical-align:top}th{background:#1e293b;position:sticky;top:0;z-index:2}.txt{font-weight:700}.meta{font-size:12px;color:#94a3b8}.audio{width:100%;height:33px;margin:2px 0}.metric{font-size:12px;color:#7dd3fc;line-height:1.5}.tag{font-weight:700;font-size:12px}.summary td,.summary th{font-size:13px;padding:6px}.summary td:first-child{font-weight:700}.scroll{overflow-x:auto}
details{margin-top:12px}summary{cursor:pointer;font-weight:700;font-size:17px;padding:7px 0}.small{font-size:12px;color:#94a3b8}.pagebreak{page-break-before:always}
"""
    e = html.escape
    p = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>鉴纯夏短语音 · Round 2 扩大实验（仅达标替换）</title><style>'+css+'</style></head><body>',
         '<h1>鉴纯夏短语音 · Round 2 扩大实验</h1>',
         '<div class="note">每语300条、三语共900条相同的 page/line；每条都使用各自的官方本地化文本。全部用问句参考音色、seed=20251225、temperature=0.85 重新合成。原25条回归样本保留，另分层抽样275条；短句条件：英文≤24字符、中文≤12字符、日文≤18字符（2861条中抽取，覆盖39个page）。</div>',
         '<div class="policy"><b>最终筛选（依据用户盲听反馈）：</b><br><span class="ok">达标 → 用压尾后的版本替换</span>；<span class="raw">只部分改善 / 无法安全收敛 → 一律用未经压尾的问句参考原音</span>；未触发 → 问句参考原音。<br><b>达标</b>：触发（问句尾音斜率≥+1.0st，且比同句官方X4原声的尾音走势高≥+2.0st），经Praat固定规则压尾后，交付的实际Ogg尾音落在目标±0.6st；目标=原版斜率+0.5st再夹在[0,+1.0]st。最大弯曲8st。</div>',
         f'<div><span class="badge">测试 {overall["tested"]} 条语言样本</span><span class="badge">触发 {overall["triggered"]}</span><span class="badge ok">达标并替换 {overall["guarded_replaced"]}</span><span class="badge raw">回退问句原音 {overall["kept_question_original"]}</span><span class="badge warn">其中部分改善 {overall["fallback_partial_improvement"]} / 拒绝 {overall["fallback_rejected"]}</span></div>']
    p.append('<h2>三语汇总</h2><table class="summary"><thead><tr><th>语言</th><th>测试</th><th>触发</th><th>触发率</th><th>达标替换</th><th>占触发</th><th>回退部分改善</th><th>回退拒绝</th><th>保持问句原音合计</th><th>达标前均值</th><th>达标后均值</th><th>平均降低</th><th>最大平均深度</th><th>目标最大误差</th></tr></thead><tbody>')
    for lang in LANGS:
        s = summary[lang]
        p.append(f'<tr><td>{lang}</td><td>{s["tested"]}</td><td>{s["triggered"]}</td><td>{s["trigger_pct"]}%</td><td class="ok">{s["guarded_replaced"]}</td><td>{s["accepted_pct_of_triggered"]}%</td><td>{s["fallback_partial_improvement"]}</td><td>{s["fallback_rejected"]}</td><td class="raw">{s["kept_question_original"]}</td><td>{s["accepted_before_mean_st"]:+.2f} st</td><td class="ok">{s["accepted_after_mean_st"]:+.2f} st</td><td>{s["accepted_mean_reduction_st"]:.2f} st</td><td>{s["accepted_mean_depth_st"]:.2f} st</td><td>{s["accepted_target_abs_error_max_st"]:.2f} st</td></tr>')
    p.append('</tbody></table><div class="note">“达标前/后均值”只统计实际被替换的达标条目；回退条目不参与达标均值。触发集总体均值：'+ '；'.join(f'{l} 问句前 {summary[l]["trigger_before_mean_st"]:+.2f}st / 原声 {summary[l]["trigger_original_mean_st"]:+.2f}st' for l in LANGS) + '。</div>')
    for lang, title in [("ja","日本語"),("zh","中文"),("en","English")]:
        s = summary[lang]
        acc = [r for r in results if r["lang"] == lang and r["selection"] == "guarded_replaced"]
        p.append(f'<h2>{title} · 达标替换 {len(acc)} 条</h2>')
        p.append('<div class="note">下面每一行都是实际获选进入 final_selected 的压尾版本。试听三列：问句参考未经处理 → Praat未改音高新合成对照（检测重合成机器感）→ 被选中的压尾版。仅这些条目替换；其余保持问句原音。</div>')
        if not acc:
            p.append('<div class="note">本语种没有达标条目。</div>')
        else:
            p.append('<div class="scroll"><table><thead><tr><th style="width:215px">ID / 文本 / 原版尾音</th><th>问句参考 · 未处理原音</th><th>Praat重合成对照（不改音高）</th><th>达标压尾版（入选）</th></tr></thead><tbody>')
            for r in acc:
                raw_rel = f'audio/question/{lang}/{r["id"]}.ogg'
                p.append(f'<tr><td><div class="txt">{r["id"]} · {e(r["text"])}</div><div class="meta">{e(r.get("title_en", ""))} · {r["page"]}/{r["line"]}{(" · Round1 "+r["legacy_id"]) if r.get("legacy_id") else ""}<br>原版尾音 {r["original"]["terminal_slope_st"]:+.2f} st</div></td>')
                p.append(f'<td><div class="tag raw">问句原音</div><audio class="audio" controls preload="none" src="{raw_rel}"></audio><div class="metric">尾音 {r["before"]["terminal_slope_st"]:+.2f} st · F0中位 {r["before"]["f0_median_hz"]:.0f}Hz</div></td>')
                p.append(f'<td><div class="tag">重合成对照</div><audio class="audio" controls preload="none" src="{r["control_ogg"]}"></audio><div class="metric">尾音 {r["control"]["terminal_slope_st"]:+.2f} st · F0中位 {r["control"]["f0_median_hz"]:.0f}Hz</div></td>')
                p.append(f'<td><div class="tag ok">达标压尾版 · 最大弯 {r["depth_st"]:.2f}st</div><audio class="audio" controls preload="none" src="{r["selected_path"]}"></audio><div class="metric">尾音 {r["after_ogg"]["terminal_slope_st"]:+.2f}/{r["target_slope"]:+.2f}st目标 · 降低{r["before"]["terminal_slope_st"]-r["after_ogg"]["terminal_slope_st"]:.2f}st · F0中位 {r["after_ogg"]["f0_median_hz"]:.0f}Hz</div></td></tr>')
            p.append('</tbody></table></div>')
        p.append(f'<details><summary>回退问句原音明细（{s["kept_question_original"]} 条；其中部分改善 {s["fallback_partial_improvement"]}、拒绝 {s["fallback_rejected"]}、未触发 {s["not_triggered"]}、Ogg复核漂移 {s["fallback_ogg_target_drift"]}）</summary>')
        p.append('<div class="note">下列条目均未被压尾器替换；最终文件是问句参考的未经处理原音。回退原因：<code>partial_improvement</code>=安全上限内压低≥0.5st但未达目标；<code>rejected_no_safe_improvement</code>=在8st上限内不能安全改善；<code>not_triggered</code>=不符合“尾音明显高于原版”的触发规则。</div><table><thead><tr><th style="width:110px">ID</th><th>文本</th><th>选择</th><th>原因</th><th>原声斜率</th><th>问句原音斜率</th><th>试验压尾候选斜率（未采用）</th></tr></thead><tbody>')
        for r in results:
            if r["lang"] != lang or r["selection"] == "guarded_replaced": continue
            cand = r.get("after_ogg") or r.get("guard_result_wav")
            orig_disp = f'{r["original"]["terminal_slope_st"]:+.2f}' if r["original"].get("terminal_slope_st") is not None else "原声文件缺失"
            p.append(f'<tr><td>{r["id"]}</td><td>{e(r["text"])}</td><td class="raw">问句原音</td><td>{e(r.get("fallback_reason", ""))}</td><td>{orig_disp}</td><td>{r["before"]["terminal_slope_st"]:+.2f}</td><td>{("%+.2f"%cand["terminal_slope_st"]) if cand and cand.get("terminal_slope_st") is not None else "—"}</td></tr>')
        p.append('</tbody></table></details>')
    p.append('<h2>文件与复现</h2><div class="note">试听页：<code>index.html</code>；最终选中的900条：<code>final_selected/{ja,zh,en}/Txxx.ogg</code>（达标条目为压尾版，其余为问句原音原样副本）。逐条测量与选择：<code>guard/results.csv</code>、<code>guard/results.json</code>；汇总：<code>guard/summary.json</code>；每条试验细节：<code>guard/reports/</code>。测量/PitchTier/重合成规则见<code>../tail_pitch_guard.py</code>。所有处理确定性、无API依赖。</div></body></html>')
    (OUT / "index.html").write_text("\n".join(p), encoding="utf-8")
    print(json.dumps({"overall": overall, "languages": {l: {k: v for k, v in s.items() if not k.endswith("_ids")} for l, s in summary.items()}}, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
