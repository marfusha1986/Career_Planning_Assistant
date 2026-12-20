from database import get_db_connection
from ogrenci_coz import ogrenci_kimligini_coz
import traceback


YKS_TYT_FORM_DERSLERI = [
    ("TYT", "Türkçe", "tyt_turkce"),
    ("TYT", "Matematik", "tyt_mat"),
    ("TYT", "Tarih", "tyt_tarih"),
    ("TYT", "Coğrafya", "tyt_cografya"),
    ("TYT", "Felsefe", "tyt_felsefe"),
    ("TYT", "Din Kültürü", "tyt_din"),
    ("TYT", "Fizik", "tyt_fizik"),
    ("TYT", "Kimya", "tyt_kimya"),
    ("TYT", "Biyoloji", "tyt_biyoloji"),
]

YKS_AYT_FORM_DERSLERI = {
    "SAY": [
        ("AYT", "AYT Matematik", "ayt_mat"),
        ("AYT", "AYT Fizik", "ayt_fizik"),
        ("AYT", "AYT Kimya", "ayt_kimya"),
        ("AYT", "AYT Biyoloji", "ayt_biyoloji"),
    ],
    "EA": [
        ("AYT", "AYT Matematik", "ayt_mat"),
        ("AYT", "Türk Dili ve Edebiyatı", "ayt_edebiyat"),
        ("AYT", "Tarih", "ayt_tarih"),
        ("AYT", "Coğrafya", "ayt_cografya"),
    ],
    "SÖZ": [
        ("AYT", "Türk Dili ve Edebiyatı", "ayt_edebiyat"),
        ("AYT", "Tarih", "ayt_tarih"),
        ("AYT", "Coğrafya", "ayt_cografya"),
        ("AYT", "Felsefe", "ayt_felsefe"),
        ("AYT", "Din Kültürü ve Ahlak Bilgisi", "ayt_din"),
    ],
}

LGS_DERSLER = [
    ("LGS", "Türkçe", "lgs_turkce"),
    ("LGS", "Matematik", "lgs_mat"),
    ("LGS", "Fen Bilimleri", "lgs_fen"),
    ("LGS", "T.C. İnkılap Tarihi", "lgs_inkilap"),
    ("LGS", "Din Kültürü", "lgs_din"),
    ("LGS", "Yabancı Dil", "lgs_yabanci"),
]

DERS_AGIRLIKLARI = {
    "AYT":{
        "SAY": {
            "ayt matematik": 3.00,
            "ayt fizik": 2.85,
            "ayt kimya": 3.07,
            "ayt biyoloji": 3.07,
        },
        "EA": {
            "ayt matematik": 3.00,
            "türk dili ve edebiyatı": 3.00,
            "turk dili ve edebiyati": 3.00,
            "tarih": 2.80,
            "tarih-1": 2.80,
            "coğrafya": 3.30,
            "cografya": 3.30,
            "coğrafya-1": 3.30,
            "cografya-1": 3.30,
        },
        "SÖZ": {
            "türk dili ve edebiyatı": 3.00,
            "turk dili ve edebiyati": 3.00,
            "tarih": 2.80,
            "tarih-1": 2.80,
            "coğrafya": 2.55,
            "cografya": 2.55,
            "tarih-2": 2.90,
            "coğrafya-2": 2.90,
            "cografya-2": 2.90,
            "felsefe": 3.00,
            "felsefe grubu": 3.00,
            "din kültürü ve ahlak bilgisi": 3.30,
            "din kulturu ve ahlak bilgisi": 3.30,
        }
    },
    "TYT": {
        "tyt-türkçe": 1.32,
        "tyt-turkce": 1.32,
        "tyt türkçe": 1.32,
        "tyt turkce": 1.32,
        "türkçe": 1.32,
        "turkce": 1.32,
        "tyt-matematik": 1.32,
        "tyt matematik": 1.32,
        "temel matematik": 1.32,
        "matematik": 1.32,
        "mat": 1.32,
        "tyt-sosyal bilimler": 1.36,
        "tyt sosyal bilimler": 1.36,
        "sosyal bilimler": 1.36,
        "tarih": 1.36,
        "coğrafya": 1.36,
        "cografya": 1.36,
        "felsefe": 1.36,
        "felsefe grubu": 1.36,
        "seçmeli felsefe": 1.36,
        "secili felsefe": 1.36,
        "din kültürü": 1.36,
        "din kulturu": 1.36,
        "din kültürü ve ahlak bilgisi": 1.36,
        "din kulturu ve ahlak bilgisi": 1.36,
        "tyt-fen bilimleri": 1.36,
        "tyt fen bilimleri": 1.36,
        "fen bilimleri": 1.36,
        "fizik": 1.36,
        "kimya": 1.36,
        "biyoloji": 1.36,
    },
}


LGS_DERS_KATSAYILARI = {
    "matematik": 4.7494,
    "fen bilimleri": 3.9793,
    "türkçe": 4.212,
    "turkce": 4.212,
    "t.c. inkılap tarihi": 1.7737,
    "inkılap tarihi": 1.7737,
    "din kültürü": 2.1308,
    "din kulturu": 2.1308,
    "yabancı dil": 1.5377,
    "yabanci dil": 1.5377,
}

LGS_SORU_SAYILARI = {
        "lgs_turkce": 20, "turkce": 20, "türkçe": 20,
        "lgs_mat": 20, "mat": 20, "matematik": 20,
        "lgs_fen": 20, "fen": 20, "fen bilimleri": 20,
        "lgs_inkilap": 10, "inkilap": 10, "t.c. inkılap tarihi": 10,
        "lgs_din": 10, "din": 10, "din kültürü": 10,
        "lgs_yabanci": 10, "yabanci": 10, "yabancı dil": 10,
    }

