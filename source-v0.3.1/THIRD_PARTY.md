# Üçüncü taraf bileşenler
Video Rip Studio, Python ve PySide6/Qt kullanır. PyInstaller ile klasör halinde paketlenir.
PySide6 / Qt: LGPL-3.0 veya ilgili ticari/açık kaynak lisansları; kütüphaneler _internal altında ayrı dinamik dosyalardır.
Python: PSF lisansı. PyInstaller: GPL-2.0-or-later ve bootloader dağıtım istisnası.
FFmpeg ve ffprobe, Gyan FFmpeg 9.0.2 full derlemesi olarak ayrı exe dosyaları halinde dahildir. Bu derleme GPL v3 bileşenleri etkinleştirir. ffmpeg/LICENSE, README.txt, BUILD.txt, SOURCE-NOTICE.txt ve MANIFEST.json dosyalarına bakın.
Derleme sağlayıcısı ve kaynak referansları: https://www.gyan.dev/ffmpeg/builds/
FFmpeg kaynak revizyonu: https://github.com/FFmpeg/FFmpeg/commit/946fcce07b
Bu üçüncü taraf araçların lisansları, uygulamanın MIT lisansından ayrıdır.
Windows sistem yazı tipleri sistemden yüklenir; pakete kopyalanmaz.
Bu proje kaynak koduyla birlikte teslim edilmiştir. Üçüncü taraf bileşenlerin hakları sahiplerine aittir.
Qt/PySide kaynakları ve lisansları: https://code.qt.io/pyside/pyside-setup.git/ ve https://www.qt.io/licensing/
Python lisansı: https://docs.python.org/3/license.html
PyInstaller lisansı: https://pyinstaller.org/en/stable/license.html
Paket içindeki THIRD_PARTY_LICENSES klasörüne bakın.
