#!/usr/bin/env python3
"""Assemble/package the complete three-language v1.2 modules with final prosody choices."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
X4MODS = ROOT / "x4-mods"
sys.path.insert(0, str(X4MODS))
sys.path.insert(0, str(HERE))
import build_sumika_mod as builder  # noqa: E402
from v12_question_worker import common_short_keys, WORK as V12WORK  # noqa: E402

PKG = V12WORK / "package"
ZIP_VERSION = "v1.2"
MOD_VERSION = "120"


def main() -> int:
    builder.MOD_VERSION = MOD_VERSION
    builder.MOD_DATE = "2026-12-25"
    builder.ZIP_VERSION = ZIP_VERSION
    descs = {
        "zh": {"desc_en": "v1.2 complete AI voice pack: all 39 Betty/computer/PA/name/phrase pools; validated question-reference prosody with deterministic terminal pitch limiting.",
               "desc_zh": "v1.2 完整 AI 播报包：39 个电脑、广播、名称与词条池；采用问句参考语气与固定规则的尾音限幅。",
               "desc_ja": "v1.2 完全版 AI ボイスパック：39 個のコンピューター／放送／名称・語句プール。問いかけ参照の抑揚と決定論的語尾ピッチ補正。"},
        "en": {"desc_en": "v1.2 complete AI voice pack: all 39 Betty/computer/PA/name/phrase pools; validated question-reference prosody with deterministic terminal pitch limiting.",
               "desc_zh": "v1.2 完整 AI 播报包：39 个电脑、广播、名称与词条池；采用问句参考语气与固定规则的尾音限幅。",
               "desc_ja": "v1.2 完全版 AI ボイスパック：39 個のコンピューター／放送／名称・語句プール。問いかけ参照の抑揚と決定論的語尾ピッチ補正。"},
        "ja": {"desc_en": "v1.2 complete AI voice pack: all 39 Betty/computer/PA/name/phrase pools; validated question-reference prosody with deterministic terminal pitch limiting.",
               "desc_zh": "v1.2 完整 AI 播报包：39 个电脑、广播、名称与词条池；采用问句参考语气与固定规则的尾音限幅。",
               "desc_ja": "v1.2 完全版 AI ボイスパック：39 個のコンピューター／放送／名称・語句プール。問いかけ参照の抑揚と決定論的語尾ピッチ補正。"},
    }
    keys, maps = common_short_keys()
    short = set(keys)
    guard_summary = json.loads((V12WORK / "guard" / "summary.json").read_text(encoding="utf-8"))
    qc_summary = json.loads((V12WORK / "qc" / "qc_summary.json").read_text(encoding="utf-8"))
    (X4MODS / "reports").mkdir(exist_ok=True)
    # Preserve v1.1 evidence before replacing final reports.
    for old, backup in (("validation_report.json", "v1.1_validation_report.json"), ("build_summary.json", "v1.1_build_summary.json")):
        src = X4MODS / "reports" / old
        dst = X4MODS / "reports" / backup
        if src.is_file() and not dst.exists():
            shutil.copyfile(src, dst)
    for lang in ["ja", "zh", "en"]:
        src = X4MODS / "reports" / f"audio_qc_{lang}.tsv"
        dst = X4MODS / "reports" / f"v1.1_audio_qc_{lang}.tsv"
        if src.is_file() and not dst.exists():
            shutil.copyfile(src, dst)
    all_stats = {}
    started = time.time()
    for lang in ["ja", "zh", "en"]:
        phase = time.time()
        manifest = builder.build_manifest(lang, builder.GAME)
        speakable = [e for e in manifest if not e["skip_reason"]]
        skipped = [e for e in manifest if e["skip_reason"]]
        assert len(manifest) == 3531 and len(speakable) == 3519 and len(skipped) == 12
        s = guard_summary["languages"][lang]
        assert s["tested"] == len(short) == 2861 and s["guarded_replaced"] + s["kept_question_original"] == len(short)
        selected_dir = V12WORK / "selected" / lang
        rows = json.loads((V12WORK / "guard" / f"results_{lang}.json").read_text(encoding="utf-8"))
        assert len(rows) == 2861 and all((selected_dir / f"{r['key'].replace('/', '_')}.ogg").is_file() for r in rows)
        stage = PKG / lang / "stage" / builder.LANGUAGES[lang]["mod_id"]
        if stage.exists():
            shutil.rmtree(stage)
        (stage / "libraries").mkdir(parents=True)
        for entry in speakable:
            key = entry["page"] + "/" + entry["line"]
            if key in short:
                source = selected_dir / f"{entry['page']}_{entry['line']}.ogg"
            else:
                source = X4MODS / "work" / lang / "ogg" / f"{entry['page']}_{entry['line']}.ogg"
            if not source.is_file() or source.stat().st_size < 1000:
                raise RuntimeError(f"missing final source {lang}/{key}: {source}")
            if entry["page"] == "10002":
                dests = [stage / "voice" / "10002" / "normal" / f"{entry['line']}.ogg", stage / "voice" / "10002" / "comm" / f"{entry['line']}.ogg"]
            elif entry["page"] == "10099":
                dests = [stage / "voice" / "10099" / "station_broadcast" / f"{entry['line']}.ogg"]
            else:
                dests = [stage / "voice" / entry["page"] / "normal" / f"{entry['line']}.ogg"]
            for dest in dests:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
        fallback_count = 0
        for entry in skipped:
            contexts = ("normal", "comm") if entry["page"] == "10002" else ("normal",)
            for context in contexts:
                dest = stage / "voice" / entry["page"] / context / f"{entry['line']}.ogg"
                if dest.exists():
                    continue
                data = builder.original_voice_bytes(builder.GAME, entry["page"], context, entry["line"])
                if data is not None:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    fallback_count += 1
        cfg = dict(builder.LANGUAGES[lang])
        cfg.update(descs[lang])
        content = builder.make_content(lang, cfg)
        ET.fromstring(content)
        (stage / "content.xml").write_text(content, encoding="utf-8")
        (stage / "libraries" / "sound_library.xml").write_text(builder.sound_library_diff(builder.GAME, cfg["mod_id"]), encoding="utf-8")
        oggs = list(stage.rglob("*.ogg"))
        assert len(oggs) == 4039, (lang, len(oggs))
        assert fallback_count == 16, (lang, fallback_count)
        packed = PKG / lang / "packed" / "ext_01"
        packed.parent.mkdir(parents=True, exist_ok=True)
        for suffix in (".cat", ".dat"):
            Path(str(packed) + suffix).unlink(missing_ok=True)
        subprocess.run([sys.executable, str(builder.UPSTREAM_TOOLS / "x4cat.py"), "pack", "--src", str(stage), "--out", str(packed), "--exclude", "content.xml"],
                       check=True, creationflags=builder.NO_WINDOW_FLAGS)
        mod_dir = builder.DIST / cfg["mod_id"]
        if mod_dir.exists():
            shutil.rmtree(mod_dir)
        mod_dir.mkdir(parents=True)
        for src, dst in ((stage / "content.xml", mod_dir / "content.xml"), (Path(str(packed) + ".cat"), mod_dir / "ext_01.cat"), (Path(str(packed) + ".dat"), mod_dir / "ext_01.dat")):
            shutil.copyfile(src, dst)
        zip_path = builder.DIST / f"{cfg['mod_id']}-{ZIP_VERSION}.zip"
        zip_path.unlink(missing_ok=True)
        builder.zip_distribution(mod_dir, zip_path)
        # QC rows come from actual selected files; archive md5 checked independently by validate_mods.
        qc = qc_summary[lang]
        shutil.copyfile(V12WORK / "qc" / f"audio_qc_{lang}.tsv", X4MODS / "reports" / f"audio_qc_{lang}.tsv")
        stats = {"language": lang, "version": ZIP_VERSION, "manifest": len(manifest), "speakable": len(speakable), "skipped": len(skipped),
                 "short_question_tested": s["tested"], "short_guarded_replaced": s["guarded_replaced"], "short_question_original": s["kept_question_original"],
                 "short_triggered": s["triggered"], "partial_fallback": s["fallback_partial_improvement"], "rejected_fallback": s["fallback_rejected"],
                 "ogg_drift_fallback": s["fallback_ogg_target_drift"], "not_triggered": s["not_triggered"], "original_reference_unavailable": s["original_reference_unavailable"],
                 "long_kept_v1_1": len(speakable) - len(short),
                 "accepted_before_mean_st": s["accepted_before_mean_st"], "accepted_after_mean_st": s["accepted_after_mean_st"], "accepted_mean_reduction_st": s["accepted_mean_reduction_st"],
                 "accepted_mean_depth_st": s["accepted_mean_depth_st"], "accepted_max_depth_st": s["accepted_max_depth_st"],
                 "dist": {"mod_dir": str(mod_dir), "zip": str(zip_path), "zip_bytes": zip_path.stat().st_size, "audio_files": len(oggs), "source_lines": len(speakable), "fallback_files": fallback_count,
                          "qc": qc}}
        all_stats[lang] = stats
        print(f"[{lang}] BUILT v1.2 {zip_path.name} ({zip_path.stat().st_size/1048576:.2f} MiB) audio={len(oggs)} guarded_short={s['guarded_replaced']} in {time.time()-phase:.1f}s", flush=True)
    all_stats["elapsed_s"] = round(time.time() - started, 1)
    payload = {"version": ZIP_VERSION, "content_version": MOD_VERSION, "status": "built", "language_order": ["ja", "zh", "en"], "languages": all_stats}
    (X4MODS / "reports" / "build_summary.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (X4MODS / "reports" / "v1.2_build_summary.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
