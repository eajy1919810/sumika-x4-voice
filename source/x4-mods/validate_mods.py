#!/usr/bin/env python3
"""Independent integrity, format and coverage checks for the three Sumika X4 mods."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FFPROBE = ROOT / "GPT-SoVITS-v2pro-20250604-nvidia50" / "runtime" / "ffprobe.exe"
EXPECTED_IDS = {
    "zh": "x4_sumika_zh", "en": "x4_sumika_en", "ja": "x4_sumika_ja",
}
ZIP_VERSION = "v1.2"
EXPECTED_CONTENT_VERSION = "120"
EXPECTED_MANIFEST_LINES = 3531
EXPECTED_SYNTH_LINES = 3519
EXPECTED_ARCHIVE_OGG = 4039
FALLBACK_LINES_10002 = ["10", "1006", "102001", "102002", "103001", "104001", "104002", "104003", "30229202", "30229203"]
FALLBACK_PATHS = {f"voice/10002/normal/{line}.ogg" for line in FALLBACK_LINES_10002}
FALLBACK_PATHS |= {f"voice/10002/comm/{line}.ogg" for line in ["10", "1006", "30229202", "30229203"]}
FALLBACK_PATHS |= {f"voice/10003/normal/{line}.ogg" for line in ["302930108fp", "302930109fp"]}
NO_WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def probe(path: Path) -> tuple[str, str]:
    proc = subprocess.run(
        [str(FFPROBE), "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=codec_name,channels,sample_rate", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, timeout=20,
        creationflags=NO_WINDOW_FLAGS,
    )
    return path.as_posix(), (proc.stdout + proc.stderr).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", action="store_true", help="also run ffprobe on all encoded clips")
    parser.add_argument("--only", default="zh,en,ja", help="comma separated subset for an incremental check")
    args = parser.parse_args()
    report = {"ok": True, "languages": {}, "errors": []}
    errors: list[str] = report["errors"]
    selected = [item.strip() for item in args.only.split(",") if item.strip()]
    for lang in selected:
        mod_id = EXPECTED_IDS[lang]
        details: dict = {}
        report["languages"][lang] = details
        mod_dir = HERE / "dist" / mod_id
        content = ET.parse(mod_dir / "content.xml").getroot()
        assert content.tag == "content" and content.get("id") == mod_id
        if content.get("version") != EXPECTED_CONTENT_VERSION:
            errors.append(f"{lang}: expected v1.2 content version {EXPECTED_CONTENT_VERSION}, got {content.get('version')}")
        details["localized_names"] = {n.get("language"): n.get("name") for n in content.findall("text")}
        manifest = json.loads((HERE / "reports" / f"lines_{lang}.json").read_text(encoding="utf-8"))
        manifest_present = {e["page"] for e in manifest if not e["skip_reason"]}
        manifest_live_lines = sum(not e["skip_reason"] for e in manifest)
        if len(manifest) != EXPECTED_MANIFEST_LINES or manifest_live_lines != EXPECTED_SYNTH_LINES:
            errors.append(f"{lang}: manifest coverage {len(manifest)}/{manifest_live_lines} != expected {EXPECTED_MANIFEST_LINES}/{EXPECTED_SYNTH_LINES}")
        expected_cache_paths = set()
        expected_dirs = Counter()
        v12_work = HERE / "prosody-lab" / "v12_work"
        guard_rows = json.loads((v12_work / "guard" / f"results_{lang}.json").read_text(encoding="utf-8"))
        guard_by_key = {r["key"]: r for r in guard_rows}
        if len(guard_by_key) != 2861:
            errors.append(f"{lang}: expected 2861 guard decisions, got {len(guard_by_key)}")
        source_by_ogg = {}
        short_pool_count = 0
        for e in manifest:
            if e["skip_reason"]:
                continue
            page, line = e["page"], e["line"]
            if page == "10002":
                dirs = ("normal", "comm")
            elif page == "10099":
                dirs = ("station_broadcast",)
            else:
                dirs = ("normal",)
            for context in dirs:
                path = f"voice/{page}/{context}/{line}.ogg"
                expected_cache_paths.add(path)
                expected_dirs[(page, context)] += 1
                key = page + "/" + line
                if key in guard_by_key:
                    source = v12_work / "selected" / lang / f"{page}_{line}.ogg"
                    short_pool_count += 1
                else:
                    source = HERE / "work" / lang / "ogg" / f"{page}_{line}.ogg"
                source_by_ogg[path] = source
        guarded_rows = [r for r in guard_rows if r["selection"] == "guarded_replaced"]
        question_rows = [r for r in guard_rows if r["selection"] != "guarded_replaced"]
        details["prosody_selection"] = {"short_tested": len(guard_rows), "guarded_replaced": len(guarded_rows), "question_original_fallbacks": len(question_rows),
                                        "long_kept_v1_1": EXPECTED_SYNTH_LINES - len(guard_rows)}
        cat_path = mod_dir / "ext_01.cat"
        dat_path = mod_dir / "ext_01.dat"
        entries = []
        for raw in cat_path.read_text(encoding="utf-8").splitlines():
            path, size, mtime, digest = raw.rsplit(" ", 3)
            entries.append((path, int(size), int(mtime), digest))
        details["archive_entries"] = len(entries)
        details["dat_bytes"] = dat_path.stat().st_size
        if sum(x[1] for x in entries) != details["dat_bytes"]:
            errors.append(f"{lang}: cat size sum != dat size")
        prefixes = Counter()
        md5_bad = []
        actual_ogg = set()
        fallback_count = 0
        with dat_path.open("rb") as dat:
            for path, size, _, digest in entries:
                data = dat.read(size)
                if hashlib.md5(data).hexdigest() != digest:
                    md5_bad.append(path)
                if path.endswith(".ogg"):
                    actual_ogg.add(path)
                    line = Path(path).stem
                    page = path.split("/")[1]
                    if path in FALLBACK_PATHS:
                        fallback_count += 1
                    else:
                        cache = source_by_ogg[path]
                        if not cache.is_file() or hashlib.md5(data).hexdigest() != md5_file(cache):
                            md5_bad.append(path + " != cache")
        expected_ogg = expected_cache_paths | FALLBACK_PATHS
        details["archive_ogg"] = len(actual_ogg)
        details["cache_backed_ogg"] = len(actual_ogg & expected_cache_paths)
        details["fallback_ogg"] = fallback_count
        details["coverage_by_page_context"] = {f"{p}/{c}": n for (p, c), n in sorted(expected_dirs.items())}
        details["md5_bad"] = md5_bad
        if actual_ogg != expected_ogg:
            errors.append(f"{lang}: archive ogg set differs: missing={len(expected_ogg-actual_ogg)} unexpected={len(actual_ogg-expected_ogg)}")
        if len(actual_ogg) != EXPECTED_ARCHIVE_OGG or fallback_count != len(FALLBACK_PATHS):
            errors.append(f"{lang}: ogg count {len(actual_ogg)}, fallback {fallback_count}/{len(FALLBACK_PATHS)}")
        if not any(path == "libraries/sound_library.xml" for path, _, _, _ in entries):
            errors.append(f"{lang}: sound_library.xml entry missing")
        if len(entries) != EXPECTED_ARCHIVE_OGG + 1:
            errors.append(f"{lang}: archive entries {len(entries)} != {EXPECTED_ARCHIVE_OGG+1}")
        if md5_bad:
            errors.append(f"{lang}: {len(md5_bad)} archive entries failed MD5/cache comparison")
        # Verify every redirected sample points into this v1.1 mod.
        lib_size = next(size for path, size, _, _ in entries if path == "libraries/sound_library.xml")
        import io
        with dat_path.open("rb") as dat:
            offset = sum(size for path, size, _, _ in entries[:next(i for i, e in enumerate(entries) if e[0] == "libraries/sound_library.xml")])
            dat.seek(offset)
            diff_bytes = dat.read(lib_size)
        diff = ET.fromstring(diff_bytes)
        redirects = {}
        for rep in diff.findall("replace"):
            sel = rep.get("sel", "")
            m = re.search(r"@id='([^']+)'", sel)
            sample = rep.find(".//sample").get("start")
            redirects[m.group(1)] = sample
        details["redirects"] = redirects
        bad_redirects = []
        for sid, sample in redirects.items():
            page = sid.split("_", 1)[0]
            if page not in manifest_present:
                bad_redirects.append((sid, sample))
                continue
            if page == "10002":
                leaf = "comm" if sid == "10002_comm_broadcast" else "normal"
            elif page == "10099":
                leaf = "station_broadcast"
            else:
                leaf = "normal"
            if sample != f"extensions\\{mod_id}\\voice\\{page}\\{leaf}":
                bad_redirects.append((sid, sample))
        details["redirect_count"] = len(redirects)
        if len(redirects) != 83 or bad_redirects:
            errors.append(f"{lang}: redirect validation failed count={len(redirects)} bad={bad_redirects[:5]}")
        # Zip contains exactly the ready-to-install folder and identical bytes.
        zip_path = HERE / "dist" / f"{mod_id}-{ZIP_VERSION}.zip"
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            expected_names = [f"{mod_id}/{n}" for n in ("content.xml", "ext_01.cat", "ext_01.dat")]
            details["zip_entries"] = names
            details["zip_bytes"] = zip_path.stat().st_size
            if sorted(names) != sorted(expected_names):
                errors.append(f"{lang}: unexpected zip members {names}")
            for name in expected_names:
                if name in names and zf.read(name) != (mod_dir / Path(name).name).read_bytes():
                    errors.append(f"{lang}: zip member differs {name}")
        # Synthesis QC rows.
        qc_path = HERE / "reports" / f"audio_qc_{lang}.tsv"
        rows = []
        with qc_path.open(encoding="utf-8") as qc:
            header = next(qc)
            for row in qc:
                page, line, duration, rms, peak, text = row.rstrip("\n").split("\t", 5)
                rows.append({"page": page, "line": line, "duration": float(duration), "rms": float(rms), "peak": float(peak), "text": text})
        details["unique_synthesized_lines"] = len(rows)
        details["qc"] = {
            "total_s": round(sum(r["duration"] for r in rows), 2),
            "min_s": min(r["duration"] for r in rows),
            "median_s": sorted(r["duration"] for r in rows)[len(rows)//2],
            "max_s": max(r["duration"] for r in rows),
            "min_rms": min(r["rms"] for r in rows),
            "min_peak": min(r["peak"] for r in rows),
        }
        details["shortest"] = sorted(rows, key=lambda r: r["duration"])[:5]
        details["longest"] = sorted(rows, key=lambda r: -r["duration"])[:3]
        if len(rows) != EXPECTED_SYNTH_LINES:
            errors.append(f"{lang}: expected {EXPECTED_SYNTH_LINES} QC lines, got {len(rows)}")
        if any(r["duration"] <= 0.1 or r["duration"] > 30 or r["rms"] <= 80 for r in rows):
            errors.append(f"{lang}: suspicious audio QC values")
        if args.probe:
            files = sorted(set(source_by_ogg.values()))
            bad_probe = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                for path, out in pool.map(probe, files):
                    values = out.splitlines()
                    if "vorbis" not in values or "44100" not in values or "1" not in values:
                        bad_probe.append((path.name, out))
            details["ffprobe_files"] = len(files)
            details["ffprobe_bad"] = bad_probe
            if len(files) != EXPECTED_SYNTH_LINES or bad_probe:
                errors.append(f"{lang}: ffprobe check failed ({len(bad_probe)} bad)")
    report["ok"] = not errors
    out = HERE / "reports" / "validation_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
