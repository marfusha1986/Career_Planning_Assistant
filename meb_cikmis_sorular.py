"""
MEB Geçmiş Yıllar (2018–2025) Çıkmış Soru Tarzı, MEB Örnek Sorular ve
OGM Materyal Uyumlu Konu Soru Havuzu.

Her soru:
- Sinav türü (LGS / TYT / AYT), ders/konu anahtar kelimesi,
- MEB yıl/kaynak etiketi (ör. 'MEB LGS 2022 Çıkmış Tarzı'),
- Zorluk seviyesi (1: Kolay, 2: Orta, 3: Yeni Nesil, 4: Zor)
bilgisi taşır ve test_no (1..20) arasında tekrarsız biçimde dağıtılır.
"""

from __future__ import annotations

import hashlib
import unicodedata


def _norm_tr(metin: str) -> str:
    s = " ".join(str(metin or "").strip().lower().split())
    s = s.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _meb_siklar_kur(
    dogru_metin: str,
    yanlis_metinler: list[str],
    tur_temiz: str,
    seed_no: int,
) -> tuple[dict, str]:
    harfler = ["A", "B", "C", "D", "E"] if tur_temiz in ("TYT", "AYT") else ["A", "B", "C", "D"]
    hedef_harf = harfler[seed_no % len(harfler)]
    dogru_s = str(dogru_metin).strip()
    temiz_y = []
    for y in yanlis_metinler:
        ys = str(y).strip()
        if ys and ys != dogru_s and ys not in temiz_y:
            temiz_y.append(ys)
    idx = 1
    while len(temiz_y) < len(harfler) - 1:
        aday = f"Alternatif seçenek ({idx})"
        idx += 1
        if aday != dogru_s and aday not in temiz_y:
            temiz_y.append(aday)
    siklar = {}
    yi = 0
    for h in harfler:
        if h == hedef_harf:
            siklar[h] = dogru_s
        else:
            siklar[h] = temiz_y[yi]
            yi += 1
    return siklar, hedef_harf


def _meb_kayit(
    tur: str,
    anahtarlar: tuple[str, ...],
    yil: int,
    kaynak: str,
    zorluk: int,
    soru: str,
    dogru_metin: str,
    yanlislar: list[str],
    aciklama: str,
) -> dict:
    return {
        "tur": tur,
        "anahtarlar": anahtarlar,
        "yil": yil,
        "kaynak_etiket": f"{kaynak} ({yil})",
        "zorluk": zorluk,
        "soru": soru,
        "dogru_metin": dogru_metin,
        "yanlislar": yanlislar,
        "aciklama": aciklama,
    }