def _float_veya_none(val):
    if val is None or str(val).strip() == "":
        return None
    try:
        return float(str(val).replace(",", "."))
    except ValueError:
        return None

def _ders_dy_formdan_topla(form, sinav_turu, ayt_alan=None):
    """Formdan {prefix}_d ve {prefix}_y alanlarını okuyup [(oturum, ders_adi, d, y), ...] döndürür."""
    tur = (sinav_turu or "YKS").strip().upper()
    alan = (ayt_alan or (form.get("ayt_alan") if form else None) or "SAY").strip().upper()
    if alan not in YKS_AYT_FORM_DERSLERI:
        alan = "SAY"

    if tur == "LGS":
        ders_listesi = list(LGS_DERSLER)
    elif tur == "TYT":
        ders_listesi = list(YKS_TYT_FORM_DERSLERI)
    elif tur == "AYT":
        ders_listesi = list(YKS_AYT_FORM_DERSLERI[alan])
    else:  # YKS veya bilinmeyen tur: TYT + AYT birlikte
        ders_listesi = list(YKS_TYT_FORM_DERSLERI) + list(YKS_AYT_FORM_DERSLERI[alan])

    print("DEBUG ders_listesi sample:", tur, type(ders_listesi), ders_listesi[:2])

    kayitlar = []
    girilen_var_mi = False
    print("DEBUG form keys:", [k for k in form.keys() if k.endswith("_d") or k.endswith("_y")])

    for item in ders_listesi:
        if not isinstance(item,(list, tuple)) or len(item)<3:
            continue
        oturum, ders_adi, prefix = item[0], item[1], item[2]
        raw_d = form.get(f"{prefix}_d")
        raw_y = form.get(f"{prefix}_y")
        d_val = _float_veya_none(raw_d)
        y_val = _float_veya_none(raw_y)

        if d_val is not None or y_val is not None:
            girilen_var_mi = True

        kayitlar.append(
            (
                oturum,
                ders_adi,
                max(0.0, d_val or 0.0),
                max(0.0, y_val or 0.0),
            )
        )
    sonuc = kayitlar if girilen_var_mi else []
    print("DEBUG ders_kayitlari:", sinav_turu, sonuc)

    return sonuc


