import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./index.css";

const Developer = lazy(() => import("./pages/developer"));
const devPath = window.location.pathname.replace(/\/$/, "") === "/developer";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {devPath ? <Suspense fallback={<p role="status">Loading developer tools…</p>}><Developer /></Suspense> : <App />}
  </StrictMode>,
);
