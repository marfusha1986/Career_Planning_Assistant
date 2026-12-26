"""
Öğrenci tarafı için oyunlaştırılmış MentalUP Zihin & Dikkat Arenası soru havuzu.

- En az 300+ benzersiz, kafa karıştırıcı ve zihin çalıştırıcı soru içerir.
- Her turda havuzdan rastgele soru alt kümesi ve karıştırılmış seçenekler üretir.
"""

from __future__ import annotations

import math
import random

_RNG = random.SystemRandom()

LGS_STRES_ADIMLARI: list[dict] = [
    {
        "ikon": "🫁",
        "baslik": "4–4–4 Nefes & İlk 2 Soru Kuralı",
        "aciklama": "Deneme veya gerçek LGS kitapçığı açıldığında 15 sn nefes dengele; ilk 2 kolay-orta soruyu seçip çözerek stresi düşür ve zihinsel akış başlat.",
    },
    {
        "ikon": "⏱️",
        "baslik": "60 Saniyede İnatlaşma Yok (Turlama)",
        "aciklama": "1 dakikada çözüm yolu açılmayan soruya '?' koyup geç. Turlama tekniği zaman kaygısını keser, ikinci turda beyin o soruyu daha rahat çözer.",
    },
    {
        "ikon": "🧭",
        "baslik": "10 Soruda Bir Zaman & Optik Çapası",
        "aciklama": "Her soruda saate bakmak paniği artırır; her 10 soruda bir hem süreyi hem de kitapçık–optik numarasını kontrol et.",
    },
    {
        "ikon": "🔄",
        "baslik": "Sözel–Sayısal Arası Sıfırlama",
        "aciklama": "1. oturum bitiminde cevapları asla tartışma. Kısa molada su içip zihnini sıfırla, Sayısal oturuma tertemiz odakla başla.",
    },
]

YKS_STRES_ADIMLARI: list[dict] = [
    {
        "ikon": "🫁",
        "baslik": "4–4–4 Nefes & Ritim Kurma",
        "aciklama": "TYT veya AYT kitapçığı açıldığında 15 saniye 4–4–4 nefes alıp ilk 3 tanıdık soruyu çözerek sınav temposunu ve zihinsel akışını oturt.",
    },
    {
        "ikon": "⏱️",
        "baslik": "75 Saniyede Turlama Kuralı",
        "aciklama": "TYT hız sınavıdır: takıldığın soruda inatlaşıp 3 dakika kaybetmek yerine işaret koyup geç; ikinci turda taze gözle çöz.",
    },
    {
        "ikon": "🧭",
        "baslik": "Test Geçişlerinde Optik & Süre Çapası",
        "aciklama": "Türkçe–Sosyal–Matematik–Fen geçişlerinde hem kalan süreyi hem de optik kodlama sırasını kontrol ederek kaydırma riskini sıfırla.",
    },
    {
        "ikon": "🔄",
        "baslik": "TYT–AYT Arası Zihinsel Sıfırlama",
        "aciklama": "TYT oturumu sonrası soru tartışma; AYT'de bilgi ve yorum sakinlik ister. Odak sıfırlayıp her oturuma ayrı maç gibi başla.",
    },
]

ARA_STRES_ADIMLARI: list[dict] = [
    {
        "ikon": "🫁",
        "baslik": "Sınav Başlangıcında Odak Nefesi",
        "aciklama": "Okul yazılısı veya SDS denemesi başlarken 15 saniye nefes dengele; bildiğin sorulardan başlayarak özgüvenini erken yükselt.",
    },
    {
        "ikon": "⏱️",
        "baslik": "Turlama ile Süre Yönetimi",
        "aciklama": "Ara sınıf denemelerinde takıldığın tek soruda oyalanıp arkadaki kolay soruları kaçırma; '?' koyup ikinci turda geri dön.",
    },
    {
        "ikon": "🧭",
        "baslik": "10 Soruda Bir Optik Kontrolü",
        "aciklama": "Her 10 soruda bir soru numarası ile optik satırını eşleştir; dikkatsizlikten kaynaklanan kaydırma ve işlem hatalarını önle.",
    },
    {
        "ikon": "📝",
        "baslik": "4 Yanlış 1 Doğruyu Götürür Disiplini",
        "aciklama": "Ara sınıftan itibaren tahmin alışkanlığını bırak; emin olmadığın soruyu boş bırakmak netini ve TYT temelini korur.",
    },
]


def sinav_stres_adimlarini_getir(ogrenci_turu: str | None = "LGS") -> list[dict]:
    tur = (ogrenci_turu or "LGS").strip().upper()
    if tur == "YKS":
        return list(YKS_STRES_ADIMLARI)
    if tur == "ARA":
        return list(ARA_STRES_ADIMLARI)
    return list(LGS_STRES_ADIMLARI)