def _exam_score_topics_tablosu_hazirla(cursor):
    """exam_score_topics tablosu DB'de yoksa otomatik oluşturur."""
    try:
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM all_tables
            WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
              AND table_name = 'EXAM_SCORE_TOPICS'
            """
        )
        mevcut = cursor.fetchone()
        if mevcut and int(mevcut[0] or 0) > 0:
            return True
        cursor.execute(
            """
            CREATE TABLE "C##CAREER_PLANNING_ASSISTANT".exam_score_topics (
                topic_id       NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                score_id       NUMBER NOT NULL,
                ogrenci_id     NUMBER NOT NULL,
                oturum         VARCHAR2(10) NOT NULL,
                ders_adi       VARCHAR2(80) NOT NULL,
                konu_adi       VARCHAR2(150) NOT NULL,
                dogru_sayisi   NUMBER(4,1) DEFAULT 0 NOT NULL,
                yanlis_sayisi  NUMBER(4,1) DEFAULT 0 NOT NULL,
                bos_sayisi     NUMBER(4,1) DEFAULT 0 NOT NULL,
                soru_notu      VARCHAR2(120),
                eksik_durumu   VARCHAR2(30) DEFAULT 'EKSIK' NOT NULL,
                created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_exam_score_topics_score
                    FOREIGN KEY (score_id)
                    REFERENCES "C##CAREER_PLANNING_ASSISTANT".exam_scores(score_id)
                    ON DELETE CASCADE
            )
            """
        )
        return True
    except Exception as e:
        print(f"⚠️ exam_score_topics tablo kontrolü/oluşturma uyarısı: {e}")
        return False


def _konu_eksiklerini_formdan_topla(form, sinav_turu):
    """
    Formdan ders ve konu bazlı eksiklik satırlarını toplar.
    Beklenen alanlar: konu_oturum[], konu_ders[], konu_adi[], konu_d[], konu_y[], konu_b[], konu_not[].
    """
    if not form:
        return []

    tur_varsayilan = (sinav_turu or "LGS").strip().upper()
    if tur_varsayilan == "YKS":
        tur_varsayilan = "TYT"

    dersler = form.getlist("konu_ders")
    konular = form.getlist("konu_adi")
    oturumlar = form.getlist("konu_oturum")
    dogrular = form.getlist("konu_d")
    yanlislar = form.getlist("konu_y")
    boslar = form.getlist("konu_b")
    notlar = form.getlist("konu_not")

    birlesik = {}
    toplam = max(len(dersler), len(konular))
    for i in range(toplam):
        ders_adi = (dersler[i] if i < len(dersler) else "").strip()
        konu_adi = (konular[i] if i < len(konular) else "").strip()
        if not ders_adi or not konu_adi:
            continue

        oturum = (oturumlar[i] if i < len(oturumlar) else tur_varsayilan).strip().upper() or tur_varsayilan
        if tur_varsayilan == "LGS":
            oturum = "LGS"
        elif oturum not in ("LGS", "TYT", "AYT"):
            oturum = "AYT" if ders_adi.lower().startswith("ayt") else "TYT"

        d_val = max(0.0, _float_veya_none(dogrular[i] if i < len(dogrular) else None) or 0.0)
        y_val = max(0.0, _float_veya_none(yanlislar[i] if i < len(yanlislar) else None) or 0.0)
        b_val = max(0.0, _float_veya_none(boslar[i] if i < len(boslar) else None) or 0.0)
        if d_val == 0.0 and y_val == 0.0 and b_val == 0.0:
            y_val = 1.0  # Eksik konu olarak işaretlendiyse en az 1 yanlış kabul edilir

        soru_notu = (notlar[i] if i < len(notlar) else "").strip()[:120] or None

        if y_val > 0 or b_val > 0:
            eksik_durumu = "GELISTIRILMELI" if (d_val > y_val and b_val == 0) else "EKSIK"
        else:
            eksik_durumu = "IYI"

        anahtar = (oturum, ders_adi.lower(), konu_adi.lower())
        if anahtar in birlesik:
            mevcut = birlesik[anahtar]
            mevcut["dogru"] += d_val
            mevcut["yanlis"] += y_val
            mevcut["bos"] += b_val
            if soru_notu:
                mevcut["soru_notu"] = f"{mevcut['soru_notu']}, {soru_notu}"[:120] if mevcut["soru_notu"] else soru_notu
        else:
            birlesik[anahtar] = {
                "oturum": oturum,
                "ders_adi": ders_adi[:80],
                "konu_adi": konu_adi[:150],
                "dogru": d_val,
                "yanlis": y_val,
                "bos": b_val,
                "soru_notu": soru_notu,
                "eksik_durumu": eksik_durumu,
            }

    return list(birlesik.values())

def _ders_agirligi_bul(oturum, ders_adi):
    ot = (oturum or "").strip().upper()
    d_norm = " ".join(str(ders_adi or "").strip().lower().split())

    tablo = DERS_AGIRLIKLARI.get(ot) or {}
    if ot == "AYT":
        # AYT katsayıları alana göre değişir; burada yalnızca tüm alanlarda ortak olanlar aranır
        for alan_tablosu in tablo.values():
            if isinstance(alan_tablosu, dict) and d_norm in alan_tablosu:
                return float(alan_tablosu[d_norm])
        return 2.5
    if d_norm in tablo:
        return float(tablo[d_norm])
    return 1.0 if ot == "LGS" else 2.5

def zayif_dersleri_bul(ders_kayitlari, esik=0.5, maks_adet=3):
    """
    Denenmiş dersler arasından zayıf olanları döndürür (en zayıf önde).
    Başarı oranı = doğru / (doğru + yanlış). Oranı eşiğin altında olanlar
    (en düşükten başlayarak, en fazla maks_adet) zayıf sayılır; hiçbiri
    eşiğin altında değilse en düşük oranlı tek ders döner.
    """
    oranlar = []
    for item in ders_kayitlari or []:
        if len(item) < 4:
            continue
        ders_adi = str(item[1] or "").strip()
        d = float(item[2] or 0.0)
        y = float(item[3] or 0.0)
        if not ders_adi or (d + y) <= 0:
            continue
        oranlar.append((ders_adi, d / (d + y)))
    if not oranlar:
        return []
    oranlar.sort(key=lambda x: x[1])
    zayiflar = [ad for ad, oran in oranlar if oran < esik][:maks_adet]
    if not zayiflar:
        zayiflar = [oranlar[0][0]]
    return zayiflar


def ders_netlerini_ve_ozeti_hesapla(sinav_turu, ders_kayitlari, ayt_alan="SAY"):
    """
    sinav_turu:
    - "TYT": Sadece TYT oturumunu hesaplar
    - "AYT": Sadece seçili AYT alan oturumunu hesaplar
    - "YKS": TYT + AYT birlikte hesaplar
    - "LGS": LGS oturumunu hesaplar (mevcut mantık korunur)
    """
    ham_tur = (sinav_turu or "YKS").strip().upper()
    tur = "YKS" if ham_tur in ("YKS", "TYT+AYT", "KARMA") else ham_tur
    alan = (ayt_alan or "SAY").strip().upper()
    bolen = 3.0 if tur == "LGS" else 4.0

    ayt_kategorileri = DERS_AGIRLIKLARI.get("AYT", {})
    alan_katsayilari = ayt_kategorileri.get(alan) or ayt_kategorileri.get("SAY") or {}

    detaylar = []
    ders_net_map = {}

    tyt_net_top = 0.0
    ayt_net_top = 0.0
    lgs_net_top = 0.0
    total_net_top = 0.0

    tyt_agirlikli_top = 0.0
    ayt_agirlikli_top = 0.0
    lgs_agirlikli_top = 0.0

    lgs_agirlikli_net_top = 0.0
    lgs_katsayi_top = 0.0
    lgs_max_agirlik = 0.0

    for oturum, ders_adi, dogru, yanlis in ders_kayitlari or []:
        ham_ot = str(oturum or "").strip().upper()
        ham_ad = " ".join(str(ders_adi or "").strip().lower().split())

        if tur == "LGS":
            ot = "LGS"
        elif tur == "TYT":
            if ham_ot == "AYT" or ham_ad.startswith("ayt_") or ham_ad.startswith("ayt "):
                continue
            ot = "TYT"
        elif tur == "AYT":
            if ham_ot == "TYT" or ham_ad.startswith("tyt_") or ham_ad.startswith("tyt "):
                continue
            ot = "AYT"
        else:  # tur == "YKS"
            if ham_ot in ("TYT", "AYT"):
                ot = ham_ot
            elif ham_ad.startswith("ayt_") or ham_ad.startswith("ayt "):
                ot = "AYT"
            else:
                ot = "TYT"

        d = max(0.0, float(dogru or 0.0))
        y = max(0.0, float(yanlis or 0.0))
        ders_neti = round(d - (y / bolen), 2)

        ders_key = ham_ad.replace("tyt_", "").replace("ayt_", "").strip()
        if ot == "AYT" and ders_key in alan_katsayilari:
            agirlik = alan_katsayilari[ders_key]
        else:
            agirlik = _ders_agirligi_bul(ot, ders_adi)

        agirlikli_katki = round(ders_neti * agirlik, 4)

        detaylar.append((ot, ders_adi, d, y, ders_neti, agirlikli_katki))
        ders_net_map[(ot, ders_key)] = ders_neti

        total_net_top += ders_neti
        if ot == "TYT":
            tyt_net_top += ders_neti
            tyt_agirlikli_top += agirlikli_katki
        elif ot == "AYT":
            ayt_net_top += ders_neti
            ayt_agirlikli_top += agirlikli_katki
        elif ot == "LGS":
            lgs_net_top += ders_neti
            lgs_agirlikli_top += agirlikli_katki
            katsayi_eslesme = {
                "lgs_turkce": 4.0, "turkce": 4.0, "türkçe": 4.0,
                "lgs_mat": 4.0, "mat": 4.0, "matematik": 4.0,
                "lgs_fen": 4.0, "fen": 4.0, "fen bilimleri": 4.0,
                "lgs_inkilap": 1.0, "inkilap": 1.0, "t.c. inkılap tarihi": 1.0,
                "lgs_din": 1.0, "din": 1.0, "din kültürü": 1.0,
                "lgs_yabanci": 1.0, "yabanci": 1.0, "yabancı dil": 1.0,
            }
            soru_eslesme = {
                "lgs_turkce": 20, "turkce": 20, "türkçe": 20,
                "lgs_mat": 20, "mat": 20, "matematik": 20,
                "lgs_fen": 20, "fen": 20, "fen bilimleri": 20,
                "lgs_inkilap": 10, "inkilap": 10, "t.c. inkılap tarihi": 10,
                "lgs_din": 10, "din": 10, "din kültürü": 10,
                "lgs_yabanci": 10, "yabanci": 10, "yabancı dil": 10,
            }
            katsayi = katsayi_eslesme.get(ders_key, LGS_DERS_KATSAYILARI.get(ders_key, 1.0))
            soru_sayisi = soru_eslesme.get(ders_key, 10)
            lgs_agirlikli_net_top += max(0.0, ders_neti) * katsayi
            lgs_max_agirlik += soru_sayisi * katsayi

    lgs_puan = None
    lgs_dilim = None
    tyt_puan = None
    ayt_puan = None
    yks_puan = None

    if tur == "LGS":
        LGS_TABAN_PUAN = 100.0
        LGS_PUAN_CARPAN = 400.0
        LGS_KALIBRASYON_USSU = 0.77

        if lgs_max_agirlik > 0:
            oran = max(0.0, min(1.0, lgs_agirlikli_net_top / lgs_max_agirlik))
        else:
            oran = max(0.0, min(1.0, lgs_net_top / 90.0))

        kalibre_oran = oran ** LGS_KALIBRASYON_USSU
        lgs_puan = round(max(100.0, min(500.0, LGS_TABAN_PUAN + (kalibre_oran * LGS_PUAN_CARPAN))), 2)
        lgs_dilim = round(max(0.1, min(99.0, 100.0 - (kalibre_oran * 99.5))), 2)

    elif tur == "TYT":
        tyt_puan = round(min(500.0, 100.0 + (max(0.0, tyt_net_top) * 3.33)), 2)

    elif tur == "AYT":
        ayt_puan = round(min(500.0, 100.0 + (max(0.0, ayt_agirlikli_top) * 1.65)), 2)

    elif tur == "YKS":
        yks_puan = round(min(500.0, 100.0 + (max(0.0, tyt_net_top) * 1.33) + max(0.0, ayt_agirlikli_top)), 2)

    ozet = {
        "tyt_net": round(tyt_net_top, 2),
        "ayt_net": round(ayt_net_top, 2),
        "lgs_net": round(lgs_net_top, 2),
        "total_net": round(total_net_top, 2),
        "tyt_agirlikli": round(tyt_agirlikli_top, 2),
        "ayt_agirlikli": round(ayt_agirlikli_top, 2),
        "lgs_agirlikli": round(lgs_agirlikli_top, 2),
        "lgs_puan": lgs_puan,
        "yuzdelik_dilim": lgs_dilim,
        "tyt_puan": tyt_puan,
        "ayt_puan": ayt_puan,
        "yks_puan": yks_puan,
        "ders_netleri": ders_net_map,
        "zayif_dersler": zayif_dersleri_bul(detaylar),
    }
    return detaylar, ozet

def yks_yerlestirme_puani_hesapla(
    tyt_net: float,
    ayt_net: float,
    obp_puani: float | None = None,
    ayt_alan: str = "SAY",
    ayt_ders_kayitlari: list[dict] | list[tuple] | None = None,
    mod: str = "YKS",
) -> float:
    secili_mod = (mod or "YKS").strip().upper()
    alan = (ayt_alan or "SAY").strip().upper()
    ayt_kategorileri = DERS_AGIRLIKLARI.get("AYT", {})
    katsayilar = ayt_kategorileri.get(alan,ayt_kategorileri.get("SAY", {}))
    obp_katkisi = (float(obp_puani) * 0.6) if obp_puani is not None else 0.0

    efektif_tyt = max(0.0,float(tyt_net or 0.0)) if secili_mod in ("YKS","TYT") else 0.0
    efektif_ayt = max(0.0,float(ayt_net or 0.0)) if secili_mod in ("YKS","AYT") else 0.0

    if secili_mod == "TYT":
        puan = 100.0 + (efektif_tyt * 3.33) + obp_katkisi
        return round(min(560.0, puan), 2)

    if ayt_ders_kayitlari:
        ayt_katki = 0.0
        for item in ayt_ders_kayitlari:
            if isinstance(item, dict):
                ot = str(item.get("oturum", "AYT")).strip().upper()
                if ot != "AYT":
                    continue
                ders_key = " ".join(str(item.get("ders_adi", "")).strip().lower().split())
                net_val = float(item.get("net_sayisi") or 0.0)
            else:
                # (oturum, ders_adi, d, y, ders_neti, agirlikli_katki) tuple desteği
                ot = str(item[0] if len(item) > 0 else "AYT").strip().upper()
                if ot != "AYT":
                    continue
                ders_key = " ".join(str(item[1] if len(item) > 1 else "").strip().lower().split())
                net_val = float(item[4] if len(item) > 4 else 0.0)

            katsayi = katsayilar.get(ders_key, 2.75)
            ayt_katki += max(0.0, net_val) * katsayi
    else:
        ortalama_katsayi = (sum(katsayilar.values()) / len(katsayilar)) if katsayilar else 2.75
        ayt_katki = efektif_ayt * ortalama_katsayi

    puan = 100.0 + (efektif_tyt * 1.33) + ayt_katki + obp_katkisi
    return round(puan, 2)


def exam_score_kaydet(
    ogrenci_id,
    sinav_turu,
    deneme_adi,
    tyt_net=None,
    ayt_net=None,
    obp_puani=None,
    lgs_net=None,
    yuzdelik_dilim=None,
    zayif_dersler=None,
    exam_year=2026,
    calculated_placement_score=None,
    ders_kayitlari=None,
    ayt_alan="SAY",
    konu_kayitlari=None,
    deneme_id=None,
    optik_okundu_mu=0,
    optik_dosya_adi=None,
    toplam_soru=None,
    toplam_dogru=None,
    toplam_yanlis=None,
    toplam_bos=None,
    optik_cevaplar_raw=None,
    optik_detay_json=None,
    ders_bos_haritasi=None,
):
    connection = None
    cursor = None
    tur = (sinav_turu or "YKS").upper()
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        yil = int(exam_year or 2026)

        h_tyt = float(tyt_net) if tyt_net is not None else None
        h_ayt = float(ayt_net) if ayt_net is not None else None
        h_lgs = float(lgs_net) if lgs_net is not None else None
        total_net = None
        detaylar = []
        ozet = {}

        manuel_zayif = (zayif_dersler or "").strip() or None
        if ders_kayitlari:
            detaylar, ozet = ders_netlerini_ve_ozeti_hesapla(tur, ders_kayitlari, ayt_alan=ayt_alan)
            if any(ot == "TYT" for ot, *_ in detaylar) or (ozet.get("tyt_net", 0) != 0):
                h_tyt = ozet["tyt_net"]
            if any(ot == "AYT" for ot, *_ in detaylar) or (ozet.get("ayt_net", 0) != 0):
                h_ayt = ozet["ayt_net"]
            if any(ot == "LGS" for ot, *_ in detaylar) or (ozet.get("lgs_net", 0) != 0):
                h_lgs = ozet["lgs_net"]
            total_net = ozet["total_net"]
            if not manuel_zayif and not konu_kayitlari and ozet.get("zayif_dersler"):
                zayif_dersler = ", ".join(ozet["zayif_dersler"])
        else:
            parcalar = [x for x in (h_tyt, h_ayt, h_lgs) if x is not None]
            if parcalar:
                total_net = round(sum(parcalar), 2)

        calc_score = None
        h_dilim = float(yuzdelik_dilim) if yuzdelik_dilim is not None else None
        h_obp = float(obp_puani) if obp_puani is not None else None
        obp_katkisi = (h_obp or 0.0) * 0.6

        if tur in ("YKS", "TYT", "AYT"):
            if calculated_placement_score is not None:
                calc_score = round(float(calculated_placement_score), 3)
            else:
                temel_puan = None
                if tur == "TYT":
                    temel_puan = ozet.get("tyt_puan")
                    if temel_puan is None and h_tyt is not None:
                        temel_puan = round(min(500.0, 100.0 + (max(0.0, h_tyt) * 3.33)), 2)
                elif tur == "AYT":
                    temel_puan = ozet.get("ayt_puan")
                    if temel_puan is None and h_ayt is not None:
                        temel_puan = round(min(500.0, 100.0 + (max(0.0, h_ayt) * 1.65)), 2)
                elif tur == "YKS":
                    temel_puan = ozet.get("yks_puan")

                if temel_puan is not None:
                    # Yerleştirme puanı: temel puana OBP katkısı eklenir (tavan 560)
                    calc_score = round(min(560.0, temel_puan + obp_katkisi), 2)
                else:
                    calc_score = yks_yerlestirme_puani_hesapla(
                        tyt_net=h_tyt or 0.0,
                        ayt_net=h_ayt or 0.0,
                        obp_puani=h_obp,
                        ayt_alan=ayt_alan,
                        ayt_ders_kayitlari=detaylar,
                        mod=tur,
                    )
                    calc_score = round(min(560.0, calc_score), 2)
            if h_dilim is None and calc_score is not None:
                h_dilim = _yks_puan_ten_dilim(calc_score)
        elif tur == "LGS":
            if calculated_placement_score is not None:
                calc_score = round(float(calculated_placement_score), 3)
            else:
                calc_score = ozet.get("lgs_puan")
            if h_dilim is None and ozet.get("yuzdelik_dilim") is not None:
                h_dilim = ozet.get("yuzdelik_dilim")

            net_yedek = h_lgs if h_lgs is not None else total_net
            if calc_score is None and net_yedek is not None:
                oran_yedek = max(0.0, min(1.0, float(net_yedek) / 90.0))
                kalibre_yedek = oran_yedek ** 0.77
                calc_score = round(max(100.0, min(500.0, 100.0 + (kalibre_yedek * 400.0))), 2)
                if h_dilim is None:
                    h_dilim = round(max(0.1, min(99.0, 100.0 - (kalibre_yedek * 99.5))), 2)

        # Güvenlik: total_net boş kaldıysa mevcut netlerden doldur
        if total_net is None:
            if tur == "LGS" and h_lgs is not None:
                total_net = round(h_lgs, 2)
            elif tur in ("YKS", "TYT", "AYT"):
                total_net = round((h_tyt or 0.0) + (h_ayt or 0.0), 2)

        if konu_kayitlari and not manuel_zayif:
            eksik_ozetler = [
                f"{k['ders_adi']} ({k['konu_adi']})"
                for k in konu_kayitlari
                if k.get("eksik_durumu") != "IYI"
            ]
            if eksik_ozetler:
                zayif_dersler = ", ".join(eksik_ozetler)[:300]
            elif not zayif_dersler and ozet.get("zayif_dersler"):
                zayif_dersler = ", ".join(ozet["zayif_dersler"])

        if zayif_dersler:
            z_temiz = str(zayif_dersler).strip()
            while len(z_temiz.encode("utf-8")) > 295:
                z_temiz = z_temiz[:-1]
            zayif_dersler = z_temiz.rstrip(", ")

        cozulmus_ogr_id = int(ogrenci_kimligini_coz(ogrenci_id, cursor=cursor))
        score_id_var = cursor.var(int)
        optik_bayrak = 1 if int(optik_okundu_mu or 0) else 0
        if toplam_dogru is None and ders_kayitlari:
            toplam_dogru = int(sum(float(x[2] or 0) for x in ders_kayitlari))
        if toplam_yanlis is None and ders_kayitlari:
            toplam_yanlis = int(sum(float(x[3] or 0) for x in ders_kayitlari))

        insert_sql = """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".exam_scores
                (ogrenci_id, sinav_turu, deneme_adi, tyt_net, ayt_net, obp_puani,
                 calculated_placement_score, lgs_net, yuzdelik_dilim, zayif_dersler,
                 exam_year, total_net, deneme_id,
                 optik_okundu_mu, optik_dosya_adi, toplam_soru, toplam_dogru,
                 toplam_yanlis, toplam_bos, optik_cevaplar_raw, optik_detay_json,
                 optik_okunma_tarihi)
            VALUES
                (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, :11, :12, :13,
                 :14, :15, :16, :17, :18, :19, :20, :21,
                 CASE WHEN :22 = 1 THEN SYSTIMESTAMP ELSE NULL END)
            RETURNING score_id INTO :23
        """
        cursor.execute(
            insert_sql,
            (
                cozulmus_ogr_id,
                tur,
                deneme_adi,
                h_tyt,
                h_ayt,
                h_obp,
                calc_score,
                h_lgs,
                h_dilim,
                zayif_dersler,
                yil,
                total_net,
                int(deneme_id) if deneme_id else None,
                optik_bayrak,
                (optik_dosya_adi or "")[:255] or None,
                int(toplam_soru) if toplam_soru is not None else None,
                int(toplam_dogru) if toplam_dogru is not None else None,
                int(toplam_yanlis) if toplam_yanlis is not None else None,
                int(toplam_bos) if toplam_bos is not None else None,
                optik_cevaplar_raw or None,
                optik_detay_json or None,
                optik_bayrak,
                score_id_var,
            ),
        )
        raw_score_id = score_id_var.getvalue()
        score_id = int(raw_score_id[0] if isinstance(raw_score_id, list) else raw_score_id)
        print("DEBUG detaylar:", len(detaylar), detaylar[:2])
        bos_haritasi = ders_bos_haritasi or {}
        for oturum, ders_adi, dogru, yanlis, ders_neti, _ in detaylar:
            bos_val = float(
                bos_haritasi.get(f"{oturum}|{ders_adi}")
                or bos_haritasi.get(ders_adi)
                or 0.0
            )
            cursor.execute(
                """
                INSERT INTO "C##CAREER_PLANNING_ASSISTANT".exam_score_subjects
                    (score_id, oturum, ders_adi, dogru_sayisi, yanlis_sayisi, ders_neti, bos_sayisi)
                VALUES
                    (:1, :2, :3, :4, :5, :6, :7)
                """,
                (score_id, oturum, ders_adi, dogru, yanlis, ders_neti, bos_val),
            )

        if konu_kayitlari and _exam_score_topics_tablosu_hazirla(cursor):
            for k in konu_kayitlari:
                cursor.execute(
                    """
                    INSERT INTO "C##CAREER_PLANNING_ASSISTANT".exam_score_topics
                        (score_id, ogrenci_id, oturum, ders_adi, konu_adi,
                         dogru_sayisi, yanlis_sayisi, bos_sayisi, soru_notu, eksik_durumu)
                    VALUES
                        (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10)
                    """,
                    (
                        score_id,
                        cozulmus_ogr_id,
                        k["oturum"],
                        k["ders_adi"],
                        k["konu_adi"],
                        k["dogru"],
                        k["yanlis"],
                        k["bos"],
                        k.get("soru_notu"),
                        k.get("eksik_durumu", "EKSIK"),
                    ),
                )

        cursor.execute(
            """
            UPDATE "C##CAREER_PLANNING_ASSISTANT".exam_scores
            SET tyt_net = :1,
                ayt_net = :2,
                lgs_net = :3,
                calculated_placement_score = :4,
                total_net = :5,
                yuzdelik_dilim = :6
            WHERE score_id = :7
            """,
            (h_tyt, h_ayt, h_lgs, calc_score, total_net, h_dilim, score_id),
        )

        print(f"🔍 ogrenci_user_db kontrol başlıyor: ogrenci_id={ogrenci_id}")
        try:
            cursor.execute(
                """
                SELECT ogrenci_id
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE ogrenci_id = :1
                """,
                (ogrenci_id,),
            )
            mevcut_ogrenci = cursor.fetchone()
            print(f"🔍 mevcut_ogrenci={mevcut_ogrenci}")

            if not mevcut_ogrenci:
                cursor.execute(
                    """
                    INSERT INTO "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db (ogrenci_id, ad, soyad, created_at)
                    VALUES (:1, :2, :3, SYSTIMESTAMP)
                    """,
                    (ogrenci_id, f"Öğrenci {ogrenci_id}", ""),
                )
                print(f"✅ ogrenci_user_db INSERT çalıştı: rowcount={cursor.rowcount}")
        except Exception as ogr_err:
            print(f"⚠️ ogrenci_user kontrol/ekleme atlandı/hata verdi: {ogr_err}")

        connection.commit()
        return score_id

    except Exception as e:
        if connection:
            connection.rollback()
        print(
            f"❌ exam_score_kaydet HATA (ogrenci_id={ogrenci_id}, tur={tur}, deneme={deneme_adi}): {e}"
        )
        traceback.print_exc()
        raise

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

def _denemeleri_getir(ogrenci_id):
    connection = get_db_connection()
    if not connection:
        return []
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT sinav_turu, deneme_adi, tyt_net, ayt_net, calculated_placement_score,
               lgs_net, yuzdelik_dilim, zayif_dersler, total_net, score_id,
               NVL(optik_okundu_mu, 0), optik_dosya_adi, toplam_dogru,
               toplam_yanlis, toplam_bos, toplam_soru
        FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
        WHERE ogrenci_id = :1
        ORDER BY score_id DESC
        """,
        (int(ogrenci_id),),
    )
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return rows


