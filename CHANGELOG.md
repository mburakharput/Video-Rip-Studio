# Video Rip Studio — Geliştirme değişiklikleri

## Geliştirme paketi: ortak medya işlemleri (yayınlanmadı)

- Var olan HEVC 10-bit CPU/GPU motoru, kuyruk sistemi ve imzalı güncelleme altyapısı korunmuştur.
- **Medya işlemleri** alanı eklendi: H.264/H.265/AV1/VP9 video dönüştürme (FFmpeg destekliyorsa), güvenli remux, MP3/AAC/M4A/FLAC/WAV/Opus/Ogg ses dönüştürme/çıkarma ve videodan sesi kaldırma.
- Dört sıkıştırma profili ve tahmini hedef boyuta göre video bit hızı hesabı eklendi. Hedef boyut kesin olarak garanti edilmez.
- Çözünürlük kaynak/1080p/720p/480p seçenekleri; seçili ses akışı, bit hızı, mono/stereo ve örnekleme hızı eklendi.
- Yeni görevler var olan `QueueRunner` ile yürütülür; v1 JSON raporları desteklenmeye devam eder, yeni/mixed kuyruk raporları v2 şemasını kullanır. Kurtarma otomatik başlatmaz.
- Kaynağın üzerine yazmama, çakışan hedefe yazmama, geçici çıktı, FFprobe doğrulaması ve tamamlanınca atomik dosya yayımlama kuralları uygulanır.
- Yeni testlerde gerçek FFmpeg video/ses örnekleri ve uyumsuz format reddi doğrulandı.

### Henüz tamamlanmayanlar

- Whisper/faster-whisper/whisper.cpp entegrasyonu, model güvenliği ve SRT/VTT/TXT.
- Tam toplu sürükle-bırak, per-file profil düzenleme, gelişmiş zaman tahmini, iki geçişli hedef boyut kodlaması.
- GPU kodlayıcıları ile bütün yeni kapsayıcı/codec kombinasyonlarının donanım üzerinde doğrulanması.
- Windows PySide6 UI kabul testleri (bu geliştirme ortamında PySide6 kurulu değil), Windows EXE ve kurulum testi.
- Yayın imza anahtarının gerçek güvenilir açık anahtarla yapılandırılması. İmza kontrolü **asla** atlanmaz.

Bu geliştirme bir üretim sürümü veya GitHub yayını değildir. Uygulama sürüm numarası değiştirilmemiştir.

## v29 (geliştirme / ön izleme)

- Kullanıcı başlatmalı ortak kuyrukta `transcribe` görevi; v2 kuyruk kayıtlarıyla kurtarma.
- İsteğe bağlı çevrimdışı `faster-whisper` CPU/int8 bağlayıcısı; otomatik model indirme yok.
- SRT, VTT, TXT altyazı/döküm; kaynak korunur, dosya atomik yayımlanır.
- Model klasörü ve isteğe bağlı SHA-256 bütünlük doğrulaması, iptal koruması.
- Gerçek model ve Windows dağıtımı için ek kabul testleri gerekli.

## v30 — Mimari sağlamlaştırma, ilk dilim (henüz yayın değil)
- v2 medya görevlerinde merkezi `MediaPlan`/`evaluate_media_plan` kararı.
- Aynı çıktı için süreçler arası güvenli rezervasyon; eski kaynaklar ve mevcut hedefler korunur.
- Ön işlem planı v2 kuyruk raporunda kayıtlı.
- 12 yeni regresyon testi; 145 toplam, 137 başarılı, 8 atlanan.
- Kapsam ve eksikler: `V30_MIMARI_KABUL_RAPORU.md`.

## v31 — Filee referanslı mimari sağlamlaştırma (geliştirme kaynağı)
- Yeni medya görevlerinde ortak `MediaPlan` kararı komut oluşturucusuna tek seferlik aktarılır; HDR ve uyumsuz/kapak video akışları sessizce düşürülmez.
- İşlem öncesi `preflight_media`: kaynak, hedef, uzantı, disk alanı, codec ve akış doğrulaması.
- Mevcut GPU kısa kodlama sonuçlarına bağlanabilen `discover_engines` yetenek kaydı. FFmpeg'de listelenen GPU kodlayıcılarını test edilmeden etkin saymaz.
- Mevcut v1 HEVC preset formatını bozmayan yeni medya profil kaydet/yükle işlevi. Dosyaya kaynak/çıktı/model yolu yazılmaz.
- Medya sekmesine dosya sürükle-bırak işlem önerileri; hiçbir iş kendiliğinden başlamaz.
- Eşzamanlı hedef çakışmaları için alternatif isim önerisi ve mevcut kilit rezervasyonunun korunması.
- Kuyruk raporlarında yeni medya görevleri için aşama, gerçek ilerleme ve yapılandırılmış hata bilgisi.
- 15 yeni mimari test. Windows'taki gerçek PySide6 görünümü ve EXE henüz doğrulanmadı.
