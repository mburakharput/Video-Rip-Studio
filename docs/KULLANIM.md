# Video Rip Studio v0.3.1

Bağımsız Türkçe Windows 10/11 64-bit masaüstü uygulaması (Windows 11 üzerinde test edildi). MediAsist ile bağlantısı yoktur.

## Hızlı başlangıç
1. Taşınabilir ZIP'i bir klasöre çıkarın. İçindeki VideoRipStudio klasörünü bütünüyle koruyun.
2. VideoRipStudio.exe dosyasını açın. Python kurmanız gerekmez.
3. FFmpeg ve ffprobe pakete dahildir; ayrıca kurulum gerekmez. ffmpeg ve _internal klasörlerini exe yanında tutun.
4. **Video ekle** ile kaynak seçin; ffprobe analizi tamamlanır.
5. Donanım başlangıçta otomatik algılanır ve profil seçilir. Ayrı çıktı klasörünü seçip 30 saniyelik test üretin.
6. Testi kendi video oynatıcınızla izleyin. Daha yüksek kalite için CRF'yi azaltın (örneğin 23). Sonra **Tüm videoyu kodla** seçin.

## Ayarları kaydetme / yükleme
Kodlama profili, kalite, ses, altyazı ve filtre seçimlerini Ayarları kaydet ile JSON dosyasına yazabilirsiniz.
Ayarları yükle aynı seçimleri geri uygular. Kaynak ve çıktı yolları kaydedilmez.
Otomatik CPU seçimi kaydedilmişse yüklenen bilgisayarın donanım önerisi yeniden uygulanır.
GPU isteyen ayar, seçilen NVENC/QSV/AMF kodlayıcısı kısa kodlama testini geçmediyse reddedilir.
Bu, Video Rip Studio'nun kendi formatıdır; HandBrake / StaxRip ayar dosyalarını doğrudan içeri almaz.

## Ses ve filtreler
- Tüm sesler / yalnız ilk ses / sessiz çıktı seçilebilir.
- Orijinali kopyala, ses kalitesini ve kanal düzenini korur.
- AAC 128 kb/s stereo ve Opus 96 kb/s stereo sesleri yeniden kodlar; çok kanallı ses iki kanala düşer.
- Altyazıları koru kapatılırsa altyazılar alınmaz; dosya ekleri her durumda korunur.
- Gürültü azaltma: Kapalı, Hafif veya Orta (HQDN3D).
- Hafif keskinleştirme: isteğe bağlı Unsharp.
- Geçmeli görüntü düzeltme: yalnız interlaced işaretli karelerde BWDIF, send_frame.
Filtreler varsayılan kapalıdır. Gürültü azaltma film dokusunu / ince ayrıntıları değiştirebilir;
keskinleştirme kenarları belirginleştirebilir. Kısa testte kontrol edin.
BWDIF işaretlenmemiş geçmeli kaynakları otomatik tespit etmez; ters telecine değildir.
Ölçekleme en-boy oranı ve 720p üst sınırı korunur. Filtreler CPU üzerinde çalışır.

## İş kuyruğu
İş kuyruğu sekmesinde Kaynağı kuyruğa ekle veya Çoklu video ekle kullanın.
Kuyruğa eklenen işler tam videoyu kodlar; kısa test düğmeleri kuyruktan bağımsızdır.
Her iş eklenirken profil, kalite, ses, filtre, araç yolları ve çıktı klasörü sabitlenir.
Sonradan arayüzdeki ayarları değiştirmek bekleyen işleri değiştirmez.
İşler sırayla çalışır; aynı anda bir kodlama vardır.
Hata olursa kalan işleri durdur seçeneği kapalıyken bozuk kaynak atlanıp diğerine geçilir.
İptal çalışan işin yarım çıktısını temizler ve bekleyenleri başlatmaz.
Bekleyenleri aynı açık oturumda Kuyruğu başlat ile sürdürebilirsiniz.
Başarısız / iptal edilmiş işi yeniden denemek için çıkarıp yeniden ekleyin.
Kuyruk durum raporu ilk işin çıktı klasörüne JSON olarak yazılır.
Kuyruk oturumu uygulama kapanınca otomatik geri yüklenmez; durum raporu bir devam dosyası değildir.

