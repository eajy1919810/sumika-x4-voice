# X4 鉴纯夏语音：全部 AI 类语音替换清单

盘点日期：2026-12-24；完成日期：2026-12-25。范围：**除剧情对话、过场/剧情叙述、人类教程旁白外，全部电脑/AI 音、公共广播、名称与词条拼接音色池。**

## 当日实际状态

- **v1.2 完整版已按日语 → 中文 → 英文完成**：39 个 page 全部替换；每语 3,519 条独立合成、4,039 个归档 Ogg、83 个 sound 重定向；三语均通过 `validate_mods.py --probe` 和上游扩展体检。
- v1.2 对2,861条三语共同短词条（共8,583个语言样本）改用问句参考；仅1,801条达标压尾保留，6,782条回退未经压尾的问句原音；每语658条长句保留v1.1。部分改善/拒绝/Ogg漂移全部不采用。详见 `x4-mods/reports/prosody_selection_v1.2.json`。
- 三版成品为 `dist/x4_sumika_ja-v1.2.zip`、`dist/x4_sumika_zh-v1.2.zip`、`dist/x4_sumika_en-v1.2.zip`；原 v1.0/v1.1 zip 保留作回滚。三语 v1.2 均已安装，可用 `switch-x4-voice.cmd status` 查看当前启用语言（清理后读取为中文版）；旧启用表备份保留，GPT-SoVITS API 已停止。

## 总工作量（以本机官方基础 01–09 + ego_dlc_* 语音包实测）

- 官方语音页：228 个，144,499 个英语语音文件。
- **纳入替换：39 个 AI/播报 page，原始唯一语音 ID 3,531 个、跨 context 文件 14,179 个。**
- P0 已完成：10002、10099；实际合成了 577 条/语言（原计划排除 10 个不直接朗读 ID；空间站 73 条全做），每版 1,081 个 Ogg。
- v1.0 之后待补的是 **37 个 page、2,944 个原始唯一 ID/语言**；其中 `10003` 的 `302930108fp/302930109fp` 无文本，用原音兜底；**v1.1 实际新增合成 2,942 条/语言，三语合计 8,826 条，已全部完成**。最终每语共 3,519 条独立合成、4,039 个归档 Ogg。
- 实施策略：每个新 page 把其全部 sound id（通常 `_normal` 与 `_comm` 两条）重定向到本扩展的 `voice\<page>\normal`；每个唯一 ID 放一个文件即可覆盖，不再重复铺四份 context。10003 的 6 个 sound id 同样全指向 normal。文本不可用/非朗读的极少数 ID 复制原音兜底，保证没有静音洞。原版归档仍不改。
- 实际用时（只用于复盘，**不参与语言排序**）：双 API 共用显卡按语言顺序推进，每种语言新增合成约 22–24 分钟，三语合计约 70 分钟（另含打包、校验）；选定的第一种语言内按 P1→P2→P3→P4→P5 顺序做，名称池先出可用版本。

## 执行顺序：听感自然度优先，固定 **日语 → 中文 → 英文**（用户指定，必须遵守）

**外层循环是语言，内层循环才是 page 优先级；语言顺序已由用户固定为日语第一、中文第二、英文第三，不再按候选/盲听/速度改序。** 先用日语连续完成全部 P1→P5 并产出可用包、通过校验；然后中文同样全部完成；最后英文。每个语言完成后即可单独验收，不必等三语一起结束；不要三语同时各做一半。

1. **第一轮 · 日语：** 启动 API，先做日语 P1（20005/20101/20102），再做 P2→P3→P4→P5，全部合成、打包、听感抽检和归档校验完成后再切语言。
2. **第二轮 · 中文：** 日语通过后，按完全相同的 P1→P5 顺序完成中文，单独打包校验。
3. **第三轮 · 英文：** 中、日都完成后，按 P1→P5 完成英文，最后三语整合验收并安装。
4. **排序是硬约束：** 这是基于听感自然度的最终顺序（日>中>英）；**不得因为中文或英文合成更快就提前做**，也不因中途速度波动改序。若某一语言遇到阻塞，记录具体阻塞并先完成该语言可做的部分，不擅自换序；只有用户明确改序才可改变。
5. **速度与窗口：** 两个 API 实例只用于加速当前排到的那一种语言，不改变日→中→英顺序；已修复构建器/校验器反复弹出 cmd 的问题（子进程统一 `CREATE_NO_WINDOW`），后台合成不再抢焦点。

