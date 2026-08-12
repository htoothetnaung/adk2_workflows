import type {
  FieldInfo,
  RouterCanvasNodeData,
  RouterRoute,
} from "../types";
import { createRouteId } from "../types";

type RouterFieldsPanelProps = {
  node: RouterCanvasNodeData;
  eventFields: Record<string, FieldInfo>;
  onChange: (patch: Partial<Pick<RouterCanvasNodeData, "name" | "routes">>) => void;
  onClose: () => void;
};

function formatEventPreview(route: RouterRoute): string {
  if (route.eventTemplate === "route-and-state") {
    const state = JSON.stringify(route.stateDelta ?? {});
    return `Event(state=${state}, route="${route.route}")`;
  }
  return `Event(route="${route.route}")`;
}

export function RouterFieldsPanel({
  node,
  eventFields,
  onChange,
  onClose,
}: RouterFieldsPanelProps) {
  const updateRoute = (routeId: string, patch: Partial<RouterRoute>) => {
    onChange({
      routes: node.routes.map((route) =>
        route.id === routeId ? { ...route, ...patch } : route,
      ),
    });
  };

  const addRoute = () => {
    onChange({
      routes: [
        ...node.routes,
        {
          id: createRouteId(),
          route: `route_${node.routes.length + 1}`,
          label: `Route ${node.routes.length + 1}`,
          eventTemplate: "route-only",
        },
      ],
    });
  };

  const removeRoute = (routeId: string) => {
    onChange({
      routes: node.routes.filter((route) => route.id !== routeId),
    });
  };

  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel" role="dialog" aria-label="Router configuration">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">Router</p>
            <h2>{node.name}</h2>
          </div>
          <button type="button" className="fields-panel__close" onClick={onClose}>
            ×
          </button>
        </header>

        <div className="fields-panel__body">
          <section className="router-panel__section">
            <label className="router-panel__field">
              <span>Function name</span>
              <input
                value={node.name}
                onChange={(event) => onChange({ name: event.target.value })}
                placeholder="review_plan"
              />
            </label>
          </section>

          <section className="router-panel__section">
            <div className="router-panel__section-header">
              <h3>Output routes</h3>
              <button type="button" className="router-panel__add" onClick={addRoute}>
                + Add route
              </button>
            </div>

            {node.routes.map((route) => (
              <article key={route.id} className="router-panel__route-card">
                <div className="router-panel__route-header">
                  <strong>{route.label}</strong>
                  {node.routes.length > 1 ? (
                    <button
                      type="button"
                      className="router-panel__remove"
                      onClick={() => removeRoute(route.id)}
                    >
                      Remove
                    </button>
                  ) : null}
                </div>

                <label className="router-panel__field">
                  <span>Route value</span>
                  <input
                    value={route.route}
                    onChange={(event) =>
                      updateRoute(route.id, { route: event.target.value })
                    }
                  />
                </label>

                <label className="router-panel__field">
                  <span>Label</span>
                  <input
                    value={route.label}
                    onChange={(event) =>
                      updateRoute(route.id, { label: event.target.value })
                    }
                  />
                </label>

                <label className="router-panel__field">
                  <span>Event template</span>
                  <select
                    value={route.eventTemplate}
                    onChange={(event) =>
                      updateRoute(route.id, {
                        eventTemplate: event.target.value as RouterRoute["eventTemplate"],
                      })
                    }
                  >
                    <option value="route-only">route only</option>
                    <option value="route-and-state">route + state</option>
                  </select>
                </label>

                {route.eventTemplate === "route-and-state" ? (
                  <label className="router-panel__field">
                    <span>State delta (JSON)</span>
                    <textarea
                      rows={3}
                      value={JSON.stringify(route.stateDelta ?? {}, null, 2)}
                      onChange={(event) => {
                        try {
                          const parsed = JSON.parse(event.target.value) as Record<
                            string,
                            string
                          >;
                          updateRoute(route.id, { stateDelta: parsed });
                        } catch {
                          // Keep editing until valid JSON.
                        }
                      }}
                    />
                  </label>
                ) : null}

                <code className="router-panel__preview">{formatEventPreview(route)}</code>
              </article>
            ))}
          </section>

          <section className="router-panel__section">
            <h3>Event fields reference</h3>
            <p className="router-panel__hint">
              Routes are emitted via <code>Event(route=...)</code>
              {eventFields.route ? " and optional state updates." : "."}
            </p>
            <div className="router-panel__ref-grid">
              {["route", "state", "message"].map((key) =>
                eventFields[key] ? (
                  <div key={key} className="router-panel__ref-item">
                    <strong>{key}</strong>
                    <span>{eventFields[key].description ?? eventFields[key].annotation}</span>
                  </div>
                ) : null,
              )}
            </div>
          </section>
        </div>
      </aside>
    </>
  );
}
