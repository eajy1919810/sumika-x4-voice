#!/usr/bin/env python3
"""Build three X4: Foundations voice mods in the voice of Kagami Sumika.

Borrows the sound_library redirect method, archive reader, and X4 packaging
format from tridkx/x4-voice-mod (cloned under ../references/x4-voice-mod).
Speech is generated locally by the already-running GPT-SoVITS v2Pro HTTP API.
"""
from __future__ import annotations

import argparse
import array
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UPSTREAM_TOOLS = ROOT / "references" / "x4-voice-mod" / "tools"
sys.path.insert(0, str(UPSTREAM_TOOLS))
from x4cat import load_all, read_file  # noqa: E402

GAME = Path(r"D:\steam\steamapps\common\X4 Foundations")
FFMPEG = ROOT / "GPT-SoVITS-v2pro-20250604-nvidia50" / "runtime" / "ffmpeg.exe"
FFPROBE = ROOT / "GPT-SoVITS-v2pro-20250604-nvidia50" / "runtime" / "ffprobe.exe"
API = "http://127.0.0.1:9880/tts"
DEFAULTS = ROOT / "config" / "sumika_defaults.json"
WORK = HERE / "work"
DIST = HERE / "dist"
REPORTS = HERE / "reports"
MOD_VERSION = "110"
MOD_DATE = "2026-12-25"
ZIP_VERSION = "v1.1"
# v1.1 expansion: computer voices, public-address pools and all AI phrase/name
# formant pools. Human story dialogue/cutscene/lore/tutorial pages are absent.
PAGE_ORDER = (
    # P1 names: ship's computer name announcements, first for the user.
    "20005", "20101", "20102",
    # P2 other computer voices / immediate input feedback.
    "10003", "10098", "20234",
    # P3 places / objects.
    "20001", "20002", "20006", "20007", "20103", "20109", "20111", "20113",
    # P4 wares / factions / ranks / research and related phrase pools.
    "20201", "20202", "20203", "20204", "20205", "20206", "20208", "20209",
    "20212", "20213", "20214", "20215", "20216", "20217", "20218", "20219",
    "20220", "20221", "20223",
    # P5 letters and numbers.
    "20401", "20402", "20403", "20404",
    # P0 v1.0 pages remain cached and are merged/repacked in the final build.
    "10002", "10099",
)
# The builder normally runs detached/headless. Without CREATE_NO_WINDOW, every
# ffmpeg invocation may create a fresh console window and steal foreground
# focus on Windows. Keep every child completely windowless.
NO_WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

LANGUAGES = {
    "zh": {
        "t_lang": "l086", "text_lang": "zh", "mod_id": "x4_sumika_zh",
        "name_en": "Sumika Voice Pack - Chinese (GPT-SoVITS)",
        "name_zh": "鉴纯夏语音包 · 中文（GPT-SoVITS）",
        "name_ja": "鑑純夏ボイスパック・中国語（GPT-SoVITS）",
        "desc_en": "Replaces the Betty ship-computer and station PA voices with locally synthesized Chinese speech in Kagami Sumika's voice.",
        "desc_zh": "使用本机 GPT-SoVITS v2Pro 合成鉴纯夏音色的中文飞船电脑与空间站公共广播。",
        "desc_ja": "ローカルの GPT-SoVITS v2Pro で合成した鑑純夏の声で、船載コンピューターとステーション放送を中国語に置き換えます。",
    },
    "en": {
        "t_lang": "l044", "text_lang": "en", "mod_id": "x4_sumika_en",
        "name_en": "Sumika Voice Pack - English (GPT-SoVITS)",
        "name_zh": "鉴纯夏语音包 · 英文（GPT-SoVITS）",
        "name_ja": "鑑純夏ボイスパック・英語（GPT-SoVITS）",
        "desc_en": "Replaces the Betty ship-computer and station PA voices with locally synthesized English speech in Kagami Sumika's voice.",
        "desc_zh": "使用本机 GPT-SoVITS v2Pro 合成鉴纯夏音色的英文飞船电脑与空间站公共广播。",
        "desc_ja": "ローカルの GPT-SoVITS v2Pro で合成した鑑純夏の声で、船載コンピューターとステーション放送を英語に置き換えます。",
    },
    "ja": {
        "t_lang": "l081", "text_lang": "ja", "mod_id": "x4_sumika_ja",
        "name_en": "Sumika Voice Pack - Japanese (GPT-SoVITS)",
        "name_zh": "鉴纯夏语音包 · 日文（GPT-SoVITS）",
        "name_ja": "鑑純夏ボイスパック・日本語（GPT-SoVITS）",
        "desc_en": "Replaces the Betty ship-computer and station PA voices with locally synthesized Japanese speech in Kagami Sumika's voice.",
        "desc_zh": "使用本机 GPT-SoVITS v2Pro 合成鉴纯夏音色的日文飞船电脑与空间站公共广播。",
        "desc_ja": "ローカルの GPT-SoVITS v2Pro で合成した鑑純夏の声で、船載コンピューターとステーション放送を日本語に置き換えます。",
    },
}

