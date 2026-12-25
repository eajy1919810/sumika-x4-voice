#!/usr/bin/env python3
"""Round 1: 25 short X4 AI utterances per language, baseline vs reference styles."""
from __future__ import annotations

import csv
import io
import json
import shutil
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
X4MODS = ROOT / "x4-mods"
sys.path.insert(0, str(X4MODS))
import build_sumika_mod as builder  # noqa: E402

OUT = HERE / "round1"
AUDIO = OUT / "audio"
RAW = OUT / "raw"
API = "http://127.0.0.1:9880/tts"

# Same page/line IDs in all three localizations. All are deliberately short:
# star/system names, single-word ship names, station types, and short status words.
ITEMS = [
    ("S01", "20005", "1001", "星区名"), ("S02", "20005", "1002", "星区名"),
    ("S03", "20005", "1006", "星区名"), ("S04", "20005", "1007", "星区名"),
    ("S05", "20005", "1008", "星区名"), ("S06", "20005", "1012", "星区名"),
    ("S07", "20005", "1019", "星区名"), ("S08", "20005", "1020", "星区名"),
    ("S09", "20101", "10101", "船名"), ("S10", "20101", "10201", "船名"),
    ("S11", "20101", "10301", "船名"), ("S12", "20101", "10401", "船名"),
    ("S13", "20101", "10501", "船名"), ("S14", "20101", "10801", "船名"),
    ("S15", "20101", "11501", "船名"), ("S16", "20101", "11901", "船名"),
    ("S17", "20102", "1001", "空间站型"), ("S18", "20102", "1021", "空间站型"),
    ("S19", "20102", "1031", "空间站型"), ("S20", "20102", "1071", "空间站型"),
    ("S21", "10002", "1", "状态提示"), ("S22", "10002", "2", "状态提示"),
    ("S23", "10002", "3", "状态提示"), ("S24", "10002", "4", "状态提示"),
    ("S25", "10002", "50", "状态提示"),
]
LANG_TEXT = {"ja": "日本語", "zh": "中文", "en": "English"}
LANG_ID = {"ja": "ja", "zh": "zh", "en": "en"}


def load_refs():
    meta = json.loads((ROOT / "datasets" / "sumika" / "metadata.json").read_text(encoding="utf-8"))
    by_item = {m["source_item_id"]: m for m in meta}
    refs = {}
    for variant, item_id, label in (
        ("calm_control", 68, "对照 · 平静长参考（与 v1.1 同一段）"),
        ("lively", 56, "实验 · 活泼高能量参考"),
        ("question", 61, "实验 · 口语问句参考"),
    ):
        m = by_item[item_id]
        path = ROOT / "datasets" / "sumika" / m["relative_path"]
        if not path.is_file():
            path = ROOT / "datasets" / "sumika" / "reference" / "sumika_ref.wav"
        refs[variant] = {"label": label, "path": path, "prompt_text": m["text_clean_ja"], "source_item": item_id,
                         "duration_s": m["duration_s"], "rms_dbfs": m["rms_dbfs"], "text": m["text_clean_ja"]}
    return refs


