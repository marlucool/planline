"use strict";
/* Accessible proxy controls for the dedicated CAD tool rail. Existing controls
   remain the single source of behaviour and state; the rail never duplicates
   drawing logic or geometry state. */
(() => {
  const rail = document.querySelector(".studio-tool-rail");
  if (!rail) return;

  const sync = () => {
    rail.querySelectorAll("[data-proxy-action]").forEach((proxy) => {
      const target = document.getElementById(proxy.dataset.proxyAction || "");
      proxy.disabled = !target || target.disabled === true;
      const active = Boolean(target && (
        target.classList.contains("active-tool") ||
        target.getAttribute("aria-pressed") === "true"
      ));
      proxy.classList.toggle("is-active", active);
      if (proxy.hasAttribute("aria-pressed")) {
        proxy.setAttribute("aria-pressed", String(active));
      }
    });
  };

  rail.addEventListener("click", (event) => {
    const proxy = event.target instanceof Element
      ? event.target.closest("[data-proxy-action]")
      : null;
    if (!proxy || proxy.disabled) return;
    const target = document.getElementById(proxy.dataset.proxyAction || "");
    if (!target || target.disabled) return;
    target.click();
    window.requestAnimationFrame(sync);
    window.setTimeout(sync, 80);
  });

  const workspace = document.querySelector(".workspace");
  if (workspace && "MutationObserver" in window) {
    const observer = new MutationObserver(sync);
    observer.observe(workspace, {
      subtree: true,
      attributes: true,
      attributeFilter: ["class", "disabled", "aria-pressed"]
    });
  }
  sync();
})();
