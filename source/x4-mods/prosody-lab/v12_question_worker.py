#!/usr/bin/env python3
"""Full v1.2 question-reference synthesis for all remaining common-short items.

Order is strictly ja -> zh -> en. Within the current language only, two local
APIs accelerate generation. Already generated Round 1/2 takes are reused.
"""
from __future__ import annotations

import json
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
X4MODS = ROOT / "x4-mods"
sys.path.insert(0, str(X4MODS))
sys.path.insert(0, str(HERE))
import build_sumika_mod as builder  # noqa: E402
import make_round2 as r2  # noqa: E402

WORK = HERE / "v12_work"
RAWROOT = WORK / "raw"
QOGG = WORK / "question_ogg"
LENGTH_LIMITS = r2.LENGTH_LIMITS
LANGS = ["ja", "zh", "en"]


def common_short_keys():
    manifests = {l: json.loads((X4MODS / "reports" / f"lines_{l}.json").read_text(encoding="utf-8")) for l in LANGS}
    maps = {l: {e["page"] + "/" + e["line"]: e for e in manifests[l] if not e.get("skip_reason")} for l in LANGS}
    keys = []
    for key in sorted(maps["en"], key=lambda k: (int(k.split("/")[0]), int(k.split("/")[1]) if k.split("/")[1].isdigit() else 0, k)):
        if all(maps[l].get(key) for l in LANGS) and all(len(maps[l][key]["tts_text"].strip()) <= LENGTH_LIMITS[l] for l in LANGS):
            keys.append(key)
    if len(keys) != 2861:
        raise RuntimeError(f"unexpected common-short pool {len(keys)}")
    return keys, maps


def main() -> int:
    for p in (WORK, RAWROOT, QOGG):
        p.mkdir(parents=True, exist_ok=True)
    for l in LANGS:
        (QOGG / l).mkdir(parents=True, exist_ok=True)
        (RAWROOT / l).mkdir(parents=True, exist_ok=True)
    keys, maps = common_short_keys()
    r2man = json.loads((HERE / "round2" / "manifest.json").read_text(encoding="utf-8"))
    r2map = {it["page"] + "/" + it["line"]: it for it in r2man["items"]}
    qmeta = json.loads((ROOT / "datasets" / "sumika" / "metadata.json").read_text(encoding="utf-8"))
    qm = next(m for m in qmeta if m["source_item_id"] == 61)
    qref = {"path": ROOT / "datasets" / "sumika" / qm["relative_path"], "prompt_text": qm["text_clean_ja"]}
    params = dict(json.loads((ROOT / "config" / "sumika_defaults.json").read_text(encoding="utf-8"))["params"])
    (WORK / "question_reference.json").write_text(json.dumps({"source_item": 61, "prompt_text": qm["text_clean_ja"], "path": str(qref["path"]), "seed": r2.RNG_SEED, "temperature": 0.85, "params": params}, ensure_ascii=False, indent=2), encoding="utf-8")
    result = {}
    for lang in LANGS:
        started = time.time()
        # Reuse the 300 takes from Round 2 (including prior25).
        for key in r2map:
            src = HERE / "round2" / "audio" / "question" / lang / f"{r2map[key]['id']}.ogg"
            dst = QOGG / lang / f"{key.replace('/', '_')}.ogg"
            if not dst.is_file() or dst.stat().st_size < 1000:
                shutil.copyfile(src, dst)
        missing_keys = [k for k in keys if k not in r2map]
        jobs = []
        resumed = 0
        for key in missing_keys:
            page, line = key.split("/")
            entry = maps[lang][key]
            out = QOGG / lang / f"{page}_{line}.ogg"
            if out.is_file() and out.stat().st_size > 1000:
                resumed += 1
            else:
                jobs.append((key, entry, out))
        print(f"=== {lang}: total short={len(keys)} reused={len(r2map)} cached_new={resumed} to_generate={len(jobs)} ===", flush=True)
        failures = []
        done = 0
        lock = threading.Lock()

        def work(job):
            nonlocal done
            key, entry, out = job
            page, line = key.split("/")
            raw_path = RAWROOT / lang / page / f"{line}.wav"
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            if builder.valid_raw_wav(raw_path):
                raw = raw_path.read_bytes()
            else:
                raw = r2.request_wav(entry, lang, qref, params, sum(map(ord, key)))
                tmp = raw_path.with_suffix(".wav.part")
                tmp.write_bytes(raw)
                tmp.replace(raw_path)
            trimmed, _ = builder.trim_and_measure(raw)
            builder.encode_ogg(trimmed, out, builder.FFMPEG)
            with lock:
                done += 1
                if done % 10 == 0 or done == len(jobs):
                    el = time.time() - started
                    rate = done / el if el else 0
                    eta = (len(jobs) - done) / rate if rate else 0
                    print(f"[{lang}] {done}/{len(jobs)} new={done} resumed={resumed} failures={len(failures)} rate={rate:.2f}/s elapsed={el:.0f}s eta={eta:.0f}s", flush=True)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = {pool.submit(work, j): j for j in jobs}
            for future in as_completed(futs):
                try:
                    future.result()
                except Exception as exc:
                    key, entry, out = futs[future]
                    failures.append({"page": entry["page"], "line": entry["line"], "error": str(exc)})
                    print(f"[FAIL] {lang}/{key}: {exc}", flush=True)
        count = len(list((QOGG / lang).glob("*.ogg")))
        result[lang] = {"total_short": len(keys), "reused": len(r2map), "expected_new": len(missing_keys), "resumed": resumed, "generated_now": done, "failures": failures, "ogg_count": count, "elapsed_s": round(time.time() - started, 1)}
        (WORK / "generation_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({lang: {k: v for k, v in result[lang].items() if k != "failures"}}, ensure_ascii=False), flush=True)
        if failures:
            print(f"[{lang}] {len(failures)} failures; aborting language order for resume", flush=True)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
