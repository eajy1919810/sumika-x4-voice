#!/usr/bin/env python3
"""Build a local, training-oriented Kagami Sumika speech dataset.

Audio and speaker attribution come from muvluv-voice-tools' local two-title
atlas (Muv-Luv + Muv-Luv Alternative). The script never edits game archives or
the voice tool's source. Derived audio and metadata stay under this directory.
"""
from __future__ import annotations

import argparse
import audioop
import csv
import hashlib
import json
import math
import random
import re
import shutil
import sqlite3
import statistics
import sys
import time
import wave
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOL = ROOT / "tools" / "muvluv-voice-tools"
DB = TOOL / "muv_voice" / "data" / "voice_atlas.sqlite"
OUT = HERE / "sumika"
PROFILES = ("ml", "mla")
SPEAKER = "鑑純夏"
REFERENCE_WAV = "muvluv16_00135.wav"  # Item 68: calm, 7.78 s, clear full sentence.
MIN_SECONDS = 0.30
MAX_SECONDS = 15.0
RECOMMENDED_SECONDS = 3600


def build_two_title_atlas() -> dict:
    sys.path.insert(0, str(TOOL))
    from muv_voice import core

    core.PROFILES = {key: core.PROFILES[key] for key in PROFILES}
    print("building the local two-title atlas...", flush=True)
    stats = core.build_database(progress=lambda message: print(message, flush=True))
    return stats["audit"]


