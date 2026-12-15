# Agent Draw · 从插画重建手绘过程

**一张图，一段可回放的绘画过程。** 从白纸开始，设计辅助线、草稿与局部特写，让笔尖沿轮廓走完，再按区域填色和精修。

**One illustration, a replayable drawing sequence.** Plan the construction and close-ups, trace clean contours, then build color and texture in regional passes. The sequence is inferred from the artwork. A flattened image cannot reveal the artist’s original history or tablet pressure.

[技能说明 / Skill](SKILL.md) · [绘制计划 / Plan](references/plan.md) · [运行指南 / CLI](references/run.md) · [绘画方法 / Art direction](references/art.md)

## 两部完整绘制过程 · Two full-length loops

| 横版示例 · Landscape example | 竖版示例 · Portrait example |
|:---:|:---:|
| ![横版示例从白纸到定格 / Landscape full speedpaint](docs/gallery/landscape.gif) | ![竖版示例从白纸到定格 / Portrait full speedpaint](docs/gallery/portrait.gif) |
| 横幅 · Landscape · [GIF ↗](docs/gallery/landscape.gif) | 竖幅 · Portrait · [GIF ↗](docs/gallery/portrait.gif) |

两段动图与下方 24 张截图均来自此前完成的两部作品。每段完整保留 90 秒，缩为 360 帧、4 fps、无声循环。点击静帧查看原尺寸。新版净线效果见下方左右对照。

These GIFs and 24 stills come from the two original productions, before the engine update. Each silent loop spans the full 90 seconds at 4 fps (360 frames). Open a still for the original frame size. The side-by-side ink comparisons below show the updated engine.

## 笔触怎么变了 · How the brush works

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

## 上手 · Quick start

在已安装技能的会话上传插画并输入 `/agent-draw 先做干净线稿，人物先于背景，做成 90 秒绘制视频`。新工程默认使用 `redraw`，如需保留母版纹理可指定 `source`。

With the skill installed, attach an illustration and ask `/agent-draw Create a 90-second speedpaint. Ink the subject before the background.` New projects default to `redraw`. Use `source` to paint back the original texture.

### 本地命令 · Local CLI

在仓库根目录执行。需 Python 3.13、FFmpeg 与 FFprobe，含 libx264 和 AAC。示例在仓库外写入工程。已有依赖可跳过安装。

Run from the repository root with Python 3.13 and FFmpeg/FFprobe on PATH, including libx264 and AAC. The project stays outside the repository. Skip installation if dependencies are already available.

```powershell
$env:AGENT_DRAW_DEPS = 'E:/env/agent-draw/py313'
py -3.13 -m pip install --target $env:AGENT_DRAW_DEPS -r scripts/requirements.txt
py -3.13 -B scripts/draw.py doctor
py -3.13 -B scripts/draw.py init ../demo ../art.png --seconds 90 --finish redraw
py -3.13 -B scripts/draw.py preview ../demo
# 先检查 preview.jpg / Inspect the preview before rendering
py -3.13 -B scripts/draw.py render ../demo --reviewed r0001
```

- **定制 / Art direction** · 编辑 `../demo/plan.json` 中的 `guides`、`loose`、`regions`、`order`、`camera`。空白配置仅按轮廓与颜色推断。Edit these fields for meaningful anatomy, grouping and shot choices. Empty lists use geometric and palette fallbacks.
- **风格 / Style** · `--style paper` 用于颗粒纸，`clean` 用于清晰线条，`soft` 用于柔边。Use `paper` for textured stock, `clean` for line art and `soft` for soft edges.
- **声音 / Audio** · 默认生成器乐，`--silent` 静音，`--audio path.wav` 指定等时 PCM WAV。Choose a generated score, silence or a duration-matched WAV.
- **单独提线 / Ink only** · `py -3.13 -B scripts/draw.py line ../demo`。每次试绘会新建编号，渲染时填写实际检查过的编号。Every preview creates a fresh run. Pass its reviewed ID to render.
- **技能安装 / Skill install** · 将 `SKILL.md`、`agents/`、`assets/`、`references/`、`scripts/` 放在技能根目录下的 `agent-draw/`，保留目录结构。Copy these entries together into `agent-draw/` under the host skill directory.

### 验收 · Review

查看各轮 `line-audit.json`、`process.json`、`finish.png`、`drawing.mp4` 与 `audit/contact.jpg`。逐笔回放需与静态墨量一致，四轮上色必须覆盖所有变化像素。请同时检查线条是否自然、光标是否跟手、镜头是否挡住笔尖。

Review those artifacts and `audit/report.json`. The preview checks ink replay and coverage of changed pixels across all four passes. The encoded tail must stay below 4 RGB MAE against the chosen finish. That metric checks compression fidelity. Judge line quality, cursor motion and framing separately.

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
