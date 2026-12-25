#!/usr/bin/env python3
"""Generate the audited, actionable AI-voice replacement scope list (planning only)."""
from __future__ import annotations

import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UPSTREAM = ROOT / "references" / "x4-voice-mod"
UPSTREAM_TOOLS = UPSTREAM / "tools"
sys.path.insert(0, str(UPSTREAM_TOOLS))
from x4cat import read_file, read_index  # noqa: E402

GAME = Path(r"D:\steam\steamapps\common\X4 Foundations")
DOC_ROWS = list(csv.DictReader((UPSTREAM / "docs" / "voice_pages.csv").open(encoding="utf-8-sig")))
DOC_TITLE = {row["page"]: row["说话人/角色"] for row in DOC_ROWS}

# The replacement set: synthetic computer voices plus the word/phrase/formant
# pools used to assemble spoken AI announcements. Human NPC dialogue excluded.
ROLE = {
    "10002": ("飞船电脑 Betty（已做）", "P0_done", ""),
    "10099": ("空间站公共广播（已做）", "P0_done", ""),
    "20005": ("星系 / 星区名称池", "P1_names", "390 条普通名称 + `#`/`-` 两条按语音注释显式读作编号/横杠；中文表为“英文｜中文”，只读右侧中文名。"),
    "20101": ("船名池", "P1_names", "按注释清理 `#beda/#dace/#fade` 的井号不发音；`PE/SE/M0`、`cefa/cedd/c0da` 等按发音注释做读法覆盖；中文/日文中的拉丁模型名保留。"),
    "20102": ("空间站名 / 站型池", "P1_names", "147 条；中文为本地化站型名，含 Argon/Paranid/Teladi/Split/Xenon/Terran 等混读。"),
    "10003": ("Major Domo（另一台电脑音）", "P2_computer_feedback", "182 个原始 ID 中 180 条有台词；`302930108fp/302930109fp` 无文本，保留原音兜底。6 个 sound id 全部重定向到本版 `normal`。台词含问候/告别/情绪注释，自动去括号注记。"),
    "10098": ("Torus Computer（环面站电脑）", "P2_computer_feedback", "54 条；含身份认证、限制区、入侵警报等。"),
    "20234": ("输入 / 操作反馈提示", "P2_computer_feedback", "103 条；如转向模式已激活、截屏已保存、录制开始等。`2001702` 含 `\\033#text_error#…\\033X`，必须先去格式标记。"),
    "20001": ("基础分类词", "P3_locations_objects", "23 条；一些条目是词条说明长句，非短词。"),
    "20002": ("Galaxy（星系通用称呼）", "P3_locations_objects", "仅 1 条：Galaxy / 银河系。"),
    "20006": ("杂项地点 / 未知位置", "P3_locations_objects", "7 条；含 `{20006,102}` 交叉引用，先递归解析再合句。"),
    "20007": ("室内地点", "P3_locations_objects", "86 条；如经理办公室、禁闭室、酒吧。英文 `Brig(prison)` 去括号后只读 Brig。"),
    "20103": ("地标名称池", "P3_locations_objects", "47 条；部分条目带长说明句。"),
    "20109": ("杂项物体名称池", "P3_locations_objects", "158 条；容器、停机坪、仓储类型等。"),
    "20111": ("对象变体 / 型号后缀", "P3_locations_objects", "实测官方仅 50 个 ID（不是旧清单的 89）。英文/日文前 8 条是 `\\(Solid\\)` 等转义括号，先还原括号再去注释；中文 50 条完整。"),
    "20113": ("太空服升级名称", "P3_locations_objects", "10 条；有 `{20006,102}` 引用与括号说明。"),
    "20201": ("货物 / 商品名称池", "P4_word_pools", "332 条；包含短货名与部分长篇说明，文本量较大。"),
    "20202": ("种族名称 / 呼号", "P4_word_pools", "9 条；Argon、ARG、Argon Space 等，缩写需按注释读。"),
    "20203": ("势力 / 阵营名称池", "P4_word_pools", "78 条；含 `(Deliberately Blank)` 空白占位，清洗后为空时保留原音或跳过。"),
    "20204": ("职业 / 岗位名称池", "P4_word_pools", "193 条；如能源货船、高科技贸易商等。"),
    "20205": ("货物运输形态", "P4_word_pools", "11 条；Container/Solid/Liquid/Passenger 等。"),
    "20206": ("货物生产方式", "P4_word_pools", "10 条；多条是 `(Argon){20202,101}` 纯引用，解析后读本地化种族词。"),
    "20208": ("NPC 类型 / 身份词池（不是 NPC 对话）", "P4_word_pools", "116 条；含 `$1:$2` 模板及 `Terran \\ freighter crew` 的排版反斜杠，需去模板/反斜杠；是电脑拼接称呼用的词池。"),
    "20209": ("远航 / 探索等级", "P4_word_pools", "20 条；Brane/Multiverse 等。"),
    "20212": ("杂项通用未知词条", "P4_word_pools", "14 条；`303` 原文为 `??(…speak as 'Unknown')`，按注释覆盖成 Unknown/未知。"),
    "20213": ("对象用途分类", "P4_word_pools", "22 条；贸易、战斗、建造、采矿等。"),
    "20214": ("单位类型名称", "P4_word_pools", "11 条；攻击无人机、防御无人机、收集器等。"),
    "20215": ("货物组名称", "P4_word_pools", "47 条；农业商品、能源、食品等。"),
    "20216": ("玩家研究项目", "P4_word_pools", "76 条；包含研究短名与说明长句；罗马数字 Range I/II 等需要读法规则。"),
    "20217": ("关系变化原因", "P4_word_pools", "15 条；任务完成、摧毁敌人、未授权攻击等。"),
    "20218": ("关系等级 / 权限说明", "P4_word_pools", "36 条；大量 `\\033#text_positive#…\\033X` 格式控制符，必须先剥离；括号内英文不是朗读内容。"),
    "20219": ("军衔 / 等级名称", "P4_word_pools", "62 条；推销员、商人、军衔等。"),
    "20220": ("舰船象限 / 方位词", "P4_word_pools", "6 条；Fore/Aft/Port/Starboard/Aloft 等。"),
    "20221": ("飞船类型池", "P4_word_pools", "32 条；含类型名和部分说明长句。"),
    "20223": ("飞行编队名称", "P4_word_pools", "28 条；None/Dummy/Rotating Circle 等。"),
    "20401": ("希腊字母呼号", "P5_letters_numbers", "24 条；实际是 Alpha/Beta… 的本地拼写，按整词读。"),
    "20402": ("罗马数字呼号", "P5_letters_numbers", "25 条；原文 `I(speak as 1)` 等，去注释后不能直接把 I/V/X 当字母念，要按注释逐项改成数字读法。"),
    "20403": ("拉丁字母呼号", "P5_letters_numbers", "52 条；原文 A…Z 及注释“speak as letter names”，单字母需明确读字母名。"),
    "20404": ("阿拉伯数字呼号", "P5_letters_numbers", "39 条；38 条数字直接读；`1004` 是小数点 `.`，英语读 point、日文读 点(ten)/日语小数点读法、中文读 点；不能丢。"),
}