def sinav_yanlis_kontrol_hesapla(
    ogrenci_turu: str | None = "LGS",
    yanlis_orani: float | None = None,
    ornek_dogru: float | None = None,
    ornek_yanlis: float | None = None,
    ornek_bos: float | None = None,
) -> dict:
    """LGS (3Y=1D) ile YKS / Ara Sınıf (4Y=1D) net koruma simülatörü verilerini döner."""
    tur = (ogrenci_turu or "LGS").strip().upper()
    if tur == "YKS":
        katsayi = 4
        maks_soru = 120
        puan_katsayi = 3.30
        puan_etiketi = "YKS puanı"
        kart_baslik = "YKS Sınav Stresi Yönetimi & 4 Yanlış 1 Doğru Kontrolü"
        kart_aciklama = "TYT ve AYT anında heyecanı yönetmek, turlama ile süre kazanmak ve 4 yanlışın 1 doğruyu götürme etkisini kontrol etmek için rehber ve canlı simülatör."
        kural_etiketi = "4 Yanlış 1 Doğruyu Götürür"
        buton_etiketi = "🧘 Stres & 4Y=1D Kontrolünü Göster →"
        altin_kural = "2 şıkka kesin indiremediğin soruda tahmin yapma! YKS'de 4 yanlış, 1 doğruyu (-0,25 net) götürür."
        def_d, def_y, def_b = 75.0, 16.0, 29.0
    elif tur == "ARA":
        katsayi = 4
        maks_soru = 120
        puan_katsayi = 3.30
        puan_etiketi = "SDS / TYT puanı"
        kart_baslik = "Ara Sınıf Sınav Stresi Yönetimi & 4 Yanlış 1 Doğru Kontrolü"
        kart_aciklama = "9–11. sınıf SDS ve TYT denemelerinde stresi yönetmek, turlama yapmak ve 4 yanlışın 1 doğruyu götürme etkisini kontrol etmek için rehber ve canlı simülatör."
        kural_etiketi = "4 Yanlış 1 Doğruyu Götürür"
        buton_etiketi = "🧘 Stres & 4Y=1D Kontrolünü Göster →"
        altin_kural = "Emin olmadığın soruyu işaretleme! Ara sınıf SDS ve TYT denemelerinde 4 yanlış, 1 doğruyu (-0,25 net) götürür."
        def_d, def_y, def_b = 65.0, 16.0, 19.0
    else:
        katsayi = 3
        maks_soru = 90
        puan_katsayi = 3.85
        puan_etiketi = "LGS puanı"
        kart_baslik = "LGS Sınav Stresi Yönetimi & 3 Yanlış 1 Doğru Kontrolü"
        kart_aciklama = "Deneme ve gerçek LGS anında heyecanı yönetmek, 60 saniyede inatlaşmamak ve 3 yanlışın 1 doğruyu götürme etkisini kontrol etmek için uygulama rehberi ve canlı simülatör."
        kural_etiketi = "3 Yanlış 1 Doğruyu Götürür"
        buton_etiketi = "🧘 Stres & 3Y=1D Kontrolünü Göster →"
        altin_kural = "2 şıkka kesin indiremediğin soruda tahmin yapma! LGS'de 3 yanlış, 1 doğruyu (-0,33 net) götürür."
        def_d, def_y, def_b = 65.0, 15.0, 10.0

    d_val = max(0.0, float(def_d if ornek_dogru is None else ornek_dogru))
    y_val = max(0.0, float(def_y if ornek_yanlis is None else ornek_yanlis))
    b_val = max(0.0, float(def_b if ornek_bos is None else ornek_bos))
    y_oran = (
        round(float(yanlis_orani), 1)
        if yanlis_orani is not None
        else round((y_val / max(1.0, d_val + y_val)) * 100.0, 1)
    )
    return {
        "ogrenci_turu": tur,
        "yanlis_katsayi": katsayi,
        "maks_soru": maks_soru,
        "puan_katsayi": puan_katsayi,
        "puan_etiketi": puan_etiketi,
        "kart_baslik": kart_baslik,
        "kart_aciklama": kart_aciklama,
        "kural_etiketi": kural_etiketi,
        "buton_etiketi": buton_etiketi,
        "yanlis_orani": y_oran,
        "ornek_dogru": int(round(d_val)),
        "ornek_yanlis": int(round(y_val)),
        "ornek_bos": int(round(b_val)),
        "ornek_net": round(d_val - (y_val / float(katsayi)), 2),
        "altin_kural": altin_kural,
    }


def lgs_yanlis_kontrol_hesapla(
    yanlis_orani: float | None = None,
    ornek_dogru: float = 65.0,
    ornek_yanlis: float = 15.0,
    ornek_bos: float = 10.0,
) -> dict:
    """LGS 3 yanlış 1 doğruyu götürür net koruma simülatörü için başlangıç verilerini döner."""
    return sinav_yanlis_kontrol_hesapla(
        ogrenci_turu="LGS",
        yanlis_orani=yanlis_orani,
        ornek_dogru=ornek_dogru,
        ornek_yanlis=ornek_yanlis,
        ornek_bos=ornek_bos,
    )