# MEB Geçmiş Yıl Çıkmış & MEB Örnek Soru Arşivi (LGS, TYT, AYT)
MEB_ARSIV_HAVUZU: list[dict] = [
    # --- LGS MATEMATİK ---
    _meb_kayit(
        "LGS", ("ebob", "ekok", "carpan", "kat"), 2019, "MEB LGS Çıkmış Tarzı", 2,
        "Uzunlukları 120 cm ve 150 cm olan iki demir çubuk, artmayacak ve en büyük eşit uzunlukta olacak biçimde parçalara ayrılacaktır. Buna göre toplam kaç parça elde edilir?",
        "9", ["6", "8", "12"],
        "Parça uzunluğu EBOB(120, 150) = 30 cm'dir. Parça sayısı = 120/30 + 150/30 = 4 + 5 = 9.",
    ),
    _meb_kayit(
        "LGS", ("ebob", "ekok", "carpan", "kat"), 2021, "MEB LGS Çıkmış Tarzı", 3,
        "Kenar uzunlukları tam sayı ve alanı 48 cm² olan bir dikdörtgenin kenar uzunlukları aralarında asaldır. Buna göre bu dikdörtgenin çevresi EN AZ kaç cm olabilir?",
        "38", ["28", "32", "52"],
        "48'in aralarında asal çarpan çiftleri (1, 48) ve (3, 16)'dır. En küçük çevre = 2 × (3 + 16) = 38 cm.",
    ),
    _meb_kayit(
        "LGS", ("ebob", "ekok", "carpan", "kat"), 2023, "MEB LGS Örnek Soru", 4,
        "İki farklı zilden birincisi 18 dakikada bir, ikincisi 24 dakikada bir çalmaktadır. İkisi birlikte ilk kez 08.30'da çaldığına göre saat 13.00'e kadar toplam kaç kez birlikte çalarlar?",
        "4", ["3", "5", "6"],
        "EKOK(18, 24) = 72 dk. 08.30'dan 13.00'e 270 dk vardır. 270 / 72 = 3 kez + başlangıç (08.30) = 4 kez.",
    ),
    _meb_kayit(
        "LGS", ("uslu", "bilimsel"), 2020, "MEB LGS Çıkmış Tarzı", 2,
        "Bir kenarı 4⁵ cm olan kare şeklindeki bir arsanın çevresi kaç cm'dir?",
        "2¹²", ["2¹⁰", "4⁶", "2⁹"],
        "4⁵ = (2²)⁵ = 2¹⁰. Çevre = 4 × 2¹⁰ = 2² × 2¹⁰ = 2¹² cm.",
    ),
    _meb_kayit(
        "LGS", ("uslu", "bilimsel"), 2022, "MEB LGS Çıkmış Tarzı", 3,
        "Bir fabrikanın günlük ürettiği 64⁴ adet ürün, her biri 16³ ürün alan kolilere paketlenmektedir. Bu işlem için kaç koli gerekir?",
        "2¹²", ["2⁸", "4⁵", "2¹⁶"],
        "64⁴ = (2⁶)⁴ = 2²⁴; 16³ = (2⁴)³ = 2¹². Koli sayısı = 2²⁴ / 2¹² = 2¹².",
    ),
    _meb_kayit(
        "LGS", ("karekok",), 2021, "MEB LGS Çıkmış Tarzı", 2,
        "Alanı 75 cm² olan bir karenin çevresi kaç cm'dir?",
        "20√3", ["15√3", "25√3", "10√3"],
        "Kenar = √75 = 5√3 cm. Çevre = 4 × 5√3 = 20√3 cm.",
    ),
    _meb_kayit(
        "LGS", ("karekok",), 2024, "MEB LGS Çıkmış Tarzı", 4,
        "√180 sayısının yaklaşık değerini tahmin eden bir öğrenci bu sayının hangi ardışık iki tam sayı arasında olduğunu bulur?",
        "13 ile 14", ["12 ile 13", "14 ile 15", "11 ile 12"],
        "13² = 169 ve 14² = 196 olduğundan √169 < √180 < √196 yani 13 < √180 < 14.",
    ),
    _meb_kayit(
        "LGS", ("olasilik",), 2022, "MEB LGS Çıkmış Tarzı", 3,
        "1'den 20'ye kadar numaralandırılmış özdeş kartlardan rastgele biri çekiliyor. Çekilen kartın üzerindeki sayının asal olma olasılığı kaçtır?",
        "2/5", ["7/20", "9/20", "1/2"],
        "1..20 arası asal sayılar: 2, 3, 5, 7, 11, 13, 17, 19 (8 adet). Olasılık = 8/20 = 2/5.",
    ),
    _meb_kayit(
        "LGS", ("cebirsel", "ozdeslik"), 2020, "MEB LGS Çıkmış Tarzı", 3,
        "Bir kenarı (2x + 3) cm olan kare şeklindeki kartondan, bir kenarı (x - 1) cm olan kare kesilip atılıyor. Kalan bölgenin alanını veren cebirsel ifade hangisidir?",
        "3x² + 14x + 8", ["3x² + 10x + 8", "3x² + 14x + 10", "x² + 14x + 8"],
        "(2x+3)² - (x-1)² = (4x²+12x+9) - (x²-2x+1) = 3x² + 14x + 8.",
    ),
    _meb_kayit(
        "LGS", ("egim", "dogrusal", "esitsizlik"), 2023, "MEB LGS Çıkmış Tarzı", 3,
        "Koordinat düzleminde A(0, 6) ve B(8, 0) noktalarından geçen doğrunun eğimi mutlak değerce kaçtır?",
        "3/4", ["4/3", "1/2", "2/3"],
        "Dikey değişim 6, yatay değişim 8 birimdir. |m| = 6/8 = 3/4.",
    ),
    _meb_kayit(
        "LGS", ("ucgen", "benzerlik", "geometrik"), 2024, "MEB LGS Örnek Soru", 4,
        "Dik üçgen şeklindeki bir merdivenin duvara yaslanan ucu yerden 12 m yükseklikte, alt ucu duvardan 5 m uzaklıktadır. Merdivenin uzunluğu kaç metredir?",
        "13", ["14", "15", "17"],
        "Pisagor bağıntısından 5² + 12² = 25 + 144 = 169 = 13²; merdiven 13 m.",
    ),

    # --- LGS TÜRKÇE ---
    _meb_kayit(
        "LGS", ("fiilimsi", "eylemsi"), 2019, "MEB LGS Çıkmış Tarzı", 2,
        "'Okul bahçesinde koşan çocuklar zil çalınca sınıfa yöneldi.' cümlesindeki fiilimsilerin türleri sırasıyla hangisidir?",
        "Sıfat-fiil — Zarf-fiil", ["İsim-fiil — Sıfat-fiil", "Zarf-fiil — Sıfat-fiil", "Sıfat-fiil — İsim-fiil"],
        "'koşan' (-an sıfat-fiil), 'çalınca' (-ınca zarf-fiil) görevindedir.",
    ),
    _meb_kayit(
        "LGS", ("cumle", "ogeleri", "ozne"), 2021, "MEB LGS Çıkmış Tarzı", 3,
        "'Bilimsel araştırmalar, sabırla çalışan insanlara yeni ufuklar açar.' cümlesinde altı çizili olmayan dolaylı tümleç (yer tamlayıcısı) görevindeki söz grubu hangisidir?",
        "sabırla çalışan insanlara", ["Bilimsel araştırmalar", "yeni ufuklar", "açar"],
        "'Kime açar?' sorusunun yanıtı 'sabırla çalışan insanlara' yer tamlayıcısıdır.",
    ),
    _meb_kayit(
        "LGS", ("paragraf", "anlam", "sozcuk"), 2022, "MEB LGS Çıkmış Tarzı", 3,
        "'Gerçek başarı, hatasız yürümek değil; düştüğün yerden ders çıkararak daha sağlam doğrulmaktır.' cümlesine anlamca en yakın yargı hangisidir?",
        "Başarıyı kalıcı kılan şey yanılgılardan öğrenerek yola devam edebilmektir.",
        ["Hiç hata yapmayan kişiler hedeflerine daima hızlı ulaşır.", "Başarısızlık yaşayan bireyler aynı alanda tekrar denememelidir.", "İyi bir planlama yapıldığında hiçbir zorlukla karşılaşılmaz."],
        "Cümlede hatalardan ders çıkararak güçlenmenin gerçek başarı olduğu vurgulanmıştır.",
    ),
    _meb_kayit(
        "LGS", ("yazim", "noktalama"), 2023, "MEB LGS Çıkmış Tarzı", 2,
        "Aşağıdaki cümlelerin hangisinde 'ki' bağlacının veya ekinin yazımında yanlışlık yapılmıştır?",
        "Evdeki hesap çarşıya uymayınca herkes şaşırdı, oysaki uyarmıştım; yarın ki toplantıda konuşuruz.",
        ["Dünkü sınavda tüm sorular anlaşılırdı.", "Sen ki zorluklardan hiç yılmazsın.", "Sınıftaki öğrenciler sunuma hazırdı."],
        "'yarınki' sözcüğündeki sıfat yapan '-ki' bitişik yazılmalıdır; ayrı yazılması yanlıştır.",
    ),

    # --- LGS FEN BİLİMLERİ ---
    _meb_kayit(
        "LGS", ("mevsim", "iklim"), 2020, "MEB LGS Çıkmış Tarzı", 2,
        "21 Haziran tarihinde öğle vakti Güneş ışınlarının Yengeç Dönencesi'ne dik açıyla gelmesi sonucu Kuzey Yarım Küre'de hangi mevsim başlar?",
        "Yaz", ["Kış", "İlkbahar", "Sonbahar"],
        "21 Haziran'da KYK'de yaz gündönümü yaşanır ve yaz mevsimi başlar.",
    ),
    _meb_kayit(
        "LGS", ("dna", "kalitim", "genotip", "mutasyon"), 2021, "MEB LGS Çıkmış Tarzı", 3,
        "Çuha çiçeğinin 15-20 °C sıcaklıkta kırmızı, 30-35 °C sıcaklıkta beyaz çiçek açması genetik bilimde hangi kavramla açıklanır?",
        "Modifikasyon", ["Mutasyon", "Doğal seçilim", "Adaptasyon"],
        "Çevre koşullarının etkisiyle gen işleyişinde oluşan kalıtsal olmayan değişim modifikasyondur.",
    ),
    _meb_kayit(
        "LGS", ("basinc", "kaldirma"), 2022, "MEB LGS Çıkmış Tarzı", 3,
        "Özdeş küplerden oluşturulan bir cisim yatay zemine konulduğunda taban alanı yarıya indirilip ağırlığı sabit tutulursa zemine etki eden katı basıncı nasıl değişir?",
        "2 katına çıkar.", ["Yarıya iner.", "Değişmez.", "4 katına çıkar."],
        "P = G / S formülünde G sabit, S yarıya inerse P iki katına çıkar.",
    ),
    _meb_kayit(
        "LGS", ("asit", "baz", "madde", "periyodik"), 2023, "MEB LGS Çıkmış Tarzı", 3,
        "Mavi turnusol kâğıdını kırmızıya çeviren ve sulu çözeltisine H⁺ iyonu veren bir madde hakkında hangisi kesinlikle doğrudur?",
        "pH değeri 7'den küçük asidik bir çözeltidir.",
        ["pH değeri 11 civarında baziktir.", "Kırmızı turnusolu maviye çevirir.", "Elektrik akımını kesinlikle iletmez."],
        "H⁺ iyonu veren ve mavi turnusolu kızartan maddeler asittir (pH < 7).",
    ),
    _meb_kayit(
        "LGS", ("basit makine", "makine"), 2024, "MEB LGS Örnek Soru", 3,
        "Kuvvet kolunun yük kolundan uzun olduğu bir kaldıraç düzeneği kullanıldığında aşağıdakilerden hangisi sağlanır?",
        "Kuvvetten kazanç, yoldan kayıp sağlanır.",
        ["Hem kuvvetten hem yoldan aynı anda kazanç sağlanır.", "İşten ve enerjiden kazanç elde edilir.", "Yoldan kazanç, kuvvetten kayıp oluşur."],
        "Basit makinelerde işten kazanç olmaz; kuvvet kolu > yük kolu ise kuvvetten kazanç vardır.",
    ),

    # --- LGS T.C. İNKILAP TARİHİ / DİN / İNGİLİZCE ---
    _meb_kayit(
        "LGS", ("inkilap", "kongre", "milli mucadele", "ataturk"), 2021, "MEB LGS Çıkmış Tarzı", 2,
        "Erzurum Kongresi'nde alınan 'Millî sınırlar içinde vatan bir bütündür, bölünemez.' kararı hangi temel ilke ve duruşun göstergesidir?",
        "Ülke bütünlüğü ve tam bağımsızlık kararlılığının",
        ["Manda ve himayenin kabul edildiğinin", "Bölgesel savunmanın kalıcı olacağının", "Saltanat yönetiminin güçlendirildiğinin"],
        "Vatanın bölünmez bütünlüğü ulusal bağımsızlık ilkesinin temelidir.",
    ),
    _meb_kayit(
        "LGS", ("din", "kader", "ibadet", "ahlak"), 2022, "MEB LGS Çıkmış Tarzı", 2,
        "İslam'da bireyin üzerine düşen tüm önlemleri aldıktan sonra sonucu Allah'a bırakmasına ne ad verilir?",
        "Tevekkül", ["Zekât", "İnfak", "İhram"],
        "Önce çalışıp tedbir almak, ardından Allah'a güvenmek tevekküldür.",
    ),
    _meb_kayit(
        "LGS", ("vocabulary", "grammar", "yabanci", "reading", "dialogue"), 2023, "MEB LGS Çıkmış Tarzı", 2,
        "Selin: 'Would you like to join our science exhibition on Sunday?' — Ece: 'I'd love to, but ____.' diyen Ece mazeret belirterek daveti reddetmek için hangisini söylemelidir?",
        "I have to visit my grandparents with my family.",
        ["That sounds awesome, count me in!", "Where are we going to meet at 10?", "I never miss science events."],
        "Reddederken kibar bir mazeret ('but I have to...') kullanılmalıdır.",
    ),

    # --- TYT & AYT MEB / ÖSYM ÇIKMIŞ TARZI ---
    _meb_kayit(
        "TYT", ("paragraf", "turkce", "anlam", "dil"), 2022, "MEB/ÖSYM TYT Çıkmış Tarzı", 3,
        "Bir yazarın kendi üslubunu korurken okur beklentisine de kapı aralaması, eseri kalıcı kılar. Bu cümlede altı çizili tutum aşağıdakilerden hangisidir?",
        "Özgünlükten ödün vermeden okurla iletişim kurabilme",
        ["Okur beğenisine göre tüm ilkelerinden vazgeçme", "Geçmiş eserleri birebir taklit etme", "Anlatımı bilerek anlaşılmaz kılma"],
        "Üslubu korumak özgünlüğü, okura kapı aralamak iletişimi anlatır.",
    ),
    _meb_kayit(
        "TYT", ("matematik", "fonksiyon", "problem", "kume", "sayi", "mutlak"), 2023, "MEB/ÖSYM TYT Çıkmış Tarzı", 3,
        "f(2x - 1) = 4x + 5 biçiminde tanımlanan f doğrusal fonksiyonu için f(3) değeri kaçtır?",
        "13", ["11", "15", "9", "17"],
        "2x - 1 = 3 ise x = 2 bulunur. f(3) = 4(2) + 5 = 13.",
    ),
    _meb_kayit(
        "TYT", ("fizik", "madde", "hareket", "optik", "basinc", "elektrik"), 2021, "MEB/ÖSYM TYT Çıkmış Tarzı", 2,
        "Sabit sıcaklıkta kütlesi 180 g ve hacmi 60 cm³ olan homojen bir katının özkütlesi kaç g/cm³ tür?",
        "3", ["2", "4", "0,3", "6"],
        "d = m / V = 180 / 60 = 3 g/cm³.",
    ),
    _meb_kayit(
        "TYT", ("kimya", "atom", "periyodik", "asit", "mol"), 2022, "MEB/ÖSYM TYT Çıkmış Tarzı", 2,
        "Atom numarası 12 olan Mg elementinin katman elektron dizilimine göre periyodik sistemdeki yeri hangisidir?",
        "3. periyot 2A grubu", ["2. periyot 2A grubu", "3. periyot 4A grubu", "2. periyot 6A grubu", "4. periyot 2A grubu"],
        "12Mg: 2) 8) 2) şeklinde 3 katman (3. periyot) ve son katmanda 2 elektron (2A) içerir.",
    ),
    _meb_kayit(
        "TYT", ("biyoloji", "hucre", "mitoz", "mayoz", "kalitim", "ekosistem"), 2023, "MEB/ÖSYM TYT Çıkmış Tarzı", 2,
        "Ökaryot bir hücrede ATP sentezinin yoğun olarak gerçekleştiği çift zarlı organel hangisidir?",
        "Mitokondri", ["Ribozom", "Lizozom", "Golgi aygıtı", "Sentrozom"],
        "Mitokondri çift zarlıdır ve oksijenli solunumla hücrenin ana ATP üretim merkezidir.",
    ),
    _meb_kayit(
        "TYT", ("tarih", "osmanli", "inkilap", "turk"), 2020, "MEB/ÖSYM TYT Çıkmış Tarzı", 2,
        "Osmanlı Devleti'nde ilk kez anayasal düzene geçilmesini sağlayan 1876 tarihli gelişme aşağıdakilerden hangisidir?",
        "Kanun-ı Esasi'nin ilanı (I. Meşrutiyet)", ["Tanzimat Fermanı", "Sened-i İttifak", "Islahat Fermanı", "İkinci Meşrutiyet"],
        "Türk tarihinin ilk anayasası Kanun-ı Esasi 1876'da I. Meşrutiyet ile yürürlüğe girdi.",
    ),
    _meb_kayit(
        "TYT", ("cografya", "iklim", "nufus", "afet"), 2021, "MEB/ÖSYM TYT Çıkmış Tarzı", 2,
        "Türkiye'de yaz mevsiminin kurak, kış mevsiminin ılık ve yağışlı geçtiği kıyı kuşağında egemen olan iklim tipi hangisidir?",
        "Akdeniz iklimi", ["Karadeniz iklimi", "Sert karasal iklim", "Step iklimi", "Muson iklimi"],
        "Yazları sıcak-kurak, kışları ılık-yağışlı özellik Akdeniz ikliminin temel tanımıdır.",
    ),
    _meb_kayit(
        "AYT", ("turev", "integral", "limit", "trigonometri", "logaritma", "parabol", "polinom", "matematik"), 2023, "MEB/ÖSYM AYT Çıkmış Tarzı", 3,
        "log₂(x - 3) = 4 denklemini sağlayan x gerçel sayısı kaçtır?",
        "19", ["11", "13", "16", "21"],
        "x - 3 = 2⁴ = 16 ⇒ x = 19 (tanım aralığı x > 3 sağlanır).",
    ),
    _meb_kayit(
        "AYT", ("edebiyat", "divan", "halk", "tanzimat", "cumhuriyet"), 2022, "MEB/ÖSYM AYT Çıkmış Tarzı", 3,
        "16. yüzyıl Divan edebiyatında 'Su Kasidesi' adlı naat türündeki eseriyle tanınan şair aşağıdakilerden hangisidir?",
        "Fuzuli", ["Baki", "Nedim", "Nefi", "Şeyh Galip"],
        "Su Kasidesi 16. yüzyıl şairi Fuzuli'nin en ünlü naat örneğidir.",
    ),
    _meb_kayit(
        "AYT", ("organik", "kimya", "denge", "hiz", "elektrokimya", "entalpi"), 2022, "MEB/ÖSYM AYT Çıkmış Tarzı", 3,
        "Alkanların genel formülü aşağıdakilerden hangisidir?",
        "CₙH₂ₙ₊₂", ["CₙH₂ₙ", "CₙH₂ₙ₋₂", "CₙHₙ", "CₙH₂ₙ₊₁"],
        "Doymuş açık zincirli hidrokarbonlar (alkanlar) CₙH₂ₙ₊₂ genel formülüne uyar.",
    ),
    _meb_kayit(
        "AYT", ("mekanik", "elektrik", "dalga", "modern", "fizik"), 2023, "MEB/ÖSYM AYT Çıkmış Tarzı", 3,
        "Sürtünmesiz yatay düzlemde duran 4 kg kütleli cisme 20 N büyüklüğünde net kuvvet uygulanırsa cismin ivmesi kaç m/s² olur?",
        "5", ["4", "10", "80", "2"],
        "Newton'un ikinci yasası F = m · a ⇒ a = 20 / 4 = 5 m/s².",
    ),
    _meb_kayit(
        "AYT", ("sindirim", "dolasim", "solunum", "sinir", "biyoloji", "fotosentez"), 2021, "MEB/ÖSYM AYT Çıkmış Tarzı", 3,
        "İnsanda kanın osmotik basıncını dengeleyen ve böbrek nefronlarında suyun geri emilimini artıran hormon hangisidir?",
        "ADH (Antidiüretik hormon)", ["İnsülin", "Kalsitonin", "Tiroksin", "Glukagon"],
        "Hipofiz arka lobundan salınan ADH böbrek kanallarından suyun geri emilimini artırır.",
    ),
]


