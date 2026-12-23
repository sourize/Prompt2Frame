import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
import "./styles.css";

// Films come in two grounds, day and night, and the page wears the same one.
const saved = localStorage.getItem("ground") ?? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "night" : "day");
document.documentElement.dataset.ground = saved === "night" ? "night" : "day";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
