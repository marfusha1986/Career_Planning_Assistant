"""
LGS Öğrenci Portalı için 'Bil ve Fethet' Stratejik Harita Oyunu:
- En az 350+ benzersiz (tekrarsız) soru havuzu içerir.
- 3 ana beceri kategorisi: Dikkat Pekiştirme, Sınava Odaklanma, Mantık Yürütme.
- 12 ülkeli interaktif haritada soru bilerek komşu ülkeleri fethetme mekaniği.
"""

from __future__ import annotations

import random

from fetih_dunya_harita import FETIH_PASIF_ULKELER, FETIH_ULKELERI

_RNG = random.SystemRandom()
FETIH_DUNYA_DEKOR = FETIH_PASIF_ULKELER


def _dikkat_pekistirme_sorulari_uret() -> list[dict]:
    """En az 130 adet benzersiz LGS Dikkat Pekiştirme sorusu üretir."""
    sorular: list[dict] = []

    # 1) Şifre / Sembol Eşleştirme Dikkati (35 soru)
    alfabe_ciftleri = [
        ("K", "7"), ("M", "3"), ("A", "9"), ("R", "4"), ("T", "8"), ("S", "2"),
        ("B", "5"), ("E", "6"), ("L", "1"), ("N", "0"),
    ]
    kelimeler = [
        "KARTAL", "MART", "ATLAS", "LİMAN", "SANAT", "ELMAS", "BİLİM", "TARİH",
        "MERAK", "KALEM", "DENİZ", "ANKAR", "SEMER", "TAVAN", "KEMAN", "MİRAS",
        "SABIR", "TEKNE", "LİSTE", "KURAL", "BERAT", "SERİN", "MASAL", "TERİM",
        "BELGE", "SİSTEM", "MANTIK", "KİLİT", "TREN", "LİDER", "SATIR", "KARAR",
        "MEKAN", "BASİT", "NESİL",
    ]
    rakam_map = {
        "K": "7", "M": "3", "A": "9", "R": "4", "T": "8",
        "S": "2", "B": "5", "E": "6", "L": "1", "N": "0",
        "İ": "3", "I": "3", "D": "4", "Z": "7", "U": "6",
        "Ü": "6", "O": "0", "G": "9", "H": "2", "P": "5",
    }
    for i, kel in enumerate(kelimeler):
        kod = "".join(rakam_map.get(ch, "9") for ch in kel)
        yanlis1 = kod[:-1] + str((int(kod[-1]) + 3) % 10)
        yanlis2 = kod[1:] + kod[0] if len(kod) > 1 else "10"
        ort = len(kod) // 2
        yanlis3 = kod[:ort] + str((int(kod[ort]) + 5) % 10) + kod[ort + 1:]
        ipucu = ", ".join(f"{ch}={rakam_map.get(ch, '9')}" for ch in dict.fromkeys(kel))
        sorular.append(
            {
                "kategori": "Dikkat Pekiştirme",
                "zorluk": "Kolay" if i < 15 else "Orta",
                "soru": f"Dikkat şifresi ({ipucu}) kuralına göre '{kel}' kelimesinin hatasız sayısal kodu aşağıdakilerden hangisidir?",
                "secenekler": [kod, yanlis1, yanlis2, yanlis3],
                "dogru_index": 0,
                "aciklama": f"Her harfi tek tek yerine yazarsak '{kel}' -> {kod} olur. Tek basamak veya sıra kaymasına dikkat!",
            }
        )

    # 2) Birim Çevirme & Ölçek Tuzağı (35 soru)
    for i in range(35):
        mod = i % 3
        if mod == 0:
            metre = 2 + (i % 7)
            ek_cm = 25 + (i % 4) * 15
            toplam_cm = metre * 100 + ek_cm
            soru = f"Bir masanın boyu {metre} metre ve {ek_cm} santimetredir. Masanın toplam uzunluğu santimetre (cm) cinsinden kaçtır? (Senaryo {i + 1})"
            dogru = f"{toplam_cm} cm"
            sec = [dogru, f"{metre * 10 + ek_cm} cm", f"{toplam_cm + 100} cm", f"{metre * 1000 + ek_cm} cm"]
            acik = f"1 metre = 100 cm olduğundan {metre} m = {metre * 100} cm; +{ek_cm} cm eklenince {toplam_cm} cm olur."
        elif mod == 1:
            saat = 1 + (i % 3)
            dk = 15 + (i % 4) * 10
            toplam_dk = saat * 60 + dk
            soru = f"Bir LGS deneme oturumu {saat} saat {dk} dakika sürmektedir. Bu süre toplam kaç dakikadır? (Dikkat Testi #{i + 1})"
            dogru = f"{toplam_dk} dk"
            sec = [dogru, f"{saat * 100 + dk} dk", f"{toplam_dk + 40} dk", f"{saat * 50 + dk} dk"]
            acik = f"Saatlik süre 100 değil 60 dakikadır! {saat}×60 + {dk} = {toplam_dk} dakika."
        else:
            kg = 3 + (i % 6)
            gr = 50 + (i % 5) * 20
            top_g = kg * 1000 + gr
            soru = f"Bir deney kütlesi {kg} kg ve {gr} gramdır. Toplam kütle kaç gramdır? (Birim Kontrol #{i + 1})"
            dogru = f"{top_g} g"
            sec = [dogru, f"{kg * 100 + gr} g", f"{kg * 10 + gr} g", f"{top_g + 900} g"]
            acik = f"1 kg = 1000 gramdır. {kg}×1000 + {gr} = {top_g} g (0 sayısına dikkat!)."
        sorular.append(
            {
                "kategori": "Dikkat Pekiştirme",
                "zorluk": "Kolay" if i < 12 else "Orta",
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "aciklama": acik,
            }
        )

    # 3) Satır / Karakter Sayma ve Ters Yazım Dikkati (35 soru)
    diziler = [
        ("6-9-6-6-9-6-9-9-6-6", "6"), ("A-V-A-A-V-V-A-V-A-A", "A"), ("3-8-3-3-8-3-8-3-8-8", "3"),
        ("M-W-M-M-W-M-W-W-M-M", "M"), ("1-7-1-7-7-1-1-7-1-1", "1"), ("P-R-P-P-R-P-R-R-P-P", "P"),
        ("0-O-0-0-O-0-O-0-O-0", "0"),
    ]
    for i in range(35):
        ham, hedef = diziler[i % len(diziler)]
        ek = f"-{hedef}" if i % 2 == 0 else f"-{ham[-1]}"
        dizi = ham + (ek * ((i % 3) + 1))
        parcalar = dizi.split("-")
        sayim = sum(1 for p in parcalar if p == hedef)
        sorular.append(
            {
                "kategori": "Dikkat Pekiştirme",
                "zorluk": "Orta",
                "soru": f"Görsel tarama (#{i + 1}): '{dizi}' dizisinde '{hedef}' karakteri toplam kaç kez geçmektedir?",
                "secenekler": [f"{sayim}", f"{sayim + 1}", f"{max(1, sayim - 1)}", f"{sayim + 2}"],
                "dogru_index": 0,
                "aciklama": f"Satırı soldan sağa gruplayarak saydığımızda tam {sayim} adet '{hedef}' bulunur.",
            }
        )

    # 4) Kök & Olumsuzluk Dikkati (25 soru)
    kok_ornekleri = [
        ("değinilmemiştir", "Metinde hiç sözü edilmeyen yargıyı", "Metinde ana fikir olan yargıyı"),
        ("çıkarılamaz", "Parçadaki bilgilere ters düşen veya yer almayan yargıyı", "Parçanın doğrudan özetini"),
        ("yanlıştır", "Kurala veya veriye uymayan seçeneği", "Tüm verilerle uyuşan seçeneği"),
        ("kesinlikle doğrudur", "Her durumda istisnasız sağlanan ifadeyi", "Bazen doğru olabilen tahmini ifadeyi"),
        ("en fazla", "Üst sınırı veren en büyük değeri", "İlk bulunan herhangi bir değeri"),
    ]
    for i in range(25):
        kok, dogru_tan, tuzak_tan = kok_ornekleri[i % len(kok_ornekleri)]
        ders = ["Türkçe", "Matematik", "Fen Bilimleri", "İnkılap Tarihi", "İngilizce"][i % 5]
        sorular.append(
            {
                "kategori": "Dikkat Pekiştirme",
                "zorluk": "Kolay" if i < 10 else "Orta",
                "soru": f"LGS {ders} testinde soru kökünde '{kok}' ifadesi altı çizili verilmişse (Örnek {i + 1}), senden tam olarak ne istenmektedir?",
                "secenekler": [
                    dogru_tan,
                    tuzak_tan,
                    "İlk gördüğün olumlu şıkkı hemen işaretlemen",
                    "Sadece sayısal değerleri toplaman",
                ],
                "dogru_index": 0,
                "aciklama": f"Soru kökündeki '{kok}' uyarısını daire içine almak ters şık işaretleme hatasını önler: {dogru_tan}.",
            }
        )

    return sorular