def _meb_param_sorular_uret(
    tur_temiz: str,
    ders_temiz: str,
    konu_temiz: str,
    test_no: int,
    ozetler: list[str],
    havuz_modu: str = "genel",
) -> list[dict]:
    """
    2018–2025 MEB sınav yılları ve kazanım odaklarına göre her test_no (1..20)
    ve her havuz_modu ('eksik', 'hizli', 'deneme', 'genel') için
    birbiriyle çakışmayan özgün MEB tarzı sorular üretir.
    """
    t_no = max(1, min(20, int(test_no or 1)))
    mod = _norm_tr(havuz_modu or "genel")
    mod_kayma = {"genel": 0, "eksik": 500, "hizli": 1500, "deneme": 2500}.get(mod, 3500)
    mod_etiket = {
        "eksik": "Eksik Telafi",
        "hizli": "Hızlı Pekiştirme",
        "deneme": "Deneme Provası",
    }.get(mod, "Kazanım")
    meb_yillar = [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025]
    ders_norm = _norm_tr(ders_temiz)
    sayisal_mi = any(k in ders_norm for k in ("matematik", "geometri", "fen", "fizik", "kimya", "biyoloji"))

    zorluk = 1 if t_no <= 5 else (2 if t_no <= 10 else (3 if t_no <= 15 else 4))
    uretilen: list[dict] = []

    if sayisal_mi and any(k in ders_norm for k in ("matematik", "geometri")):
        for idx in range(1, 5):
            yil = meb_yillar[(t_no + idx + mod_kayma) % len(meb_yillar)]
            g = mod_kayma + (t_no - 1) * 4 + idx
            kat_a = (g % 90) + 4
            kat_b = (g % 70) * 2 + 5
            carpan = (t_no + idx + (2 if mod == "hizli" else (4 if mod == "deneme" else 0)))
            sonuc = kat_a * carpan + kat_b
            sik, d = _meb_siklar_kur(
                str(sonuc),
                [str(sonuc + kat_a), str(sonuc - idx), str(sonuc + 10), str(kat_a * idx)],
                tur_temiz,
                g,
            )
            if mod == "hizli":
                soru_govde = (
                    f"MEB {yil} {mod_etiket} sorusu ({g}): '{konu_temiz}' konusunda "
                    f"bir sayısal düzenekte her {kat_a} birime karşılık {carpan} adım eklenip "
                    f"sonuca {kat_b} sabit değeri katıldığında elde edilen değer kaçtır?"
                )
            elif mod == "eksik":
                soru_govde = (
                    f"MEB {yil} {mod_etiket} değerlendirmesi ({g}): '{konu_temiz}' kazanımında "
                    f"{kat_a} eşit ölçeğin her biri {carpan} puanla çarpılıp üzerine {kat_b} eklendiğinde toplam kaç puan bulunur?"
                )
            else:
                soru_govde = (
                    f"MEB {yil} sınav tarzına göre '{konu_temiz}' kazanımı içeren aşağıdaki modelde "
                    f"bir grup {kat_a} adet eşit parçaya ayrılıp her parçaya ({carpan}) puan eklendikten sonra "
                    f"başlangıçtaki {kat_b} puan ilave ediliyor. Toplam puan değeri kaçtır?"
                )
            uretilen.append(
                {
                    "soru": soru_govde,
                    "siklar": sik,
                    "dogru": d,
                    "aciklama": f"MEB {yil} model çözümü: ({kat_a} × {carpan}) + {kat_b} = {sonuc}.",
                    "zorluk": zorluk,
                    "cesit": f"MEB {yil} Çıkmış Tarzı ({mod_etiket})",
                    "kaynak_etiket": f"MEB {tur_temiz} {yil}",
                }
            )
    else:
        baglamlar = [
            "öğrencinin kurduğu bilgi kartı",
            "sınav analiz tablosundaki yargı",
            "kazanım değerlendirme deneyi/örneği",
            "geçmiş yıl soru çözüm basamağı",
        ]
        if ozetler:
            for idx in range(1, 4):
                yil = meb_yillar[(t_no + idx + mod_kayma) % len(meb_yillar)]
                g = mod_kayma + (t_no - 1) * 3 + idx
                bilgi = ozetler[(g - 1) % len(ozetler)]
                baglam = baglamlar[(g - 1) % len(baglamlar)]
                sik, d = _meb_siklar_kur(
                    bilgi,
                    [
                        f"{konu_temiz} konusunda yalnızca istisnalar geçerli sayılır.",
                        "Verilen öncüller arasında neden-sonuç ilişkisi kurulmaz.",
                        "Kavramlar soru kökünden bağımsız ezberlenerek işaretlenir.",
                        "Metin dışı varsayımlar temel bilginin yerine konur.",
                    ],
                    tur_temiz,
                    g,
                )
                uretilen.append(
                    {
                        "soru": (
                            f"MEB {yil} {tur_temiz} {mod_etiket} çalışması #{g} ({baglam}): "
                            f"'{konu_temiz}' ({ders_temiz}) başlığında hangi yargı doğrudur?"
                        ),
                        "siklar": sik,
                        "dogru": d,
                        "aciklama": f"MEB {yil} {tur_temiz} kazanım açıklaması: {bilgi}",
                        "zorluk": zorluk,
                        "cesit": f"MEB {yil} Çıkmış Tarzı ({mod_etiket})",
                        "kaynak_etiket": f"MEB {tur_temiz} {yil}",
                    }
                )

    return uretilen