def clean_transcript(raw: str) -> str:
    """Remove presentation markup while preserving the spoken Japanese text."""
    text = (raw or "").replace("\u3000", " ").strip()
    text = re.sub(r"^【(?:純夏|鑑純夏|鉴纯夏)】", "", text).strip()
    text = text.replace("「", "").replace("」", "").replace("『", "").replace("』", "")
    text = re.sub(r"…\s*…", "……", text)
    text = re.sub(r"\s+", " ", text).strip()
    punctuation = r"、。！？!?…‥～〜ー"
    text = re.sub(r"(?<=[" + punctuation + r"]) +", "", text)
    text = re.sub(r" +(?=[" + punctuation + r"])", "", text)
    jp = r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
    text = re.sub(r"(?<=[" + jp + r"]) +(?=[" + jp + r"])", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text.replace("|", "｜")


def has_lexical_content(text: str) -> bool:
    return bool(
        re.search(
            r"[\u3041-\u3096\u30a1-\u30fa\u30fc\u3400-\u4dbf\u4e00-\u9fff"
            r"々〆ヵヶA-Za-z0-9Ａ-Ｚａ-ｚ０-９]",
            text,
        )
    )


def inspect_wav(path: Path) -> dict:
    with wave.open(str(path), "rb") as stream:
        channels = stream.getnchannels()
        width = stream.getsampwidth()
        rate = stream.getframerate()
        frames = stream.getnframes()
        compression = stream.getcomptype()
        pcm = stream.readframes(frames)
    if compression != "NONE" or width != 2:
        raise ValueError(f"expected uncompressed 16-bit PCM: {path}")
    if frames != len(pcm) // (channels * width):
        raise ValueError(f"truncated PCM data: {path}")
    rms = audioop.rms(pcm, width)
    peak = audioop.max(pcm, width)
    return {
        "duration_s": round(frames / rate, 6),
        "sample_rate_hz": rate,
        "channels": channels,
        "bits_per_sample": width * 8,
        "rms": rms,
        "peak": peak,
        "rms_dbfs": round(20 * math.log10(max(rms, 1) / 32768.0), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the local Sumika training dataset.")
    parser.add_argument("--rebuild-atlas", action="store_true", help="rebuild ML/MLA SQLite before export")
    parser.add_argument("--recommended-seconds", type=float, default=RECOMMENDED_SECONDS)
    args = parser.parse_args()

    if args.rebuild_atlas or not DB.is_file():
        audit = build_two_title_atlas()
        print("atlas audit ok:", audit["ok"], flush=True)
    if not DB.is_file():
        raise SystemExit(f"atlas missing: {DB}")
    if OUT.exists():
        expected = (HERE / "sumika").resolve()
        if OUT.resolve() != expected:
            raise RuntimeError("refusing to clean an unexpected output path")
        shutil.rmtree(OUT)
    (OUT / "wavs").mkdir(parents=True)
    (OUT / "reference").mkdir()
    (OUT / "other_audio").mkdir()
    (OUT / "gpt_sovits").mkdir()

    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    rows = [
        dict(row)
        for row in conn.execute(
            """
            SELECT * FROM catalog_items
            WHERE category='voice' AND safe_single=1 AND canonical_speaker=?
              AND exists_flag=1
            ORDER BY item_id
            """,
            (SPEAKER,),
        )
    ]
    conn.close()
    if not rows:
        raise SystemExit("no safe solo Sumika rows found")

    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["wav_path"], []).append(row)
    unique_rows = [group[0] for group in groups.values()]
    print(f"safe solo occurrences={len(rows)} unique={len(unique_rows)}", flush=True)

    metadata = []
    for index, row in enumerate(unique_rows, 1):
        group = groups[row["wav_path"]]
        source = TOOL / row["wav_path"]
        audio = inspect_wav(source)
        raw_text = row["text_ja"] or row["text_primary"] or ""
        text = clean_transcript(raw_text)
        lexical = has_lexical_content(text)
        if row["wav_name"] == REFERENCE_WAV and lexical and MIN_SECONDS <= audio["duration_s"] <= MAX_SECONDS:
            role, relative = "reference", "reference/sumika_ref.wav"
        elif not lexical:
            role, relative = "other_nonlexical", f"other_audio/sumika_{index:04d}.wav"
        elif not (MIN_SECONDS <= audio["duration_s"] <= MAX_SECONDS):
            role, relative = "other_duration", f"other_audio/sumika_{index:04d}.wav"
        elif audio["rms_dbfs"] < -50 or audio["peak"] < 500:
            role, relative = "other_quality", f"other_audio/sumika_{index:04d}.wav"
        else:
            role, relative = "train", f"wavs/sumika_{index:04d}.wav"
        destination = OUT / relative
        shutil.copy2(source, destination)
        metadata.append(
            {
                "dataset_id": f"sumika_{index:04d}",
                "role": role,
                "relative_path": relative.replace("\\", "/"),
                "source_game": row["game_id"],
                "source_wav": row["wav_name"],
                "source_item_id": row["item_id"],
                "source_occurrences": len(group),
                "source_item_ids": ";".join(str(item["item_id"]) for item in group),
                "source_attribution": row["attribution"],
                "duration_s": audio["duration_s"],
                "sample_rate_hz": audio["sample_rate_hz"],
                "channels": audio["channels"],
                "bits_per_sample": audio["bits_per_sample"],
                "rms_dbfs": audio["rms_dbfs"],
                "peak": audio["peak"],
                "text_eligible": lexical,
                "language": "ja",
                "text_raw_ja": raw_text,
                "text_clean_ja": text,
            }
        )
        if index % 1000 == 0:
            print(f"prepared {index}/{len(unique_rows)}", flush=True)

    train = [row for row in metadata if row["role"] == "train"]
    reference = next(row for row in metadata if row["role"] == "reference")
    for rows_for_game in (
        [row for row in metadata if row["role"] == "train" and row["source_game"] == "ml"],
        [row for row in metadata if row["role"] == "train" and row["source_game"] == "mla"],
    ):
        rows_for_game.sort(key=lambda row: row["source_item_id"])

    fieldnames = list(metadata[0].keys())
    with (OUT / "metadata.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(metadata)
    (OUT / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    def list_line(row: dict) -> str:
        absolute = (OUT / row["relative_path"]).resolve().as_posix()
        return f"{absolute}|sumika|ja|{row['text_clean_ja']}"

    list_path = OUT / "gpt_sovits" / "sumika.list"
    list_path.write_text("".join(list_line(row) + "\n" for row in train), encoding="utf-8")

    # A balanced, deterministic ~60-minute subset for a practical first fine-tune.
    rng = random.Random(20250606)
    train_seconds = sum(row["duration_s"] for row in train)
    recommended = []
    for game in PROFILES:
        pool = [
            row
            for row in train
            if row["source_game"] == game
            and 1.2 <= row["duration_s"] <= 8.0
            and row["rms_dbfs"] >= -35
        ]
        pool.sort(key=lambda row: row["source_item_id"])
        budget = args.recommended_seconds * sum(
            row["duration_s"] for row in train if row["source_game"] == game
        ) / train_seconds
        chosen = []
        total = 0.0
        # Deterministic shuffled sweep gives story-wide coverage without cherry-picking text.
        order = list(pool)
        rng.shuffle(order)
        for row in order:
            if total >= budget:
                break
            chosen.append(row)
            total += row["duration_s"]
        recommended.extend(chosen)
    recommended.sort(key=lambda row: row["source_item_id"])
    (OUT / "gpt_sovits" / "sumika_recommended_60min.list").write_text(
        "".join(list_line(row) + "\n" for row in recommended), encoding="utf-8"
    )

    def stats(rows_: list[dict]) -> dict:
        seconds = [row["duration_s"] for row in rows_]
        return {
            "clips": len(rows_),
            "duration_s": round(sum(seconds), 2),
            "duration_hours": round(sum(seconds) / 3600, 3),
            "by_game": dict(Counter(row["source_game"] for row in rows_)),
            "min_s": min(seconds) if seconds else 0,
            "median_s": round(statistics.median(seconds), 3) if seconds else 0,
            "max_s": max(seconds) if seconds else 0,
        }

    sha = hashlib.sha256((OUT / reference["relative_path"]).read_bytes()).hexdigest()
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source_tool": {
            "repository": "https://github.com/KaramachiA217/muvluv-voice-tools",
            "commit": "2bbedafcd209e0acd959cdfc98c5507f8f594228",
            "atlas": str(DB),
            "titles": list(PROFILES),
        },
        "selection": {
            "category": "voice",
            "safe_single": True,
            "canonical_speaker": SPEAKER,
            "occurrences": len(rows),
            "unique_wavs": len(unique_rows),
            "deduplicated_occurrences": len(rows) - len(unique_rows),
            "all_occurrence_attributions": dict(Counter(row["attribution"] for row in rows)),
            "audio_format": {"container": "RIFF/WAVE", "codec": "PCM s16le", "channels": 1, "rate_hz": 44100},
        },
        "roles": dict(Counter(row["role"] for row in metadata)),
        "train": stats(train),
        "reference": {**reference, "sha256": sha},
        "recommended_60min": stats(recommended),
        "all_unique_audio": stats(metadata),
        "quality": {
            "duration_limits_s": [MIN_SECONDS, MAX_SECONDS],
            "min_rms_dbfs": min(row["rms_dbfs"] for row in metadata),
            "median_rms_dbfs": statistics.median(row["rms_dbfs"] for row in metadata),
            "max_rms_dbfs": max(row["rms_dbfs"] for row in metadata),
            "min_peak": min(row["peak"] for row in metadata),
            "quality_rejected": sum(row["role"] == "other_quality" for row in metadata),
        },
        "transcripts": {
            "language": "ja",
            "lexical_clips": sum(row["text_eligible"] for row in metadata),
            "punctuation_only_clips": sum(not row["text_eligible"] for row in metadata),
            "note": "Japanese dialogue text is derived automatically from the local index; not human-verified.",
        },
        "usage": {
            "supervised_list": str(list_path),
            "supervised_lines": len(train),
            "recommended_list_lines": len(recommended),
        },
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
