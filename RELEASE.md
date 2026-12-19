# Agent Draw 1.1.0 · 拟人笔法 / Humanized brushwork

[安装与加载 / Install](https://github.com/copypasteltd/agent-draw-skill/blob/v1.1.0/readme.md) · [计划字段 / Planning](https://github.com/copypasteltd/agent-draw-skill/blob/v1.1.0/references/humanize.md)

- 新增独立开关 `--humanize` / `--拟人笔法`。默认关闭，保留精确、平衡、扩散三种模式。
- 主体优先勾线、接触与装饰依赖、材质共用底色、单色换笔、首影与深影分开、局部精修。
- 新增可审阅的事件、调色板、无墨平涂稿和颜料回放验收。自动规划不等于识别真实物体；正式作品请按图配置 parts。

Enable `--humanize` on any of the three modes. Existing plans remain opt-in. Draw subject groups and their dependencies before decorations, paint one pigment per batch, and review the action log, underpainting, two shade passes and highlights. The final texture pass is separate.

Download **agent-draw-v1.1.0.zip** and **SHA256SUMS.txt**. The skill ZIP excludes examples, third-party assets and dependencies. Requires Python 3.13, the packages in scripts/requirements.txt, FFmpeg and FFprobe.