# These are the same 26 reviewed Chinese text corrections used by tridkx's
# x4-voice-mod for the Chinese announcement pack.
ZH_FIX = {
    ("10002", "20"): "收到呼叫请求",
    ("10002", "272"): "等级提升。",
    ("10002", "273"): "等级下降。",
    ("10002", "279"): "收到汇款",
    ("10002", "414"): "彻底失败。",
    ("10002", "140"): "需要进一步削弱目标护盾。",
    ("10002", "142"): "无法登陆。",
    ("10002", "205"): "数据库中无此条目。",
    ("10002", "257"): "你的声望不足。",
    ("10002", "516"): "检测到异常物体。",
    ("10002", "707"): "这个演示将在倒计时 1 分钟后超时",
    ("10002", "1512"): "有多种伪装可用。",
    ("10002", "30224528"): "签名伪装正在失效。",
    ("10002", "30224630"): "安保条件不符。",
    ("10002", "30224652"): "全力运算中……",
    ("10002", "30224664"): "受影响的开关：",
    ("10002", "30224707"): "正在与黑泽神建立长距离上行链路。",
    ("10002", "30284004"): "反馈已转达。",
    ("10002", "30284012"): "事件回放。",
    ("10099", "1020"): "请不要在空间站的监控摄像头前摆pose，这会让安监人员漏掉某些犯罪行为。",
    ("10099", "3049"): "由于航线上出现Xenon活动，本次航班已取消。请所有乘客与接待处联系。",
    ("10099", "1005"): "如果你带了动物上船，请确保拴牢它们。任何未被拴住的东西都会被当场汽化。",
    ("10099", "1006"): "本工厂有乞丐正在乞讨，请勿支持这些职业乞丐。如果您有多余的钱，请捐给正规的慈善机构。",
    ("10099", "1010"): "我们接到报告说这个星区爆发了Argon流感，请全体游客到医疗处报到以便接种疫苗。",
    ("10099", "1014"): "EGOSOFT感谢您购买本产品。",
    ("10099", "1016"): "请记得把废弃的能量块回收处理。",
}

# Keep the upstream pack's exact 504-line Betty coverage (it omits variable-unit,
# static-noise, and empty placeholder clips).  The station pack covers all 73.
CORE_SKIP = {
    "10": "non-voice static noise",
    "1006": "variable percent unit, not directly voiced",
    "30229202": "empty cross-reference placeholder",
    "30229203": "empty cross-reference placeholder",
}

# Make symbols/numbers that the game's VA notes say should be pronounced
# explicitly friendlier to the GPT-SoVITS text frontend.
TTS_OVERRIDES = {
    ("en", "10002", "1001"): "Jump device charging at ten percent... twenty... thirty... forty... fifty percent... sixty... seventy... eighty... ninety... Jumping...",
    ("en", "10002", "30224415"): "Welcome, Pilot number three.",
    ("en", "10002", "30224635"): "Requesting Segment number thirty-four main function.",
    ("en", "10002", "30224543"): "Fifty percent.",
    ("en", "10002", "30224714"): "Farewell, Pilot number three.",
    ("en", "10002", "30224721"): "Logging off, Pilot number three.",
    ("en", "10002", "30224724"): "Awaiting Pilot number three.",
    ("en", "10099", "3004"): "Repeat.",
    ("zh", "10002", "30224415"): "欢迎，飞行员三号。",
    ("zh", "10002", "30224543"): "百分之五十。",
    ("zh", "10002", "30224714"): "再会了，飞行员三号。",
    ("zh", "10002", "30224721"): "飞行员三号注销。",
    ("zh", "10002", "30224724"): "正在等候飞行员三号。",
    ("zh", "10099", "3004"): "重复。",
    ("zh", "10099", "3014"): "受损飞船正在入港。",
    ("ja", "10002", "30224415"): "ようこそ、操縦士ナンバー3。",
    ("ja", "10002", "30224635"): "セグメントナンバー34の主要機能を要求中。",
    ("ja", "10002", "30224543"): "50パーセント。",
    ("ja", "10002", "30224714"): "さようなら、操縦士ナンバー3。",
}