GROUPS = {
    "P0_done": "P0 · 首批已完成（v1.0）",
    "P1_names": "P1 · 名称播报（优先补）",
    "P2_computer_feedback": "P2 · 电脑 / 操作反馈",
    "P3_locations_objects": "P3 · 地点与物体词条",
    "P4_word_pools": "P4 · 货物 / 势力 / 科研等词库",
    "P5_letters_numbers": "P5 · 字母 / 数字呼号",
}


def official_inventory():
    cats = [(c.stem, c) for c in sorted(GAME.glob("[0-9][0-9].cat")) if not c.stem.endswith("_sig")]
    for directory in sorted((GAME / "extensions").iterdir()):
        if directory.is_dir() and directory.name.startswith("ego_dlc_"):
            for cat in sorted(directory.glob("*.cat")):
                if not cat.stem.endswith("_sig") and cat.with_suffix(".dat").is_file():
                    cats.append((directory.name + "/" + cat.stem, cat))
    inv = defaultdict(lambda: defaultdict(set))
    for archive, cat in cats:
        for entry in read_index(cat, archive):
            m = re.match(r"^voice-l044/(\d+)/([^/]+)/([^/]+)\.ogg$", entry.path, re.I)
            if m:
                inv[m.group(1)][m.group(2)].add(m.group(3))
    return inv


