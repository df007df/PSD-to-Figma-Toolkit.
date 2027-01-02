# OpenPencil .fig 出口（本地扩展）

## 可选的剪贴图层像素备份

`export-fig --include-clipping-sources` 会额外提取可读取的像素和智能对象**图层预览像素**，并放入 FIG 的默认隐藏备份组；原可见合成不变。备份不是 Photoshop 智能对象的原始内嵌文件，不包含剪贴关系、蒙版、透明度、混合模式或图层效果，不支持所有类型，也不是可直接编辑的剪贴组；启用备份组之前需自行重建遮罩并处理重复画面。文件大小和内存使用可能显著增加，因此默认关闭。若使用 `--prepared`，必须在 `prepare` 阶段也启用同名选项；原有剪贴警告仍保留。

本源码副本基于 MIT 许可的上游 PSD-to-Figma-Toolkit，提交 `1f227f8e8f73fd236173770e6e408fb3425a6f31`。原提取器修正保留在 `src/psd2figma/text.py`、`metadata.py` 和 `extractor.py`，OP 专属适配代码集中在 `src/psd2figma/op/`，原有 `prepare` / Figma 插件入口不变，便于后续与上游对照合并。

可从 PSD 直接输出 `.fig`，示例在本机实验目录执行：

```sh
PYTHONPATH=toolkit/src ./.venv/bin/python -m psd2figma.cli export-fig \
  '/path/to/source.psd' \
  --output '/path/to/new-file.fig' \
  --work-dir '/path/to/empty-work-directory' \
  --op-root '/path/to/open-pencil' \
  --bun '/path/to/compatible-bun' \
  --fallback-font '/path/to/local-fallback.ttf' \
  --secondary-font '/path/to/local-secondary.ttf' \
  --fonttools-python '/path/to/python-with-fonttools'
```

`--output` 的父目录需存在且 `.fig` 不能已存在，工作目录需为空；工作目录保留提取图层、`metadata.json`、`issues.json` 供排错。未提供字体文件和 fontTools 时仍可输出，但不会做兜底字体字符覆盖检查；字体名称和字体样式可用 `--fallback-family`、`--fallback-style`、`--secondary-family`、`--secondary-style` 配置。字体在 OP 渲染时仍须从本机加载，不嵌入 `.fig`。

`export-fig --font-map /path/map.json` 接受原字体 PostScript 名到替代 `family`、`style` 的映射，例如 `{"Missing-Bold":{"family":"Sarasa Gothic SC","style":"Bold"}}`。仅原字体不可用时采用映射，替代仍记录为 `FONT_SUBSTITUTED`；映射字体的覆盖范围和 OP 渲染可用性须自行验证。

目前依赖 Python（psd-tools、Pillow、numpy）、字体检索命令 `fc-list`（不可用时标记未核验）、Bun、OP 源码及其依赖。已实测 Bun 1.5.0；本机 Bun 1.3.13 缺少 `macintosh` 文本编码支持，入口会在 PSD 提取前报错。OP 构建依赖其源码模块，并非独立发行二进制。

`--prepared` 可以复用此修订版提取出的 project；会核对 PSD SHA-256。`issues.json` 和节点 pluginData 记录字体兜底及无法处理的旋转、warp 等。原文档的旋转与弯曲、复杂组效果、其他 PSD、原字体匹配、跨平台字体发现尚未充分验证；当前版本是可运行的转换原型，不保证生产级通用或高保真。本扩展维护在 fork 中；未声明已合并至上游。

调整图层告警会记录 `clipped` 和 `compositorHasHandler`；后者只表示当前 psd-tools 安装注册了此种调整的合成处理器，并不证明本图层已经生效或 Photoshop 结果一致。调整仍不会作为可编辑的独立 OP 节点导出。部分剪贴调整可能合入底层位图，需实际对照确认。

## 实验：弧形文字

`--experimental-arc` 为受限实验，默认关闭。它仅尝试无透视、无倾斜/镜像、单行单样式、`warpArc` 水平方向的文字：读取提取的文字层 alpha 拟合路径，以本机字体字形生成 OP 可编辑路径文字；并不把文字位图铺在下面。结果是近似，并非 Photoshop warp 的精确公式；字距、字形、位置可能不同。缺少字体文件、无法覆盖字符或条件不符时保留普通文本并输出原有不支持提示。

**现阶段不要把该选项用于正式编辑。** 当前验证过的 OpenPencil 版本在路径文字改字后通过标准保存再重开，会丢失路径，回到直排。`issues.json` 与节点元数据包含 `TEXT_PATH_EDIT_SAVE_UNSAFE`。首次输出的路径文字可打开，但编辑保存后需要 OP 的保存器修复或经过专门的保存桥；本项目没有修改 OP，也没有把隔离测试中的桥当作正式方案。除了简单弧形之外的 warp、普通旋转文字的真实样本和其他复杂变换仍未完整支持。

本机 750×23136 样本的弯字局部，参考 PSD 按 ICC 转 sRGB、白底及原尺寸比较，直排 MAE 12.2910，实验弧线 10.0802；不代表其他 PSD 结果。源字体不存在时用本机兜底字体，原字号、字距和视觉效果仍可能不同。

### 改字保存后的实验性恢复

本版本增加 `repair-arc`：只识别本扩展生成并携带 `arc-spec` 的弧形文字，在标准 OP 保存导致路径丢失后，读取用户编辑后的文字和保留的路径元数据，用指定本地字体重建到新的 `.fig`；输入文件不会覆盖。命令只适用于原转换已启用 `--experimental-arc` 的文件，且文字仍为单行、单字体和单字号：

```sh
PYTHONPATH=toolkit/src ./.venv/bin/python -m psd2figma.cli repair-arc \
  '/path/to/edited.fig' --output '/path/to/repaired.fig' \
  --op-root '/path/to/open-pencil' --bun '/path/to/compatible-bun' \
  --font-file '/path/to/font.ttf' --font-family 'Heiti SC' --font-style Medium
```

该命令是**独立后处理，不会自动接管 OP 的保存或打开**。它使用指定字体重新生成路径字形，因此需要提供与节点匹配且有相应字符的字体文件；输入多个不同字体的弧线时一次只能修复与该参数匹配的节点，未修复数量由 `skipped` 报告。恢复后会重新解析结果并核对文字和路径；若验证失败不写目标文件，但文件系统中断不保证输出写入的原子性。OP 标准保存导致的路径丢失问题仍然存在，修复文件下一次经 OP 改字保存后可能再次丢失。请保留输入副本；字体替代、弧形拟合和字号改变仍会有视觉误差，尚未验证多行、多样式、任意 warp 或任意字体文件。