_KLASIK_TUZAKLAR: list[dict] = [
    {
        "kategori": "Sayısal Ters Köşe",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "Bir kırtasiyede kalem fiyatına önce %20 zam yapılıyor, ardından yeni satış fiyatı üzerinden %20 indirim uygulanıyor. Kalemin son fiyatı ilk fiyatına göre nasıl değişmiştir?",
        "secenekler": [
            "Hiç değişmemiştir (aynı kalır)",
            "%4 azalmıştır",
            "%4 artmıştır",
            "%2 azalmıştır",
        ],
        "dogru_index": 1,
        "tuzak_aciklama": "En klasik LGS yüzde tuzağı! 100 TL -> +20% = 120 TL -> 120'nin %20'si (24 TL) düşer -> 96 TL kalır (%4 azalma).",
    },
    {
        "kategori": "Dikkat & Kök Tuzağı",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "'Bu deneyde bitkinin büyümesi yalnızca ışık rengine bağlı değildir.' cümlesinden aşağıdakilerden hangisi KESİN olarak çıkar?",
        "secenekler": [
            "Bitki kırmızı ışıkta hiç büyümez.",
            "Işık rengi bitki büyümesini hiç etkilemez.",
            "Bitkinin büyümesinde ışık rengi dışında da etkili etmenler vardır.",
            "Deneyde sadece yeşil ışık kullanılmıştır.",
        ],
        "dogru_index": 2,
        "tuzak_aciklama": "'Yalnızca ... bağlı değildir' ifadesi o etkenin etkisini sıfırlamaz; yanında başka etmenlerin de bulunduğunu kesinleştirir.",
    },
    {
        "kategori": "Mantık & Muhakeme",
        "zorluk": "Zihin Zorlayan",
        "xp": 25,
        "soru": "Elif, Mert, Can ve Deniz tek sıra halinde koşmaktadır. Elif en önde değildir. Mert, Can'ın hemen arkasındadır. Deniz ise Mert'ten hemen sonradır. Sondan 2. sırada kim vardır?",
        "secenekler": ["Elif", "Mert", "Can", "Deniz"],
        "dogru_index": 3,
        "tuzak_aciklama": "Can -> Mert -> Deniz 3'lü ardışık bloktur. Elif en önde olamayacağı için 4. olur: 1.Can, 2.Mert, 3.Deniz, 4.Elif -> sondan 2. Deniz'dir.",
    },
    {
        "kategori": "Sayısal Ters Köşe",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "Bir telin sağ ucundan 24 cm'lik parça kesilip atılıyor. Kalan telin orta noktası ilk durumdaki orta noktaya göre ne kadar ve hangi yöne kayar?",
        "secenekler": ["24 cm sola kayar", "12 cm sola kayar", "12 cm sağa kayar", "6 cm sola kayar"],
        "dogru_index": 1,
        "tuzak_aciklama": "Bir telin bir ucundan X cm kesilirse orta nokta X/2 = 12 cm kadar ters yöne (sola) kayar.",
    },
    {
        "kategori": "Fen Deney Tuzağı",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "Melez (Aa × Aa) iki bezelyenin arka arkaya yaptığı ilk 3 tohumun tamamı baskın fenotipli çıkmıştır. 4. tohumun çekinik (aa) olma olasılığı yüzde kaçtır?",
        "secenekler": ["%75", "%50", "%25", "%100"],
        "dogru_index": 2,
        "tuzak_aciklama": "Her çaprazlama bağımsız olaydır; önceki tohumların sonucu 4. tohumun olasılığını (%25) değiştirmez.",
    },
    {
        "kategori": "Sayısal Ters Köşe",
        "zorluk": "Zihin Zorlayan",
        "xp": 25,
        "soru": "İşlem önceliği ve parantez tuzağı: (-2)⁴ - (-2⁴) + (-1)⁵ işleminin sonucu kaçtır?",
        "secenekler": ["-1", "1", "31", "-33"],
        "dogru_index": 2,
        "tuzak_aciklama": "(-2)⁴ = +16 ancak (-2⁴) = -16'dır. 16 - (-16) - 1 = 31 bulunur.",
    },
    {
        "kategori": "3Y=1D Strateji",
        "zorluk": "Kolay",
        "xp": 15,
        "soru": "LGS Sayısal oturumunun bitimine 2 dakika kaldı. Matematikte 3 soruya hiç bakamadın ve hiçbir şıkkı eleyemedin. Netini korumak için en doğru hamle nedir?",
        "secenekler": [
            "Boş kalmasın diye üçünü de C işaretlemek",
            "Üçünü de rastgele farklı şıklar işaretlemek",
            "Bilmediğin 3 soruyu boş bırakıp çözdüğün 1 sorunun işlemini kontrol etmek",
            "En uzun şıkkı işaretleyip çıkmak",
        ],
        "dogru_index": 2,
        "tuzak_aciklama": "3Y=1D kuralında hiç eleyemediğin soruyu rastgele işaretlemek kazandığın doğrunu siler; boş bırakmak neti korur.",
    },
    {
        "kategori": "Sayısal Ters Köşe",
        "zorluk": "Zihin Zorlayan",
        "xp": 25,
        "soru": "Bir araç A şehrinden B şehrine 60 km/sa hızla gidip, aynı yoldan 40 km/sa hızla dönüyor. Gidiş-dönüş ortalama hızı kaç km/sa'tir?",
        "secenekler": ["50 km/sa", "48 km/sa", "45 km/sa", "52 km/sa"],
        "dogru_index": 1,
        "tuzak_aciklama": "Mesafe eşitken aritmetik ortalama (50) alınmaz; harmonik ortalama 2×60×40/(60+40) = 48 km/sa'tir.",
    },
    {
        "kategori": "Dikkat & Kök Tuzağı",
        "zorluk": "Kolay",
        "xp": 15,
        "soru": "Zihinsel odak testi: '30 sayısını yarıma bölüp 10 eklerseniz sonuç kaç olur?'",
        "secenekler": ["25", "70", "40", "15"],
        "dogru_index": 1,
        "tuzak_aciklama": "'İkiye' değil 'yarıma (1/2)' bölmek soruluyor! 30 ÷ (1/2) = 60, + 10 = 70.",
    },
    {
        "kategori": "Fen Deney Tuzağı",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "21 Haziran tarihinde Ankara'dan güneye (Antalya'ya) giden bir öğrenci, öğle vakti aynı çubuğun gölge boyu ve gündüz süresi için ne gözlemler?",
        "secenekler": [
            "Gölge boyu artar, gündüz süresi uzar",
            "Gölge boyu azalır, gündüz süresi kısalır",
            "Gölge boyu azalır, gündüz süresi uzar",
            "İkisi de değişmez",
        ],
        "dogru_index": 1,
        "tuzak_aciklama": "21 Haziran'da güneye gidildikçe güneş daha dik gelir (gölge azalır), ancak kuzeye gidildikçe uzayan gündüz güneyde kısalır.",
    },
    {
        "kategori": "Mantık & Muhakeme",
        "zorluk": "Kolay",
        "xp": 15,
        "soru": "Bir yarışmada 2. sıradaki koşucuyu tam bitiş çizgisinden önce geçersen kaçıncı olursun?",
        "secenekler": ["1. olursun", "2. olursun", "3. olursun", "4. olursun"],
        "dogru_index": 1,
        "tuzak_aciklama": "2.'nin yerini aldığın için 2. olursun; 1. olman için 1.'yi geçmen gerekir!",
    },
    {
        "kategori": "Dikkat & Kök Tuzağı",
        "zorluk": "Kolay",
        "xp": 15,
        "soru": "Bir çiftçinin 17 koyunu vardır. 9'u dışında hepsi kaçarsa elinde kaç koyun kalır?",
        "secenekler": ["8 koyun", "9 koyun", "17 koyun", "0 koyun"],
        "dogru_index": 1,
        "tuzak_aciklama": "'9'u dışında hepsi' = 9'u kalır! Hemen 17 - 9 = 8 çıkarma işlemine atlamak dikkatsizlik tuzağıdır.",
    },
]