## Kesit karşılaştırması
Kaynak ve başlangıç / süre seçin, Kesit karşılaştırması sekmesinden başlatın.
CPU Medium ve Slow ile kısa kodlama testini geçen GPU kodlayıcıları aynı kesitte sırayla çalışır.
CPU CRF ve GPU CQ ayrı ayrı ayarlanır; aynı sayı aynı kalite anlamına gelmez.
Tüm denemelerde aynı ses ve filtre ayarları kullanılır.
HTML raporunda dosya boyutu, analiz / kodlama / doğrulama dahil geçen süre ve çıktı bağlantıları vardır.
Gerçek zaman oranı kesit süresinin toplam işlem süresine bölünmesidir.
Görsel kalite skoru / VMAF hesaplanmaz. Videoları açıp izleyerek karar verin.
Kısa kesit performansı uzun video hızına veya tüm filmdeki boyuta garanti değildir.
İptal / hatalar raporda görünür; biten örnekler korunur.

## Pakete dahil araçlar
Windows ZIP içinde ffmpeg/ffmpeg.exe ve ffmpeg/ffprobe.exe bulunur. Sistem PATH ayarından bağımsız çalışır.
İkisi de bu bilgisayardaki Gyan FFmpeg 9.0.2 full derlemesinin değiştirilmemiş kopyalarıdır.
Lisans, derleme bilgisi, kaynak referansları ve SHA-256 değerleri aynı ffmpeg klasöründedir.
Başka bir sürüm kullanmak isterseniz paket içindeki ffmpeg klasöründeki araçları kullanın.
Elle seçilen klasör önceliklidir; ardından paket araçları, ardından sistem PATH denenir.
Araç klasörü değişince GPU desteği yeniden sınanır.
Resmî kaynaklar: https://ffmpeg.org/download.html ve https://www.gyan.dev/ffmpeg/builds/

## CPU kalite / GPU hız
Varsayılan CPU kalite, donanıma göre x265 profilini seçer.
GPU hız seçenekleri NVIDIA NVENC, Intel QSV ve AMD AMF ile HEVC 10-bit kodlamayı destekler; yalnızca gerçek kısa kodlama testi başarılı olan seçenekler açılır.
Başlangıçta seçili FFmpeg ile 4 karelik gerçek 10-bit kodlama testi yapılır (20 saniye zaman aşımı).
Başarısızsa GPU seçeneği kapanır, hata günlüğe yazılır. Sadece ekran kartı adına veya encoder listesine güvenilmez.
Destek NVIDIA sürücüsüne, FFmpeg derlemesine ve donanıma bağlıdır. Uygulama sürücü kurmaz.
AMD AMF ve Intel QSV kodlama bu sürümde desteklenmez; CPU seçeneği kullanılabilir.
GPU modunda çözme ve ölçekleme CPU'da, video kodlama seçilen GPU kodlayıcısında yapılır. Tüm işlem GPU üzerinde değildir.
CQ 25 ve CRF 25 aynı kaliteyi veya dosya boyutunu ifade etmez. İki modu test kesitleriyle karşılaştırın.
CPU profili ve otomatik CPU önerisi GPU modunda devre dışıdır. GPU P5 sabit başlangıç profilidir.
İşlem sırasında GPU hatası olursa sessizce CPU'ya geçilmez; işlem hata verir ve yarım çıktı temizlenir.
Kaynaklara, sürücüye ve iş yüküne göre hız farkı değişir; belirli hız çarpanı vaat edilmez.

