"""
Tüm sınıf seviyeleri (LGS, Ara Sınıf 9–12, YKS) için 2 aşamalı, zaman bloklu
haftalık ders çalışma programı üreticisi:
- Her gün için çözülmesi gereken net soru sayısı ve dağılımı
- Çalışılması gereken saat aralığı ve zaman dilimleri
- Okul ders pekiştirme & ödev yapma zaman dilimi
- Günlük kitap okuma saati
- Haftada 4 gün deneme çözme günü (Salı, Perşembe, Cumartesi, Pazar)
"""

from __future__ import annotations

from konu_katalogu import KONU_KATALOGU
from mental_arena import LGS_STRES_ADIMLARI, mental_havuz_ozeti

_DERS_MAKS_SORU = {
    "LGS": {
        "Türkçe": 20.0,
        "Matematik": 20.0,
        "Fen Bilimleri": 20.0,
        "T.C. İnkılap Tarihi": 10.0,
        "İnkılap Tarihi": 10.0,
        "Din Kültürü": 10.0,
        "Din Kültürü ve Ahlak Bilgisi": 10.0,
        "Yabancı Dil": 10.0,
        "İngilizce": 10.0,
    },
    "TYT": {
        "Türkçe": 40.0,
        "Matematik": 40.0,
        "Tarih": 5.0,
        "Coğrafya": 5.0,
        "Felsefe": 5.0,
        "Din Kültürü": 5.0,
        "Fizik": 7.0,
        "Kimya": 7.0,
        "Biyoloji": 6.0,
    },
}


LGS_MENTAL_TESTLERI = [
    {
        "id": "m1",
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
        "tuzak_aciklama": "En klasik LGS yüzde tuzağı! 100 TL üzerinden düşün: +20% -> 120 TL olur. Sonra 120 TL'nin %20'si (24 TL) düşer -> 96 TL kalır. Sonuç %4 azalmadır.",
    },
    {
        "id": "m2",
        "kategori": "Dikkat & Kök Tuzağı",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "Cümlelerin hangisinde 'ulaşılamaz' veya 'çıkarılamaz' sorularında dikkat edilmesi gereken bir KESİNLİK tuzağı vardır? 'Bu deneyde bitkinin büyümesi yalnızca ışık rengine bağlı değildir.' cümlesinden hangisi KESİN çıkar?",
        "secenekler": [
            "Bitki kırmızı ışıkta hiç büyümez.",
            "Işık rengi bitki büyümesini hiç etkilemez.",
            "Bitkinin büyümesinde ışık rengi dışında da etkili etmenler vardır.",
            "Deneyde sadece yeşil ışık kullanılmıştır.",
        ],
        "dogru_index": 2,
        "tuzak_aciklama": "'Yalnızca ... bağlı değildir' ifadesi, o etkenin hiç rolü olmadığını söylemez; yanında başka etkenlerin de bulunduğunu kesinleştirir. Aceleyle A veya B'yi seçmek tuzaktır.",
    },
    {
        "id": "m3",
        "kategori": "Mantık & Muhakeme",
        "zorluk": "Zihin Zorlayan",
        "xp": 25,
        "soru": "Elif, Mert, Can ve Deniz tek sıra halinde koşmaktadır. Elif en önde değildir. Mert, Can'ın hemen arkasındadır. Deniz ise Mert'ten hemen sonradır. Bu dört arkadaşın sondan 2. sırasında kim vardır?",
        "secenekler": [
            "Elif",
            "Mert",
            "Can",
            "Deniz",
        ],
        "dogru_index": 1,
        "tuzak_aciklama": "Blok kur: Can -> Mert -> Deniz ardışık 3'lü bloktur. Elif en önde olamayacağına göre en arkada (4.) olmak zorundadır: 1.Can, 2.Mert, 3.Deniz, 4.Elif? Dur! Kontrol et: Elif en önde değilse Can en öne geçerse 1.Can, 2.Mert, 3.Deniz, 4.Elif olur — sondan 2. Deniz olur! Ama 'Elif en önde değildir' sadece Elif≠1 der; Can-Mert-Deniz 2-3-4 olursa 1. kim? 1 boş kalmaz, sadece Elif 4. olabilir. Bu durumda sıralama Can-Mert-Deniz-Elif ise sondan 2. Deniz'dir! Hemen dikkat et: doğru şık Deniz (D) mi, yoksa soruda başka dizilim var mı? Tek olası sıra 1.Can, 2.Mert, 3.Deniz, 4.Elif olduğundan sondan 1. Elif, sondan 2. Deniz'dir!",
    },
    {
        "id": "m4",
        "kategori": "Sayısal Ters Köşe",
        "zorluk": "Zihin Zorlayan",
        "xp": 25,
        "soru": "Bir telin sağ ucundan 24 cm'lik parça kesilip atılıyor. Kalan telin orta noktası ilk durumdaki orta noktaya göre ne kadar ve hangi yöne kayar?",
        "secenekler": [
            "24 cm sola kayar",
            "12 cm sola kayar",
            "12 cm sağa kayar",
            "6 cm sola kayar",
        ],
        "dogru_index": 1,
        "tuzak_aciklama": "Kural: Telin bir ucundan X cm kesilirse orta nokta kesilen miktarın YARISI kadar (X/2 = 12 cm) kesilmeyen TERS tarafa (sola) kayar. 24 cm diyenler yarıya bölmeyi unutur!",
    },
    {
        "id": "m5",
        "kategori": "Fen Deney Tuzağı",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "Aynı bezelye genotipine sahip melez (Aa × Aa) iki bezelyenin arka arkaya yaptığı ilk 3 tohumun tamamı baskın fenotipli çıkmıştır. 4. tohumun çekinik (aa) olma olasılığı yüzde kaçtır?",
        "secenekler": [
            "%75",
            "%50",
            "%25",
            "%100 (sıra çekiniğe gelmiştir)",
        ],
        "dogru_index": 2,
        "tuzak_aciklama": "Önceki çaprazlamalar sonraki doğumu etkilemez! Her çaprazlama bağımsız olaydır: Aa × Aa -> AA, Aa, Aa, aa olduğundan olasılık her seferinde %25'tir.",
    },
    {
        "id": "m6",
        "kategori": "Sayısal Ters Köşe",
        "zorluk": "Zihin Zorlayan",
        "xp": 25,
        "soru": "İşlem önceliği ve işaret tuzağı: (-2)⁴ - (-2⁴) + (-1)⁵ işleminin sonucu kaçtır?",
        "secenekler": [
            "-1",
            "1",
            "31",
            "-33",
        ],
        "dogru_index": 2,
        "tuzak_aciklama": "Parantez tuzağına dikkat! (-2)⁴ = +16'dır. Ancak (-2⁴) içinde üs parantezin içindedir, yani -(16) = -16 olur! Çıkarma ile 16 - (-16) + (-1) = 16 + 16 - 1 = 31 bulunur.",
    },
    {
        "id": "m7",
        "kategori": "3Y=1D Strateji",
        "zorluk": "Kolay",
        "xp": 15,
        "soru": "LGS Sayısal oturumunun bitimine 2 dakika kaldı. Matematikte 3 soruya hiç bakamadın ve şıkları hiçbir şekilde eleyemedin. Netini korumak için en doğru hamle nedir?",
        "secenekler": [
            "Boş kalmasın diye üçünü de C şıkkı işaretlemek",
            "Üçünü de rastgele farklı şıklar işaretlemek",
            "Bilmediğin 3 soruyu boş bırakıp çözdüğün 1 sorunun işlemini kontrol etmek",
            "En uzun şıkkı işaretleyip çıkmak",
        ],
        "dogru_index": 2,
        "tuzak_aciklama": "3Y=1D gerçeği: Rastgele işaretlenen 3 soruda 3 yanlış gelme olasılığı çok yüksektir ve 1 tam doğrunu (-1 net) siler! Hiç eleyemediğin soruyu boş bırakmak netini korur.",
    },
    {
        "id": "m8",
        "kategori": "Sayısal Ters Köşe",
        "zorluk": "Zihin Zorlayan",
        "xp": 25,
        "soru": "Bir araç A şehrinden B şehrine 60 km/sa sabit hızla gidip, hiç beklemeden aynı yoldan 40 km/sa sabit hızla geri dönüyor. Bu aracın gidiş-dönüş boyunca ortalama hızı kaç km/sa'tir?",
        "secenekler": [
            "50 km/sa",
            "48 km/sa",
            "45 km/sa",
            "52 km/sa",
        ],
        "dogru_index": 1,
        "tuzak_aciklama": "Aritmetik ortalama (60+40)/2 = 50 tuzağına düşme! Yolu 120 km al: Gidiş 2 saat, dönüş 3 saat -> toplam 240 km / 5 saat = 48 km/sa olur.",
    },
    {
        "id": "m9",
        "kategori": "Dikkat & Kök Tuzağı",
        "zorluk": "Kolay",
        "xp": 15,
        "soru": "Zihinsel odak testi: '30 sayısını yarıma bölüp 10 eklerseniz sonuç kaç olur?'",
        "secenekler": [
            "25",
            "70",
            "40",
            "15",
        ],
        "dogru_index": 1,
        "tuzak_aciklama": "Dikkat tuzağı! 'İkiye bölmek' değil 'YARIMA (0,5 veya 1/2'ye) bölmek' soruluyor! 30 ÷ (1/2) = 60 olur; 10 ekleyince cevap 70 çıkar.",
    },
    {
        "id": "m10",
        "kategori": "Fen Deney Tuzağı",
        "zorluk": "Orta",
        "xp": 20,
        "soru": "21 Haziran tarihinde Ankara'dan güneye doğru (Antalya'ya) giden bir öğrenci, öğle vakti aynı çubuğun gölge boyunu ve gündüz süresini ölçüyor. İkisi için ne gözlemler?",
        "secenekler": [
            "Gölge boyu artar, gündüz süresi uzar",
            "Gölge boyu azalır, gündüz süresi kısalır",
            "Gölge boyu azalır, gündüz süresi uzar",
            "İkisi de değişmez",
        ],
        "dogru_index": 1,
        "tuzak_aciklama": "21 Haziran'da Yengeç Dönencesi'ne (güneye) yaklaştıkça güneş ışınları daha dik gelir -> gölge boyu AZALIR! Ancak kuzeye gidildikçe gündüz uzadığı için güneye indikçe gündüz KISALIR!",
    },
]

