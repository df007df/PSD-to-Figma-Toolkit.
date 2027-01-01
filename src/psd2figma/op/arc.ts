/** Build editable OpenPencil path text for a conservative warpArc approximation. */
import {readFile} from 'node:fs/promises'
import {join} from 'node:path'
import {pathToFileURL} from 'node:url'

export async function buildArcText(opRoot: string, text: any): Promise<any | null> {
  const guide = text.arcGuide, run = text.runs?.[0]
  if (!guide || !run?.fontFile) return null
  let shapedText = text.text
  if (run.fontCaps === 2) shapedText = shapedText.toUpperCase()
  // Font shaping must map back to the original UTF-16 text for editing.
  if (shapedText.length !== text.text.length || (run.fontCaps !== 0 && run.fontCaps !== 2)) return null
  const mod = (p: string) => import(pathToFileURL(join(opRoot, p)).href)
  const {fontManager} = await mod('packages/core/src/text/font/manager.ts')
  const {getGlyphOutlineMetricsSync, fontHasGlyphSync} = await mod('packages/core/src/text/font/glyphs.ts')
  const {sampleTextPath} = await mod('packages/core/src/text/path/sampling.ts')
  const {layoutPathTextFromAdvances} = await mod('packages/core/src/text/path/layout.ts')
  const {encodePathCommandsBlob} = await mod('packages/fig/src/node-change/path/commands.ts')
  const {encodeVectorNetworkBlob} = await mod('packages/fig/src/node-change/vector/network.ts')
  const bytes = await readFile(run.fontFile)
  await fontManager.markLoaded(run.usedFamily, run.usedStyle, bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength))
  if ([...shapedText].some(c => !fontHasGlyphSync(run.usedFamily, run.usedStyle, c))) return null
  const size = guide.fit.fontSize
  const metrics = getGlyphOutlineMetricsSync(run.usedFamily, run.usedStyle, shapedText, size)
  if (!metrics?.length) return null
  const path = {network: guide.network, normalizedSize: guide.normalizedSize, tValue: 0, forward: true}
  const box = {x: 0, y: 0, width: guide.width, height: guide.height}
  const sampled = sampleTextPath(path, box)
  if (!sampled) return null
  const advance = metrics.reduce((sum: number, glyph: any) => sum + glyph.advance, 0)
  const spacing = metrics.length > 1 ? (sampled.length - advance) / (metrics.length - 1) : 0
  if (spacing < -size * .15 || spacing > size * .55) return null
  const sources = metrics.map((glyph: any, index: number) => ({
    commandsBlob: encodePathCommandsBlob(glyph.commands, size), fontSize: size,
    advance: (glyph.advance + (index === metrics.length - 1 ? 0 : spacing)) / size
  }))
  const glyphs = layoutPathTextFromAdvances(path, box, 0, 0, sources)
  if (!glyphs) return null
  glyphs.forEach((glyph: any, index: number) => { glyph.firstCharacter = metrics[index].cluster })
  return {path, box, glyphs, spacing, networkBlob: encodeVectorNetworkBlob(guide.network)}
}
