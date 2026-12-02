import {slides as base} from './content.mjs';
const root='/home/kevin/Documents/Brillar_job/main_codebase';
const voiceGuide='https://developers.openai.com/api/docs/guides/decisions-voice';
const migration='https://developers.openai.com/api/docs/guides/live-migration';
const live='https://developers.openai.com/api/docs/guides/live';
const voiceSlides=[
  {
    source:17,kind:'timeline',title:'Voice concept: Contextual acknowledgments',
    labels:['Listen','Choose','Speak'],
    groups:[
      {heading:'Caller and task context',bullets:['Transcript and pending tool state','Current turn and audio activity']},
      {heading:'A bounded decision',bullets:['Stay quiet or acknowledge','Choose a relevant response category']},
      {heading:'Coordinated speech',bullets:['Live speaks in its current voice','Discard stale or duplicate responses']},
    ],
    notes:'Proposed fourth showcase, not implemented or live-tested. Decisions produces a typed choice such as none, checking_transaction, checking_policy, or acknowledge_correction. It does not produce the filler audio. GPT-Live or an application audio player produces speech. Native Decisions triggers consume input/output transcript deltas and report decision.event, with source_event_id for freshness. Combine semantic judgments with app-owned task and playback state. A transcript trigger is not a periodic timer or a tool-start event. If a decision must run on a wait timer with fresh backend state, make an explicit application-managed Decisions request. Do not infer vocal emotion from text alone. Potential benefit is conversational responsiveness; the decision does not itself speed up the backend. Native triggers and native Decisions delegation are optional mechanisms, not a built-in filler-sounds setting.',
    sources:[voiceGuide,live,migration],
  },
  {
    source:5,kind:'columns',title:'Atenxion voice integration',
    groups:[
      {heading:'Current implementation',bullets:['Cascaded pipeline queues fillers','Native path uses RealtimeRunner','Default model: gpt-realtime-1.5']},
      {heading:'Proposed GPT-Live adapter',bullets:['Delegate tasks to the ADK backend','Use Decisions for response choices','Coordinate speech and interruptions']},
    ],
    notes:'Local evidence: atenxion-agentic-openai/app/services/cascaded_pipeline/runtime.py starts a tool-wait loop, selects configured text by index and queues it for TTS. realtime/realtime_websocket_manager.py uses RealtimeRunner. realtime/voice_session_config.py defaults to gpt-realtime-1.5. This is the Realtime API, whereas the linked Decisions voice guide targets GPT-Live. Adding GPT-Live therefore needs a separate adapter and lifecycle integration. For an existing ADK backend, use Live client delegation and independently configured Decisions transcript triggers. Keep fast transcript reactions beside the voice session rather than running a complete ADK graph for every fragment. Use session.thinking.append for factual progress, session.instructions.append for behavior guidance, and session.commentary.append for a verified user-facing result. None guarantees a particular utterance or exact playback timing. Prerecorded clips need their own audio arbitration and cancellation path. No production voice code was changed for this presentation.',
    sources:[`${root}/atenxion-agentic-openai/app/services/cascaded_pipeline/runtime.py`,`${root}/atenxion-agentic-openai/app/services/realtime/realtime_websocket_manager.py`,`${root}/atenxion-agentic-openai/app/services/realtime/voice_session_config.py`,migration,voiceGuide],
  },
  {
    source:6,kind:'columns',title:'Proposed voice demonstration',
    groups:[
      {heading:'Fast lookup',bullets:['Answer arrives promptly','No unnecessary filler']},
      {heading:'Slow transaction lookup',bullets:['Choose a relevant acknowledgment','Continue with the verified result']},
      {heading:'Caller correction',bullets:['Stop or suppress outdated speech','Acknowledge the revised request']},
    ],
    notes:'Suggested A/B/C comparison: existing Realtime experience, GPT-Live with a well-written prompt only, and the same GPT-Live setup with Decisions-assisted response policy. Live already supports conversation while backend work runs, so fillers alone do not establish the value of Decisions. Use controlled tool delays in all variants, and label delay injection as test instrumentation. Slow-lookup example: caller asks about a duplicate charge; choose checking_transaction and allow a short acknowledgment such as “I’m checking those two charges.” Do not say the refund succeeded before the backend confirms it. Correction example: caller changes the date while a lookup is pending; advance the request revision and suppress the old acknowledgment/result. Measure longest unwanted silence, time to a useful acknowledgment, unnecessary fillers, speech overlap, stale speech after a correction, task correctness, API spend and blinded listener preference. Hearing the same task in all variants is more informative than showing a decision JSON alone. Naturalness gains remain a hypothesis.',
    sources:[live,'https://developers.openai.com/api/docs/guides/live-delegation',migration],
  },
];
export const slides=[
  ...base.slice(0,11).map((s,i)=>i===1?{...s,items:s.items.map((v,j)=>j===3?'Workflow and voice examples':v)}:s),
  ...voiceSlides,
  ...base.slice(11),
];