# Sorunun mantik secenek indekslerini dogrula: m3 cevabi Deniz (index 3)
LGS_MENTAL_TESTLERI[2]["dogru_index"] = 3


def lgs_mental_paketi_olustur(
    yanlis_orani: float | None = None,
    ornek_dogru: float = 65.0,
    ornek_yanlis: float = 15.0,
    ornek_bos: float = 10.0,
) -> dict:
    """
    LGS öğrencisi için ders programına entegre edilecek:
    - Sınav stresi yönetimi kuralları
    - 3 Yanlış 1 Doğruyu Götürür interaktif net koruma simülatörü verisi
    - Oyunlaştırılmış MentalUP zihin & dikkat testleri paketini üretir.
    """
    y_oran = round(float(yanlis_orani), 1) if yanlis_orani is not None else round((ornek_yanlis / max(1.0, ornek_dogru + ornek_yanlis)) * 100.0, 1)
    net_mevcut = round(ornek_dogru - (ornek_yanlis / 3.0), 2)
    return {
        "stres_adimlari": LGS_STRES_ADIMLARI,
        "yanlis_kontrol": {
            "yanlis_orani": y_oran,
            "ornek_dogru": int(round(ornek_dogru)),
            "ornek_yanlis": int(round(ornek_yanlis)),
            "ornek_bos": int(round(ornek_bos)),
            "ornek_net": net_mevcut,
            "altin_kural": "2 şıkka kesin indiremediğin soruda tahmin yapma! LGS'de 3 yanlış, 1 doğruyu (-0,33 net) götürür.",
        },
        "toplam_havuz_soru": mental_havuz_ozeti()["toplam_soru"],
    }


def _blok(saat: str, baslik: str, tur: str, aciklama: str) -> dict:
    return {
        "saat": saat,
        "baslik": baslik,
        "tur": tur,  # okul | eksik | deneme | soru | okuma | mola
        "aciklama": aciklama,
    }


def _gun_yapisi(
    gun: str,
    odak: str,
    detay: str,
    asama: str,
    deneme_gunu: bool,
    deneme_turu: str,
    soru_hedefi: int,
    soru_dagilimi: str,
    saat_araligi: str,
    okul_odev_saati: str,
    kitap_okuma_saati: str,
    zaman_bloklari: list[dict],
) -> dict:
    return {
        "gun": gun,
        "odak": odak,
        "detay": detay,
        "asama": asama,
        "deneme_gunu": deneme_gunu,
        "deneme_turu": deneme_turu,
        "soru_hedefi": soru_hedefi,
        "soru_dagilimi": soru_dagilimi,
        "saat_araligi": saat_araligi,
        "okul_odev_saati": okul_odev_saati,
        "kitap_okuma_saati": kitap_okuma_saati,
        "zaman_bloklari": zaman_bloklari,
    }


def _grup_sec(alan):
    if "Teknik" in alan or "Mühendislik" in alan or "Sağlık" in alan or "Sayısal" in alan:
        return "SAYISAL"
    if "Ekonomi" in alan or "Yönetim" in alan or "Sosyal" in alan or "Eşit" in alan:
        return "ESIT_AGIRLIK"
    return "SOZEL_GENEL"


def seviye_belirle(seviye_param=None, puan=None):
    if seviye_param in ("temel", "gelisen", "zirve"):
        return seviye_param
    if puan is not None:
        try:
            puan_val = float(puan)
            if puan_val > 100.0:
                if puan_val < 310.0:
                    return "temel"
                if puan_val < 410.0:
                    return "gelisen"
                return "zirve"
            if puan_val < 45:
                return "temel"
            if puan_val < 75:
                return "gelisen"
            return "zirve"
        except (TypeError, ValueError):
            pass
    return "gelisen"


