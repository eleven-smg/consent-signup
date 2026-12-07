/* Detection-only observer (#33). No provider, credential, storage, token or network path. */
(() => {
  "use strict";

  const visible = (el) => {
    const style = getComputedStyle(el);
    const box = el.getBoundingClientRect();
    return Boolean(
      (el.offsetWidth || el.offsetHeight || el.getClientRects().length) &&
      style.visibility !== "hidden" && style.display !== "none" &&
      style.opacity !== "0" && box.width > 0 && box.height > 0
    );
  };

  const observe = () => {
    const frames = [...document.getElementsByTagName("iframe")].map((el) => ({
      role: el.getAttribute("role") || "",
      name: el.getAttribute("aria-label") || el.getAttribute("title") || "",
      visible: visible(el),
    }));
    const containers = [
      ...document.querySelectorAll("[role], [aria-label], [title], [id], [data-testid]")
    ].filter((el) => el.tagName !== "IFRAME").slice(0, 1000).map((el) => ({
      role: el.getAttribute("role") || "",
      name: el.getAttribute("aria-label") || el.getAttribute("title") ||
        el.getAttribute("data-testid") || el.id || "",
      text: (el.innerText || "").slice(0, 500),
      visible: visible(el),
    }));
    chrome.runtime.sendMessage({
      type: "consent-signup.detection",
      observation: { frames, containers },
    }, () => void chrome.runtime.lastError);
  };

  let timer;
  const schedule = () => {
    clearTimeout(timer);
    timer = setTimeout(observe, 250);
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", schedule, { once: true });
  } else {
    schedule();
  }
  new MutationObserver(schedule).observe(document.documentElement, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["role", "aria-label", "title", "id", "data-testid", "style", "class"],
  });
})();
