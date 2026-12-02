import { BuilderCanvas } from "./components/BuilderCanvas";
import { JevResearchPanel } from "./components/JevResearchPanel";
import { VoiceDecisionLab } from "./components/VoiceDecisionLab";
import "./App.css";
import { lazy, Suspense, useState } from "react";

const QuizApp = lazy(() => import("./quiz/QuizApp"));

export default function App() {
  const [view, setView] = useState<"canvas" | "jev" | "voice" | "quiz">("canvas");
  return (
    <div className="app-shell">
      <nav className="app-nav">
        <button className={view === "canvas" ? "app-nav__button app-nav__button--active" : "app-nav__button"} onClick={() => setView("canvas")}>Workflow canvas</button>
        <button className={view === "jev" ? "app-nav__button app-nav__button--active" : "app-nav__button"} onClick={() => setView("jev")}>Jev research lab</button>
        <button className={view === "voice" ? "app-nav__button app-nav__button--active" : "app-nav__button"} onClick={() => setView("voice")}>Voice decision lab</button>
        <button className={view === "quiz" ? "app-nav__button app-nav__button--active" : "app-nav__button"} onClick={() => setView("quiz")}>Presentation practice</button>
      </nav>
      {view === "canvas" ? <BuilderCanvas /> : view === "voice" ? <VoiceDecisionLab /> : view === "quiz" ? <Suspense fallback={<p>Loading presentation practice…</p>}><QuizApp /></Suspense> : <JevResearchPanel />}
    </div>
  );
}
