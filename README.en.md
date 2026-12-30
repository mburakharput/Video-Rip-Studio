<p align="center">
  <img src="assets/app-icon-256.png" alt="Video Rip Studio Logo" width="96" height="96" />
</p>

<h1 align="center">Video Rip Studio</h1>

<p align="center">
  <strong>An FFmpeg-based local application for video conversion, filtering, quality comparison, and interruption-resilient job queue management.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/PySide6-Qt6-41CD52?logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/FFmpeg-Engine-007808?logo=ffmpeg&logoColor=white" alt="FFmpeg" />
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/License-MIT-indigo" alt="MIT License" />
</p>

<p align="center">
  <a href="README.md"><img src="docs/readme-assets/tr.svg" width="24" height="16" alt="" />&nbsp; Türkçe</a> · <a href="README.en.md"><img src="docs/readme-assets/gb.svg" width="24" height="16" alt="" />&nbsp; English</a>
</p>

---

## Key Features

- **FFmpeg Conversion & Filtering:** Resolution, audio streams, codec profiles, and advanced FFmpeg filter options.
- **Atomic Job Queue & Recovery:** Queue states are written atomically to the `kuyruk-*.json` report. After an interruption or shutdown, completed jobs are skipped and remaining jobs can be safely resumed.
- **Source File Safety:** No source video is automatically deleted; output verification and quality comparison are supported.
- **Signed Update Infrastructure:** Secure distribution through verification of valid signed manifests ([docs/GUNCELLEME_IMZA_SOZLESMESI.md](docs/GUNCELLEME_IMZA_SOZLESMESI.md)).

---

## Installation & Development

> **Requirements:** Python 3.12, Windows, and `ffmpeg` and `ffprobe` available on PATH.

```powershell
git clone https://github.com/mburakharput/Video-Rip-Studio.git
cd Video-Rip-Studio
python -m pip install -r requirements.txt
python run_studio.py
```

### Testing & Windows Build
```powershell
python -m unittest discover -s tests -v
.\build-windows.ps1 -Version 0.3.1
```

---

## Project Structure

```text
Video-Rip-Studio/
├── run_studio.py        # Application entry point
├── video_rip_studio/    # Main application package
├── assets/              # Icons and visual assets
├── installer/           # Installer configurations
├── tests/               # Automated test suite
├── docs/                # User guide and technical documentation
│   ├── KULLANIM.md
│   ├── GUNCELLEME_IMZA_SOZLESMESI.md
│   └── THIRD_PARTY.md
└── build-windows.ps1    # Windows build script
```

---

## Download

Visit the [Software Releases](https://github.com/mburakharput/Software-Releases) repository for published Windows packages.

---

## License

This project is licensed under the [MIT License](LICENSE).
