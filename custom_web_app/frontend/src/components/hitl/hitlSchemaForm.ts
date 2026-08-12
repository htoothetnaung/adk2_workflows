type JsonSchemaProperty = {
  type?: string | string[];
  enum?: unknown[];
  description?: string;
  maximum?: number;
  minimum?: number;
};

type JsonSchema = {
  type?: string;
  properties?: Record<string, JsonSchemaProperty>;
  required?: string[];
};

function primaryType(property: JsonSchemaProperty): string | undefined {
  if (Array.isArray(property.type)) {
    return property.type.find((entry) => entry !== "null") ?? property.type[0];
  }
  return property.type;
}

export function getSchemaFields(schema: object | null): Array<{
  name: string;
  type: string;
  required: boolean;
  enumValues?: unknown[];
  description?: string;
}> {
  if (!schema || typeof schema !== "object") return [];

  const typed = schema as JsonSchema;
  const properties = typed.properties ?? {};
  const required = new Set(typed.required ?? []);

  return Object.entries(properties).map(([name, property]) => ({
    name,
    type: primaryType(property) ?? "string",
    required: required.has(name),
    enumValues: property.enum,
    description: property.description,
  }));
}

export function createInitialValues(
  schema: object | null,
): Record<string, unknown> {
  const fields = getSchemaFields(schema);
  const values: Record<string, unknown> = {};

  for (const field of fields) {
    if (field.type === "boolean") {
      values[field.name] = false;
    } else if (field.type === "number" || field.type === "integer") {
      values[field.name] = "";
    } else if (field.enumValues?.length) {
      values[field.name] = String(field.enumValues[0]);
    } else {
      values[field.name] = "";
    }
  }

  return values;
}

export function buildPayload(
  schema: object | null,
  values: Record<string, unknown>,
): unknown {
  if (!schema) {
    return values.__freeText ?? "";
  }

  const payload: Record<string, unknown> = {};
  for (const field of getSchemaFields(schema)) {
    const raw = values[field.name];
    if (raw === "" || raw === undefined) {
      if (field.required) payload[field.name] = raw;
      continue;
    }
    if (field.type === "boolean") {
      payload[field.name] = Boolean(raw);
    } else if (field.type === "integer") {
      payload[field.name] = Number.parseInt(String(raw), 10);
    } else if (field.type === "number") {
      payload[field.name] = Number(raw);
    } else {
      payload[field.name] = String(raw);
    }
  }
  return payload;
}

export function validateSchemaForm(
  schema: object | null,
  values: Record<string, unknown>,
): Record<string, string> {
  if (!schema) {
    const text = String(values.__freeText ?? "").trim();
    return text ? {} : { __freeText: "Response is required." };
  }

  const errors: Record<string, string> = {};
  for (const field of getSchemaFields(schema)) {
    const raw = values[field.name];
    const empty = raw === "" || raw === undefined || raw === null;

    if (field.required && empty) {
      errors[field.name] = "Required.";
      continue;
    }
    if (empty) continue;

    if (field.type === "boolean" && typeof raw !== "boolean") {
      errors[field.name] = "Must be true or false.";
      continue;
    }

    if (field.type === "integer") {
      const parsed = Number.parseInt(String(raw), 10);
      if (!Number.isInteger(parsed)) {
        errors[field.name] = "Must be an integer.";
      }
      continue;
    }

    if (field.type === "number") {
      const parsed = Number(raw);
      if (Number.isNaN(parsed)) {
        errors[field.name] = "Must be a number.";
      }
      continue;
    }

    if (field.enumValues?.length && !field.enumValues.map(String).includes(String(raw))) {
      errors[field.name] = "Choose a valid option.";
    }
  }

  return errors;
}

export function useTextareaForString(field: {
  type: string;
  enumValues?: unknown[];
}): boolean {
  return field.type === "string" && !field.enumValues?.length;
}
