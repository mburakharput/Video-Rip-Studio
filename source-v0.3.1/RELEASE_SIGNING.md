# Video Rip Studio — güvenli yayın kontrol listesi

Bu belge yalnızca özel kaynak deposundaki hazırlık içindir. **Buradan otomatik olarak Release yayımlanmaz.**

1. Güncel `feature/source-tree-and-ci` Windows Actions testlerinin başarılı olduğunu doğrula.
2. `VideoRipStudio-v0.3.1-Setup-candidate` derleme çıktısını indir ve Inno Setup'ın yükleme/kaldırma davranışını gerçek Windows ortamında denetle.
3. Video Rip Studio için **ayrı** bir Ed25519 anahtar çifti üret. Özel anahtarı GitHub'a, Actions loglarına veya Release içine koyma.
4. Kaynak kökünden `python -m tools.create_release_key --key-file "KULLANICININ_OZEL_ANAHTAR_YOLU"` ile anahtar üretilebilir. Komut yalnızca paylaşılabilir açık anahtarı basar.
5. Paket adı `VideoRipStudio-Setup-0.3.1.exe` olmalıdır. `python -m tools.sign_release --installer "EXE_TAM_YOLU" --key-file "ANAHTAR_TAM_YOLU" --public-key "64_KARAKTER_ACIK_ANAHTAR"` komutuyla yerel olarak imzala.
6. Üretilen `VideoRipStudio-0.3.1-manifest.json` ve `.sig` dosyalarını EXE'nin SHA-256 özetiyle birlikte kontrol et. Özel anahtarı yükleme.
7. Kaynakları özel depoda bırak. Yalnızca gözden geçirilmiş Windows kurulumu, imza, manifest, üçüncü taraf lisans bildirimleri ve gerekli sürüm notları dağıtılmalıdır.
8. Uygulama halen yeni sürümün sayfasını açan **salt okunur** güncelleme kontrolünü kullanır; otomatik indirme/kurulum ve zorunlu yükseltme **yoktur**.

Güvenlik: İmza doğrulaması kodunun varlığı, uygulamada kurulum öncesi imza denetiminin aktif olduğu anlamına gelmez. Açık anahtar uygulamaya güvenilir biçimde gömülüp kurulum süreci uçtan uca sınanmadan otomatik güncelleme etkinleştirilmemelidir.
