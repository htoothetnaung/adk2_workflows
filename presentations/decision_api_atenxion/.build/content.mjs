const root='/home/kevin/Documents/Brillar_job/main_codebase';
const implementation=`${root}/google-adk-2.0/recipe_decision_showcase/workflows.py`;
const report=`${root}/google-adk-2.0/recipe_decision_showcase/REPORT.md`;
const adkNode='https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/classifier_node/index.md';
const adkLlm='https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/llm_classifier/index.md';
const openai='https://developers.openai.com/api/docs/guides/decisions';
const typesafe='https://docs.typesafe.ai/images';
export const slides=[
  {
    source:1, kind:'cover', title:'Decision APIs\nfor Atenxion',
    subtitle:'OpenAI Decisions, Gemini and Jev\nADK 2.13 workflow demonstrations', kicker:'Atenxion engineering',
    notes:'Opening: a decision API returns a bounded judgment that software can use. The evaluation question is whether this improves useful Atenxion workflows beyond the existing Agent Node approach. This deck follows the implemented prototypes and the supplied ChatGPT technical report. It does not present an established provider winner.',
    sources:[report,openai,adkNode],
  },
  {
    source:3, kind:'agenda', title:'Presentation outline',
    items:['Typed decisions','Providers and image support','ADK 2.13 integration','Three workflow demonstrations','Fit with the Atenxion backend','Evaluation and next steps'],
    notes:'Suggested duration: 15–20 minutes plus discussion. Spend about five minutes on concepts, five on provider and ADK integration, five on the three demos, and the remainder on evaluation. Detailed demo commands and questions are in the companion outline.',
    sources:[report],
  },
  {
    source:6, kind:'columns', title:'What a decision API returns',
    groups:[
      {heading:'Binary / predicate',bullets:['Probability that a condition holds','Example: enough evidence to answer?']},
      {heading:'Choice',bullets:['One label from a fixed set','Example: answer, review or retry']},
      {heading:'Score',bullets:['A rating against defined levels','Example: impact or completeness']},
    ],
    notes:'Input consists of relevant application state and explicit questions. Output is a typed answer, rather than a customer-facing explanation. ADK calls the Boolean primitive Binary. OpenAI calls it predicate. A score requires an ordered rubric. The same application still needs code to act on the answers. Probability values shown in an API response are estimates and need application-specific evaluation.',
    sources:[openai,'https://docs.typesafe.ai/primitives',adkNode],
  },
  {
    source:5, kind:'columns', title:'Agent Node and ClassifierNode',
    groups:[
      {heading:'Agent Node',bullets:['Plans and uses tools','Writes answers and explanations','Supports open-ended work']},
      {heading:'ClassifierNode',bullets:['Asks one bounded question','Emits a typed graph route','Saves the answer in state']},
    ],
    notes:'Both can make routing judgments. The distinction is the programming contract and the work assigned to the model. Atenxion already uses Agent Nodes to transfer to specialists. A classifier is valuable when a fixed judgment should be inspectable and reusable by code. It still needs a well-defined question and the correct input state. Adding a classifier does not automatically improve accuracy or reduce overall latency. The graph routes from the classifier answer. answer_key only controls where the full answer is saved.',
    sources:[adkNode,`${root}/google-adk-2.0/simple_decision_demo/core.py`,`${root}/atenxion-agentic-gemini-2.0/app/runtime/agent_node.py`],
  },
  {
    source:13, kind:'columns', title:'ADK 2.13 integration',
    groups:[
      {heading:'BaseClassifier',bullets:['Shared provider contract','Input, questions and typed answers']},
      {heading:'Provider implementation',bullets:['Native Gemini and Jev wrappers','Custom OpenAI Decisions adapter']},
      {heading:'ClassifierNode',bullets:['One Binary or Choice question','Routes the workflow graph']},
      {heading:'answer_key',bullets:['Stores the full answer in state','Keeps probabilities for inspection']},
    ],
    notes:'Exact imports: from google.adk.labs.classifiers import BaseClassifier, Binary, Choice, Score, ClassifierNode, LlmClassifier. Jev: from google.adk.integrations.typesafe import TypesafeClassifier. OpenAIDecisionsClassifier is a local custom BaseClassifier implementation, not a built-in ADK class. ClassifierNode is experimental in ADK 2.13. The node passes its input onward unchanged and emits one route. threshold applies to Binary, not Choice. The implementation pins google-adk to 2.13.0.',
    sources:[adkNode,adkLlm,`${root}/google-adk-2.0/recipe_decision_showcase/providers.py`,`${root}/google-adk-2.0/pyproject.toml`],
  },
  {
    source:14, kind:'comparison', title:'Three providers, one ADK contract',
    intro:'All demos use text and JSON\n* OpenAI base input rate, 3 November 2026',
    table:[
      ['Capability','OpenAI Decisions','Gemini','Jev'],
      ['ADK integration','Custom adapter','Native LlmClassifier','Native TypesafeClassifier'],
      ['Backend','Dedicated endpoint','Generative LLM','Decision model'],
      ['Images','Supported','Supported by model','Preview direct API;\nADK demo uses text'],
      ['Probabilities','Provider-returned','LLM-reported','Provider-returned'],
      ['Cost basis','$0.10 / 1M input*','Model input + output','TypeSafe model pricing'],
    ],
    notes:'OpenAI uses the dedicated POST /v1/decisions endpoint with gpt-6-luna in the current official guide. Its published base uncached input price is $0.10 per million tokens and output tokens are not charged. Cache operations, regional premiums and long-context multipliers can change costs. The guide permits 1–400 questions. This is an endpoint-specific price, not the generic Responses price. Gemini LlmClassifier uses structured generation and asks the LLM to state probabilities. Jev uses TypesafeClassifier in ADK. TypeSafe labels direct image and Box capabilities dreamer-ready; this is different from production image support and from what the ADK 2.13 adapter accepts. The implemented showcase uses text/JSON for the comparison, not image inputs. Hosted APIs do not require a locally hosted GPU. Do not infer OpenAI internal inference architecture merely from the dedicated endpoint. Pricing checked 3 November 2026.',
    sources:[openai,adkLlm,typesafe,`${root}/google-adk-2.0/recipe_decision_showcase/providers.py`],
  },
  {
    source:5, kind:'columns', title:'Probabilities and performance',
    groups:[
      {heading:'Probabilities',bullets:['High probability can still be wrong','Gemini states its own estimates','Tune thresholds on labeled cases']},
      {heading:'Performance',bullets:['Measure the complete agent chain','Count classifier and Agent calls','Compare identical inputs and tasks']},
    ],
    notes:'A top-class probability, a probability margin and a provider confidence field are different quantities. Do not assume confidence equals the maximum label probability or empirical accuracy. OpenAI advertises roughly 10× faster decisions than its Responses API; this does not establish a comparison with Gemini or Jev. We have no controlled p95, accuracy or cost winner from the new recipe demos. The pasted research report supports a benchmark, but its “best candidate” conclusion should be presented as a hypothesis rather than a measured result.',
    sources:[openai,adkLlm,report],
  },
  {
    source:5, kind:'columns', title:'One question or several questions',
    groups:[
      {heading:'ClassifierNode',bullets:['One Binary or Choice question','One automatic graph route','answer_key stores the full answer']},
      {heading:'Batched classify() call',bullets:['Several independent questions','Shared input in one request','Function Node combines the answers']},
    ],
    notes:'These are two layers, not contradictory recommendations. ClassifierNode calls the classifier for one question because the node emits one route. BaseClassifier.classify can answer multiple questions over shared input. Our evidence and trace demos use direct batched calls inside Function Nodes, followed by one classifier gate. Answers are a named mapping, such as response.answers["P2_relevant"], rather than an answer_key array. A score cannot directly serve as a ClassifierNode route. Dependent questions may need separate requests after fetching or preparing new state.',
    sources:[adkNode,implementation],
  },
  {
    source:17, kind:'timeline', title:'Demo 1: Document search', fixture:true,
    labels:['Prepare','Decide','Continue'],
    groups:[
      {heading:'Policy excerpts',bullets:['Six documents in three batches','Archived and current guidance']},
      {heading:'Enough current evidence?',bullets:['Binary ClassifierNode','Full answer saved in state']},
      {heading:'Answer or read more',bullets:['Yes: bank-policy Agent','No: next bounded batch']},
    ],
    notes:'Synthetic fixture, intended behavior, not a recorded live result. Customer question: Can Atenxion reverse a duplicate card charge before settlement? The first batch has an archived FAQ and an irrelevant security FAQ. The second has current operations and dispute policy. A sufficient-evidence judgment can avoid examining the third batch. The final negative branch after three batches invokes a review Agent. Show recipe_document_stop_jev, recipe_document_stop_gemini or recipe_document_stop_openai in the existing explorer. Inspect document_gate_1, document_gate_2 and document_progress. The prototype does not yet measure token or dollar savings and does not implement a full-scan benchmark. Inspired by the high-volume-document-analyzer recipe.',
    sources:[implementation,`${root}/google-adk-2.0/recipe_decision_showcase/fixtures.py`,'https://github.com/google/adk-recipes/blob/main/contrib/python/high-volume-document-analyzer/README.md'],
  },
  {
    source:17, kind:'timeline', title:'Demo 2: Policy evidence audit', fixture:true,
    labels:['Retrieve','Evaluate','Route'],
    groups:[
      {heading:'Four policy passages',bullets:['Current, archived and untrusted','A duplicate-charge question']},
      {heading:'Eight batched checks',bullets:['Relevance and instruction checks','Code selects current evidence']},
      {heading:'Answerability gate',bullets:['One Binary ClassifierNode','Answer Agent or review Agent']},
    ],
    notes:'Synthetic fixture, intended behavior, not a recorded live result. The question asks whether a settled duplicate charge guarantees an immediate refund. A single classify() request asks two questions per passage: relevance and instruction-like content. Code also uses the known source status. Archived and untrusted sources are excluded from selected_evidence even if their model scores look favorable. Important implementation detail: the current payload also includes rejected_evidence for audit context, so do not claim those excerpts are physically removed from the Agent prompt. The Agent is instructed to rely only on selected_evidence. This prototype filters and checks answerability before generation. It does not yet verify the final generated answer claim by claim. Inspect passage_answers, passage_audit and policy_answerability. Inspired by ADK RAG and LLM Auditor recipes plus TypeSafe’s RAG-passage cookbook.',
    sources:[implementation,'https://github.com/google/adk-recipes/blob/main/contrib/python/llm-auditor/README.md','https://docs.typesafe.ai/cookbooks/classifying_rag_passages'],
  },
  {
    source:17, kind:'timeline', title:'Demo 3: Recurring trace failures', fixture:true,
    labels:['Observe','Evaluate','Investigate'],
    groups:[
      {heading:'Four completed runs',bullets:['Goals, tool results and replies','Three share a failure pattern']},
      {heading:'Batched outcome checks',bullets:['One question for each run','A gate for recurring defects']},
      {heading:'Specialist investigation',bullets:['Agent reviews repeated failures','Clear branch ends without it']},
    ],
    notes:'Synthetic fixture, intended behavior, not a recorded live result. Three transaction-query runs show a ledger timeout while the Agent claims a refund is complete. The fourth products-information run is healthy. One classify() call scores the four runs. A separate ClassifierNode asks whether at least two show the same material unresolved failure. A positive route invokes an investigator Agent that cites run IDs and proposes an investigation without claiming a proven root cause. Inspect trace_radar and recurring_defect_decision. This package does not yet ingest production telemetry, schedule evaluations or persist trends. It demonstrates the decision boundary inspired by the Ambient Quality Agent recipe.',
    sources:[implementation,'https://github.com/google/adk-recipes/blob/main/core/python/ambient-quality-agent/README.md'],
  },
  {
    source:5, kind:'columns', title:'Fit with the Atenxion backend',
    groups:[
      {heading:'Existing backend',bullets:['Compiles Agent Chains into ADK graphs','Uses Agents, Functions and branches','Supports state and approval flows']},
      {heading:'Builder extension to evaluate',bullets:['A persisted classifier node type','Provider, question and answer_key','Validated routes and thresholds']},
    ],
    notes:'Checked the actual atenxion-agentic-gemini-2.0 backend. app/runtime/agent_chain/agent_generator.py implements AgentChainAdkCompiler and imports the Agent builder, Function Nodes, conditional routing, human approval and bounded-cycle support. The workflow model and compiler do not currently expose a native classifier node type. The recipe implementations live in google-adk-2.0 and are discoverable by its existing custom_web_app explorer. They have not been integrated into the production Atenxion builder schema or persisted plans. A product pilot needs schema, validation, compiler, state mapping, serialization and frontend fields, not only an API adapter.',
    sources:[`${root}/atenxion-agentic-gemini-2.0/app/runtime/agent_chain/agent_generator.py`,`${root}/atenxion-agentic-gemini-2.0/app/workflows/models.py`,report],
  },
  {
    source:13, kind:'columns', title:'Potential value to measure',
    groups:[
      {heading:'Less repeated work',bullets:['Documents scanned','Total model calls and API spend']},
      {heading:'Better evidence selection',bullets:['Answer correctness','Unsupported claims and review rate']},
      {heading:'Visible decisions',bullets:['Stored typed judgments','Thresholds tested on real cases']},
      {heading:'Focused investigations',bullets:['Useful recurring defects found','Investigator effort per issue']},
    ],
    notes:'These are product hypotheses and proposed measurements, not achieved improvements. An Agent Node can also perform all three tasks. The comparison should establish whether explicit typed decisions provide better economics, behavior or observability for Atenxion. Include end-to-end p50 and p95 latency, human-review rate and false-positive/negative consequences alongside accuracy. Reusing stored judgments can support threshold experiments without recomputing inference only when the underlying evidence and question meaning are unchanged.',
    sources:[report,'https://docs.typesafe.ai/concepts/how-to-build-with-system-one'],
  },
  {
    source:19, kind:'stats', title:'Current implementation status',
    intro:'ADK 2.13 prototypes\nGraph validation complete. Live benchmark pending.',
    values:['3','9','11'], labels:['Workflow patterns','Provider variants','Offline tests passed'],
    notes:'Implementation status from the 2 November 2026 report: three patterns times three providers yields nine wrapper entries. Graph construction and explorer serialization were verified, and the focused suite passed 11 offline tests, including an ADK Runner execution using a test double. These counts are implementation facts, not performance evidence. Application runs call real endpoints; there is no demo mock-mode switch. Live end-to-end runs and the fair cost/accuracy baseline were not completed. Downstream Agent Nodes use Gemini by default, so Jev or OpenAI decision runs also need Gemini access when those branches execute. All fixture bank policies and traces are synthetic. This is an experiment in google-adk-2.0, not a production deployment.',
    sources:[report,`${root}/google-adk-2.0/recipe_decision_showcase/test_workflows.py`],
  },
  {
    source:17, kind:'timeline', title:'Evaluation before a builder rollout',
    labels:['Baseline','Benchmark','Pilot'],
    groups:[
      {heading:'One labeled dataset',bullets:['Representative Atenxion cases','Existing Agent Node baseline']},
      {heading:'Three provider variants',bullets:['Accuracy, p95 latency and spend','Threshold and review trade-offs']},
      {heading:'One builder workflow',bullets:['Choose the workflow with most value','Expand when results justify it']},
    ],
    notes:'Recommended sequence: choose one useful workflow and label representative cases, including missing evidence, ambiguous input, archived policy and tool failure. Keep the same input state, model budget and success criteria across the Agent-only baseline and provider variants. Measure the complete chain, not only classifier inference. First consider document early-stop because its avoided work is easy to inspect, or trace review if production logs are already accessible. Only then decide whether a persisted Atenxion builder node earns the engineering work. No provider winner is established by the current prototypes.',
    sources:[report],
  },
  {
    source:26, kind:'cover', title:'A measured pilot\nfor Atenxion',
    subtitle:'Three providers\nOne Agent Node baseline\nMeasured product value', kicker:'Discussion',
    notes:'Closing discussion: Which workflow has enough volume and clear success criteria to justify a pilot? What error is most costly? Which data can the team label? The proposal is a controlled evaluation of the implemented workflows, followed by a narrow builder integration if the results justify it. Existing routing is a legitimate baseline and may remain the best choice for some tasks.',
    sources:[report],
  },
];
