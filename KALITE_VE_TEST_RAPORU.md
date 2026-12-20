# Kariyer & Sınav Planlama Platformu — Kapsamlı Kalite, Güvenlik ve Test Raporu

## 1. Yürütülen Otomatik Test Paketi
Otomatik test paketi [tests/test_kapsamli_sistem.py](file:///home/marfusha/Career_Planning_Assistant/tests/test_kapsamli_sistem.py) içinde 13 test sınıfı ve **30 test metodu** olarak tanımlanmıştır:

```bash
./my_virt_env/bin/python -m unittest discover -s tests -v
```

### Test Kategorileri ve Doğrulanan Kapsam

| # | Test Türü | Sınıf / Metot | Doğrulanan Davranış |
|---|---|---|---|
| 1 | **Fonksiyonel** | `Test01Fonksiyonel` | 300 puan LGS → OBP önerisi; 39 ilçe / 255 OBP okulu; 4 deneme günü + saat/soru/okuma/okul ders programı; 12 sorulu zorluk sıralı konu paketi ve 30 deneme PDF'i |
| 2 | **Güvenlik** | `Test02GuvenlikVeSizmaDayaniklilik` | Oturumsuz sayfa/API reddi (`302`/`401`); rehber–öğrenci IDOR izolasyonu; `scrypt`/`pbkdf2` parola karma kontrolü |
| 3 | **Geçerlilik (Validation)** | `Test03GecerlilikVeValidation` | Geçersiz TC Kimlik No reddi; `_float_veya_none` ve LGS puan sınır kırpma (`100–500`) |
| 4 | **Kullanılabilirlik** | `Test04KullanabilirlikVeArayuz` | Tüm sayfa şablonlarında `viewport` ve `lang="tr"`, mobil dokunma kuralları |
| 5 | **Birlikte Çalışabilirlik** | `Test05BirlikteCalisabilirlik` | `%PDF-` / `pdfinfo` doğrulaması, `pdfunite` PDF birleştirme, `manifest.json` + Oracle DB |
| 6 | **Bütünlük (Integrity)** | `Test06ButunlukVeYerelVeriYapilari` | `ISTANBUL_OBP_LISELER` (255) ile `ISTANBUL_NITELIKLI_LISELER_100` (115) arasında 0 isim çakışması; benzersiz slug & soru hash'leri |
| 7 | **Taşınabilirlik** | `Test07TasinalabilirlikVeKalimlilik` | `.py` dosyalarında sabit `C:\` veya `/home/marfusha` yolu bulunmaması |
| 8 | **Kalımlılık (Persistence)** | `Test07TasinalabilirlikVeKalimlilik` | Oracle bağlantı havuzu üzerinden okuma ve `rollback()` izolasyonu |
| 9 | **Güvenirlik** | `Test08GuvenirlikVeEsneklik` | `None`, boş string, olmayan ilçe, 0 deneme ile çökmeme garantisi |
| 10 | **Esneklik** | `Test08GuvenirlikVeEsneklik` | `LGS`, `YKS` ve `ARA` kademeleri arasında ortak analiz ve program üretimi |
| 11 | **Performans** | `Test09PerformansStresYukVeVerimlilik` | Temel hesaplamalar `< 0.5 sn` SLA altında |
| 12 | **Stres** | `Test09PerformansStresYukVeVerimlilik` | `100` denemelik öğrenci profili analizi `< 0.3 sn` |
| 13 | **Arayüz (UI)** | `Test04KullanabilirlikVeArayuz` | Tüm CSS dosyalarında `{`/`}` parantez dengesi ve `@media` tablet/mobil kuralları |
| 14 | **Yerel Veri Yapıları** | `Test06ButunlukVeYerelVeriYapilari` | `KONU_KATALOGU`, OBP/Nitelikli lise sözlükleri ve puan sınır değişmezleri |
| 15 | **Bağımsız Yollar (Basis Path)** | `Test10BagimsizYollar` | `obp_lise_siralamasi_hesapla()` ve `ogrenci_profil_analizi_olustur()` tüm karar dalları (`VERI_YOK`, `TEK_DENEME`, `GUCLU_YUKSELIS`, `DALGALI`, `DURGUN`, `BELIRGIN_DUSUS`) |
| 16 | **Yük Testi** | `Test09PerformansStresYukVeVerimlilik` | `ThreadPoolExecutor(max_workers=8)` ile `20` eşzamanlı istek tamamı `200 OK` |
| 17 | **Kurtarma Testi** | `Test11KurtarmaTesti` | Veritabanı bağlantısı `None` olduğunda `500` vermeden güvenli dönüş |
| 18 | **Verimlilik** | `Test09PerformansStresYukVeVerimlilik` | `tracemalloc` tepe bellek ölçümü `< 15 MB` |
| 19 | **Memnuniyet / Kabul** | `Test13BigBangBirlestirmeVeMemnuniyet` | Uçtan uca tüm kullanıcı senaryolarının doğrulanması |
| 20 | **Zafiyet Taraması (Statik)** | `Test12ZafiyetTaramasiVeRiskBelirleme` | AST taramasında `eval()`, `exec()`, `shell=True` gibi kritik tehlikeli çağrı olmaması |
| 21 | **Risk Belirleme** | `Test12ZafiyetTaramasiVeRiskBelirleme` | Üretim sertleştirme risklerinin tespiti (aşağıdaki Risk Matrisi) |
| 22 | **Penetrasyon Dayanıklılık** | `Test02GuvenlikVeSizmaDayaniklilik` | XSS `<script>` kaçışı, `../../` path traversal engellemesi, oturumsuz API ve IDOR reddi |
| 23 | **Big-Bang Birleştirme** | `Test13BigBangBirlestirmeVeMemnuniyet` | Tüm blueprint'ler ve `17` ana rota tek seferde `200 OK` ile birleştirilmiş test |
| 24 | **Alfa & Beta Testleri** | Bölüm 4 (Aşağıda) | Otomatik Alfa duman kabulü + saha Beta test kontrol listesi |

---

## 2. Test Sırasında Tespit Edilen ve Giderilen Hatalar
1. **Eşzamanlı Yük Altında Oracle Bağlantı Reddi (`ORA-12516`):** İlk `20` eşzamanlı istek testinde [database.py](file:///home/marfusha/Career_Planning_Assistant/database.py) her sorguda yeni `oracledb.connect` açtığı için son 5 istek reddedilmişti. [database.py](file:///home/marfusha/Career_Planning_Assistant/database.py) `oracledb.create_pool(..., min=1, max=12)` havuzuna geçirilerek yük testi `20/20` (`200 OK`) seviyesine getirildi.
2. **`soru_motoru.py` Boş Özet Listesinde `ZeroDivisionError`:** Katalog dışı konuda `secilen_paket=None` iken `_sozel_yorum_havuzu` içinde `ozetler` boş kaldığında `idx % len(ozetler)` sıfıra bölme hatası veriyordu; [soru_motoru.py](file:///home/marfusha/Career_Planning_Assistant/soru_motoru.py#L1089-L1094) içine `if not ozetler: ozetler = list(tum_bilgiler)` koruması eklendi.

---

## 3. Zafiyet Taraması & Risk Belirleme Matrisi

| Risk ID | Bulgulanan Alan | Seviye | Durum / Açıklama | Önerilen İyileştirme |
|---|---|---|---|---|
| **R-01** | [app.py](file:///home/marfusha/Career_Planning_Assistant/app.py#L156-L159) | **Yüksek** | `app.run(debug=True)` aktif; internete açılırsa Werkzeug hata ayıklayıcısı risk oluşturur. | Üretim ortamında `FLASK_DEBUG=0` ve `gunicorn` / `waitress` WSGI sunucusu kullanılmalı. |
| **R-02** | [app.py](file:///home/marfusha/Career_Planning_Assistant/app.py#L27) | **Orta** | `FLASK_SECRET_KEY` ortam değişkeni verilmezse sabit fallback anahtar kullanılıyor. | Üretimde güçlü rastgele `FLASK_SECRET_KEY` zorunlu tutulmalı; `SESSION_COOKIE_HTTPONLY=True` ve `SESSION_COOKIE_SAMESITE='Lax'` ayarlanmalı. |
| **R-03** | [database.py](file:///home/marfusha/Career_Planning_Assistant/database.py#L13-L20) | **Orta** | `ORACLE_USER/PASSWORD/DSN` için ortam değişkeni desteği eklendi ancak yerel geliştirme kolaylığı için varsayılan değerler kodda duruyor. | Canlı sunucuda mutlaka ortam değişkenleriyle geçersiz kılınmalı ve repodan gizli değerler çıkarılmalı. |
| **R-04** | [routes.py](file:///home/marfusha/Career_Planning_Assistant/routes.py) | **Orta** | HTML POST formlarında merkezi CSRF token doğrulaması (Flask-WTF `CSRFProtect`) bulunmuyor. | Formlara `csrf_token` ve API'lere `SameSite=Lax` / başlık doğrulaması eklenmeli. |
| **R-05** | [konu_icerik.py](file:///home/marfusha/Career_Planning_Assistant/konu_icerik.py#L378-L470) | **Düşük** | `_yayinevi_meta_oku` / `yayinevi_pdf_kaydet` / `pdf_dosyalarini_harmanla_birlestir` fonksiyonları dosya içinde mükerrer tanımlı (son tanım öncekini eziyor). | Tek ortak yardımcı bloğa indirilip temizlenmeli. |

---

## 4. Alfa ve Beta Test Protokolü

### A. Alfa Testi (Geliştirici / İç Doğrulama — Tamamlandı)
- `unittest` otomatik paketindeki 30 senaryonun `30/30` geçmesi.
- Tüm modüllerde `LGS (300 puan → OBP)`, `YKS` ve `ARA` uçtan uca akışlarının `200 OK` vermesi.
- `39` ilçe × `255` OBP lisesinin sıfır çakışmayla sıralanması.
- Masaüstü, tablet (`<= 1024px`) ve telefon (`<= 768px`) görünümlerinde yatay kaydırma olmaması.

### B. Beta Testi (Gerçek Rehber Öğretmen & Öğrenci Saha Kriterleri)
1. **Rehber Öğretmen Oturumu:** En az 3 rehber (`LGS`, `YKS`, `ARA`) farklı öğrencilere arka arkaya en az `4` deneme sonucu girer; Öğrenci Profili ekranındaki `Yükseliş / Düşüş / Boşa Kürek Çekiyor` teşhisini gerçek sınıf gözlemiyle karşılaştırır.
2. **Mobil Saha Kontrolü:** Android Chrome ve iOS Safari üzerinden `Ana Ekrana Ekle` ile PWA kurulumu yapılır; Rehber Öğrenci Paneli kartları ve OBP Arkalı-Önlü Lise Kartları yatay kaydırma olmadan kullanılır.
3. **PDF Baskı / Paylaşım:** Üretilen harmanlanmış konu testi PDF'i (`Test 1 + Test 4`) ve `10`'ar adet hazır deneme PDF'i indirilip öğrenciye verilir; okunabilirlik ve cevap anahtarı doğruluğu onaylanır.
4. **Kabul Eşiği:** Beta kullanıcılarından kritik hata (`0` adet `500`/veri kaybı) ve arayüz kullanılabilirlik memnuniyeti (`>= %85`) hedeflenir.
