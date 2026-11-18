# Video Rip Studio — kaynak temizliği

- Temel kaynak kodu ve mevcut testler korundu.
- Beş tarihsel Markdown belge içerikleri kaybolmadan `docs/PROJE_GECMISI.md` içinde birleştirildi.
- `tools/package.py` kaynak arşivini yeni belge düzenine uyarlar; kullanıcıya gerekli `KULLANIM.md`, lisans ve `THIRD_PARTY.md` dağıtıma eklenmeye devam eder.
- `.gitignore` içindeki `*.spec` kuralı kaldırıldı: `VideoRipStudio.spec` kaynak yönetiminde izlenebilmeli.
- `__pycache__` ve `.pyc` dosyaları dağıtım kaynağına alınmadı.
- `build-windows.ps1` ve `tools/build.ps1` tutuldu: ikincisi eski paketleme akışının uyumluluk giriş noktasıdır.
- Güvenlik ve imzalı güncelleme belgeleri korundu. Ed25519 güvenilir açık anahtarının gerçek yayın öncesinde tanımlanması gerekiyor.
- Kaynak kod ve test modülleri gereksiz diye silinmedi.
- GitHub dalına, mevcut kuruluma, kullanıcı videolarına ve imza anahtarlarına dokunulmadı.

**Sınırlar:** Python testleri ve kaynak paket kontrolü Windows kurulum EXE'sinin gerçek cihazda çalışmasıyla aynı doğrulama değildir.


## Logo güncellemesi (turuncu–lacivert)

- Şeffaf zeminli yeni logo `assets/app-icon.png` ve `assets/logo.png` olarak güncellendi.
- Windows için `assets/app.ico` çoklu çözünürlükte yeniden üretildi.
- 16, 24, 32, 48, 64, 96, 128, 192, 256, 512, 1024 px PNG boyutları eklendi.
- Mevcut uygulama, PyInstaller ve Inno Setup dosya yolları korundu.
- Logo üzerinde yalnızca görsel düzenleme yapıldı; kaynak kod mantığı değiştirilmedi.
