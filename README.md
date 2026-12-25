# Sumika × X4: Foundations Voice Pack

**鉴纯夏风格的三语 AI 播报语音包**：为 X4: Foundations 的飞船电脑、站内广播、名称播报和 AI 拼接词库生成了中文、日文、英文三版模组。本仓库同时发布最终模组、上游 GPT-SoVITS v2Pro 的必要基础推理权重、推理配置、参考音频及可复现的处理脚本。

> **模型口径（请先读）**：这是一个 **GPT-SoVITS v2Pro 官方预训练基础权重 + 参考音频的零样本语音合成项目**。我们没有微调自己的 GPT/SoVITS 检查点；`model/gpt-sovits-v2pro/` 中的四个文件是上游发布的原始推理权重，未修改，仅通过 Git LFS 一起分发以便复现。详见 [MODEL_CARD.md](MODEL_CARD.md)。

## 发布物

| 文件 | 语言 | 大小 | SHA-256 |
|---|---|---:|---|
| [x4_sumika_ja-v1.2.zip](releases/x4_sumika_ja-v1.2.zip) | 日语 | 46.43 MiB | `ad6df73766dbcbb0b79a3984fde1e025ec5921e4011b06cec155eb8a1661df4d` |
| [x4_sumika_zh-v1.2.zip](releases/x4_sumika_zh-v1.2.zip) | 中文 | 37.54 MiB | `20b422e6688972487e4ea71fc41f62b1cf38716972254af254628364e9255e1a` |
| [x4_sumika_en-v1.2.zip](releases/x4_sumika_en-v1.2.zip) | 英文 | 39.17 MiB | `d1f157aa142d70eefdea42d8b67bd8148679966ab0a53326a7feddd212d925cf` |

每个 zip 解压后把 `x4_sumika_<lang>` 文件夹放进 `X4 Foundations/extensions/`。三版不要同时启用；在游戏的扩展菜单里启用一个，或编辑存档的 `content.xml` 把目标版本设为 `enabled="true"`、其他两个设为 `false`，完全重启 X4。只新增语音文件和一份 `sound_library.xml` 重定向，不覆盖原版归档、字幕、口型或剧情脚本。

### v1.2 覆盖与选择

- 替换 **39 个 AI/电脑/公共广播/名称/词条池 page**，每语 3,519 条可朗读语音；保留剧情对话、NPC 剧情配音、过场/剧情叙述、Timeline 历史叙述和人类教程旁白原声。
- 每版 `content.xml version="120"`，**4,039 个 Ogg Vorbis（mono 44.1 kHz）**，83 个 sound id 重定向；16 个非朗读占位使用原音。
- 三语都算短的 **2,861 个 page/line × 3 语 = 8,583 个样本**全部改用口语问句参考重新生成。
- 确定性 Praat 尾音限幅：问句尾音确实上扬（≥ +1.0半音）且比同句官方 X4 原声的走势高 ≥ +2.0半音才触发；目标=原版斜率+0.5半音，夹在[0,+1.0]半音；最大弯曲深度8半音。
- 用户听感确认的硬规则：**只有压尾后达到目标±0.6半音的版本才替换；只部分改善、拒绝或最终 Ogg 复测漂移的，一律保留未经压尾的问句参考原音。**
- 最终：**1,801条达标压尾**（日语772 / 中文620 / 英文409），**6,782条保留问句原音**；另外每语658条长句保留 v1.1 已认可版本（合计1,974条）。
- 三语累计10,557条实际交付音频逐条 `ffprobe` 合规格，归档 `.cat/.dat`、MD5、重定向、覆盖与成品哈希全部验证通过。证据见 [validation_report.json](source/x4-mods/reports/validation_report.json)、[prosody_selection_v1.2.json](source/x4-mods/reports/prosody_selection_v1.2.json)。

## 一起分发的上游基础权重

