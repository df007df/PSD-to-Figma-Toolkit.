# Changelog

本项目遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## 0.1.0 - 2026-07-21

- 首次公开版本。
- 支持 PSD 可见叶子图层、紧凑分组边界和原始坐标导入。
- 支持超大图层透明切片。
- 支持 Photoshop EngineData 文字和多样式区间解析。
- 支持字体映射、字体缺失时的栅格回退。
- 支持 Figma 分批导入、断点续传和幂等重试。
- 支持像素重建与 Figma 结构验证。

## Local OpenPencil extension (unreleased)

- Preserve axis-aligned Photoshop paragraph text boxes and explicit leading in OpenPencil export; other box transforms are reported as unsupported.
- Report visible layers that cannot be independently exported, including transparent clipping layers and adjustment layers. A warning does not imply the layer is visually absent from a composite.
- Add a direct `.fig` export, text/shape metadata and font substitution diagnostics.
- Add opt-in experimental arc-text approximation; warn that normal OpenPencil edit/save can lose the path.
- Record PSD untransformed text bounds for future rotated-text placement. General rotation and warp remain incomplete.
- Add experimental post-save `repair-arc` for matching toolkit-created arc text; OP standard save is not fixed and remains opt-in.
