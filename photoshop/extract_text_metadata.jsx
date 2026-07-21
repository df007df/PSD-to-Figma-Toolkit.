#target photoshop

app.displayDialogs = DialogModes.NO;

var sourceFile = File.openDialog("选择要提取文字信息的 PSD", "PSD:*.psd");
if (!sourceFile) throw new Error("未选择 PSD");
var outputDir = Folder.selectDialog("选择 metadata.json 的保存目录");
if (!outputDir) throw new Error("未选择输出目录");

function esc(value) {
  return String(value === undefined || value === null ? "" : value)
    .replace(/\\/g, "\\\\").replace(/"/g, '\\"')
    .replace(/\r/g, "\\r").replace(/\n/g, "\\n").replace(/\t/g, "\\t");
}
function q(value) { return '"' + esc(value) + '"'; }
function px(value) { try { return Number(value.as("px")); } catch (_) { return Number(value); } }

function encodeLayer(layer) {
  var bounds = layer.bounds;
  var fields = [
    '"name":' + q(layer.name),
    '"visible":' + (layer.visible ? "true" : "false"),
    '"bounds":[' + [px(bounds[0]), px(bounds[1]), px(bounds[2]), px(bounds[3])].join(",") + ']'
  ];
  if (layer.typename === "LayerSet") {
    var children = [];
    for (var i = 0; i < layer.layers.length; i++) children.push(encodeLayer(layer.layers[i]));
    fields.push('"children":[' + children.join(",") + ']');
  } else if (layer.kind === LayerKind.TEXT) {
    var item = layer.textItem;
    var color = [0, 0, 0];
    try { color = [Number(item.color.rgb.red), Number(item.color.rgb.green), Number(item.color.rgb.blue)]; } catch (_) {}
    fields.push('"text":{' + [
      '"contents":' + q(item.contents), '"font":' + q(item.font),
      '"size":' + px(item.size), '"leading":' + px(item.leading),
      '"tracking":' + Number(item.tracking), '"justification":' + q(String(item.justification)),
      '"color":[' + color.join(",") + ']'
    ].join(",") + '}');
  }
  return '{' + fields.join(",") + '}';
}

var documentRef = app.open(sourceFile);
var layers = [];
for (var i = 0; i < documentRef.layers.length; i++) layers.push(encodeLayer(documentRef.layers[i]));
var output = new File(outputDir.fsName + "/metadata.json");
output.encoding = "UTF8";
output.open("w");
output.write('{"name":' + q(documentRef.name) + ',"width":' + px(documentRef.width) +
  ',"height":' + px(documentRef.height) + ',"layers":[' + layers.join(",") + ']}');
output.close();
documentRef.close(SaveOptions.DONOTSAVECHANGES);
alert("metadata.json 已生成");

