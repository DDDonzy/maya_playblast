# Maya Playblast Tools

English | [中文](README_CN.md)

Maya animation playblast tool  
Direct Viewport 2.0 offscreen memory streaming into GPU-accelerated FFmpeg encoding (H.264 / H.265 / AV1 with automatic CPU fallback), zero temporary image sequences on disk, resolution/scale control, and scene audio mixing.

Supported versions: Maya 2022 / 2023 / 2024 / 2025 / 2026 / 2027 (PySide2 & PySide6)

## Installation

### Drag-and-drop install (recommended)

1. Open Maya (2022–2027)
2. Drag the `install.py` file from the project into the Maya viewport
3. Wait for the confirmation dialog (offline ready — FFmpeg 7.1 is bundled, no internet required)
4. The plugin is copied to Maya's user directory (`Documents/maya/playblastTools/`), the button appears immediately without restarting Maya, and you can safely delete the downloaded folder

### Manual setup (optional)

If drag-and-drop does not work, add the `modules` directory to Maya's `MAYA_MODULE_PATH` environment variable, then restart Maya.

## Usage

### Basic controls

| Action | Function |
|---|---|
| Left-click the button | Save dialog opens, exports video with current settings |
| Right-click the button | Opens the output options menu |
| Press `ESC` during export | Cancels playblast and cleans up incomplete output |

### Output options (right-click menu)

| Option | Description |
|---|---|
| Auto Play | Play the video automatically after export |
| Sound | Mix in the audio loaded on the time slider (silently exports without sound if no audio is loaded) |
| Container | Container format: MP4 / MKV |
| Video Codec | Video codec: AV1 / H.265 / H.264 (auto GPU NVENC/AMF/QSV with CPU fallback) |
| Resolution | Resolution: presets / view size / render settings |
| Quality | Quality level: High / Medium / Low |
| Scale | Render scale: 25% / 50% / 75% / 100% |
| Preset | Preset profiles: apply, save, delete (current options are remembered across restarts) |
| Language | UI language: Auto (follow Maya) / English / 中文 |

### Notes

- Viewport frames stream directly in memory to FFmpeg with zero temporary JPG/PNG files written to disk
- GPU hardware encoders (`NVENC` / `AMF` / `QSV` / `MF`) are probed automatically and fall back cleanly to CPU software encoding when unavailable
- The save location is remembered and used as the default directory next time
- Audio comes from the audio loaded on the Maya time slider (Time Slider > Sound menu)
- The UI automatically follows Maya's interface language (Simplified Chinese / English)
- The right-click menu stays open while adjusting multiple options; it closes only when clicking outside or choosing Playblast
