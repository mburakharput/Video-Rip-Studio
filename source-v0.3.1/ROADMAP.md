# Video Rip Studio geliştirme durumu
Tamamlandı:
- v0.1: güvenli kodlama, analiz, test kesiti, günlükler.
- v0.1.1: yerel donanım algısı ve otomatik CPU profili.
- v0.2: paket araçları ve NVENC 10-bit.
- v0.3: ayar dosyaları, ses / filtre seçenekleri, sıralı kuyruk ve kesit karşılaştırma raporu.

Sonraki adaylar:
- Kalıcı kuyruk ve yeniden açılışta kontrollü devam.
- Ses dili / tekil akış seçimi ve özelleştirilebilir ses bit hızı.
- Intel QSV / AMD AMF; yetenek testleri ayrı tutulmalı.
- Otomatik kırpma, VMAF / SSIM ve referans görüntü karşılaştırması.
- HDR ve VapourSynth / AviSynth entegrasyonu ayrı kapsam gerektirir.

settings.py: doğrulanan ayarlar ve taşınabilir profil
jobs.py: iş modeli, sırayla yürütme, iptal ve raporlar
core.py: kaynak analizi, komut üretimi ve güvenli çıktı
encoders.py: GPU yetenek kontrolü ve NVENC seçenekleri
hardware.py: cihaz algısı ve kaynak önerisi
ui.py: Türkçe arayüz ve arka plan çalışanları
