# 参与贡献

欢迎提交 Issue 和 Pull Request。请不要在公开 Issue、测试夹具或提交记录中包含客户 PSD、未授权字体或其他敏感素材。

## 本地开发

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
ruff check src tests
pytest
node --check plugin/code.js
```

## 提交建议

- 一个 PR 聚焦一个问题。
- 修复解析或坐标问题时添加最小化测试。
- 改动 `project.json` 字段时提升 `schemaVersion`，并同步更新架构文档。
- 改动 Figma 导入流程时至少测试：首次导入、批次续传、同批重试、字体缺失回退和最终验证。
- 说明使用的 Figma Desktop 版本、Python 版本和操作系统。

## 测试素材

优先使用自行创建、可公开授权的最小 PSD。不要把真实业务设计稿提交到仓库。若问题只能在私有文件中复现，请提供脱敏后的结构描述、日志和截图。
