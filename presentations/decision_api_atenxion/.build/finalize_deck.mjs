import fs from 'node:fs/promises';
import path from 'node:path';
import {finalizePresentation} from '/home/kevin/.codex/plugins/cache/openai-primary-runtime/presentations/26.1026.10807/skills/presentations/container_tools/artifact_tool_utils.mjs';
process.env.RUNTIME_NODE_MODULES='/home/kevin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
process.env.RUNTIME_NODE='/home/kevin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node';
const workspaceDir='/home/kevin/Documents/Brillar_job/main_codebase/google-adk-2.0/presentations/decision_api_atenxion';
const skill='/home/kevin/.codex/plugins/cache/openai-primary-runtime/presentations/26.1026.10807/skills/presentations';
const metadata=JSON.parse(await fs.readFile(path.join(workspaceDir,'.build/build-metadata.json'),'utf8'));
const result=await finalizePresentation({
  workspaceDir,
  candidatePath:path.join(workspaceDir,'.build/candidate.pptx'),
  finalPath:path.join(workspaceDir,process.argv.includes('--voice')?'output/Decision_APIs_for_Atenxion_with_Voice.pptx':'output/Decision_APIs_for_Atenxion.pptx'),
  pythonExecutable:'/home/kevin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',
  integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),
  layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
  layoutArgs:['--expected-slide-size-emu',metadata.slideSizeEmu,'--validate-bullet-geometry','--validate-heading-fit','--require-native-table-slide','2','--require-native-table-slide','6'],
  explicitTotalSlideCount:metadata.slideCount,
  requiredNativeTableOwnerSlides:[2,6],
  requiredNativeChartOwnerSlides:[],
  fontPolicy:{basis:'reference',families:['Helvetica Neue'],referencePath:metadata.source,referenceSha256:metadata.sourceSha256},
  verifyArtifactToolImport:true,
  receiptPath:path.join(workspaceDir,process.argv.includes('--voice')?'.build/voice-validation.json':'.build/validation.json'),
});
console.log(JSON.stringify(result,null,2));