def konu_eksiklerini_getir(ogrenci_id, score_id=None, sadece_eksik=False):
    """
    Öğrencinin deneme sınavlarından kaydedilen ders + konu eksikliklerini döndürür.
    """
    if not ogrenci_id:
        return []
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return []
        cursor = connection.cursor()
        if not _exam_score_topics_tablosu_hazirla(cursor):
            return []

        kosullar = ["t.ogrenci_id = :1"]
        params = [int(ogrenci_id)]
        if score_id:
            kosullar.append("t.score_id = :2")
            params.append(int(score_id))
        if sadece_eksik:
            kosullar.append("t.eksik_durumu <> 'IYI'")

        sql = f"""
            SELECT t.topic_id, t.score_id, t.oturum, t.ders_adi, t.konu_adi,
                   t.dogru_sayisi, t.yanlis_sayisi, t.bos_sayisi, t.soru_notu,
                   t.eksik_durumu, e.deneme_adi, e.sinav_turu
            FROM "C##CAREER_PLANNING_ASSISTANT".exam_score_topics t
            JOIN "C##CAREER_PLANNING_ASSISTANT".exam_scores e
              ON e.score_id = t.score_id
            WHERE {' AND '.join(kosullar)}
            ORDER BY t.score_id DESC, t.yanlis_sayisi DESC, t.bos_sayisi DESC, t.topic_id ASC
        """
        cursor.execute(sql, tuple(params))
        sonuc = []
        for r in cursor.fetchall():
            sonuc.append(
                {
                    "topic_id": int(r[0]),
                    "score_id": int(r[1]),
                    "oturum": r[2],
                    "ders_adi": r[3],
                    "konu_adi": r[4],
                    "dogru": float(r[5] or 0),
                    "yanlis": float(r[6] or 0),
                    "bos": float(r[7] or 0),
                    "soru_notu": r[8],
                    "eksik_durumu": r[9],
                    "deneme_adi": r[10],
                    "sinav_turu": r[11],
                }
            )
        return sonuc
    except Exception as e:
        print(f"⚠️ konu_eksiklerini_getir hatası: {e}")
        return []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_konu_haritasi_getir(ogrenci_id):
    """score_id -> [konu_dict, ...] eşlemesi döndürür."""
    harita = {}
    for item in konu_eksiklerini_getir(ogrenci_id):
        harita.setdefault(item["score_id"], []).append(item)
    return harita


