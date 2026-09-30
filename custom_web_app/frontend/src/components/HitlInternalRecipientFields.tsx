import { useMemo, useState } from "react";

import type { InternalTargetConfig } from "../types/hitl";
import { findMockInternalUser, MOCK_INTERNAL_USERS } from "./hitl/hitlMockUsers";

type HitlInternalRecipientFieldsProps = {
  value: InternalTargetConfig;
  onChange: (next: InternalTargetConfig) => void;
};

export function HitlInternalRecipientFields({
  value,
  onChange,
}: HitlInternalRecipientFieldsProps) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const selected = value.userRef ? findMockInternalUser(value.userRef) : undefined;

  const matches = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return MOCK_INTERNAL_USERS;
    return MOCK_INTERNAL_USERS.filter((user) => {
      const haystack = `${user.displayName ?? ""} ${user.email ?? ""} ${user.userRef}`.toLowerCase();
      return haystack.includes(needle);
    });
  }, [query]);

  return (
    <section className="router-panel__section">
      <h3>Internal Recipient</h3>
      <p className="router-panel__hint">
        Mock directory for builder demonstration. This app has no user-directory API;
        <code> userRef</code> is the stored identifier, not the display name.
      </p>

      <label className="router-panel__field">
        <span>Recipient Type</span>
        <select value={value.recipientType} disabled>
          <option value="user">User</option>
        </select>
      </label>

      <div className="router-panel__field hitl-user-select">
        <span>User</span>
        <input
          value={open ? query : selected?.displayName ?? ""}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
          }}
          onFocus={() => {
            setQuery("");
            setOpen(true);
          }}
          onBlur={() => {
            window.setTimeout(() => setOpen(false), 120);
          }}
          placeholder="Search or select user…"
          autoComplete="off"
        />
        {open ? (
          <ul className="hitl-user-select__list" role="listbox">
            {matches.length === 0 ? (
              <li className="hitl-user-select__empty">No matching mock users</li>
            ) : (
              matches.map((user) => (
                <li key={user.userRef}>
                  <button
                    type="button"
                    className="hitl-user-select__option"
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => {
                      onChange({
                        recipientType: "user",
                        userRef: user.userRef,
                        displayName: user.displayName,
                        email: user.email,
                      });
                      setQuery("");
                      setOpen(false);
                    }}
                  >
                    <strong>{user.displayName}</strong>
                    <small>{user.email}</small>
                  </button>
                </li>
              ))
            )}
          </ul>
        ) : null}
        {selected ? (
          <p className="router-panel__hint">
            {selected.displayName}
            {selected.email ? ` · ${selected.email}` : ""}
          </p>
        ) : (
          <p className="router-panel__hint hitl-panel__hint">
            Select the internal user who should receive this request.
          </p>
        )}
      </div>
    </section>
  );
}