def _katalog_konularini_getir(ogrenci_turu: str, ders_adi: str, limit: int = 2) -> list[str]:
    tur = "LGS" if ogrenci_turu == "LGS" else "TYT"
    katalog = KONU_KATALOGU.get(tur, {})
    aday_ders = ders_adi
    if aday_ders not in katalog:
        low = ders_adi.lower()
        for k in katalog:
            if low in k.lower() or k.lower() in low:
                aday_ders = k
                break
        if aday_ders not in katalog and ("ingiliz" in low or "yabanc" in low):
            aday_ders = "Yabancı Dil" if "Yabancı Dil" in katalog else aday_ders
        if aday_ders not in katalog and "din" in low:
            aday_ders = "Din Kültürü" if "Din Kültürü" in katalog else aday_ders
    deger = katalog.get(aday_ders)
    if deger is None and tur != "LGS":
        deger = KONU_KATALOGU.get("AYT", {}).get(ders_adi)
    if isinstance(deger, dict):
        return list(deger.keys())[:limit]
    if isinstance(deger, (list, tuple)):
        return [str(x) for x in deger[:limit]]
    return []


def zayif_ve_dusus_derslerini_birlestir(
    ogrenci_turu: str,
    zayif_dersler=None,
    zayif_gecmisi=None,
    ders_trendleri=None,
    konu_eksikleri=None,
) -> list[dict]:
    """
    Tek bir son denemeye sıkışmadan; öğrencinin tüm denemelerindeki zayıf ders
    kayıtlarını, düşüş gösteren / yüksek yanlışlı ders trendlerini ve konu eksiklerini
    birleştirerek öncelikli ders + konu listesi oluşturur.
    """
    tur_up = "LGS" if (ogrenci_turu or "").upper() == "LGS" else "TYT"
    maks_harita = _DERS_MAKS_SORU.get(tur_up, {})
    ders_kayit: dict[str, dict] = {}

    def _ders_satiri(ders_adi: str) -> dict:
        key = ders_adi.strip().lower()
        if key not in ders_kayit:
            ders_kayit[key] = {
                "ders_adi": ders_adi.strip(),
                "tekrar_sayisi": 0,
                "durum_etiketi": "Zayıf Alan",
                "durum_kod": "ZAYIF",
                "degisim": None,
                "egim": None,
                "son_net": None,
                "ort_net": None,
                "yanlis_orani": None,
                "nedenler": [],
                "konular": [],
                "oncelik_puani": 0.0,
            }
        return ders_kayit[key]

    def _ekle_metinden(metin: str, agirlik: float):
        for p in [x.strip() for x in str(metin or "").split(",") if x.strip()]:
            d_adi = p
            k_adi = None
            if "(" in p and p.endswith(")"):
                d_adi = p[: p.index("(")].strip()
                k_adi = p[p.index("(") + 1 : -1].strip()
            if not d_adi:
                continue
            satir = _ders_satiri(d_adi)
            satir["tekrar_sayisi"] += 1
            satir["oncelik_puani"] += agirlik
            if k_adi and k_adi not in satir["konular"]:
                satir["konular"].append(k_adi)

    for idx, z_metin in enumerate(zayif_gecmisi or []):
        _ekle_metinden(z_metin, 12.0 if idx == 0 else 6.0)
    if zayif_dersler and not zayif_gecmisi:
        _ekle_metinden(zayif_dersler, 12.0)

    for tr in ders_trendleri or []:
        d_adi = (tr.get("ders_adi") or "").strip()
        if not d_adi:
            continue
        maks = maks_harita.get(d_adi, 20.0)
        son_net = float(tr.get("son_net") or 0.0)
        ort_net = float(tr.get("ort_net") or 0.0)
        degisim = float(tr.get("degisim") or 0.0)
        egim = float(tr.get("egim") or 0.0)
        yanlis_orani = float(tr.get("yanlis_orani") or 0.0)
        durum_str = str(tr.get("durum") or "")
        basari_yuzde = (ort_net / max(1.0, maks)) * 100.0

        dususte_mi = (
            "Düşüş" in durum_str
            or degisim < -0.25
            or (egim < -0.02 and degisim <= 0)
        )
        dusuk_performans = (
            basari_yuzde < 60.0
            or (yanlis_orani >= 35.0 and basari_yuzde < 75.0)
            or (egim < -0.02 and basari_yuzde < 70.0)
        )
        kayitli_zayif = d_adi.lower() in ders_kayit

        if dususte_mi or dusuk_performans or kayitli_zayif:
            satir = _ders_satiri(d_adi)
            satir["degisim"] = round(degisim, 2)
            satir["egim"] = round(egim, 3)
            satir["son_net"] = round(son_net, 2)
            satir["ort_net"] = round(ort_net, 2)
            satir["yanlis_orani"] = round(yanlis_orani, 1)

            if dususte_mi:
                satir["durum_kod"] = "DUSUS"
                satir["durum_etiketi"] = "📉 Düşüşte"
                satir["oncelik_puani"] += 30.0 + abs(degisim) * 2.0
                satir["nedenler"].append(f"Değişim: {degisim:+.2f} net")
            elif satir["tekrar_sayisi"] >= 2:
                satir["durum_kod"] = "SIK_ZAYIF"
                satir["durum_etiketi"] = f"🔁 {satir['tekrar_sayisi']} Denemede Zayıf"
                satir["oncelik_puani"] += 20.0
            elif dusuk_performans:
                satir["durum_kod"] = "DUSUK_NET"
                satir["durum_etiketi"] = "⚠️ Düşük Net / Yüksek Yanlış"
                satir["oncelik_puani"] += 15.0 + max(0.0, 65.0 - basari_yuzde) * 0.4

            satir["nedenler"].append(f"Ort: {ort_net:.2f}/{int(maks)} net")
            if yanlis_orani > 0:
                satir["nedenler"].append(f"Yanlış: %{yanlis_orani:.1f}")

    for k in konu_eksikleri or []:
        d_adi = (k.get("ders_adi") or "").strip()
        k_adi = (k.get("konu_adi") or "").strip()
        if not d_adi or not k_adi:
            continue
        satir = _ders_satiri(d_adi)
        satir["oncelik_puani"] += 18.0
        if k_adi not in satir["konular"]:
            satir["konular"].append(k_adi)

    sonuc = []
    for satir in ders_kayit.values():
        if satir["tekrar_sayisi"] > 0 and f"{satir['tekrar_sayisi']} denemede" not in " ".join(satir["nedenler"]):
            satir["nedenler"].append(f"{satir['tekrar_sayisi']} denemede zayıf")
        if not satir["konular"]:
            satir["konular"] = _katalog_konularini_getir(ogrenci_turu, satir["ders_adi"], limit=2)
        satir["metrik_ozeti"] = " • ".join(satir["nedenler"]) if satir["nedenler"] else "Son deneme analizi"
        sonuc.append(satir)

    sonuc.sort(key=lambda x: x["oncelik_puani"], reverse=True)
    return sonuc


