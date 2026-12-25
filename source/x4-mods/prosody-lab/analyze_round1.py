#!/usr/bin/env python3
"""Measure short-utterance prosody and build an offline listening A/B page.

Run with the GPT-SoVITS bundled Python (numpy/scipy/librosa/soundfile available).
"""
from __future__ import annotations

import csv
import html
import json
import math
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
OUT = HERE / "round1"
MANIFEST = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
VARIANTS = ["baseline", "calm_control", "lively", "question"]
LABELS = {
    "baseline": "v1.1 发布基线",
    "calm_control": "对照重录 · 平静长参考",
    "lively": "实验 · 活泼参考",
    "question": "实验 · 口语问句参考",
}
DESCRIPTIONS = {
    "baseline": "已发布的 v1.1：平静参考，随机 seed",
    "calm_control": "同一段平静参考，seed=20251225，temperature=0.85",
    "lively": "活泼高能量参考：もう、松茸ごときで…（6.71s）",
    "question": "口语问句参考：じゃあお母さんに…（4.43s）",
}
LANGS = ["zh", "en", "ja"]


def analyze(path: Path) -> dict:
    # librosa/soundfile read Ogg Vorbis to mono float; duration/energy use native rate.
    y, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    duration = len(y) / sr
    rms = float(np.sqrt(np.mean(y * y))) if len(y) else 0.0
    rms_db = 20 * math.log10(max(rms, 1e-9))
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000) if sr != 16000 else y
    f0, voiced, prob = librosa.pyin(y16, fmin=65, fmax=520, sr=16000, frame_length=1024, hop_length=160, fill_na=np.nan)
    mask = np.isfinite(f0) & voiced
    values = f0[mask]
    result = {"duration_s": round(duration, 4), "rms_dbfs": round(rms_db, 2), "peak_dbfs": round(20*math.log10(max(peak,1e-9)), 2),
              "voiced_frames": int(len(values)), "voiced_ratio": round(float(np.mean(mask)) if len(mask) else 0, 3)}
    if len(values) >= 4:
        k = max(1, len(values) // 4)
        first = float(np.median(values[:k]))
        last = float(np.median(values[-k:]))
        median = float(np.median(values))
        st = 12 * np.log2(values / median)
        result.update({"f0_median_hz": round(median, 1), "f0_first_q_hz": round(first, 1), "f0_last_q_hz": round(last, 1),
                       "f0_terminal_slope_st": round(float(12 * np.log2(last / first)), 2),
                       "f0_variability_st": round(float(np.std(st)), 2),
                       "f0_range_st": round(float(np.percentile(st, 95) - np.percentile(st, 5)), 2)})
    else:
        result.update({"f0_median_hz": None, "f0_first_q_hz": None, "f0_last_q_hz": None,
                       "f0_terminal_slope_st": None, "f0_variability_st": None, "f0_range_st": None})
    return result


def main() -> int:
    rows = []
    for lang in LANGS:
        for variant in VARIANTS:
            for item in MANIFEST["items"]:
                path = OUT / "audio" / lang / variant / f"{item['id']}.ogg"
                m = analyze(path)
                rows.append({"lang": lang, "variant": variant, "id": item["id"], "category": item["category"], "page": item["page"], "line": item["line"],
                             "text": item["texts"][lang], "path": path.relative_to(OUT).as_posix(), **m})
                print(f"{lang}/{variant}/{item['id']} dur={m['duration_s']:.3f}s slope={m['f0_terminal_slope_st']}", flush=True)
    (OUT / "metrics.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["lang", "variant", "id", "category", "page", "line", "text", "path", "duration_s", "rms_dbfs", "peak_dbfs", "voiced_frames", "voiced_ratio", "f0_median_hz", "f0_first_q_hz", "f0_last_q_hz", "f0_terminal_slope_st", "f0_variability_st", "f0_range_st"]
    with (OUT / "metrics.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader(); w.writerows(rows)
    summary = {}
    for lang in LANGS:
        summary[lang] = {}
        for variant in VARIANTS:
            group = [r for r in rows if r["lang"] == lang and r["variant"] == variant]
            slopes = [r["f0_terminal_slope_st"] for r in group if r["f0_terminal_slope_st"] is not None]
            durs = [r["duration_s"] for r in group]; rmsv = [r["rms_dbfs"] for r in group]
            summary[lang][variant] = {
                "n": len(group), "n_f0": len(slopes),
                "mean_duration_s": round(float(np.mean(durs)), 3), "median_duration_s": round(float(np.median(durs)), 3),
                "mean_rms_dbfs": round(float(np.mean(rmsv)), 2),
                "mean_terminal_slope_st": round(float(np.mean(slopes)), 2) if slopes else None,
                "median_terminal_slope_st": round(float(np.median(slopes)), 2) if slopes else None,
                "strong_falling_pct_le_-2st": round(100 * sum(s <= -2 for s in slopes) / len(slopes), 1) if slopes else None,
                "rising_pct_ge_+1st": round(100 * sum(s >= 1 for s in slopes) / len(slopes), 1) if slopes else None,
                "mean_f0_variability_st": round(float(np.mean([r["f0_variability_st"] for r in group if r["f0_variability_st"] is not None])), 2) if slopes else None,
            }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    # ---------- Offline, dependency-free A/B listening page ----------
    css = """
body{font-family:Segoe UI,'Microsoft YaHei',sans-serif;background:#111827;color:#e5e7eb;margin:0;padding:24px}
h1{font-size:24px;margin:0 0 8px}h2{margin-top:32px;border-bottom:1px solid #374151;padding-bottom:8px}
.note{color:#9ca3af;line-height:1.6;max-width:1200px}.badge{display:inline-block;background:#1f2937;border:1px solid #374151;border-radius:6px;padding:2px 8px;margin:2px;font-size:12px}
table{border-collapse:collapse;width:100%;margin-top:12px;table-layout:fixed}th,td{border:1px solid #374151;padding:8px;vertical-align:top}
th{background:#1f2937;position:sticky;top:0;z-index:2}th:first-child{width:185px}th:nth-child(2){width:190px}
.item{font-size:15px;font-weight:600}.meta{color:#9ca3af;font-size:12px;margin-top:4px}.audio{width:100%;height:34px;margin:3px 0}
.metric{font-size:11px;color:#93c5fd;line-height:1.45}.variant{font-size:12px;font-weight:600;color:#fbbf24;margin-bottom:2px}
.card{background:#182131;border-radius:6px;padding:5px;margin-bottom:6px}
details{margin-top:10px}summary{cursor:pointer;font-size:18px;font-weight:700;padding:8px 0}
.summary-table{width:auto;min-width:950px}.summary-table th,.summary-table td{font-size:12px;padding:5px 8px}
@media(max-width:1100px){body{padding:10px}table{table-layout:auto}}
"""
    esc = html.escape
    parts = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>鉴纯夏短语音语气对比 Round 1</title><style>'+css+'</style></head><body>',
             '<h1>鉴纯夏 × X4 短语音语气对比 · Round 1</h1>',
             '<div class="note">25 个相同的 page/line，分别读取中文、英文、日文文本；每格四个音频：<b>v1.1发布基线</b>、<b>平静参考对照重录</b>、<b>活泼参考</b>、<b>问句参考</b>。建议戴耳机按每行从左到右听。三种实验重录都使用 <code>seed=20251225, temperature=0.85</code>，其余采样参数相同；差别主要是参考音频的语气。指标中的“尾音斜率”来自 pyin 声调估计，负值=尾音相对首段下降，仅作辅助，不能替代人耳听感。请按发音、自然度、是否像鉴纯夏以及拼接可用性评分。</div>',
             '<div><span class="badge">共25条 × 3语 × 4版本 = 300个音频</span><span class="badge">无自动胜负结论，等待人工试听</span></div>']
    # Reference cards.
    for v in ["calm_control", "lively", "question"]:
        info = MANIFEST["variants"][v]
        parts.append(f'<details><summary>参考音频：{esc(LABELS[v])}（{info["duration_s"]:.2f}s，RMS {info["rms_dbfs"]:.1f} dBFS）</summary><div class="note">{esc(info["text"])}</div><audio controls preload="none" src="ref_{v}.ogg"></audio></details>')
    for lang in LANGS:
        title = {"zh":"中文","en":"English","ja":"日本語"}[lang]
        parts.append(f'<h2>{title}</h2><table><thead><tr><th>ID / 类别 / 文本</th>')
        for variant in VARIANTS:
            parts.append(f'<th>{esc(LABELS[variant])}<div class="note" style="font-size:11px">{esc(DESCRIPTIONS[variant])}</div></th>')
        parts.append('</tr></thead><tbody>')
        lookup = {(r["lang"], r["variant"], r["id"]): r for r in rows}
        for item in MANIFEST["items"]:
            parts.append(f'<tr><td><div class="item">{item["id"]} · {esc(item["texts"][lang])}</div><div class="meta">{esc(item["category"])} · page {item["page"]} / line {item["line"]}</div></td>')
            for variant in VARIANTS:
                r = lookup[(lang, variant, item["id"])]
                metrics = f'{r["duration_s"]:.3f}s · RMS {r["rms_dbfs"]:.1f}dBFS'
                slope = r["f0_terminal_slope_st"]
                if slope is not None:
                    metrics += f' · 尾音 {slope:+.1f}st · F0波动 {r["f0_variability_st"]:.1f}st'
                parts.append(f'<td><div class="variant">{esc(LABELS[variant])}</div><audio class="audio" controls preload="none" src="{r["path"]}"></audio><div class="metric">{metrics}</div></td>')
            parts.append('</tr>')
        parts.append('</tbody></table>')
    parts.append('<h2>客观指标汇总（只作辅助）</h2><div class="note">每格为25条中可估出F0的音频汇总。尾音斜率=最后1/4有声帧相对最初1/4有声帧的半音变化；强烈下降比例=斜率≤-2半音。F0由 pyin 自动估计，短促/清音可能低估，不可当自然度评分。</div>')
    parts.append('<table class="summary-table"><thead><tr><th>语言</th><th>版本</th><th>可用F0条数</th><th>平均时长s</th><th>平均RMS dBFS</th><th>平均尾音st</th><th>尾音中位st</th><th>强下降≤-2st</th><th>上扬≥+1st</th><th>F0波动st</th></tr></thead><tbody>')
    for lang in ["ja","zh","en"]:
        for v in VARIANTS:
            s=summary[lang][v]
            parts.append(f'<tr><td>{lang}</td><td>{esc(LABELS[v])}</td><td>{s["n_f0"]}/{s["n"]}</td><td>{s["mean_duration_s"]:.3f}</td><td>{s["mean_rms_dbfs"]:.2f}</td><td>{s["mean_terminal_slope_st"]:+.2f}</td><td>{s["median_terminal_slope_st"]:+.2f}</td><td>{s["strong_falling_pct_le_-2st"]:.1f}%</td><td>{s["rising_pct_ge_+1st"]:.1f}%</td><td>{s["mean_f0_variability_st"]:.2f}</td></tr>')
    parts.append('</tbody></table><p class="note">复现：先运行 <code>make_round1.py</code> 生成音频，再用整合包 Python 运行 <code>analyze_round1.py</code>。完整逐条数值在 <code>metrics.csv</code>。</p></body></html>')
    (OUT / "index.html").write_text("\n".join(parts), encoding="utf-8")
    # Reference previews in the same folder for the <audio> elements above.
    import shutil
    for v in ["calm_control", "lively", "question"]:
        src = Path(MANIFEST["variants"][v]["path"])
        ext = src.suffix.lower()
        if ext == ".wav":
            # Keep reference original WAV; HTML src names below use this explicit extension.
            shutil.copyfile(src, OUT / f"ref_{v}{ext}")
    # Patch reference preview src extension (three refs in manifest are wav).
    text = (OUT / "index.html").read_text(encoding="utf-8")
    for v in ["calm_control", "lively", "question"]:
        text = text.replace(f'src="ref_{v}.ogg"', f'src="ref_{v}.wav"')
    (OUT / "index.html").write_text(text, encoding="utf-8")
    compact = {l:{v:{k:s[k] for k in ("mean_terminal_slope_st","median_terminal_slope_st","strong_falling_pct_le_-2st","rising_pct_ge_+1st","mean_duration_s","mean_f0_variability_st")} for v,s in summary[l].items()} for l in ["ja","zh","en"]}
    print(json.dumps(compact, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
