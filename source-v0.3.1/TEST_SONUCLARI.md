# Video Rip Studio v0.3.1 — Test raporu
Tarih: 25 Ekim 2026. Ortam: Windows 11 x64, Python 3.13.15, PySide6 6.12.0, FFmpeg 9.0.2 (libx265).

## Çekirdek testleri
python -m unittest discover -s tests -v
Sonuç: 38 test başarılı (9 medya + 9 donanım / politika + 6 GPU + 9 iş akışı testi).
- ffprobe ile süre, video ve ses analizi
- Medium ve Slow ile gerçek HEVC / yuv420p10le test kesitleri
- Tam video kodlama ve benzersiz çıktı adları
- Çalışırken iptal ve yarım çıktı temizliği
- FFmpeg hatasında temizlik ve log
- Geçersiz kesit, HDR, bozuk kaynak ve eksik araçların reddi
- Kaynak SHA-256 değerinin işlem öncesi/sonrası eşitliği
- 1920×1080 → 1280×720 ve altyazı akışı aktarımı
- 720×576 anamorfik kaynakta 4:3 görüntü oranını koruma
- Kabuk kullanmadan argüman listesi; FFmpeg üzerine yazma koruması

## Arayüz ve taşınabilir EXE
Kaynak sürüm ve paketlenmiş EXE'nin yerleşik --self-test yordamı çalıştırıldı.
1280×720 sentetik kaynak analiz edildi; 1 saniyelik HEVC 10-bit çıktı üretildi.
Ses akışı korundu, ilerleme %100'e ulaştı, düğmeler işlem sonunda açıldı,
log dosyası oluştu. Ekran görüntüsü görsel olarak incelendi.
Paketlenmiş EXE'nin makine tarafından okunabilir sonucu:
delivery/packaged-test-final/self-test.json
Tekrar çalıştırma:
    VideoRipStudio.exe --self-test "yazılabilir-test-klasörü"

## Sınırlar
Testler kısa sentetik videolarla yapıldı; saatler süren gerçek dizi kodlaması,
her ses/altyazı biçimi, tüm Windows sürümleri, HDR ve GPU kodlama test edilmedi.
i7-9750H için başlangıç ayarları sunulur; bu rapor cihazda uzun süreli hız
veya sıcaklık ölçümü iddiası içermez. MediAsist dosyaları okunmadı/değiştirilmedi.
FFmpeg ve ffprobe pakete dahildir. Son EXE testi PATH boşken, paketin araçlarıyla çalıştırıldı.

## v0.3.1 donanım doğrulaması
Gerçek cihaz algısı: i7-9750H, 6 fiziksel / 12 mantıksal çekirdek, 63.86 GiB RAM,
Intel UHD 630 ve NVIDIA GeForce GTX 1650; dizüstü olarak algılandı.
Seçim: Medium / CRF 25, pools=6, frame-threads=2, FFmpeg threads=8.
Sentetik donanım senaryoları: zayıf CPU, güçlü masaüstü (16/32), düşük RAM,
dizüstü kaynak payı, eksik algılama, çoklu CPU ve kullanılabilir işlemci sınırı.
Güçlü başka bir bilgisayarda fiziksel test yapılmadı; seçim politikası farklı donanım girdileriyle sınandı.
Arayüz testinde otomatik seçim, elle profil / CRF geçersiz kılması ve otomatiğe dönüş doğrulandı.
Paketlenmiş EXE ile aynı gerçek analiz ve x265 testi tekrar çalıştırıldı.

## GPU ve taşınabilirlik
GTX 1650 üzerinde gerçek hevc_nvenc / Main10 testi ve gerçek MKV kodlaması başarılı.
GPU komutunda CRF / x265 parametreleri yok; CQ, VBR ve p010le kullanımı sınandı.
Sürücü hatası, bulunamayan exe ve zaman aşımı senaryolarında GPU yeteneği kapalı döndü.
Arayüzden hem CPU hem GPU test kesitleri üretildi; çıktı HEVC / yuv420p10le olarak doğrulandı.
Paketlenmiş EXE testi aynı iki yolu kapsar ve kullanılan FFmpeg yolunu JSON raporuna yazar.
Örnek kısa test performansı uzun dizi kodlama hızı için benchmark sayılmaz.

## v0.3 iş akışları
- Ayar JSON gidiş / dönüşü; taşınabilirlik ve geçersiz sürüm / encoder / kalite / filtre reddi.
- Gerçek AAC stereo kodlaması, ilk ses seçimi, altyazı çıkarma; Opus ve sessiz çıktı.
- Gerçek HQDN3D / Unsharp / BWDIF filtre zinciri ve 10-bit çıktı doğrulama.
- Kuyrukta eksik kaynak sonrası devam; hata halinde dur; çalışan işi iptal edip bekleyeni koruma.
- İş eklendiğinde ayar kopyasının sabit kalması.
- Gerçek iki CPU kodlamasından ölçülen boyut / süre raporu ve HTML metin kaçışları.
Arayüz ve paketlenmiş EXE testinde ayar yükleme, AAC + filtreyle iki tam video işi
ve aynı kesitte Medium / Slow / NVENC karşılaştırması çalıştırıldı.
Paketlenmiş EXE, PATH boşken paketin kendi ffmpeg / ffprobe araçlarını kullandı.
Çok uzun kuyruklar ve saatler süren gerçek içerik testi bu kısa sentetik testlerin kapsamı dışındadır.
