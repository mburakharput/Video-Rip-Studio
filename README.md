# Video Rip Studio

Yerel video dönüştürme ve karşılaştırma uygulaması (Python, PySide6, FFmpeg).

## Kaynaktan geliştirme

Python 3.12, FFmpeg/ffprobe (PATH üzerinde, lisans ve README ile), Windows ve Inno Setup 6 (yalnız ayrı kurulum aşamasında) gerekir.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
.\build-windows.ps1 -Version 0.3.1
```

Bağımsız derleme sonucu `dist/VideoRipStudio.exe` ve gereken dosyalar `dist/` altındadır. Bu betik Setup EXE oluşturmaz ve Inno Setup çalıştırmaz. Paketleme aracı `windows-build.json` dosyasının `executable` alanını kullanabilir.

## Güvenlik ve dağıtım

Yayın deposu: `mburakharput/uygulama-guncellemeleri`. Güncelleme sistemi geçerli imzalı manifest olmadan kurulum çalıştırmamalıdır. İmza özel anahtarı ve kişisel bilgiler depoya eklenmez. Uygulamanın kaynak kodlarını dağıtım deposuna yüklemeyin.

Kullanım: `KULLANIM.md`; üçüncü taraf lisansları: `THIRD_PARTY.md`.

Güvenli güncelleme entegrasyonunun yayın/anahtar önkoşulları: `GUNCELLEME_IMZA_SOZLESMESI.md`. Önceki sürümlerin geliştirme ve test notları: `docs/PROJE_GECMISI.md`.

## İş kuyruğu kurtarma

İş kuyruğu çalıştırıldığında işlem durumları `kuyruk-*.json` raporuna atomik
olarak yazılır. Kesinti veya uygulama kapanması sonrasında **İş kuyruğu → Kuyruk
raporunu aç** yoluyla bu dosyayı seçebilirsiniz. Tamamlanan işler yeniden
kuyruğa alınmaz; kalan işler `Bekliyor` olarak geri gelir. Yeniden kodlama
ancak **Kuyruğu başlat** düğmesine basınca başlar. Eski sürüm raporları
(çıktı klasörü alanı olmayanlar) raporun bulunduğu klasörü kullanır.

Kaynak dosyası yoksa, profil/filtre değeri uygunsuzsa veya rapor boyutu 2 MiB
üstündeyse kurtarma reddedilir. Hiçbir kaynak video otomatik olarak silinmez.

## Çözünürlük seçenekleri

**Gelişmiş → Ses ve filtreler → Çıktı çözünürlüğü** alanı dört seçenek sunar:

- `720p` (varsayılan): En çok 1280×720; eski kayıtlı ayarlarda aynı davranış korunur.
- `source`: Kaynağın görüntü boyutunu korumaya çalışır; anamorfik kaynaklar kare piksele dönüştürülür.
- `1080p`: En çok 1920×1080.
- `480p`: En çok 854×480.

Hiçbir mod küçük görüntüyü bilinçli olarak büyütmez. En-boy oranı korunur,
çıktılar HEVC 10-bit MKV olur. Çözünürlük seçimi JSON ayar dosyasına ve
kuyruk raporuna kaydedilir; tanımlanmayan seçenekler reddedilir. HDR kaynakları
için varsayılan ret davranışı korunur; Gelişmiş ayarlardan açıkça seçilirse
PQ/HLG BT.2020 kaynaklar deneysel Rec.709 SDR ton eşleme ile işlenebilir.
HDR koruma, Dolby Vision ve renk doğruluğu garantisi sunulmaz.

## GPU kodlama (geliştirme aşaması)

NVIDIA HEVC NVENC, Intel HEVC QSV ve AMD HEVC AMF profilleri bulunur. Her biri
FFmpeg ile **gerçek dört kare HEVC Main10** kodlama testi başarıyla tamamlanırsa
arayüzde etkinleşir; yalnızca FFmpeg kodlayıcı listesine bakılarak destek varsayılmaz.
Sürücüye, GPU modeline ve FFmpeg derlemesine bağlı olarak seçenekler kapalı kalabilir.
Kalite kontrolleri CRF/CQ/QSV global_quality/AMF CQP için karşılaştırılabilir ölçekler değildir.
Intel QSV ve NVIDIA NVENC, kullanıcı Windows ortamında kısa kodlama testleriyle doğrulandı; AMD AMF için gerçek AMD donanımıyla test yapılmadı. Bu kısa testler tüm cihaz ve sürücü kombinasyonlarını garanti etmez.

### İşlem geçmişi (v7)
Gelişmiş → İşlem geçmişi: çıktı klasöründeki kuyruk raporlarını tarih ve duruma göre listeler. Raporu açabilir veya bitmemiş/hatalı işleri tekrar kuyruğa ekleyebilirsiniz. İşler kendiliğinden başlamaz; işlemi başlatmak için ayrıca **Kuyruğu başlat** düğmesini kullanın. Bozuk veya büyük raporlar geçmiş taramasında yok sayılır.

### v8 arayüz geliştirmeleri
Kaynak, iş kuyruğu ve işlem durum kartları, seçime duyarlı işlem düğmeleri ve isteğe bağlı açılan günlük paneli eklendi. İşlem başlatma ve veri koruma davranışları değişmedi.


## Logo ve Windows test komutu (v10)

Uygulama logosu `assets/logo.png` (şeffaf marka görseli),
`assets/app-icon.png` (pencere simgesi) ve `assets/app.ico` (Windows EXE/Setup)
olarak kaynakta tutulur. PyInstaller `.spec` bunları paket içine kopyalar;
Inno Setup tarifi `dist/` içeriğini kullanır. `build-windows.ps1` kurulum
programı oluşturmaz.

Windows PowerShell 5.1+ ve Python 3.12 kurulu bilgisayarda, ZIP'i **önce kaynak
klasörüne çıkarın** ve o klasörde şu komutu çalıştırın:

```powershell
.\test-windows.ps1 -Version 0.3.1
```

Bu komut bağımlılıkları `Test/.venv` içerisine, FFmpeg dağıtımını `Test/ffmpeg`
içerisine indirir. Kaynakları `Test/Kaynak` altında aramaz. Birim testlerini,
FFmpeg/Qt sağlık kontrolünü ve bağımsız Windows derlemesini çalıştırır.
Sonuç: `dist/VideoRipStudio.exe`. Yalnız test yapmak için `-SkipBuild`
kullanılabilir. İnternet ilk kurulum için gerekir. Windows Setup kurulmaz,
mevcut kullanıcı dosyaları ve yüklenmiş uygulama değiştirilmez.

Python 3.12'de `os.process_cpu_count` bulunmayabilir. Donanım testleri bu
özelliği `create=True` ile taklit eder; uygulama eski Python sürümlerinde
`os.cpu_count` geri dönüş yolunu korur.


## v13 arayüz yerleşimi (geliştirme paketi)

Ana ekran, Ses ve filtreler, İş kuyruğu, İşlem geçmişi ve Kesit karşılaştırması üst çalışma sekmelerinde ayrılır. Ana ekran kendi içinde kaydırılabilir; test/kodlama/iptal düğmeleri, ilerleme ve günlük penceresinin kontrolü sabit alt işlem çubuğundadır. Küçük logo başlık yanında gösterilir. Özellikler ve sürüm numarası korunmuştur. Windows görsel testi gereklidir.
