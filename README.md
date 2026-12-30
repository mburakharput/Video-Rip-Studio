<p align="center">
  <img src="assets/app-icon-256.png" alt="Video Rip Studio Logo" width="96" height="96" />
</p>

<h1 align="center">Video Rip Studio</h1>

<p align="center">
  <strong>FFmpeg tabanlı yerel video dönüştürme, filtreleme, kalite karşılaştırma ve kesintiye dayanıklı iş kuyruğu yönetim uygulaması.</strong>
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

## Öne Çıkan Özellikler

- **FFmpeg Dönüştürme & Filtreleme:** Çözünürlük, ses akışı, kodek profilleri ve gelişmiş FFmpeg filtre seçenekleri.
- **Atomik İş Kuyruğu & Kurtarma:** Kuyruk durumları `kuyruk-*.json` raporuna atomik olarak yazılır; kesinti veya kapanma sonrası tamamlanan işler atlanarak kalan işler güvenle devam ettirilebilir.
- **Kaynak Dosya Güvenliği:** Hiçbir kaynak video otomatik olarak silinmez; çıktı doğrulaması ve kalite karşılaştırması desteklenir.
- **İmzalı Güncelleme Altyapısı:** Geçerli imzalı manifest doğrulamasıyla güvenli dağıtım ([docs/GUNCELLEME_IMZA_SOZLESMESI.md](docs/GUNCELLEME_IMZA_SOZLESMESI.md)).

---

## Kurulum & Geliştirme

> **Gereksinimler:** Python 3.12, Windows, PATH üzerinde `ffmpeg` ve `ffprobe`.

```powershell
git clone https://github.com/mburakharput/Video-Rip-Studio.git
cd Video-Rip-Studio
python -m pip install -r requirements.txt
python run_studio.py
```

### Test & Windows Derlemesi
```powershell
python -m unittest discover -s tests -v
.\build-windows.ps1 -Version 0.3.1
```

---

## Proje Yapısı

```text
Video-Rip-Studio/
├── run_studio.py        # Uygulama giriş noktası
├── video_rip_studio/    # Ana uygulama paketi
├── assets/              # Simge ve görsel kaynaklar
├── installer/           # Kurulum yapılandırmaları
├── tests/               # Otomatik test paketi
├── docs/                # Kullanım kılavuzu ve teknik belgeler
│   ├── KULLANIM.md
│   ├── GUNCELLEME_IMZA_SOZLESMESI.md
│   └── THIRD_PARTY.md
└── build-windows.ps1    # Windows derleme betiği
```

---

## İndirme

Yayınlanmış Windows paketleri için [Software Releases](https://github.com/mburakharput/Software-Releases) deposunu ziyaret edin.

---

## Lisans

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır.