def synth_raw(entry: dict, variant: dict, defaults: dict) -> bytes:
    payload = dict(defaults.get("params") or {})
    payload.update({
        "text": entry["tts_text"], "text_lang": LANG_ID[entry["language"]],
        "ref_audio_path": str(variant["path"].resolve()).replace("\\", "/"),
        "prompt_text": variant["prompt_text"], "prompt_lang": "ja",
        "text_split_method": "cut0" if entry["page"] == "10002" else "cut5",
        "media_type": "wav", "streaming_mode": False,
    })
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(API, data=data, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                body = response.read()
            if not body.startswith(b"RIFF") or len(body) < 1000:
                raise RuntimeError(f"not WAV: {body[:200]!r}")
            with wave.open(io.BytesIO(body), "rb") as w:
                if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getnframes() <= 0:
                    raise RuntimeError("unexpected WAV")
            return body
        except Exception as exc:
            last = exc
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise RuntimeError(str(last))


def main() -> int:
    defaults = json.loads((ROOT / "config" / "sumika_defaults.json").read_text(encoding="utf-8"))
    refs = load_refs()
    manifests = {lang: json.loads((X4MODS / "reports" / f"lines_{lang}.json").read_text(encoding="utf-8")) for lang in ("ja", "zh", "en")}
    for lang in ("ja", "zh", "en"):
        for variant in ["baseline", "calm_control", "lively", "question"]:
            (AUDIO / lang / variant).mkdir(parents=True, exist_ok=True)
    items = []
    for test_id, page, line, category in ITEMS:
        row = {"id": test_id, "page": page, "line": line, "category": category, "texts": {}, "baseline": {}}
        for lang in ("ja", "zh", "en"):
            e = next((x for x in manifests[lang] if x["page"] == page and x["line"] == line and not x["skip_reason"]), None)
            if e is None:
                raise RuntimeError(f"missing {lang} {page}/{line}")
            row["texts"][lang] = e["tts_text"]
            src = X4MODS / "work" / lang / "ogg" / f"{page}_{line}.ogg"
            dst = AUDIO / lang / "baseline" / f"{test_id}.ogg"
            shutil.copyfile(src, dst)
            row["baseline"][lang] = f"audio/{lang}/baseline/{test_id}.ogg"
        items.append(row)
    out_manifest = {"round": 1, "description": "25 short X4 AI utterance IDs, same semantic IDs across ja/zh/en. Baseline = shipped v1.1; three controlled variants use identical seed and inference parameters but different reference prosody.",
                    "seed": 20251225, "items": items,
                    "variants": {k: {kk: (str(vv) if isinstance(vv, Path) else vv) for kk, vv in v.items()} for k, v in refs.items()}}
    (OUT / "manifest.json").write_text(json.dumps(out_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "round1_items.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "category", "page", "line", "zh", "en", "ja"])
        for row in items:
            w.writerow([row["id"], row["category"], row["page"], row["line"], row["texts"]["zh"], row["texts"]["en"], row["texts"]["ja"]])
    # Generate only the experimental takes; baseline files are already validated v1.1 outputs.
    total = len(items) * 3 * 3
    done = resumed = 0
    failures = []
    started = time.time()
    for lang in ("ja", "zh", "en"):
        entry_map = {(e["page"], e["line"]): e for e in manifests[lang]}
        for variant_name in ("calm_control", "lively", "question"):
            variant = refs[variant_name]
            for row in items:
                entry = dict(entry_map[(row["page"], row["line"])])
                entry["language"] = lang
                raw_dir = RAW / lang / variant_name
                raw_dir.mkdir(parents=True, exist_ok=True)
                raw_path = raw_dir / f"{row['id']}.wav"
                out_path = AUDIO / lang / variant_name / f"{row['id']}.ogg"
                done += 1
                try:
                    if builder.valid_raw_wav(raw_path):
                        raw = raw_path.read_bytes()
                        resumed += 1
                    else:
                        payload = dict(defaults.get("params") or {})
                        payload.update({"seed": 20251225, "temperature": 0.85})
                        # synth_raw starts from defaults; pass deterministic overrides through a temporary copy.
                        old = defaults.get("params", {})
                        defaults["params"] = payload
                        try:
                            raw = synth_raw(entry, variant, defaults)
                        finally:
                            defaults["params"] = old
                        tmp = raw_path.with_suffix(".wav.part")
                        tmp.write_bytes(raw)
                        tmp.replace(raw_path)
                    trimmed, _ = builder.trim_and_measure(raw)
                    builder.encode_ogg(trimmed, out_path, builder.FFMPEG)
                except Exception as exc:
                    failures.append({"lang": lang, "variant": variant_name, "id": row["id"], "error": str(exc)})
                    print(f"[FAIL] {lang}/{variant_name}/{row['id']}: {exc}", flush=True)
                if done % 10 == 0 or done == total:
                    el = time.time() - started
                    print(f"[{done}/{total}] resumed={resumed} failures={len(failures)} elapsed={el:.1f}s rate={done/el:.2f}/s", flush=True)
    result = {"total": total, "resumed": resumed, "failures": failures, "elapsed_s": round(time.time() - started, 1), "audio_files": len(list(AUDIO.rglob("*.ogg")))}
    (OUT / "generation_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
