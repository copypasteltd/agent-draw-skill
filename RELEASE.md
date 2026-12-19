# Agent Draw 1.2.0 · 真人笔法 / Studio replay

[安装与使用 / Installation](https://github.com/copypasteltd/agent-draw-skill/blob/v1.2.0/readme.md) · [工作台配置 / Studio settings](https://github.com/copypasteltd/agent-draw-skill/blob/v1.2.0/references/studio.md)

## 新功能

- 使用 `--real-artist` 或 `--真人笔法` 开启，旧工程默认关闭。可配合精确复刻、平衡和扩散重绘，不必另外传 `--humanize`。
- 试笔后撤回局部墨迹再重画；先压淡草稿，在勾线附近局部减淡，平涂前隐藏。
- 显示实际色票、历史颜色和 HSV 调色过程；部分阴影从前一色层取样。画布随笔路旋转，收尾时回正并隐藏面板。
- 试绘后检查 `studio-review.jpg` 和 `studio.json`。次数是上限，短片或没有合适长线时会减少试笔。这些动作是模拟，不代表原作者的真实操作。

## What changed

- Opt into `--real-artist` with any base mode. Existing plans keep their previous behavior. `--humanize` is optional.
- Try a stroke, undo its local changes and redraw. Faint pencil guides remain visible until the ink is ready.
- Review palette history, HSV changes, sampling and canvas rotation. The finished shot returns upright without overlays.
- Inspect the simulated operation log and review sheet. The revision budget is a cap, not a guaranteed count.

## 安装包 / Assets

下载 `agent-draw-v1.2.0.zip` 与 `SHA256SUMS.txt`。备份旧版本后整目录安装，保留自己的绘画工程。

Download the skill ZIP and checksum. Back up your old installation and extract the full skill folder. Keep your projects separate. Python 3.13, the Python requirements, FFmpeg and FFprobe are not bundled.