## Başlangıç profilleri
- Dengeli: 720p, libx265, Medium, CRF 25, yuv420p10le.
- Sıkıştırma: aynı ayarlar, Slow, CRF 25.
- Kalite: Slow, CRF 23.
- Hafif: Fast, CRF 25.
- GPU hız: NVIDIA NVENC P5, CQ 25, Main10.
- CRF 16–35 arasında ayarlanabilir. Daha düşük değer genellikle daha büyük ve daha kaliteli çıktı üretir.
- Uzun kenar en fazla 1280, yükseklik en fazla 720; en-boy oranı korunur ve boyutlar çift sayıdır. 720p etiketi bir üst sınırdır.
- Küçük SDR kaynak büyütülmez (anamorfik piksel oranı kare piksele normalleştirilir).
- MKV çıktı; ilk gerçek video, tüm sesler, altyazılar ve ekler alınır. Ses yeniden kodlanmaz. Veri akışları alınmaz.
- Tam kodlamada bölüm işaretleri kopyalanır; kısa testte bölüm işaretleri çıkarılır.
- Video kare hızı kaynak zaman damgalarından korunur; ayrıca sabit FPS zorlanmaz.
- HDR kaynaklar varsayılan olarak engellenir. İsteğe bağlı HDR → SDR (BT.2020 PQ/HLG → Rec.709) ton eşleme deneysel olarak sunulur. Önce kısa test yapıp görüntüyü karşılaştırın; Dolby Vision, HDR koruma ve renk doğruluğu garantisi yoktur. FFmpeg zscale ve tonemap filtreleri zorunludur.

## Otomatik donanım ve profil seçimi
Her açılışta CPU adı, fiziksel ve kullanılabilir mantıksal çekirdekler, RAM ve ekran kartları yerel olarak algılanır.
Windows API'leri / kayıt defteri kullanılır; gerekirse zaman sınırlı CIM sorgusu yapılır. Yönetici izni gerekmez ve bilgi internete gönderilmez.
- 4 veya daha az mantıksal işlemci ya da 8 GB altında RAM: Fast / CRF 25.
- Masaüstünde en az 10 fiziksel çekirdek, 20 mantıksal işlemci ve 16 GB RAM: Slow / CRF 25.
- Dizüstünde Slow eşiği en az 12 fiziksel çekirdektir; diğer eşikler aynıdır.
- Diğer sistemler: Medium / CRF 25. Eksik algılamada temkinli Medium ve en fazla 4 çalışan kullanılır.
Bu kurallar başlangıç önerisidir; işlemci nesli, farklı çekirdek türleri, soğutma ve arka plan yükünü ölçen bir benchmark değildir.
Donanımın güçlü olması kalite tercihinizi değiştirmez: otomatik CRF 25 sabit kalır; profil hızı ve kaynak kullanımı uyarlanır.
Elle profil veya CRF değiştirince otomatik seçim kapanır. Kutuyu yeniden işaretleyince donanım önerisi geri uygulanır.

İş parçacıkları sabit i7 ayarı değildir:
- x265 çalışan havuzu dizüstünde kullanılabilir mantıksal işlemcilerin yaklaşık yarısı, masaüstünde dörtte üçü; en fazla 32 çalışan.
- 8 GB altında en fazla 2, 12 GB altında en fazla 4 çalışan.
- Kare iş parçacıkları havuz boyutuna göre 1–3; FFmpeg / filtre iş parçacıkları da uyarlanır.
Bunlar kesin CPU kullanım yüzdesi veya sıcaklık sınırı değildir.
i7-9750H / 6 çekirdek / 12 mantıksal işlemci dizüstünde Medium, pools=6, frame-threads=2, threads=8 seçilir.
Daha yüksek kapasiteli bilgisayarda otomatik profil ve kaynak sayısı o bilgisayarda yeniden hesaplanır; eski cihazın sonucu kaydedilmez.
GPU adı gösterilir. Varsayılan CPU kalite korunur; doğrulanmış GPU hız seçeneğine kullanıcı geçer.
NVENC CQ, QSV global_quality, AMD CQP ve x265 CRF birbirleriyle eşdeğer olmadığından kalite tercihi kullanıcıya bırakılır.

Hız tahmini ölçülen ilerlemeye dayanır. Belirli dosya boyutu, hız veya kalite garantisi yoktur.
Zaten düşük bit hızlı HEVC kaynağı yeniden sıkıştırmak kaliteyi düşürebilir; orijinali saklayın.

