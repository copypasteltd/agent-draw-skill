# 真人笔法 · Studio replay

独立开关，默认关闭。`--real-artist` 与 `--真人笔法` 等价。不是第四种模式。只启用它也会走带压力路径和单色批次的执行器；它复用拟人笔法的核心，但不改写 `humanize`，两者同时打开不会重复执行。三个 `mode` 控制底层取线与最终画稿。

```powershell
py -3.13 -B -X utf8 scripts/draw.py init ../new-work ../art.png --mode balanced --real-artist --seconds 90
py -3.13 -B -X utf8 scripts/draw.py preview ../new-work
# Review the actual run ID before rendering
py -3.13 -B -X utf8 scripts/draw.py render ../new-work --reviewed r0001
```

编辑已有工程的根计划时保留其余字段，变更后重新试绘。以下仅是片段：

```json
{
  "real_artist": true,
  "studio": {
    "palette": true, "rotation": true, "revisions": 3,
    "angle_limit": 26, "rough_opacity": 0.17, "side": "left"
  }
}
```

## 创作意图与检查

1. 先按 [拟人笔法](humanize.md) 写好主体、部件、色票、握点和遮挡顺序。用草稿搭体块，先画重要锚点再描主线。没有明确分区的自动回退只适用于试片。
2. 草图覆盖：结构线逐渐变浅，正式勾线时保留淡草稿。墨线附近额外压淡底稿，未完成处留参考；完成勾线前检查干净线稿，平涂不带草稿。独立草图仍保存正常可见强度。
3. 修改：长而具有造型意义的线可在落笔前试一遍，保存局部像素，撤销后再画接受线。revisions 是上限 0–8，不是硬凑次数；0 禁用。没有合适的笔、画面很短或处于边缘时会减少次数。真实像素回退并不证明原作者曾撤销。
4. 颜色：调色时预留无新增落笔的帧。色轮按实际色票在 HSV 空间移动，展示前后色和历史。部分明暗批次在下层取样后再选色。取色标记不改变画面，重要调色慢一点，短批次直接切换。小块可用单色桶，大块仍分笔。纹理恢复不是单色绘制，因此收起色轮。
5. 视口：选择成组长线或着色动作，根据方向旋转和回正。避免旋转与试笔抢焦点。转动只影响显示，不改变母版、色层或成稿；采用同一仿射矩阵定位光标。angle_limit 0–105 度，实际建议 15–32 度，0 关闭；不可照搬原速直播的大角度频繁翻转。
6. palette 控制面板和取色圈，side 可填 left 或 right。根据主体留白选择，挡脸时换边。rough_opacity 范围 0.04–0.45。rotation 关闭后仍保留原镜头和重试特写。工作台是程序绘制的独立界面，不是原软件截图。

## 验收

除原先的结构、草稿、线稿和分层图，必须读本轮 studio.json 和检查 studio-review.jpg。日志的 start_s、end_s、undo_s、retry_end_s 为成片秒数，start、end 是阶段内比例。检查排序、试笔的 restored_pixels、选色与下一批笔触、旋转复位、空白首帧和干净尾帧。检查实际成片中对应秒数，勿以预览代替成片。旧计划缺这些选项时不改变渲染。

## English

`--real-artist` is an optional studio replay built on the staged brush engine. It can accompany any mode. It shows reversible test strokes, fading and local draft suppression, selected pigment and recent swatches, color sampling and view rotation. It models a plausible session, not the artist’s original actions. `studio.json` and `studio-review.jpg` supplement the usual preview. Recheck the encoded video around the recorded events.