# -------- v1.1 name/phrase pool pronunciation rules --------
# Symbol voice clips explicitly documented as "speak as number/dash".
TTS_OVERRIDES.update({
    ("en", "20005", "8003"): "Number", ("en", "20005", "8004"): "Dash",
    ("zh", "20005", "8003"): "编号", ("zh", "20005", "8004"): "横杠",
    ("ja", "20005", "8003"): "ナンバー", ("ja", "20005", "8004"): "ダッシュ",
    # (Deliberately Blank) / "?? (speak as Unknown)".
    ("en", "20212", "303"): "Unknown.", ("zh", "20212", "303"): "未知。", ("ja", "20212", "303"): "不明。",
    # Decimal-point clip and number-combining clips: spell out the spoken unit.
    ("en", "20404", "1001"): "Zero", ("en", "20404", "1002"): "Hundred", ("en", "20404", "1003"): "Thousand",
    ("en", "20404", "1004"): "Point", ("en", "20404", "1005"): "And",
    ("zh", "20404", "1001"): "零", ("zh", "20404", "1002"): "百", ("zh", "20404", "1003"): "千",
    ("zh", "20404", "1004"): "点", ("zh", "20404", "1005"): "和",
    ("ja", "20404", "1001"): "ゼロ", ("ja", "20404", "1002"): "ひゃく", ("ja", "20404", "1003"): "せん",
    ("ja", "20404", "1004"): "てん", ("ja", "20404", "1005"): "と",
})
# Roman numeral clips are annotated "speak as 1/2/.../25", not as letters.
for _roman in range(1, 26):
    for _lang in ("zh", "en", "ja"):
        TTS_OVERRIDES[(_lang, "20402", str(_roman))] = str(_roman)
# Ship names whose VA notes give a special pronunciation.
_ship_special = {
    "en": {
        "70302": "P E", "70402": "S E", "72101": "M Zero",
        "75201": "Bee-dah", "75301": "Dace", "75401": "Fade", "75501": "See-fah",
        "75601": "Deaf", "75701": "Edda", "75801": "Feed", "75901": "Said", "76001": "Cade",
        "76101": "Ko-dah", "76201": "Feeba", "123301": "Sigh-en Two", "123401": "Sigh-en Three",
    },
    "zh": {
        "70302": "P E", "70402": "S E", "72101": "M零",
        "75201": "比达", "75301": "戴斯", "75401": "菲德", "75501": "西法",
        "75601": "德夫", "75701": "埃达", "75801": "菲德", "75901": "塞德", "76001": "凯德",
        "76101": "科达", "76201": "菲巴", "123301": "赛恩二号", "123401": "赛恩三号",
    },
    "ja": {
        "70302": "ピー イー", "70402": "エス イー", "72101": "エムゼロ",
        "75201": "ビーダ", "75301": "デイス", "75401": "フェイド", "75501": "シーファ",
        "75601": "デフ", "75701": "エダ", "75801": "フィード", "75901": "セド", "76001": "ケイド",
        "76101": "コーダ", "76201": "フィーバ", "123301": "サイイェン ツー", "123401": "サイイェン スリー",
    },
}
for _lang, _mapping in _ship_special.items():
    for _line, _spoken in _mapping.items():
        TTS_OVERRIDES[(_lang, "20101", _line)] = _spoken


def strip_parens(text: str) -> str:
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"\([^()]*\)", "", text)
    return text


def normalize_space(text: str) -> str:
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\.{4,}", "...", text)
    return text.strip()