## 执行表单（按顺序）

| 优先级 | page | 中文用途 | 原始唯一 ID | 原始文件数 | context 分布 | sound id | 明日动作 / 清洗注意 |
|---|---:|---|---:|---:|---|---|---|
| P0_done | `10002` | 飞船电脑 Betty（已做） | 514 | 2038 | `comm:508, comm_broadcast:508, comm_npc:508, normal:514` | `10002_normal, 10002_comm, 10002_comm_broadcast` | v1.2 已完成并通过验收（含问句语气优化）； |
| P0_done | `10099` | 空间站公共广播（已做） | 73 | 365 | `comm:73, comm_broadcast:73, comm_npc:73, normal:73, station_broadcast:73` | `10099_normal, 10099_comm_broadcast` | v1.2 已完成并通过验收（含问句语气优化）； |
| P1_names | `20005` | 星系 / 星区名称池 | 392 | 1568 | `comm:392, comm_broadcast:392, comm_npc:392, normal:392` | `20005_normal, 20005_comm` | v1.2 已完成并通过验收（含问句语气优化）；390 条普通名称 + `#`/`-` 两条按语音注释显式读作编号/横杠；中文表为“英文｜中文”，只读右侧中文名。 |
| P1_names | `20101` | 船名池 | 426 | 1704 | `comm:426, comm_broadcast:426, comm_npc:426, normal:426` | `20101_normal, 20101_comm` | v1.2 已完成并通过验收（含问句语气优化）；按注释清理 `#beda/#dace/#fade` 的井号不发音；`PE/SE/M0`、`cefa/cedd/c0da` 等按发音注释做读法覆盖；中文/日文中的拉丁模型名保留。 |
| P1_names | `20102` | 空间站名 / 站型池 | 147 | 588 | `comm:147, comm_broadcast:147, comm_npc:147, normal:147` | `20102_normal, 20102_comm` | v1.2 已完成并通过验收（含问句语气优化）；147 条；中文为本地化站型名，含 Argon/Paranid/Teladi/Split/Xenon/Terran 等混读。 |
| P2_computer_feedback | `10003` | Major Domo（另一台电脑音） | 182 | 728 | `comm:182, comm_broadcast:182, comm_npc:182, normal:182` | `10003_normal, 10003_normal_npc, 10003_comm, 10003_comm_signalleak, 10003_comm_npc, 10003_comm_broadcast` | v1.2 已完成并通过验收（含问句语气优化）；182 个原始 ID 中 180 条有台词；`302930108fp/302930109fp` 无文本，保留原音兜底。6 个 sound id 全部重定向到本版 `normal`。台词含问候/告别/情绪注释，自动去括号注记。 |
| P2_computer_feedback | `10098` | Torus Computer（环面站电脑） | 54 | 216 | `comm:54, comm_broadcast:54, comm_npc:54, normal:54` | `10098_normal, 10098_comm` | v1.2 已完成并通过验收（含问句语气优化）；54 条；含身份认证、限制区、入侵警报等。 |
| P2_computer_feedback | `20234` | 输入 / 操作反馈提示 | 103 | 412 | `comm:103, comm_broadcast:103, comm_npc:103, normal:103` | `20234_normal, 20234_comm` | v1.2 已完成并通过验收（含问句语气优化）；103 条；如转向模式已激活、截屏已保存、录制开始等。`2001702` 含 `\033#text_error#…\033X`，必须先去格式标记。 |
| P3_locations_objects | `20001` | 基础分类词 | 23 | 92 | `comm:23, comm_broadcast:23, comm_npc:23, normal:23` | `20001_normal, 20001_comm` | v1.2 已完成并通过验收（含问句语气优化）；23 条；一些条目是词条说明长句，非短词。 |
| P3_locations_objects | `20002` | Galaxy（星系通用称呼） | 1 | 4 | `comm:1, comm_broadcast:1, comm_npc:1, normal:1` | `20002_normal, 20002_comm` | v1.2 已完成并通过验收（含问句语气优化）；仅 1 条：Galaxy / 银河系。 |
| P3_locations_objects | `20006` | 杂项地点 / 未知位置 | 7 | 28 | `comm:7, comm_broadcast:7, comm_npc:7, normal:7` | `20006_normal, 20006_comm` | v1.2 已完成并通过验收（含问句语气优化）；7 条；含 `{20006,102}` 交叉引用，先递归解析再合句。 |
| P3_locations_objects | `20007` | 室内地点 | 86 | 344 | `comm:86, comm_broadcast:86, comm_npc:86, normal:86` | `20007_normal, 20007_comm` | v1.2 已完成并通过验收（含问句语气优化）；86 条；如经理办公室、禁闭室、酒吧。英文 `Brig(prison)` 去括号后只读 Brig。 |
| P3_locations_objects | `20103` | 地标名称池 | 47 | 188 | `comm:47, comm_broadcast:47, comm_npc:47, normal:47` | `20103_normal, 20103_comm` | v1.2 已完成并通过验收（含问句语气优化）；47 条；部分条目带长说明句。 |
| P3_locations_objects | `20109` | 杂项物体名称池 | 158 | 632 | `comm:158, comm_broadcast:158, comm_npc:158, normal:158` | `20109_normal, 20109_comm` | v1.2 已完成并通过验收（含问句语气优化）；158 条；容器、停机坪、仓储类型等。 |
| P3_locations_objects | `20111` | 对象变体 / 型号后缀 | 50 | 200 | `comm:50, comm_broadcast:50, comm_npc:50, normal:50` | `20111_normal, 20111_comm` | v1.2 已完成并通过验收（含问句语气优化）；实测官方仅 50 个 ID（不是旧清单的 89）。英文/日文前 8 条是 `\(Solid\)` 等转义括号，先还原括号再去注释；中文 50 条完整。 |
| P3_locations_objects | `20113` | 太空服升级名称 | 10 | 40 | `comm:10, comm_broadcast:10, comm_npc:10, normal:10` | `20113_normal, 20113_comm` | v1.2 已完成并通过验收（含问句语气优化）；10 条；有 `{20006,102}` 引用与括号说明。 |
| P4_word_pools | `20201` | 货物 / 商品名称池 | 332 | 1328 | `comm:332, comm_broadcast:332, comm_npc:332, normal:332` | `20201_normal, 20201_comm` | v1.2 已完成并通过验收（含问句语气优化）；332 条；包含短货名与部分长篇说明，文本量较大。 |
| P4_word_pools | `20202` | 种族名称 / 呼号 | 9 | 36 | `comm:9, comm_broadcast:9, comm_npc:9, normal:9` | `20202_normal, 20202_comm` | v1.2 已完成并通过验收（含问句语气优化）；9 条；Argon、ARG、Argon Space 等，缩写需按注释读。 |
| P4_word_pools | `20203` | 势力 / 阵营名称池 | 78 | 312 | `comm:78, comm_broadcast:78, comm_npc:78, normal:78` | `20203_normal, 20203_comm` | v1.2 已完成并通过验收（含问句语气优化）；78 条；含 `(Deliberately Blank)` 空白占位，清洗后为空时保留原音或跳过。 |
| P4_word_pools | `20204` | 职业 / 岗位名称池 | 193 | 772 | `comm:193, comm_broadcast:193, comm_npc:193, normal:193` | `20204_normal, 20204_comm` | v1.2 已完成并通过验收（含问句语气优化）；193 条；如能源货船、高科技贸易商等。 |
| P4_word_pools | `20205` | 货物运输形态 | 11 | 44 | `comm:11, comm_broadcast:11, comm_npc:11, normal:11` | `20205_normal, 20205_comm` | v1.2 已完成并通过验收（含问句语气优化）；11 条；Container/Solid/Liquid/Passenger 等。 |
| P4_word_pools | `20206` | 货物生产方式 | 10 | 40 | `comm:10, comm_broadcast:10, comm_npc:10, normal:10` | `20206_normal, 20206_comm` | v1.2 已完成并通过验收（含问句语气优化）；10 条；多条是 `(Argon){20202,101}` 纯引用，解析后读本地化种族词。 |
| P4_word_pools | `20208` | NPC 类型 / 身份词池（不是 NPC 对话） | 116 | 464 | `comm:116, comm_broadcast:116, comm_npc:116, normal:116` | `20208_normal, 20208_comm` | v1.2 已完成并通过验收（含问句语气优化）；116 条；含 `$1:$2` 模板及 `Terran \ freighter crew` 的排版反斜杠，需去模板/反斜杠；是电脑拼接称呼用的词池。 |
| P4_word_pools | `20209` | 远航 / 探索等级 | 20 | 80 | `comm:20, comm_broadcast:20, comm_npc:20, normal:20` | `20209_normal, 20209_comm` | v1.2 已完成并通过验收（含问句语气优化）；20 条；Brane/Multiverse 等。 |
| P4_word_pools | `20212` | 杂项通用未知词条 | 14 | 56 | `comm:14, comm_broadcast:14, comm_npc:14, normal:14` | `20212_normal, 20212_comm` | v1.2 已完成并通过验收（含问句语气优化）；14 条；`303` 原文为 `??(…speak as 'Unknown')`，按注释覆盖成 Unknown/未知。 |
| P4_word_pools | `20213` | 对象用途分类 | 22 | 88 | `comm:22, comm_broadcast:22, comm_npc:22, normal:22` | `20213_normal, 20213_comm` | v1.2 已完成并通过验收（含问句语气优化）；22 条；贸易、战斗、建造、采矿等。 |
| P4_word_pools | `20214` | 单位类型名称 | 11 | 44 | `comm:11, comm_broadcast:11, comm_npc:11, normal:11` | `20214_normal, 20214_comm` | v1.2 已完成并通过验收（含问句语气优化）；11 条；攻击无人机、防御无人机、收集器等。 |
| P4_word_pools | `20215` | 货物组名称 | 47 | 188 | `comm:47, comm_broadcast:47, comm_npc:47, normal:47` | `20215_normal, 20215_comm` | v1.2 已完成并通过验收（含问句语气优化）；47 条；农业商品、能源、食品等。 |
| P4_word_pools | `20216` | 玩家研究项目 | 76 | 304 | `comm:76, comm_broadcast:76, comm_npc:76, normal:76` | `20216_normal, 20216_comm` | v1.2 已完成并通过验收（含问句语气优化）；76 条；包含研究短名与说明长句；罗马数字 Range I/II 等需要读法规则。 |
| P4_word_pools | `20217` | 关系变化原因 | 15 | 60 | `comm:15, comm_broadcast:15, comm_npc:15, normal:15` | `20217_normal, 20217_comm` | v1.2 已完成并通过验收（含问句语气优化）；15 条；任务完成、摧毁敌人、未授权攻击等。 |
| P4_word_pools | `20218` | 关系等级 / 权限说明 | 36 | 144 | `comm:36, comm_broadcast:36, comm_npc:36, normal:36` | `20218_normal, 20218_comm` | v1.2 已完成并通过验收（含问句语气优化）；36 条；大量 `\033#text_positive#…\033X` 格式控制符，必须先剥离；括号内英文不是朗读内容。 |
| P4_word_pools | `20219` | 军衔 / 等级名称 | 62 | 248 | `comm:62, comm_broadcast:62, comm_npc:62, normal:62` | `20219_normal, 20219_comm` | v1.2 已完成并通过验收（含问句语气优化）；62 条；推销员、商人、军衔等。 |
| P4_word_pools | `20220` | 舰船象限 / 方位词 | 6 | 24 | `comm:6, comm_broadcast:6, comm_npc:6, normal:6` | `20220_normal, 20220_comm` | v1.2 已完成并通过验收（含问句语气优化）；6 条；Fore/Aft/Port/Starboard/Aloft 等。 |
| P4_word_pools | `20221` | 飞船类型池 | 32 | 128 | `comm:32, comm_broadcast:32, comm_npc:32, normal:32` | `20221_normal, 20221_comm` | v1.2 已完成并通过验收（含问句语气优化）；32 条；含类型名和部分说明长句。 |
| P4_word_pools | `20223` | 飞行编队名称 | 28 | 112 | `comm:28, comm_broadcast:28, comm_npc:28, normal:28` | `20223_normal, 20223_comm` | v1.2 已完成并通过验收（含问句语气优化）；28 条；None/Dummy/Rotating Circle 等。 |
| P5_letters_numbers | `20401` | 希腊字母呼号 | 24 | 96 | `comm:24, comm_broadcast:24, comm_npc:24, normal:24` | `20401_normal, 20401_comm` | v1.2 已完成并通过验收（含问句语气优化）；24 条；实际是 Alpha/Beta… 的本地拼写，按整词读。 |
| P5_letters_numbers | `20402` | 罗马数字呼号 | 25 | 100 | `comm:25, comm_broadcast:25, comm_npc:25, normal:25` | `20402_normal, 20402_comm` | v1.2 已完成并通过验收（含问句语气优化）；25 条；原文 `I(speak as 1)` 等，去注释后不能直接把 I/V/X 当字母念，要按注释逐项改成数字读法。 |
| P5_letters_numbers | `20403` | 拉丁字母呼号 | 52 | 208 | `comm:52, comm_broadcast:52, comm_npc:52, normal:52` | `20403_normal, 20403_comm` | v1.2 已完成并通过验收（含问句语气优化）；52 条；原文 A…Z 及注释“speak as letter names”，单字母需明确读字母名。 |
| P5_letters_numbers | `20404` | 阿拉伯数字呼号 | 39 | 156 | `comm:39, comm_broadcast:39, comm_npc:39, normal:39` | `20404_normal, 20404_comm` | v1.2 已完成并通过验收（含问句语气优化）；39 条；38 条数字直接读；`1004` 是小数点 `.`，英语读 point、日文读 点(ten)/日语小数点读法、中文读 点；不能丢。 |

