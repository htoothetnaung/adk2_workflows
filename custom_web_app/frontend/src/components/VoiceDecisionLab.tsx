import { useEffect, useRef, useState } from "react";
import { LiveDemoConnection, voiceRequest, type VoiceConfig, type VoiceDecision, type VoiceMode,
  type VoiceProvider, type VoiceSnapshot } from "../api/voiceDemo";
import "./VoiceDecisionLab.css";

const examples = [
  ["A useful progress update", "What information do I need to dispute a duplicate card charge?"],
  ["Empathy, not generic filler", "I've called three times about being charged twice. This is really frustrating. What do you need from me?"],
  ["Clarify instead of guessing", "Check the dispute policy. Actually, not that one — the other thing we discussed."],
];
type TimelineItem = { id: number; at: string; title: string; detail: unknown };
type Task = { revision: number; pending: boolean; started: number; acknowledged: boolean; transcript: string; controller: AbortController };
const pause = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

export function VoiceDecisionLab() {
  const [config, setConfig] = useState<VoiceConfig>();
  const [mode, setMode] = useState<VoiceMode>("node");
  const [provider, setProvider] = useState<VoiceProvider>("openai");
  const [transcript, setTranscript] = useState(examples[0][1]);
  const [delay, setDelay] = useState(6000);
  const [manualSpeaking, setManualSpeaking] = useState(false);
  const [events, setEvents] = useState<TimelineItem[]>([]);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);
  const [liveState, setLiveState] = useState("Disconnected");
  const [connected, setConnected] = useState(false);
  const [snapshot, setSnapshot] = useState<VoiceSnapshot>();
  const [decision, setDecision] = useState<VoiceDecision>();
  const [levels, setLevels] = useState({ caller: false, assistant: false });
  const audio = useRef<HTMLAudioElement>(null);
  const live = useRef<LiveDemoConnection | undefined>(undefined);
  const task = useRef<Task | undefined>(undefined);
  const revision = useRef(0);
  const eventId = useRef(0);
  const textHistory = useRef("");
  const deferredDelegation = useRef<string | undefined>(undefined);
  const delegationTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const currentLevels = useRef({ caller: false, assistant: false });
  const settings = useRef({ mode, provider, delay, manualSpeaking });
  settings.current = { mode, provider, delay, manualSpeaking };
  function log(title: string, detail: unknown = "") {
    const item = { id: ++eventId.current, at: new Date().toLocaleTimeString(), title, detail };
    setEvents(previous => [...previous.slice(-149), item]);
  }
  useEffect(() => {
    const controller = new AbortController();
    voiceRequest<VoiceConfig>("/config", undefined, controller.signal).then(setConfig).catch(e => {
      if (!controller.signal.aborted) setError(String(e.message));
    });
    return () => { controller.abort(); clearTimeout(delegationTimer.current); task.current?.controller.abort(); live.current?.dispose(); };
  }, []);

  function invalidate() {
    clearTimeout(delegationTimer.current); deferredDelegation.current = undefined;
    revision.current += 1;
    if (task.current?.pending) {
      task.current.pending = false; task.current.controller.abort();
      log("Old task invalidated", "A new utterance/task makes previous decision results stale. No bank operation was running.");
      setRunning(false);
    }
  }

  async function runTask(text: string, delegationId: string | null = null) {
    invalidate(); setError(""); setDecision(undefined);
    const selected = { ...settings.current };
    const active: Task = { revision: revision.current, pending: true, started: performance.now(), acknowledged: false,
      transcript: text.slice(-6000), controller: new AbortController() };
    task.current = active; setRunning(true);
    log("Read-only lookup started", { revision: active.revision, delay_ms: selected.delay,
      source: "Local synthetic policy fixture. Voice and decision providers are real." });
    live.current?.send("session.thinking.append", "The local read-only demo policy lookup is running. No result is available yet.", delegationId);
    const lookup = voiceRequest<{ revision: number; result: string }>("/lookup",
      { revision: active.revision, delay_ms: selected.delay }, active.controller.signal).then(result => {
        if (revision.current !== result.revision || !active.pending) return;
        active.pending = false;
        log("Verified demo lookup result", result.result);
        const sent = live.current?.send("session.commentary.append", result.result, delegationId);
        if (sent) log("Result submitted to voice", "Context injection is not proof of speech. See the observed assistant transcript/audio.");
      });
    // Handle rejection immediately, including when the lookup is aborted during an in-flight classifier call.
    const lookupDone = lookup.catch(e => {
      active.pending = false;
      if (!active.controller.signal.aborted) { setError(e.message); log("Lookup failed", e.message); }
    });
    try {
      if (selected.mode === "live_only") {
        log("Live-only baseline", "Same tool and GPT-Live voice. Native voice instructions own acknowledgements; no ADK semantic decision call.");
      } else {
        await pause(1600);
        let lastReason = "";
        while (active.pending && revision.current === active.revision && !active.acknowledged) {
          const state: VoiceSnapshot = { transcript: active.transcript, tool: "Read-only demo dispute policy lookup", pending: active.pending,
            elapsed_ms: Math.round(performance.now() - active.started), user_speaking: currentLevels.current.caller || settings.current.manualSpeaking,
            assistant_speaking: currentLevels.current.assistant, already_acknowledged: active.acknowledged, revision: active.revision };
          setSnapshot(state);
          const result = await voiceRequest<VoiceDecision>("/evaluate", { snapshot: state, mode: selected.mode, provider: selected.provider }, active.controller.signal);
          if (revision.current !== result.revision || !active.pending) {
            log("Decision discarded", "Its task was replaced or the lookup finished while inference was running. No filler sent."); break;
          }
          setDecision(result);
          if (result.model_calls === 0) {
            if (lastReason !== result.reason) log("Code gate · 0 model calls", result.reason);
            lastReason = result.reason; await pause(500); continue;
          }
          log("ADK decision returned", { behaviour: result.behaviour, answers: result.answers, latency_ms: result.elapsed_ms, trace: result.trace });
          active.acknowledged = true; // One semantic selection per task, even when it selects quiet.
          if (currentLevels.current.caller || currentLevels.current.assistant || settings.current.manualSpeaking) {
            log("Guidance suppressed", "Audio state changed during inference. Do not speak over the caller or existing audio."); break;
          }
          if (result.guidance) {
            const sent = live.current?.send("session.instructions.append", result.guidance, delegationId);
            log(sent ? "Behaviour guidance sent to GPT-Live" : "Selected guidance · inspector only", result.guidance);
          } else log("Silence selected", "No guidance is sent. Silence is a valid behaviour, not a provider failure.");
        }
      }
      await lookupDone;
    } catch (e) {
      if (!active.controller.signal.aborted) { const message = e instanceof Error ? e.message : String(e); setError(message); log("Decision failed · no filler sent", message); }
      await lookupDone;
    } finally {
      if (task.current === active) { active.pending = false; setRunning(false); }
    }
  }

  async function connect() {
    if (!audio.current) return;
    setError(""); textHistory.current = ""; setConnected(true);
    const connection = new LiveDemoConnection(audio.current, event => {
      if (event.type === "session.input_transcript.delta") {
        textHistory.current = (textHistory.current + (event.delta ?? "")).slice(-6000);
        setTranscript(textHistory.current); log("Caller transcript · observed", event.delta);
        if (deferredDelegation.current && textHistory.current.trim()) {
          clearTimeout(delegationTimer.current);
          delegationTimer.current = setTimeout(() => {
            const id = deferredDelegation.current; deferredDelegation.current = undefined;
            if (id) void runTask(textHistory.current, id);
          }, 500);
        }
      } else if (event.type === "session.output_transcript.delta") log("Assistant transcript · observed", event.delta);
      else if (event.type === "session.delegation.created") {
        log("GPT-Live requested backend work", event);
        if (!textHistory.current.trim()) {
          deferredDelegation.current = event.delegation?.id;
          log("Delegation queued", "Waiting for transcript context before starting the read-only task."); return;
        }
        void runTask(textHistory.current, event.delegation?.id ?? null);
      } else if (event.type === "session.closed") {
        invalidate(); setConnected(false); log("Final usage", event.usage);
      } else if (event.type === "error" || event.type.endsWith("appended")) log(event.type, event);
    }, (direction, speaking) => {
      const wasSpeaking = currentLevels.current[direction];
      currentLevels.current = { ...currentLevels.current, [direction]: speaking }; setLevels(currentLevels.current);
      if (direction === "caller" && speaking && !wasSpeaking && task.current?.pending) invalidate();
    }, state => {
      setLiveState(state);
      if (state.startsWith("Disconnected") || state.startsWith("Closed") || state.startsWith("Ended") || state.includes("failed") || state.includes("unconfirmed")) setConnected(false);
    });
    live.current = connection;
    try { await connection.start(mode === "live_only"); }
    catch (e) { setConnected(false); setError(e instanceof Error ? e.message : String(e)); }
  }
  function stop() { invalidate(); live.current?.stop(); }
  const requiredProvider = mode === "agent" ? "gemini" : provider;

  return <main className="voice-lab">
    <header><div><p className="voice-eyebrow">ATENXION / ADK 2.14 RESEARCH</p><h1>A voice co-pilot, not another intent router</h1>
      <p>The lookup does the work. A small decision selects <em>how to behave while waiting</em>. GPT-Live delivers the speech.</p></div>
      <span className="voice-badge">Real providers only · local demo data</span></header>
    <div className="voice-flow" aria-label="Workflow">
      {["1 · Caller transcript", "2 · Lookup + state", "3 · Code timing gate", mode === "batch" ? "4 · FunctionNode + classify()" : mode === "agent" ? "4 · Agent + label parser" : mode === "live_only" ? "4 · Native voice instructions" : "4 · ClassifierNode", "5 · Guide voice / stay quiet"].map(step => <span key={step}>{step}</span>)}
    </div>
    {error && <div className="voice-error" role="alert">{error}</div>}
    <div className="voice-grid">
      <section className="voice-card"><h2>1. Choose the comparison</h2>
        <label>ADK integration<select value={mode} disabled={connected || running} onChange={e => setMode(e.target.value as VoiceMode)}>
          <option value="node">ClassifierNode · one question, automatic graph route</option>
          <option value="batch">FunctionNode · BaseClassifier.classify() · three questions</option>
          <option value="agent">ADK Agent baseline · structured output + function route</option>
          <option value="live_only">GPT-Live-only baseline · no ADK decision calls</option>
        </select></label>
        <label>Decision provider<select value={provider} disabled={connected || running || mode === "agent" || mode === "live_only"} onChange={e => setProvider(e.target.value as VoiceProvider)}>
          <option value="openai">OpenAI Decisions · native ADK classifier</option><option value="gemini">Gemini · native LlmClassifier</option><option value="jev">Jev · native TypesafeClassifier</option>
        </select></label>
        <p className="voice-note">{mode === "agent" ? "Baseline uses a genuine Gemini ADK Agent with the same behaviour choices and structured output. It is not a free-text straw man." : mode === "batch" ? "A FunctionNode calls BaseClassifier.classify() once for behaviour, tone and correction, then combines those answers to choose the route. This is not a multi-question ClassifierNode." : mode === "live_only" ? "GPT-Live already handles conversational timing and natural speech. Test whether an extra decision layer adds anything you actually need." : "One typed answer chooses the graph edge. answer_key=voice_behaviour saves its full answer in ADK session state."}</p>
        <h2>2. Start with an example</h2>
        <div className="voice-presets">{examples.map(([title, text]) => <button disabled={connected || running} key={title} onClick={() => setTranscript(text)}>{title}</button>)}</div>
        <label>Caller transcript<textarea rows={4} value={transcript} disabled={connected || running} onChange={e => setTranscript(e.target.value)} /></label>
        <label>Controlled lookup delay: {(delay / 1000).toFixed(1)} seconds<input type="range" min="300" max="10000" step="100" value={delay} disabled={connected || running} onChange={e => setDelay(Number(e.target.value))}/></label>
        <label className="voice-check"><input type="checkbox" checked={manualSpeaking} onChange={e => setManualSpeaking(e.target.checked)} /> Manual inspector gate: caller is speaking</label>
        <div className="voice-buttons"><button className="primary" disabled={running || !transcript.trim()} onClick={() => void runTask(transcript)}>Run lookup + inspect decisions</button><button disabled={!running} onClick={invalidate}>Invalidate current task</button></div>
        <p className="voice-note">A short lookup should finish before filler is needed. A long lookup lets you see inference overlap with backend work. Typed inspection still calls real decision endpoints.</p>
      </section>
      <section className="voice-card"><h2>3. Add actual voice</h2><p>Use headphones. Microphone audio goes to GPT-Live; only transcript + minimal task state go to the chosen classifier.</p>
        <div className="voice-status"><span className={connected ? "voice-dot on" : "voice-dot"}/>{liveState}</div>
        <div className="voice-buttons"><button className="primary" disabled={connected || running || !config?.credentials_present.openai} onClick={() => void connect()}>Connect microphone</button><button disabled={!connected} onClick={stop}>End voice session</button></div>
        <audio ref={audio} controls autoPlay aria-label="GPT-Live audio playback"/>
        <p className="voice-note">Session startup is billable. End explicitly to receive final usage. This is a separate GPT-Live demo, not a replacement for Atenxion’s existing Realtime adapter.</p>
        <div className="voice-chips"><span>Caller energy: {levels.caller ? "speech detected" : "quiet"}</span><span>Remote audio: {levels.assistant ? "active" : "quiet"}</span></div>
        <p className="voice-note">Energy detection is a local noise gate, not semantic turn detection. Guidance is rechecked for freshness and audio activity before it is sent; Live owns natural turn-taking.</p>
        <h3>Server configuration</h3><p className="voice-note">{config ? `${requiredProvider}: ${config.credentials_present[requiredProvider] ? "credentials present" : "credentials missing"} · GPT-Live: ${config.credentials_present.openai ? "OpenAI key present" : "OpenAI key missing"}. Presence does not prove model access.` : "Loading backend configuration…"}</p>
        <details><summary>Reusable questions — configured once</summary><pre>{JSON.stringify(config?.questions, null, 2)}</pre></details>
        <details><summary>Exact runtime input — assembled automatically</summary><pre>{snapshot ? JSON.stringify(snapshot, null, 2) : "Run a lookup to inspect the input."}</pre></details>
      </section>
      <section className="voice-card voice-wide"><div className="voice-section-heading"><div><h2>4. Follow the evidence</h2><p>Selected guidance ≠ spoken words. The timeline separates decisions, submitted commands, observed transcripts and tool results.</p></div><button onClick={() => { setEvents([]); setDecision(undefined); setSnapshot(undefined); }} disabled={running}>Clear</button></div>
        {decision && <div className="voice-result"><strong>{decision.behaviour.toUpperCase()}</strong><span>{decision.model_calls} semantic model call{decision.model_calls === 1 ? "" : "s"} · {decision.elapsed_ms} ms ADK evaluation</span><span>{decision.reason}</span></div>}
        <ol className="voice-timeline">{events.length ? events.map(event => <li key={event.id}><time>{event.at}</time><div><strong>{event.title}</strong>{typeof event.detail === "string" ? <p>{event.detail}</p> : <details><summary>Inspect data / ADK trace</summary><pre>{JSON.stringify(event.detail, null, 2)}</pre></details>}</div></li>) : <li><p>Choose an example and run it. No provider has been called yet.</p></li>}</ol>
      </section>
    </div>
    <footer>What this proves: interchangeable typed decisions and inspectable control flow. What it does not prove: better naturalness, lower cost, or lower latency. Compare recordings and repeated runs before deciding to add it to Atenxion.</footer>
  </main>;
}
