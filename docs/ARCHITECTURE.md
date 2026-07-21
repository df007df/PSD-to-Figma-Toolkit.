# 架构说明

## 设计目标

本项目把“视觉保真”和“结构可编辑”分成两条互补路径：能安全映射到 Figma 的文字使用原生 `TextNode`，其余 Photoshop 内容使用透明 PNG。这样不会为了追求全部原生化而错误重建复杂效果，也不会为了保真把所有内容压成一张长图。

## 坐标模型

`project.json` 中所有 `bounds` 都是相对 PSD 画布左上角的绝对坐标：

```text
[left, top, right, bottom]
```

Figma 节点放入组时，插件使用：

```text
node.x = layer.left - parentGroup.left
node.y = layer.top  - parentGroup.top
```

组边界不直接相信 Photoshop 报告值。解析完成后，工具对实际导出的可见后代求并集，得到紧凑边界。这一处理可避免蒙版或文档级边界把每个组扩展成整张长图。

## 层级与堆叠顺序

`psd-tools` 按 PSD 的后到前顺序枚举同级节点。解析器深度优先输出叶子图层。Figma 插件不会预先创建全部组，而是在遇到组内第一张图层时惰性创建该组；随后通过 `appendChild` 逐层加入。这样，普通图层和组在同一父级下的交错顺序仍能保留。

每个图层切片有稳定的 `sourceId`，每个组有由“同级位置 + 名称”组成的 `key`。插件把这些值写入 `pluginData`，重复执行时会跳过已经存在的记录。

## 图片切片

Figma 图片 API 对图像尺寸有限制，工程默认把任一方向超过 4000 px 的图层切成网格。每个切片保留自己的绝对边界和同一原始层索引。

文字层也可能被切片。首切片负责尝试创建可编辑文本；后续切片通过 `textOwnerSourceId` 找到首节点。如果首节点已经是可编辑文本，后续切片会跳过；如果首节点因字体缺失而栅格回退，后续切片照常导入，以保持完整外观。

## 文字重建

Photoshop TypeLayer 的主要信息位于 `EngineData`：

- `Editor.Text`：文本正文
- `StyleRun.RunArray`：样式区间
- `StyleRun.RunLengthArray`：各区间字符长度
- `ParagraphRun`：段落对齐等属性
- `resource_dict.FontSet`：PostScript 字体名称

解析器把这些数据标准化为 Figma 友好的 run。插件必须先 `loadFontAsync`，再设置字符和区间样式。字体解析按以下优先级：

1. 用户提供的 `fontMap`
2. 内置的少量常见中文字体别名
3. 根据 PostScript 名称推测 `family/style`
4. 仍失败时使用 PNG 回退

Photoshop Tracking 的单位是千分之一 em，Figma 的百分比字距使用 `tracking / 10` 转换。

## 批处理与断点续传

单次 Figma 插件运行只处理 `state.json` 指定的一批记录：

1. UI 从本机服务读取项目和状态。
2. 主线程创建/找到页面、根画框和需要的组。
3. UI 逐个发送资源字节，主线程每完成一个节点就确认。
4. 整批成功后，UI 通过 `POST /api/state` 写入下一个游标。
5. 主线程关闭插件，Figma 提交本批更改。

若中途失败，状态不会跨过尚未确认完成的整批。重新运行时，插件还会检查节点的 `sourceId`，因此本批已创建的节点会被跳过，不会重复。

## 项目清单（schemaVersion 1）

核心字段：

```json
{
  "schemaVersion": 1,
  "canvas": { "width": 750, "height": 16416 },
  "groups": [
    {
      "key": "0:group",
      "parentKey": null,
      "bounds": [0, 0, 750, 900]
    }
  ],
  "layers": [
    {
      "sourceId": "layer:0:tile:0",
      "parentKey": "0:group",
      "file": "assets/layer-0000-example.png",
      "bounds": [20, 30, 200, 100],
      "layerBounds": [20, 30, 200, 100],
      "text": null
    }
  ]
}
```

## 验证层次

验证分为两层：

- Python 像素验证：按导入顺序重组 PNG，与参考合成图计算 MAE、RMSE 和最大通道误差。
- Figma 结构验证：检查根画框尺寸、原生文字数、位图数、组数，以及是否仍存在异常的满画布分组。

这两种验证不能互相替代。像素接近并不代表文字可编辑；节点数量正确也不代表颜色和叠加效果一致。
