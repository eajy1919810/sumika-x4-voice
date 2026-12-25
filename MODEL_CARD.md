# Model Card — GPT-SoVITS v2Pro Upstream Weights Used by Sumika X4 Voice

## 模型是什么 / 不是什么

- **是**：上游 GPT-SoVITS `20250606v2pro` 的官方预训练基础推理权重，和一段鉴纯夏日语参考音频条件组合，进行零样本多语言 TTS 的输入模型。
- **不是**：本项目自训练/微调的“鉴纯夏专属检查点”。生成环境中的 `GPT_weights_v2Pro` 和 `SoVITS_weights_v2Pro` 为空；没有训练得到的自定义 `.ckpt`/`.pth`。基础权重没有修改。
- 因此不能把本仓库描述成“发布自研训练模型”。如果你想获得真正针对鉴纯夏微调的模型，需要另行做数据清理、训练与盲听验证；本次已完成的是全量推理、后处理与选择。

## 随仓库分发的未修改上游权重

目录：`model/gpt-sovits-v2pro/`。部署时复制到官方 GPT-SoVITS v2Pro Windows 整合包的 `GPT_SoVITS/pretrained_models/` 对应目录。参考配置：`source/config/sumika_tts.yaml`。

| 角色 | 相对路径 | 字节数 | SHA-256 |
|---|---|---:|---|
| GPT/自回归声学先验 | `s1v3.ckpt` | 155,284,856 | `87133414860ea14ff6620c483a3db5ed07b44be42e2c3fcdad65523a729a745a` |
| SoVITS v2Pro 生成器 | `v2Pro/s2Gv2Pro.pth` | 162,303,657 | `0f8ead815234365edf045c6d86370ed6e4f440e8195be77ff0ea72684ad406a5` |
| BERT文本特征 | `chinese-roberta-wwm-ext-large/pytorch_model.bin` | 651,225,145 | `e53a693acc59ace251d143d068096ae0d7b79e4b1b503fa84c9dcf576448c1d8` |
| HuBERT语音语义特征 | `chinese-hubert-base/pytorch_model.bin` | 188,811,417 | `24164f129c66499d1346e2aa55f183250c223161ec2770c0da3d3b08cf432d3c` |

合计1,157,625,075字节（约1.08 GiB），用Git LFS保存。`v2Pro/s2Dv2Pro.pth` 是训练用判别器，推理未用，因此未包含；其他v1/v2/v3/v4/ProPlus权重也未包含。

## 来源

- 上游代码与发布：<https://github.com/RVC-Boss/GPT-SoVITS> / <https://github.com/RVC-Boss/GPT-SoVITS/releases/tag/20250606v2pro>（MIT）。
- 权重枢纽：<https://huggingface.co/lj1995/GPT-SoVITS>；官方 Windows 整合包：<https://huggingface.co/lj1995/GPT-SoVITS-windows-package>。
- 上游 README 的模型/致谢列表包括 Chinese-Roberta-WWM-Ext-Large（hfl）、Chinese Speech Pretrain/ContentVec、BigVGAN、VITS、SoundStorm、HiFi-GAN等；这些项目的版权/许可归各自作者。本仓库不改变它们。
- 本仓库只重新分发了实际加载的四个原始文件，其他运行时/模型裁掉不放入Git。

## 推理配方

- 架构：GPT-SoVITS v2Pro，FP16 CUDA，参考语言 `ja`，输出文字语言 `ja`/`zh`/`en`。
- 基础参数（v1.1长句与Round1基线）：`config/sumika_defaults.json`，平静参考 `sumika_ref.wav`（7.78s）。
- v1.2短台词：所有2,861个共同短句换用问句参考 `sumika_0047.wav`（4.43s），`seed=20251225`、`temperature=0.85`、`top_k=15`、`top_p=1.0`、`speed_factor=1.0`；`10002`页用`cut0`，其他页`cut5`。
- 每个采样先裁首尾静音，FFmpeg libvorbis `-q:a 3` 编码为单声道44.1kHz Ogg。
- v1.2后处理：对生成与同句官方X4原声的尾音相对斜率做比较；触发且Praat压尾后在交付Ogg上实测达标才替换，否则回退问句原音。固定规则和阈值见 `source/x4-mods/prosody-lab/tail_pitch_guard.py`。最多8半音平滑下弯、Praat overlap-add重合成、RMS匹配。

## 数据与评估边界

- 项目本地曾整理3,909条角色语料用于声纹/参考候选分析，但此仓库不含该语料、游戏音频或完整转写；只附三小段参考音频。
- 没有训练/微调曲线、超参搜索或自报MOS。人工听感仅作为选择政策的定性依据（用户盲听后确定“达标压尾更好、部分改善回退原句”）；全量1,801条自动按该客观标准选取，未逐条重新人工评审。
- 零样本模型在孤立单字/术语可能产生尾音上扬、口音或重音问题；v1.2改善了满足规则的子集，不代表所有台词都达到声优级自然度。
- 仅做个人游戏/学习研究；不得声称是官方产品、真人声优或用于欺骗/冒充。详见根目录免责声明。
