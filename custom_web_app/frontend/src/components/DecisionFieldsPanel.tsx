import { useEffect, useMemo, useState } from "react";
import {
  fetchJevDecisionTemplates,
  refineJevDecision,
  runJevDecision,
  type JevDecisionRefineResult,
  type JevDecisionRunResult,
  type JevDecisionTemplate,
} from "../api/client";
import type {
  DecisionCanvasNodeData,
  DecisionOutputSource,
  DecisionPolicyRule,
  DecisionPredicate,
  DecisionQuestion,
  DecisionQuestionType,
  DecisionRoute,
  DecisionStateMapping,
} from "../types";
import { createRouteId } from "../types";

type DecisionFieldsPanelProps = {
  node: DecisionCanvasNodeData;
  availableOutputs: DecisionOutputSource[];
  onChange: (patch: Partial<DecisionCanvasNodeData>) => void;
  onClose: () => void;
};

type Tab = "setup" | "policy" | "test";

const TEMPLATE_HELP: Record<string, string> = {
  intent_routing: "Send a request to the best specialist.",
  input_guardrails: "Check a request before an agent acts on it.",
  rag_evidence: "Check retrieved passages before they reach the answer agent.",
  extraction_verification: "Compare extracted values with the source document.",
  tool_response: "Check whether a tool result is safe and usable.",
  tool_output_validation: "Automatically validate generic tools, RAG evidence, or document extraction.",
  answer_validation: "Check an agent answer before it reaches the user.",
  memory_admission: "Decide whether a fact is safe and useful to remember.",
  browser_action: "Check a proposed browser action before execution.",
};

const QUESTION_TYPE_LABELS: Record<DecisionQuestionType, string> = {
  choice: "Pick one",
  noul: "Yes or no",
  score: "Rating scale",
};

const METRIC_LABELS: Record<DecisionPredicate["metric"], string> = {
  value: "Jev's answer",
  confidence: "Jev's certainty",
  probability: "an option's likelihood",
};

const OPERATOR_LABELS: Record<DecisionPredicate["operator"], string> = {
  eq: "is",
  neq: "is not",
  gte: "is at least",
  lte: "is at most",
};

const TAB_LABELS: Record<Tab, string> = {
  setup: "Setup",
  policy: "Policy",
  test: "Test",
};