def _eksik_plani_olustur(
    ogrenci_turu,
    zayif_dersler=None,
    konu_eksikleri=None,
    zayif_ozet_listesi=None,
):
    """
    1. Aşama: Öğrencinin deneme sınavlarındaki tüm zayıf/düşüş derslerinden ve
    konu eksikliklerinden 'Konu Tekrarı -> Test Çözümü' plan maddeleri üretir.
    """
    plan = []
    gorulen = set()
    planlanan_dersler = set()

    for k in konu_eksikleri or []:
        ders = (k.get("ders_adi") or "").strip()
        konu = (k.get("konu_adi") or "").strip()
        if not ders or not konu:
            continue
        anahtar = (ders.lower(), konu.lower())
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        planlanan_dersler.add(ders.lower())
        yanlis = int(float(k.get("yanlis") or 0))
        bos = int(float(k.get("bos") or 0))
        plan.append(
            {
                "ders_adi": ders,
                "konu_adi": konu,
                "durum": f"Yanlış: {yanlis}" + (f" / Boş: {bos}" if bos > 0 else ""),
                "adim_1": f"'{konu}' konu özetini, şemasını ve çözümlü örneği tekrar et.",
                "adim_2": "Kolaydan zora 50 soruluk tekrarsız konu testinden en az 30–50 soru çöz ve yanlışları işaretle.",
            }
        )
        if len(plan) >= 6:
            break

    # Konu tablosunda olmayan ancak deneme geçmişinde düşüşte/zayıf çıkan tüm dersleri de ekle
    for oz in zayif_ozet_listesi or []:
        d_adi = (oz.get("ders_adi") or "").strip()
        if not d_adi or d_adi.lower() in planlanan_dersler:
            continue
        planlanan_dersler.add(d_adi.lower())
        konular = oz.get("konular") or []
        konu_baslik = ", ".join(konular[:2]) if konular else "Öncelikli Konular"
        plan.append(
            {
                "ders_adi": d_adi,
                "konu_adi": konu_baslik,
                "durum": f"{oz.get('durum_etiketi', 'Zayıf Alan')} ({oz.get('metrik_ozeti', '')})".strip(),
                "adim_1": f"{d_adi} dersinde ({konu_baslik}) kısa konu tekrarını ve hatalı soru tiplerini çalış.",
                "adim_2": f"{d_adi} üzerinden 40–50 soruluk pekiştirme testi çöz ve yanlış analizini tamamla.",
            }
        )
        if len(plan) >= 8:
            break

    if not plan and zayif_dersler:
        parcalar = [p.strip() for p in str(zayif_dersler).split(",") if p.strip()]
        for p in parcalar[:6]:
            ders_adi = p
            konu_adi = None
            if "(" in p and p.endswith(")"):
                ders_adi = p[: p.index("(")].strip()
                konu_adi = p[p.index("(") + 1 : -1].strip()
            plan.append(
                {
                    "ders_adi": ders_adi,
                    "konu_adi": konu_adi or "Zayıf Konular",
                    "durum": "Son Deneme Zayıf Alan",
                    "adim_1": f"{ders_adi} dersinde yanlış yaptığın başlıkların kısa konu tekrarını ve şemasını çalış.",
                    "adim_2": f"{ders_adi} üzerinden 40–50 soruluk pekiştirme testi çöz ve hata analizi yap.",
                }
            )

    if not plan:
        ornek_ders = "Fen Bilimleri" if ogrenci_turu == "LGS" else "Matematik"
        ornek_konu = "Genotip ve Fenotip (Kalıtım)" if ogrenci_turu == "LGS" else "Temel Eksik Konular"
        plan.append(
            {
                "ders_adi": ornek_ders,
                "konu_adi": ornek_konu,
                "durum": "Başlangıç Tarama Önerisi",
                "adim_1": "Önce bir deneme veya tarama testi girerek eksik ders ve konularını belirle.",
                "adim_2": "Tespit edilen her eksik konu için önce konu özetini tekrar edip hemen ardından konu testi çöz.",
            }
        )

    return plan


def _soru_hedefi_hesapla(
    tur: str,
    seviye: str,
    deneme_gunu: bool,
    hafta_sonu: bool,
    strateji_carpan: float = 1.0,
) -> int:
    bazlar = {
        "LGS": {"normal": 95, "deneme_ici": 115, "deneme_sonu": 130},
        "ARA": {"normal": 75, "deneme_ici": 95, "deneme_sonu": 115},
        "YKS": {"normal": 125, "deneme_ici": 150, "deneme_sonu": 170},
    }
    sec = bazlar.get(tur, bazlar["YKS"])
    if hafta_sonu:
        baz = sec["deneme_sonu"]
    elif deneme_gunu:
        baz = sec["deneme_ici"]
    else:
        baz = sec["normal"]

    carpan = {"temel": 0.85, "gelisen": 1.0, "zirve": 1.15}.get(seviye, 1.0) * float(strateji_carpan or 1.0)
    yuvarla = int(round((baz * carpan) / 5.0) * 5)
    return max(60, yuvarla)


def _alan_ders_etiketleri(tur: str, grup: str) -> dict[str, str]:
    if tur == "LGS":
        return {
            "ana_1": "Matematik & Fen Bilimleri",
            "ana_2": "Türkçe, İnkılap, Din & İngilizce",
            "deneme_ici_1": "Sayısal Mini Deneme (40 Soru: Mat 20 + Fen 20)",
            "deneme_ici_2": "Sözel Mini Deneme (50 Soru: Türkçe 20 + İnk 10 + Din 10 + İng 10)",
            "deneme_sonu_1": "LGS Tam Genel Deneme (90 Soru: Sözel + Sayısal)",
            "deneme_sonu_2": "LGS Karma Prova Denemesi (90 Soru • Zorluk Provası)",
        }
    if tur == "ARA":
        if grup == "SAYISAL":
            return {
                "ana_1": "Matematik, Fizik & Kimya",
                "ana_2": "Biyoloji, Türk Dili ve Edebiyatı",
                "deneme_ici_1": "Ara Sınıf Matematik + Fen Tarama Testi (50 Soru)",
                "deneme_ici_2": "Ara Sınıf Türkçe/Edebiyat + Ortak Branş Denemesi (45 Soru)",
                "deneme_sonu_1": "Sınıf Düzeyi SDS / STS Genel Denemesi",
                "deneme_sonu_2": "TYT Hazırlık + 9–11 Karma Değerlendirme Provası",
            }
        if grup == "ESIT_AGIRLIK":
            return {
                "ana_1": "Matematik & Türk Dili ve Edebiyatı",
                "ana_2": "Tarih, Coğrafya & Felsefe",
                "deneme_ici_1": "Ara Sınıf Matematik + Edebiyat Tarama Testi (50 Soru)",
                "deneme_ici_2": "Tarih–Coğrafya Sosyal Tarama Denemesi (40 Soru)",
                "deneme_sonu_1": "Sınıf Düzeyi SDS / STS Genel Denemesi",
                "deneme_sonu_2": "TYT Hazırlık + Eşit Ağırlık Karma Provası",
            }
        return {
            "ana_1": "Türk Dili ve Edebiyatı & Paragraf",
            "ana_2": "Tarih, Coğrafya, Felsefe & Din Kültürü",
            "deneme_ici_1": "Ara Sınıf Edebiyat + Sözel Tarama Testi (50 Soru)",
            "deneme_ici_2": "Sosyal Bilimler + Yabancı Dil Branş Denemesi (45 Soru)",
            "deneme_sonu_1": "Sınıf Düzeyi SDS / STS Genel Denemesi",
            "deneme_sonu_2": "TYT Hazırlık + Sözel Karma Değerlendirme Provası",
        }
    if grup == "SAYISAL":
        return {
            "ana_1": "Matematik, Geometri & Fizik",
            "ana_2": "Kimya, Biyoloji & Türkçe Paragraf",
            "deneme_ici_1": "TYT Matematik + Fen Branş Denemesi (60 Soru)",
            "deneme_ici_2": "AYT Sayısal Alan Denemesi / Karma Tarama (60 Soru)",
            "deneme_sonu_1": "Tam Kapsamlı TYT Genel Denemesi (120 Soru)",
            "deneme_sonu_2": "AYT Sayısal Tam Deneme (80 Soru) + Yanlış Tekrarı",
        }
    if grup == "ESIT_AGIRLIK":
        return {
            "ana_1": "Matematik, Geometri & Türkçe",
            "ana_2": "Edebiyat, Tarih & Coğrafya",
            "deneme_ici_1": "TYT Türkçe + Matematik Branş Denemesi (60 Soru)",
            "deneme_ici_2": "AYT Edebiyat–Sosyal 1 Denemesi (40 Soru)",
            "deneme_sonu_1": "Tam Kapsamlı TYT Genel Denemesi (120 Soru)",
            "deneme_sonu_2": "AYT Eşit Ağırlık Tam Deneme (80 Soru) + Hata Analizi",
        }
    return {
        "ana_1": "Türkçe, Edebiyat & Paragraf",
        "ana_2": "Tarih, Coğrafya, Felsefe & Din Kültürü",
        "deneme_ici_1": "TYT Türkçe + Sosyal Branş Denemesi (60 Soru)",
        "deneme_ici_2": "AYT Edebiyat + Sosyal 1–2 Karma Denemesi (60 Soru)",
        "deneme_sonu_1": "Tam Kapsamlı TYT Genel Denemesi (120 Soru)",
        "deneme_sonu_2": "AYT Sözel Tam Deneme (80 Soru) + Hata Analizi",
    }


