import { useMemo, useState, type FormEvent } from "react";

import {
  buildPayload,
  createInitialValues,
  getSchemaFields,
  useTextareaForString,
  validateSchemaForm,
} from "./hitlSchemaForm";

type HitlResponseFormProps = {
  responseSchema: object | null;
  onSubmit: (payload: unknown) => void;
};

export function HitlResponseForm({
  responseSchema,
  onSubmit,
}: HitlResponseFormProps) {
  const initialValues = useMemo(
    () =>
      responseSchema
        ? createInitialValues(responseSchema)
        : { __freeText: "" },
    [responseSchema],
  );
  const [values, setValues] = useState<Record<string, unknown>>(initialValues);
  const errors = useMemo(
    () => validateSchemaForm(responseSchema, values),
    [responseSchema, values],
  );
  const isValid = Object.keys(errors).length === 0;

  const updateValue = (name: string, value: unknown) => {
    setValues((current) => ({ ...current, [name]: value }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!isValid) return;
    onSubmit(buildPayload(responseSchema, values));
  };

  if (!responseSchema) {
    return (
      <form className="hitl-form" onSubmit={handleSubmit}>
        <label className="hitl-form__field">
          <span>Your response</span>
          <textarea
            className="hitl-form__textarea"
            rows={5}
            value={String(values.__freeText ?? "")}
            onChange={(event) => updateValue("__freeText", event.target.value)}
          />
          {errors.__freeText ? (
            <small className="hitl-form__error">{errors.__freeText}</small>
          ) : null}
        </label>
        <button type="submit" className="hitl-form__submit" disabled={!isValid}>
          Submit response
        </button>
      </form>
    );
  }

  const fields = getSchemaFields(responseSchema);

  return (
    <form className="hitl-form" onSubmit={handleSubmit}>
      {fields.map((field) => {
        const value = values[field.name];
        const error = errors[field.name];

        if (field.type === "boolean") {
          return (
            <label key={field.name} className="hitl-form__field hitl-form__field--row">
              <input
                type="checkbox"
                checked={Boolean(value)}
                onChange={(event) => updateValue(field.name, event.target.checked)}
              />
              <span>
                {field.name}
                {field.required ? " *" : ""}
              </span>
              {error ? <small className="hitl-form__error">{error}</small> : null}
            </label>
          );
        }

        if (field.enumValues?.length) {
          return (
            <label key={field.name} className="hitl-form__field">
              <span>
                {field.name}
                {field.required ? " *" : ""}
              </span>
              <select
                className="hitl-form__input"
                value={String(value ?? "")}
                onChange={(event) => updateValue(field.name, event.target.value)}
              >
                {field.enumValues.map((option) => (
                  <option key={String(option)} value={String(option)}>
                    {String(option)}
                  </option>
                ))}
              </select>
              {error ? <small className="hitl-form__error">{error}</small> : null}
            </label>
          );
        }

        if (field.type === "number" || field.type === "integer") {
          return (
            <label key={field.name} className="hitl-form__field">
              <span>
                {field.name}
                {field.required ? " *" : ""}
              </span>
              <input
                className="hitl-form__input"
                type="number"
                step={field.type === "integer" ? 1 : "any"}
                value={String(value ?? "")}
                onChange={(event) => updateValue(field.name, event.target.value)}
              />
              {error ? <small className="hitl-form__error">{error}</small> : null}
            </label>
          );
        }

        const multiline = useTextareaForString(field);
        return (
          <label key={field.name} className="hitl-form__field">
            <span>
              {field.name}
              {field.required ? " *" : ""}
            </span>
            {multiline ? (
              <textarea
                className="hitl-form__textarea"
                rows={3}
                value={String(value ?? "")}
                onChange={(event) => updateValue(field.name, event.target.value)}
              />
            ) : (
              <input
                className="hitl-form__input"
                type="text"
                value={String(value ?? "")}
                onChange={(event) => updateValue(field.name, event.target.value)}
              />
            )}
            {error ? <small className="hitl-form__error">{error}</small> : null}
          </label>
        );
      })}
      <button type="submit" className="hitl-form__submit" disabled={!isValid}>
        Submit response
      </button>
    </form>
  );
}
