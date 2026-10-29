# Video Rip Studio — merkezi yayınlama hazırlığı

Bu özel depo yalnızca kaynakları ve elle başlatılabilen derleme iş akışını barındırır.

## Depolar

- Özel kaynak: https://github.com/mburakharput/Video-Rip-Studio
- Herkese açık kurulumlar: https://github.com/mburakharput/uygulama-guncellemeleri/releases
- Geçiş sırasında korunan eski yayın: https://github.com/mburakharput/Video-Rip-Studio/releases/tag/v0.3.1 (eski bağlantılar başka depoya yönlenmiş olabilir)

## Actions limitini tüketmeden önce

`.github/workflows/windows-release.yml` yalnızca **workflow_dispatch** ile çalışır. Push veya commit, derleme başlatmaz.

Derleme, depodaki `VideoRipStudio_v0.3.1_Merkezi_Guncelleme_Kaynak.zip` arşivini açar; `tools/build.ps1` üzerinden test ve PyInstaller işlemlerini, ardından Inno Setup kurulumunu çalıştırır. Çıktı önce özel Actions artifact'ında tutulur. Gerçek Windows çalıştırma ve yükseltme testleri ayrıca yapılmalıdır.

**İlk deneme:** Actions → Video Rip Studio - Windows build (manual) → Run workflow → `publish=false`.

## Ortak depoya yayınlama yetkisi

Kaynak deponun Settings → Secrets and variables → Actions bölümünde `PUBLIC_RELEASE_TOKEN` adıyla, **yalnızca** `mburakharput/uygulama-guncellemeleri` deposuna `Contents: Read and write` izni veren fine-grained GitHub token'ı kaydedilmeli. Token sohbete veya kaynaklara yazılmamalı. RunDows özel deposundaki secret, bu ayrı depoda otomatik olarak mevcut değildir.

## Yeni sürüm için

Ortak depoda `VideoRipStudio-v0.3.1` yayını zaten var. Tekrar yüklenmez. Yeni kaynaklarda `video_rip_studio` sürüm sabitleri, Inno Setup `#define AppVersion`, self-test / `tools/package.py` sürüm kontrolleri birlikte **0.3.2** veya daha sonraki bir sürüme yükseltilmeli. Ardından kaynak ZIP'i yeniden üretilip depodaki güncel arşiv adı veya iş akışı içindeki kaynak arşiv yolu birlikte değiştirilmelidir.

İlk test derlemesi başarılı ve EXE doğrulandıktan sonra yeni sürümde `publish=true` seçilebilir. Bu yalnız kurulum EXE'si ve SHA256SUMS.txt dosyasını ortak depoya yayımlar; kaynak arşivini yayımlamaz.

## Doğrulama notu

İş akışı depoya eklendi ancak GitHub Actions sınırı nedeniyle **çalıştırılmadı**. Windows PyInstaller/Inno Setup uyumu, paket içindeki FFmpeg araçlarının hazırlanması ve gerçek kurulum henüz doğrulanmadı.