def denemeye_konu_ekle(
    ogrenci_id,
    ders_adi,
    konu_adi,
    score_id=None,
    oturum="LGS",
    dogru=0.0,
    yanlis=1.0,
    bos=0.0,
    soru_notu=None,
):
    """
    Mevcut denemeye (veya öğrencinin son denemesine) yeni bir ders + konu eksikliği ekler.
    """
    if not ogrenci_id or not ders_adi or not konu_adi:
        return None
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return None
        cursor = connection.cursor()
        if not _exam_score_topics_tablosu_hazirla(cursor):
            return None

        hedef_score_id = int(score_id) if score_id else None
        hedef_oturum = (oturum or "LGS").strip().upper()
        if hedef_oturum in ("YKS", "ARA"):
            hedef_oturum = "AYT" if ders_adi.strip().upper().startswith("AYT") else "TYT"
        if not hedef_score_id:
            cursor.execute(
                """
                SELECT score_id, sinav_turu
                FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
                WHERE ogrenci_id = :1
                ORDER BY score_id DESC
                FETCH FIRST 1 ROWS ONLY
                """,
                (int(ogrenci_id),),
            )
            satir = cursor.fetchone()
            if not satir:
                return None
            hedef_score_id = int(satir[0])
            sinav_turu = (satir[1] or "LGS").upper()
            if not oturum:
                hedef_oturum = "LGS" if sinav_turu == "LGS" else ("AYT" if ders_adi.strip().upper().startswith("AYT") else "TYT")

        d_val = max(0.0, float(dogru or 0.0))
        y_val = max(0.0, float(yanlis or 0.0))
        b_val = max(0.0, float(bos or 0.0))
        durum = "EKSIK" if (y_val > 0 or b_val > 0 or d_val == 0) else "IYI"

        cursor.execute(
            """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".exam_score_topics
                (score_id, ogrenci_id, oturum, ders_adi, konu_adi,
                 dogru_sayisi, yanlis_sayisi, bos_sayisi, soru_notu, eksik_durumu)
            VALUES
                (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10)
            """,
            (
                hedef_score_id,
                int(ogrenci_id),
                hedef_oturum[:10],
                ders_adi.strip()[:80],
                konu_adi.strip()[:150],
                d_val,
                y_val,
                b_val,
                (soru_notu or "").strip()[:120] or None,
                durum,
            ),
        )
        connection.commit()
        return hedef_score_id
    except Exception as e:
        if connection:
            connection.rollback()
        print(f"⚠️ denemeye_konu_ekle hatası: {e}")
        return None
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