def _sinava_odaklanma_sorulari_uret() -> list[dict]:
    """En az 125 adet benzersiz LGS Sınava Odaklanma ve Strateji sorusu üretir."""
    sorular: list[dict] = []

    # 1) Turlama & Süre Yönetimi Kararları (45 soru)
    for i in range(45):
        kalan_dk = 12 + (i % 8) * 2
        kalan_soru = 6 + (i % 5) * 2
        takilan_sn = 65 + (i % 4) * 15
        mod = i % 3
        if mod == 0:
            soru = f"LGS Sayısal oturumunda {kalan_dk} dakikan ve önünde {kalan_soru} soru varken tek bir soruda {takilan_sn} saniyedir çözüm yolu bulamadın. Odak ve zaman stratejine göre en doğru hamle nedir?"
            dogru = "Soruya '?' koyup geçmek; arkadaki çözebileceğin soruları topladıktan sonra dönmek"
            sec = [
                dogru,
                "Çözene kadar 4 dakika daha aynı soruda inatlaşmak",
                "Panikleyip tüm cevapları rastgele işaretlemek",
                "Sadece cevabı tahmin edip şık sallamak",
            ]
            acik = f"60 saniyeyi geçen inatlaşma arkadaki kolay {kalan_soru - 1} soruyu çalar! '?' koyup turlama tekniği neti korur."
        elif mod == 1:
            soru = f"Sınavın {i + 5}. dakikasında kalbinin hızlandığını ve satırları iki kez okumaya başladığını fark ettin. Odağı toplamak için en hızlı teknik nedir?"
            dogru = "15 saniye 4-4-4 nefes alıp kalemi bırakmak, ardından en kolay gördüğün soruya geçmek"
            sec = [
                dogru,
                "Sürekli kronometreye bakarak kalan saniyeleri saymak",
                "Önceki çözdüğün 5 soruyu baştan silip yeniden çözmek",
                "Yan sıradaki öğrencinin kaçıncı sayfada olduğuna bakmak",
            ]
            acik = "4 sn nefes al - 4 sn tut - 4 sn ver döngüsü dikkati yeniden metne sabitler ve paniği düşürür."
        else:
            soru_no = 10 * ((i % 4) + 1)
            soru = f"Optik formda kaydırma hatasını önlemek ve odak dağınıklığını sıfırlamak için her {soru_no}. soruda bir ne yapılmalıdır? (Odak Kuralı #{i + 1})"
            dogru = f"Kitapçık {soru_no}. soru ile optikteki {soru_no}. satırın eşleştiğini 2 saniyede doğrulamak"
            sec = [
                dogru,
                "Bütün optiği sınav bitimine son 1 dakika kala kodlamak",
                "Hiç kontrol etmeden sonuna kadar gidip kitapçığı kapatmak",
                "Her sorudan sonra tüm optiği baştan kontrol etmek",
            ]
            acik = "10 soruda bir yapılan 2 saniyelik optik çapası hem kaydırmayı önler hem zaman kaybettirmez."
        sorular.append(
            {
                "kategori": "Sınava Odaklanma",
                "zorluk": "Kolay" if i < 15 else "Orta",
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "aciklama": acik,
            }
        )

    # 2) 3 Yanlış 1 Doğruyu Götürür Odaklı Risk Kararı (40 soru)
    for i in range(40):
        d = 50 + (i % 9) * 3
        bos_y = 3 + (i % 4) * 3
        normal_y = 6 + (i % 4)
        net_once = round(d - ((normal_y + bos_y) / 3.0), 2)
        net_sonra = round(d - (normal_y / 3.0), 2)
        fark = round(net_sonra - net_once, 2)
        soru = f"Denemede {d} doğrun var; {normal_y} normal yanlışa ek olarak hiç emin olmadan salladığın {bos_y} soru da yanlış çıktı. Bu {bos_y} soruyu boş bıraksaydın netin kaç net DAHA YÜKSEK olurdu?"
        dogru = f"+{fark:g} net daha yüksek ({net_sonra:g} net)"
        sec = [
            dogru,
            "Hiç değişmezdi",
            f"+{bos_y} net daha yüksek",
            f"+{round(fark / 2, 2):g} net daha yüksek",
        ]
        sorular.append(
            {
                "kategori": "Sınava Odaklanma",
                "zorluk": "Orta",
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "aciklama": f"LGS'de her 3 yanlış 1 doğruyu siler: {bos_y} gereksiz tahmin doğrudan {fark:g} netini eritir!",
            }
        )

    # 3) Oturum Arası Psikolojik Kontrol & Çeldirici Yönetimi (40 soru)
    senaryolar = [
        ("Sözel oturumdan çıktığında arkadaşların tartışmalı bir Türkçe sorusunu konuşuyor", "Tartışmaya girmeden su içip Sayısal oturum için zihnini sıfırlamak", "Sözel soruları tek tek karşılaştırıp Sayısala morali bozuk girmek"),
        ("Matematik testinde ilk soru çok uzun ve yeni nesil görünüyor", "İlk 2 soruda zorlanırsan 3. veya 4. kısa soruyu çözüp ısınarak başlamak", "İlk soruyu çözmeden asla diğer sayfaya geçmemek"),
        ("Paragraf sorusunda 2 şık arasında kaldın ve 50 saniye geçti", "Metindeki anahtar kelimeyi tekrar okuyup kanıt yoksa geçici işaret koymak", "İlk okuduğun uzun cümleyi tahminle işaretlemek"),
        ("Evdeki son denemede hedefin 3 net altında kaldın", "Yanlışların dikkatsizlik mi bilgi eksiği mi olduğunu ayırıp mikro tekrar yapmak", "Tamamen deneme çözmeyi bırakmak"),
        ("Deneme sırasında yan masadan gelen ses odağını dağıttı", "3 saniye derin nefes alıp kalem ucuyla okuduğun satırı takip etmek", "Ses çıkaran kişiye bakıp sınav süresini unutmak"),
    ]
    for i in range(40):
        durum, dogru_adim, yanlis_adim = senaryolar[i % len(senaryolar)]
        sorular.append(
            {
                "kategori": "Sınava Odaklanma",
                "zorluk": "Kolay" if i < 15 else "Orta",
                "soru": f"Odak Senaryosu (#{i + 1}): {durum}. Yüksek net ve sakin zihin için ne yapmalısın?",
                "secenekler": [
                    dogru_adim,
                    yanlis_adim,
                    "Kitapçığı kapatıp kalan süreyi beklemek",
                    "Bütün işaretlediklerini rastgele değiştirmek",
                ],
                "dogru_index": 0,
                "aciklama": f"Sınav psikolojisinde kontrol edemediğin uyaranları bırakıp '{dogru_adim.lower()}' netini korur.",
            }
        )

    return sorular