function readableId(value: string) {
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function questionLabel(question: DecisionQuestion) {
  const text = question.instructions.trim().replace(/\s+/g, " ");
  return text.length > 64 ? `${text.slice(0, 61)}…` : text || readableId(question.id);
}

function availableMetrics(question: DecisionQuestion | undefined): DecisionPredicate["metric"][] {
  if (question?.type === "noul") return ["value"];
  if (question?.type === "score") return ["value", "confidence"];
  return ["value", "confidence", "probability"];
}

function metricLabel(metric: DecisionPredicate["metric"], question: DecisionQuestion | undefined) {
  if (metric === "value" && question?.type === "noul") return "Yes likelihood";
  if (metric === "value" && question?.type === "choice") return "Selected option";
  if (metric === "value" && question?.type === "score") return "Rating";
  return METRIC_LABELS[metric];
}

function routeList(
  rules: DecisionPolicyRule[],
  defaultRoute: string,
  failureRoute: string,
  existing: DecisionRoute[] = [],
): DecisionRoute[] {
  const known = new Map(existing.map((route) => [route.route, route]));
  return [...new Set([
    ...existing.map((route) => route.route),
    ...rules.map((rule) => rule.route),
    defaultRoute,
    failureRoute,
  ].filter(Boolean))].map((route) => known.get(route) ?? { id: createRouteId(), route, label: route });
}

function forkQuestion(question: DecisionQuestion): DecisionQuestion {
  return {
    ...question,
    criteria: Array.isArray(question.criteria) ? [...question.criteria] : { ...question.criteria },
  };
}

function forkFixture(fixture: NonNullable<JevDecisionTemplate["test_fixtures"]>[number], index: number) {
  return {
    ...fixture,
    id: `${fixture.id}_${createRouteId()}`,
    name: fixture.name || `Test case ${index + 1}`,
    state: structuredClone(fixture.state),
  };
}

function forkTemplate(template: JevDecisionTemplate): Pick<
  DecisionCanvasNodeData,
  | "templateId"
  | "templateVersion"
  | "isForked"
  | "stateMappings"
  | "questions"
  | "policyRules"
  | "defaultRoute"
  | "failureRoute"
  | "model"
  | "timeoutSeconds"
  | "routes"
  | "testFixtures"
> {
  const rules = template.policy_rules.map((rule, index) => ({
    ...rule,
    id: `rule_${index + 1}`,
    predicates: rule.predicates.map((predicate) => ({ ...predicate, id: createRouteId() })),
  })) as DecisionPolicyRule[];
  return {
    templateId: template.id,
    templateVersion: template.version,
    isForked: true,
    stateMappings: template.state_mappings.map((mapping) => ({ ...mapping, id: createRouteId() })),
    questions: template.questions.map(forkQuestion),
    policyRules: rules,
    defaultRoute: template.default_route,
    failureRoute: template.failure_route,
    model: template.model,
    timeoutSeconds: template.timeout_seconds,
    testFixtures: (template.test_fixtures ?? []).map(forkFixture),
    routes: routeList(rules, template.default_route, template.failure_route),
  };
}

function withGeneratedIds(
  result: JevDecisionRefineResult,
  existingRoutes: DecisionRoute[],
  availableOutputs: DecisionOutputSource[],
  existingMappings: DecisionStateMapping[],
): {
  patch: Pick<DecisionCanvasNodeData, "stateMappings" | "questions" | "policyRules" | "defaultRoute" | "failureRoute" | "routes">;
  mappingReviews: MappingReview[];
} {
  const rules = result.policy_rules.map((rule, index) => ({
    ...rule,
    id: `rule_${index + 1}`,
    predicates: rule.predicates.map((predicate) => ({ ...predicate, id: createRouteId() })),
  })) as DecisionPolicyRule[];
  const generatedMappings = result.state_mappings.length
    ? result.state_mappings
    : existingMappings.map(({ id: _id, ...mapping }) => mapping);
  const resolvedMappings = resolveMappings(generatedMappings, availableOutputs, existingMappings);
  return {
    patch: {
      stateMappings: resolvedMappings.mappings,
      questions: result.questions.map(forkQuestion),
      policyRules: rules,
      defaultRoute: result.default_route,
      failureRoute: result.failure_route,
      routes: routeList(rules, result.default_route, result.failure_route, existingRoutes),
    },
    mappingReviews: resolvedMappings.reviews,
  };
}

function updateQuestion(questions: DecisionQuestion[], id: string, patch: Partial<DecisionQuestion>) {
  return questions.map((question) => question.id === id ? { ...question, ...patch } : question);
}

function updateMapping(mappings: DecisionStateMapping[], id: string, patch: Partial<DecisionStateMapping>) {
  return mappings.map((mapping) => mapping.id === id ? { ...mapping, ...patch } : mapping);
}

function mappingSourceType(mapping: DecisionStateMapping): NonNullable<DecisionStateMapping["source_type"]> {
  if (mapping.source_type) return mapping.source_type;
  if (mapping.source === "state.request" || mapping.source === "input.request") return "user_request";
  return "workflow_state";
}

function safeFieldPath(value: string): string {
  return value
    .split(".")
    .map((part) => part.trim().replace(/[^A-Za-z0-9_]/g, ""))
    .filter(Boolean)
    .join(".");
}

function outputSourcePath(outputKey: string, fieldPath?: string | null): string {
  const field = safeFieldPath(fieldPath ?? "");
  return `state.${outputKey}${field ? `.${field}` : ""}`;
}

type MappingReview = {
  alias: string;
  source: string;
  message: string;
};

type MappingResolution = {
  mapping: DecisionStateMapping;
  review?: MappingReview;
};

const BUILTIN_STATE_KEYS = new Set([
  "request", "route", "tool_result", "specialist_answer", "document",
  "document_text", "extracted", "query", "passages", "passage", "tool_kind",
  "last_action_node", "last_agent_node", "retry_attempts", "metrics", "bank",
  "demo_retry",
]);

function latestOutput(outputs: DecisionOutputSource[], nodeType: DecisionOutputSource["nodeType"]) {
  return [...outputs].reverse().find((output) => output.nodeType === nodeType);
}

function resolveMapping(
  mapping: DecisionStateMapping,
  availableOutputs: DecisionOutputSource[],
  existingMappings: DecisionStateMapping[] = [],
): MappingResolution {
  const source = mapping.source.trim();
  const parts = source.split(".");
  const root = parts[0];
  const pathRoot = parts[1] ?? "";
  const sourceField = parts.slice(2).join(".") || null;
  const sourceType = mapping.source_type;
  const isUserRequest = sourceType === "user_request" || source === "state.request" || source === "input.request";

  if (isUserRequest) {
    return { mapping: { ...mapping, source: "state.request", source_type: "user_request", node_id: null, output_key: null, field_path: null } };
  }

  const preferredType = sourceType === "previous_agent_output" ? "agent" : sourceType === "previous_action_output" ? "action" : null;
  let output = mapping.output_key ? availableOutputs.find((candidate) => candidate.outputKey === mapping.output_key) : undefined;

  // Shared aliases are resolved to the nearest compatible upstream node.
  if (!output && (mapping.alias === "tool_result" || mapping.alias === "evidence" || pathRoot === "tool_result")) output = latestOutput(availableOutputs, "action");
  if (!output && (mapping.alias === "specialist_answer" || pathRoot === "specialist_answer")) output = latestOutput(availableOutputs, "agent");
  if (!output && pathRoot) output = availableOutputs.find((candidate) => candidate.outputKey === pathRoot);
  if (!output && preferredType) output = latestOutput(availableOutputs, preferredType);

  if (output) {
    if (preferredType && output.nodeType !== preferredType) {
      return { mapping, review: { alias: mapping.alias, source, message: `AI selected ${mapping.source_type}, but the connected output is a ${output.nodeType}.` } };
    }
    const fieldPath = mapping.field_path || sourceField;
    if (fieldPath && !output.fieldPaths.includes(fieldPath)) {
      return { mapping, review: { alias: mapping.alias, source, message: `${output.nodeName} does not advertise the field ${fieldPath}.` } };
    }
    return {
      mapping: {
        ...mapping,
        source: outputSourcePath(output.outputKey, fieldPath),
        source_type: output.nodeType === "agent" ? "previous_agent_output" : "previous_action_output",
        node_id: output.nodeId,
        output_key: output.outputKey,
        field_path: fieldPath,
      },
    };
  }

  if (root === "state" && BUILTIN_STATE_KEYS.has(pathRoot)) return { mapping: { ...mapping, source_type: "workflow_state" } };

  const existing = existingMappings.find((candidate) => candidate.alias === mapping.alias);
  if (existing) {
    return { mapping: existing, review: { alias: mapping.alias, source, message: `No connected output matches ${source}; kept the existing mapping for human review.` } };
  }
  return { mapping: { ...mapping, source_type: "workflow_state" }, review: { alias: mapping.alias, source, message: "No connected upstream output or known workflow-state key matches this suggestion." } };
}

function resolveMappings(
  mappings: Array<Omit<DecisionStateMapping, "id">>,
  availableOutputs: DecisionOutputSource[],
  existingMappings: DecisionStateMapping[] = [],
): { mappings: DecisionStateMapping[]; reviews: MappingReview[] } {
  const reviews: MappingReview[] = [];
  const resolved = mappings.map((mapping) => {
    const result = resolveMapping({ ...mapping, id: createRouteId() }, availableOutputs, existingMappings);
    if (result.review) reviews.push(result.review);
    return result.mapping;
  });
  return { mappings: resolved, reviews };
}

function updateRule(rules: DecisionPolicyRule[], id: string, patch: Partial<DecisionPolicyRule>) {
  return rules.map((rule) => rule.id === id ? { ...rule, ...patch } : rule);
}

function updatePredicate(predicates: DecisionPredicate[], id: string, patch: Partial<DecisionPredicate>) {
  return predicates.map((predicate) => predicate.id === id ? { ...predicate, ...patch } : predicate);
}

function parseExpected(value: string): string | number | boolean {
  if (value === "true") return true;
  if (value === "false") return false;
  if (value.trim() !== "" && Number.isFinite(Number(value))) return Number(value);
  return value;
}

function previewState(stateText: string, mappings: DecisionStateMapping[]) {
  try {
    const parsed = JSON.parse(stateText) as Record<string, unknown>;
    const resolved: Record<string, unknown> = {};
    const missing: string[] = [];
    for (const mapping of mappings) {
      const parts = mapping.source.split(".");
      let cursor: unknown = parts[0] === "state" ? parsed : parsed.input;
      for (const part of parts.slice(1)) {
        cursor = cursor && typeof cursor === "object" && !Array.isArray(cursor)
          ? (cursor as Record<string, unknown>)[part]
          : undefined;
      }
      if (cursor === undefined) {
        if (mapping.required) missing.push(mapping.alias);
      } else {
        resolved[mapping.alias] = cursor;
      }
    }
    return { resolved, missing };
  } catch {
    return { resolved: {}, missing: ["Sample input is not valid JSON"] };
  }
}

export function DecisionFieldsPanel({ node, availableOutputs, onChange, onClose }: DecisionFieldsPanelProps) {
  const [tab, setTab] = useState<Tab>("setup");
  const [templates, setTemplates] = useState<Record<string, JevDecisionTemplate>>({});
  const [templateError, setTemplateError] = useState<string | null>(null);
  const [sampleState, setSampleState] = useState("");
  const [sampleTemplateId, setSampleTemplateId] = useState<string | null>(null);
  const [runResult, setRunResult] = useState<JevDecisionRunResult | null>(null);
  const [fixtureResults, setFixtureResults] = useState<Record<string, { route: string; pass: boolean }>>({});
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [refining, setRefining] = useState(false);
  const [refineError, setRefineError] = useState<string | null>(null);
  const [refineSummary, setRefineSummary] = useState<string | null>(null);
  const [mappingReviews, setMappingReviews] = useState<MappingReview[]>([]);
  const [builderNotes, setBuilderNotes] = useState(node.builderNotes ?? "");
  const template = templates[node.templateId];
  const selectableTemplates = Object.values(templates).filter((item) => !item.deprecated || item.id === node.templateId);
  // Templates are immutable catalog entries, but every canvas node gets its
  // own editable snapshot. This keeps experiments isolated without forcing
  // builders through a separate "Customize" step.
  const canEdit = node.isForked || node.templateId === "custom";
  const statePreview = useMemo(() => previewState(sampleState, node.stateMappings), [node.stateMappings, sampleState]);

  useEffect(() => {
    let active = true;
    fetchJevDecisionTemplates()
      .then((response) => { if (active) setTemplates(response.templates); })
      .catch((error: Error) => { if (active) setTemplateError(error.message); });
    return () => { active = false; };
  }, []);

  const setConfig = (patch: Partial<DecisionCanvasNodeData>) => onChange(patch);
  useEffect(() => {
    if (node.isForked || node.templateId === "custom") return;
    const preset = templates[node.templateId];
    if (preset) setConfig(forkTemplate(preset));
  }, [node.isForked, node.templateId, templates]);

  useEffect(() => {
    // Older saved drafts may already be forked but have no fixtures because
    // fixtures were added after the draft was created. Seed only an empty
    // list; never overwrite builder-owned test cases.
    if (!template || node.testFixtures.length > 0 || !template.test_fixtures?.length) return;
    setConfig({ testFixtures: template.test_fixtures.map(forkFixture) });
  }, [node.testFixtures.length, template, node.templateId]);

  useEffect(() => {
    if (!template || sampleTemplateId === node.templateId) return;
    const fixture = node.testFixtures[0] ?? template.test_fixtures?.[0];
    if (fixture) setSampleState(JSON.stringify(fixture.state, null, 2));
    else setSampleState(JSON.stringify({}, null, 2));
    setSampleTemplateId(node.templateId);
    setRunResult(null);
    setRunError(null);
  }, [node.templateId, node.testFixtures, sampleTemplateId, template]);

  const selectTemplate = (templateId: string) => {
    const selected = templates[templateId];
    if (selected) setConfig(forkTemplate(selected));
  };
  const autoWireInputs = () => {
    if (!availableOutputs.length) {
      setRunError("Connect an Action/tool before this Decision node first.");
      return;
    }
    const result = node.stateMappings.reduce<{ mappings: DecisionStateMapping[]; reviews: MappingReview[] }>((current, mapping) => {
      const resolved = resolveMapping(mapping, availableOutputs, node.stateMappings);
      current.mappings.push(resolved.mapping);
      if (resolved.review) current.reviews.push(resolved.review);
      return current;
    }, { mappings: [], reviews: [] });
    setConfig({ stateMappings: result.mappings });
    setMappingReviews(result.reviews);
    setRunError(result.reviews.length ? "Some inputs need builder review; unresolved mappings were preserved safely." : null);
  };
  const addMapping = () => setConfig({ stateMappings: [...node.stateMappings, { id: createRouteId(), alias: `input_${node.stateMappings.length + 1}`, source: "state.request", required: false, source_type: "workflow_state" }] });
  const addQuestion = () => setConfig({ questions: [...node.questions, { id: `evaluation_${node.questions.length + 1}`, type: "noul", instructions: "Does this input meet the requirement?", criteria: { true: "The requirement is clearly met.", false: "The requirement is not met." }, enabled: true }] });
  const addRule = () => {
    const questionId = node.questions[0]?.id ?? "evaluation_1";
    const nextRule: DecisionPolicyRule = { id: `rule_${node.policyRules.length + 1}`, match: "all", predicates: [{ id: createRouteId(), question_id: questionId, metric: "value", operator: "gte", expected: 0.8 }], route: "review" };
    const policyRules = [...node.policyRules, nextRule];
    setConfig({ policyRules, routes: routeList(policyRules, node.defaultRoute, node.failureRoute, node.routes) });
  };

  const refineQuestions = async () => {
    if (builderNotes.trim().length < 8) {
      setRefineError("Describe what Jev should check and what outcomes you want.");
      return;
    }
    setRefining(true);
    setRefineError(null);
    setRefineSummary(null);
    try {
      const result = await refineJevDecision(builderNotes, node);
      const generated = withGeneratedIds(result, node.routes, availableOutputs, node.stateMappings);
      setConfig({ templateId: "custom", templateVersion: 1, isForked: true, builderNotes, ...generated.patch });
      setMappingReviews(generated.mappingReviews);
      setRefineSummary(result.summary || "Created a structured Jev evaluation from your instructions.");
      setTab("policy");
    } catch (error) {
      setRefineError(error instanceof Error ? error.message : "Question generation failed.");
    } finally {
      setRefining(false);
    }
  };

  const run = async () => {
    setRunError(null);
    let state: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(sampleState);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Sample input must be a JSON object.");
      state = parsed as Record<string, unknown>;
    } catch (error) {
      setRunError(error instanceof Error ? error.message : "Invalid sample input JSON.");
      return;
    }
    setRunning(true);
    try { setRunResult(await runJevDecision(node, state)); }
    catch (error) { setRunError(error instanceof Error ? error.message : "Jev evaluation failed."); }
    finally { setRunning(false); }
  };

  const addFixture = () => {
    try {
      const state = JSON.parse(sampleState) as Record<string, unknown>;
      setConfig({ testFixtures: [...node.testFixtures, { id: createRouteId(), name: `Test case ${node.testFixtures.length + 1}`, state, expected_route: runResult?.route ?? node.defaultRoute }] });
    } catch { setRunError("Fix the sample input before saving a test case."); }
  };

  const runFixture = async (fixtureId: string, state: Record<string, unknown>, expectedRoute?: string | null) => {
    try {
      const result = await runJevDecision(node, state);
      setFixtureResults((current) => ({ ...current, [fixtureId]: { route: result.route, pass: !expectedRoute || result.route === expectedRoute } }));
    } catch (error) { setRunError(error instanceof Error ? error.message : "Test case failed."); }
  };

  const questionErrors = useMemo(() => {
    const ids = node.questions.map((question) => question.id);
    return ids.length !== new Set(ids).size ? "Evaluation names must be unique." : null;
  }, [node.questions]);

  return <>
    <button type="button" className="fields-panel__backdrop" onClick={onClose} />
    <aside className="fields-panel fields-panel--wide" role="dialog" aria-label="Jev decision settings">
      <header className="fields-panel__header decision-panel__header">
        <div><h2>{node.name}</h2><p>Legacy Jev policy · custom mappings inside an ADK FunctionNode, not a native ClassifierNode</p></div>
        <button type="button" className="fields-panel__close" onClick={onClose} aria-label="Close">×</button>
      </header>
      <nav className="decision-tabs" aria-label="Jev decision settings">
        {(["setup", "policy", "test"] as Tab[]).map((value) => <button key={value} type="button" className={tab === value ? "decision-tabs__button decision-tabs__button--active" : "decision-tabs__button"} onClick={() => setTab(value)}>{TAB_LABELS[value]}</button>)}
      </nav>
      <div className="fields-panel__body decision-panel__body">
        {tab === "setup" ? <>
          <label className="router-panel__field"><span>Name</span><input value={node.name} disabled={!canEdit} onChange={(event) => setConfig({ name: event.target.value, label: event.target.value })} /></label>
          <label className="router-panel__field"><span>Decision type</span><select value={node.templateId} onChange={(event) => selectTemplate(event.target.value)}>{selectableTemplates.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}{node.templateId === "custom" ? <option value="custom">Custom decision</option> : null}</select></label>
          <p className="decision-panel__help">{TEMPLATE_HELP[node.templateId] ?? "Make a focused semantic decision from workflow data."}</p>
          {canEdit ? <div className="decision-panel__preset"><div><strong>Editable decision</strong><span>This node has its own editable copy of the selected template.</span></div>{template ? <button type="button" onClick={() => setConfig(forkTemplate(template))}>Reset to template</button> : null}</div> : <p className="decision-panel__help">Loading the editable decision template…</p>}

          <section className="decision-panel__section">
            <div className="decision-panel__section-heading"><div><h3>Input data</h3><p>Select the workflow data Jev should evaluate.</p></div>{canEdit ? <div className="decision-panel__section-actions"><button type="button" onClick={autoWireInputs}>Auto-wire tool output</button><button type="button" onClick={addMapping}>+ Add input</button></div> : null}</div>
            {mappingReviews.length ? <p className="decision-panel__error">{mappingReviews.length} suggested input{mappingReviews.length === 1 ? "" : "s"} need builder review. The mapping{mappingReviews.length === 1 ? " is" : "s are"} still visible below and will fail closed if required data is unavailable.</p> : null}
            <div className="decision-input-list">{node.stateMappings.map((mapping) => {
              const sourceType = mappingSourceType(mapping);
              const compatibleOutputs = availableOutputs.filter((output) => sourceType === "previous_agent_output" ? output.nodeType === "agent" : sourceType === "previous_action_output" ? output.nodeType === "action" : true);
              return <article key={mapping.id} className="decision-input-card">
                <div className="decision-input-card__header">
                  <input aria-label="Input name" value={mapping.alias} disabled={!canEdit} onChange={(event) => setConfig({ stateMappings: updateMapping(node.stateMappings, mapping.id, { alias: event.target.value }) })} />
                  {canEdit ? <button type="button" aria-label={`Remove ${mapping.alias}`} onClick={() => setConfig({ stateMappings: node.stateMappings.filter((entry) => entry.id !== mapping.id) })}>×</button> : null}
                </div>
                <label className="router-panel__field"><span>Input source</span><select value={sourceType} disabled={!canEdit} onChange={(event) => {
                  const nextType = event.target.value as NonNullable<DecisionStateMapping["source_type"]>;
                  const first = availableOutputs.find((output) => nextType === "previous_agent_output" ? output.nodeType === "agent" : nextType === "previous_action_output" ? output.nodeType === "action" : false);
                  const patch: Partial<DecisionStateMapping> = nextType === "user_request"
                    ? { source_type: nextType, source: "state.request", node_id: null, output_key: null, field_path: null }
                    : nextType === "workflow_state"
                      ? { source_type: nextType, source: "state.request", node_id: null, output_key: null, field_path: null }
                      : first
                        ? { source_type: nextType, node_id: first.nodeId, output_key: first.outputKey, field_path: null, source: outputSourcePath(first.outputKey) }
                        : { source_type: nextType, node_id: null, output_key: null, field_path: null, source: "state.request" };
                  setConfig({ stateMappings: updateMapping(node.stateMappings, mapping.id, patch) });
                }}>
                  <option value="workflow_state">Workflow state</option>
                  <option value="previous_agent_output">Previous agent output</option>
                  <option value="previous_action_output">Previous action/tool output</option>
                  <option value="user_request">Current user request</option>
                </select></label>
                {sourceType === "workflow_state" ? <label className="router-panel__field"><span>Safe state path</span><input value={mapping.source} disabled={!canEdit} onChange={(event) => setConfig({ stateMappings: updateMapping(node.stateMappings, mapping.id, { source: event.target.value }) })} placeholder="state.request" /></label> : null}
                {sourceType === "user_request" ? <p className="decision-panel__technical-note">Reads <code>state.request</code></p> : null}
                {sourceType === "previous_agent_output" || sourceType === "previous_action_output" ? <>
                  <label className="router-panel__field"><span>Previous node → output key</span><select value={mapping.node_id ?? ""} disabled={!canEdit || compatibleOutputs.length === 0} onChange={(event) => {
                    const selected = compatibleOutputs.find((output) => output.nodeId === event.target.value);
                    if (!selected) return;
                    setConfig({ stateMappings: updateMapping(node.stateMappings, mapping.id, { node_id: selected.nodeId, output_key: selected.outputKey, source: outputSourcePath(selected.outputKey, mapping.field_path) }) });
                  }}><option value="">Select previous output</option>{compatibleOutputs.map((output) => <option key={output.nodeId} value={output.nodeId}>{output.nodeName} → {output.outputKey}</option>)}</select></label>
                  <label className="router-panel__field"><span>Output field (optional)</span><input list={`output-fields-${mapping.id}`} value={mapping.field_path ?? ""} disabled={!canEdit || !mapping.output_key} onChange={(event) => {
                    const fieldPath = safeFieldPath(event.target.value);
                    setConfig({ stateMappings: updateMapping(node.stateMappings, mapping.id, { field_path: fieldPath || null, source: outputSourcePath(mapping.output_key ?? "request", fieldPath) }) });
                  }} placeholder="Select or type a nested field" /><datalist id={`output-fields-${mapping.id}`}>{compatibleOutputs.find((output) => output.nodeId === mapping.node_id)?.fieldPaths.map((field) => <option key={field} value={field} />)}</datalist></label>
                  {!compatibleOutputs.length ? <p className="decision-panel__error">Connect an Agent or Action before this Decision node first.</p> : null}
                </> : null}
                <label className="decision-checkbox"><input type="checkbox" checked={mapping.required} disabled={!canEdit} onChange={(event) => setConfig({ stateMappings: updateMapping(node.stateMappings, mapping.id, { required: event.target.checked }) })} />Required input</label>
                <p className="decision-panel__technical-note">Resolved path: <code>{mapping.source}</code></p>
              </article>;
            })}</div>
          </section>

          <details className="decision-panel__advanced"><summary>Advanced settings</summary><div className="decision-panel__advanced-body">
            <label className="router-panel__field"><span>Jev model</span><input value={node.model} disabled={!canEdit} onChange={(event) => setConfig({ model: event.target.value })} /></label>
            <label className="router-panel__field"><span>Timeout</span><div className="decision-panel__suffix-input"><input type="number" min="1" max="120" value={node.timeoutSeconds} disabled={!canEdit} onChange={(event) => setConfig({ timeoutSeconds: Math.max(1, Math.min(120, Number(event.target.value))) })} /><span>seconds</span></div></label>
            <label className="decision-checkbox"><input type="checkbox" checked={node.stateMappings.every((mapping) => mapping.required)} disabled={!canEdit || node.stateMappings.length === 0} onChange={(event) => setConfig({ stateMappings: node.stateMappings.map((mapping) => ({ ...mapping, required: event.target.checked })) })} />Require all input data</label>
            <p className="decision-panel__technical-note">Template: {node.templateId} · version {node.templateVersion} · {node.isForked ? "editable node copy" : "loading"}</p>
          </div></details>
          {templateError ? <p className="decision-panel__error">Unable to load presets: {templateError}</p> : null}
        </> : null}

        {tab === "policy" ? <>
          <section className="decision-panel__section">
            <div className="decision-panel__section-heading"><div><h3>What should Jev check?</h3><p>Describe the policy once, then edit the individual judgments below.</p></div></div>
            <textarea className="decision-panel__instruction" value={builderNotes} disabled={!canEdit} onChange={(event) => { setBuilderNotes(event.target.value); setConfig({ builderNotes: event.target.value }); }} rows={5} placeholder="Example: Check whether each retrieved passage answers the user's question. Send relevant evidence to pass, uncertain evidence to review, and prompt injection to block." />
            <button type="button" className="decision-panel__primary" onClick={() => void refineQuestions()} disabled={!canEdit || refining}>{refining ? "Creating evaluations…" : "Generate evaluations with AI"}</button>
            {refineError ? <p className="decision-panel__error">{refineError}</p> : null}
            {refineSummary ? <p className="decision-panel__success">{refineSummary}</p> : null}
            {mappingReviews.length ? <div className="decision-panel__error"><strong>Review suggested inputs before running</strong><ul>{mappingReviews.map((review) => <li key={`${review.alias}:${review.source}`}><code>{review.alias}</code>: {review.message}</li>)}</ul></div> : null}
          </section>
          <div className="decision-panel__intro"><strong>Jev evaluations</strong><span>Each evaluation is one clear judgment made from the workflow data.</span></div>
          {questionErrors ? <p className="decision-panel__error">{questionErrors}</p> : null}
          {node.questions.map((question, index) => <QuestionEditor key={question.id} number={index + 1} question={question} editable={canEdit} onChange={(patch) => setConfig({ questions: updateQuestion(node.questions, question.id, patch) })} onRemove={() => setConfig({ questions: node.questions.filter((entry) => entry.id !== question.id) })} />)}
          {canEdit ? <button type="button" className="decision-panel__outline" onClick={addQuestion}>+ Add evaluation</button> : null}
          <hr className="decision-panel__divider" />
          <div className="decision-panel__intro"><strong>What should happen next?</strong><span>The first matching outcome wins.</span></div>
          {node.policyRules.map((rule, index) => <RuleEditor key={rule.id} number={index + 1} rule={rule} questions={node.questions} routes={node.routes} editable={canEdit} onChange={(patch) => { const policyRules = updateRule(node.policyRules, rule.id, patch); setConfig({ policyRules, routes: routeList(policyRules, node.defaultRoute, node.failureRoute, node.routes) }); }} onRemove={() => setConfig({ policyRules: node.policyRules.filter((entry) => entry.id !== rule.id) })} />)}
          {canEdit ? <button type="button" className="decision-panel__outline" onClick={addRule}>+ Add outcome</button> : null}
          <section className="decision-panel__fallbacks">
            <label className="router-panel__field"><span>If no rule matches</span><input value={node.defaultRoute} disabled={!canEdit} onChange={(event) => setConfig({ defaultRoute: event.target.value, routes: routeList(node.policyRules, event.target.value, node.failureRoute, node.routes) })} /></label>
            <label className="router-panel__field"><span>If Jev cannot run</span><input value={node.failureRoute} disabled={!canEdit} onChange={(event) => setConfig({ failureRoute: event.target.value, routes: routeList(node.policyRules, node.defaultRoute, event.target.value, node.routes) })} /></label>
          </section>
          <details className="decision-panel__advanced"><summary>Advanced output ports</summary><div className="decision-panel__advanced-body"><p className="decision-panel__technical-note">These names become connection handles on the canvas.</p>{node.routes.map((route) => <div className="decision-output-row" key={route.id}><input value={route.route} disabled={!canEdit} onChange={(event) => { const previous = route.route; const next = event.target.value; setConfig({ routes: node.routes.map((item) => item.id === route.id ? { ...item, route: next, label: next } : item), policyRules: node.policyRules.map((rule) => rule.route === previous ? { ...rule, route: next } : rule), defaultRoute: node.defaultRoute === previous ? next : node.defaultRoute, failureRoute: node.failureRoute === previous ? next : node.failureRoute }); }} /><span>{route.route === node.defaultRoute ? "default" : route.route === node.failureRoute ? "error" : "route"}</span></div>)}{canEdit ? <button type="button" className="decision-panel__outline" onClick={() => setConfig({ routes: [...node.routes, { id: createRouteId(), route: `route_${node.routes.length + 1}`, label: `route_${node.routes.length + 1}` }] })}>+ Add output port</button> : null}</div></details>
        </> : null}

        {tab === "test" ? <>
          <div className="decision-panel__intro"><strong>Try this decision</strong><span>Paste a sample workflow state and run the real Jev evaluation.</span></div>
          <label className="router-panel__field"><span>Sample input</span><textarea className="decision-panel__json" value={sampleState} onChange={(event) => setSampleState(event.target.value)} rows={10} /></label>
          {statePreview.missing.length ? <p className="decision-panel__error">Missing input: {statePreview.missing.join(", ")}</p> : <p className="decision-panel__ready">✓ Input data is ready</p>}
          <div className="decision-panel__actions"><button type="button" className="decision-panel__primary" onClick={() => void run()} disabled={running}>{running ? "Running Jev…" : "Run test"}</button><button type="button" className="decision-panel__outline" onClick={addFixture} disabled={!runResult}>Save test case</button></div>
          {runError ? <p className="decision-panel__error">{runError}</p> : null}{runResult ? <DecisionResult result={runResult} /> : null}
          {node.testFixtures.length ? <section className="decision-panel__fixtures"><h3>Saved test cases</h3>{node.testFixtures.map((fixture) => <div key={fixture.id}><strong>{fixture.name}</strong><span>Expect {fixture.expected_route ?? "—"}</span><button type="button" onClick={() => void runFixture(fixture.id, fixture.state, fixture.expected_route)}>Run</button>{fixtureResults[fixture.id] ? <em className={fixtureResults[fixture.id].pass ? "decision-fixture--pass" : "decision-fixture--fail"}>{fixtureResults[fixture.id].pass ? "PASS" : `FAIL (${fixtureResults[fixture.id].route})`}</em> : null}</div>)}</section> : null}
          <details className="decision-panel__advanced"><summary>Resolved Jev state</summary><pre className="decision-panel__state-preview">{JSON.stringify(statePreview.resolved, null, 2)}</pre></details>
        </> : null}
      </div>
    </aside>
  </>;
}

