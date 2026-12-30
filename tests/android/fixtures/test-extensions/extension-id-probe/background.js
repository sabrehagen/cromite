// Logs installed extensions and tab/tab-group lifecycle events for the
// Cromite Android pytest harness (requires --enable-features=LogJsConsoleMessages).

(async () => {
  try {
    const exts = await chrome.management.getAll();
    for (const e of exts) {
      console.log(`EXTPROBE id=${e.id} name=${e.name} enabled=${e.enabled}`);
    }
    console.log(`EXTPROBE done count=${exts.length}`);
  } catch (e) {
    console.log(`EXTPROBE error=${e?.message ?? String(e)}`);
  }
})();

function tabLine(label, tab) {
  return `EXTPROBE_TAB ${label} id=${tab.id} groupId=${tab.groupId} url=${tab.url ?? ''}`;
}

chrome.tabs.onCreated.addListener((tab) => {
  console.log(tabLine('onCreated', tab));
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (
    changeInfo.groupId !== undefined ||
    changeInfo.status === 'complete' ||
    changeInfo.url !== undefined
  ) {
    console.log(tabLine(`onUpdated/${changeInfo.status ?? 'group'}`, tab));
  }
});

chrome.tabs.onRemoved.addListener((tabId) => {
  console.log(`EXTPROBE_TAB onRemoved id=${tabId}`);
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg && msg.type === 'EXTPROBE_DUMP_TABS') {
    chrome.tabs.query({}).then((tabs) => {
      const label = msg.label || 'now';
      for (const t of tabs) {
        console.log(tabLine(`snapshot/${label}`, t));
      }
      console.log(`EXTPROBE_TAB snapshot/${label} done count=${tabs.length}`);
      sendResponse({ ok: true, count: tabs.length });
    });
    return true;
  }

  if (msg && msg.type === 'EXTPROBE_GROUP_ACTIVE_TAB') {
    chrome.tabs.query({ active: true, currentWindow: true }).then(async (tabs) => {
      if (tabs.length === 0) {
        console.log('EXTPROBE_GROUP_ACTIVE_ERR no_active_tab');
        sendResponse({ ok: false });
        return;
      }
      try {
        const groupId = await chrome.tabs.group({ tabIds: [tabs[0].id] });
        console.log(`EXTPROBE_GROUP_CREATED groupId=${groupId} tabId=${tabs[0].id}`);
        sendResponse({ ok: true, groupId });
      } catch (e) {
        console.log(`EXTPROBE_GROUP_ACTIVE_ERR=${e?.message ?? String(e)}`);
        sendResponse({ ok: false, err: String(e) });
      }
    });
    return true;
  }
});