def _haftalik_gunleri_olustur(
    tur: str,
    grup: str,
    seviye: str,
    eksik_plani: list[dict],
    strateji_carpan: float = 1.0,
) -> list[dict]:
    """
    7 günlük eksiksiz program kurar:
    - Haftada 4 gün Deneme Günü: Salı (1/4), Perşembe (2/4), Cumartesi (3/4), Pazar (4/4)
    - Her gün: Okul Ders Pekiştirme & Ödev + Çalışma Saat Aralığı + Soru Hedefi + Kitap Okuma Saati
    """
    etiketler = _alan_ders_etiketleri(tur, grup)
    kademe_ad = "LGS" if tur == "LGS" else ("Ara Sınıf (9–12)" if tur == "ARA" else "YKS")

    def eksik_metin(idx: int) -> tuple[str, str]:
        if idx < len(eksik_plani):
            it = eksik_plani[idx]
            return (
                f"{it['ders_adi']} — {it['konu_adi']}",
                f"{it['adim_1']} Ardından {it['adim_2']}",
            )
        if eksik_plani:
            it = eksik_plani[idx % len(eksik_plani)]
            return (
                f"{it['ders_adi']} ({it['konu_adi']}) Tekrar & Karma Pekiştirme",
                f"Kayıtlı zayıf konu '{it['konu_adi']}' için harmanlanmış testten yeni sorular çöz.",
            )
        return (
            f"{kademe_ad} Öncelikli Konu Tekrarı",
            "Günün derslerinden belirlediğin eksik başlığın özetini çıkarıp tekrarsız konu testi çöz.",
        )

    e0_bas, e0_det = eksik_metin(0)
    e1_bas, e1_det = eksik_metin(1)
    e2_bas, e2_det = eksik_metin(2)

    gunler: list[dict] = []

    # ---- 1. PAZARTESİ (Eksik Kapatma + Okul/Ödev + Soru + Okuma) ----
    s_pzt = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=False, hafta_sonu=False, strateji_carpan=strateji_carpan)
    e_pzt = 40 if tur != "ARA" else 30
    k_pzt = s_pzt - e_pzt
    gunler.append(
        _gun_yapisi(
            gun="Pazartesi",
            odak=f"1. Öncelik Eksik & Okul Pekiştirme ({e0_bas})",
            detay=(
                f"Okul ders tekrarı ve ödevlerin hemen ardından 1. sıradaki eksik konu ({e0_bas}) tamamlanır; "
                f"kalan sürede {etiketler['ana_1']} derslerinden soru çözülüp kitap okuma ile gün kapatılır."
            ),
            asama="1. Öncelik: Eksik & Test",
            deneme_gunu=False,
            deneme_turu="",
            soru_hedefi=s_pzt,
            soru_dagilimi=f"{e_pzt} Soru Eksik Konu Testi + {k_pzt} Soru ({etiketler['ana_1']})",
            saat_araligi="15:45 – 21:35",
            okul_odev_saati="15:45 – 17:00 (75 dk)",
            kitap_okuma_saati="21:00 – 21:35 (35 dk)",
            zaman_bloklari=[
                _blok("15:45 – 17:00", "Okul Ders Pekiştirme & Ödev Yapma", "okul", "Günün okul derslerini defter/notlardan tekrar et ve verilen ödevleri bitir."),
                _blok("17:00 – 17:20", "Dinlenme Molası", "mola", "Kısa ara, su/atıştırmalık ve göz dinlendirme."),
                _blok("17:20 – 18:50", f"Eksik Konu Tekrarı & Test ({e0_bas})", "eksik", f"{e0_det} ({e_pzt} soru)"),
                _blok("18:50 – 19:45", "Akşam Yemeği & Dinlenme", "mola", "Aile ile yemek ve zihinsel mola."),
                _blok("19:45 – 21:00", f"Soru Çözüm Bloğu ({etiketler['ana_1']})", "soru", f"Kolaydan zora kademeli {k_pzt} soru çöz ve yanlışları işaretle."),
                _blok("21:00 – 21:35", "Kitap Okuma Saati", "okuma", "35 dakika kesintisiz kitap okuma (paragraf okuma hızı ve odak geliştirme)."),
            ],
        )
    )

    # ---- 2. SALI (DENEME GÜNÜ 1/4 + Okul/Ödev + Analiz + Okuma) ----
    s_sal = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=False, strateji_carpan=strateji_carpan)
    d_sal = 40 if tur == "LGS" else 60
    k_sal = max(25, s_sal - d_sal)
    gunler.append(
        _gun_yapisi(
            gun="Salı",
            odak=f"Deneme Günü (1/4): {etiketler['deneme_ici_1']}",
            detay=(
                f"Okul ders pekiştirmesi sonrası haftanın 1. deneme oturumu uygulanır; "
                f"ardından yanlış/boş çıkan sorular için '{e1_bas}' tekrar edilerek eksik giderilir."
            ),
            asama="Deneme Günü (1/4)",
            deneme_gunu=True,
            deneme_turu=etiketler["deneme_ici_1"],
            soru_hedefi=s_sal,
            soru_dagilimi=f"{d_sal} Soru Deneme Oturumu + {k_sal} Soru Hata Analizi & Eksik Testi",
            saat_araligi="15:45 – 21:35",
            okul_odev_saati="15:45 – 17:00 (75 dk)",
            kitap_okuma_saati="21:00 – 21:35 (35 dk)",
            zaman_bloklari=[
                _blok("15:45 – 17:00", "Okul Ders Pekiştirme & Ödev Yapma", "okul", "Salı günü işlenen konuların özeti ve okul ödevlerinin tamamlanması."),
                _blok("17:00 – 17:20", "Dinlenme Molası", "mola", "Deneme öncesi 4-4-4 nefes ve stres sıfırlama."),
                _blok("17:20 – 18:50", f"DENEME 1/4: {etiketler['deneme_ici_1']}", "deneme", f"Süre tutarak {d_sal} soruluk deneme çöz; 60 sn turlama ve 2 şıkka inmeyeni boş bırakma kuralını uygula."),
                _blok("18:50 – 19:45", "Akşam Yemeği & Dinlenme", "mola", "Zihinsel toparlanma."),
                _blok("19:45 – 21:00", f"Deneme Analizi & Eksik Test ({e1_bas})", "eksik", f"Yanlışların konu özetini oku; {k_sal} soruluk pekiştirme testi çöz."),
                _blok("21:00 – 21:35", "Kitap Okuma Saati", "okuma", "35 dakika kesintisiz kitap okuma."),
            ],
        )
    )

    # ---- 3. ÇARŞAMBA (Eksik Kapatma + Okul/Ödev + Sözel/Karma Soru + Okuma) ----
    s_car = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=False, hafta_sonu=False, strateji_carpan=strateji_carpan)
    e_car = 40 if tur != "ARA" else 30
    k_car = s_car - e_car
    gunler.append(
        _gun_yapisi(
            gun="Çarşamba",
            odak=f"Eksik Kapatma & Sözel Pekiştirme ({e2_bas})",
            detay=(
                f"Okul dersleri pekiştirildikten sonra 3. eksik konu ({e2_bas}) ile Pazartesi–Salı yanlışlarının "
                f"tekrarı yapılır; {etiketler['ana_2']} alanından soru çözülür."
            ),
            asama="1. Öncelik: Eksik & Test",
            deneme_gunu=False,
            deneme_turu="",
            soru_hedefi=s_car,
            soru_dagilimi=f"{e_car} Soru Eksik/Harmanlanmış Test + {k_car} Soru ({etiketler['ana_2']})",
            saat_araligi="15:45 – 21:35",
            okul_odev_saati="15:45 – 17:00 (75 dk)",
            kitap_okuma_saati="21:00 – 21:35 (35 dk)",
            zaman_bloklari=[
                _blok("15:45 – 17:00", "Okul Ders Pekiştirme & Ödev Yapma", "okul", "Günün okul ders notlarını gözden geçir ve ödevleri tamamla."),
                _blok("17:00 – 17:20", "Dinlenme Molası", "mola", "Kısa ara."),
                _blok("17:20 – 18:50", f"Eksik Giderme & Harmanlanmış Test ({e2_bas})", "eksik", f"{e2_det} ({e_car} soru)"),
                _blok("18:50 – 19:45", "Akşam Yemeği & Dinlenme", "mola", "Yemek ve mola."),
                _blok("19:45 – 21:00", f"Soru Çözüm Bloğu ({etiketler['ana_2']})", "soru", f"Paragraf / sözel muhakeme ağırlıklı {k_car} soru çöz."),
                _blok("21:00 – 21:35", "Kitap Okuma Saati", "okuma", "35 dakika kesintisiz kitap okuma."),
            ],
        )
    )

    # ---- 4. PERŞEMBE (DENEME GÜNÜ 2/4 + Okul/Ödev + Analiz + Okuma) ----
    s_per = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=False, strateji_carpan=strateji_carpan)
    d_per = 50 if tur == "LGS" else 60
    k_per = max(25, s_per - d_per)
    gunler.append(
        _gun_yapisi(
            gun="Perşembe",
            odak=f"Deneme Günü (2/4): {etiketler['deneme_ici_2']}",
            detay=(
                f"Haftanın 2. deneme günüdür. Okul ödevleri sonrası {etiketler['deneme_ici_2']} "
                f"uygulanır, ardından çıkan yanlışlar sistemdeki konu tekrarlarıyla anında kapatılır."
            ),
            asama="Deneme Günü (2/4)",
            deneme_gunu=True,
            deneme_turu=etiketler["deneme_ici_2"],
            soru_hedefi=s_per,
            soru_dagilimi=f"{d_per} Soru Deneme Oturumu + {k_per} Soru Konu Tekrarı & Karma Test",
            saat_araligi="15:45 – 21:35",
            okul_odev_saati="15:45 – 17:00 (75 dk)",
            kitap_okuma_saati="21:00 – 21:35 (35 dk)",
            zaman_bloklari=[
                _blok("15:45 – 17:00", "Okul Ders Pekiştirme & Ödev Yapma", "okul", "Okul ders tekrarı ve günlük ödev kontrolü."),
                _blok("17:00 – 17:20", "Dinlenme Molası", "mola", "Deneme öncesi hazırlık."),
                _blok("17:20 – 18:50", f"DENEME 2/4: {etiketler['deneme_ici_2']}", "deneme", f"Süreli {d_per} soruluk deneme çözümü."),
                _blok("18:50 – 19:45", "Akşam Yemeği & Dinlenme", "mola", "Akşam molası."),
                _blok("19:45 – 21:00", "Deneme Yanlış Analizi & Ek Soru Çözümü", "soru", f"Yanlışları hata defterine geçir ve eksikten {k_per} soru çöz."),
                _blok("21:00 – 21:35", "Kitap Okuma Saati", "okuma", "35 dakika kesintisiz kitap okuma."),
            ],
        )
    )

    # ---- 5. CUMA (Hafta İçi Genel Pekiştirme & Ödev Tamamlama + Okuma) ----
    s_cum = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=False, hafta_sonu=False, strateji_carpan=strateji_carpan)
    e_cum = s_cum // 2
    k_cum = s_cum - e_cum
    gunler.append(
        _gun_yapisi(
            gun="Cuma",
            odak=f"Haftalık Okul Pekiştirme & Karma Soru ({etiketler['ana_1']})",
            detay=(
                "Hafta sonu genel denemeleri öncesi okul derslerinin tüm haftalık ödevleri kapatılır; "
                "eksik konuların kısa şemaları gözden geçirilerek karma soru bankasından test çözülür."
            ),
            asama="2. Aşama: Genel Çalışma",
            deneme_gunu=False,
            deneme_turu="",
            soru_hedefi=s_cum,
            soru_dagilimi=f"{e_cum} Soru ({etiketler['ana_1']}) + {k_cum} Soru ({etiketler['ana_2']})",
            saat_araligi="15:45 – 21:35",
            okul_odev_saati="15:45 – 17:10 (85 dk)",
            kitap_okuma_saati="21:00 – 21:35 (35 dk)",
            zaman_bloklari=[
                _blok("15:45 – 17:10", "Okul Ders Pekiştirme & Haftalık Ödev Kapatma", "okul", "Hafta boyunca verilen okul ödevlerinin tamamlanması ve defter tekrarı."),
                _blok("17:10 – 17:30", "Dinlenme Molası", "mola", "Kısa ara."),
                _blok("17:30 – 18:55", f"Karma Pekiştirme ({etiketler['ana_1']})", "soru", f"Zorluk basamaklı {e_cum} soru çözümü."),
                _blok("18:55 – 19:45", "Akşam Yemeği & Dinlenme", "mola", "Yemek ve mola."),
                _blok("19:45 – 21:00", f"Genel Tekrar & Test ({etiketler['ana_2']})", "soru", f"Paragraf + genel tekrar ağırlıklı {k_cum} soru çöz."),
                _blok("21:00 – 21:35", "Kitap Okuma Saati", "okuma", "35 dakika kesintisiz kitap okuma."),
            ],
        )
    )

    # ---- 6. CUMARTESİ (DENEME GÜNÜ 3/4: Tam Kapsamlı Genel Deneme + Analiz + Okul/Ödev + Okuma) ----
    s_cmt = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=True, strateji_carpan=strateji_carpan)
    d_cmt = 90 if tur == "LGS" else 120
    k_cmt = max(25, s_cmt - d_cmt)
    gunler.append(
        _gun_yapisi(
            gun="Cumartesi",
            odak=f"Deneme Günü (3/4): {etiketler['deneme_sonu_1']}",
            detay=(
                f"Sabah gerçek sınav saatinde tam kapsamlı deneme ({d_cmt} soru) çözülür ve optiği sisteme yüklenir. "
                f"Öğleden sonra deneme konu analizi, okul ödev pekiştirmesi ve yeni eksik testleri uygulanır."
            ),
            asama="Deneme Günü (3/4)",
            deneme_gunu=True,
            deneme_turu=etiketler["deneme_sonu_1"],
            soru_hedefi=s_cmt,
            soru_dagilimi=f"{d_cmt} Soru Tam Deneme + {k_cmt} Soru Yanlış Konu Testi",
            saat_araligi="09:30 – 21:15 (Planlı Bloklar)",
            okul_odev_saati="14:45 – 16:00 (75 dk)",
            kitap_okuma_saati="20:30 – 21:15 (45 dk)",
            zaman_bloklari=[
                _blok("09:30 – 12:00", f"DENEME 3/4: {etiketler['deneme_sonu_1']}", "deneme", f"Gerçek sınav kurallarıyla {d_cmt} soruyu çöz; 3Y=1D kuralıyla tahmin yanlışı yapma ve turlama tekniği kullan."),
                _blok("12:00 – 13:00", "Öğle Yemeği & Dinlenme", "mola", "Uzun sınav molası."),
                _blok("13:00 – 14:30", "Deneme Optik Okuma & Konu Eksik Analizi", "eksik", f"Yanlış/boş çıkan konulardan konu özeti + {k_cmt} soruluk telafi testi çöz."),
                _blok("14:45 – 16:00", "Okul Ders Pekiştirme, Proje & Ödev Zamanı", "okul", "Okul derslerinin haftalık genel tekrarı, yazılı hazırlığı ve ödevler."),
                _blok("20:30 – 21:15", "Kitap Okuma Saati", "okuma", "45 dakika kitap okuma ile günü dinlendirerek tamamla."),
            ],
        )
    )

    # ---- 7. PAZAR (DENEME GÜNÜ 4/4: İkinci Deneme Provası + Yanlış Defteri + Okul Hazırlık + Okuma) ----
    s_paz = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=True, strateji_carpan=strateji_carpan)
    d_paz = 90 if tur == "LGS" else 80
    k_paz = max(30, s_paz - d_paz)
    gunler.append(
        _gun_yapisi(
            gun="Pazar",
            odak=f"Deneme Günü (4/4): {etiketler['deneme_sonu_2']}",
            detay=(
                f"Haftanın 4. ve son deneme günüdür. Sabah {etiketler['deneme_sonu_2']} uygulanır; "
                "öğleden sonra haftalık yanlış defteri taranır, Pazartesi okul ders hazırlığı yapılır ve dinlenmeye geçilir."
            ),
            asama="Deneme Günü (4/4)",
            deneme_gunu=True,
            deneme_turu=etiketler["deneme_sonu_2"],
            soru_hedefi=s_paz,
            soru_dagilimi=f"{d_paz} Soru Alan/Prova Denemesi + {k_paz} Soru Haftalık Yanlış Tekrarı",
            saat_araligi="09:30 – 21:15 (Planlı Bloklar)",
            okul_odev_saati="14:45 – 16:00 (75 dk)",
            kitap_okuma_saati="20:30 – 21:15 (45 dk)",
            zaman_bloklari=[
                _blok("09:30 – 11:45", f"DENEME 4/4: {etiketler['deneme_sonu_2']}", "deneme", f"Süreli {d_paz} soruluk deneme provasını çöz."),
                _blok("11:45 – 13:00", "Öğle Yemeği & Dinlenme", "mola", "Mola ve dinlenme."),
                _blok("13:00 – 14:30", "Haftalık Yanlış Defteri & Harman Test Tekrarı", "eksik", f"Hafta içi işaretlenen yanlış soruları yeniden çöz ({k_paz} soru)."),
                _blok("14:45 – 16:00", "Okul Ders Pekiştirme & Yeni Hafta Çanta/Ödev Kontrolü", "okul", "Pazartesi derslerine ön hazırlık ve eksik ödevlerin son kontrolü."),
                _blok("20:30 – 21:15", "Kitap Okuma Saati", "okuma", "45 dakika kitap okuma; erken uykuyla yeni haftaya zinde başla."),
            ],
        )
    )

    return gunler