def meb_konu_sorularini_getir(
    tur_temiz: str,
    ders_temiz: str,
    konu_temiz: str,
    test_no: int = 1,
    ozet_maddeleri: list[str] | None = None,
    havuz_modu: str = "genel",
) -> list[dict]:
    """
    Seçilen sınav türü, ders, konu, test_no (1..20) ve havuz_modu için geçmiş yıllara ait
    MEB çıkmış soru tarzı ve MEB kazanım uyumlu tekrarsız soruları döndürür.
    """
    t_no = max(1, min(20, int(test_no or 1)))
    mod = _norm_tr(havuz_modu or "genel")
    arama = _norm_tr(f"{ders_temiz} {konu_temiz}")
    uygunlar: list[tuple[int, int, dict]] = []

    for idx, k in enumerate(MEB_ARSIV_HAVUZU):
        if k["tur"] != tur_temiz and not (tur_temiz in ("TYT", "AYT") and k["tur"] in ("TYT", "AYT")):
            continue
        skor = sum(1 for a in k["anahtarlar"] if a in arama)
        if skor > 0:
            uygunlar.append((skor, idx, k))

    uygunlar.sort(key=lambda item: (-item[0], item[1]))
    if mod in ("eksik", "hizli", "deneme"):
        mod_dilim_no = {"eksik": 0, "hizli": 1, "deneme": 2}[mod]
        mod_uygun = [item for pos, item in enumerate(uygunlar) if (pos % 3) == mod_dilim_no]
        secilen_arsiv = [
            item for pos, item in enumerate(mod_uygun)
            if (pos % 20) + 1 == t_no
        ]
    else:
        secilen_arsiv = [
            item for pos, item in enumerate(uygunlar)
            if (pos % 20) + 1 == t_no
        ]

    sonuc: list[dict] = []
    for _skor, idx, k in secilen_arsiv:
        sik, d = _meb_siklar_kur(k["dogru_metin"], k["yanlislar"], tur_temiz, idx + t_no)
        temiz = _norm_tr(k["soru"])
        h = hashlib.sha256(temiz.encode("utf-8")).hexdigest()[:40]
        sonuc.append(
            {
                "soru": k["soru"],
                "siklar": sik,
                "dogru": d,
                "aciklama": k["aciklama"],
                "zorluk": int(k["zorluk"]),
                "cesit": k["kaynak_etiket"],
                "kaynak_etiket": k["kaynak_etiket"],
                "soru_hash": h,
            }
        )

    for p in _meb_param_sorular_uret(
        tur_temiz,
        ders_temiz,
        konu_temiz,
        t_no,
        ozet_maddeleri or [],
        havuz_modu=mod,
    ):
        temiz = _norm_tr(p["soru"])
        p["soru_hash"] = hashlib.sha256(temiz.encode("utf-8")).hexdigest()[:40]
        sonuc.append(p)

    return sonuc
