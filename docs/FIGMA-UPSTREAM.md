# Figma workflow notes inherited from upstream

This page documents the original Figma plugin workflow, not the OpenPencil `.fig` path. Some statements below describe upstream plugin behavior rather than the OpenPencil adapter; see the main README and `OP-ADAPTER.md` for the latter. Figma itself may use network or cloud services according to its own configuration.

一个本地运行、可断点续传的 PSD → Figma 分层还原工程。它面向长图、海报、电商详情页等大型 PSD：保留画布尺寸、分组层级、图层顺序和坐标；将可识别的 Photoshop 文字重建为 Figma 可编辑文本；对其余内容使用透明 PNG 保真回退。

> 项目不会修改原 PSD，也不会把设计稿上传到第三方服务。解析、切片、传输和验证均在本机完成。

## 为什么需要这个项目

直接把 PSD 的每个图层导出成“整张画布大小”的图片，会产生数百个 `750 × 16416` 之类的巨大节点：难以选中、移动和编辑。把文字一律栅格化，又会失去文案编辑能力。大型文件如果一次性塞进单次插件事务，还容易长时间卡住并丢失未保存的进度。

本工具针对这些问题采用以下策略：

- 图层 PNG 只保留自身边界，Figma 节点按 PSD 绝对坐标放置。
- 分组边界由实际导出的可见后代重新计算，不创建满画布空框。
- 保持 PSD 的深度优先、从底到顶顺序，分组按首次遇到的子图层惰性创建。
- 读取 Photoshop `EngineData`，保留文本内容、字号、字体、颜色、字距、行距、对齐方式和多样式区间。
- 字体不可用时自动回退到原始透明 PNG，并在报告中列出回退数量。
- 超过 Figma 图片限制的位图自动切成不大于 `4000 × 4000` 的透明切片。
- 每次只导入一个批次，批次完成后由 Figma 正常提交；再次运行插件即可续传。
- 同时提供像素重建验证与 Figma 结构验证。

## 工作流程

```mermaid
flowchart LR
    A["原始 PSD（只读）"] --> B["Python 解析器"]
    B --> C["project.json"]
    B --> D["透明 PNG / 切片"]
    B --> E["文字 EngineData"]
    C --> F["本机 HTTP 服务"]
    D --> F
    E --> F
    F --> G["Figma 本地插件"]
    G --> H["分组 / 位图 / 可编辑文字"]
    G --> I["state.json / validation-report.json"]
```

## 环境要求

- Python 3.10 或更高版本
- Figma Desktop（官方版或可加载本地开发插件的桌面版本）
- 原 PSD 使用的字体已安装在本机；缺失字体不会阻止导入，但对应文字会栅格回退
- 建议保留至少为 PSD 文件 2～4 倍的可用磁盘空间
- 可选：Adobe Photoshop，仅在需要使用 `photoshop/extract_text_metadata.jsx` 辅助排查文字数据时使用

本项目已针对 macOS 工作流设计；Python 侧也可在 Windows/Linux 运行。Figma 插件必须能访问 `http://localhost:8765`。

安装项中的 `psd-tools[composite]` 会同时提供渐变填充和矢量形状渲染所需依赖；请勿改成不带扩展的 `psd-tools`，否则部分图层只能记录为解析错误。

## 快速开始

### 1. 安装

```bash
git clone https://github.com/YOUR_NAME/psd-to-figma-toolkit.git
cd psd-to-figma-toolkit
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Windows PowerShell 激活环境：

```powershell
.venv\Scripts\Activate.ps1
```

### 2. 准备导入项目

```bash
psd2figma prepare "/绝对路径/设计稿.psd" \
  --output "output/设计稿" \
  --batch-size 40 \
  --max-tile 4000 \
  --save-composite
```

执行后会打印解析统计。原 PSD 只会被读取，不会被覆盖。

### 3. 启动本地服务

保持这个终端窗口运行：

```bash
psd2figma serve "output/设计稿"
```

看到以下提示即为正常：

```text
Serving .../output/设计稿 at http://localhost:8765
```

### 4. 在 Figma 中加载插件

1. 打开 Figma Desktop 和目标 Figma 文件。
2. 进入“插件 → 开发 → 从 manifest 导入插件”。
3. 选择本仓库的 `plugin/manifest.json`。
4. 运行 “PSD to Figma Toolkit”。
5. 每次运行导入一个批次；提示“本批完成”后再次运行，直到提示验证完成。

批次设计是有意为之：Figma 会在每批插件关闭时提交本次更改，避免超大文件长时间占用单次事务。

### 5. 查看结果与验证

导入完成后，输出目录中会有：

- `state.json`：导入游标、批大小和各类导入结果计数。
- `validation-report.json`：Figma 中的画布尺寸、文本数、位图数、分组数和异常满画布分组。
- `reference-composite.png`：使用 `--save-composite` 时生成的 PSD 合成参考图。

像素重建验证：

```bash
psd2figma verify "output/设计稿" \
  --reference "output/设计稿/reference-composite.png"
