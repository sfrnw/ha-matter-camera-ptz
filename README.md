# Matter Camera PTZ & Privacy (HACS)

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Local **Pan / Tilt / Zoom, Presets, and Privacy Mode** control for **Matter 1.5** cameras (tested live on **Aqara Camera Hub G350**) in Home Assistant — bridging the gap until Home Assistant Core adds native Matter PTZ support (see [home-assistant/architecture#1443](https://github.com/home-assistant/architecture/discussions/1443)).

> **Note on Privacy Mode:** Native Matter camera privacy switches were merged into Home Assistant Core in [home-assistant/core#200215](https://github.com/home-assistant/core/pull/200215) (expected in Home Assistant 2027.1). Once you upgrade to a release that includes built-in privacy switches, you can switch to those and continue using this integration for PTZ and presets.

## Features

- **Zero-YAML UI setup (`config_flow`):** Automatically discovers Matter nodes exposing `CameraAvSettingsUserLevelManagement` (`0x0552`) or `CameraAvStreamManagement` (`0x0551`) from your existing Home Assistant Matter Server.
- **Dynamic hardware bounds:** Reads `PanMin`, `PanMax`, `TiltMin`, `TiltMax`, `ZoomMax`, and `MPTZPresets` directly from the camera instead of hardcoding model limits.
- **Built-in Busy retry:** Automatically retries PTZ commands when the camera motor replies `Busy` during motion (common on Aqara G350).
- **Entities created:**
  - `switch.<camera>_privacy_mode` — toggles Matter soft livestream & recording privacy (`0x0551/19` & `20`). Optional granular `Livestream privacy` and `Recording privacy` config switches are also provided.
  - `select.<camera>_ptz_preset` — jumps to saved Matter `MPTZPresets` (`MPTZMoveToPreset`).
  - `sensor.<camera>_pan` & `sensor.<camera>_tilt` — current position in degrees.
- **Actions / Services:**
  - `matter_camera_ptz.move` (`MPTZRelativeMove`)
  - `matter_camera_ptz.go_to` (`MPTZSetPosition`)
  - `matter_camera_ptz.get_position` (returns `{pan, tilt, zoom}`)
  - `matter_camera_ptz.move_to_preset`, `save_preset`, `remove_preset`

## Installation (HACS)

1. In HACS, open **Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/sfrnw/ha-matter-camera-ptz` as **Integration**.
3. Install **Matter Camera PTZ & Privacy** and restart Home Assistant.
4. Go to **Settings → Devices & Services → Add Integration → Matter Camera PTZ & Privacy** and select your camera.

## Aqara Camera Hub G350 Notes

- Pair the camera to Home Assistant Matter using a **temporary Matter pairing code** from Aqara Home (not the printed code if already bound to another fabric).
- After turning **Privacy mode** off, if you also view the camera over RTSP (`Generic Camera`), reload the RTSP config entry after ~3 seconds so the stream reconnects immediately.
- Position attributes update ~3–4 seconds after a motor movement finishes.

## License

MIT
