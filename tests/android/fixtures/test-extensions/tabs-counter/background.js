// Tabs Counter — MV3 test extension for the Cromite Android suite.
// Exercises chrome.tabs.{create,query,discard,move,get,group,ungroup} and
// chrome.tabGroups.get, emitting greppable markers to logcat when
// --enable-features=LogJsConsoleMessages is active.

const TEST_TABS = [
  'data:text/plain,TABS_COUNTER_TEST_1',
  'data:text/plain,TABS_COUNTER_TEST_2',
  'data:text/plain,TABS_COUNTER_TEST_3',
];
const PROBE_INTERVAL_MS = 2000;

async function probe() {
  try {
    const tabs = await chrome.tabs.query({});
    console.log(`TABS_COUNTER count=${tabs.length}`);
    for (const t of tabs) {
      console.log(
        `TABS_COUNTER tab id=${t.id} ` +
        `frozen=${t.frozen ?? false} ` +
        `discarded=${t.discarded ?? false} ` +
        `url=${t.url ?? ''}`
      );
    }
  } catch (e) {
    console.log(`TABS_COUNTER error=${e?.message ?? String(e)}`);
  }
}

async function waitForBrowser(maxMs = 15000, intervalMs = 500) {
  const start = Date.now();
  const deadline = start + maxMs;
  while (Date.now() < deadline) {
    try {
      const tabs = await chrome.tabs.query({});
      if (tabs.length > 0) {
        console.log(`TABS_COUNTER browser-ready after ${Date.now() - start}ms tabs=${tabs.length}`);
        return true;
      }
    } catch (_) {
      // keep polling
    }
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  console.log('TABS_COUNTER browser-ready-timeout');
  return false;
}

async function createTestTabs() {
  for (const url of TEST_TABS) {
    try {
      const tab = await chrome.tabs.create({ url, active: false });
      console.log(`TABS_COUNTER created id=${tab.id} url=${url}`);
    } catch (e) {
      console.log(`TABS_COUNTER create-error url=${url} err=${e?.message ?? String(e)}`);
    }
  }
}

async function discardSomeTabs() {
  try {
    const tabs = await chrome.tabs.query({ url: 'data:*' });
    console.log(`TABS_COUNTER pre-discard count=${tabs.length}`);
    for (const t of tabs.slice(0, 2)) {
      try {
        await chrome.tabs.discard(t.id);
        console.log(`TABS_COUNTER discarded id=${t.id}`);
      } catch (e) {
        console.log(`TABS_COUNTER discard-error id=${t.id} err=${e?.message ?? String(e)}`);
      }
    }
  } catch (e) {
    console.log(`TABS_COUNTER discard-phase-error err=${e?.message ?? String(e)}`);
  }
}

async function probePostDiscard() {
  try {
    const tabs = await chrome.tabs.query({});
    console.log(`TABS_COUNTER post-discard count=${tabs.length}`);
    for (const t of tabs) {
      console.log(
        `TABS_COUNTER post-discard tab id=${t.id} ` +
        `frozen=${t.frozen ?? false} ` +
        `discarded=${t.discarded ?? false} ` +
        `url=${t.url ?? ''}`
      );
    }
  } catch (e) {
    console.log(`TABS_COUNTER post-discard-error err=${e?.message ?? String(e)}`);
  }
}

async function exerciseMove() {
  try {
    const tabs = await chrome.tabs.query({ url: 'data:*' });
    if (tabs.length < 1) {
      console.log('TABS_COUNTER move-skip no-test-tabs');
      return;
    }
    const target = tabs[tabs.length - 1];
    const before = target.index;
    await chrome.tabs.move(target.id, { index: 0 });
    const updated = await chrome.tabs.get(target.id);
    console.log(`TABS_COUNTER moved id=${target.id} from=${before} to=${updated.index}`);
  } catch (e) {
    console.log(`TABS_COUNTER move-error err=${e?.message ?? String(e)}`);
  }
}

async function exerciseGroup() {
  try {
    if (typeof chrome.tabs.group !== 'function') {
      console.log('TABS_COUNTER group-missing chrome.tabs.group is undefined');
      return;
    }
    const tabs = await chrome.tabs.query({ url: 'data:*' });
    if (tabs.length < 2) {
      console.log(`TABS_COUNTER group-skip insufficient-tabs n=${tabs.length}`);
      return;
    }
    const ids = [tabs[0].id, tabs[1].id];
    const groupId = await chrome.tabs.group({ tabIds: ids });
    console.log(`TABS_COUNTER grouped tabIds=${ids.join(',')} groupId=${groupId}`);

    if (
      typeof chrome.tabGroups !== 'undefined' &&
      typeof chrome.tabGroups.get === 'function'
    ) {
      const g = await chrome.tabGroups.get(groupId);
      console.log(`TABS_COUNTER tabGroup get id=${g.id} title=${g.title ?? ''} color=${g.color ?? ''}`);
    } else {
      console.log(`TABS_COUNTER tabGroups-missing typeof=${typeof chrome.tabGroups}`);
    }

    if (typeof chrome.tabs.ungroup === 'function') {
      await chrome.tabs.ungroup(ids);
      console.log(`TABS_COUNTER ungrouped tabIds=${ids.join(',')}`);
    } else {
      console.log('TABS_COUNTER ungroup-missing chrome.tabs.ungroup is undefined');
    }
  } catch (e) {
    console.log(`TABS_COUNTER group-error err=${e?.message ?? String(e)}`);
  }
}

(async () => {
  console.log('TABS_COUNTER ready');
  await waitForBrowser();
  await createTestTabs();
  await probe();
  await new Promise((r) => setTimeout(r, 2000));
  await discardSomeTabs();
  await new Promise((r) => setTimeout(r, 1500));
  await probePostDiscard();
  await new Promise((r) => setTimeout(r, 1500));
  await exerciseMove();
  await new Promise((r) => setTimeout(r, 1500));
  await exerciseGroup();
  setInterval(probe, PROBE_INTERVAL_MS);
})();