`model/gpt-sovits-v2pro/` 是**官方预训练权重，不是本项目的自训练检查点**。四个必要推理文件（未修改）：

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `s1v3.ckpt` | 155,284,856 | `87133414860ea14ff6620c483a3db5ed07b44be42e2c3fcdad65523a729a745a` |
| `v2Pro/s2Gv2Pro.pth` | 162,303,657 | `0f8ead815234365edf045c6d86370ed6e4f440e8195be77ff0ea72684ad406a5` |
| `chinese-roberta-wwm-ext-large/pytorch_model.bin` | 651,225,145 | `e53a693acc59ace251d143d068096ae0d7b79e4b1b503fa84c9dcf576448c1d8` |
| `chinese-hubert-base/pytorch_model.bin` | 188,811,417 | `24164f129c66499d1346e2aa55f183250c223161ec2770c0da3d3b08cf432d3c` |

安装时把这四个文件的目录结构复制进官方 GPT-SoVITS v2Pro Windows 整合包的 `GPT_SoVITS/pretrained_models/`；`s2D` 判别器仅训练时需要，未包含。完整加载配置见 [sumika_tts.yaml](source/config/sumika_tts.yaml)，参考音频和默认参数见 [sumika_defaults.json](source/config/sumika_defaults.json)。权重使用 Git LFS；若只拿到指针文本，请安装 `git-lfs` 后运行 `git lfs pull`。

