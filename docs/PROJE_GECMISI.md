# Proje geçmişi ve eski test notları

> Bu dosyadaki bölümler tarihsel kayıtlardır. Güncel test sonuçlarının yerine geçmez.
> Güncel kullanım: `KULLANIM.md`; güvenli yayın koşulları: `GUNCELLEME_IMZA_SOZLESMESI.md`.

---
## Eski kaynak: `GELISTIRME_DURUMU.md`

# Video Rip Studio — geliştirme durumu (18 Kasım 2026)

## Bu devam paketinde uygulananlar

- `jobs.QueueRunner` rapor kaydını geçici dosyaya `fsync` edip atomik `replace` ile günceller; hata/kesintide yarım rapor riski azaltılır.
- `jobs.recover_queue_report` kaynak/profil/kalite/filtre/kimlik/kesit değerlerini doğrulayarak tamamlanmamış işleri yeniden kurar; hiçbir işi çalıştırmaz.
- UI → İş kuyruğu ekranına `Kuyruk raporunu aç` düğmesi eklendi. Kullanıcı raporu seçip listeyi gözden geçirmeden otomatik yeniden işleme yapılmaz.
- İş raporları artık her işin `output_dir` değerini kaydeder; eski şemada geriye dönük olarak rapor klasörü kullanılır.
- `tests/test_queue_recovery.py` ile kurtarma, geçersiz veri, tekrar eden kimlikler ve boyut sınırı testleri eklendi.
- Linux üzerinde `python -m unittest discover -s tests -q`: 53 test, OK (1 skipped). Testler Windows EXE, gerçek kurulum veya GPU donanım testi değildir.

## Hâlâ engelleyici veya doğrulanmamış

- Mevcut güvenilir Ed25519 **açık anahtarı** ve merkezi yayın sisteminin gerçek manifest adı/sözleşmesi bulunamadı. Bunlar doğrulanmadan imzalı otomatik güncellemenin üretimde kullanılması güvenli değil; kod bu durumda kurulumu reddeder.
- `release_tools/Publish-VerifiedInstaller.ps1` hâlâ yalnız EXE ve SHA256SUMS yayımlıyor; güncelleyicinin beklediği imzalı manifest/ayrık imza zinciriyle eşleştirilmesi gerekiyor. İmza özel anahtarı depoya veya dağıtım paketine eklenmeyecek.
- Windows PowerShell 5.1, PyInstaller, Inno Setup, canlı FFmpeg/NVENC ve Windows yükseltme senaryoları burada çalıştırılmadı.
- HDR, yeni GPU kodlayıcıları, çözünürlük profilleri, ileri ses/altyazı akışı yönetimi ve kapsamlı arayüz yenilemesi henüz yapılmadı.
- GitHub `main` değiştirilmedi; bu paket yerel kaynak çıktısıdır. İlgili değişiklikler PR üzerinden birleştirilmeden CI onayı verilmiş sayılmaz.

## Yayın hattı uyumu (aynı devam paketinde)

- Video Rip Studio yayınlama betiğindeki başka uygulama yapılandırması kaldırıldı.
- `tools.verify_release_inputs`: paketleme aşamasından gelen Setup EXE, manifest ve ayrık imzayı **uygulamaya sabitlenmiş güvenilir açık anahtarla** çevrimdışı doğrular; dosya adını, boyutu, SHA-256 ve etiketi kontrol eder.
- `Publish-VerifiedInstaller.ps1`, `-InstallerPath`, `-ManifestPath`, `-SignaturePath` ister; GitHub CI'nin ürettiği uygulama EXE'sini Setup zannetmez. İmzasız manifestle yayın engellenir. `-Publish` verilmezse yalnız ön doğrulama yapar.
- Bu işlem, dışarıda üretilen Setup'ın doğru `dist` çıktısından paketlendiğini **tek başına ispatlamaz**. Bu bağı paketleyici kabul testleri ve kaynak commit kanıtı sağlamalıdır.
- Test toplamı 57 (1 atlanan); Windows dağıtım imzası henüz gerçek anahtar ve paketleme ortamında doğrulanmadı.

## Devam aşaması: çözünürlük desteği

