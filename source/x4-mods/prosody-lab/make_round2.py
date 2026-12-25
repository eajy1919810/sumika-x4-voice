#!/usr/bin/env python3
"""Round 2: stratified expansion to 300 short X4 utterances per language.

Every item is short in all three localizations. The original 25 regression items
are included; the other 275 are stratified proportionally over all eligible pages.
Only the question-reference variant is generated here, using two local APIs.
"""
from __future__ import annotations

import csv
import io
import json
import math
import random
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
X4MODS = ROOT / "x4-mods"
sys.path.insert(0, str(X4MODS))
import build_sumika_mod as builder  # noqa: E402

OUT = HERE / "round2"
AUDIO = OUT / "audio" / "question"
RAW = OUT / "raw"
ORIG = OUT / "original"
API_ENDPOINTS = ["http://127.0.0.1:9880/tts", "http://127.0.0.1:9881/tts"]
TARGET_N = 300
RNG_SEED = 20261225
LENGTH_LIMITS = {"en": 24, "zh": 12, "ja": 18}


def sample_items():
    manifests = {l: json.loads((X4MODS / "reports" / f"lines_{l}.json").read_text(encoding="utf-8")) for l in ("ja", "zh", "en")}
    maps = {l: {e["page"] + "/" + e["line"]: e for e in manifests[l] if not e.get("skip_reason")} for l in manifests}
    keys = sorted(maps["en"], key=lambda k: (int(k.split("/")[0]), int(k.split("/")[1]) if k.split("/")[1].isdigit() else 0, k))
    elig = []
    for key in keys:
        e = {l: maps[l].get(key) for l in ("en", "zh", "ja")}
        if not all(e.values()):
            continue
        text = {l: e[l]["tts_text"].strip() for l in ("en", "zh", "ja")}
        if all(len(text[l]) <= LENGTH_LIMITS[l] for l in LENGTH_LIMITS):
            elig.append({"key": key, "page": e["en"]["page"], "line": e["en"]["line"], "texts": text})
    r1 = json.loads((HERE / "round1" / "manifest.json").read_text(encoding="utf-8"))
    legacy = {it["page"] + "/" + it["line"]: it for it in r1["items"]}
    prior_keys = set(legacy)
    by_page = {}
    for x in elig:
        by_page.setdefault(x["page"], []).append(x)
    ideal = {p: len(v) * TARGET_N / len(elig) for p, v in by_page.items()}
    chosen = {p: [x for x in vals if x["key"] in prior_keys] for p, vals in by_page.items()}
    # Make sure every eligible page appears at least once.
    rng = random.Random(RNG_SEED)
    for p, vals in sorted(by_page.items()):
        if not chosen[p]:
            chosen[p].append(rng.choice(vals))
    total = sum(len(v) for v in chosen.values())
    while total < TARGET_N:
        order = sorted((p for p, vals in by_page.items() if len(chosen[p]) < len(vals)), key=lambda p: (-(ideal[p] - len(chosen[p])), p))
        p = order[0]
        remaining = [x for x in by_page[p] if x not in chosen[p]]
        chosen[p].append(rng.choice(remaining))
        total += 1
    flat = []
    for p in sorted(by_page, key=int):
        for x in sorted(chosen[p], key=lambda x: (int(x["line"]) if x["line"].isdigit() else 0, x["line"])):
            flat.append(x)
    if len(flat) != TARGET_N:
        raise RuntimeError(f"sample size {len(flat)} != {TARGET_N}")
    return elig, flat, legacy


