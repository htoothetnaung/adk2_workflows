import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {FileBlob, PresentationFile} from '@oai/artifact-tool';
import {makeNativeBulletParagraphs} from '/home/kevin/.codex/plugins/cache/openai-primary-runtime/presentations/26.1026.10807/skills/presentations/container_tools/artifact_tool_utils.mjs';
import {slides as baseSlides} from './content.mjs';
import {slides as voiceSlides} from './voice_content.mjs';
const content=process.argv.includes('--voice')?voiceSlides:baseSlides;

const workspace='/home/kevin/Documents/Brillar_job/main_codebase/google-adk-2.0/presentations/decision_api_atenxion';
const build=path.join(workspace,'.build');
const reference='/home/kevin/.codex/plugins/cache/openai-curated-remote/openai-templates/0.1.1/skills/artifact-template-simple-light-mode/assets/reference.pptx';
const presentation=await PresentationFile.importPptx(await FileBlob.load(reference));
const originals=[...presentation.slides.items];
const chosen=[];
for(const item of content){
  const slide=originals[item.source-1].duplicate();
  slide.moveTo(presentation.slides.items.length-1);
  chosen.push(slide);
}
presentation.slides.keep(content.map((_,i)=>originals.length+i));

const font='Helvetica Neue';
const txt=s=>String(s.text);
function title(slide,value){
  const target=slide.shapes.items.find(s=>s.toSnapshot().placeholderType==='title');
  if(!target) throw new Error('No title placeholder');
  target.text=value;
}
function group(shape,value,{body=18,heading=24}={}){
  const bullets=makeNativeBulletParagraphs(value.bullets,{marginLeftPoints:20,hangingPoints:12,spaceAfterPoints:10});
  shape.text.style={typeface:font,fontSize:body*4/3,color:'#000000',autoFit:'none'};
  shape.text=[
    {bulletCharacter:'',marginLeft:0,indent:0,spaceBefore:0,spaceAfter:1800,
      runs:[{run:value.heading,style:{fontSize:`${heading}pt`,typeface:font}}]},
    ...bullets.map(p=>({...p,spaceBefore:0,runs:p.runs.map(run=>({run,style:{fontSize:`${body}pt`,typeface:font}}))})),
  ];
}
function bodyOrder(slide,match){
  return slide.shapes.items.filter(s=>match(txt(s))).sort((a,b)=>{
    if(Math.abs(a.position.top-b.position.top)>45) return a.position.top-b.position.top;
    return a.position.left-b.position.left;
  });
}
for(let i=0;i<content.length;i++){
  const slide=chosen[i], item=content[i];
  title(slide,item.title);
  const number=slide.shapes.items.find(s=>s.toSnapshot().placeholderType==='slideNumber');
  if(number) number.text=String(i+1);
  if(item.kind==='cover'){
    const subtitle=slide.shapes.items.find(s=>s.toSnapshot().placeholderType==='subtitle');
    subtitle.text=item.subtitle;
    slide.shapes.items.find(s=>txt(s)==='Supertitle').text=item.kicker;
  }else if(item.kind==='agenda'){
    const table=slide.tables.items[0];
    for(let r=0;r<6;r++){
      table.cells.set(r,0,String(r+1).padStart(2,'0'));
      table.cells.set(r,1,item.items[r]);
    }
  }else if(item.kind==='columns'){
    const groups=bodyOrder(slide,t=>t.startsWith('Title here')||t.startsWith('Title goes here'));
    if(groups.length!==item.groups.length) throw new Error(`Body count on slide ${i+1}`);
    const styles=item.source===6?{body:18,heading:18}:item.source===13?{body:18,heading:24}:{body:16,heading:24};
    groups.forEach((s,j)=>group(s,item.groups[j],styles));
  }else if(item.kind==='comparison'){
    const intro=slide.shapes.items.find(s=>txt(s).startsWith('Topic\n'));
    intro.text=item.intro;
    intro.text.style={typeface:font,fontSize:24,color:'#000000',autoFit:'none'};
    const table=slide.tables.items[0];
    table.deleteColumns({index:4,count:1});
    table.deleteRows({index:6,count:3});
    table.columnTracks=[240,319,319,319].map(value=>({mode:'fixed',value}));
    for(let r=0;r<item.table.length;r++){
      table.rows[r].height=68;
      for(let c=0;c<4;c++){
        const cell=table.getCell(r,c);
        cell.value=item.table[r][c];
        cell.text.style={typeface:font,fontSize:21.3333333333,color:'#000000',bold:r===0,autoFit:'none'};
      }
    }
  }else if(item.kind==='timeline'){
    const labels=bodyOrder(slide,t=>t==='Date');
    labels.forEach((s,j)=>s.text=item.labels[j]);
    const groups=bodyOrder(slide,t=>t.startsWith('Title here'));
    groups.forEach((s,j)=>group(s,item.groups[j],{body:16,heading:16}));
    if(item.fixture){
      const footer=slide.shapes.items.find(s=>s.toSnapshot().placeholderType==='footer');
      footer.text='Synthetic example';
    }
  }else if(item.kind==='stats'){
    const values=bodyOrder(slide,t=>/^\d+%$/.test(t));
    values.forEach((s,j)=>s.text=item.values[j]);
    const labels=bodyOrder(slide,t=>t.startsWith('Lorem ipsum'));
    labels.forEach((s,j)=>s.text=item.labels[j]);
    const intro=slide.shapes.items.find(s=>txt(s).startsWith('Topic\n'));
    intro.text=item.intro;
    intro.text.style={typeface:font,fontSize:24,color:'#000000',autoFit:'none'};
  }
  slide.speakerNotes.text=[item.notes,'','Sources (accessed 3 November 2026):',...item.sources].join('\n');
}

await (await PresentationFile.exportPptx(presentation)).save(path.join(build,'candidate.pptx'));
await fs.writeFile(path.join(build,'final-inspect.ndjson'),(await presentation.inspect({kind:'slide,textbox,table,notes',maxChars:250000})).ndjson);
for(const [i,slide] of presentation.slides.items.entries()){
  const name=`slide-${String(i+1).padStart(2,'0')}`;
  const png=await slide.export({format:'png',scale:1});
  await fs.writeFile(path.join(build,name+'.png'),new Uint8Array(await png.arrayBuffer()));
  const layout=await slide.export({format:'layout'});
  await fs.writeFile(path.join(build,name+'.layout.json'),new Uint8Array(await layout.arrayBuffer()));
}
await fs.writeFile(path.join(build,'build-metadata.json'),JSON.stringify({
  source:reference,sourceSha256:crypto.createHash('sha256').update(await fs.readFile(reference)).digest('hex'),
  slideCount:content.length,slideSizeEmu:'12192000,6858000',font,templateSlides:content.map(s=>s.source),
},null,2));
console.log(JSON.stringify({candidate:path.join(build,'candidate.pptx'),slides:content.length}));
