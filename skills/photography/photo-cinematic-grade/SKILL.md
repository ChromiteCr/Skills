---
name: photo-cinematic-grade
description: 把照片调成电影感、青橙色调或胶片感，制作电影剧照卡、前后对比或 .cube LUT。用本地脚本从真实照片渲染候选小样，按摄影者选定的方向导出全尺寸 JPEG 或 PNG。适用于 SDR 照片，不增删主体，不做 RAW 显影、换景、磨皮或冲印校色。
category: photography
version: 0.22.0
status: draft
priority: P2
compatible_agents:
  - claude-code
  - codex
  - cursor
  - codebuddy
  - nestudy
---

# 电影感调色

保留原片，用本地脚本处理像素。先让摄影者看到候选，选定后从同一原片出成片。已指定风格和强度时直接执行相应命令。不要上传照片或用生成式重绘代替调色。

## 开始前

- 只处理摄影者指定且有权使用的文件。确认用途、希望的气氛和必须保真的颜色。新闻、产品、艺术品等需要忠实色彩时，先建议旧配方 `neutral` 或保留原片。
- 只接收单帧、不透明、显示参照 SDR 照片。8 位 RGB 或灰度 JPEG/PNG 有 ICC 时按 EXIF 转正并实际转换到 sRGB。没有 ICC 必须先确认源图确实是 sRGB，才可加 `--assume-srgb`。损坏或冲突的色彩声明不能用这个开关绕过。
- 六个新风格还支持非隔行 RGB16 PNG。带 ICC 时只接受本技能随附的标准 sRGB 配置文件的精确副本。其他 16 位配置文件先用可靠的色彩管理工具另存。上限为 64 MiB、2400 万像素。
- RAW、HEIC、HDR、带透明层或多帧的来源先另存一份支持的 SDR 副本。macOS 上可用 `sips -s format jpeg source.heic --out new-copy.jpg`，先检查目标文件不存在，再确认副本的色彩空间与动态范围。脚本不能识别所有 JPEG 增益图。不能靠重贴标签转换色彩空间。
- 在本技能目录运行。新工作流需要 Python 3.10+、NumPy、Pillow 11+（含 LittleCMS）、OpenCV，中文或指定字体还需要 fontTools。没有运行环境时只交付操作说明，写明未出图。没有可视预览时注明视觉未验收。

## 1. 分析与方向

```bash
python3 scripts/cinegrade.py presets
python3 scripts/cinegrade.py analyze source.jpg
python3 scripts/cinegrade.py sheet source.jpg --output proof-01
```

`analyze` 在标准输出给出亮度分位、动态范围、剪切、色相、饱和度、通道偏移、疑似肤色占比和 2–3 个建议及理由。通道偏移可能来自场景本身。低边缘细节也可能来自平滑背景。结合原图观察焦点、主体和光源，说明调色无法恢复过曝或失焦丢失的细节。

展示 `sheet.png`，用编号说明取舍。原图编号 00。可用 `--looks teal_orange quiet_neutral` 指定 2–3 个不同方向，或用 `--strength 75 --max-edge 960 --seed 7` 调整。默认每幅长边至多 800 px，可设 1–2048，不放大。先缩再调，预览的 QA 只覆盖小样。

| 风格 | 起点 |
|---|---|
| `teal_orange` 青橙 | 冷背景配暖主体，检查脸部和天空 |
| `neon_night` 霓虹夜 | 低调夜景里有彩色灯光，检查阴影细节 |
| `golden_hour` 金色时刻 | 中性或偏冷的逆光画面，检查暖色是否过黄 |
| `print_film_rich` 拷贝片浓郁 | 红棕静物和暖色街景，检查高饱和红色 |
| `pastel_storybook` 粉彩童话 | 柔光、高调画面，检查抬黑和暗部色偏 |
| `quiet_neutral` 素净 | 想保留原来的色彩关系，轻调反差 |

不承诺复刻特定电影或胶片，不由画面推断身份、地点、情绪或动机。摄影者未选定时保留小样，等其选择。若已明确授权代选，说明选择依据。

## 2. 导出

```bash
python3 scripts/cinegrade.py deliver source.jpg --look teal_orange --strength 75 --seed 7 \
  --crop-position 0.4 --bit-depth 16 --output final-01
```

