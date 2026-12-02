export type VoiceMode = "node" | "batch" | "agent" | "live_only";
export type VoiceProvider = "openai" | "gemini" | "jev";
export interface VoiceSnapshot {
  transcript: string; tool: string; pending: boolean; elapsed_ms: number;
  user_speaking: boolean; assistant_speaking: boolean; already_acknowledged: boolean; revision: number;
}
export interface VoiceDecision {
  behaviour: string; guidance: string; answers: Record<string, unknown>; model_calls: number;
  reason: string; elapsed_ms: number; revision: number;
  trace: { node: string; route: unknown; elapsed_ms: number; state_delta: unknown; usage: unknown }[];
}
export interface VoiceConfig {
  credentials_present: Record<VoiceProvider, boolean>; adk_version: string; voice_model: string;
  questions: Record<string, unknown>; notice: string;
}
const base = `${import.meta.env.VITE_API_BASE ?? "/api"}/voice-demo`;
export async function voiceRequest<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(base + path, { method: body === undefined ? "GET" : "POST", signal,
    headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  const raw = await response.text();
  let data;
  try { data = JSON.parse(raw); } catch {
    throw new Error(`Backend returned non-JSON (HTTP ${response.status}). Restart the custom_web_app backend; check its logs.`);
  }
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request rejected (HTTP ${response.status})`);
  return data as T;
}

type JsonEvent = { type: string; delta?: string; delegation?: { id: string }; [key: string]: unknown };

/** GPT-Live adapter, deliberately separate from Atenxion's Realtime SDK adapter. */
export class LiveDemoConnection {
  private peer?: RTCPeerConnection;
  private channel?: RTCDataChannel;
  private microphone?: MediaStream;
  private audioContext?: AudioContext;
  private meters: { analyser: AnalyserNode; direction: "caller" | "assistant"; last: number; active: boolean }[] = [];
  private frame?: number;
  private closeTimer?: ReturnType<typeof setTimeout>;
  private startTimer?: ReturnType<typeof setTimeout>;
  private ready = false;
  private closed = false;
  constructor(private audio: HTMLAudioElement,
    private onEvent: (event: JsonEvent) => void,
    private onLevel: (direction: "caller" | "assistant", speaking: boolean) => void,
    private onState: (state: string) => void) {}

  private meter(stream: MediaStream, direction: "caller" | "assistant") {
    const context = this.audioContext!;
    const analyser = context.createAnalyser();
    analyser.fftSize = 512;
    context.createMediaStreamSource(stream).connect(analyser);
    this.meters.push({ analyser, direction, last: 0, active: false });
  }
  private sample = () => {
    const now = performance.now();
    for (const meter of this.meters) {
      const samples = new Float32Array(meter.analyser.fftSize);
      meter.analyser.getFloatTimeDomainData(samples);
      const rms = Math.sqrt(samples.reduce((sum, n) => sum + n * n, 0) / samples.length);
      if (rms > 0.018) meter.last = now;
      const active = now - meter.last < 500;
      if (active !== meter.active) { meter.active = active; this.onLevel(meter.direction, active); }
    }
    this.frame = requestAnimationFrame(this.sample);
  };
  async start(baseline: boolean) {
    try {
      this.onState("Requesting microphone…");
      this.audioContext = new AudioContext();
      await this.audioContext.resume();
      const microphone = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true } });
      if (this.closed) { microphone.getTracks().forEach(track => track.stop()); return; }
      this.microphone = microphone;
      const peer = new RTCPeerConnection(); this.peer = peer;
      microphone.getTracks().forEach(track => peer.addTrack(track, microphone));
      this.meter(microphone, "caller"); this.sample();
      peer.ontrack = ({ track }) => {
        const stream = new MediaStream([track]); this.audio.srcObject = stream;
        this.meter(stream, "assistant");
        void this.audio.play().catch(() => this.onState("Press play on the audio control to hear Live."));
      };
      const channel = peer.createDataChannel("oai-events"); this.channel = channel;
      channel.onmessage = ({ data }) => {
        try {
          const event = JSON.parse(data) as JsonEvent;
          if (event.type === "session.started") {
            this.ready = true; clearTimeout(this.startTimer); this.onState("Connected — speak naturally");
          }
          this.onEvent(event);
          if (event.type === "session.closed") { this.onState("Ended — final usage received"); this.dispose(); }
          if (event.type === "error") this.onState("Live reported an error — see event timeline");
        } catch { this.onState("Malformed Live event received"); }
      };
      channel.onclose = () => { if (!this.closed) { this.onState("Disconnected — final usage unconfirmed"); this.dispose(); } };
      peer.onconnectionstatechange = () => {
        if (peer.connectionState === "failed") { this.onState("WebRTC connection failed"); this.dispose(); }
      };
      await peer.setLocalDescription(await peer.createOffer());
      if (peer.iceGatheringState !== "complete") await new Promise<void>((resolve, reject) => {
        const timer = setTimeout(() => { peer.removeEventListener("icegatheringstatechange", check); reject(new Error("ICE gathering timed out")); }, 10000);
        function check() {
          if (peer.iceGatheringState === "complete") { clearTimeout(timer); peer.removeEventListener("icegatheringstatechange", check); resolve(); }
        }
        peer.addEventListener("icegatheringstatechange", check); check();
      });
      if (this.closed) return;
      this.onState("Connecting to GPT-Live…");
      const result = await voiceRequest<{ session: { id: string }; transport: { sdp: string } }>("/live/session", { sdp: peer.localDescription?.sdp, baseline });
      if (this.closed) return;
      this.startTimer = setTimeout(() => { this.onState("No session.started event — final usage unconfirmed"); this.dispose(); }, 20000);
      await peer.setRemoteDescription({ type: "answer", sdp: result.transport.sdp });
    } catch (error) { this.dispose(); throw error; }
  }
  send(type: string, content: string, delegationId: string | null = null) {
    if (!this.ready || this.channel?.readyState !== "open") return false;
    const event = { type, event_id: crypto.randomUUID(), delegation_id: delegationId, content };
    this.channel.send(JSON.stringify(event));
    this.onEvent({ ...event, type: `client:${type}` });
    return true;
  }
  stop() {
    if (this.ready && this.channel?.readyState === "open") {
      this.onState("Closing — awaiting final usage…");
      this.channel.send(JSON.stringify({ type: "session.close" }));
      this.closeTimer = setTimeout(() => { this.onState("Closed — final usage unconfirmed"); this.dispose(); }, 15000);
    } else { this.onState("Closed — connection cancelled; final usage unconfirmed"); this.dispose(); }
  }
  dispose() {
    this.closed = true; this.ready = false; clearTimeout(this.closeTimer); clearTimeout(this.startTimer);
    if (this.frame) cancelAnimationFrame(this.frame);
    this.microphone?.getTracks().forEach(track => track.stop());
    this.channel?.close(); this.peer?.close(); this.audio.srcObject = null;
    void this.audioContext?.close();
    this.onLevel("caller", false); this.onLevel("assistant", false);
  }
}
