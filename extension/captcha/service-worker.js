/* Local acknowledgement only. Solving and token injection are deliberately not implemented. */
chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message && message.type === "consent-signup.detection") {
    sendResponse({ ok: true, mode: "observation-only" });
  }
  return false;
});
