# Member 3 – Emulator Control Plane, UI Driver & Scope Filter (FYP-1)

Branch: `feature/emulator-adb-uidriver`

This module only talks to the device (adb / emulator). It does **not** need
Member 1's `app_schema.json` or any LLM, so you can build and test it alone.

| Step (from the work division) | File |
|---|---|
| 1. ADB emulator lifecycle (start AVD, install APK, permission popups, screenshots, snapshot reset) | `emulator_driver/adb.py`, `emulator.py` |
| 2. UIAutomator + vision screen driver (parse layout, fill login, click, traverse) | `emulator_driver/ui.py` |
| 3. Target scope whitelist filter (drop Firebase/Stripe/Google Analytics...) | `emulator_driver/scope.py`, `config/scope.yaml` |

## 1. One-time setup on your laptop
1. Install Android Studio, then create an AVD in Device Manager
   (Pixel 6, **Google APIs** image, not "Play Store" image — Play Store images block root/Frida later). Name it e.g. `Pixel_6_API_34`.
2. Add to PATH: `.../Android/Sdk/platform-tools` (adb) and `.../Android/Sdk/emulator`.
3. `pip install -r requirements.txt`
4. Check: `adb version` and `emulator -list-avds`.

## 2. Run the tests (no emulator needed)
```
python -m pytest -q
```
The tests use a fake device, so they pass on any machine. They prove the logic, not your real emulator.

## 3. First real run (do this first, it tells you what breaks)
```
python -m emulator_driver run --avd Pixel_6_API_34 --apk InsecureBankv2.apk ^
   --package com.android.insecurebankv2 --user jack --password "Jack@123$" ^
   --scope config/scope.yaml --out screen_graph.json
```
(use `\` instead of `^` on Linux/Mac). Output `screen_graph.json` = screens + which button leads where.

Check hosts against the scope file:
```
python -m emulator_driver scope-check --scope config/scope.yaml api.stripe.com 10.0.2.2
```

## 4. Use from Python
```python
from emulator_driver import Emulator, UiDriver, ScopeFilter
emu = Emulator("Pixel_6_API_34"); emu.start()
emu.install_and_launch("app.apk", "com.pkg")
emu.save_snapshot("clean")                 # once, right after a clean install
ui = UiDriver(emu.adb, ScopeFilter(app_package="com.pkg"))
ui.dismiss_permission_dialogs(); ui.fill_login("user", "pass")
graph = ui.explore(max_screens=30)
emu.load_snapshot("clean")                 # reset between tests
```

## 5. Vision fallback
Some screens are not in the UIAutomator tree (custom views, WebView content).
Pass `vision_locator=fn(png_bytes, target_text) -> (x, y) | None` to `UiDriver`;
`tap_text()` calls it only when the element is not found. Plug in a VLM or
template matcher there later.

## Known limits (be honest in the viva)
- Verified with a fake device only; real emulator behaviour (timing, keyboards, WebViews) must be tested by you.
- `adb shell input text` cannot type non-ASCII characters.
- WebView / Flutter / game screens usually need the vision fallback.
- `explore()` is depth-limited and skips buttons named delete/logout, so it is not exhaustive.
- Needs a rooted-capable AVD (Google APIs image) for Member 1's Frida work in FYP-2.