function QuestionEditor({ question, number, editable, onChange, onRemove }: { question: DecisionQuestion; number: number; editable: boolean; onChange: (patch: Partial<DecisionQuestion>) => void; onRemove: () => void }) {
  const criteria = question.criteria;
  const setCriterion = (key: string, value: string) => onChange({ criteria: Array.isArray(criteria) ? criteria : { ...criteria, [key]: value } });
  return <article className="decision-evaluation-card">
    <div className="decision-evaluation-card__header"><strong>Evaluation {number}</strong><select aria-label="Answer type" value={question.type} disabled={!editable} onChange={(event) => { const type = event.target.value as DecisionQuestionType; onChange({ type, criteria: type === "score" ? ["Low", "Medium", "High"] : type === "choice" ? { option_a: "First option", option_b: "Second option" } : { true: "The condition is present.", false: "The condition is not present." } }); }}>{(Object.keys(QUESTION_TYPE_LABELS) as DecisionQuestionType[]).map((type) => <option key={type} value={type}>{QUESTION_TYPE_LABELS[type]}</option>)}</select>{editable ? <button type="button" onClick={onRemove} aria-label="Remove evaluation">×</button> : null}</div>
    <label className="router-panel__field"><span>Question</span><textarea value={question.instructions} disabled={!editable} onChange={(event) => onChange({ instructions: event.target.value })} rows={3} /></label>
    <div className="decision-answer-options"><span>{question.type === "score" ? "Scale" : question.type === "choice" ? "Answer choices" : "What yes and no mean"}</span>{Array.isArray(criteria) ? criteria.map((value, index) => <label key={index}><small>{index + 1}</small><input value={value} disabled={!editable} onChange={(event) => onChange({ criteria: criteria.map((entry, entryIndex) => entryIndex === index ? event.target.value : entry) })} /></label>) : Object.entries(criteria).map(([key, value]) => <label key={key}><small>{key === "true" ? "Yes" : key === "false" ? "No" : key}</small><input value={value} disabled={!editable} onChange={(event) => setCriterion(key, event.target.value)} /></label>)}</div>
    <details className="decision-card-advanced"><summary>Advanced</summary><label className="router-panel__field"><span>Evaluation key</span><input value={question.id} disabled={!editable} onChange={(event) => onChange({ id: event.target.value })} /></label><label className="decision-checkbox"><input type="checkbox" checked={question.enabled} disabled={!editable} onChange={(event) => onChange({ enabled: event.target.checked })} />Enabled</label><p className="decision-panel__technical-note">Jev primitive: {question.type}</p></details>
  </article>;
}