def _mantik_yurutme_sorulari_uret() -> list[dict]:
    """En az 130 adet benzersiz LGS Mantık Yürütme sorusu üretir."""
    sorular: list[dict] = []

    # 1) Sıralama & Konum Mantığı (35 soru)
    isim_gruplari = [
        ("Ali", "Buse", "Cem", "Duru"),
        ("Ege", "Funda", "Gökhan", "Hale"),
        ("İrem", "Kaan", "Lale", "Mert"),
        ("Nehir", "Ozan", "Pelin", "Rüzgar"),
        ("Selin", "Tarık", "Umut", "Zeynep"),
    ]
    for i in range(35):
        a, b, c, d = isim_gruplari[i % len(isim_gruplari)]
        mod = i % 3
        if mod == 0:
            # Sirasiyla: D -> A -> B -> C (1:D, 2:A, 3:B, 4:C)
            soru = f"Sıralama (#{i + 1}): {a}, {b}, {c} ve {d} tek sırada bilet almaktadır. {b}, {a}'nın hemen arkasındadır. {c} en son sıradadır. {d} ise en önde değildir diyemeyiz çünkü {a}'nın hemen önündedir. Buna göre baştan 3. sırada kim vardır?"
            soru = f"Sıralama (#{i + 1}): {a}, {b}, {c} ve {d} tek sıra halindedir. {d} en öndedir. {b}, {a}'nın hemen arkasında, {c}'nin ise hemen önündedir. Baştan 3. sırada kim vardır?"
            dogru = b
            sec = [b, a, c, d]
            acik = f"Kesin sıra: 1.{d}, 2.{a}, 3.{b}, 4.{c}. Baştan 3. kişi {b}'dir."
        elif mod == 1:
            # 1:C, 2:D, 3:A, 4:B
            soru = f"Yarış (#{i + 1}): {a}, {b}, {c} ve {d} koşmaktadır. {c}, {d}'den hemen önce bitirmiştir. {b} yarışı sonuncu bitirmiştir. {a} ise {d}'den hemen sonra gelmiştir. Yarışı 2. bitiren kimdir?"
            dogru = d
            sec = [d, c, a, b]
            acik = f"Bitiş sırası: 1.{c}, 2.{d}, 3.{a}, 4.{b}. Dolayısıyla 2. bitiren {d}'dir."
        else:
            # 4 katli apartman: 4:B, 3:A, 2:D, 1:C
            soru = f"Apartman (#{i + 1}): 4 katlı binada {a}, {b}, {c}, {d} farklı katlarda oturmaktadır. {c} en alt (1.) kattadır. {b}, {a}'nın bir üst katındadır. {d} ise {a}'nın bir alt katındadır. En üst (4.) katta kim oturur?"
            dogru = b
            sec = [b, a, d, c]
            acik = f"Kat yerleşimi: 1.{c}, 2.{d}, 3.{a}, 4.{b}. En üstte {b} oturur."
        sorular.append(
            {
                "kategori": "Mantık Yürütme",
                "zorluk": "Orta",
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "aciklama": acik,
            }
        )

    # 2) Gün / Takvim Döngüsü Mantığı (35 soru)
    gunler = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    for i in range(35):
        bas_idx = i % 7
        ek_gun = 10 + i * 2
        if i % 2 == 0:
            son_idx = (bas_idx + ek_gun) % 7
            yon = "sonra"
        else:
            son_idx = (bas_idx - ek_gun) % 7
            yon = "önce"
        dogru = gunler[son_idx]
        sec = [dogru, gunler[(son_idx + 1) % 7], gunler[(son_idx + 2) % 7], gunler[(son_idx - 1) % 7]]
        kalan = ek_gun % 7
        sorular.append(
            {
                "kategori": "Mantık Yürütme",
                "zorluk": "Orta",
                "soru": f"Takvim Mantığı (#{i + 1}): Bugün günlerden {gunler[bas_idx]} ise, {ek_gun} gün {yon} haftanın hangi günüdür?",
                "secenekler": sec,
                "dogru_index": 0,
                "aciklama": f"Hafta 7 günde bir tekrar eder. {ek_gun} ÷ 7 işleminden kalan {kalan}'dır. {gunler[bas_idx]} gününden {kalan} gün {yon} -> {dogru}.",
            }
        )

    # 3) Küme / Kesişim Mantığı (30 soru)
    for i in range(30):
        mat = 14 + (i % 6)
        fen = 12 + (i % 5)
        kesisim = 4 + (i % 4)
        hicbiri = 2 + (i % 3)
        sinif = mat + fen - kesisim + hicbiri
        soru = f"Sınıf Mantığı (#{i + 1}): Bir sınıfta yalnızca Matematik kursuna giden değil, toplam Matematik seçen {mat} kişi, Fen seçen {fen} kişi vardır. Her iki kursu seçen {kesisim} kişi ve ikisine de gitmeyen {hicbiri} kişi olduğuna göre sınıf mevcudu kaçtır?"
        dogru = f"{sinif}"
        sec = [dogru, f"{mat + fen + hicbiri}", f"{mat + fen - kesisim}", f"{sinif + kesisim}"]
        sorular.append(
            {
                "kategori": "Mantık Yürütme",
                "zorluk": "Zihin Zorlayan",
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "aciklama": f"Kesişim iki kez sayılmasın diye çıkarılır: ({mat} + {fen} - {kesisim}) + {hicbiri} = {sinif}.",
            }
        )

    # 4) Tasım / Doğruluk-Yalan & Terazi Mantığı (30 soru)
    kavramlar = [
        ("üçgen", "çokgen", "daire"),
        ("kedi", "memeli", "balık"),
        ("kare", "dikdörtgen", "üçgen"),
        ("papatya", "çiçek", "taş"),
        ("Ankara", "başkent", "köy"),
    ]
    for i in range(30):
        if i % 2 == 0:
            a, b, c = kavramlar[(i // 2) % len(kavramlar)]
            soru = f"Önerme Mantığı (#{i + 1}): 'Bütün {a}lar bir {b}dir. Hiçbir {b}, {c} değildir.' Bu iki bilgi doğruysa hangisi KESİNlikle çıkar?"
            dogru = f"Hiçbir {a}, {c} değildir."
            sec = [
                dogru,
                f"Bazı {c}'ler {a} olabilir.",
                f"Bütün {b}'ler birer {a}'dır.",
                f"Bazı {a}'lar {c}'dir.",
            ]
            acik = f"Eğer tüm {a} kümesi {b} içindeyse ve {b} ile {c} ayrıksa, {a} ile {c} asla kesişemez."
        else:
            x = 4 + (i % 6)
            y = x + 3
            soru = f"Terazi Dengesi (#{i + 1}): 2 adet Kare ({x} kg toplam değil, her biri {x} kg) 1 Üçgen ile eşitlenmiyor; 1 Yıldız = 1 Kare + {y} kg ve 1 Kare = {x} kg olduğuna göre 2 Yıldız kaç kg eder?"
            yildiz = x + y
            dogru = f"{2 * yildiz} kg"
            sec = [dogru, f"{yildiz} kg", f"{2 * x + y} kg", f"{2 * yildiz + 2} kg"]
            acik = f"1 Yıldız = {x} + {y} = {yildiz} kg -> 2 Yıldız = {2 * yildiz} kg."
        sorular.append(
            {
                "kategori": "Mantık Yürütme",
                "zorluk": "Orta" if i % 2 == 0 else "Zihin Zorlayan",
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "aciklama": acik,
            }
        )

    return sorular


def _fetih_havuzu_olustur() -> list[dict]:
    tum = (
        _dikkat_pekistirme_sorulari_uret()
        + _sinava_odaklanma_sorulari_uret()
        + _mantik_yurutme_sorulari_uret()
    )
    gorulen = set()
    benzersiz = []
    for idx, s in enumerate(tum, start=1):
        anahtar = " ".join(s["soru"].strip().lower().split())
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        kopya = dict(s)
        kopya["id"] = len(benzersiz) + 1
        benzersiz.append(kopya)
    return benzersiz


FETIH_SORU_HAVUZU: list[dict] = _fetih_havuzu_olustur()


def fetih_havuz_ozeti() -> dict:
    kat_say: dict[str, int] = {}
    for s in FETIH_SORU_HAVUZU:
        k = s["kategori"]
        kat_say[k] = kat_say.get(k, 0) + 1
    return {
        "toplam_soru": len(FETIH_SORU_HAVUZU),
        "toplam_ulke": len(FETIH_ULKELERI),
        "kategoriler": sorted(kat_say.keys()),
        "kategori_sayilari": kat_say,
    }


def rastgele_fetih_sorulari(adet: int = 30, kategori: str | None = None) -> list[dict]:
    """Fetih oyunu için seçenekleri karıştırılmış benzersiz rastgele sorular döner."""
    kat_temiz = (kategori or "").strip()
    if kat_temiz and kat_temiz.upper() != "TUMU":
        kaynak = [s for s in FETIH_SORU_HAVUZU if s["kategori"] == kat_temiz]
        if not kaynak:
            kaynak = list(FETIH_SORU_HAVUZU)
    else:
        kaynak = list(FETIH_SORU_HAVUZU)

    sinir = max(1, min(int(adet or 30), len(kaynak)))
    secilenler = _RNG.sample(kaynak, sinir)
    cikti = []
    for s in secilenler:
        sec_idx = list(range(len(s["secenekler"])))
        _RNG.shuffle(sec_idx)
        yeni_secenekler = [s["secenekler"][j] for j in sec_idx]
        yeni_dogru = sec_idx.index(s["dogru_index"])
        cikti.append(
            {
                "id": s["id"],
                "kategori": s["kategori"],
                "zorluk": s["zorluk"],
                "soru": s["soru"],
                "secenekler": yeni_secenekler,
                "dogru_index": yeni_dogru,
                "aciklama": s["aciklama"],
            }
        )
    return cikti