一次读入原图，输出 `render.jpg`（原尺寸、质量 95、4:4:4）、可选的 `render.png`（加 `--bit-depth 16`）、`compare.png`、`card.png`、`grade.cube` 与 `report.json`。各命令使用独立的新目录，父目录须已存在。拒绝原片、已有文件、空目录和链接，不提供覆盖开关。

只要一项时改用下列命令，始终从原片开始。强度为 0–100 整数。0 跳过颜色与空间效果，验证像素恒等时选与输入精度匹配的 PNG。JPEG 重新编码仍有损。

```bash
python3 scripts/cinegrade.py render source.jpg --look teal_orange --strength 75 --format png --output still-01
python3 scripts/cinegrade.py compare source.jpg --look teal_orange --strength 75 --output pair-01
python3 scripts/cinegrade.py card source.jpg --look teal_orange --strength 75 --crop-position 0.4 --output card-01
python3 scripts/cinegrade.py lut source.jpg --look teal_orange --strength 75 --output lut-01
```

- 六个新风格的 `render` 默认强度 100、JPEG。指定 `--format png` 出 RGB8，指定 `--bit-depth 16` 出浮点结果直接量化的 RGB16 PNG。含空间效果的命令可用 `--seed`，默认 0。复用预览的种子和参数。
- `compare` 左原图、右调色，按归一后的原尺寸并排。右幅与同参数 RGB8 PNG 相同。剧照和对比图使用 JPEG 压缩前的像素。
- `card` 的画面约 2.39:1，上下另加深色留边。先看主体再选 `--crop-position`，沿被裁方向从 0（上或左）到 1（下或右），默认居中。只在摄影者提供或确认时加 `--title`（24 字以内）、`--subtitle`（60 字以内），可用 `--font` 指定本地字体。查看成图，检查头顶、灯、杯口等是否被切掉。短边低于 1000 px 时提示尺寸限制。
- `lut` 仅含编码 sRGB 到编码 sRGB 的逐像素颜色变换，固定本张图的肤色键。使用 33³ 立方体、红通道最快和四面体插值。光晕、颗粒、暗角、裁切、抖动和 ICC 转换不进入 LUT。不要直接套在 Log 或 HDR 素材上。

## 3. 验证与交付

1. 同时检查退出码、最终 `report.json` 的 `status` 和 `outputs` 中每个文件的 SHA-256。0 表示生成完成，仍须读 `warnings`。1 表示 LUT 回读超限，保留文件并明确标注 LUT 未通过。2 表示输入或写入错误。写盘失败时保留现场，另用新目录重试。不要仅凭文件存在宣称成功。
2. 结合报告检查高光、暗部、疑似肤色、色带和饱和色。肤色键可能包含木材、猫毛等相近颜色，也可能漏检。无有效候选像素时相应测量为空。色域映射占比高时检查饱和区细节，建议降强度另出一版。给出原图与成片的实际差异，别把数值通过当作审美认可。
3. 交付图片、方向、强度、种子、ICC 处理方式、警告与未验证项。边车默认私用，记录内容散列和光圈、曝光秒数、ISO、焦距白名单，缺失不补。分享前确认是否附带边车，并检查画面内的隐私。成片不复制原 EXIF、GPS、序列号、作者或缩略图。

需给成片加参数带时，把成片与对应报告交给 `photo-exif-frame`。写图注走 `photo-caption-writer`，组照排版走 `photo-series-layout` 或 `photo-spread-composer`，几何海报走 `photo-poster-stylist`。

## 兼容与查阅

- 旧命令 `looks`、`candidates` 和 `neutral`、`warm-muted`、`cool-muted` 的整数渲染、对比及 LUT 契约保留。未指定风格的 `render` 仍为 `warm-muted` 60。旧配方的 16 位导出仅扩展 8 位码值。旧报告沿用 `output` 或 `candidates`。
- 查看 [配方、样张与实测结果](references/look-library.md)、[各阶段的数值依据](references/grading-research.md) 和 [版本记录](CHANGELOG.md)。完整自测运行 `python3 scripts/test_cinegrade.py`。
