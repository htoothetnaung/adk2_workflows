import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { HitlDemoApp } from "./HitlDemo";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <HitlDemoApp />
  </StrictMode>,
);
