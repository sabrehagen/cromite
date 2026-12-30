# Cromite Android tests

End-to-end UI and extension tests that run against a real Cromite APK on an
Android device or x86_64 emulator, plus fast host-side unit tests for the
harness helpers.

## Layout

```text
tests/android/
├── conftest.py                                    shared pytest fixtures
├── pytest.ini                                     pytest config + markers
├── requirements.txt                               uiautomator2, pytest, pytest-html
├── fixtures/
│   ├── pages/                                     static HTML pages served via adb reverse
│   └── test-extensions/
│       ├── extension-id-probe/                    tab/group event & setup bridge extension
│       └── tabs-counter/                          chrome.tabs / tabGroups API probe extension
├── lib/
│   ├── adb.py                                     thin wrapper around `adb`
│   ├── cromite.py                                 launch / kill / cmdline / extension staging
│   ├── first_run.py                               Cromite multi-step FRE dismissal
│   ├── keys.py                                    UiAutomation pressKeyCode hardware keys
│   ├── local_http.py                              local HTTP server + adb reverse
│   ├── logcat.py                                  streaming logcat + crash triage
│   ├── ui.py                                      uiautomator2 device helpers
│   └── vimium.py                                  Vimium C extension ID + UI helpers
├── scripts/
│   └── build_test_vimium.py                       builds test-instrumented Vimium C dist
└── tests/
    ├── test_smoke.py                              launch & basic navigation smoke tests
    ├── test_unit_helpers.py                       host-side unit tests (no device required)
    └── extensions/
        ├── test_load_vimium_via_saf.py            SAF unpacked load crash regression test
        ├── test_tabs_query_counts.py              tabs.create/query/discard/move/group suite
        └── vimium/
            ├── conftest.py                        Vimium C staging + config injection
            ├── helpers.py                         shared tab-event & group-setup helpers
            ├── test_create_tab_in_group.py        `t` (createTabInGroup) behavioural test
            ├── test_navigation.py                 config persistence + `h`/`l` navigation
            └── test_open_link_in_group.py         `Shift+F` link-in-group behavioural test
```

## Running locally

```sh
# Fast host-only unit tests (no Android device or uiautomator2 required):
cd tests/android
pytest -v -m unit

# Full end-to-end suite against a connected device or emulator:
pip install -r requirements.txt
python -m uiautomator2 init
adb install -r path/to/ChromePublic.apk

# Optional: point to your vimium-c-src checkout for Vimium/SAF tests
export VIMIUM_C_SRC=/path/to/vimium-c-src
adb push "$VIMIUM_C_SRC/dist" /sdcard/Download/vimium-dist

pytest -v
```

Set `CROMITE_PKG=org.cromite.cromite` to run against stock Cromite instead of
`io.github.sabrehagen.cromite`.

## Running in CI

`.github/workflows/cromite-build-android.yaml` runs this suite automatically
when dispatched with `target=android-emu` (or on commits whose message contains
`[emu-test]`). Logs are published to the `ci-logs` branch.
