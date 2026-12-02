import { useEffect, useState } from "react";
import { fetchShowcaseCatalog } from "../api/client";
import "./ShowcaseOverview.css";

export function ShowcaseOverview({agentName}: {agentName: string}) {
  const [catalog, setCatalog] = useState<Awaited<ReturnType<typeof fetchShowcaseCatalog>>>();
  const [error, setError] = useState("");
  useEffect(() => {fetchShowcaseCatalog().then(setCatalog).catch(() => setError("Backend alignment status unavailable. Do not assume production compatibility."));}, []);
  const story = catalog?.stories[agentName] ?? (agentName === "native_dataflow_example" ? catalog?.recipe_stories.native_dataflow : undefined) ?? Object.entries(catalog?.recipe_stories ?? {}).find(([pattern]) => agentName.startsWith(`recipe_${pattern}_`))?.[1];
  const alignment = catalog?.alignment;
  return <section className="showcase-overview" aria-label="How this showcase works">
    <div className="showcase-overview__heading"><strong>{story?.title ?? "Advanced research · start with demos 1–3 for the simplest comparison"}</strong>
      <span>Research ADK {alignment?.research_runtime ?? "checking…"} · Atenxion pin {alignment?.atenxion_pin ?? "unavailable"} · Not deployed</span></div>
    {error && <p role="alert">{error}</p>}
    {story && <><div className="showcase-overview__steps">
      <div><b>Input</b><p>{story.input}</p></div><div><b>Decision</b><p>{story.decision}</p></div><div><b>Agent work</b><p>{story.work}</p></div>
    </div><p className="showcase-overview__takeaway">{story.takeaway}</p><small>Example walkthrough—not a live result. The actual selected path appears after running the workflow.</small></>}
    <details><summary>Atenxion fit &amp; demo boundaries</summary>
      <p>{story?.boundary ?? "This example includes advanced or synthetic research steps. No production workflow is deployed by loading it."}</p>
      <p>{alignment?.notice ?? "Alignment has not been verified on this server."} {alignment?.atenxion_pin && alignment.atenxion_pin !== alignment.research_runtime ? "The backend version differs: a tested ADK upgrade is required before porting native classifier nodes." : "Matching version numbers alone would not establish schema or deployment compatibility."}</p>
      <p>Select a demo, Load graph, then Test Agent. Classifier drawer edits need Apply before a full-chain run. Raw node names/route IDs stay unchanged behind readable card labels.</p>
    </details>
  </section>;
}
