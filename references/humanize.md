# 拟人笔法 · Humanized brushwork

## 开关和适用范围

- CLI：`init <project> <image> --humanize`，中文别名 `--拟人笔法`。已有工程只要在工程 plan.json 中设置 `"humanize": true`，再出一轮预览即可；关闭改为 false。不要改已验收的 runs 快照。
- 默认关闭，旧计划缺字段视为 false。与 `--mode` 正交：exact 和 balanced 采用各自轮廓偏好与母版收尾，diffusion 用变宽矢量提线和可选重绘收尾。启用后改由同一套层级重排、笔尖回放和着色调度执行，不能期待和旧渲染逐帧相同。
- 最适合有清晰主体、分色和轮廓的插画。厚涂上的微纹、纸纹、细发丝和反光保留给最后的纹理恢复。没有读心或复原真实历史笔压的能力。

## 交给 Agent 的规划步骤

1. 看图后列出第一、第二主体、道具和场景。遮挡看 regions 的绘制先后；时间先后看 parts、after 和 order；颜色看 (subject, material)。三者不要混为同一份位置表。
2. 在同一主体内先标记 body 大形，contact 交接（握点、悬挂点、关节），再标记 ornament 装饰。独立物件用自己的 subject，role 设 prop；环境用 background，放在最后。眼睛内部线一般是结构或细节，不应取代整个头部轮廓。
3. 使用完整曲线给 guides 和 loose 定位。父子先后只写必要依赖，例如手指→花茎→花瓣、翼骨→挂点→晶石。勿让每个部件都等待上一个部件全部细节，这会阻塞主体大形。
4. 材质一致的区域复用 ID：同一人的脸、耳、手可共享 skin。不要让晶石、枝条、天空共用一个区域。不要把同一布料的暗褶或同一头发的背光误当作另一种底色。先查看 underpaint.png：同材质暗影在此阶段必须消失。颜色不一样的饰物拆成独立可见色岛。跨主体同色也不合并任务。
5. 手设颜色用 #RRGGBB。省略时从去墨后的材质区域估色。同一主体、同一材质不可声明冲突底色；局部 shadow、deep、light 可单独指定。相同材质不要求画面中相连。
6. 试绘时检查 20%–30% 的主体可读性、underpaint 纯色面、第一影和二影、最后 texture 的过渡。在镜头里确认当前任务可见。宁可换色后再回补，也不要把阴影和高光提前印到平涂层。

## 字段示例 · Edit the project plan, not the skill template

下面是覆盖 plan.json 部分字段的例子。坐标仅示意；实际必须看图重做。
```json
{
  "humanize": true,
  "basis": [1000,1400],
  "regions": [
    {"name":"skirt","poly":[260,720,690,720,880,1320,80,1320]},
    {"name":"bodice","box":[310,320,650,800]},
    {"name":"hand","ellipse":[505,490,638,672]},
    {"name":"pin","ellipse":[385,475,431,518]}
  ],
  "parts": [
    {"name":"bodice","subject":"girl","role":"body","material":"silk","base":"#C34F4E","shadow":"#873D43"},
    {"name":"skirt","subject":"girl","role":"body","material":"silk","deep":"#5A2F37","light":"#E78167"},
    {"name":"hand","subject":"girl","role":"contact","material":"skin","base":"#F8C59E"},
    {"name":"pin","subject":"girl","role":"ornament","material":"gold","after":["bodice"]},
    {"name":"rest","subject":"room","role":"background","material":"wall"}
  ]
}
```

有 parts 时每个命名区域必须列一次，rest 可省略。subject 出现顺序决定主体先后；跨主体 after 引用先列的主体。同一主体不能依赖更晚的角色类型，禁止循环。未画区域、空分区、非法颜色会报错。空 parts 或空 regions 只用于快速预览，不能宣称自动识别人体。正式制作须检查 proof.json 的 automatic。

## 复核与回放

- 逐组勾线：contour → contact → structure → detail → ornament，显式依赖优先。共享轮廓只绘一次。按弧长、转折和笔径安排笔速，提笔留空。
- 底色、首影、深影、亮部各自分批。在同一层内同帧不允许选两种前景色，跨越阶段时会预留换色间隙。画笔透明度、已有底色、抗锯齿、缩放和视频压缩仍可让输出像素呈现多种 RGB。
- 超短片不足以分开所有批次会停止。延长 seconds、增加 fps 或按真实材质合并色票再 preview。阴影时间窗内部按 64% / 36% 分配首影与深影。
- 避免把色层与高频细节混淆：最后的 texture 阶段使用局部蒙版恢复选定完成稿，允许多色；不是普通平涂。
- `events.json`：阶段、主体、部件、色票、工具、提笔、起止时间与样本范围。`motion.npz`：阶段 0–7 的路径与时间，3–6 为颜料阶段，不能与旧模式的编号混用。
- `palette.json`：检查分区色票。`underpaint.png` 不含墨线，`flat.png` 为墨线叠底后的可见平涂。随后检查 `shadow.png`、`deep.png`、`light.png` 和 `finish.png`。
- `process.json`：核查 ink_mismatch、mixed_frames、color_errors、outside、missed。`audit/report.json` 检验成片及尾帧，不能代替美术检查。

## English summary

Use `--humanize` on init or set `humanize: true` in the project plan. Keep the three existing mode names. Regions specify occlusion; parts define subject, role, material and optional prerequisites. Use a shared material for a shared base. Provide one entry per named region and use #RRGGBB overrides as needed. Review the color fields without ink, then check the action log and the final audit. A finishing texture pass can carry several colors. Empty annotations are for quick tests only.
