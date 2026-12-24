# Qishui Reward Assistant

One repository, both platforms. An [ AScript ](https://www.ascript.cn) Python automation script for Qishui Music (汽水音乐): it taps the "免" (free) entry on the home screen, watches the rewarded ad in full, then taps "领取成功 → 领取奖励" to claim free listening time, looping until the daily quota runs out or your target count is reached.

Author: [ TG @ziixiix ](https://t.me/ziixiix)

[ 中文 README ](README.md)

## Design

- **One core, two platforms**: Android and iOS share the exact same state-machine core, `reward_core.py`, kept byte-for-byte identical and enforced by a unit test. Platform differences live only in each folder's `__init__.py` driver adapter.
- **Single-snapshot decisions**: one full-screen OCR pass per cycle, then in-memory state classification by priority (quota done > claim reward > live prompt > retention prompt > claim success > live room > ad playing > home).
- **Tap whitelist plus zones**: only explicitly allowed texts inside allowed screen zones are tapped. Words like download, install, buy, subscribe, give up, or join live are always refused, and the big download button at the bottom of ads is structurally outside the claim zone.
- **Opposite popups handled separately**: retention prompts get "继续观看" (keep watching); live-interaction prompts only ever get "退出" (exit).
- **Calibrate and dry-run modes**: print screen size, every recognized text, and ratio coordinates without tapping anything, so a new device can be set up from evidence instead of guessing.
- **Triple stop conditions**: target count, max runtime, and consecutive idle rounds; a stalled countdown is detected and abandoned instead of waiting forever.
- **Config validation at startup** with readable error messages, and **device-free unit tests** including a fake driver that simulates a full claim round.

## Layout

```text
qishui-ascript/
├── android/                  # Android AScript project (copy whole folder to phone)
│   ├── __init__.py           # entry: Android driver adapter
│   ├── config.py             # user config, edit only this
│   ├── reward_core.py        # shared core (identical to ios/)
│   └── res/img/
├── ios/                      # iOS AScript project (sync whole folder to iPhone)
│   ├── __init__.py           # entry: iOS driver adapter
│   ├── config.py             # user config, same keys as Android
│   ├── reward_core.py        # shared core (identical to android/)
│   └── res/img/
├── tests/test_core.py        # unit tests, runnable on a computer
├── tools/package.py          # builds importable Android / iOS zips
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## Requirements

| Item | Android | iOS |
| --- | --- | --- |
| Device | Android phone, no root | iPhone, iOS 15+ (per AScript docs) |
| Runtime | AScript Android, accessibility mode | AScript iOS, Agent or HID mode |
| Permissions | Accessibility, overlay, screen capture | Per AScript iOS activation flow |
| Qishui Music | `com.luna.music`, logged in | `com.soda.music`, logged in |
| OCR engine | `paddle` (default) or `mlkit` | `paddle` (default), `vision` (iOS 16+), or `mlkit` |

## Android setup

1. Install AScript for Android, open it once, choose accessibility mode, and grant accessibility, overlay, and screen-capture permissions.
2. Rename this repo's `android` folder to `reward_script` and put it under `/sdcard/airscript/model/` on the phone, so the path is `/sdcard/airscript/model/reward_script/__init__.py` with no extra nesting. The project folder name must not contain a hyphen: AScript loads it as a Python package and hyphenated names fail to import. Release zips unpack the same way.
3. Open Qishui Music, log in, and confirm the "免" entry is visible on the home screen.
4. First run: set `calibrate` to `True` in `config.py`, run the project from AScript's project manager, and check the logged texts and ratio coordinates. Set it back to `False` for real runs.
5. To avoid the system killing AScript mid-run, whitelist it from battery optimization and allow autostart / background activity.

## iOS setup

1. Install and activate AScript for iOS following the [ official docs ](https://www.ascript.cn/docs/ios/intro/) . iOS has no `/sdcard` directory; do not follow the Android placement steps.
2. Sync the whole `ios` folder to the iPhone with the AScript VS Code extension, or import it in the AScript app. The project root must be the folder containing `__init__.py`.
3. Open Qishui Music, log in, and confirm the "免" entry is visible.
4. Run once with `calibrate` set to `True` to verify recognition and coordinates, then set it back to `False`.
5. If taps frequently do nothing, that is the tap channel, not the script logic: prefer AScript Agent mode, or use an ESP32 Bluetooth HID device as the official docs suggest.

## Configuration

Both platforms use the same `config.py` keys. Common ones:

| Key | Default | Meaning |
| --- | --- | --- |
| `calibrate` | `False` | Print recognition results and ratio coordinates, tap nothing |
| `dry_run` | `False` | Classify the current screen only, tap nothing |
| `target_count` | `0` | Claims to make; `0` means until the daily quota runs out |
| `max_minutes` | `60` | Maximum runtime in minutes |
| `auto_enter` | `True` | `False` means you tap the first ad entry manually |
| `entry_point` | Android `(0.937, 0.063)` / iOS `(0.930, 0.070)` | Fallback ratio coordinates when OCR cannot find "免" |
| `entry_point_alt` | `None` | Alternate entry coordinates, e.g. on the player page |
| `popup_close_point` | `None` | Ratio coordinates of a graphical popup close button |
| `ocr_engine` | `"paddle"` | OCR engine; `mlkit` is faster, iOS also supports `vision` |

All options with comments live in `DEFAULTS` at the top of `reward_core.py`.

## Development

Run the unit tests on a computer, no phone or AScript needed:

```bash
python -m unittest discover -s tests -v
```

Build the importable zips into `dist/`:

```bash
python tools/package.py
```

When changing core logic, keep `android/reward_core.py` and `ios/reward_core.py` byte-for-byte identical; a test enforces this. Platform-specific changes belong in each `__init__.py` and `config.py`.

See [ CHANGELOG.md ](CHANGELOG.md) for release notes.

## Boundaries

- This script only performs the official flow on your behalf through accessibility/automation permissions: ads play in full and rewards are claimed through the official entry. No package modification, no traffic interception, no forged requests, no ad skipping.
- Automation tools may still conflict with Qishui Music's terms regarding scripts, and accounts may be rate-limited or rewards withheld. Use at your own judgment and risk.
- This project is not affiliated with Qishui Music, ByteDance, or AScript. App updates that change wording or entry placement may break recognition; use calibrate mode to adjust.

## License

[ MIT ](LICENSE) © ziixiix
