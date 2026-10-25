# Video Rip Studio v0.3 — Yaklaşımların uygulanması

| İlham alınan yaklaşım | Bu sürümde uygulanan özellik |
| --- | --- |
| HandBrake: kaydedilebilir hazır ayarlar | Profil / kalite / ses / filtre ayarlarını kendi JSON formatımızla kaydetme ve yükleme; bilgisayara göre otomatik CPU seçimi |
| Shutter Encoder: kuyruk ve medya seçenekleri | Çoklu dosya ekleme, sırayla işleme, ses kopyalama / AAC / Opus, altyazı seçimi, hata ve iptal yönetimi |
| StaxRip: isteğe bağlı işlem zinciri | Sabit ve doğrulanan seçeneklerle HQDN3D, Unsharp ve BWDIF; modüler iş tanımı |
| Test ederek karar verme | Aynı kesitte Medium / Slow / NVENC; boyut ve toplam süre raporu, çıktı bağlantıları |

Bu sürüm kendi arayüzünü ve iş akışını uygular. Üç programın kaynak kodları veya
çalıştırılabilir dosyaları pakete eklenmedi; FFmpeg / ffprobe araçları paketlenmiştir.
HandBrake / StaxRip proje ve preset formatlarıyla uyumluluk iddiası yoktur.
Tam AviSynth / VapourSynth çalışma ortamı, serbest kullanıcı betiği, HDR,
otomatik kırpma ve VMAF sonraki geliştirmeler için ayrı modüller / testler gerektirir.

Öncelik: kaynak dosyayı korumak, test edilebilir ayarlar, cihazı aşırı paralel işlerle
yüklemeyen sıralı kuyruk ve açıkça ölçülen sonuçlar.

## Referanslar
- https://handbrake.fr/docs/en/latest/advanced/custom-presets.html
- https://www.shutterencoder.com/documentation/
- https://github.com/staxrip/staxrip
- https://ffmpeg.org/ffmpeg-filters.html