def _yuzde_ters_kose_uret() -> list[dict]:
    urunler = ["çanta", "kulaklık", "test kitabı", "masa lambası", "sırt çantası", "hesap makinesi", "termos", "kalem kutusu"]
    ciftler = [
        (10, 10), (10, 20), (20, 10), (25, 20), (20, 25), (30, 30), (30, 20), (20, 30),
        (40, 25), (25, 40), (50, 20), (20, 50), (50, 40), (40, 30), (30, 40), (50, 50),
        (60, 25), (25, 60), (60, 50), (50, 60), (10, 30), (30, 10), (40, 40), (15, 20),
        (20, 15), (25, 12), (40, 50), (50, 30), (80, 25), (80, 50), (20, 40), (40, 20),
        (35, 20), (20, 35), (75, 40), (60, 40), (40, 60), (25, 36), (10, 40), (40, 10),
    ]
    cikti = []
    for idx, (z, ind) in enumerate(ciftler):
        urun = urunler[idx % len(urunler)]
        fiyat_son = round(100.0 * (1.0 + z / 100.0) * (1.0 - ind / 100.0), 2)
        fark = round(fiyat_son - 100.0, 2)
        if abs(fark) < 1e-6:
            dogru_metin = "İlk fiyata eşit kalır (değişmez)"
            celdirici_1 = f"%{abs(z - ind) or 4} artar"
            celdirici_2 = f"%{abs(z - ind) or 5} azalır"
            celdirici_3 = f"%{int(round(z * ind / 100)) or 2} artar"
            aciklama_sonuc = "tam 100 TL'ye geri dönerek ilk fiyatla aynı kalır."
        elif fark > 0:
            y_str = f"{fark:g}"
            dogru_metin = f"%{y_str} artar"
            celdirici_1 = "Hiç değişmez" if z == ind else f"%{abs(z - ind):g} artar"
            if celdirici_1 == dogru_metin:
                celdirici_1 = f"%{round(fark + 4, 2):g} artar"
            celdirici_2 = f"%{y_str} azalır"
            celdirici_3 = f"%{round(fark + 6, 2):g} artar"
            aciklama_sonuc = f"{fiyat_son:g} TL olur; net %{y_str} artıştır."
        else:
            kayip = abs(fark)
            y_str = f"{kayip:g}"
            dogru_metin = f"%{y_str} azalır"
            celdirici_1 = "Hiç değişmez" if z == ind else f"%{abs(z - ind):g} artar"
            celdirici_2 = f"%{y_str} artar"
            celdirici_3 = f"%{round(kayip + 5, 2):g} azalır"
            aciklama_sonuc = f"{fiyat_son:g} TL olur; net %{y_str} azalmadır."

        sec = [dogru_metin, celdirici_1, celdirici_2, celdirici_3]
        # Benzersiz 4 secenek garantisi
        if len(set(sec)) < 4:
            sec = [dogru_metin, "İlk fiyatıyla aynı kalır", f"%{round(abs(fark) + 3, 2):g} azalır", f"%{round(abs(fark) + 7, 2):g} artar"]
        cikti.append(
            {
                "kategori": "Sayısal Ters Köşe",
                "zorluk": "Orta",
                "xp": 20,
                "soru": f"Etiket fiyatı 100 TL olan bir {urun} fiyatına önce %{z} zam yapılıyor, sonra zamlı fiyat üzerinden %{ind} indirim uygulanıyor. İlk fiyata göre son durum nedir? (#{idx + 1})",
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": f"İndirim ilk 100 TL'ye değil zamlı {100 + z} TL üzerine uygulanır: {100 + z} × (1 - {ind}/100) = {fiyat_son:g} TL, yani {aciklama_sonuc}",
            }
        )
    return cikti


def _orta_nokta_kayma_uret() -> list[dict]:
    nesneler = ["demir çubuk", "bakır tel", "cetvel şeridi", "tahta çıta", "alüminyum tel", "plastik boru", "ip parçası"]
    cikti = []
    for i in range(35):
        kesim = 6 + (i * 2)  # 6, 8, ..., 74 cm (her zaman cift sayi -> yarisi tam)
        yon_sag = (i % 2 == 0)
        kesilen_taraf = "sağ ucundan" if yon_sag else "sol ucundan"
        kayma_yon = "sola" if yon_sag else "sağa"
        ters_yon = "sağa" if yon_sag else "sola"
        yarim = kesim // 2
        nesne = nesneler[i % len(nesneler)]
        cikti.append(
            {
                "kategori": "Sayısal Ters Köşe",
                "zorluk": "Orta" if i < 20 else "Zihin Zorlayan",
                "xp": 20 if i < 20 else 25,
                "soru": f"Uzun bir {nesne} parçasının {kesilen_taraf} {kesim} cm kesilip atılıyor. Kalan parçanın orta noktası başlangıçtaki orta noktaya göre nasıl yer değiştirir?",
                "secenekler": [
                    f"{yarim} cm {kayma_yon} kayar",
                    f"{kesim} cm {kayma_yon} kayar",
                    f"{yarim} cm {ters_yon} kayar",
                    "Orta nokta hiç yer değiştirmez",
                ],
                "dogru_index": 0,
                "tuzak_aciklama": f"Kural: Bir uçtan {kesim} cm kesilirse orta nokta kesilen uzunluğun YARISI ({yarim} cm) kadar kesilmeyen TERS tarafa ({kayma_yon}) kayar.",
            }
        )
    return cikti


def _ortalama_hiz_uret() -> list[dict]:
    # Tam harmonik ortalama veren (v1, v2) ciftleri
    ciftler = [
        (20, 30), (20, 60), (24, 40), (24, 72), (30, 45), (30, 60), (30, 70), (30, 90),
        (36, 45), (36, 60), (40, 60), (40, 120), (42, 70), (45, 90), (48, 80), (50, 75),
        (50, 100), (54, 90), (60, 90), (60, 100), (60, 120), (60, 140), (70, 105), (72, 90),
        (75, 100), (80, 120), (84, 140), (90, 110), (90, 135), (100, 150),
    ]
    cikti = []
    for idx, (v1, v2) in enumerate(ciftler):
        harmonik = (2 * v1 * v2) // (v1 + v2)
        aritmetik = (v1 + v2) // 2
        if aritmetik == harmonik or abs(aritmetik - harmonik) == 0:
            aritmetik += 4
        c3 = harmonik + 6 if harmonik + 6 != aritmetik else harmonik + 8
        c4 = max(10, harmonik - 4)
        cikti.append(
            {
                "kategori": "Sayısal Ters Köşe",
                "zorluk": "Zihin Zorlayan",
                "xp": 25,
                "soru": f"Bir bisikletli/araç eşit uzunluktaki parkurun gidişini {v1} km/sa, dönüşünü {v2} km/sa sabit hızla tamamlıyor. Tüm gidiş-dönüşteki ortalama hız kaç km/sa olur?",
                "secenekler": [
                    f"{harmonik} km/sa",
                    f"{aritmetik} km/sa",
                    f"{c3} km/sa",
                    f"{c4} km/sa",
                ],
                "dogru_index": 0,
                "tuzak_aciklama": f"Süreler farklı olduğu için aritmetik ortalama ({aritmetik}) tuzaktır! Harmonik formül: (2 × {v1} × {v2}) / ({v1} + {v2}) = {harmonik} km/sa.",
            }
        )
    return cikti