class LanguageTexts:
    def __init__(self, game: Path, t_lang: str):
        base9 = load_all(game, ["09"])
        entry = next(e for p, e in base9.items() if p.lower() == f"t/0001-{t_lang}.xml")
        root = ET.fromstring(read_file(game, entry))
        self.texts: dict[str, dict[str, str]] = {}
        for page in root.iter("page"):
            pid = page.get("id")
            if pid is not None:
                self.texts[pid] = {
                    t.get("id"): "".join(t.itertext()).strip()
                    for t in page.findall(".//t") if t.get("id") is not None
                }

    def _clean(self, raw: str, depth: int) -> str:
        text = strip_parens(raw)
        if depth < 4:
            text = re.sub(
                r"\{(\d+),([A-Za-z0-9_]+)\}",
                lambda m: self._clean(self.texts.get(m.group(1), {}).get(m.group(2), ""), depth + 1),
                text,
            )
        else:
            text = re.sub(r"\{\d+,[A-Za-z0-9_]+\}", "", text)
        return normalize_space(text)

    def clean(self, page: str, line: str) -> str:
        return self._clean(self.texts.get(page, {}).get(line, ""), 0)


def official_inventory(game: Path) -> dict[str, dict[str, set[str]]]:
    base3 = load_all(game, ["03"])
    out: dict[str, dict[str, set[str]]] = {}
    for path in base3:
        m = re.match(r"^voice-l044/(\d+)/([^/]+)/([^/]+)\.ogg$", path, re.I)
        if m and m.group(1) in PAGE_ORDER:
            out.setdefault(m.group(1), {}).setdefault(m.group(2), set()).add(m.group(3))
    return out