def synth_payload(entry: dict, lang: str, question_ref: dict, params: dict) -> bytes:
    payload = dict(params)
    payload.update({
        "text": entry["tts_text"], "text_lang": lang,
        "ref_audio_path": str(question_ref["path"]).replace("\\", "/"),
        "prompt_text": question_ref["prompt_text"], "prompt_lang": "ja",
        "text_split_method": "cut0" if entry["page"] == "10002" else "cut5",
        "media_type": "wav", "streaming_mode": False,
        "seed": RNG_SEED, "temperature": 0.85,
    })
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def request_wav(entry: dict, lang: str, question_ref: dict, params: dict, offset: int) -> bytes:
    data = synth_payload(entry, lang, question_ref, params)
    last = None
    for attempt in range(4):
        endpoint = API_ENDPOINTS[(offset + attempt) % len(API_ENDPOINTS)]
        req = urllib.request.Request(endpoint, data=data, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=240) as response:
                body = response.read()
            if not body.startswith(b"RIFF") or len(body) < 1000:
                raise RuntimeError(f"not WAV: {body[:80]!r}")
            with wave.open(io.BytesIO(body), "rb") as w:
                if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getnframes() <= 0:
                    raise RuntimeError("unexpected WAV format")
            return body
        except Exception as exc:
            last = exc
            time.sleep(0.7 * (attempt + 1))
    raise RuntimeError(f"both APIs failed: {last}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for p in (RAW, ORIG):
        p.mkdir(parents=True, exist_ok=True)
    for lang in ("ja", "zh", "en"):
        (AUDIO / lang).mkdir(parents=True, exist_ok=True)
        (RAW / lang).mkdir(parents=True, exist_ok=True)
    elig, flat, legacy = sample_items()
    manifests = {l: json.loads((X4MODS / "reports" / f"lines_{l}.json").read_text(encoding="utf-8")) for l in ("ja", "zh", "en")}
    lookup = {(l, e["page"] + "/" + e["line"]): e for l in manifests for e in manifests[l] if not e.get("skip_reason")}
    roles = {r["page"]: {"role_zh": r.get("role_zh", ""), "title_en": r.get("title_en", "")} for r in json.loads((X4MODS / "AI语音替换范围.json").read_text(encoding="utf-8"))}
    items = []
    for index, x in enumerate(flat):
        rid = f"T{index+1:03d}"
        prior = legacy.get(x["key"])
        item = {"id": rid, "legacy_id": prior["id"] if prior else None, "page": x["page"], "line": x["line"],
                "regression": bool(prior), "texts": x["texts"], "lengths": {l: len(x["texts"][l]) for l in x["texts"]}, **roles.get(int(x["page"]) if x["page"].isdigit() else x["page"], {})}
        items.append(item)
    qmeta = json.loads((ROOT / "datasets" / "sumika" / "metadata.json").read_text(encoding="utf-8"))
    qm = next(m for m in qmeta if m["source_item_id"] == 61)
    question_ref = {"path": ROOT / "datasets" / "sumika" / qm["relative_path"], "prompt_text": qm["text_clean_ja"]}
    params = dict(json.loads((ROOT / "config" / "sumika_defaults.json").read_text(encoding="utf-8"))["params"])
    manifest = {"round": 2, "description": "300 short utterances per language; same page/line and each localized text; 25 Round1 regression items included. Question-reference only, fixed seed=20261225,temp=0.85.", "sample_rule": {"must_be_short_in_all_languages": LENGTH_LIMITS, "eligible": len(elig), "target": TARGET_N, "rng_seed": RNG_SEED, "strata": "all eligible pages, approximate proportional allocation, every page >=1"},
                "question_reference": {k: (str(v) if isinstance(v, Path) else v) for k, v in question_ref.items()}, "items": items}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "round2_items.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "legacy_id", "regression", "page", "line", "title_en", "zh", "en", "ja", "zh_len", "en_len", "ja_len"])
        for it in items:
            w.writerow([it["id"], it["legacy_id"] or "", it["regression"], it["page"], it["line"], it.get("title_en", ""), it["texts"]["zh"], it["texts"]["en"], it["texts"]["ja"], it["lengths"]["zh"], it["lengths"]["en"], it["lengths"]["ja"]])
    # Extract original English voice for every selected line once.
    idx = builder.load_all(builder.GAME, ["03"])
    for it in items:
        key = f"voice-l044/{it['page']}/normal/{it['line']}.ogg"
        e = idx.get(key) or next((v for k, v in idx.items() if k.lower() == key.lower()), None)
        if e is None:
            raise RuntimeError("missing original " + key)
        (ORIG / f"{it['id']}.ogg").write_bytes(builder.read_file(builder.GAME, e))
    r1audio = HERE / "round1" / "audio"
    jobs = []
    for it in items:
        key = it["page"] + "/" + it["line"]
        for lang in ("ja", "zh", "en"):
            out_path = AUDIO / lang / f"{it['id']}.ogg"
            if it["regression"]:
                prior = legacy[key]
                src = r1audio / lang / "question" / f"{prior['id']}.ogg"
                out_path.write_bytes(src.read_bytes())
            else:
                jobs.append((it, lang, lookup[(lang, key)]))
    started = time.time()
    failures = []
    completed = 0
    lock = threading.Lock()

    def work(job):
        nonlocal completed
        it, lang, entry = job
        raw_path = RAW / lang / f"{it['id']}.wav"
        out_path = AUDIO / lang / f"{it['id']}.ogg"
        raw = raw_path.read_bytes() if builder.valid_raw_wav(raw_path) else None
        resumed = raw is not None
        if raw is None:
            raw = request_wav(entry, lang, question_ref, params, sum(map(ord, it["page"] + it["line"])))
            tmp = raw_path.with_suffix(".wav.part")
            tmp.write_bytes(raw)
            tmp.replace(raw_path)
        trimmed, _ = builder.trim_and_measure(raw)
        builder.encode_ogg(trimmed, out_path, builder.FFMPEG)
        with lock:
            completed += 1
            if completed % 10 == 0 or completed == len(jobs):
                el = time.time() - started
                print(f"[{completed}/{len(jobs)}] resumed={resumed} failures={len(failures)} elapsed={el:.1f}s rate={completed/el:.2f}/s", flush=True)
        return {"id": it["id"], "lang": lang, "resumed": resumed}

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(work, j): j for j in jobs}
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                it, lang, _ = futures[future]
                failures.append({"id": it["id"], "lang": lang, "error": str(exc)})
                print(f"[FAIL] {it['id']}/{lang}: {exc}", flush=True)
    result = {"target_items": len(items), "tests": len(items) * 3, "jobs_new": len(jobs), "failures": failures, "elapsed_s": round(time.time() - started, 1), "question_ogg": len(list(AUDIO.rglob("*.ogg"))), "original_ogg": len(list(ORIG.glob("*.ogg")))}
    (OUT / "generation_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