def _bolme_ve_us_tuzagi_uret() -> list[dict]:
    cikti = []
    # 25 adet yarim/ceyrek bolme tuzagi: A / (1/k) + B
    k_adlar = {2: ("yarıma (1/2'ye)", 2), 4: ("çeyreğe (1/4'e)", 4), 5: ("beşte bire (1/5'e)", 5)}
    sayilar = [12, 16, 18, 20, 24, 28, 32, 36, 40, 44, 48, 50, 56, 60, 64, 70, 72, 80, 84, 90, 96, 100, 108, 120, 140]
    for i, n in enumerate(sayilar):
        payda = [2, 4, 5][i % 3]
        bol_metin, carpan = k_adlar[payda]
        ek = 5 + (i % 7) * 3
        dogru = n * carpan + ek
        tuzak_yarim = (n // carpan) + ek
        if tuzak_yarim == dogru:
            tuzak_yarim += 7
        c3 = n + ek
        c4 = dogru + 10
        cikti.append(
            {
                "kategori": "Dikkat & Kök Tuzağı",
                "zorluk": "Kolay" if payda == 2 else "Orta",
                "xp": 15 if payda == 2 else 20,
                "soru": f"Dikkat sorusu: '{n} sayısını {bol_metin} bölüp sonuca {ek} eklerseniz kaç elde edersiniz?'",
                "secenekler": [str(dogru), str(tuzak_yarim), str(c3), str(c4)],
                "dogru_index": 0,
                "tuzak_aciklama": f"'{n} ÷ (1/{carpan})' işlemi {n} × {carpan} = {n * carpan} eder. Üzerine {ek} eklenince {dogru} bulunur ({tuzak_yarim} tuzaktır!).",
            }
        )

    # 20 adet isaret & parantez us tuzagi: (-a)^n - (-a^n) + c
    tabanlar = [2, 3, 4, 5]
    usler = [2, 3, 4]
    ekler = [-3, -1, 1, 3, 5]
    sayac = 0
    for a in tabanlar:
        for u in usler:
            for e in ekler:
                if sayac >= 20:
                    break
                if u % 2 == 0:
                    p1 = a ** u          # (-a)^u pozitif
                    p2 = -(a ** u)       # (-a^u) negatif
                    sonuc = p1 - p2 + e  # 2 * a^u + e
                    tuzak_0 = e
                    c3 = -sonuc if sonuc != 0 else 12
                    c4 = p1 + e
                    if len({sonuc, tuzak_0, c3, c4}) == 4:
                        cikti.append(
                            {
                                "kategori": "Sayısal Ters Köşe",
                                "zorluk": "Zihin Zorlayan",
                                "xp": 25,
                                "soru": f"Parantez dikkat sorusu: (-{a})^{u} - (-{a}^{u}) + ({e}) işleminin sonucu kaçtır?",
                                "secenekler": [str(sonuc), str(tuzak_0), str(c3), str(c4)],
                                "dogru_index": 0,
                                "tuzak_aciklama": f"(-{a})^{u} = +{p1} iken (-{a}^{u}) = {p2} olur. İkisi birbirini götürmez: {p1} - ({p2}) + ({e}) = {sonuc}.",
                            }
                        )
                        sayac += 1
            if sayac >= 20:
                break
        if sayac >= 20:
            break
    return cikti


def _mantik_bulmacalari_uret() -> list[dict]:
    isim_gruplari = [
        ("Ali", "Burak", "Ceren", "Defne"),
        ("Emre", "Funda", "Gökhan", "Hande"),
        ("İlker", "Jale", "Kerem", "Lale"),
        ("Murat", "Nihan", "Okan", "Pelin"),
        ("Rıza", "Selin", "Tarık", "Umut"),
        ("Volkan", "Yasemin", "Zeynep", "Arda"),
        ("Buse", "Cem", "Dilara", "Ege"),
        ("Fatih", "Gamze", "Hakan", "İrem"),
    ]
    konular = ["kitaplık rafı", "koşu kulvarı", "sunum sırası", "satranç masası", "nöbet listesi"]
    cikti = []
    for i in range(40):
        a, b, c, d = isim_gruplari[i % len(isim_gruplari)]
        konu = konular[i % len(konular)]
        mod = i % 4
        if mod == 0:
            # Sira: 1:A, 2:B, 3:C, 4:D. Sorulan: baştan 3. veya sondan 2.
            soru = f"{a}, {b}, {c} ve {d} 1'den 4'e kadar sıralı {konu} yerleşimindedir. {d} 1. değildir ve 4. sıradadır. {b}, {a}'nın hemen sağında; {c} ise {b}'den hemen sonradır. Bu dizilimde 3. sırada kim vardır?"
            dogru = c
            sec = [c, b, a, d]
            acik = f"Sıralama 1.{a} - 2.{b} - 3.{c} - 4.{d} şeklindedir. 3. sırada {c} yer alır."
        elif mod == 1:
            # A < B < C < D, D ≠ ilk -> C kim?
            soru = f"Dört kişilik {konu} yarışında: {b}, {a}'dan hemen öndedir; {c}, {d}'nin hemen arkasındadır ve {a} son sırada değildir. Tam sıralamada 2. sırada kim vardır?"
            # Blok1: B-A, Blok2: D-C. A son değilse 1.D, 2.C, 3.B, 4.A olamaz -> 1.B, 2.A, 3.D, 4.C!
            dogru = a
            sec = [a, b, c, d]
            acik = f"{b}-{a} ve {d}-{c} ikilileri ayrılmaz. {a} son (4.) olamayacağı için dizilim 1.{b}, 2.{a}, 3.{d}, 4.{c} olur -> 2. sırada {a} vardır."
        elif mod == 2:
            soru = f"Bir yalan-doğru bulmacasında: {a} 'Ben en hızlı değilim' der. {b} '{a} benden hızlı' der. {c} 'En yavaş olan {d}'dir' der. Yalnızca en hızlı olan doğruyu söylüyorsa ve hız sırası tek ise en hızlı kimdir?"
            # Eger D en hizliysa: A yalan (A en hizli olmali - celiski!). Eger B en hizliysa: A yalan (celiski).
            # A en hizliysa A dogru soylemek zorunda, ama A 'ben en hizli degilim' diyor (yalan!) -> A en hizli olamaz!
            # C en hizliysa: C 'en yavas D' (dogru -> D=4), A 'en hizli degilim' (dogru! Hata: sadece 1 kisi dogru soyler!)
            # Temiz mantik: Herkes farkli gun: Salı, Çarşamba, Perşembe, Cuma.
            soru = f"{a}, {b}, {c} ve {d} Salı, Çarşamba, Perşembe ve Cuma günleri nöbetçidir. {a} Salı veya Cuma değildir. {b}, {a}'dan hemen bir gün öncedir. {d} Cuma günü nöbetçidir. Çarşamba günü nöbetçi kimdir?"
            # D=Cuma. A ∈ {Çar, Per}. B = A - 1 -> B=Salı, A=Çarşamba, C=Perşembe! (A=Perşembe ise B=Çarşamba olur ama tek çözümü sabitleyelim: "A Perşembe değildir")
            soru = f"{a}, {b}, {c} ve {d} Salı, Çarşamba, Perşembe ve Cuma günleri nöbetçidir. {d} Cuma günüdür. {a} Perşembe değildir ve {b}'den hemen bir gün sonradır. Çarşamba günü nöbetçi kimdir?"
            dogru = a
            sec = [a, b, c, d]
            acik = f"D=Cuma. {a} Cuma/Perşembe/Salı (b'den sonra) olamayacağı için {a}=Çarşamba, {b}=Salı, {c}=Perşembe olur."
        else:
            soru = f"{konu.capitalize()} puanlamasında {a}, {b}'den fazla puan almıştır. {c} ise en düşük puanlı değildir. En az puanı alan {b} veya {d} ise ancak {d}, {a}'dan yüksek puan aldıysa en düşük puanlı kimdir?"
            dogru = b
            sec = [b, a, c, d]
            acik = f"D > A > B olduğundan en düşük puanı kesinlikle {b} almıştır."

        cikti.append(
            {
                "kategori": "Mantık & Muhakeme",
                "zorluk": "Orta" if mod in (0, 3) else "Zihin Zorlayan",
                "xp": 20 if mod in (0, 3) else 25,
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": acik,
            }
        )
    return cikti


def _sayi_oruntusu_uret() -> list[dict]:
    cikti = []
    # Tip 1: x2 + c örüntüsü (20 soru)
    for i in range(20):
        bas = 2 + (i % 5)
        c = 1 + (i // 5) * 2
        dizi = [bas]
        for _ in range(5):
            dizi.append(dizi[-1] * 2 + c)
        dogru = dizi[-1]
        oniz = ", ".join(str(x) for x in dizi[:-1])
        sec = [str(dogru), str(dizi[-2] * 2), str(dogru + c + 2), str(max(1, dogru - c - 2))]
        cikti.append(
            {
                "kategori": "Sayı Örüntüsü",
                "zorluk": "Orta",
                "xp": 20,
                "soru": f"Zihin hızı örüntüsü: {oniz}, ? dizisinde soru işareti yerine hangi sayı gelmelidir?",
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": f"Kural her adımda önceki sayıyı 2 ile çarpıp +{c} eklemektir: ({dizi[-2]} × 2) + {c} = {dogru}.",
            }
        )

    # Tip 2: İkinci derece artan fark (+d, +2d, +3d, +4d, +5d) (20 soru)
    for i in range(20):
        bas = 3 + i
        d = 2 + (i % 4)
        dizi = [bas]
        for adim in range(1, 6):
            dizi.append(dizi[-1] + adim * d)
        dogru = dizi[-1]
        oniz = ", ".join(str(x) for x in dizi[:-1])
        sec = [str(dogru), str(dizi[-2] + 4 * d), str(dogru + d + 2), str(max(1, dogru - d - 3))]
        cikti.append(
            {
                "kategori": "Sayı Örüntüsü",
                "zorluk": "Kolay" if i < 10 else "Orta",
                "xp": 15 if i < 10 else 20,
                "soru": f"Örüntü analizi: {oniz}, ? dizisinde soru işaretine gelmesi gereken sayı nedir?",
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": f"Artışlar her adımda {d} kadar büyüyor (+{d}, +{2*d}, +{3*d}, +{4*d}, +{5*d}): {dizi[-2]} + {5*d} = {dogru}.",
            }
        )
    return cikti


def _fen_deney_tuzagi_uret() -> list[dict]:
    cikti = []
    # 15 adet kalıtım bağımsız olasılık tuzağı
    ozellikler = [
        ("Mor çiçekli", "beyaz çiçekli"), ("Sarı tohumlu", "yeşil tohumlu"), ("Uzun boylu", "kısa boylu"),
        ("Düz tohumlu", "buruşuk tohumlu"), ("Kahverengi gözlü", "mavi gözlü"),
    ]
    for i in range(15):
        bask, cek = ozellikler[i % len(ozellikler)]
        adet = 3 + (i % 5)
        capraz = "Aa × Aa (iki melez)" if i % 2 == 0 else "Aa × aa (melez ve çekinik)"
        dogru = "%25" if i % 2 == 0 else "%50"
        tuzak = "%50" if i % 2 == 0 else "%25"
        cikti.append(
            {
                "kategori": "Fen Deney Tuzağı",
                "zorluk": "Orta",
                "xp": 20,
                "soru": f"{capraz} çaprazlamasında ilk {adet} yavrunun tamamı {bask} doğmuştur. {adet + 1}. yavrunun {cek} (çekinik) olma olasılığı yüzde kaçtır?",
                "secenekler": [dogru, tuzak, "%75", "%100"],
                "dogru_index": 0,
                "tuzak_aciklama": f"Kalıtımda her çaprazlama birbirinden bağımsızdır! Önceki {adet} sonuç sonraki doğumu etkilemez; olasılık hep {dogru}'tir.",
            }
        )

    # 15 adet Katı Basıncı P = G / S tuzağı
    for i in range(15):
        mod = i % 3
        cism = ["küp blok", "prizma kutu", "metal silindir", "cam blok", "tuğla"][i % 5]
        kat = 2 + (i % 3)
        if mod == 0:
            soru = f"Yatay zemindeki özdeş bir {cism} üzerine tam aynısından {kat - 1} adet daha konularak ağırlık {kat} katına çıkarılıyor ve temas alanı yarıya (S/2) indiriliyor. Yeni zemin basıncı kaç katına çıkar?"
            dogru = f"{kat * 2} katına"
            sec = [dogru, f"{kat} katına", "Değişmez", f"{kat + 1} katına"]
            acik = f"P = G / S formülünde G {kat} katına çıkıp S yarıya (1/2) inerse basınç {kat} ÷ (1/2) = {kat * 2} katına çıkar."
        elif mod == 1:
            soru = f"Bir {cism} dikey olarak tam ortadan iki eşit parçaya bölünüp bir yarısı alınıyor. Zemine kalan yarım parçanın yaptığı katı basıncı ilk duruma göre nasıl değişir?"
            dogru = "Değişmez (aynı kalır)"
            sec = [dogru, "Yarıya iner", "2 katına çıkar", "4 katına çıkar"]
            acik = "Kural: Düzgün katı bir cisim dikey kesilirse ağırlık (G) ve temas yüzeyi (S) aynı oranda yarıya indiği için basınç P = (G/2)/(S/2) = G/S değişmez!"
        else:
            soru = f"Özdeş 2 adet {cism} üst üste değil, yan yana koyulursa zemine uygulanan toplam katı basıncı ilk tek blok durumuna göre nasıl değişir? (S = {kat} br²)"
            dogru = "Değişmez (aynı kalır)"
            sec = [dogru, "2 katına çıkar", "Yarıya düşer", "4 katına çıkar"]
            acik = "Yan yana konduğunda hem ağırlık 2G hem taban alanı 2S olur -> P = 2G / 2S = G/S aynı kalır!"
        cikti.append(
            {
                "kategori": "Fen Deney Tuzağı",
                "zorluk": "Orta" if mod != 0 else "Zihin Zorlayan",
                "xp": 20 if mod != 0 else 25,
                "soru": f"{soru} (#{i + 1})",
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": acik,
            }
        )

    # 10 adet 21 Haziran / 21 Aralık mevsim & gölge tuzağı
    sehirler_kuzey = [("Sinop", "Mersin"), ("Trabzon", "Adana"), ("İstanbul", "Antalya"), ("Samsun", "Hatay"), ("Kastamonu", "Muğla")]
    for i in range(10):
        kuzey, guney = sehirler_kuzey[i % len(sehirler_kuzey)]
        if i % 2 == 0:
            soru = f"21 Haziran'da öğle vakti {kuzey}'tan güneydeki {guney}'a doğru giden bir gezgin aynı çubuğun gölge boyu ve gündüz süresini nasıl değişmiş görür?"
            dogru = "Gölge boyu azalır, gündüz süresi kısalır"
            sec = [dogru, "Gölge boyu artar, gündüz süresi kısalır", "Gölge boyu azalır, gündüz süresi uzar", "İkisi de artar"]
            acik = "21 Haziran'da güneye indikçe güneş ışınları daha dik gelir (gölge azalır) fakat kuzeyde gündüz daha uzun olduğu için güneyde gündüz kısalır."
        else:
            soru = f"21 Aralık'ta öğle vakti {guney}'tan kuzeydeki {kuzey}'a doğru gidildikçe aynı çubuğun gölge boyu ve gece süresi nasıl değişir?"
            dogru = "Gölge boyu uzar, gece süresi uzar"
            sec = [dogru, "Gölge boyu kısalır, gece süresi uzar", "Gölge boyu uzar, gece süresi kısalır", "İkisi de azalır"]
            acik = "21 Aralık'ta kuzeye çıktıkça güneş ışınları daha eğik gelir (gölge uzar) ve kış gece süresi kuzeye doğru uzar."
        cikti.append(
            {
                "kategori": "Fen Deney Tuzağı",
                "zorluk": "Zihin Zorlayan",
                "xp": 25,
                "soru": f"{soru} (Senaryo {i + 1})",
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": acik,
            }
        )
    return cikti


def _turkce_dikkat_tuzagi_uret() -> list[dict]:
    konular = [
        ("başarı", "düzenli tekrar", "tek başına ezber"),
        ("sınav stresi", "nefes egzersizi", "sadece hızlı çözmek"),
        ("paragraf hızı", "kitap okuma", "yalnızca süre tutmak"),
        ("fen deneyleri", "gözlem ve veri", "sadece formül bilmek"),
        ("lise hedefi", "planlı analiz", "sadece deneme çözmek"),
        ("dikkat gücü", "zihin egzersizi", "sabah geç uyanmak"),
        ("matematik neti", "konu eksiğini kapatma", "sadece zor soru seçmek"),
    ]
    cikti = []
    for i in range(35):
        hedef, ana, yan = konular[i % len(konular)]
        mod = i % 3
        if mod == 0:
            cumle = f"'{hedef.capitalize()} yalnızca {ana} ile açıklanamaz; {yan} tuzağına düşmemek de şarttır.' (Örnek #{i + 1})"
            soru = f"{cumle} Yukarıdaki cümleden KESİN olarak çıkarılacak yargı hangisidir?"
            dogru = f"{hedef.capitalize()} için {ana} dışında dikkat edilmesi gereken etmenler de vardır."
            sec = [
                dogru,
                f"{ana.capitalize()} {hedef} üzerinde hiçbir etki oluşturmaz.",
                f"Sadece {yan} yapmak {hedef} sağlar.",
                f"{ana.capitalize()} tamamen gereksizdir.",
            ]
            acik = "'Yalnızca ... ile açıklanamaz' yargısı, o etkenin hiç işe yaramadığını değil tek başına yeterli olmadığını vurgular."
        elif mod == 1:
            cumle = f"'Bu çalışmada önceki yöntemlerden farklı olarak {ana} ihmal edilmemiş değildir.' (Örnek #{i + 1})"
            soru = f"{cumle} Altı çizili çift olumsuz ifadeye göre yazar {ana} hakkında ne söylemektedir?"
            dogru = f"Bu çalışmada {ana} önemsenmiş ve dikkate alınmıştır."
            sec = [
                dogru,
                f"Bu çalışmada {ana} tamamen terk edilmiştir.",
                f"Önceki yöntemlerin hepsi yanlış çıkmıştır.",
                f"{yan.capitalize()} tüm süreci bozmuştur.",
            ]
            acik = "Çift olumsuz dikkat tuzağı: 'ihmal edilmemiş değildir' = 'ihmal edilmiş / değil değildir' -> DİKKAT! 'İhmal edilmemiş' (olumlu: dikkate alınmış) + 'değildir' -> İHMAL EDİLMİŞTİR! O halde doğru yanıt ne olmalı?"
            # Cift olumsuzu hatasiz yazalim: "ihmal edilmemiş" degil "ihmal edilmiş değildir" -> yani ihmal edilmemiş (önemsenmiştir)!
            cumle = f"'Bu çalışmada {ana} konusunun ihmal edilmiş olmadığı kesinlikle görülmektedir.' (Örnek #{i + 1})"
            soru = f"{cumle} Bu cümledeki çift olumsuz ifadeye göre {ana} için hangisi doğrudur?"
            acik = "'İhmal edilmiş olmadığı' (-müş + değil = pozitif) ifadesi, o başlığın ihmal edilmeyip DİKKATE ALINDIĞINI ifade eder."
        else:
            cumle = f"'Öğrencilerin yarısından azı değil, neredeyse tamamına yakını {ana} sayesinde net artırdı.' (Örnek #{i + 1})"
            soru = f"{cumle} Bu cümlede 'kesinlikle ulaşılamaz' olan yorum hangisidir?"
            dogru = f"Öğrencilerin yalnızca küçük bir azınlığı {ana} ile net artırmıştır."
            sec = [
                dogru,
                f"Öğrencilerin büyük çoğunluğu {ana} ile gelişim sağlamıştır.",
                f"{ana.capitalize()} birçok öğrencide olumlu sonuç vermiştir.",
                f"Net artışı yaşayan öğrenci sayısı yarıdan fazladır.",
            ]
            acik = "'Yarısından azı değil, tamamına yakını' çoğunluğu ifade eder; 'küçük azınlık' şıkkı metne tamamen terstir."

        cikti.append(
            {
                "kategori": "Dikkat & Kök Tuzağı",
                "zorluk": "Orta",
                "xp": 20,
                "soru": soru,
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": acik,
            }
        )
    return cikti


def _strateji_3y1d_uret() -> list[dict]:
    cikti = []
    for i in range(25):
        d = 48 + (i % 10) * 3
        yanlis_tahmin = 3 + (i % 5) * 3  # 3, 6, 9, 12, 15 (her zaman 3'ün kati -> tam net dususu)
        guvenli_y = 3 + (i % 4)
        top_y = yanlis_tahmin + guvenli_y
        net_mevcut = round(d - (top_y / 3.0), 2)
        net_bos = round(d - (guvenli_y / 3.0), 2)
        kurtarilan = round(net_bos - net_mevcut, 2)
        sik_sayisi = 4 if i % 2 == 0 else 3
        dogru = f"Boş bırakmalı; çünkü bu {yanlis_tahmin} tahmin yanlışı +{kurtarilan:g} netini siliyor."
        sec = [
            dogru,
            f"Hepsini işaretlemeli; boş bırakınca puan düşer.",
            f"Yalnızca {yanlis_tahmin} net kazandırır.",
            "3 yanlış yalnızca 0.1 net götürür, önemsizdir.",
        ]
        cikti.append(
            {
                "kategori": "3Y=1D Strateji",
                "zorluk": "Kolay" if i < 12 else "Orta",
                "xp": 15 if i < 12 else 20,
                "soru": f"Strateji kontrolü (#{i + 1}): Bir LGS denemesinde {d} doğrusu olan öğrenci, hiçbir fikri olmadan {sik_sayisi} şık arasında kaldığı {yanlis_tahmin} soruyu tahminle işaretleyip hepsini yanlış yapıyor. Kaç net kaybetmiştir ve ne yapmalıydı?",
                "secenekler": sec,
                "dogru_index": 0,
                "tuzak_aciklama": f"3 yanlış 1 doğruyu (-0,33 net) götürdüğü için {yanlis_tahmin} rastgele yanlış tam {kurtarilan:g} neti sıfırlar! 2 şıkka inmiyorsa boş bırakılmalıdır.",
            }
        )
    return cikti


def mental_soru_havuzu_uret() -> list[dict]:
    """
    300+ benzersiz ve doğrulanmış MentalUP zihin/dikkat/tuzak sorusu döndürür.
    """
    tum = []
    tum.extend(_KLASIK_TUZAKLAR)
    tum.extend(_yuzde_ters_kose_uret())
    tum.extend(_orta_nokta_kayma_uret())
    tum.extend(_ortalama_hiz_uret())
    tum.extend(_bolme_ve_us_tuzagi_uret())
    tum.extend(_mantik_bulmacalari_uret())
    tum.extend(_sayi_oruntusu_uret())
    tum.extend(_fen_deney_tuzagi_uret())
    tum.extend(_turkce_dikkat_tuzagi_uret())
    tum.extend(_strateji_3y1d_uret())

    temiz = []
    gorulen = set()
    for idx, q in enumerate(tum, start=1):
        metin = (q.get("soru") or "").strip()
        if not metin or metin in gorulen:
            continue
        secenekler = list(q.get("secenekler") or [])
        if len(secenekler) != 4 or len(set(secenekler)) != 4:
            continue
        gorulen.add(metin)
        temiz.append(
            {
                "id": f"m{idx}",
                "kategori": q["kategori"],
                "zorluk": q["zorluk"],
                "xp": int(q["xp"]),
                "soru": metin,
                "secenekler": secenekler,
                "dogru_index": int(q["dogru_index"]),
                "tuzak_aciklama": q["tuzak_aciklama"],
            }
        )
    return temiz


MENTAL_SORU_HAVUZU: list[dict] = mental_soru_havuzu_uret()


def mental_havuz_ozeti() -> dict:
    kategoriler: dict[str, int] = {}
    for s in MENTAL_SORU_HAVUZU:
        kat = s["kategori"]
        kategoriler[kat] = kategoriler.get(kat, 0) + 1
    return {
        "toplam_soru": len(MENTAL_SORU_HAVUZU),
        "kategoriler": sorted(kategoriler.keys()),
        "kategori_sayilari": kategoriler,
    }


def rastgele_mental_tur_sec(adet: int = 15, kategori: str | None = None, seed: int | None = None) -> list[dict]:
    """
    300+ soruluk havuzdan rastgele `adet` soru seçer ve her sorunun seçeneklerini de
    bağımsız olarak karıştırarak (dogru_index güncellenmiş biçimde) döndürür.
    """
    rng = random.Random(seed) if seed is not None else _RNG
    hedef_adet = max(5, min(50, int(adet or 15)))
    kat_temiz = (kategori or "").strip()
    if kat_temiz and kat_temiz.upper() != "TUMU":
        havuz = [s for s in MENTAL_SORU_HAVUZU if s["kategori"] == kat_temiz]
        if not havuz:
            havuz = list(MENTAL_SORU_HAVUZU)
    else:
        havuz = list(MENTAL_SORU_HAVUZU)

    secilen = rng.sample(havuz, min(hedef_adet, len(havuz)))
    sonuc = []
    for s in secilen:
        dogru_metin = s["secenekler"][s["dogru_index"]]
        karisik_secenekler = list(s["secenekler"])
        rng.shuffle(karisik_secenekler)
        yeni_dogru_idx = karisik_secenekler.index(dogru_metin)
        sonuc.append(
            {
                "id": s["id"],
                "kategori": s["kategori"],
                "zorluk": s["zorluk"],
                "xp": s["xp"],
                "soru": s["soru"],
                "secenekler": karisik_secenekler,
                "dogru_index": yeni_dogru_idx,
                "tuzak_aciklama": s["tuzak_aciklama"],
            }
        )
    return sonuc
