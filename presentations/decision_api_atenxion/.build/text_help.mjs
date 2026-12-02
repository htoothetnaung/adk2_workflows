import {PresentationFile,FileBlob} from '@oai/artifact-tool';
const p=await PresentationFile.importPptx(await FileBlob.load('candidate.pptx'));
console.log(p.help('text',{search:'paragraphStyle bullet',maxChars:8000}).ndjson);
const q=p.toProto();
console.log('keys',Object.keys(q));
console.log(JSON.stringify(q.slides[3]).slice(0,10000));
