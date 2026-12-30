// Diagnostic content script + setup message bridge for Vimium tests.
try {
  console.log("EXTPROBE_CS_LOADED url=" + location.href);
} catch (_) {
  // ignore
}

window.addEventListener("message", (ev) => {
  if (ev.source !== window || !ev.data || typeof ev.data !== "object") return;
  if (ev.data.type === "EXTPROBE_GROUP_ACTIVE_TAB") {
    chrome.runtime
      .sendMessage({ type: "EXTPROBE_GROUP_ACTIVE_TAB" })
      .catch((e) => console.log("EXTPROBE_CS_BRIDGE_ERR=" + (e?.message ?? String(e))));
  }
});

document.addEventListener(
  "keydown",
  (ev) => {
    try {
      console.log(
        "EXTPROBE_CS_KEY key=" + ev.key +
        " code=" + ev.code +
        " shift=" + ev.shiftKey +
        " target=" + (ev.target && ev.target.tagName)
      );
    } catch (_) {
      // ignore
    }
  },
  true
);