def _son_zayif_dersler_getir(ogrenci_id):
    """Öğrencinin son denemesinde otomatik türetilmiş/manuel girilmiş zayıf dersler metnini döndürür."""
    if not ogrenci_id:
        return None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT zayif_dersler
            FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
            WHERE ogrenci_id = :1 AND zayif_dersler IS NOT NULL
            ORDER BY score_id DESC
            FETCH FIRST 1 ROWS ONLY
            """,
            (int(ogrenci_id),),
        )
        row = cursor.fetchone()
        cursor.close()
        connection.close()
        if not row:
            return None
        return (row[0] or "").strip() or None
    except Exception as e:
        print(f"⚠️ Zayıf dersler okunamadı: {e}")
        return None


def _son_test_puani_getir(ogrenci_id):
    if not ogrenci_id:
        return None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT score_percentage
            FROM "C##CAREER_PLANNING_ASSISTANT".user_test_results
            WHERE ogrenci_id = :1
            ORDER BY created_at DESC, result_id DESC
            FETCH FIRST 1 ROWS ONLY
            """,
            (int(ogrenci_id),),
        )
        row = cursor.fetchone()
        cursor.close()
        connection.close()
        return row[0] if row else None
    except Exception as e:
        print(f"⚠️ Test puanı okunamadı: {e}")
        return None


