import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
import "./styles.css";

// Dark unless the visitor chose light. The examples exist in both.
if (localStorage.getItem("ground") === "day") {
  document.documentElement.dataset.ground = "day";
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", "#fbfbfb");
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
