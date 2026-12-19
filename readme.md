# Agent Draw · 从插画重建手绘过程

## 两部完整绘制过程 · Two full-length loops

| 横版示例 · Landscape example | 竖版示例 · Portrait example |
|:---:|:---:|
| ![横版示例从白纸到定格 / Landscape full speedpaint](docs/gallery/landscape.gif) | ![竖版示例从白纸到定格 / Portrait full speedpaint](docs/gallery/portrait.gif) |
| 横幅 · Landscape · [GIF ↗](docs/gallery/landscape.gif) | 竖幅 · Portrait · [GIF ↗](docs/gallery/portrait.gif) |
| ![横版成品 / Landscape finish](docs/gallery/landscape-12.jpg) | ![竖版成品 / Portrait finish](docs/gallery/portrait-12.jpg) |

两段动图与下方 24 张截图均来自此前完成的两部作品。每段完整保留 90 秒，缩为 360 帧、4 fps、无声循环。点击静帧查看原尺寸。新版净线效果见下方左右对照。

These GIFs and 24 stills come from the two original productions, before the engine update. Each silent loop spans the full 90 seconds at 4 fps (360 frames). Open a still for the original frame size. The side-by-side ink comparisons below show the updated engine.

## 真人笔法 · Studio replay · v1.2.0