def _yks_puan_ten_dilim(puan):
    """YKS yerleştirme puanından tahmini yüzdelik dilim üretir (100 puan ~ %99, 500 puan ~ %0.1)."""
    if puan is None:
        return None
    try:
        puan_val = float(puan)
    except (TypeError, ValueError):
        return None
    oran = max(0.0, min(1.0, (puan_val - 100.0) / 400.0))
    dilim = 100.0 * ((1.0 - oran) ** 2)
    return round(max(0.1, min(99.0, dilim)), 2)


def _lgs_net_ten_puan_ve_dilim(lgs_net):
    if lgs_net is None:
        return None, None
    try:
        net_val = float(lgs_net)
    except (ValueError, TypeError):
        return None, None
    # 0 - 90 net aralığını yaklaşık 100 - 500 LGS puanına ve tahmini yüzdelik dilime çevirir
    oran = max(0.0, min(1.0, net_val / 90.0))
    kalibre_oran = oran ** 0.77
    lgs_puan = round(max(100.0, min(500.0, 100.0 + (kalibre_oran * 400.0))), 2)
    dilim = round(max(0.1, min(99.0, 100.0 - (kalibre_oran * 99.5))), 2)
    return lgs_puan, dilim


def _son_lgs_denemesini_coz(ogrenci_id, denemeler):

    kayit = None
    if isinstance(kayit, dict) and kayit:
        return kayit

    if isinstance(denemeler, list):
        for item in denemeler:
            if isinstance(item, dict) and str(item.get("sinav_turu", "")).upper() == "LGS":
                return item
            if isinstance(item, (list, tuple)) and len(item) >= 7:
                if str(item[0]).upper() == "LGS":
                    # (sinav_turu, deneme_adi, tyt_net, ayt_net, calc_score, lgs_net, yuzdelik_dilim, zayif_dersler, total_net)
                    return {
                        "sinav_turu": item[0],
                        "deneme_adi": item[1],
                        "tyt_net": item[2],
                        "ayt_net": item[3],
                        "calc_score": item[4],
                        "lgs_net": _float_veya_none(item[5]),
                        "yuzdelik_dilim": _float_veya_none(item[6]),
                        "zayif_dersler": item[7] if len(item) > 7 else None,
                        "total_net": _float_veya_none(item[8]) if len(item) > 8 else _float_veya_none(item[5]),
                    }
    return None

