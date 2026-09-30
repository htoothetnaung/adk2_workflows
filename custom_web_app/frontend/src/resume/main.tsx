import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ResumeDemoApp } from "./ResumeDemo";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ResumeDemoApp />
  </StrictMode>,
);
