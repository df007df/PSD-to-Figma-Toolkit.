# 排错手册

## 插件一直显示“正在连接本地项目”

依次检查：

1. `psd2figma serve output/项目名` 是否仍在运行。
2. 浏览器能否打开 `http://localhost:8765/project.json`。
3. 端口是否为 8765。
4. 加载的是否为本仓库 `plugin/manifest.json`，而不是旧版插件副本。
5. 重新导入 manifest 后再运行插件。

默认服务监听 `127.0.0.1`，插件访问 `localhost`。不要把输出目录放在网络盘并直接暴露到公网。

## `Address already in use`

已有服务占用了 8765 端口。关闭旧终端中的服务后重试。在 macOS/Linux 可检查：

```bash
lsof -nP -iTCP:8765 -sTCP:LISTEN
```

## 所有文字都变成了图片

查看 `state.json` 中 `summary.raster-font-fallback`。若数量较高：

- 确认字体已安装并能在 Figma Desktop 的字体菜单中选到。
- 检查 Figma 显示的字体家族名和样式名。
- 使用 `examples/font-map.example.json` 建立映射并重新 `prepare`。
- 删除旧的 Figma 导入页面，执行 `psd2figma reset` 后重新导入。

浏览器版 Figma 可能还需要 Figma Font Installer；本地桌面版通常直接读取系统字体。

## 字体可编辑，但排版与 Photoshop 有差异

常见原因包括不同文字排版引擎、缺失 OpenType 特性、Photoshop 文本变换、假粗体/假斜体、竖排或路径文字。确认字体和样式映射无误后，再对关键标题手工微调。若视觉一致性优先，可删除该 TextNode，并使用输出目录中对应 PNG 作为回退。

## 每个组仍然接近整张画布大小

新版解析器会按实际可见后代重新计算组边界。请确认：

- 使用当前版本重新执行了 `prepare`，而不是复用旧 `project.json`。
- Figma 中旧导入页面已删除。
- `validation-report.json` 的 `figma.fullCanvasGroups` 是否为空。

根画框本身等于画布大小是正确的；异常项只指根画框内部的子组。

## 图层顺序不正确

不要预先在 Figma 中手动建立同名组，也不要在导入过程中移动生成的节点。插件依赖首次遇到子图层时惰性创建组来保持交错顺序。删除导入页面、重置进度后再试。

## 插件中途报错或 Figma 卡住

- 等待当前操作返回，不要连续重复点击插件。
- 把 `state.json` 的 `batchSize` 从 40 调低到 10～20。
- 再次运行插件；已写入 `pluginData` 的节点会自动跳过。
- 如果某批反复失败，查看 `validation-report.json` 中最后一批的 `outcomes`，定位具体图层。

只有整批完成后游标才前进，因此崩溃后重跑不会漏层。

## `max_tile must be between 1 and 4096`

Figma 对导入图片的尺寸有限制。建议维持默认值 4000，不要为了减少节点数而设置得更大。

## 像素验证误差较大

先查看 `difference.png`：

- 若整层缺失，检查 `project.json.errors` 和透明 PNG 是否存在。
- 若只在阴影/混合区域明显，通常是混合模式、调整层或色彩管理差异。
- 若整体颜色偏移，检查 PSD 色彩空间和参考图的 ICC 配置。
- 若上下或左右错位，检查负坐标图层、画布裁切和 `bounds`。

## 想从头开始

1. 在 Figma 中删除工具创建的 `“文件名 · PSD import”` 页面。
2. 执行 `psd2figma reset output/项目名`。
3. 保持服务运行并重新执行插件。

`reset` 不会删除任何 Figma 节点，也不会删除已导出的 PNG。
