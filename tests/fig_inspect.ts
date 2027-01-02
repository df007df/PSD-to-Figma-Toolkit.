// Round-trip inspection for the optional OpenPencil integration test.
import { readFile } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const [root, path] = process.argv.slice(2)
const { parseFigFile } = await import(pathToFileURL(join(root, 'packages/core/src/io/formats/fig/read.ts')).href)
const { exportFigFile } = await import(pathToFileURL(join(root, 'packages/core/src/io/formats/fig/export/index.ts')).href)
const graph = await parseFigFile(new Uint8Array(await readFile(path)), { populate: 'all' })
const nodes = [...graph.nodes.values()].map((n: any) => ({
  id: n.id, type: n.type, name: n.name, text: n.text, width: n.width, height: n.height, visible: n.visible,
  textAutoResize: n.textAutoResize, lineHeight: n.lineHeight,
  parentId: n.parentId, fills: n.fills, pluginData: n.pluginData,
}))
const imageHashes = [...graph.images.values()].map((bytes: Uint8Array) =>
  createHash('sha256').update(bytes).digest('hex'))
const paragraph: any = [...graph.nodes.values()].find((n: any) => n.name === 'paragraph')
let editedInfo = null
if(paragraph){
  graph.updateNode(paragraph.id, { text: paragraph.text + ' edited' })
  const reopened = await parseFigFile(await exportFigFile(graph), { populate: 'all' })
  const edited: any = reopened.getNode(paragraph.id)
  editedInfo = { text: edited.text, width: edited.width, textAutoResize: edited.textAutoResize,
    lineHeight: edited.lineHeight, imageCount: reopened.images.size }
}
console.log(JSON.stringify({ nodes, imageCount: graph.images.size, imageHashes, edited: editedInfo }))