def prepare_pool_text(lang: str, page: str, line: str, raw: str, texts: LanguageTexts) -> tuple[str, str]:
    """Clean a developer-annotated phrase-pool entry and return (cleaned, tts)."""
    work = raw or ""
    # Object Variations 2101-4001 wrap the actual spoken word in literal
    # parentheses, escaped as \\(Solid\\) in EN/JA and （固体） in ZH. Keep the
    # word and discard only the decorative parentheses.
    if page == "20111":
        work = re.sub(r"\\+([()])", " ", work).replace("（", " ").replace("）", " ")
    else:
        work = re.sub(r"\\+([()])", r"\1", work)
        work = re.sub(r"\\+'", "'", work)
        work = work.replace("（", "(").replace("）", ")")
    # Relationship/feedback strings contain literal formatting control tokens.
    work = re.sub(r"\\033#[^#]*#", "", work)
    work = work.replace("\\033X", "")
    cleaned = texts._clean(work, 0).replace("\\", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # zh l086 Location Name Pool is formatted as "English｜Chinese" / "English | Chinese".
    if lang == "zh" and page == "20005":
        cleaned = re.split(r"[｜|]", cleaned)[-1].strip()
    final = cleaned
    if lang == "zh" and (page, line) in ZH_FIX:
        final = ZH_FIX[(page, line)]
    if (lang, page, line) in TTS_OVERRIDES:
        final = TTS_OVERRIDES[(lang, page, line)]
    # A leading period/comma/hyphen is display/pause bookkeeping in fragments.
    if (lang, page, line) not in TTS_OVERRIDES:
        final = re.sub(r"^[\s.。]+", "", final).strip()
        final = re.sub(r"^[,，、-]\s*", "", final).strip()
    return cleaned, final.strip()


def build_manifest(lang: str, game: Path) -> list[dict]:
    cfg = LANGUAGES[lang]
    inventory = official_inventory(game)
    texts = LanguageTexts(game, cfg["t_lang"])
    manifest: list[dict] = []
    for page in PAGE_ORDER:
        ctx = "station_broadcast" if page == "10099" else "normal"
        if page == "10002":
            ids = set().union(*inventory[page].values())
        else:
            ids = inventory[page][ctx]
        ordered = sorted(ids, key=lambda x: int(x) if x.isdigit() else 10**18)
        for line in ordered:
            raw = texts.texts.get(page, {}).get(line, "")
            skip_reason = None
            if page == "10002":
                cleaned = texts.clean(page, line)
                final = cleaned
                if lang == "zh" and (page, line) in ZH_FIX:
                    final = ZH_FIX[(page, line)]
                if (lang, page, line) in TTS_OVERRIDES:
                    final = TTS_OVERRIDES[(lang, page, line)]
                if line in CORE_SKIP:
                    skip_reason = CORE_SKIP[line]
                elif not raw.strip():
                    skip_reason = "no localized text string for this voice clip"
                elif not cleaned:
                    skip_reason = "empty after removing developer annotations"
                final = re.sub(r"^[\s.。]+", "", final).strip()
                final = re.sub(r"^[,，、]\s*", "", final).strip()
            else:
                cleaned, final = prepare_pool_text(lang, page, line, raw, texts)
                if not raw.strip():
                    skip_reason = "no localized text string for this voice clip"
                elif not final or not re.search(r"[A-Za-z0-9\u3040-\u30ff\u4e00-\u9fff]", final):
                    skip_reason = "empty/non-spoken after removing developer annotations"
            manifest.append({
                "language": lang, "page": page, "context": ctx, "line": line,
                "raw_text": raw, "cleaned_text": cleaned, "tts_text": final,
                "rewritten_zh": lang == "zh" and (page, line) in ZH_FIX,
                "tts_override": (lang, page, line) in TTS_OVERRIDES,
                "skip_reason": skip_reason,
            })
    return manifest


def synth_one(entry: dict, defaults: dict, endpoint: str, timeout: int, retries: int) -> bytes:
    payload = dict(defaults.get("params") or {})
    payload.update({
        "text": entry["tts_text"],
        "text_lang": LANGUAGES[entry["language"]]["text_lang"],
        "ref_audio_path": str((ROOT / defaults["ref_audio_path"]).resolve()).replace("\\", "/"),
        "prompt_text": defaults["prompt_text"],
        "prompt_lang": defaults["prompt_lang"],
        "text_split_method": "cut0" if entry["page"] == "10002" else "cut5",
        "media_type": "wav",
        "streaming_mode": False,
    })
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(endpoint, data=data, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                body = resp.read()
            if not body.startswith(b"RIFF") or len(body) < 1000:
                raise RuntimeError(f"API did not return WAV: {body[:300]!r}")
            with wave.open(io.BytesIO(body), "rb") as w:
                if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getnframes() <= 0:
                    raise RuntimeError("unexpected WAV format")
            return body
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            last = RuntimeError(f"HTTP {exc.code}: {detail[:500]}")
            if exc.code not in {429, 500, 502, 503, 504}:
                break
        except Exception as exc:
            last = exc
        if attempt < retries:
            time.sleep(min(2 ** attempt, 8))
    raise RuntimeError(str(last))


def valid_raw_wav(path: Path) -> bool:
    try:
        if path.stat().st_size < 1000:
            return False
        with wave.open(str(path), "rb") as w:
            return w.getnchannels() == 1 and w.getsampwidth() == 2 and w.getnframes() > 0
    except Exception:
        return False


def trim_and_measure(wav_bytes: bytes, head: float = 0.03, tail: float = 0.06, threshold_db: float = -45.0) -> tuple[bytes, dict]:
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        params = w.getparams()
        pcm = w.readframes(w.getnframes())
    samples = array.array("h")
    samples.frombytes(pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    threshold = int(32768 * 10 ** (threshold_db / 20.0))
    first = next((i for i, value in enumerate(samples) if abs(value) > threshold), None)
    last = next((i for i in range(len(samples) - 1, -1, -1) if abs(samples[i]) > threshold), None)
    stats = {"untrimmed_s": round(len(samples) / params.framerate, 3)}
    if first is None or last is None:
        raise RuntimeError("synthesized audio is silent")
    head_n = int(head * params.framerate)
    tail_n = int(tail * params.framerate)
    start = max(0, first - head_n)
    end = min(len(samples), last + 1 + tail_n)
    if end - start >= int(0.10 * params.framerate) and end - start < len(samples) - 2:
        samples = samples[start:end]
    if sys.byteorder != "little":
        samples.byteswap()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        w.writeframes(samples.tobytes())
    raw = samples.tobytes()
    peak = max(abs(v) for v in samples)
    stats.update({"duration_s": round(len(samples) / params.framerate, 3), "peak": peak,
                  "rms": round((sum(v * v for v in samples) / max(1, len(samples))) ** 0.5, 1)})
    return out.getvalue(), stats


def encode_ogg(wav_bytes: bytes, output: Path, ffmpeg: Path) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(f".{output.stem}.{os.getpid()}.tmp.ogg")
    proc = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y", "-i", "pipe:0",
         "-vn", "-ac", "1", "-ar", "44100", "-c:a", "libvorbis", "-q:a", "3",
         "-map_metadata", "-1", "-fflags", "+bitexact", "-f", "ogg", str(tmp)],
        input=wav_bytes, capture_output=True, timeout=90,
        creationflags=NO_WINDOW_FLAGS,
    )
    if proc.returncode != 0 or not tmp.is_file() or tmp.stat().st_size < 1000:
        raise RuntimeError(f"ffmpeg encode failed: {proc.stderr.decode('utf-8', 'replace')[:400]}")
    os.replace(tmp, output)
    return {"bytes": output.stat().st_size}


def sound_library_diff(game: Path, mod_id: str) -> str:
    index = load_all(game, ["08"])
    entry = next((value for key, value in index.items() if key.lower() == "libraries/sound_library.xml"), None)
    if entry is None:
        raise RuntimeError("base libraries/sound_library.xml not found")
    source = read_file(game, entry).decode("utf-8", errors="replace")
    parts = ['<?xml version="1.0" encoding="utf-8"?>', "<diff>"]
    wanted = set(PAGE_ORDER)
    found_ids = set()
    for match in re.finditer(r'<sound id="([^"]+)"[^>]*>.*?</sound>', source, re.S):
        sound_id = match.group(1)
        page = sound_id.split("_", 1)[0]
        if page not in wanted:
            continue
        found_ids.add(sound_id)
        if page == "10002":
            leaf = "comm" if sound_id == "10002_comm_broadcast" else "normal"
        elif page == "10099":
            leaf = "station_broadcast"
        else:
            # All phrase/name pools, plus Major Domo (6 ids) and Torus
            # Computer, share one synthesized file per unique line.
            leaf = "normal"
        sample = f"extensions\\{mod_id}\\voice\\{page}\\{leaf}"
        block = re.sub(r'(<sample[^>]*start=")[^"]*(")', lambda m: m.group(1) + sample + m.group(2), match.group(0), count=1)
        parts.append(f"  <replace sel=\"/soundlibrary/sound[@id='{sound_id}']\">")
        parts.append("    " + block.replace("\n", "\n    ").strip())
        parts.append("  </replace>")
    # 10002 (3) + 10099 (2) + 10003 (6) + 10098 (2) + 35 ordinary pools (2 each).
    if len(found_ids) != 83:
        raise RuntimeError(f"expected 83 target sound ids in base sound_library.xml, got {len(found_ids)}")
    parts.append("</diff>")
    result = "\n".join(parts) + "\n"
    ET.fromstring(result)
    return result


def make_content(lang: str, cfg: dict) -> str:
    root = ET.Element("content", {
        "id": cfg["mod_id"], "name": cfg["name_en"], "version": MOD_VERSION, "date": MOD_DATE,
        "save": "0", "description": cfg["desc_en"],
    })
    ET.SubElement(root, "text", {"language": "44", "name": cfg["name_en"], "description": cfg["desc_en"]})
    ET.SubElement(root, "text", {"language": "86", "name": cfg["name_zh"], "description": cfg["desc_zh"]})
    ET.SubElement(root, "text", {"language": "81", "name": cfg["name_ja"], "description": cfg["desc_ja"]})
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def zip_distribution(mod_dir: Path, zip_path: Path) -> None:
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(mod_dir.rglob("*")):
            if path.is_file():
                arc = path.relative_to(mod_dir.parent).as_posix()
                zf.write(path, arc)


def original_voice_bytes(game: Path, page: str, context: str, line: str) -> bytes | None:
    """Original official English clip, used only for non-spoken placeholder IDs."""
    index = load_all(game, ["03"])
    key = f"voice-l044/{page}/{context}/{line}.ogg"
    entry = index.get(key) or index.get(key.lower())
    if entry is None:
        # Path keys are case-insensitive in X4; tolerate spelling-case differences.
        entry = next((e for p, e in index.items() if p.lower() == key.lower()), None)
    return read_file(game, entry) if entry is not None else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="ja,zh,en", help="comma separated; fixed language order ja,zh,en")
    parser.add_argument("--pages", default="", help="debug/shard: comma separated page ids; empty means all v1.1 pages")
    parser.add_argument("--limit", type=int, default=0, help="debug: synthesize only first N speakable lines per language")
    parser.add_argument("--no-package", action="store_true", help="prepare audio/cache only, skip ext_01/cat/dat/zip")
    parser.add_argument("--game", type=Path, default=GAME)
    parser.add_argument("--api", default=API)
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--retries", type=int, default=3)
    args = parser.parse_args()
    languages = [x.strip() for x in args.only.split(",") if x.strip()]
    for lang in languages:
        if lang not in LANGUAGES:
            raise SystemExit(f"unknown language: {lang}")
    if not FFMPEG.is_file():
        raise SystemExit(f"ffmpeg missing: {FFMPEG}")
    defaults = json.loads(DEFAULTS.read_text(encoding="utf-8"))
    for d in (WORK, DIST, REPORTS):
        d.mkdir(exist_ok=True)
    all_stats = {}
    started = time.time()
    for lang in languages:
        cfg = LANGUAGES[lang]
        print(f"\n========== {lang} / {cfg['mod_id']} ==========", flush=True)
        manifest = build_manifest(lang, args.game)
        if args.pages.strip():
            wanted_pages = {item.strip() for item in args.pages.split(",") if item.strip()}
            manifest = [entry for entry in manifest if entry["page"] in wanted_pages]
        speakable = [e for e in manifest if not e["skip_reason"]]
        skipped = [e for e in manifest if e["skip_reason"]]
        if args.limit:
            speakable = speakable[:args.limit]
        print(f"manifest: total={len(manifest)} speakable={sum(not e['skip_reason'] for e in manifest)} skipped={len(skipped)}", flush=True)
        print("skipped: " + ", ".join(f"{e['page']}/{e['line']} ({e['skip_reason']})" for e in skipped), flush=True)
        (REPORTS / f"lines_{lang}.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        raw_root = WORK / lang / "raw"
        ogg_root = WORK / lang / "ogg"
        tmp_dir = WORK / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        failures = []
        new_count = resumed = 0
        duration_rows = []
        phase_started = time.time()
        for index, entry in enumerate(speakable, 1):
            raw_path = raw_root / entry["page"] / f"{entry['line']}.wav"
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            if valid_raw_wav(raw_path):
                resumed += 1
                raw_bytes = raw_path.read_bytes()
            else:
                try:
                    raw_bytes = synth_one(entry, defaults, args.api, args.timeout, args.retries)
                    tmp = raw_path.with_suffix(".wav.part")
                    tmp.write_bytes(raw_bytes)
                    os.replace(tmp, raw_path)
                    new_count += 1
                except Exception as exc:
                    failures.append({"page": entry["page"], "line": entry["line"], "text": entry["tts_text"], "error": str(exc)})
                    print(f"[FAIL-SYNTH] {entry['page']}/{entry['line']}: {exc}", flush=True)
                    continue
            try:
                trimmed, qc = trim_and_measure(raw_bytes)
                duration_rows.append((entry["page"], entry["line"], qc["duration_s"], qc["rms"], qc["peak"], entry["tts_text"]))
                ogg_path = ogg_root / f"{entry['page']}_{entry['line']}.ogg"
                if not ogg_path.is_file() or ogg_path.stat().st_size < 1000:
                    encode_ogg(trimmed, ogg_path, FFMPEG)
            except Exception as exc:
                failures.append({"page": entry["page"], "line": entry["line"], "text": entry["tts_text"], "error": str(exc)})
                print(f"[FAIL-AUDIO] {entry['page']}/{entry['line']}: {exc}", flush=True)
            if index % 10 == 0 or index == len(speakable):
                elapsed = time.time() - phase_started
                rate = (index / elapsed) if elapsed else 0
                eta = (len(speakable) - index) / rate if rate else 0
                print(f"[{lang}] {index}/{len(speakable)} new={new_count} resumed={resumed} failures={len(failures)} rate={rate:.2f} lines/s elapsed={elapsed:.0f}s eta={eta:.0f}s", flush=True)
        stats = {"language": lang, "version": ZIP_VERSION, "manifest": len(manifest), "speakable": len(speakable), "skipped": len(skipped),
                 "new_synthesis": new_count, "resumed": resumed, "failures": failures}
        all_stats[lang] = stats
        if failures:
            print(f"[{lang}] aborting packaging because {len(failures)} lines failed", flush=True)
            (REPORTS / f"failures_{lang}.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8")
            continue
        (REPORTS / f"failures_{lang}.json").write_text("[]\n", encoding="utf-8")
        with (REPORTS / f"audio_qc_{lang}.tsv").open("w", encoding="utf-8", newline="") as qc_file:
            qc_file.write("page\tline\tduration_s\trms\tpeak\ttext\n")
            for page, line, duration, rms, peak, text in duration_rows:
                qc_file.write(f"{page}\t{line}\t{duration}\t{rms}\t{peak}\t{text.replace(chr(9), ' ')}\n")
        if not duration_rows:
            continue
        if args.no_package:
            stats["qc"] = {"lines": len(duration_rows), "min_s": min(r[2] for r in duration_rows), "max_s": max(r[2] for r in duration_rows), "total_s": round(sum(r[2] for r in duration_rows), 1)}
            print(f"[{lang}] no-package mode: {stats['qc']}", flush=True)
            continue

        # Stage the extension. 10002 keeps its two on-disk directories; every
        # v1.1 phrase/name pool uses one synthesized file per unique line.
        stage = WORK / lang / "stage" / cfg["mod_id"]
        if stage.exists():
            shutil.rmtree(stage)
        (stage / "libraries").mkdir(parents=True)
        for entry in speakable:
            source = ogg_root / f"{entry['page']}_{entry['line']}.ogg"
            if entry["page"] == "10002":
                dests = [stage / "voice" / "10002" / "normal" / f"{entry['line']}.ogg",
                         stage / "voice" / "10002" / "comm" / f"{entry['line']}.ogg"]
            elif entry["page"] == "10099":
                dests = [stage / "voice" / "10099" / "station_broadcast" / f"{entry['line']}.ogg"]
            else:
                dests = [stage / "voice" / entry["page"] / "normal" / f"{entry['line']}.ogg"]
            for dest in dests:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
        # Non-spoken placeholders are copied byte-for-byte from the official
        # archive so redirected directories have no silent holes.
        fallback_count = 0
        for entry in skipped:
            contexts = ("normal", "comm") if entry["page"] == "10002" else ("normal",)
            for context in contexts:
                dest = stage / "voice" / entry["page"] / context / f"{entry['line']}.ogg"
                if dest.exists():
                    continue
                data = original_voice_bytes(args.game, entry["page"], context, entry["line"])
                if data is not None:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    fallback_count += 1
        content = make_content(lang, cfg)
        ET.fromstring(content)
        (stage / "content.xml").write_text(content, encoding="utf-8")
        (stage / "libraries" / "sound_library.xml").write_text(sound_library_diff(args.game, cfg["mod_id"]), encoding="utf-8")
        oggs = list(stage.rglob("*.ogg"))
        if not args.limit:
            assert len(oggs) == 4039, len(oggs)
        # Package with the borrowed upstream x4cat implementation.
        packed = WORK / lang / "packed" / "ext_01"
        packed.parent.mkdir(parents=True, exist_ok=True)
        for suffix in (".cat", ".dat"):
            Path(str(packed) + suffix).unlink(missing_ok=True)
        subprocess.run(
            [sys.executable, str(UPSTREAM_TOOLS / "x4cat.py"), "pack", "--src", str(stage), "--out", str(packed), "--exclude", "content.xml"],
            check=True, creationflags=NO_WINDOW_FLAGS,
        )
        mod_dir = DIST / cfg["mod_id"]
        if mod_dir.exists():
            shutil.rmtree(mod_dir)
        mod_dir.mkdir(parents=True)
        shutil.copyfile(stage / "content.xml", mod_dir / "content.xml")
        shutil.copyfile(str(packed) + ".cat", mod_dir / "ext_01.cat")
        shutil.copyfile(str(packed) + ".dat", mod_dir / "ext_01.dat")
        zip_path = DIST / f"{cfg['mod_id']}-{ZIP_VERSION}.zip"
        zip_path.unlink(missing_ok=True)
        zip_distribution(mod_dir, zip_path)
        stats["dist"] = {"mod_dir": str(mod_dir), "zip": str(zip_path), "zip_bytes": zip_path.stat().st_size,
                         "audio_files": len(oggs), "source_lines": len(speakable), "fallback_files": fallback_count,
                         "qc": {"min_s": min(r[2] for r in duration_rows), "max_s": max(r[2] for r in duration_rows), "total_s": round(sum(r[2] for r in duration_rows), 1)}}
        print(f"[{lang}] BUILT {zip_path} ({zip_path.stat().st_size / 1048576:.1f} MiB), audio={len(oggs)}, QC={stats['dist']['qc']}", flush=True)
    all_stats["elapsed_s"] = round(time.time() - started, 1)
    (REPORTS / "build_summary.json").write_text(json.dumps(all_stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(all_stats, ensure_ascii=False), flush=True)
    return 1 if any(v.get("failures") for k, v in all_stats.items() if isinstance(v, dict)) else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