- `ProcessingOptions.resolution` için izinli değerler `source`, `1080p`, `720p`, `480p`; varsayılan `720p` ve eski JSON ayarları geriye dönük uyumlu.
- FFmpeg komut üretiminde çözünürlük sınırı ve büyütmeme davranışı eklenip kare piksel düzeltmesi korundu.
- İş çıktısında seçilen çözünürlük etiketi bulunur; kodlama sonrasında çıktı boyutları doğrulanır.
- Ses/filtreler sekmesine çözünürlük seçicisi ve profil içe/dışa aktarmasına alan eklendi.
- `tests/test_resolution.py` ile dört seçeneğin gerçek FFmpeg çıktısı, filtre sınırları, bozuk ayar reddi ve eski kayıt uyumluluğu sınandı.
- Bu aşamada `python -m unittest discover -s tests -q`: **61 test (1 atlanan), hata yok**. Ortamda PySide6 bulunmadığından GUI/Windows EXE smoke testleri yapılamadı.
- Önceki belgedeki 'çözünürlük profilleri henüz yapılmadı' maddesi artık bu dört seçenek için kapanmıştır; HDR ve yeni GPU kodlayıcıları açık kalır.


### v4 — ses ve altyazı seçimleri

- `ProcessingOptions` kaynak akış indekslerini isteğe bağlı olarak saklar.
- FFmpeg `-map` argümanları türü ve indeksi doğrulanan akışlardan oluşturulur.
- Arayüzde kaynak analizi sonrasında seçilebilir ses/altyazı listeleri gösterilir.
- Önceki ayar dosyaları ve `all`/`first`/`none` kipleri korunmuştur.
- Çoklu kuyrukta farklı kaynaklara tek dosyanın indeksleri aktarılmaz.
- Yeni gerçek FFmpeg testleri dahil toplam 67 test çalıştı, 1 test atlandı.
- Windows EXE/kurulum ve Ed25519 üretim anahtarı entegrasyonu halen doğrulanmalı.


### v5 — kontrollü HDR → SDR ton eşleme

- Varsayılan HDR reddi korunur. Kullanıcı ayarlardan açıkça `sdr` seçerse desteklenen BT.2020 PQ/HLG içerikler için FFmpeg `zscale` + `tonemap` + Rec.709 dönüşümü yapılır. Bu HDR koruma değildir.
- FFmpeg filtre yeteneği önceden kontrol edilir; giriş renk etiketleri eksik/geçersizse işlem durur. Üretilen çıktıdaki Rec.709 transfer etiketi doğrulanır.
- Eski ayarların varsayılanı `reject` ve mevcut SDR kodlama davranışı korunur.
- `tests/test_hdr_tonemap.py` içinde gerçek PQ/BT.2020 test klibiyle dönüşüm sınandı: **71 test çalıştı, 1 atlandı, 0 hata**.
- Linux ortamında PySide6 olmadığı için arayüz smoke testi çalıştırılamadı. Windows EXE, GPU ve Setup entegrasyonu halen bekliyor.
- HDR dönüşümünün görsel doğruluğu nesnel/öznel referans testleriyle henüz onaylanmadı; deneysel kalmalıdır.


## v6 — GPU kodlayıcı genişletmesi
- Intel HEVC QSV ve AMD HEVC AMF profilleri eklendi; NVENC ve CPU x265 korundu.
- Her kodlayıcı bağımsız FFmpeg Main10 kısa kodlama testini geçmeden arayüzde açılmıyor.
- Kaydedilen ayarlar yeni GPU profilleriyle yüklenebiliyor. Karşılaştırma özelliği tüm doğrulanan GPU'ları kapsıyor.
- Python unittest: 76 test, 1 atlanan, 0 hata (75 başarılı). Python derleme denetimi geçti.
- Windows/Intel/AMD gerçek donanım kodlama ve PySide6 smoke testi bu ortamda tamamlanamadı (PySide6 yok).
- GitHub `main` dalı değiştirilmedi; kaynaklar yerel teslim paketinde.

## v7 — İşlem geçmişi

- `video_rip_studio/history.py`: Seçilen çıktı klasöründeki `kuyruk-*.json` raporlarını salt okunur ve boyut/sayı sınırlı tarama; durum özeti, filtre ve bozuk kayıtları güvenle atlama.
- `video_rip_studio/ui.py`: İşlem geçmişi sekmesi, durum filtresi, yenileme, raporu açma ve yalnızca kullanıcı tıklamasıyla tamamlanmamış/hatalı işleri kuyruğa geri alma.
- `tests/test_history.py`: Rapor filtreleme, bozuk kayıt, alt klasöre geçmeme, boyut sınırı testleri.
- Doğrulama: `python -m unittest discover -s tests -q` → 81 test çalıştırıldı, 80 başarılı, 1 atlandı. `compileall` başarılı.
- Kısıt: PySide6/Windows GUI smoke, Windows EXE, Inno Setup ve gerçek donanım doğrulaması bu ortamda yapılmadı. Github main değiştirilmedi.


