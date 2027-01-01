/** Optional post-save repair for experimental path text; never overwrites the input. */
import {readFile,writeFile} from 'node:fs/promises'
import {resolve,join} from 'node:path'
import {pathToFileURL} from 'node:url'
import {buildArcText} from './arc'
const args=process.argv.slice(2)
const get=(key:string)=>{const i=args.indexOf(key);if(i<0||!args[i+1])throw Error('Missing '+key);return args[i+1]}
const root=resolve(get('--op-root')), input=resolve(get('--input')), output=resolve(get('--output')), fontFile=resolve(get('--font-file')), family=get('--font-family'),style=get('--font-style')
const mod=(p:string)=>import(pathToFileURL(join(root,p)).href)
const {parseFigFile}=await mod('packages/core/src/io/formats/fig/read.ts')
const {exportFigFile}=await mod('packages/core/src/io/formats/fig/export/index.ts')
const bytes=await readFile(input),g=await parseFigFile(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),{populate:'all'})
let repaired=0,skipped=0
const expected:Array<{id:string,text:string}>=[]
for(const node of g.nodes.values()){
 if(node.type!=='TEXT'||node.textPathData)continue
 const item=node.pluginData.find((x:any)=>x.pluginId==='psd-import-experiment'&&x.key==='arc-spec')
 if(!item)continue
 const spec=JSON.parse(item.value)
 if(spec.version!==1||spec.family!==family||spec.style!==style||node.fontFamily!==family||node.fontStyle!==style||!node.text||node.text.includes('\n')||!['ORIGINAL','UPPER'].includes(node.textCase)){skipped++;continue}
 if(node.styleRuns.some((r:any)=>(r.style.fontFamily&&r.style.fontFamily!==family)||(r.style.fontStyle&&r.style.fontStyle!==style)||(r.style.fontSize&&Math.abs(r.style.fontSize-node.fontSize)>1e-3))){skipped++;continue}
 const guide={...spec.guide,width:node.width,height:node.height,fit:{...spec.guide.fit,fontSize:node.fontSize}},candidate={text:node.text,arcGuide:guide,runs:[{fontFile,usedFamily:family,usedStyle:style,fontCaps:node.textCase==='UPPER'?2:0}]}
 const arc=await buildArcText(root,candidate)
 if(!arc){skipped++;continue}
 g.updateNode(node.id,{textPathData:arc.path,textPathBox:arc.box,derivedTextGlyphs:arc.glyphs,letterSpacing:{value:arc.spacing,unit:'PIXELS'}})
 node.source.fig.rawNodeFields={...node.source.fig.rawNodeFields,vectorData:{vectorNetworkBlob:{__openPencilFigmaBlob:arc.networkBlob},normalizedSize:arc.path.normalizedSize},textPathStart:{tValue:0,forward:true}}
 node.source.editedFields=[...new Set([...node.source.editedFields.filter((x:string)=>x!=='strokeGeometry'),'text'])]
 expected.push({id:node.id,text:node.text})
 repaired++
}
if(!repaired)throw Error('No matching experimental arc text to repair')
const result=await exportFigFile(g)
const reopened=await parseFigFile(result.buffer.slice(result.byteOffset,result.byteOffset+result.byteLength),{populate:'all'})
if(expected.some(x=>{const n=reopened.getNode(x.id);return !n?.textPathData||!n.derivedTextGlyphs?.length||n.text!==x.text}))throw Error('Repair verification failed; output not written')
await writeFile(output,result,{flag:'wx'})
console.log(JSON.stringify({output,repaired,skipped}))
