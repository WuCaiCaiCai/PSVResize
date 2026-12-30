# PSVResize

> An interactive batch media converter for PlayStation Vita (PSV) players to convert local videos and music into PSV-compatible MP4 and MP3 files.

🌐 English | [简体中文](README.md)

## 📖 Overview

PSVResize is a lightweight interactive CLI tool (with folder-picker dialogs via `tkinter`) built exclusively on the Python standard library and FFmpeg—no third-party Python packages required. It streamlines preparing high-bitrate TV shows, movies, and lossless music for the PlayStation Vita, handling format compatibility, subtitle burn-in, low audio volume, and album cover normalization.

## ✨ Features

### 🎬 Video Compression (PSV-Compatible MP4)

| Feature | Description |
|---------|-------------|
| Resolution & Aspect Modes | Supports `960x544` (native PSV), `960x540`, and custom even dimensions; choose between full-frame padding (`pad`) or smart fill (`crop` with automatic fallback for ultrawide videos) |
| GPU Acceleration & Fallback | Auto-detects NVIDIA NVENC, AMD AMF, and Intel QSV, automatically falling back to CPU `libx264` if hardware encoding fails |
| Quality Presets & Bitrate Cap | Three presets (High / Balanced / Fast & Small); caps frame rate above 30fps to `29.97fps` and dynamically caps `maxrate` from source bitrate to prevent output bloat |
| Smart Subtitle Matching & Burn-In | Supports external (`.ass` / `.ssa` / `.srt` / `.vtt`) and internal text subtitles; matches by episode number and title similarity with optional manual selection and original ASS/SSA style preservation |
| Series Batch Mode | Naturally sorts episodes, lets you pick one subtitle rule for the entire folder, and renames outputs cleanly as `Title [PSV] 01.mp4` |
| Audio Track & Volume Boost | Interactive multi-track selection with optional stream copy, fixed dB boost (1–20 dB), or EBU R128 loudness normalization (`loudnorm`) |

### 🎵 Music Conversion (PSV-Compatible MP3)

| Feature | Description |
|---------|-------------|
| Recursive Batch Conversion | Scans `.flac`, `.wav`, `.ape`, `.m4a`, `.mp3`, `.ogg`, `.opus`, `.wma`, and `.aif(f)` while preserving folder structure across 5 bitrate presets (96–320 kbps) |
| Cover Art Normalization | Uses embedded cover art or external `cover`/`folder` images and normalizes them to `≤800px` Baseline JPEG by default for reliable PSV display |
| ID3v2.3 Tag Sanitization | Writes ID3v2.3 tags, filters out garbled duplicate tags caused by non-UTF-8 encodings, and unifies lyrics tag keys |
| Incremental Processing | Automatically ignores already-converted `[PSV]` files and supports skipping or overwriting existing outputs |

## 🚀 Quick Start

### Requirements

- **OS**: Windows (recommended, includes double-click launcher `start.bat`); also runs on macOS / Linux via Python
- **Python**: Python 3.10+ (standard library only)
- **FFmpeg**: `ffmpeg` and `ffprobe` available in `PATH` (or place `ffmpeg.exe` and `ffprobe.exe` next to `psv_resize.py`)

### Installation & Usage

1. Clone the repository or download the source:

```bash
git clone https://github.com/WuCaiCaiCai/PSVResize.git
cd PSVResize
```

2. Run the tool:

- **Windows**: Double-click `start.bat`.
- **Command line**:

```bash
python psv_resize.py
```

## 📖 Usage Guide

### Basic Workflow

1. Choose a mode: `1. Video Compression` or `2. Music Conversion`.
2. Select the **input** and **output** directories via the dialog (canceling output selection defaults to `psv_output` or `psv_music` inside the input folder).
3. Follow the interactive prompts (press Enter to accept the recommended defaults).
4. Review the summary and wait for batch processing to finish with per-file size stats.

### Preset Reference

#### Video Quality Presets

| Preset | x264 Preset / CRF | Max Bitrate | Audio Bitrate (when re-encoded) | Best For |
|--------|-------------------|-------------|---------------------------------|----------|
| 1. High Quality | `slow` / CRF 20 | 2500k | 128k | Higher visual clarity with ample storage |
| 2. Balanced (Recommended) | `medium` / CRF 23 | 1800k | 112k | Good balance of size and quality |
| 3. Fast & Small | `superfast` / CRF 30 | 650k | 64k | Smaller file size and faster encoding |

#### Music Bitrate Presets

| Option | Bitrate | Approx. Size (4–5 min track) |
|--------|---------|------------------------------|
| 1 (Recommended) | 128 kbps | ~3–5 MB |
| 2 | 96 kbps | ~2.5–3.5 MB |
| 3 | 160 kbps | ~4.5–5.5 MB |
| 4 | 192 kbps | ~6 MB |
| 5 | 320 kbps | ~10 MB |

## ⚠️ Notes

- **Image-based Subtitles**: Only text-based internal subtitles (ASS/SSA/SRT/WebVTT, etc.) are supported; bitmap formats such as PGS or VobSub are skipped.
- **Audio Stream Copy**: Selecting "no audio processing" in video mode copies the source audio stream (`-c:a copy`). For MKV files with FLAC, Opus, DTS, AC3, or multi-channel audio, enable volume boost or loudness normalization to re-encode as stereo AAC.
- **Music Output Directory**: The output folder cannot be the input folder itself or its parent; otherwise it defaults to `psv_music`.
- **Duplicate Prevention**: Files already ending with `[PSV]` or `_psv` are automatically excluded.
