#!/usr/bin/env python3
"""Compute v1.2 final audio QC from actual selected OGG files (bundled Python)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from statistics import median

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
X4MODS = ROOT / "x4-mods"
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from v12_question_worker import common_short_keys, WORK  # noqa: E402

OUT = WORK / "qc"


def read_qc_old(path: Path):
    rows = {}
    with path.open(encoding="utf-8") as f:
        header = next(f)
        for line in f:
            page, line_id, duration, rms, peak, text = line.rstrip("\n").split("\t", 5)
            rows[page + "/" + line_id] = (float(duration), float(rms), float(peak), text)
    return rows


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    keys, maps = common_short_keys()
    short = set(keys)
    out_summary = {}
    for lang in ["ja", "zh", "en"]:
        old = read_qc_old(X4MODS / "reports" / f"audio_qc_{lang}.tsv")
        manifest = json.loads((X4MODS / "reports" / f"lines_{lang}.json").read_text(encoding="utf-8"))
        speak = [e for e in manifest if not e.get("skip_reason")]
        out_rows = []
        for i, e in enumerate(speak, 1):
            key = e["page"] + "/" + e["line"]
            if key in short:
                path = WORK / "selected" / lang / f"{e['page']}_{e['line']}.ogg"
                y, sr = sf.read(str(path), dtype="float64", always_2d=False)
                if y.ndim > 1:
                    y = y.mean(axis=1)
                rms = float(np.sqrt(np.mean(y.astype(np.float64) ** 2)) * 32768.0)
                peak = float(np.max(np.abs(y)) * 32768.0)
                duration = len(y) / sr
                out_rows.append((e["page"], e["line"], round(duration, 4), round(rms, 1), round(peak, 1), e["tts_text"]))
            else:
                if key not in old:
                    raise RuntimeError(f"missing old QC {lang} {key}")
                out_rows.append((e["page"], e["line"], *old[key]))
            if i % 500 == 0 or i == len(speak):
                print(f"[{lang}] qc {i}/{len(speak)}", flush=True)
        tsv = OUT / f"audio_qc_{lang}.tsv"
        with tsv.open("w", encoding="utf-8", newline="") as fh:
            fh.write("page\tline\tduration_s\trms\tpeak\ttext\n")
            for page, line, dur, rms, peak, text in out_rows:
                fh.write(f"{page}\t{line}\t{dur}\t{rms}\t{peak}\t{text.replace(chr(9), ' ')}\n")
        durations = sorted(r[2] for r in out_rows)
        out_summary[lang] = {"rows": len(out_rows), "short_from_v12": sum(e["page"] + "/" + e["line"] in short for e in speak),
                             "long_from_v1_1": sum(e["page"] + "/" + e["line"] not in short for e in speak),
                             "min_s": durations[0], "median_s": median(durations), "max_s": durations[-1], "total_s": round(sum(durations), 3),
                             "min_rms": min(r[3] for r in out_rows), "min_peak": min(r[4] for r in out_rows)}
    (OUT / "qc_summary.json").write_text(json.dumps(out_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out_summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