function RuleEditor({ rule, number, questions, routes, editable, onChange, onRemove }: { rule: DecisionPolicyRule; number: number; questions: DecisionQuestion[]; routes: DecisionRoute[]; editable: boolean; onChange: (patch: Partial<DecisionPolicyRule>) => void; onRemove: () => void }) {
  const editPredicate = (predicate: DecisionPredicate, patch: Partial<DecisionPredicate>) => onChange({ predicates: updatePredicate(rule.predicates, predicate.id, patch) });
  const addPredicate = () => onChange({ predicates: [...rule.predicates, { id: createRouteId(), question_id: questions[0]?.id ?? "evaluation_1", metric: "value", operator: "eq", expected: true }] });
  return <article className="decision-routing-card">
    <div className="decision-routing-card__header"><strong>Outcome {number}</strong>{rule.predicates.length > 1 ? <select aria-label="How conditions combine" value={rule.match} disabled={!editable} onChange={(event) => onChange({ match: event.target.value as "all" | "any" })}><option value="all">Every condition is true</option><option value="any">Any condition is true</option></select> : null}{editable ? <button type="button" onClick={onRemove} aria-label="Remove outcome">×</button> : null}</div>
    {rule.predicates.map((predicate, index) => {
      const question = questions.find((item) => item.id === predicate.question_id);
      const choices = question && !Array.isArray(question.criteria) ? Object.keys(question.criteria).filter((key) => key !== "true" && key !== "false") : [];
      const isYesNoAnswer = question?.type === "noul" && predicate.metric === "value";
      const metrics = [...new Set([...availableMetrics(question), predicate.metric])];
      return <div className="decision-rule" key={predicate.id}>
        <span className="decision-rule__prefix">{index === 0 ? "If" : rule.match === "all" ? "And" : "Or"}</span>
        <div className="decision-rule__fields">
          <label><span>Evaluation</span><select aria-label="Evaluation" value={predicate.question_id} disabled={!editable} onChange={(event) => editPredicate(predicate, { question_id: event.target.value })}>{questions.map((item) => <option key={item.id} value={item.id}>{questionLabel(item)}</option>)}</select></label>
          {predicate.metric === "value" ? <label><span>Check</span><select aria-label="Result field" value="value" disabled><option value="value">{metricLabel("value", question)}</option></select></label> : <label><span>Check</span><select aria-label="Result field" value={predicate.metric} disabled={!editable} onChange={(event) => editPredicate(predicate, { metric: event.target.value as DecisionPredicate["metric"] })}>{metrics.map((metric) => <option key={metric} value={metric}>{metricLabel(metric, question)}</option>)}</select></label>}
          {predicate.metric === "value" && metrics.length > 1 ? <details className="decision-rule__advanced"><summary>Use certainty or option likelihood</summary><select aria-label="Advanced result field" value={predicate.metric} disabled={!editable} onChange={(event) => editPredicate(predicate, { metric: event.target.value as DecisionPredicate["metric"] })}>{metrics.filter((metric) => metric !== "value").map((metric) => <option key={metric} value={metric}>{metricLabel(metric, question)}</option>)}</select></details> : null}
          {predicate.metric === "probability" ? <label><span>Option</span><input aria-label="Option name" placeholder="For example: safe" value={predicate.option ?? ""} disabled={!editable} onChange={(event) => editPredicate(predicate, { option: event.target.value })} /></label> : null}
          <label><span>Comparison</span><select aria-label="Comparison" value={predicate.operator} disabled={!editable} onChange={(event) => editPredicate(predicate, { operator: event.target.value as DecisionPredicate["operator"] })}>{(Object.keys(OPERATOR_LABELS) as DecisionPredicate["operator"][]).map((operator) => <option key={operator} value={operator}>{OPERATOR_LABELS[operator]}</option>)}</select></label>
          <label><span>{isYesNoAnswer || predicate.metric === "confidence" || predicate.metric === "probability" ? "Threshold (0–1)" : "Value"}</span>{isYesNoAnswer ? <input aria-label="Comparison value" type="number" min="0" max="1" step="0.05" value={String(predicate.expected)} disabled={!editable} onChange={(event) => editPredicate(predicate, { expected: parseExpected(event.target.value) })} /> : choices.length && predicate.metric === "value" ? <select aria-label="Comparison value" value={String(predicate.expected)} disabled={!editable} onChange={(event) => editPredicate(predicate, { expected: event.target.value })}>{choices.map((choice) => <option key={choice} value={choice}>{readableId(choice)}</option>)}</select> : <input aria-label="Comparison value" value={String(predicate.expected)} disabled={!editable} onChange={(event) => editPredicate(predicate, { expected: parseExpected(event.target.value) })} />}</label>
        </div>
        {editable && rule.predicates.length > 1 ? <button type="button" aria-label="Remove condition" onClick={() => onChange({ predicates: rule.predicates.filter((entry) => entry.id !== predicate.id) })}>×</button> : null}
      </div>;
    })}
    <div className="decision-route-target"><span>Then continue to</span><input list={`routes-${rule.id}`} value={rule.route} disabled={!editable} onChange={(event) => onChange({ route: event.target.value })} /><datalist id={`routes-${rule.id}`}>{routes.map((route) => <option key={route.id} value={route.route} />)}</datalist></div>
    {editable ? <button type="button" className="decision-card-link" onClick={addPredicate}>+ Add another condition</button> : null}
  </article>;
}

function DecisionResult({ result }: { result: JevDecisionRunResult }) {
  return <section className="decision-result"><div className="decision-result__route"><span>Selected route</span><strong>{result.route}</strong>{result.matched_rule ? <small>Matched {result.matched_rule}</small> : null}</div>{result.error ? <p className="decision-panel__error">{result.error}</p> : null}{result.warnings.map((warning) => <p className="decision-panel__error" key={warning}>{warning}</p>)}<div className="decision-result__answers">{Object.entries(result.answers).map(([key, answer]) => <div key={key}><strong>{key}</strong><span>{JSON.stringify(answer)}</span></div>)}</div><details><summary>Technical details</summary><pre>{JSON.stringify({ model: result.model, latency_ms: result.latency_ms }, null, 2)}</pre></details></section>;
}