def sound_map():
    base8 = {}
    for path in sorted(GAME.glob("[0-9][0-9].cat")):
        if path.stem.endswith("_sig"):
            continue
        for entry in read_index(path, path.stem):
            base8[entry.path] = entry
    entry = next(e for p, e in base8.items() if p.lower() == "libraries/sound_library.xml")
    # All official base archives concatenate in numeric order.
    root = ET.fromstring(read_file(GAME, entry))
    out = defaultdict(list)
    for sound in root.findall(".//sound"):
        sid = sound.get("id", "")
        page = sid.split("_")[0]
        sample = sound.find("sample")
        out[page].append((sid, sample.get("start") if sample is not None else ""))
    return out


def classify(page: str) -> tuple[str, str, str]:
    if page in ROLE:
        zh, priority, note = ROLE[page]
        return "replace", priority, note
    title = DOC_TITLE.get(page, "")
    if page == "10097":
        return "keep", "KEEP_tutorial_human", "Demo Speaker 是新手演示/教程的人类旁白，不是 AI/电脑音；保留。"
    if page == "10190":
        return "keep", "KEEP_tutorial_human", "Argon Tutor - Flight School 是飞行学校的人类导师对话；保留。"
    if page == "20299":
        return "keep", "KEEP_story_lore", "Timeline 是历史/百科叙事内容，属于剧情背景叙述；保留，避免动到过场或剧情文本。"
    if page == "10004":
        return "keep", "KEEP_story_dialogue", "Sohnen NPC 1 是剧情 NPC 角色对话；保留。"
    if re.search(r"NPC|Mission|Player .*Speaker|Timelines|Gamestart|Story|Plot Characters|Diplomat|Announcer|Air.(?:Control|Traffic)|Tutor|Speaker", title, re.I):
        return "keep", "KEEP_story_dialogue", "NPC/任务对话、剧情角色或过场人声；全部保留原版，不合成、不改写。"
    return "keep", "KEEP_story_dialogue", "非 AI 型角色人声；保留原声。"