## v8 — Arayüz ve işlem paneli (18 Kasım 2026)
- Kaynak, kuyruk ve işlem metrikleri görünür durum kartları olarak eklendi.
- İşlem ilerleme yüzdesi ayrı bir metinle görüntüleniyor.
- Kuyruk bekleyen/tamamlanan/hatalı özetini gösteriyor, seçim yokken Seçileni çıkar devre dışı.
- Geçmiş raporu seçimiyle rapor açma/yeniden deneme düğmelerinin durumu eşleşiyor.
- İşlem günlüğü varsayılan gizli, göster/gizle ve ekranı temizle denetimleri var.
- Daha kompakt boşluklar ve sekme stilleri uygulandı.
- Python testleri: 81 çalıştırıldı, 80 geçti, 1 atlandı. PySide6 kurulmadığından görsel GUI testi yapılamadı.
- GitHub main değiştirilmedi, PR açılmadı, Windows Setup oluşturulmadı.


## v10 — marka bütünlüğü ve test kurulumu
- v9'da eklenen şeffaf logo/ICO kaynak paketinde korunuyor. Logo, PyInstaller
  EXE simgesi ve Qt pencere simgesi olarak ayarlı; Inno Setup kurucu simgesi
  de aynı ICO'yu kullanıyor.
- Python 3.12 donanım testi (`process_cpu_count`, `create=True`) tekrar doğrulandı.
- `test-windows.ps1` bağımlılıkları ve FFmpeg dağıtımını izole `Test` dizinine
  hazırlar; `requirements.txt` gerçek kaynak kökünden bulunur.
- Inno Setup [Files] bölümü, `build-windows.ps1` çıktısı olan `dist/` ile
  eşleştirildi. Eski `tools/build.ps1`, aynı bağımsız derlemeyi çağırır.
- `tools/package.py` yeni logo ve test betiklerini kaynak arşivine ekler;
  arşiv adı uygulamanın sürümüne bağlıdır.
- Windows EXE, kurulum, gerçek GPU ve Ed25519 üretim anahtarıyla yayın testleri
  Linux üzerinde çalıştırılmadı. GitHub `main` değiştirilmedi.

---
## Eski kaynak: `ROADMAP.md`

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
- HDR → SDR için deneysel BT.2020 PQ/HLG ton eşleme eklendi; renk doğruluğu, HDR koruma ve Dolby Vision hâlâ ayrı kapsam gerektirir.
- VapourSynth / AviSynth entegrasyonu ayrıca değerlendirilecek.

settings.py: doğrulanan ayarlar ve taşınabilir profil
jobs.py: iş modeli, sırayla yürütme, iptal ve raporlar
core.py: kaynak analizi, komut üretimi ve güvenli çıktı
encoders.py: GPU yetenek kontrolü ve NVENC seçenekleri
hardware.py: cihaz algısı ve kaynak önerisi
ui.py: Türkçe arayüz ve arka plan çalışanları

---
## Eski kaynak: `TEST_SONUCLARI.md`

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

---
## Eski kaynak: `YAKLASIMLAR.md`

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

---
## Eski kaynak: `MERKEZI_GUNCELLEME_GECISI.md`

# Video Rip Studio — Merkezi güncelleme geçişi

- Özel kaynak deposu: https://github.com/mburakharput/video-rip-studio-private
- Herkese açık dağıtım: https://github.com/mburakharput/uygulama-guncellemeleri
- Geçerli yayımlanmış kurulum: VideoRipStudio-v0.3.1

Bu kaynak paketi güncelleme kontrolünü ortak dağıtım deposuna yönlendirir. Ortak depo
pek çok uygulama barındırdığından `releases/latest` yerine sayfalanan GitHub
Releases listesini inceler. Yalnız `VideoRipStudio-vX.Y.Z` etiketlerini, kararlı
ve ilgili `VideoRipStudio-Setup-X.Y.Z.exe` kurulum varlığı olan kayıtları kabul eder.
Diğer uygulamaların yayımları kesinlikle Video Rip Studio güncellemesi sayılmaz.

## Sıradaki adımlar

1. Kaynak kodunu özel depoda güncelleyin (ZIP veya açılmış dosyalar).
2. GitHub Actions kotası yenilenince Windows üzerinde test ve kurulum derlemesini çalıştırın.
3. Yeni sürüm numarasıyla kurulum oluşturun (v0.3.1 kurulumunu değiştirmeyin).
4. Yeni kurulum dosyasını, doğrulama dosyalarını ve manifesti `VideoRipStudio-vX.Y.Z`
   etiketli bir Release olarak yalnız ortak dağıtım deposuna yükleyin.
5. Eski açık depodaki v0.3.1 sürümünü, eski kurulumların güncelleme bağlantısı için
   geçiş süresince koruyun.

Bu kaynak ZIP Windows EXE değildir. EXE bu ortamda oluşturulmamıştır.