## 明确不动的范围

- **剧情对话 / NPC 台词**：所有 Argon/Paranid/Split/Boron/Teladi NPC、任务角色、外交官、剧情主角/派系代表等页面。
- **过场、剧情叙述、历史百科口述**：`20299 Timeline`、玩家/过场人声（含 Timelines Player Speaker）、剧情广播/人类任务播报等。
- **人类教程/演示旁白**：`10097 Demo Speaker`、`10190 Argon Tutor - Flight School`、`10004 Sohnen NPC 1` 等；不属于 AI/电脑提示音。
- 完整 228 个官方语音页的逐页判定都在 [AI语音替换范围.csv](AI语音替换范围.csv) 与 [AI语音替换范围.json](AI语音替换范围.json)：`REPLACE` 才是任务范围，`KEEP_STORY_HUMAN` 一律不动。

## 分组合计

| 组 | 页数 | 原始唯一 ID | 原始文件 |
|---|---:|---:|---:|
| P0 · 首批已完成（v1.0） | 2 | 587 | 2403 |
| P1 · 名称播报（优先补） | 3 | 965 | 3860 |
| P2 · 电脑 / 操作反馈 | 3 | 339 | 1356 |
| P3 · 地点与物体词条 | 8 | 382 | 1528 |
| P4 · 货物 / 势力 / 科研等词库 | 19 | 1118 | 4472 |
| P5 · 字母 / 数字呼号 | 4 | 140 | 560 |

保留未动：186 个剧情/角色页（31,414 原始 ID）、1 个剧情历史叙述页（60 ID）、2 个人类教程/演示页（1,106 ID）。

## 已于 2026-12-25 完成的实际执行记录

1. 先启动 GPT-SoVITS API（必要时再起 9881 第二实例），并把三版安装目录恢复齐全。
2. **严格按固定语言顺序开工**：日语第一 → 中文第二 → 英文第三；每种语言内部从 P1 名称池开始，按 P1→P2→P3→P4→P5 连续做完，不因速度调整顺序。
3. v1.1 构建器已覆盖全部 page、文本清洗与 83 条 sound_library diff；逐语言打包校验，跑 `validate_mods.py --probe`，比对归档 MD5、context 覆盖、Ogg Vorbis 44.1k 单声道、文本/重定向清单。
4. 日语完成后先交付日语 v1.1，再中文，最后英文。最终安装三版、仅启用当前需要的语言，并保留旧 v1.0 和 `content.xml.bak-before-sumika-voice`。
