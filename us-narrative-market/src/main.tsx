import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import MarketFlowDraft from "./pages/MarketFlowDraft";
import "./index.css";
import "./mobile.css";

const isMarketFlowDraft =
  typeof window !== "undefined" &&
  (window.location.pathname === "/market-flow" ||
    window.location.pathname.endsWith("/market-flow"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {isMarketFlowDraft ? <MarketFlowDraft /> : <App />}
  </StrictMode>
);
