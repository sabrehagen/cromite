# Tabs / TabGroups API gaps on Android — findings & v153 status

Originally verified 2026-04-29 against Cromite v147 (`147.0.7727.56`) x86_64
emulator builds via `tests/android/tests/extensions/test_tabs_query_counts.py`;
re-audited against Chromium/Cromite **153.0.8010.37** on 2026-12-31.

## Current status (Cromite v153)

The vimium-c → Cromite-Android parity story is now **one local patch**:

1. **`Fix-chrome.tabs.create-No-current-window-on-Android.patch`** *(still needed on v153)* —
   allows `chrome.tabs.create()` without an explicit `windowId` to succeed when
   called from an extension service worker on Android. Rebased onto Chromium
   `153.0.8010.37` and uplifted to use activation-ordered browser enumeration
   (`ForEachCurrentBrowserWindowInterfaceOrderedByActivation`) with proper
   `include_incognito_information()` / profile isolation and explicit-`windowId`
   error preservation.
2. ~~`Fix-NPE-in-ExtensionsMenuBridge-onActionAdded.patch`~~ *(dropped — fixed upstream)* —
   upstream `uazo/cromite` added the missing `if (Instance().mObserver != null)`
   guard in `Enable-extension-in-incognito.patch` in commit `0bf212cf` (v148).

## Vimium C call surface (from `dist/background/*.js`)

| API method | Call sites | Verified on Android (v147) | Patch needed (v153) |
| --- | ---: | --- | --- |
| `chrome.tabs.create` | 1 | Yes (with patch) | **Yes** |
| `chrome.tabs.query` | 9 | Yes | No |
| `chrome.tabs.move` | 6 | Yes | No |
| `chrome.tabs.group` | 3 | Yes | No |
| `chrome.tabs.ungroup` | feature-detected | Yes | No |
| `chrome.tabs.get` | 1 | Yes (used by move test) | No |
| `chrome.tabs.discard` | test-only | Yes | No |
| `chrome.tabGroups.get` | test-only | Yes | No |
| `chrome.tabs.update` | 1 | Not yet exercised | Unknown |
| `chrome.tabs.reload` | 1 | Not yet exercised | Unknown |
| `chrome.tabs.remove` | 9 | Not yet exercised | Unknown |
| `chrome.tabGroups.move` | 1 | Not yet exercised | Likely no |

## Remaining patch: `chrome.tabs.create` "No current window" on Android

**Symptom:** `chrome.tabs.create()` called from an MV3 extension service worker
on Android fails with `"No current window"`.

**Root cause:** `TabsCreateFunction::Run()` (`chrome/browser/extensions/api/tabs/tabs_api.cc`)
calls `ExtensionTabUtil::GetControllerFromWindowID()` with `kCurrentWindowId`,
which delegates to `ChromeExtensionFunctionDetails::GetCurrentWindowController()`.
In a service worker context there is no associated active tab, so this returns
`nullptr` on Android and `TabsCreateFunction::Run()` bails out immediately
(still present at `TODO(https://crbug.com/468223125)` in Chromium 153).

**Fix:** When `browser` is null on Android and the caller targeted the current
window (omitted `windowId` or `kCurrentWindowId`), iterate open windows via
`ForEachCurrentBrowserWindowInterfaceOrderedByActivation()` and pick the most
recently activated `TYPE_NORMAL` window (falling back to any matching window)
whose profile satisfies `IsSameOrParent` and `include_incognito_information()`.

## Refuted hypotheses (no patches needed)

- **`chrome.tabs.query` dropping frozen/discarded tabs:** Dynamic testing with
  `chrome.tabs.discard()` + `chrome.tabs.query({})` returned all tabs with
  `discarded=true` properly set.
- **`chrome.tabGroups` namespace missing on Android:** Works as-is once the
  extension manifest declares `"tabGroups"` in `permissions`.
- **`chrome.tabs.move` / `group` / `ungroup` unimplemented:** All three work
  as-is on Cromite-Android.

## Verification harness

- `tests/android/` — `pytest` + `uiautomator2` + `adb` end-to-end suite.
- `tests/android/fixtures/test-extensions/tabs-counter/` — MV3 test extension
  exercising `create`, `query`, `discard`, `move`, `group`, `ungroup`, and
  `tabGroups.get`.
- `tests/android/tests/extensions/test_tabs_query_counts.py` — automated
  assertions covering all phases above.
