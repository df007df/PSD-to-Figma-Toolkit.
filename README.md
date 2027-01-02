# PSD to Figma Toolkit — OpenPencil fork

This MIT-licensed fork of [PSD-to-Figma-Toolkit](https://github.com/paulxs/PSD-to-Figma-Toolkit.) adds a **local PSD/PSB → OpenPencil `.fig` export** while retaining the upstream Figma plugin. It is an experimental converter, not a promise of pixel-identical or fully editable Photoshop documents.

本项目基于上游开源提取器，为 OpenPencil 增加直接导出 `.fig` 的入口。原稿只读；本地转换不需要上传文件。文字尽量保留为可编辑节点，其他内容按当前能力转换为图像或形状；不支持的项目写入 `issues.json`。

## OpenPencil export

You need Python 3.10+, the package dependencies, a compatible Bun with `TextDecoder('macintosh')`, and an OpenPencil source checkout with its dependencies already available. This fork was developed against OpenPencil commit `3cc82fc2dea89924462f92b77a5aff1c7a82d51d`; other versions require validation. Fonts must be available to the OpenPencil renderer: they are **not embedded** in the `.fig`.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
psd2figma export-fig '/path/design.psd' \
  --output '/path/new-design.fig' \
  --work-dir '/path/new-empty-work-dir' \
  --op-root '/path/open-pencil' \
  --bun '/path/to/compatible-bun'
```

The output file must not exist and the working directory must be empty. The working directory contains extracted assets, `metadata.json` and `issues.json`; treat it as private design data. See [OpenPencil adapter](docs/OP-ADAPTER.md) for fallback font configuration, diagnostics, experimental arc text, and limitations. The original Figma workflow is retained in [upstream workflow notes](docs/FIGMA-UPSTREAM.md).

### Optional local font downloads

`psd2figma fonts list` lists the curated open fonts and `psd2figma fonts download noto-sans-sc` downloads one font and its license into `~/.psd-op-fonts/files/`. The command needs GitHub CLI (`gh`), verifies pinned Git blob IDs and does not overwrite existing files. Fonts are not automatically installed system-wide or loaded by OpenPencil; variable-font rendering support and licensing must be checked for the target use. These fonts are substitutes, not the missing original fonts.

### What this fork changes

- Adds `.fig` construction using OpenPencil scene graph and image resources; keeps the upstream Figma plugin separate.
- Extracts Photoshop text runs, font provenance, selected shape/effect metadata, paragraph text boxes and explicit leading; reports font substitutions and unsupported transforms.
- Reports adjustment layers and clipping layers that could not be exported independently. A warning does not itself prove whether their visible pixels appear in a composite.
- Includes an **opt-in experimental** arc approximation and separate recovery command; ordinary OpenPencil edit/save can lose its path, so it is not a production guarantee.

### Synthetic before/after: paragraph text box

These are actual OpenPencil SDK PNG renders of a **generated 160 × 120 test fixture**, not customer artwork or screenshots from Photoshop. The fixture uses a real generated PSD for its pixel layers and synthetic parsed text metadata. Before simulates the old point-text mapping; after retains the paragraph box. Both images are displayed at 2× for readability; neither demonstrates complete PSD fidelity.

| Before: one line clipped | After: box wraps and remains editable |
| --- | --- |
| <img src="docs/images/paragraph-before.png" width="320" alt="Before: paragraph treated as one line"> | <img src="docs/images/paragraph-after.png" width="320" alt="After: editable paragraph wraps within its box"> |

### Known limits

Unsupported or partially supported features include adjustment layers, separately editable clipping stacks, complex masks and blend modes, arbitrary text rotation/warp, and font matching across systems. PSD composites may differ due to font, effects, compositing and color management. `issues.json` and zero exceptions are not proof of complete fidelity. Validate each document at native resolution, including text editing and save/reopen.

## Tests and visual debugging

```bash
pytest
# Optional real .fig export and parse-back integration (requires installed OP dependencies):
PSD2FIGMA_OP_ROOT=/path/open-pencil PSD2FIGMA_BUN=/path/to/bun pytest tests/test_fig_integration.py -q
```

Without these environment variables the OpenPencil integration test is explicitly skipped. It generates its own small PSD and tests image bytes, paragraph node geometry, font substitution diagnostics and real `.fig` parse-back. Its text metadata is synthetic; it does not test Photoshop type-layer authoring or every renderer. See [regression testing](docs/TESTING-OP.md) for visual checks and fixture privacy.

## Reporting conversion problems

Use the [conversion issue form](../../issues/new?template=conversion-bug.yml). Include a Photoshop screenshot, an OpenPencil render screenshot of the same area, and a downloadable minimal PSD/PSB reproducer, with version information and reproduction steps. Remove private content or use a privately accessible link; don't post customer assets without permission. See [issue guidance](docs/ISSUE-GUIDE.md).

## License

[MIT](LICENSE); preserves upstream copyright and attribution. Third-party fonts and sample files have their own licenses.
