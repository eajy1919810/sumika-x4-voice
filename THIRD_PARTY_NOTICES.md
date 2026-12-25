# Third-Party Notices & Attribution

最后核对日期：2026-12-25。本文件不改变任何上游许可证；仅记录本项目使用的开源项目、依赖和来源。完整许可文本见 `licenses/` 与上游仓库。

## 1. GPT-SoVITS — MIT（运行时/模型架构/上游权重来源）

- 项目：RVC-Boss/GPT-SoVITS — https://github.com/RVC-Boss/GPT-SoVITS
- 发布：`20250606v2pro` — https://github.com/RVC-Boss/GPT-SoVITS/releases/tag/20250606v2pro
- 本地整合包：`GPT-SoVITS-v2pro-20250604-nvidia50`，上游 `LICENSE` 为 MIT，Copyright (c) 2024 RVC-Boss；原文保留在 `licenses/GPT-SoVITS-LICENSE.txt`。
- 权重发布源：https://huggingface.co/lj1995/GPT-SoVITS 与官方Windows整合包 https://huggingface.co/lj1995/GPT-SoVITS-windows-package 。本仓库 `model/gpt-sovits-v2pro/` 仅重新分发四个未修改的必要推理权重：`s1v3.ckpt`、`s2Gv2Pro.pth`、Chinese-Roberta-WWM-Ext-Large `pytorch_model.bin`、chinese-hubert-base `pytorch_model.bin`。它们是上游预训练基础模型，**不是本项目训练/微调的自有模型**。
- 使用方式：v2Pro零样本 TTS；调用上游 `/tts` HTTP API，参考文本日语 `prompt_lang=ja`，按台词使用 `text_lang=ja/zh/en`。本项目未修改 GPT-SoVITS 模型结构或基础权重。
- 上游重点致谢/模型来源：https://github.com/RVC-Boss/GPT-SoVITS#credits ；上游 README 的 Credits/pretrained models 列出 VITS、SoundStorm、ContentVec、HiFi-GAN、Chinese Speech Pretrain、Chinese-Roberta-WWM-Ext-Large、BigVGAN、PaddleSpeech、g2pW、split-lang 等。各组件版权和许可证以各自上游为准；本仓库不打包这些项目完整源代码或运行时。

## 2. tridkx/x4-voice-mod — 公开参考项目，未随仓库再分发其代码

- 项目：https://github.com/tridkx/x4-voice-mod
- 本项目参考的提交：`3b67f67b2b24bdfe040dfdddde04a20b5e1339df`（2026-09-27）。
- 贡献：X4 voice sample 通过 `libraries/sound_library.xml` 的 `<sample start="extensions\...">` 重定向；归档读写 `x4cat.py`、打包格式、`check_extensions.py` 验证思路。
- **许可状态**：检查该提交的根目录未发现 LICENSE/LICENSE.md；因此不能把它称为已明确MIT等开源许可，也不把它的任何文件复制进本仓库。使用者需要另行取得上游；脚本通过本地路径调用其工具，属互操作。若上游权利人认为引用不当，请联系调整。

## 3. KaramachiA217/muvluv-voice-tools — MIT

- 项目：https://github.com/KaramachiA217/muvluv-voice-tools
- 引用提交：`2bbedafcd209e0acd959cdfc98c5507f8f594228`。
- 本地使用：提取/整理角色语音与准备训练语料，产出训练数据与参考音频。MIT许可证原文在 `licenses/muvluv-voice-tools-LICENSE.txt`。
- 本仓库**不包含**该工具源代码、提取后的游戏音频、其第三方解码器二进制或完整语料；只保留三个参考片段供声学条件复现。工具自身更多上游/致谢见其 `THIRD-PARTY-NOTICES.md`（vgmstream、bnnm/vgm-tools、AgeReVerse、RioX/muzhi、GARbro、游戏权利方等），均为其各自权利。

## 4. 语音分析、合成后处理与编码依赖（未在本仓库重分发二进制）

| 项目 | 上游 | 许可证/用途 |
|---|---|---|
| Parselmouth | https://github.com/YannickJadoul/Parselmouth | GPL-3.0；Python绑定，用于Praat基频/操作调用 |
| Praat | https://www.praat.org/ / https://github.com/praat/praat | 上游GPL/开源条款；`to_pitch_ac`、PitchTier与overlap-add重合成 |
| librosa | https://github.com/librosa/librosa | ISC；Round1音高分析（pyin仅辅助，最终限幅用Praat） |
| python-soundfile | https://github.com/bastibe/python-soundfile | BSD-3-Clause；WAV/Ogg读写/能量测量 |
| NumPy | https://numpy.org/ | BSD-3-Clause；数值/数组 |
| FFmpeg | https://ffmpeg.org/ | 外部工具；裁切/编码Ogg Vorbis与ffprobe验证；许可证依构建配置（上游为LGPL/GPL） |
| Xiph.Org libogg/libvorbis | https://xiph.org/ogg/ 、https://xiph.org/vorbis/ | Ogg/Vorbis格式标准及编解码生态，通过FFmpeg使用 |

实际权重/实现版本以生成环境的 GPT-SoVITS v2Pro整合包为准：其运行时包含 `parselmouth 0.4.2`、`librosa 0.9.2`、`soundfile 0.12.1`、`numpy 1.23.4` 等。实验初期的pyworld原型已丢弃，不随代码发布，也不参与v1.2最终结果。

## 5. 数据/角色/游戏权利声明

- **X4: Foundations** 及相关名称/资源属于 EGOSoft 及各自权利人。本仓库不分发X4游戏原版归档；最终模组的归档只包含本项目生成/选择的语音与声音路由差异，其中少量非朗读占位/原声对照使用原版素材（16个每语）。这些游戏衍生材料不因本仓库的MIT代码许可而被授权为可商业再利用。
- **Muv-Luv**、鉴纯夏/鎌純夏及相关角色、原语音、文本属于 âge / 相关权利人。本仓库不包含完整训练语料、全量提取音频或游戏脚本；只保留3个短参考音频及合成后的模型输出。声音克隆/角色语音合成可能受人格权、著作权、合同和平台政策限制，本项目仅作为个人研究/学习记录，不声称获官方许可。
- 本仓库原创源码的MIT许可见 `LICENSE`；上游权重、第三方工具、游戏及角色相关内容不在该MIT授权范围内。如权利方希望移除相关内容，请通过GitHub仓库联系维护者。
