# 本地执行与交付

技能根目录取自本次 skill 返回的 resourceBase。下列示例的 `$draw` 指向该目录内的脚本。工作目录为用户约定的项目父目录。每次 PowerShell 调用重新设置变量，或换成绝对路径。

```powershell
$draw = Join-Path $env:DSH_HOME 'skills/agent-draw/scripts/draw.py'
py -3.13 -X utf8 -B $draw doctor
py -3.13 -X utf8 -B $draw init '新作' '参考素材/原图.png' --style clean --seconds 90 --fps 30 --long-edge 1536
```

如使用工作区源码，改用源码下脚本路径。运行库优先从 `AGENT_DRAW_DEPS` 或 `E:/env/speedpaint/py313` 加载，随后用当前解释器。原生 Python 3.13 与 FFmpeg、FFprobe 在 PATH。参考 [依赖清单](../scripts/requirements.txt)。缺少库时报告具体名称，获准安装后使用新目录和 pip --target，并设置 AGENT_DRAW_DEPS。只做线稿无需 FFmpeg。

init 拒绝已有目录。保留原始素材，工程含 source.json、方向归正并白底化的 master.png、plan.json。静音加 `--silent`，使用配乐加 `--audio 路径.wav`，两者互斥。外部音频须为等时 PCM WAV，确认可用范围，禁止默认截断。未指定时由本地合成器按 seed 与 cuts 编曲。相同设定会复用动机，需要新曲时换 seed。

```powershell
py -3.13 -X utf8 -B $draw line '新作'
# 根据母版编辑工程内的 plan.json 后运行
py -3.13 -X utf8 -B $draw preview '新作'
# 查看输出并将编号替换为本次实际检查过的 rNNNN
py -3.13 -X utf8 -B $draw render '新作' --reviewed r0002
# 可选，按当前计划独立重新验收已有视频
py -3.13 -X utf8 -B $draw verify '新作' '新作/runs/r0002/drawing.mp4'
```

每条命令检查退出码，失败先读错误。line、preview、verify 各自新建 runs/rNNNN。只运行 preview 时首轮为 r0001。line 不能直接 render。改稿编辑项目根的 plan.json，再出新预览，不覆盖旧轮次。只在自己创建的工程内运行，不执行用户项目内的 Python 文件。

## 验收

- preview.jpg 来自渲染前，适合检查阶段。structure.png、sketch.png、line.png、flat.png、shadow.png、light.png 为独立快照，ink-alpha.png 是墨量，map.png 是分区叠色，regions.png 对应 regions.json。它们不等同于可逆 PSD。
- 正式输出为该轮 drawing.mp4、可选 score.wav、audit/contact.jpg 与 audit/report.json。独立 verify 在新轮次根目录输出报告。核对 ok、decode、帧数、首帧纸色、声道、时长、RGB 尾帧 MAE 小于 4。部分失败只留 error。
- 从成片抽帧看定位线淡出、睫毛边缘、发丝交叠、背景后置和定格。跳变时先检查是否有过大的 rest 区域、镜头回拉过急或强反光过早出现。视觉问题需改稿重做，不能只凭误差通过。
- 输出为 H.264 YUV420P，音轨可选 AAC 48 kHz 立体声。程序按原比例取偶数尺寸，线稿独立导出按原尺寸，视频过程图长边最多 1800，定格来自所选完成稿。大图先用较短测试，超高分辨率留意细节和内存。

## 切换与复测

在 init 时指定 `--mode exact`、`--mode balanced` 或 `--mode diffusion`。默认平衡。旧命令只给 `--finish source` 等价精确复刻，只给 `--finish redraw` 等价扩散重绘。重新 preview 后再 render，之前版本的预览不能直接混用。按 process.json 区分时间图和变宽笔刷的检查项。

## v1.1.0

在 init 命令末尾添加 `--humanize` 或 `--拟人笔法`。已有工程编辑 `humanize` 再预览。具体步骤、短片帧预算与验收依据见 [拟人笔法](humanize.md)。

## 真人笔法

选择 `--real-artist` 或 `--真人笔法`，单独或与 `--humanize` 组合。查看 [真人笔法与验收](studio.md)。
