#!/usr/bin/env python3
"""Resumable batch client for the local GPT-SoVITS /tts HTTP API.

Only the Python standard library is required. Each input item is sent to the
official GPT-SoVITS api_v2.py service, and a returned WAV is written atomically.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "config" / "sumika_defaults.json"


def load_items(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        items = []
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{number}: invalid JSON: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{number}: each JSONL row must be an object")
            items.append(item)
        return items
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            data = data.get("items")
        if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
            raise ValueError("JSON input must be an array of objects or {'items': [...]}")
        return data
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            return [dict(row) for row in csv.DictReader(stream)]
    raise ValueError("input must be .jsonl, .json, or .csv")


def safe_name(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value).strip(" ._")
    return cleaned[:90] or "item"


def synthesize(api_url: str, payload: dict, *, timeout: float, retries: int) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        api_url.rstrip("/") + "/tts",
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
                content_type = response.headers.get("Content-Type", "")
            if not body.startswith(b"RIFF") or len(body) < 45:
                detail = body[:1000].decode("utf-8", "replace")
                raise RuntimeError(
                    f"API returned {content_type or 'unknown content type'}, not a WAV: {detail}"
                )
            return body
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            last_error = RuntimeError(f"HTTP {exc.code}: {detail}")
            if exc.code not in {429, 500, 502, 503, 504}:
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = RuntimeError(f"request failed: {exc}")
        if attempt < retries:
            time.sleep(min(2 ** attempt, 8))
    raise last_error or RuntimeError("synthesis failed")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Batch-synthesize text with GPT-SoVITS api_v2.py and save resumable WAV outputs."
    )
    parser.add_argument("--input", required=True, type=Path, help=".jsonl / .json / .csv request list")
    parser.add_argument("--out", type=Path, default=ROOT / "outputs" / "batch", help="output directory")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="default voice/inference settings")
    parser.add_argument("--api", help="override API base URL")
    parser.add_argument("--ref-audio", help="override reference WAV path")
    parser.add_argument("--prompt-text", help="override reference transcript")
    parser.add_argument("--prompt-lang", help="override reference language (ja/zh/en/ko/yue/auto)")
    parser.add_argument("--text-lang", help="default synthesis language override")
    parser.add_argument("--workers", type=int, default=1, help="parallel HTTP requests (GPU usually fastest at 1)")
    parser.add_argument("--timeout", type=float, default=300, help="per-request timeout in seconds")
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    defaults = json.loads(args.config.read_text(encoding="utf-8-sig"))
    api_url = args.api or os.environ.get("GPT_SOVITS_API") or defaults.get("api_url") or "http://127.0.0.1:9880"
    ref_audio = args.ref_audio or defaults["ref_audio_path"]
    ref_path = Path(ref_audio)
    if not ref_path.is_absolute():
        ref_path = ROOT / ref_path
    if not ref_path.is_file():
        raise SystemExit(f"reference audio not found: {ref_path}")
    inference = dict(defaults.get("params") or {})
    items = load_items(args.input)
    if not items:
        raise SystemExit("input contains no requests")
    args.out.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, Path, dict]] = []
    used_names: set[str] = set()
    for index, raw in enumerate(items, 1):
        text = str(raw.get("text") or "").strip()
        if not text:
            raise SystemExit(f"request {index}: text is required")
        item_id = safe_name(str(raw.get("id") or f"line_{index:04d}"))
        base = item_id
        suffix = 2
        while item_id.casefold() in used_names:
            item_id = f"{base}_{suffix}"
            suffix += 1
        used_names.add(item_id.casefold())
        output = args.out / f"{item_id}.wav"
        payload = dict(inference)
        for key in (
            "top_k", "top_p", "temperature", "text_split_method", "batch_size",
            "batch_threshold", "split_bucket", "speed_factor", "fragment_interval",
            "seed", "streaming_mode", "parallel_infer", "repetition_penalty",
            "sample_steps", "super_sampling", "overlap_length", "min_chunk_length",
            "media_type",
        ):
            if key in raw and raw[key] not in (None, ""):
                payload[key] = raw[key]
        payload.update(
            text=text,
            text_lang=str(raw.get("text_lang") or args.text_lang or defaults.get("text_lang") or "zh"),
            ref_audio_path=str(ref_path.resolve()).replace("\\", "/"),
            prompt_text=str(raw.get("prompt_text") or args.prompt_text or defaults.get("prompt_text") or ""),
            prompt_lang=str(raw.get("prompt_lang") or args.prompt_lang or defaults.get("prompt_lang") or "ja"),
            streaming_mode=False,
            media_type="wav",
        )
        jobs.append((item_id, output, payload))

    results_path = args.out / "results.jsonl"
    counts = {"ok": 0, "skipped": 0, "failed": 0}

    def run(job):
        item_id, output, payload = job
        if output.is_file() and output.stat().st_size > 44 and not args.overwrite:
            return item_id, output, payload, b"", "skipped", 0.0
        started = time.perf_counter()
        audio = synthesize(api_url, payload, timeout=args.timeout, retries=args.retries)
        temp = output.with_suffix(output.suffix + ".part")
        temp.write_bytes(audio)
        os.replace(temp, output)
        return item_id, output, payload, audio, "ok", time.perf_counter() - started

    with results_path.open("a", encoding="utf-8") as result_stream:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = {pool.submit(run, job): job for job in jobs}
            for future in concurrent.futures.as_completed(futures):
                try:
                    item_id, output, payload, audio, state, elapsed = future.result()
                except Exception as exc:
                    item_id, output, payload = futures[future]
                    counts["failed"] += 1
                    record = {
                        "id": item_id, "status": "failed", "output": str(output),
                        "bytes": 0, "elapsed_s": None, "text": payload["text"],
                        "text_lang": payload["text_lang"], "error": str(exc),
                    }
                    result_stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                    result_stream.flush()
                    print(f"[failed] {output.name}: {exc}", flush=True)
                    continue
                counts[state] += 1
                record = {
                    "id": item_id, "status": state, "output": str(output),
                    "bytes": len(audio), "elapsed_s": round(elapsed, 3),
                    "text": payload["text"], "text_lang": payload["text_lang"],
                    "error": None,
                }
                result_stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                result_stream.flush()
                print(f"[{state}] {output.name} ({elapsed:.2f}s)", flush=True)

    summary = {"total": len(jobs), **counts, "out": str(args.out.resolve())}
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
