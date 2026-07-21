figma.showUI(__html__, { visible: true, width: 360, height: 150 });

let project = null;
let page = null;
let root = null;
const groupNodes = new Map();
const groupRecords = new Map();
const fontCache = new Map();

function groupOrigin(key) {
  if (!key) return [0, 0];
  const record = groupRecords.get(key);
  return record ? [record.bounds[0], record.bounds[1]] : [0, 0];
}

function findPage(name) {
  return figma.root.children.find((item) => item.name === name) || null;
}

function findRoot(targetPage) {
  return targetPage.children.find((node) =>
    node.type === "FRAME" && node.getPluginData("psd2figma-role") === "root"
  ) || targetPage.children.find((node) => node.type === "FRAME" && node.name === project.rootName) || null;
}

function ensureGroup(record) {
  if (groupNodes.has(record.key)) return groupNodes.get(record.key);
  const parent = record.parentKey ? ensureGroup(groupRecords.get(record.parentKey)) : root;
  let node = root.findOne((item) =>
    item.type === "FRAME" && item.getPluginData("psd2figma-group-key") === record.key
  );
  if (!node) {
    node = figma.createFrame();
    node.name = record.name;
    node.fills = [];
    node.strokes = [];
    node.clipsContent = false;
    node.resize(record.bounds[2] - record.bounds[0], record.bounds[3] - record.bounds[1]);
    const [originX, originY] = groupOrigin(record.parentKey);
    node.x = record.bounds[0] - originX;
    node.y = record.bounds[1] - originY;
    node.setPluginData("psd2figma-group-key", record.key);
    parent.appendChild(node);
  }
  groupNodes.set(record.key, node);
  return node;
}

function fontCandidates(postscript) {
  const mapped = project.fontMap && project.fontMap[postscript];
  if (mapped) return Array.isArray(mapped) ? mapped : [mapped];
  const known = {
    "PingFangSC-Light": [{ family: "PingFang SC", style: "Light" }],
    "MaoKenFengYaSong": [{ family: "MaoKenFengYaSong", style: "Regular" }],
    "MaoKenWangFengYaSong": [{ family: "MaoKenFengYaSong", style: "Regular" }],
    "XiQuejuzhenti-regular": [{ family: "XiQuejuzhenti", style: "regular" }]
  };
  const result = known[postscript] || [];
  const match = String(postscript || "").match(/^(.*?)-(Regular|Normal|Medium|SemiBold|Bold|Light)$/i);
  if (match) {
    const family = match[1]
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .replace(/(Han)(Sans|Serif)/, "$1 $2")
      .replace(/(Sans|Serif)(CN|SC|TC)/, "$1 $2");
    result.push({ family, style: match[2] });
    result.push({ family: `${family} ${match[2]}`, style: "Regular" });
  }
  result.push({ family: postscript, style: "Regular" });
  return result;
}

async function resolveFont(postscript) {
  if (fontCache.has(postscript)) return fontCache.get(postscript);
  for (const candidate of fontCandidates(postscript)) {
    try {
      await figma.loadFontAsync(candidate);
      fontCache.set(postscript, candidate);
      return candidate;
    } catch (_) {}
  }
  fontCache.set(postscript, null);
  return null;
}

function existingSource(sourceId) {
  return root.findOne((node) => node.getPluginData("psd2figma-source-id") === sourceId);
}

function parentFor(record) {
  return record.parentKey ? ensureGroup(groupRecords.get(record.parentKey)) : root;
}

function positionNode(node, record) {
  const [originX, originY] = groupOrigin(record.parentKey);
  const bounds = record.layerBounds || record.bounds;
  node.x = bounds[0] - originX;
  node.y = bounds[1] - originY;
}

async function createEditableText(record, parent) {
  if (!record.text || !record.text.runs || !record.text.runs.length) return null;
  const resolvedRuns = [];
  for (const run of record.text.runs) {
    const font = await resolveFont(run.fontPostScript);
    if (!font) return null;
    resolvedRuns.push({ run, font });
  }
  const first = resolvedRuns[0];
  const node = figma.createText();
  parent.appendChild(node);
  node.name = record.name;
  node.fontName = first.font;
  node.fontSize = first.run.fontSize;
  node.characters = record.text.contents;
  node.textAutoResize = "WIDTH_AND_HEIGHT";
  node.textAlignHorizontal = record.text.alignment || "LEFT";
  node.textAlignVertical = "CENTER";
  for (const item of resolvedRuns) {
    const start = Math.max(0, Math.min(node.characters.length, item.run.start));
    const end = Math.max(start, Math.min(node.characters.length, item.run.end));
    node.setRangeFontName(start, end, item.font);
    node.setRangeFontSize(start, end, item.run.fontSize);
    node.setRangeLetterSpacing(start, end, { value: item.run.tracking / 10, unit: "PERCENT" });
    node.setRangeLineHeight(start, end, item.run.leading
      ? { value: item.run.leading, unit: "PIXELS" }
      : { unit: "AUTO" });
    node.setRangeFills(start, end, [{ type: "SOLID", color: {
      r: item.run.color[0], g: item.run.color[1], b: item.run.color[2]
    }}]);
  }
  const bounds = record.layerBounds || record.bounds;
  const width = bounds[2] - bounds[0];
  const height = bounds[3] - bounds[1];
  positionNode(node, record);
  if (node.textAlignHorizontal === "RIGHT") node.x += width - node.width;
  else if (node.textAlignHorizontal === "CENTER") node.x += (width - node.width) / 2;
  node.y -= Math.max(0, node.height - height) / 2;
  return node;
}

