# Video Rip Studio — güvenli güncelleme sözleşmesi

## Durum

Eski 0.3.1 kaynağında güvenilir Ed25519 açık anahtarı ve imzalı yayın manifesti **yoktur**. Bu teslim güvenilmeyen anahtar uydurmaz. Güvenilir gerçek açık anahtar, bağımsız güvenilir kaynaktan doğrulanıp `video_rip_studio/updater.py` içindeki `TRUSTED_ED25519_PUBLIC_KEY_HEX` alanına yerleştirilene kadar uygulama içi güncelleme güvenli biçimde reddedilir. Bu adım tamamlanmadan üretime alınmamalıdır.

## Manifest ve imza

Merkezi GitHub yayınında, aynı etiket altında `release-manifest.json`, `release-manifest.json.sig` ve imzalı manifestin `name` alanındaki Setup EXE bulunmalıdır. İmza dosyası, **ham JSON dosyası baytlarının** Ed25519 imzasının Base64 gösterimidir. Manifestte `app_id`, `version`, `tag`, `name`, `size`, `sha256` alanları bulunur. `app_id=VideoRipStudio`; `tag=VideoRipStudio-v<version>`. `size` bayt sayısıdır; `sha256` hex gösterimidir. EXE adı asla sürümden türetilmez.

Bu depoda önceki manifest ismine ilişkin bir uygulama bulunmadığından `release-manifest.json` sözleşmesi başlangıç noktasıdır; merkezi yayın sistemi farklı ad kullanıyorsa **gerçek imzalı yayın sözleşmesine göre uyarlanmalıdır**. Mevcut yayınların uyumlu olduğu doğrulanmadan değiştirilmemelidir.

Güvenilir açık anahtarın elde edilmesi yayın deposundan veya GitHub API'den otomatik yapılmaz. İmza özel anahtarı hiçbir zaman kaynak kodunda, Github'da veya derleme eserlerinde tutulmaz.

## Güvenlik kontrolleri

Manifest imzası doğrulanmadan hiçbir EXE indirilmez. Kimlik ve sürüm etiketi karşılaştırılır. Tekil güvenli `.exe` adı gerekir; klasör yolu ve URL reddedilir. İndirme `.part` dosyasına yapılır, dosya boyutu ve SHA-256 denetlenir, başarılıysa gerçek adına geçirilir. Arayüz indirme ve kurulum başlatma için ayrı kullanıcı onayı alır. Kurulum komut satırı `shell=False` ile çalışır.

## Doğrulama

`python -m unittest discover -s tests -v`: aynı sürüm ve iki farklı EXE adı, geçersiz imza, yanlış özet, klasör yolu, çift eşleşme ve yanlış uygulama kimliği senaryolarını kapsar. Windows kurulum ve geriye dönüş testleri ayrıca gereklidir.

## Yayın ön doğrulaması

Paketleme aşamasında üretilen Setup dosyası mevcut derleme CI'nin düz `dist` çıktısından
**farklı bir eserdir**. Yalnızca doğrulanmış bu kurulum dosyası yayınlanır.
`release_tools/Publish-VerifiedInstaller.ps1`, `-InstallerPath`, `-ManifestPath` ve
`-SignaturePath` parametreleriyle çağrılır; `-BuildRunId`, `-SourceCommit`,
`-InstallerSha256`, `-Version` de zorunludur. Betik CI çalışmasının başarılı
`main` commit'ini doğrular, ardından yerel Setup ve imzalı manifesti doğrular.
`-Publish` verilmezse yalnız dry-run yapar. İmza özel anahtarı bu depoya
konulmaz; manifest harici güvenilir yayın sistemi tarafından imzalanır.