def test_sonucu_kaydet(ogrenci_id, puanlar, toplam_isaretlenen, ilgi_kariyeri):
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT u.FIRST_NAME, u.LAST_NAME
            FROM "C##CAREER_PLANNING_ASSISTANT".OGRENCI_USER_DB o
            JOIN "C##CAREER_PLANNING_ASSISTANT".USERS u ON u.USER_ID = o.REHBER_ID
            WHERE o.OGRENCI_ID = :1
            """,
            (ogrenci_id,),
        )
        rehber_row = cursor.fetchone()
        rehber_bilgi = (
            f"{rehber_row[0]} {rehber_row[1] or ''}".strip()
            if rehber_row
            else "Rehber atanmamış"
        )

        insert_res_sql = """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".USER_TEST_RESULTS
                (OGRENCI_ID, CATEGORY_NAME, SCORE_PERCENTAGE, ILGI_KARIYERI)
            VALUES (:1, :2, :3, :4)
        """
        kayitlar = [
            (
                ogrenci_id,
                kat,
                round((puan_degeri / toplam_isaretlenen) * 100, 2)
                if toplam_isaretlenen > 0
                else 0.0,
                ilgi_kariyeri,
            )
            for kat, puan_degeri in puanlar.items()
        ]
        cursor.executemany(insert_res_sql, kayitlar)

        connection.commit()
        print(
            f"✅ Öğrenci ID {ogrenci_id} (Rehber: {rehber_bilgi}) için sonuçlar kaydedildi."
        )

    except Exception as e:
        if connection:
            connection.rollback()
        print(f"❌ Kayıt hatası: {e}")
        traceback.print_exc()

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()