function createRaster(record, parent, bytes) {
  const image = figma.createImage(new Uint8Array(bytes));
  const node = figma.createRectangle();
  parent.appendChild(node);
  node.name = record.name;
  node.resize(record.bounds[2] - record.bounds[0], record.bounds[3] - record.bounds[1]);
  positionNode(node, record);
  node.fills = [{ type: "IMAGE", imageHash: image.hash, scaleMode: "FILL" }];
  node.strokes = [];
  return node;
}

async function initialize(incoming) {
  project = incoming;
  for (const record of project.groups) groupRecords.set(record.key, record);
  page = findPage(project.pageName);
  if (!page) {
    page = figma.createPage();
    page.name = project.pageName;
  }
  await figma.setCurrentPageAsync(page);
  root = findRoot(page);
  if (!root) {
    root = figma.createFrame();
    root.name = project.rootName;
    root.resize(project.canvas.width, project.canvas.height);
    root.x = 0;
    root.y = 0;
    root.fills = [];
    root.strokes = [];
    root.clipsContent = true;
    root.setPluginData("psd2figma-role", "root");
    page.appendChild(root);
  }
}

figma.ui.onmessage = async (message) => {
  try {
    if (message.type === "start") {
      await initialize(message.project);
      figma.ui.postMessage({ type: "ready" });
      return;
    }
    if (message.type === "layer") {
      const record = message.record;
      const existing = existingSource(record.sourceId);
      if (existing) {
        figma.ui.postMessage({ type: "layer-done", outcome: { sourceId: record.sourceId, status: "skipped" } });
        return;
      }
      if (record.textOwnerSourceId && record.sourceId !== record.textOwnerSourceId) {
        const owner = existingSource(record.textOwnerSourceId);
        if (owner && owner.getPluginData("psd2figma-import-mode") === "editable-text") {
          figma.ui.postMessage({ type: "layer-done", outcome: {
            sourceId: record.sourceId, status: "skipped-editable-text-continuation"
          }});
          return;
        }
      }
      const parent = parentFor(record);
      let node = await createEditableText(record, parent);
      let status = "editable-text";
      if (!node) {
        node = createRaster(record, parent, message.bytes);
        status = record.text ? "raster-font-fallback" : "raster";
      }
      // Raster assets already contain Photoshop's layer alpha. Applying the
      // layer opacity again would make them too transparent.
      node.opacity = 1;
      node.setPluginData("psd2figma-source-id", record.sourceId);
      node.setPluginData("psd2figma-import-mode", status);
      figma.ui.postMessage({ type: "layer-done", outcome: {
        sourceId: record.sourceId, nodeId: node.id, name: record.name, status
      }});
      return;
    }
    if (message.type === "finish") {
      figma.currentPage.selection = [root];
      figma.viewport.scrollAndZoomIntoView([root]);
      figma.closePlugin(`本批完成；进度 ${message.nextIndex}/${project.layers.length}`);
      return;
    }
    if (message.type === "validate") {
      await initialize(message.project);
      const nodes = root.findAll(() => true);
      const report = {
        canvas: { width: root.width, height: root.height },
        textCount: nodes.filter((node) => node.type === "TEXT").length,
        rectangleCount: nodes.filter((node) => node.type === "RECTANGLE").length,
        groupCount: nodes.filter((node) => node.type === "FRAME").length,
        fullCanvasGroups: nodes.filter((node) =>
          node.type === "FRAME" && node.width === root.width && node.height === root.height
        ).map((node) => node.name)
      };
      figma.ui.postMessage({ type: "validation", report });
      return;
    }
    if (message.type === "finish-validation") {
      figma.currentPage.selection = [root];
      figma.viewport.scrollAndZoomIntoView([root]);
      figma.closePlugin(`验证完成：${message.report.textCount} 个可编辑文本，${message.report.rectangleCount} 个位图节点`);
      return;
    }
    if (message.type === "error") figma.closePlugin(`导入失败：${message.message}`);
  } catch (error) {
    figma.ui.postMessage({ type: "error", message: error && error.message ? error.message : String(error) });
  }
};