[**下载技能包 / Download ZIP**](https://github.com/copypasteltd/agent-draw-skill/releases/download/v1.2.0/agent-draw-v1.2.0.zip) · [SHA-256](https://github.com/copypasteltd/agent-draw-skill/releases/download/v1.2.0/SHA256SUMS.txt) · [发布说明 / Release notes](https://github.com/copypasteltd/agent-draw-skill/releases/tag/v1.2.0)

使用 `--real-artist` 或 `--真人笔法` 开启试笔、局部撤回重画、分段淡稿、吸管取色、HSV 调色和画布转正。默认关闭，三种基础模式均可用；不必同时指定 `--humanize`。这些动作是根据画稿模拟的创作流程，不是原画师的录屏。

Add `--real-artist` to any mode for reversible trial strokes, progressive draft opacity, color sampling, a live HSV picker and canvas rotation. It is off by default and works without `--humanize`. This is a simulated workflow, not a recording of the original artist.

```text
/agent-draw 平衡模式，开启真人笔法，左侧显示色轮，画布转角不超过 25 度，最多撤回两次。
/agent-draw Enable studio replay with a right-side picker, up to two revisions and a 25-degree rotation limit.
```

[配置与复核 · Studio settings](references/studio.md)

## 拟人笔法 · Humanized brushwork · v1.1.0

[角色与色票配置 / Humanized brushwork guide](references/humanize.md)

在三种模式上单独打开 `--humanize` 或 `--拟人笔法`。默认关闭。先画主体大形和握持关系，再画内部线、装饰与背景。底色、首影、深影、亮部各自选色；普通着色同一帧最多一种前景颜料。最后才按区域恢复纹理。

Enable `--humanize` independently of the three existing modes. It is off by default. Draw the subject and contacts before ornaments. Flats, shadows, deep accents and highlights each use explicit swatches. A paint frame uses at most one foreground pigment; the final texture pass is separate.

![拟人笔法的平涂、阴影与亮部实测 / Humanized coat comparison](docs/gallery/humanized.jpg)

这幅测试图中，人物结构先于缎带，握点先于花朵。裙摆和褶面共用同一底色。上方两段历史动图保留用于对照，不代表打开开关后的效果。

In this test, the figure precedes the ribbon, the grip precedes the flower, and the folds share one base pigment. The two opening loops are historical examples with the switch off.

```text
/agent-draw 开启拟人笔法，用平衡模式画完人物再画道具。裙子只铺一种红，再换色刻画衣褶。
/agent-draw Enable humanized brushwork. Block in each material with one color before shading.
```

在已有工程中设置 `"humanize": true` 并重新试绘。`parts` 对象列表与 `regions` 分开管理；缺少标注时只是轮廓和调色板回退，不能替代针对本图的规划。

Set `humanize` to `true` in an existing project and make a new preview. Keep `parts` separate from occlusion masks in `regions`. Unannotated images fall back to geometric and palette heuristics.

## 芙兰朵露 · Flandre Scarlet

| 平衡模式 · Balanced | 成品与对照 · Finished work |
|:---:|:---:|
| ![芙兰朵露 90 秒全程 / Full 90-second balanced loop](docs/gallery/flandre-balanced.gif) | ![精确、平衡、扩散 / Exact, balanced, diffusion](docs/gallery/flandre-finish.jpg) |

**同一张图，三种绘制过程。** 下图从左至右为精确复刻、平衡、扩散重绘。放大看帽檐、手指和玫瑰。精确和平衡以同一张母版收尾，主要区别在中途的线条与铺色。

**Same artwork, three processes.** Left to right: exact, balanced and diffusion. Compare the bonnet, fingers and rose. Exact and balanced end on the same master. Watch the intermediate lines and color rhythm.

![芙兰朵露线稿对照 / Flandre line comparison](docs/gallery/flandre-line.jpg)

| 模式 / Mode | 适用与取舍 | When to use |
|---|---|---|
| 精确复刻 `exact` | 初版提线、时间图与原画定格。保留细节，也可能保留纸纹。 | Original raster sequence and source hold. Keeps fine texture and possible speckles. |
| **平衡 `balanced`** | **新工程默认**。沿用初版轮廓，压制弱边和碎点，转折放慢，区域内连续铺色。 | **Default for new projects.** Preserve contours, filter fine noise and sweep through each region continuously. |
| 扩散重绘 `diffusion` | 保留上一代变宽笔刷、切线拼接与桶填。适合明显的重绘效果，局部可能弯折或跳色。 | Variable-width strokes and bucket fills. Expect stylized joins and occasional abrupt fills. This label refers to the drawing method, with no generative diffusion model. |

### 铺色节奏 · Flat-color pacing

同一张母版、同一构图和运镜，测量 40–57 秒内 509 对相邻帧。两片均为恒定 30 fps。下表只反映这次案例，运镜也会影响帧差。

Same source, framing and camera. Both encodes run at a steady 30 fps. The measurements cover 509 frame pairs from 40 to 57 seconds. Camera motion affects these figures.

| 指标 / Metric | 扩散 / Diffusion | 平衡 / Balanced |
|---|---:|---:|
| 低变化帧对 / Low-change pairs | 214 | 2 |
| 最长连续低变化 / Longest quiet stretch | 1.33 s | 0.067 s |
| 大面积突变 / Large color jumps | 14 | 0 |

[测量脚本 / Measurement tool](tools/cadence.py) · `py -3.13 -B tools/cadence.py demo.mp4 --start 40 --end 57`

长边缩到 384 后，RGB 平均绝对差小于 0.1 算低变化。至少 5% 的像素变化达 20 且任一通道全图均值变化达 2 时算跳色。

At a 384 px long edge, low change means RGB MAE below 0.1 on a 0–255 scale. A jump requires at least 5% of pixels with MAE ≥20 and a mean shift ≥2 in any full-frame channel.

**一张图，一段可回放的绘画过程。** 从白纸开始，设计辅助线、草稿与局部特写，让笔尖沿轮廓走完，再按区域填色和精修。

**One illustration, a replayable drawing sequence.** Plan the construction and close-ups, trace clean contours, then build color and texture in regional passes. The sequence is inferred from the artwork. A flattened image cannot reveal the artist’s original history or tablet pressure.

[技能说明 / Skill](SKILL.md) · [绘制计划 / Plan](references/plan.md) · [运行指南 / CLI](references/run.md) · [绘画方法 / Art direction](references/art.md)

[源码 / Source](https://github.com/copypasteltd/agent-draw-skill) · [正式版本 / Release v1.2.0](https://github.com/copypasteltd/agent-draw-skill/releases/tag/v1.2.0)

## 安装与加载 · Install and load

**已经能看到 `/agent-draw`？** 直接上传图片并发送下面的指令。首次使用先做 12 秒试片，再按需要改为 90 秒。

**Already have `/agent-draw`?** Attach an illustration and send one of these prompts. Start with a short sample before a full render.

```text
/agent-draw 把这张图做成 12 秒静音试片，保持构图，先看净线和草图。
/agent-draw 保留纸张质感，人物先于背景，使用平衡模式制作 90 秒配乐视频。
/agent-draw Extract clean line art only. Keep the fine hair strands.
/agent-draw Create a 90-second speedpaint with music. Zoom in on the eyes, then return to the full composition.
```

### 1. 获取文件 · Get the files

下载 v1.2.0 的 ZIP 和 SHA256SUMS.txt，在同一空目录打开 PowerShell。选择以下一种方法。

Download the v1.2.0 ZIP and SHA256SUMS.txt into an empty directory. Open PowerShell there and choose one method.

**安装包 / Release archive**

```powershell
$zip = 'agent-draw-v1.2.0.zip'
$expected = ((Get-Content -LiteralPath './SHA256SUMS.txt' -Raw) -split '\s+')[0]
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) { throw 'Checksum mismatch' }
if (Test-Path './agent-draw') { throw 'Choose an empty directory' }
Expand-Archive -LiteralPath $zip -DestinationPath .
$skill = (Resolve-Path ./agent-draw).Path
$draw = Join-Path $skill 'scripts/draw.py'
```

**或克隆源码 / Or clone the tagged source**

```powershell
git clone --branch v1.2.0 --depth 1 https://github.com/copypasteltd/agent-draw-skill.git agent-draw
$skill = (Resolve-Path ./agent-draw).Path
$draw = Join-Path $skill 'scripts/draw.py'
```

### 2. 安装依赖 · Prepare the runtime

Windows 实测环境为 64 位 Python 3.13、FFmpeg 和 FFprobe。将两个可执行文件加入 PATH，确保 FFmpeg 支持 libx264 和 AAC。首次安装需要网络，处理已有图片时可以离线运行。安装包不含 Python、FFmpeg 或第三方库。

Tested on native Windows with 64-bit Python 3.13. Put FFmpeg and FFprobe on PATH with libx264 and AAC available. Initial dependency installation requires network access. The runtime and Python packages are separate from the ZIP.

```powershell
py -3.13 -V
Get-Command ffmpeg, ffprobe
py -3.13 -m pip install --user -r (Join-Path $skill 'scripts/requirements.txt')
py -3.13 -B -X utf8 $draw doctor
```

若已有独立依赖目录，在运行前设置 `$env:AGENT_DRAW_DEPS` 指向它，可跳过重复安装。`doctor` 输出 `OK` 表示命令行环境可用。确保启动宿主的进程能访问同一套 Python、环境变量和 PATH。

For an existing dependency directory, set `$env:AGENT_DRAW_DEPS` to that directory and skip reinstallation. `doctor` should print `OK`. Launch the host with the same Python environment, variables and PATH.

### 3. 加载到 DeepSeek Harness · Load in DeepSeek Harness

使用当前配置的技能管理器导入完整技能文件夹，或在能访问 `DSH_HOME` 的 PowerShell 中按下方手动安装。只使用命令行的用户可直接跳至第 4 步。

Import the complete folder through the skill manager if available, or copy it to the active profile with the following commands. CLI users can skip to step 4.

```powershell
if (-not $env:DSH_HOME) { throw 'Set DSH_HOME to your active DSH profile directory first' }
$skills = Join-Path $env:DSH_HOME 'skills'
$dest = Join-Path $skills 'agent-draw'
if (Test-Path $dest) { throw 'Existing installation. Back it up outside skills before upgrading.' }
New-Item -ItemType Directory -Force -Path $skills | Out-Null
Copy-Item -LiteralPath $skill -Destination $dest -Recurse
Test-Path (Join-Path $dest 'SKILL.md')
$draw = Join-Path $dest 'scripts/draw.py'
py -3.13 -B -X utf8 $draw doctor
```

在新会话输入 `/agent-draw`，确认技能列表能找到它。上传一张图，发送“只输出线稿”检查脚本能否调用。升级时先把旧目录移到扫描目录之外备份，保留用户工程，再放入新版本。

Open a new session, check that `/agent-draw` is listed and test it with an attached image and a line-only request. For upgrades, move the old skill outside the scanned directory as a backup and keep your projects separate.

### 4. 独立命令行 · Standalone CLI

在同一个 PowerShell 窗口，将原图放在当前目录并命名为 `art.png`。已有源码仓库时，在仓库根目录设置 `$draw = (Resolve-Path ./scripts/draw.py).Path`，使用独立工作目录。

Keep the same PowerShell session and place `art.png` in your working directory. For a repository checkout, resolve `$draw = (Resolve-Path ./scripts/draw.py).Path` at its root, then switch to a separate working directory.

```powershell
py -3.13 -B -X utf8 $draw init ./demo ./art.png --mode balanced --seconds 12 --long-edge 720 --silent
py -3.13 -B -X utf8 $draw preview ./demo
Invoke-Item ./demo/runs/r0001/preview.jpg
# 检查后渲染 / Render only after reviewing this run
py -3.13 -B -X utf8 $draw render ./demo --reviewed r0001
Invoke-Item ./demo/runs/r0001/drawing.mp4
```

`demo` 应为新目录。默认 90 秒、30 fps、长边 1536 像素，自动生成器乐。单独提线可在初始化后运行 `py -3.13 -B $draw line ./demo`。每次提线或试绘都会产生新编号，渲染时使用实际检查过的预览编号。

Use a new project name. Defaults are 90 seconds, 30 fps, a 1536-pixel long edge and a generated score. For ink only, run `py -3.13 -B $draw line ./demo` after initialization. Each line or preview command allocates a new run. Render the exact preview ID you inspected.

| 需求 / Goal | 操作 / Action |
|---|---|
| 真人笔法 / Studio replay | `--real-artist` · `--真人笔法` · `"real_artist": true` |
| 拟人笔法 / Humanized brushwork | `--humanize` · `--拟人笔法` · `"humanize": true` |
| 保留纹理 / Retain texture | `--mode exact` 或 / or `--mode balanced` |
| 纸纹或柔边 / Grain or soft edges | `--style paper` 或 / or `--style soft` |
| 自带音乐 / Own music | `--audio ./music.wav`，PCM WAV 与视频等长 / match the video duration |
| 调整镜头或笔顺 / Adjust shots or strokes | 修改 `demo/plan.json` 后重新试绘 / edit the plan and preview again |
| 查看结果 / Review | `runs/rNNNN/finish.png` · `drawing.mp4` · `audit/contact.jpg` · `audit/report.json` |

### 排错 · Troubleshooting

- **找不到技能 / Missing skill** — 确认路径为 `skills/agent-draw/SKILL.md`，检查是否多套了一层目录。Check the active profile and remove any extra nesting.
- **缺少模块 / Missing module** — 用 `py -3.13 -m pip` 为同一解释器安装依赖，在宿主环境重跑 `doctor`。Install into the same interpreter and rerun `doctor` from the host environment.
- **找不到 FFmpeg / Missing FFmpeg** — 用 `Get-Command ffmpeg, ffprobe` 检查，修改 PATH 后重启宿主。Restart the host after changing PATH.
- **计划已变 / Plan changed** — 重新 `preview`，查看新图后更新 `--reviewed`。Review the new preview and pass its run ID.

快速命令行示例按几何轮廓和颜色分组。正式作品建议让 Agent 针对图片补全结构、分区与镜头。Quick CLI runs use geometry and palette fallbacks. For a finished piece, have the agent plan the construction, regions and camera for that image.

### 验收 · Review

精确和平衡使用时间图，按部位检查连续性。扩散模式额外检查 `process.json` 的 `ink_mismatch` 和 `missed`。三种模式都要查看预览及成片联系表。

Inspect continuity for exact and balanced time maps. Diffusion additionally checks ink replay and paint coverage. Review the preview and encoded contact sheet in all modes.

开启拟人笔法时另看 `events.json`、`palette.json`、`underpaint.png` 和 `deep.png`。若帧数不够逐色绘制，增加时长或帧率，不把多色挤进一帧。

With the switch on, inspect the event log, swatches, underpainting and second shadows. Increase duration or fps if there are fewer frames than pigment batches.

## 扩散重绘的笔刷 · Diffusion brush mechanics

| 步骤 / Pass | 中文 | English |
|---|---|---|
| 结构 / Layout | 按构图设计动态线、主轮廓和遮挡关系。 | Author gesture lines, silhouettes and overlaps for this composition. |
| 净线 / Ink | 筛除短小弱边，沿切线合并断段，变径笔尖逐段绘制。 | Filter weak fragments, join aligned endpoints and draw tapered strokes. |
| 运笔 / Motion | 优先在同区就近接笔，弯折处减速，提笔时隐藏光标。 | Prefer nearby strokes, slow at turns and hide the cursor during lifts. |
| 平涂 / Flats | 连通区域可以桶填，剩余部分用限定在分区内的笔触补齐。 | Flood connected areas and touch up the remaining pixels with clipped brushes. |
| 明暗 / Light | 分开阴影形状、柔光和细节，沿局部明暗走向运笔。 | Separate cel shadows, ambient light and detail passes. Follow local gradients. |
| 定格 / Hold | 保持已画完的画布。验收参照本轮选定的目标。 | Hold the painted canvas. Audit the encode against the selected finish. |

### 线稿对照 · Ink comparison

左侧为旧版，右侧为新版。纸纹与浅色投影不应成为密集的灰点。放大观察眼睫和花蕊，净线也会简化部分细节。

Left is the previous engine, right is the current one. Watch the grain and pale shadows. Inspect lashes and stamens at full size because cleanup can also simplify intentional marks.

![横版净线对照 / Landscape ink before and after](docs/gallery/landscape-lines.png)

![竖版净线对照 / Portrait ink before and after](docs/gallery/portrait-lines.png)

墨量 ≥ 40/255、八连通面积 1–12 像素的小块数，横图从 1,036 降到 3，竖图从 379 降到 4。只适用于这两张图和此阈值，需同时检查丢线。

At ink coverage ≥ 40/255, isolated 8-connected components of 1–12 pixels fell from 1,036 to 3 on the landscape and from 379 to 4 on the portrait. These are two observations at one threshold. Check for lost detail as well.

## 逐段看 · Frame galleries

横幅先看人物与屏幕中的第二张脸如何错开绘制，竖幅观察头发和花枝的前后关系。

Compare the two faces in the landscape, then look at the overlap between hair and blossoms in the portrait.

### 横版示例 · Landscape example

| 00:06 结构 / Construction | 00:15 草稿 / Sketch | 00:23 发束 / Hair |
|:--:|:--:|:--:|
| ![landscape 00:06 结构 / Construction](docs/gallery/landscape-01.jpg) | ![landscape 00:15 草稿 / Sketch](docs/gallery/landscape-02.jpg) | ![landscape 00:23 发束 / Hair](docs/gallery/landscape-03.jpg) |

| 00:31 衣饰 / Costume | 00:39 线稿 / Ink | 00:45 肤色与头发 / Skin & hair |
|:--:|:--:|:--:|
| ![landscape 00:31 衣饰 / Costume](docs/gallery/landscape-04.jpg) | ![landscape 00:39 线稿 / Ink](docs/gallery/landscape-05.jpg) | ![landscape 00:45 肤色与头发 / Skin & hair](docs/gallery/landscape-06.jpg) |

| 00:51 服装 / Fabrics | 00:57 平涂 / Flats | 01:06 明暗 / Shading |
|:--:|:--:|:--:|
| ![landscape 00:51 服装 / Fabrics](docs/gallery/landscape-07.jpg) | ![landscape 00:57 平涂 / Flats](docs/gallery/landscape-08.jpg) | ![landscape 01:06 明暗 / Shading](docs/gallery/landscape-09.jpg) |

| 01:14 精修 / Details | 01:21 场景 / Scene | 01:29 定格 / Hold |
|:--:|:--:|:--:|
| ![landscape 01:14 精修 / Details](docs/gallery/landscape-10.jpg) | ![landscape 01:21 场景 / Scene](docs/gallery/landscape-11.jpg) | ![landscape 01:29 定格 / Hold](docs/gallery/landscape-12.jpg) |

### 竖版示例 · Portrait example

| 00:06 结构 / Construction | 00:15 草稿 / Sketch | 00:23 发束 / Hair |
|:--:|:--:|:--:|
| ![portrait 00:06 结构 / Construction](docs/gallery/portrait-01.jpg) | ![portrait 00:15 草稿 / Sketch](docs/gallery/portrait-02.jpg) | ![portrait 00:23 发束 / Hair](docs/gallery/portrait-03.jpg) |

| 00:31 衣饰 / Costume | 00:39 线稿 / Ink | 00:45 肤色与头发 / Skin & hair |
|:--:|:--:|:--:|
| ![portrait 00:31 衣饰 / Costume](docs/gallery/portrait-04.jpg) | ![portrait 00:39 线稿 / Ink](docs/gallery/portrait-05.jpg) | ![portrait 00:45 肤色与头发 / Skin & hair](docs/gallery/portrait-06.jpg) |

| 00:51 服装 / Fabrics | 00:57 平涂 / Flats | 01:06 明暗 / Shading |
|:--:|:--:|:--:|
| ![portrait 00:51 服装 / Fabrics](docs/gallery/portrait-07.jpg) | ![portrait 00:57 平涂 / Flats](docs/gallery/portrait-08.jpg) | ![portrait 01:06 明暗 / Shading](docs/gallery/portrait-09.jpg) |

| 01:14 精修 / Details | 01:21 场景 / Scene | 01:29 定格 / Hold |
|:--:|:--:|:--:|
| ![portrait 01:14 精修 / Details](docs/gallery/portrait-10.jpg) | ![portrait 01:21 场景 / Scene](docs/gallery/portrait-11.jpg) | ![portrait 01:29 定格 / Hold](docs/gallery/portrait-12.jpg) |

## 复现 · Reproduce

`py -3.13 -B -m unittest discover -s tests` · 运行笔触与分区测试。Run the stroke and region tests.

`py -3.13 -B tools/gallery.py --landscape landscape.mp4 --portrait portrait.mp4 --out ../gallery` · 从本地两部 90 秒原片生成图集。Build the gallery from the two original 90-second videos. The repository contains silent previews and stills only.
