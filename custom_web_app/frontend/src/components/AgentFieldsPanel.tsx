import type { FieldInfo } from "../types";

type AgentFieldsPanelProps = {
  nodeName: string;
  fields: Record<string, FieldInfo>;
  values: Record<string, string>;
  onChange: (fieldName: string, value: string) => void;
  onClose: () => void;
};

function formatFieldLabel(fieldName: string): string {
  return fieldName
    .split("_")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

/** Find the closing `]` for a type starting at `openBracketIndex`. */
function findMatchingBracket(input: string, openBracketIndex: number): number {
  let depth = 0;
  for (let i = openBracketIndex; i < input.length; i++) {
    const char = input[i];
    if (char === "[") depth += 1;
    else if (char === "]") {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return -1;
}

/** Replace Type[nested[...]] with a flat token, respecting bracket depth. */
function replaceNestedType(
  input: string,
  typeName: string,
  replacement: string,
): string {
  const startToken = `${typeName}[`;
  let result = input;
  let index = result.indexOf(startToken);

  while (index !== -1) {
    const open = index + typeName.length;
    const close = findMatchingBracket(result, open);
    if (close === -1) break;
    result = `${result.slice(0, index)}${replacement}${result.slice(close + 1)}`;
    index = result.indexOf(startToken);
  }

  return result;
}

/** Split on commas that are not inside nested brackets. */
function splitTopLevel(inner: string): string[] {
  const parts: string[] = [];
  let depth = 0;
  let start = 0;

  for (let i = 0; i < inner.length; i++) {
    const char = inner[i];
    if (char === "[") depth += 1;
    else if (char === "]") depth -= 1;
    else if (char === "," && depth === 0) {
      parts.push(inner.slice(start, i).trim());
      start = i + 1;
    }
  }
  parts.push(inner.slice(start).trim());
  return parts.filter(Boolean);
}

function rewriteGenericTypes(input: string): string {
  let result = input;
  let changed = true;

  while (changed) {
    changed = false;

    const optionalIndex = result.indexOf("Optional[");
    if (optionalIndex !== -1) {
      const open = optionalIndex + "Optional".length;
      const close = findMatchingBracket(result, open);
      if (close !== -1) {
        const inner = result.slice(open + 1, close);
        result = `${result.slice(0, optionalIndex)}${inner} | None${result.slice(close + 1)}`;
        changed = true;
        continue;
      }
    }

    const unionIndex = result.indexOf("Union[");
    if (unionIndex !== -1) {
      const open = unionIndex + "Union".length;
      const close = findMatchingBracket(result, open);
      if (close !== -1) {
        const inner = result.slice(open + 1, close);
        const rewritten = splitTopLevel(inner).join(" | ");
        result = `${result.slice(0, unionIndex)}${rewritten}${result.slice(close + 1)}`;
        changed = true;
      }
    }
  }

  return result;
}

function shortenAnnotation(annotation: string): string {
  let result = annotation
    .replace(/<class '([^']+)'>/g, "$1")
    .replaceAll("NoneType", "None")
    .replaceAll("typing.", "")
    .replaceAll("types.", "")
    .replaceAll("google.adk.", "")
    .replaceAll("google.genai.types.", "")
    .replaceAll("pydantic.main.", "");

  // Collapse remaining module paths: foo.bar.Baz -> Baz
  result = result.replace(/\b(?:[\w]+\.)+([\w]+)/g, "$1");

  result = replaceNestedType(result, "Callable", "Callable");
  result = replaceNestedType(result, "Awaitable", "Awaitable");
  result = rewriteGenericTypes(result);

  // Drop internal typing machinery that shows up in some Union expansions
  result = result
    .replace(/\s*\|\s*GenericAlias/g, "")
    .replace(/\s*\|\s*UnionType/g, "")
    .replace(/\s*\|\s*_UnionGenericAlias/g, "")
    .replace(/GenericAlias\s*\|\s*/g, "")
    .replace(/UnionType\s*\|\s*/g, "")
    .replace(/_UnionGenericAlias\s*\|\s*/g, "");

  return result;
}

export function AgentFieldsPanel({
  nodeName,
  fields,
  values,
  onChange,
  onClose,
}: AgentFieldsPanelProps) {
  const fieldEntries = Object.entries(fields);

  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel" role="dialog" aria-label="Agent fields">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">Agent</p>
            <h2>{nodeName}</h2>
          </div>
          <button type="button" className="fields-panel__close" onClick={onClose}>
            ×
          </button>
        </header>

        <div className="fields-panel__body">
          {fieldEntries.map(([fieldName, field]) => {
            const label = formatFieldLabel(fieldName);
            return (
              <section key={fieldName} className="fields-panel__field">
                <div className="fields-panel__field-meta">
                  <strong>{label}</strong>
                  {field.required ? (
                    <span className="fields-panel__badge fields-panel__badge--required">
                      required
                    </span>
                  ) : (
                    <span className="fields-panel__badge">optional</span>
                  )}
                </div>
                <code>{shortenAnnotation(field.annotation)}</code>
                {field.description ? <p>{field.description}</p> : null}
                {field.default !== undefined && field.default !== null ? (
                  <p className="fields-panel__default">default: {String(field.default)}</p>
                ) : null}
                <input
                  value={values[fieldName] ?? ""}
                  onChange={(event) => onChange(fieldName, event.target.value)}
                  placeholder={`Enter ${label.toLowerCase()}`}
                />
              </section>
            );
          })}
        </div>
      </aside>
    </>
  );
}