## Güvenlik ve günlükler
Kaynak silinmez veya değiştirilmez. FFmpeg -n ile üzerine yazmayı reddeder.
Her işlem zaman damgası ve rastgele ek içeren ayrı bir isim alır.
Önce .partial.mkv yazılır; ffprobe ile HEVC / 10-bit ve süre kontrolü sonrası .mkv adına taşınır.
İptal veya hata durumunda yarım çıktı temizlenir; .log dosyası saklanır.
Elektrik kesintisi veya uygulamanın zorla kapatılması .partial.mkv bırakabilir; uygulama kapalıyken yalnız bu dosya elle silinebilir.
Disk alanı kodlama sırasında biterse işlem başarısız olur; kaynak korunur.
Log dosyasında komut, kaynak/çıktı yolları ve FFmpeg ayrıntıları vardır. Paylaşmadan önce kişisel yolları kontrol edin.
Çıktı klasörüne yazma izni gerekir. Çok uzun Windows yollarında daha kısa bir klasör seçin.
Eksik veya libx265 desteklemeyen araç, bozuk dosya ve uyumsuz akışlarda günlükte hata gösterilir.

## Kaynaktan çalıştırma
Python 3.13 (64-bit) ile test edildi:
    python -m pip install -r requirements.txt
    python -m tools.bundle_ffmpeg
    python run_studio.py

Test:
    python -m unittest discover -s tests -v
    python -m tools.smoke_ui

Windows taşınabilir paket:
    powershell -ExecutionPolicy Bypass -File tools/build.ps1

## Modüler yapı ve sonraki sürümler
video_rip_studio/settings.py: taşınabilir ayarlar, ses ve filtre seçenekleri
video_rip_studio/jobs.py: iş kuyruğu, iptal, JSON / HTML raporları
video_rip_studio/encoders.py: GPU yetenek sınaması ve NVIDIA NVENC / Intel QSV / AMD AMF seçenekleri
video_rip_studio/hardware.py: yerel donanım algılama ve otomatik profil / kaynak önerisi
video_rip_studio/profiles.py: bağımsız başlangıç profilleri
video_rip_studio/core.py: araç bulma, analiz, komut üretme, kodlama ve çıktı doğrulama
video_rip_studio/ui.py: Türkçe Qt arayüzü, arka plan çalışanı, ayarlar
tests/: gerçek FFmpeg entegrasyonu ve hata / iptal testleri
tools/: derleme ve arayüz doğrulama
v0.2+ için kuyruk, ses seçenekleri, kalite karşılaştırması ve ek encoder arka uçları bu modüller üzerinden genişletilebilir.
İşler kuyrukta sırayla işlenir. Sürükle-bırak, HDR koruma ve otomatik görsel kalite ölçümü bu sürümde yoktur.

## Kaynaklar
https://ffmpeg.org/ffmpeg.html
https://ffmpeg.org/ffmpeg-codecs.html
https://ffmpeg.org/download.html

Paketleme notu: VideoRipStudio.spec, PATH üzerindeki farklı bir ICU sürümünün Windows sistem ICU kütüphanesini gölgelemesini önler. Yeniden derlerken sağlanan spec dosyasını kullanın.


## Ses ve altyazı akışlarını ayrı seçme

Video analizinden sonra **Gelişmiş → Ses ve filtreler** sekmesindeki listeler kaynak dosyanın
ffprobe akış indekslerini, dil ve kodek bilgilerini gösterir. İşaretli ses ve altyazı
akışları çıktıya alınır. **Tüm sesler** kipinde ses akışları tek tek seçilebilir;
**Yalnız ilk ses** ve **Sessiz çıktı** kipleri eski davranışlarını korur.

Seçili akış indeksleri bir kaynağa özgüdür; ayar dosyası başka bir videoda
yüklendiğinde indeksler kaynakta bulunmuyorsa kodlama güvenli biçimde hata verir.
Toplu dosya eklemede seçili kaynaktan farklı dosyaların indeks seçimi otomatik
kopyalanmaz; ses/altyazı dahil etme genel ayarları geçerli olur.
