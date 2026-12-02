import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from '@oai/artifact-tool';
const ref='/home/kevin/.codex/plugins/cache/openai-curated-remote/openai-templates/0.1.1/skills/artifact-template-simple-light-mode/assets/reference.pptx';
const out='/home/kevin/Documents/Brillar_job/main_codebase/google-adk-2.0/presentations/decision_api_atenxion/.build';
const p=await PresentationFile.importPptx(await FileBlob.load(ref));
await fs.writeFile(out+'/template-inspect.ndjson',(await p.inspect({kind:'slide,textbox,shape,image,table,chart,layout',maxChars:200000})).ndjson);
const summary=[];
for (const [i,s] of p.slides.items.entries()) {
  summary.push({i,frame:s.frame,shapes:s.shapes.items.map(x=>({id:x.id,name:x.name,text:String(x.text),position:x.position,snapshot:x.toSnapshot()})),images:s.images.items.map(x=>({id:x.id,frame:x.frame}))});
  const png=await s.export({format:'png',scale:1});
  await fs.writeFile(out+`/template-${i+1}.png`,new Uint8Array(await png.arrayBuffer()));
}
await fs.writeFile(out+'/template-summary.json',JSON.stringify(summary,null,2));
console.log(JSON.stringify({slides:p.slides.items.length,frames:summary.map(x=>x.frame)}));