```

命令会生成 `reconstructed.png`、`difference.png` 和 `verification.json`。`MAE/RMSE` 越小，栅格重建与参考合成图越接近。由于 PSD 混合模式、调整层和色彩管理差异，该值不一定为零。

## 可编辑文字与字体映射

工具优先使用 PSD 中保存的 PostScript 字体名。在 Figma 中，字体由 `family + style` 识别，两者不总能自动对应。因此可以复制示例并按本机 Figma 字体菜单中的名称修改：

```bash
cp examples/font-map.example.json font-map.json
psd2figma prepare "/路径/设计稿.psd" -o "output/设计稿" --font-map font-map.json
```

映射格式：

```json
{
  "PhotoshopPostScriptName": {
    "family": "Figma 中的字体家族名",
    "style": "Regular"
  }
}
```

也可以为同一字体配置候选数组，插件会按顺序尝试。字体必须安装在运行 Figma Desktop 的同一台电脑上，并在 Figma 中可用。

当前保留的文字属性包括：

- 文本内容与换行
- 多段字体和字号
- RGB 填色
- Tracking 字距
- 固定 Leading 行距或自动行距
- 左、右、居中、两端对齐

Photoshop 与 Figma 的文字排版引擎不同，复杂变形、路径文字、竖排、OpenType 特性、逐字旋转、假粗体/假斜体和文字图层效果无法保证完全等价。字体无法解析时保留原图，是视觉保真的安全回退。

## 输出目录结构

```text
output/设计稿/
├── assets/                    # 各图层透明 PNG 与超大图层切片
├── project.json               # 画布、组、图层、文字与字体映射
├── state.json                 # 断点进度
├── reference-composite.png    # 可选的参考合成图
├── reconstructed.png          # verify 生成
├── difference.png             # verify 生成
├── verification.json          # 像素验证结果
└── validation-report.json     # Figma 结构验证结果
```

`output/` 默认被 `.gitignore` 忽略，避免把客户素材、字体信息或大型图片误传到 GitHub。

## CLI 参考

### `prepare`

```text
psd2figma prepare SOURCE -o OUTPUT
  [--max-tile 4000]
  [--batch-size 40]
  [--font-map font-map.json]
  [--save-composite]
```

- `--max-tile`：单张图片的最大边长，允许 `1～4096`，推荐 `4000`。
- `--batch-size`：每次插件运行导入的记录数；复杂文字较多时可降到 `20`，普通文件可提高到 `60～100`。
- `--font-map`：可选字体映射 JSON。
- `--save-composite`：保存 PSD 的参考合成图，便于像素验证。

### `serve`

```text
psd2figma serve PROJECT [--host 127.0.0.1] [--port 8765]
```

插件默认连接 `localhost:8765`。如修改端口，还需同步修改 `plugin/ui.html` 和 `plugin/manifest.json` 中的地址。

### `verify`

```text
psd2figma verify PROJECT [--reference IMAGE]
```

### `reset`

```text
psd2figma reset PROJECT
```

该命令仅把导入游标归零，不会删除 Figma 中已有节点。若要从头导入，请先在 Figma 中删除此前生成的导入页面，或新建空白文件，再执行 `reset`。

## 一次真实长图案例的经验

在一份 `750 × 16416` 的长海报 PSD 上，源文件包含 469 个节点、72 个组、104 个文字层和 47 个智能对象。当前版本扫描了 397 个叶子图层，生成 288 个可导入记录，其中 91 个是可见、非空的可编辑文字候选，解析错误为 0；像素重建相对参考合成图取得约 `MAE 0.53 / RMSE 3.81`。

这个案例带来的工程结论已经固化在本项目中：

- 不使用整画布尺寸承载每个图层。
- 不把所有文字永久栅格化。
- 不在单次 Figma 插件事务中导入数百个节点。
- 不依赖图层名称作为唯一 ID；使用稳定的层级位置路径和源记录 ID。
- 不假设 Photoshop 字体名与 Figma 字体名完全相同。
- 导入后同时检查结构数据与合成图，而不只看“插件没有报错”。

## 已知限制

- 调整层、智能对象内部结构、复杂蒙版、剪贴组、图层样式和部分混合模式会以当前图层外观栅格化，不会转换成 Figma 原生效果。
- 可编辑文字优先于文字图层的阴影、描边、发光等像素效果；如需绝对视觉一致，可保留或手工复制其栅格版本。
- PSD 色彩配置、Photoshop 渲染器与 Figma 色彩管理可能造成轻微色差。
- 组件、自动布局、变量和约束无法从 PSD 推断，需要导入后人工整理。
- 插件的进度文件属于当前输出目录。换到另一个 Figma 文件导入同一项目之前，应先运行 `psd2figma reset`。

更多问题见 [排错手册](docs/TROUBLESHOOTING.md)，实现细节见 [架构说明](docs/ARCHITECTURE.md)。

## 隐私与安全

- PSD 仅由本机 Python 读取。
- HTTP 服务默认只监听 `127.0.0.1`。
- 插件清单只允许开发环境访问 `http://localhost:8765`。
- 不要把 `output/`、客户 PSD、商业字体文件或生成的 PNG 提交到公开仓库。
- 发布前使用 `git status` 与 `git diff --cached` 检查提交内容。

## 开发与测试

```bash
pip install -e ".[dev]"
ruff check src tests
pytest
node --check plugin/code.js
```

贡献方式见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## License

[MIT License](LICENSE)

## OpenPencil .fig 本地扩展

此本地源码副本增加了 `psd2figma export-fig` 命令，支持从 PSD 直接输出 OpenPencil `.fig`。依赖、用法与已知限制见 [OpenPencil 出口说明](docs/OP-ADAPTER.md)。这是本地扩展，保留原有 Figma 工作流。