def _bireysel_grup_ve_strateji_sec(
    alan: str | None,
    ders_trendleri: list[dict] | None = None,
    analiz: dict | None = None,
) -> tuple[str, float, dict]:
    """Öğrencinin gelişim eğrisi, çaba teşhisi ve ders netlerine göre çalışma stratejisi üretir."""
    if alan and str(alan).strip():
        grup = _grup_sec(alan)
    elif ders_trendleri:
        say_var = any(
            any(k in str(d.get("ders_adi") or "").lower() for k in ("fizik", "kimya", "biyoloji"))
            for d in ders_trendleri
        )
        ea_var = any("edebiyat" in str(d.get("ders_adi") or "").lower() for d in ders_trendleri)
        grup = "SAYISAL" if say_var else ("ESIT_AGIRLIK" if ea_var else "SOZEL_GENEL")
    else:
        grup = "SAYISAL"

    caba = (analiz or {}).get("caba_teshisi") or {}
    trend = (analiz or {}).get("trend") or {}
    beklenti = (analiz or {}).get("beklenti") or {}
    potansiyel = (analiz or {}).get("potansiyel") or {}
    yol = (analiz or {}).get("yol_ozeti") or {}

    caba_kod = caba.get("kod") or "ERKEN_ASAMA"
    if caba_kod == "BOSA_KUREK" or trend.get("kod") == "BELIRGIN_DUSUS":
        carpan = 0.9
        strateji_baslik = "Temel Onarım & Yöntem Değişimi Kampı"
        strateji_aciklama = (
            "Soru sayısını abartmak yerine önce konu eksiklerini kolaydan zora kapatıp yanlış yapılan soruları tekrar çözmeye odaklı plan."
        )
    elif caba_kod in ("KISMEN_VERIMSIZ",) or trend.get("kod") in ("DURGUN", "DALGALI"):
        carpan = 1.0
        strateji_baslik = "Kronik Eksik Kapatma & Denge Kampı"
        strateji_aciklama = (
            "Tekrar eden ders açıklarını haftalık telafi testleriyle kapatıp mevcut tempoyu üst banda taşıyan dengeli plan."
        )
    elif caba_kod == "YAPABILIR":
        carpan = 1.12
        strateji_baslik = "Üst Sınır & Zirve Zorlama Kampı"
        strateji_aciklama = (
            "Çaba verimi yüksek olduğu için soru hedefi +%12 artırılarak üst sınır puan bandını hedefleyen hızlandırma programı."
        )
    else:
        carpan = 1.0
        strateji_baslik = "Kişiselleştirilmiş Başlangıç & Ölçüm Kampı"
        strateji_aciklama = "Deneme verisi biriktikçe soru hedefi ve öncelikli ders blokları otomatik olarak güncellenir."

    gelisim_plani = {
        "strateji_kod": caba_kod,
        "strateji_baslik": strateji_baslik,
        "strateji_aciklama": strateji_aciklama,
        "veri_var_mi": bool((analiz or {}).get("veri_var_mi")),
        "son_puan": (analiz or {}).get("denemeler", [{}])[-1].get("puan") if (analiz or {}).get("veri_var_mi") else None,
        "son_net": yol.get("son_net"),
        "net_farki": yol.get("net_farki"),
        "trend_etiket": trend.get("etiket") or "Ölçüm Bekleniyor",
        "caba_baslik": caba.get("baslik") or "Başlangıç Ölçümü",
        "caba_puan": caba.get("puan") or 0,
        "caba_tavsiye": caba.get("tavsiye") or "",
        "caba_senaryolari": caba.get("caba_senaryolari") or [],
        "beklenti_kisa_net": beklenti.get("kisa_vade_net"),
        "beklenti_kisa_puan": beklenti.get("kisa_vade_puan"),
        "beklenti_tam_net": beklenti.get("tam_caba_net"),
        "beklenti_tam_puan": beklenti.get("tam_caba_puan"),
        "ust_sinir_net": beklenti.get("ust_sinir_net"),
        "ust_sinir_puan": beklenti.get("ust_sinir_puan"),
        "ust_sinir_dilim": beklenti.get("ust_sinir_dilim"),
        "ust_sinir_aciklama": beklenti.get("ust_sinir_aciklama") or "",
        "potansiyel_duzey": potansiyel.get("duzey") or "Belirleniyor",
        "potansiyel_ozet": potansiyel.get("ozet") or "",
        "hedef_bandi": potansiyel.get("hedef_bandi") or beklenti.get("hedef_bandi") or "-",
    }
    return grup, carpan, gelisim_plani


