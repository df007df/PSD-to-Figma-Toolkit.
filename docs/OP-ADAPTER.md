# OpenPencil .fig 出口（本地扩展）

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

目前依赖 Python（psd-tools、Pillow、numpy）、字体检索命令 `fc-list`（不可用时标记未核验）、Bun、OP 源码及其依赖。已实测 Bun 1.5.0；本机 Bun 1.3.13 缺少 `macintosh` 文本编码支持，入口会在 PSD 提取前报错。OP 构建依赖其源码模块，并非独立发行二进制。

`--prepared` 可以复用此修订版提取出的 project；会核对 PSD SHA-256。`issues.json` 和节点 pluginData 记录字体兜底及无法处理的旋转、warp 等。原文档的旋转与弯曲、复杂组效果、其他 PSD、原字体匹配、跨平台字体发现尚未充分验证；当前版本是可运行的转换原型，不保证生产级通用或高保真。当前源码由本地快照直接修改，尚未同步或提交上游。