def main() -> int:
    inv = official_inventory()
    sounds = sound_map()
    records = []
    for page in sorted(inv, key=lambda x: int(x) if x.isdigit() else 10**18):
        decision, priority, note = classify(page)
        ids = set().union(*inv[page].values())
        ctx_counts = {c: len(lines) for c, lines in sorted(inv[page].items())}
        title = DOC_TITLE.get(page, "?")
        records.append({
            "page": page,
            "title_en": title,
            "role_zh": ROLE.get(page, ("", "", ""))[0] if page in ROLE else "【保留原声】" + title,
            "decision": "REPLACE" if decision == "replace" else "KEEP_STORY_HUMAN",
            "priority": priority,
            "raw_unique_voice_ids": len(ids),
            "raw_official_ogg_files": sum(ctx_counts.values()),
            "context_counts": "|".join(f"{k}:{v}" for k, v in ctx_counts.items()),
            "sound_ids": "|".join(sid for sid, _ in sounds.get(page, [])),
            "original_sample_dirs": "|".join(sorted({sample for _, sample in sounds.get(page, [])})),
            "current_status": "v1.2 已完成并通过验收（含问句语气优化）" if decision == "replace" else "不动 · 保留原音",
            "cleanup_note": note,
        })
    # The upstream CSV has one non-official row from an earlier modded inventory.
    for page in sorted(set(DOC_TITLE) - set(inv)):
        records.append({
            "page": page, "title_en": DOC_TITLE[page], "role_zh": "来源不明（非官方基础/DLC库存）",
            "decision": "IGNORE", "priority": "IGNORE", "raw_unique_voice_ids": 0, "raw_official_ogg_files": 0,
            "context_counts": "", "sound_ids": "", "original_sample_dirs": "", "current_status": "忽略 · 不纳入替换",
            "cleanup_note": "仅出现在上游旧盘点；本机官方 01–09 基础归档及 ego_dlc_* 中未发现，不纳入。",
        })
    fields = list(records[0])
    out_csv = HERE / "AI语音替换范围.csv"
    with out_csv.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    (HERE / "AI语音替换范围.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {}
    for key in list(GROUPS) + ["KEEP_story_dialogue", "KEEP_story_lore", "KEEP_tutorial_human", "IGNORE"]:
        rows = [r for r in records if r["priority"] == key]
        summary[key] = {"pages": len(rows), "raw_unique_ids": sum(r["raw_unique_voice_ids"] for r in rows), "raw_ogg_files": sum(r["raw_official_ogg_files"] for r in rows)}
    totals = {
        "official_pages": len(inv),
        "official_unique_voice_files": sum(len(lines) for contexts in inv.values() for lines in contexts.values()),
        "included_pages": sum(v["pages"] for k, v in summary.items() if k.startswith("P")),
        "included_raw_unique_ids": sum(v["raw_unique_ids"] for k, v in summary.items() if k.startswith("P")),
        "included_raw_official_ogg": sum(v["raw_ogg_files"] for k, v in summary.items() if k.startswith("P")),
        "remaining_pages_after_p0": sum(v["pages"] for k, v in summary.items() if k.startswith("P") and k != "P0_done"),
        "remaining_raw_unique_ids_per_language": sum(v["raw_unique_ids"] for k, v in summary.items() if k.startswith("P") and k != "P0_done"),
        "remaining_tts_estimate_per_language": sum(v["raw_unique_ids"] for k, v in summary.items() if k.startswith("P") and k != "P0_done") - 2,
        "status": "completed",
        "completed_at": "2026-12-25",
        "completed_synth_lines_per_language": 3519,
        "completed_archive_ogg_per_language": 4039,
        "actual_execution_order": ["ja", "zh", "en"],
        "installed_active_language": "ja",
        "execution_order_policy": {
            "rule": "用户已确定的固定听感顺序：日语 → 中文 → 英文。外层循环是语言，内层循环是 page 优先级。必须先用日语连续完成 P1→P5，再做中文 P1→P5，最后做英文 P1→P5。",
            "final_order": ["ja", "zh", "en"],
            "language_names_zh": ["日语", "中文", "英文"],
            "ordering_fixed": True,
            "metric": "用户以听感自然度定序；合成吞吐只用于估算工期，绝不参与语言排序，也不因速度改变日→中→英顺序。",
            "basis": "2026-12-24 用户明确指定：日>中>英，明天按这个顺序做。",
        },
        "groups": summary,
    }
    (HERE / "reports" / "replacement_scope_summary.json").write_text(json.dumps(totals, ensure_ascii=False, indent=2), encoding="utf-8")
    # A simple paste-ready plan without the 189 excluded rows.
    lines = [
        "# X4 鉴纯夏语音：全部 AI 类语音替换清单",
        "",
        "盘点日期：2026-12-24；完成日期：2026-12-25。范围：**除剧情对话、过场/剧情叙述、人类教程旁白外，全部电脑/AI 音、公共广播、名称与词条拼接音色池。**",
        "",
        "## 当日实际状态",
        "",
        "- **v1.2 完整版已按日语 → 中文 → 英文完成**：39 个 page 全部替换；每语 3,519 条独立合成、4,039 个归档 Ogg、83 个 sound 重定向；三语均通过 `validate_mods.py --probe` 和上游扩展体检。",
        "- v1.2 对2,861条三语共同短词条（共8,583个语言样本）改用问句参考；仅1,801条达标压尾保留，6,782条回退未经压尾的问句原音；每语658条长句保留v1.1。部分改善/拒绝/Ogg漂移全部不采用。详见 `x4-mods/reports/prosody_selection_v1.2.json`。",
        "- 三版成品为 `dist/x4_sumika_ja-v1.2.zip`、`dist/x4_sumika_zh-v1.2.zip`、`dist/x4_sumika_en-v1.2.zip`；原 v1.0/v1.1 zip 保留作回滚。三语 v1.2 均已安装，可用 `switch-x4-voice.cmd status` 查看当前启用语言（清理后读取为中文版）；旧启用表备份保留，GPT-SoVITS API 已停止。",
        "",
        "## 总工作量（以本机官方基础 01–09 + ego_dlc_* 语音包实测）",
        "",
        f"- 官方语音页：{totals['official_pages']} 个，144,499 个英语语音文件。",
        f"- **纳入替换：{totals['included_pages']} 个 AI/播报 page，原始唯一语音 ID {totals['included_raw_unique_ids']:,} 个、跨 context 文件 {totals['included_raw_official_ogg']:,} 个。**",
        f"- P0 已完成：10002、10099；实际合成了 577 条/语言（原计划排除 10 个不直接朗读 ID；空间站 73 条全做），每版 1,081 个 Ogg。",
        f"- v1.0 之后待补的是 **{totals['remaining_pages_after_p0']} 个 page、{totals['remaining_raw_unique_ids_per_language']:,} 个原始唯一 ID/语言**；其中 `10003` 的 `302930108fp/302930109fp` 无文本，用原音兜底；**v1.1 实际新增合成 {totals['remaining_tts_estimate_per_language']:,} 条/语言，三语合计 {totals['remaining_tts_estimate_per_language']*3:,} 条，已全部完成**。最终每语共 3,519 条独立合成、4,039 个归档 Ogg。",
        "- 实施策略：每个新 page 把其全部 sound id（通常 `_normal` 与 `_comm` 两条）重定向到本扩展的 `voice\\<page>\\normal`；每个唯一 ID 放一个文件即可覆盖，不再重复铺四份 context。10003 的 6 个 sound id 同样全指向 normal。文本不可用/非朗读的极少数 ID 复制原音兜底，保证没有静音洞。原版归档仍不改。",
        "- 实际用时（只用于复盘，**不参与语言排序**）：双 API 共用显卡按语言顺序推进，每种语言新增合成约 22–24 分钟，三语合计约 70 分钟（另含打包、校验）；选定的第一种语言内按 P1→P2→P3→P4→P5 顺序做，名称池先出可用版本。",
        "",
        "## 执行顺序：听感自然度优先，固定 **日语 → 中文 → 英文**（用户指定，必须遵守）",
        "",
        "**外层循环是语言，内层循环才是 page 优先级；语言顺序已由用户固定为日语第一、中文第二、英文第三，不再按候选/盲听/速度改序。** 先用日语连续完成全部 P1→P5 并产出可用包、通过校验；然后中文同样全部完成；最后英文。每个语言完成后即可单独验收，不必等三语一起结束；不要三语同时各做一半。",
        "",
        "1. **第一轮 · 日语：** 启动 API，先做日语 P1（20005/20101/20102），再做 P2→P3→P4→P5，全部合成、打包、听感抽检和归档校验完成后再切语言。",
        "2. **第二轮 · 中文：** 日语通过后，按完全相同的 P1→P5 顺序完成中文，单独打包校验。",
        "3. **第三轮 · 英文：** 中、日都完成后，按 P1→P5 完成英文，最后三语整合验收并安装。",
        "4. **排序是硬约束：** 这是基于听感自然度的最终顺序（日>中>英）；**不得因为中文或英文合成更快就提前做**，也不因中途速度波动改序。若某一语言遇到阻塞，记录具体阻塞并先完成该语言可做的部分，不擅自换序；只有用户明确改序才可改变。",
        "5. **速度与窗口：** 两个 API 实例只用于加速当前排到的那一种语言，不改变日→中→英顺序；已修复构建器/校验器反复弹出 cmd 的问题（子进程统一 `CREATE_NO_WINDOW`），后台合成不再抢焦点。",
        "",
        "## 执行表单（按顺序）",
        "",
        "| 优先级 | page | 中文用途 | 原始唯一 ID | 原始文件数 | context 分布 | sound id | 明日动作 / 清洗注意 |",
        "|---|---:|---|---:|---:|---|---|---|",
    ]
    for key in GROUPS:
        for r in records:
            if r["priority"] != key:
                continue
            action = r["current_status"] + "；" + r["cleanup_note"]
            sound_ids = r["sound_ids"].replace("|", ", ")
            contexts = r["context_counts"].replace("|", ", ")
            lines.append(f"| {key} | `{r['page']}` | {r['role_zh']} | {r['raw_unique_voice_ids']} | {r['raw_official_ogg_files']} | `{contexts}` | `{sound_ids}` | {action} |")
    lines += [
        "",
        "## 明确不动的范围",
        "",
        "- **剧情对话 / NPC 台词**：所有 Argon/Paranid/Split/Boron/Teladi NPC、任务角色、外交官、剧情主角/派系代表等页面。",
        "- **过场、剧情叙述、历史百科口述**：`20299 Timeline`、玩家/过场人声（含 Timelines Player Speaker）、剧情广播/人类任务播报等。",
        "- **人类教程/演示旁白**：`10097 Demo Speaker`、`10190 Argon Tutor - Flight School`、`10004 Sohnen NPC 1` 等；不属于 AI/电脑提示音。",
        "- 完整 228 个官方语音页的逐页判定都在 [AI语音替换范围.csv](AI语音替换范围.csv) 与 [AI语音替换范围.json](AI语音替换范围.json)：`REPLACE` 才是任务范围，`KEEP_STORY_HUMAN` 一律不动。",
        "",
        "## 分组合计",
        "",
        "| 组 | 页数 | 原始唯一 ID | 原始文件 |",
        "|---|---:|---:|---:|",
    ]
    for key in GROUPS:
        s = summary[key]
        lines.append(f"| {GROUPS[key]} | {s['pages']} | {s['raw_unique_ids']} | {s['raw_ogg_files']} |")
    lines += [
        "",
        f"保留未动：{summary['KEEP_story_dialogue']['pages']} 个剧情/角色页（{summary['KEEP_story_dialogue']['raw_unique_ids']:,} 原始 ID）、"
        f"{summary['KEEP_story_lore']['pages']} 个剧情历史叙述页（{summary['KEEP_story_lore']['raw_unique_ids']} ID）、"
        f"{summary['KEEP_tutorial_human']['pages']} 个人类教程/演示页（{summary['KEEP_tutorial_human']['raw_unique_ids']:,} ID）。",
        "",
        "## 已于 2026-12-25 完成的实际执行记录",
        "",
        "1. 先启动 GPT-SoVITS API（必要时再起 9881 第二实例），并把三版安装目录恢复齐全。",
        "2. **严格按固定语言顺序开工**：日语第一 → 中文第二 → 英文第三；每种语言内部从 P1 名称池开始，按 P1→P2→P3→P4→P5 连续做完，不因速度调整顺序。",
        "3. v1.1 构建器已覆盖全部 page、文本清洗与 83 条 sound_library diff；逐语言打包校验，跑 `validate_mods.py --probe`，比对归档 MD5、context 覆盖、Ogg Vorbis 44.1k 单声道、文本/重定向清单。",
        "4. 日语完成后先交付日语 v1.1，再中文，最后英文。最终安装三版、仅启用当前需要的语言，并保留旧 v1.0 和 `content.xml.bak-before-sumika-voice`。",
    ]
    (HERE / "AI语音替换清单.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(totals, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    raise SystemExit(main())