def kisisel_program_olustur(
    alan,
    ogrenci_turu=None,
    seviye_param=None,
    puan=None,
    zayif_dersler=None,
    konu_eksikleri=None,
    yanlis_orani=None,
    ornek_dogru=65.0,
    ornek_yanlis=15.0,
    ornek_bos=10.0,
    zayif_gecmisi=None,
    ders_trendleri=None,
    analiz=None,
):
    tur = (ogrenci_turu or "").strip().upper()
    if tur not in ("LGS", "ARA", "YKS"):
        tur = "YKS"

    grup, strateji_carpan, gelisim_plani = _bireysel_grup_ve_strateji_sec(
        alan=alan,
        ders_trendleri=ders_trendleri,
        analiz=analiz,
    )
    seviye = seviye_belirle(seviye_param, puan)
    zayif_ozet_listesi = zayif_ve_dusus_derslerini_birlestir(
        tur,
        zayif_dersler=zayif_dersler,
        zayif_gecmisi=zayif_gecmisi,
        ders_trendleri=ders_trendleri,
        konu_eksikleri=konu_eksikleri,
    )
    tum_zayif_dersler_metni = ", ".join(z["ders_adi"] for z in zayif_ozet_listesi) or zayif_dersler
    eksik_plani = _eksik_plani_olustur(
        tur,
        zayif_dersler=tum_zayif_dersler_metni,
        konu_eksikleri=konu_eksikleri,
        zayif_ozet_listesi=zayif_ozet_listesi,
    )
    gunler = _haftalik_gunleri_olustur(
        tur,
        grup,
        seviye,
        eksik_plani,
        strateji_carpan=strateji_carpan,
    )
    mental_paket = (
        lgs_mental_paketi_olustur(
            yanlis_orani=yanlis_orani,
            ornek_dogru=ornek_dogru,
            ornek_yanlis=ornek_yanlis,
            ornek_bos=ornek_bos,
        )
        if tur == "LGS"
        else None
    )

    basliklar = {
        "LGS": (
            "LGS Haftalık Çalışma, Eksik Tamamlama ve 4 Deneme Programı",
            "Haftada 4 deneme günü (Salı, Perşembe, Cumartesi, Pazar), günlük okul ödev saati, kitap okuma saati ve net soru hedefleriyle yapılandırıldı.",
        ),
        "ARA": (
            f"Ara Sınıf (9–12) {grup.replace('_', ' ').title()} Çalışma ve 4 Deneme Programı",
            "Okul ders pekiştirme & ödev saatleri korunarak eksik giderme, 4 gün deneme, günlük soru hedefi ve kitap okuma düzeni oluşturuldu.",
        ),
        "YKS": (
            f"YKS {grup.replace('_', ' ').title()} Sınav Kampı ve 4 Deneme Programı",
            "Haftada 4 deneme günü, günlük saat aralıkları, soru hedefleri, okul/ödev blokları ve düzenli kitap okuma saatiyle planlandı.",
        ),
    }
    program_adi, alt_baslik = basliklar[tur]

    haftalik_soru = sum(g["soru_hedefi"] for g in gunler)
    deneme_gunleri_list = [g["gun"] for g in gunler if g["deneme_gunu"]]

    ozet = {
        "haftalik_soru": haftalik_soru,
        "gunluk_ortalama_soru": round(haftalik_soru / 7),
        "deneme_sayisi": len(deneme_gunleri_list),
        "deneme_gunleri": ", ".join(deneme_gunleri_list),
        "hafta_ici_saat": "15:45 – 21:35",
        "hafta_sonu_saat": "09:30 – 21:15 (planlı bloklar)",
        "okul_odev_saati": "Hafta içi 15:45–17:00 • Hafta sonu 14:45–16:00",
        "kitap_okuma_saati": "Hafta içi 21:00–21:35 (35 dk) • Hafta sonu 20:30–21:15 (45 dk)",
    }

    return {
        "seviye": seviye,
        "ogrenci_turu": tur,
        "grup": grup,
        "program_adi": program_adi,
        "alt_baslik": alt_baslik,
        "ozet": ozet,
        "eksik_plani": eksik_plani,
        "zayif_ozet_listesi": zayif_ozet_listesi,
        "tum_zayif_dersler_metni": tum_zayif_dersler_metni,
        "gunler": gunler,
        "mental_paket": mental_paket,
        "gelisim_plani": gelisim_plani,
    }


def program_getir(alan, seviye_param=None, puan=None, ogrenci_turu=None):
    veri = kisisel_program_olustur(
        alan=alan,
        ogrenci_turu=ogrenci_turu,
        seviye_param=seviye_param,
        puan=puan,
    )
    return veri["seviye"], veri["program_adi"], veri["gunler"]
