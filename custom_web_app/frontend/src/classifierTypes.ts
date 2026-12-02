export type ClassifierProvider = "jev" | "gemini" | "openai";
export type ClassifierQuestion =
  | { type: "choice"; instructions: unknown; criteria: Record<string, unknown> }
  | { type: "binary"; instructions: unknown; criteria?: unknown }
  | { type: "score"; instructions: unknown; criteria: string[] };
export type ClassifierConfig = {
  name: string; provider: ClassifierProvider; model: string; question: ClassifierQuestion;
  answer_key: string | null; threshold: number | null; timeout_seconds: number;
  input_source: "node_input"; input_path: null;
  gemini: { temperature: number; top_p: number | null; max_output_tokens: number } | null;
  jev_max_attempts: number | null;
  experimental_images?: boolean;
};
export const CLASSIFIER_MODELS = { jev: "jev-latest", gemini: "gemini-3.5-flash", openai: "gpt-6-luna" };
export const CLASSIFIER_ADAPTERS = { jev: "TypesafeClassifier", gemini: "LlmClassifier", openai: "OpenAIDecisionsClassifier" };
export function supportsClassifierImages(provider: ClassifierProvider) {
  return provider === "openai" || provider === "gemini";
}
export function defaultClassifierConfig(name = "classifier_1"): ClassifierConfig {
  return { name, provider: "jev", model: "jev-latest", question: { type: "binary",
    instructions: "Does the supplied input contain enough evidence to continue?", criteria: "Relevant evidence is present and not materially contradictory." },
    answer_key: "classifier_answer", threshold: 0.7, timeout_seconds: 30,
    input_source: "node_input", input_path: null, gemini: null, jev_max_attempts: 3 };
}
export function classifierRoutes(config: ClassifierConfig) {
  const labels = config.question.type === "choice"
    ? Object.keys(config.question.criteria).map(route => ({route, label: route}))
    : config.question.type === "score"
      ? config.question.criteria.map((level, index) => ({route: `level_${index}`, label: `Level ${index}: ${level}`}))
      : ["true", "false"].map(route => ({route, label: route}));
  return labels.map(({route, label}) => ({ id: `${config.name}:${route}`, route, label }));
}