官方整合包来源：[RVC-Boss/GPT-SoVITS 20250606v2pro Release](https://github.com/RVC-Boss/GPT-SoVITS/releases/tag/20250606v2pro)、[官方 Windows 整合包仓库 lj1995/GPT-SoVITS-windows-package](https://huggingface.co/lj1995/GPT-SoVITS-windows-package)、[预训练模型 lj1995/GPT-SoVITS](https://huggingface.co/lj1995/GPT-SoVITS)。本项目不重分发完整14GB运行环境，只分发必要的四个原始推理权重和复现资料。

## 复现材料

本仓库的 `source/` 保留生成时的代码、配置和精简参考集：

| 路径 | 作用 |
|---|---|
| `source/config/sumika_tts.yaml` | v2Pro 权重路径、FP16/CUDA 设置 |
| `source/config/sumika_defaults.json` | 参考音频、参考文本、采样/切句参数 |
| `source/datasets/sumika/reference/sumika_ref.wav` | v1.1长句/平静基线使用的8秒参考 |
| `source/datasets/sumika/wavs/sumika_0042.wav`、`sumika_0047.wav` | Round1活泼/问句参考 |
| `source/datasets/sumika/metadata.json` | 只保留上述三个参考片段的元数据（不含完整训练语料） |
| `source/x4-mods/build_sumika_mod.py` | 文本清理、参考条件TTS调用、裁静音、Ogg编码、x4cat打包 |
| `source/x4-mods/prosody-lab/tail_pitch_guard.py` | Praat自相关测量、触发/目标、平滑基频弯曲、overlap-add重合成、安全上限 |
| `source/x4-mods/prosody-lab/*.py` | Round1/2、全量问句生成、全量guard选择、最终QC和v1.2打包 |
| `source/x4-mods/validate_mods.py` | 独立归档、MD5、路由、Ogg `ffprobe` 与安装哈希校验 |
| `source/x4-mods/reports/` | 最终校验、选择统计、v1.1历史基准 |

### 重建概要

1. 安装官方 GPT-SoVITS Windows v2Pro 运行环境（按上游 README；需要 NVIDIA GPU、FFmpeg/v2Pro runtime）。把本仓库 `model/gpt-sovits-v2pro/*` 覆盖/合并到 `GPT_SoVITS/pretrained_models/`，核对上表SHA-256。
2. 参考音频用仓库内 `source/datasets/sumika/`；配置用 `source/config/`；X4 脚本放到工作区 `x4-mods/`，目录结构与源文件注释一致。脚本中部分默认路径是本机 Windows 构建环境，非Windows/其他盘符请改常量。
3. `build_sumika_mod.py` 使用单独获取的 [tridkx/x4-voice-mod](https://github.com/tridkx/x4-voice-mod) 工具读取官方 X4 归档（本仓库不复制该上游内容）；`start-api.cmd`/`batch_tts.py` 用于启动本地API与通用批量TTS。X4 正版游戏资源不随仓库分发；没有游戏资源时只能从现有成品包使用，不能重新提取原声或做全量guard对照。
4. 先生成问句候选（Round1/2 + `v12_question_worker.py`），用官方原声做同句对照并跑 `v12_guard_full.py`；只有 `selection="guarded_replaced"` 用guard，其余用未经压尾的问句Ogg。`v12_qc.py` 再生成QC，`build_v12.py` 组装三语 v1.2；`validate_mods.py --probe` 独立验收。
5. 原始3909条训练语料、游戏提取物、运行时、API日志和中间WAV**不在仓库**：它们不是推理/后处理所必需，且含游戏角色语音/台词版权素材。只保留3个短参考片段用于声学条件复现。没有训练步骤产生本项目专属权重；请不要把上游基础权重描述为“自研训练模型”。

复现是面向已合法拥有 X4 Foundations 与原版 GPT-SoVITS 环境的工程材料；不同GPU/随机状态可能有差异。成品 hash 见 `releases/SHA256SUMS.txt`。

## 引用的开源项目

完整许可文本、用途、版本/commit与未再分发声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

- **[RVC-Boss/GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS)**（MIT）：本项目的TTS模型架构、v2Pro推理权重、API、训练/推理代码与整合包。本项目未修改模型结构，未微调权重。
- **[tridkx/x4-voice-mod](https://github.com/tridkx/x4-voice-mod)**：X4的sound_library重定向方案、x4cat归档工具与扩展校验参考；固定引用 commit `3b67f67b2b24bdfe040dfdddde04a20b5e1339df`。本项目不随仓库复制其文件。
- **[KaramachiA217/muvluv-voice-tools](https://github.com/KaramachiA217/muvluv-voice-tools)**（MIT）：本地角色语音检索、提取和训练语料准备，固定参考 commit `2bbedafcd209e0acd959cdfc98c5507f8f594228`。本仓库只引用其贡献，不包含其提取素材。
- **[Parselmouth](https://github.com/YannickJadoul/Parselmouth) / [Praat](https://www.praat.org/)**：尾音基频测量、PitchTier修改与 overlap-add 重合成；是运行时依赖，本仓库未复制其二进制。
- **[librosa](https://github.com/librosa/librosa)**：音高/音频分析（ISC）。
- **[python-soundfile](https://github.com/bastibe/python-soundfile)**、**[NumPy](https://numpy.org/)**：读写WAV/Ogg与数值处理。
- **[FFmpeg](https://ffmpeg.org/)**：裁切、Ogg Vorbis编码、ffprobe格式校验；运行时外部调用，本仓库未分发其二进制。

此外，GPT-SoVITS的上游致谢包括 VITS、SoundStorm、ContentVec、HiFi-GAN、Chinese Speech Pretrain、Chinese-Roberta-WWM、BigVGAN 等；完整模型来源见 [MODEL_CARD.md](MODEL_CARD.md) 与 GPT-SoVITS 上游 README。

## 许可、权利与免责声明

- 本仓库原创的脚本与文档以 [MIT License](LICENSE) 提供，仅覆盖本项目作者原创部分；**不覆盖**上游模型权重、第三方代码、X4/Muv-Luv名称、角色形象或任何游戏/角色语音衍生权利。
- 四个模型权重来自上游官方发布，按其来源的条款提供；如上游/权利人要求下架，请联系仓库维护者处理。详见通知文件。
- 本项目是非官方同人研究，不隶属于 EGOSoft、X4 Foundations、âge、Muv-Luv 或其声优/版权方，也不获其背书。角色语音类似性与衍生合成音频的公开使用/商业使用权限请自行按所在地法律与平台规则确认；请勿商业利用、冒充真人声优或声称获得官方授权。
