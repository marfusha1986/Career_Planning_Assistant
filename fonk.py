from database import get_db_connection
from deneme_tekrar_onleyici import DuplicateDenemeError, mukerrer_deneme_bul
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

SDS_FORM_DERSLERI = [
    ("SDS", "Türk Dili ve Edebiyatı", "sds_edebiyat"),
    ("SDS", "Matematik", "sds_mat"),
    ("SDS", "Fizik", "sds_fizik"),
    ("SDS", "Kimya", "sds_kimya"),
    ("SDS", "Biyoloji", "sds_biyoloji"),
    ("SDS", "Tarih", "sds_tarih"),
    ("SDS", "Coğrafya", "sds_cografya"),
    ("SDS", "Felsefe", "sds_felsefe"),
    ("SDS", "Din Kültürü", "sds_din"),
    ("SDS", "Yabancı Dil", "sds_yabanci"),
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

def _form_ders_listesi_getir(sinav_turu, ayt_alan=None, form=None):
    tur = (sinav_turu or "YKS").strip().upper()
    alan = (ayt_alan or (form.get("ayt_alan") if form else None) or "SAY").strip().upper()
    if alan not in YKS_AYT_FORM_DERSLERI:
        alan = "SAY"

    if tur == "LGS":
        return list(LGS_DERSLER)
    if tur == "TYT":
        return list(YKS_TYT_FORM_DERSLERI)
    if tur == "AYT":
        return list(YKS_AYT_FORM_DERSLERI[alan])
    if tur == "SDS":
        return list(SDS_FORM_DERSLERI)
    return list(YKS_TYT_FORM_DERSLERI) + list(YKS_AYT_FORM_DERSLERI[alan])


def _ders_dy_formdan_topla(form, sinav_turu, ayt_alan=None):
    """Formdan {prefix}_d, {prefix}_y (ve varsa {prefix}_b) alanlarını okuyup [(oturum, ders_adi, d, y), ...] döndürür."""
    tur = (sinav_turu or "YKS").strip().upper()
    ders_listesi = _form_ders_listesi_getir(tur, ayt_alan=ayt_alan, form=form)

    kayitlar = []
    girilen_var_mi = False

    for item in ders_listesi:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        oturum, ders_adi, prefix = item[0], item[1], item[2]
        raw_d = form.get(f"{prefix}_d")
        raw_y = form.get(f"{prefix}_y")
        raw_b = form.get(f"{prefix}_b")
        d_val = _float_veya_none(raw_d)
        y_val = _float_veya_none(raw_y)
        b_val = _float_veya_none(raw_b)

        satir_girildi = d_val is not None or y_val is not None or b_val is not None
        if satir_girildi:
            girilen_var_mi = True
        elif tur == "SDS":
            # SDS sınavlarında yalnızca öğrencinin girdiği dersler kaydedilir
            continue

        kayitlar.append(
            (
                oturum,
                ders_adi,
                max(0.0, d_val or 0.0),
                max(0.0, y_val or 0.0),
            )
        )
    return kayitlar if girilen_var_mi else []


def _ders_bos_formdan_topla(form, sinav_turu, ayt_alan=None):
    """Formdan {prefix}_b alanlarını okuyup { 'OTURUM|Ders Adı': bos } sözlüğü döndürür."""
    if not form:
        return {}
    ders_listesi = _form_ders_listesi_getir(sinav_turu, ayt_alan=ayt_alan, form=form)
    bos_haritasi = {}
    for item in ders_listesi:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        oturum, ders_adi, prefix = item[0], item[1], item[2]
        b_val = _float_veya_none(form.get(f"{prefix}_b"))
        if b_val is not None:
            bos_haritasi[f"{oturum}|{ders_adi}"] = max(0.0, b_val)
    return bos_haritasi


def _exam_scores_sinav_turu_kisiti_hazirla(cursor):
    """CHK_EXAM_SCORES_SINAV_TURU kısıtının SDS türünü de kabul ettiğinden emin olur."""
    try:
        cursor.execute(
            """
            SELECT search_condition
            FROM all_constraints
            WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
              AND table_name = 'EXAM_SCORES'
              AND constraint_name = 'CHK_EXAM_SCORES_SINAV_TURU'
            """
        )
        row = cursor.fetchone()
        if row and row[0] and "SDS" in str(row[0]).upper():
            return True
        if row:
            cursor.execute('ALTER TABLE "C##CAREER_PLANNING_ASSISTANT".exam_scores DROP CONSTRAINT CHK_EXAM_SCORES_SINAV_TURU')
        cursor.execute(
            """
            ALTER TABLE "C##CAREER_PLANNING_ASSISTANT".exam_scores
            ADD CONSTRAINT CHK_EXAM_SCORES_SINAV_TURU
            CHECK (SINAV_TURU IN ('YKS', 'TYT', 'AYT', 'LGS', 'SDS'))
            """
        )
        return True
    except Exception as e:
        print(f"⚠️ CHK_EXAM_SCORES_SINAV_TURU güncelleme uyarısı: {e}")
        return False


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
            cursor.execute(
                """
                SELECT column_name
                FROM all_tab_columns
                WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
                  AND table_name = 'EXAM_SCORE_TOPICS'
                  AND column_name IN ('GIDERILDI_MI', 'GIDERILME_TARIHI')
                """
            )
            mevcut_cols = {str(r[0]).upper() for r in cursor.fetchall()}
            eksik_ddls = []
            if "GIDERILDI_MI" not in mevcut_cols:
                eksik_ddls.append(
                    'ALTER TABLE "C##CAREER_PLANNING_ASSISTANT".exam_score_topics ADD (giderildi_mi NUMBER(1) DEFAULT 0)'
                )
            if "GIDERILME_TARIHI" not in mevcut_cols:
                eksik_ddls.append(
                    'ALTER TABLE "C##CAREER_PLANNING_ASSISTANT".exam_score_topics ADD (giderilme_tarihi TIMESTAMP)'
                )
            if eksik_ddls:
                ddl_conn = get_db_connection()
                if ddl_conn:
                    try:
                        ddl_cur = ddl_conn.cursor()
                        for col_ddl in eksik_ddls:
                            try:
                                ddl_cur.execute(col_ddl)
                            except Exception:
                                pass
                        ddl_conn.commit()
                        ddl_cur.close()
                    finally:
                        ddl_conn.close()
            return True
        cursor.execute(
            """
            CREATE TABLE "C##CAREER_PLANNING_ASSISTANT".exam_score_topics (
                topic_id         NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                score_id         NUMBER NOT NULL,
                ogrenci_id       NUMBER NOT NULL,
                oturum           VARCHAR2(10) NOT NULL,
                ders_adi         VARCHAR2(80) NOT NULL,
                konu_adi         VARCHAR2(150) NOT NULL,
                dogru_sayisi     NUMBER(4,1) DEFAULT 0 NOT NULL,
                yanlis_sayisi    NUMBER(4,1) DEFAULT 0 NOT NULL,
                bos_sayisi       NUMBER(4,1) DEFAULT 0 NOT NULL,
                soru_notu        VARCHAR2(120),
                eksik_durumu     VARCHAR2(30) DEFAULT 'EKSIK' NOT NULL,
                giderildi_mi     NUMBER(1) DEFAULT 0,
                giderilme_tarihi TIMESTAMP,
                created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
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

def zayif_dersleri_bul(ders_kayitlari, esik=0.5, maks_adet=3, ders_bos_haritasi=None):
    """
    Denenmiş dersler arasından zayıf olanları döndürür (en zayıf önde).
    Boş sayıları varsa başarı oranı = doğru / (doğru + yanlış + boş),
    yoksa doğru / (doğru + yanlış) olarak hesaplanır.
    """
    bos_map = ders_bos_haritasi or {}
    oranlar = []
    for item in ders_kayitlari or []:
        if len(item) < 4:
            continue
        oturum = str(item[0] or "").strip().upper()
        ders_adi = str(item[1] or "").strip()
        d = float(item[2] or 0.0)
        y = float(item[3] or 0.0)
        b = bos_map.get(f"{oturum}|{ders_adi}")
        if b is None:
            b = bos_map.get(ders_adi)
        b_val = max(0.0, float(b)) if b is not None else 0.0
        payda = d + y + b_val
        if not ders_adi or payda <= 0:
            continue
        oranlar.append((ders_adi, d / payda))
    if not oranlar:
        return []
    oranlar.sort(key=lambda x: x[1])
    zayiflar = [ad for ad, oran in oranlar if oran < esik][:maks_adet]
    if not zayiflar:
        zayiflar = [oranlar[0][0]]
    return zayiflar


def ders_netlerini_ve_ozeti_hesapla(sinav_turu, ders_kayitlari, ayt_alan="SAY", ders_bos_haritasi=None, toplam_soru_olcegi=None):
    """
    sinav_turu:
    - "TYT": Sadece TYT oturumunu hesaplar
    - "AYT": Sadece seçili AYT alan oturumunu hesaplar
    - "YKS": TYT + AYT birlikte hesaplar
    - "SDS": Ara sınıf Değerlendirme Sınavı (kendi sınıf dersleri; 4Y/1D ve TYT skalasında puanlama)
    - "LGS": LGS oturumunu hesaplar
    """
    ham_tur = (sinav_turu or "YKS").strip().upper()
    tur = "YKS" if ham_tur in ("YKS", "TYT+AYT", "KARMA") else ham_tur
    alan = (ayt_alan or "SAY").strip().upper()
    bolen = 3.0 if tur == "LGS" else 4.0

    ayt_kategorileri = DERS_AGIRLIKLARI.get("AYT", {})
    alan_katsayilari = ayt_kategorileri.get(alan) or ayt_kategorileri.get("SAY") or {}

    detaylar = []
    ders_net_map = {}
    bos_map = dict(ders_bos_haritasi or {})

    tyt_net_top = 0.0
    ayt_net_top = 0.0
    lgs_net_top = 0.0
    sds_net_top = 0.0
    total_net_top = 0.0

    tyt_agirlikli_top = 0.0
    ayt_agirlikli_top = 0.0
    lgs_agirlikli_top = 0.0

    lgs_agirlikli_net_top = 0.0
    lgs_max_agirlik = 0.0

    toplam_dogru = 0.0
    toplam_yanlis = 0.0
    toplam_bos = 0.0

    for item in ders_kayitlari or []:
        if len(item) < 4:
            continue
        oturum, ders_adi, dogru, yanlis = item[0], item[1], item[2], item[3]
        ham_ot = str(oturum or "").strip().upper()
        ham_ad = " ".join(str(ders_adi or "").strip().lower().split())

        if tur == "LGS":
            ot = "LGS"
        elif tur == "SDS":
            ot = "SDS"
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
        bos_ham = item[4] if len(item) >= 5 else bos_map.get(f"{ot}|{ders_adi}")
        if bos_ham is None:
            bos_ham = bos_map.get(ders_adi)
        b = max(0.0, float(bos_ham)) if bos_ham is not None else None
        if b is not None:
            bos_map[f"{ot}|{ders_adi}"] = b

        ders_neti = round(d - (y / bolen), 2)

        ders_key = ham_ad.replace("tyt_", "").replace("ayt_", "").strip()
        if ot == "AYT" and ders_key in alan_katsayilari:
            agirlik = alan_katsayilari[ders_key]
        else:
            agirlik = _ders_agirligi_bul(ot, ders_adi)

        agirlikli_katki = round(ders_neti * agirlik, 4)

        detaylar.append((ot, ders_adi, d, y, ders_neti, agirlikli_katki))
        ders_net_map[(ot, ders_key)] = ders_neti

        toplam_dogru += d
        toplam_yanlis += y
        if b is not None:
            toplam_bos += b

        total_net_top += ders_neti
        if ot == "TYT":
            tyt_net_top += ders_neti
            tyt_agirlikli_top += agirlikli_katki
        elif ot == "SDS":
            sds_net_top += ders_neti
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
            girilen_soru = d + y + (b if b is not None else 0.0)
            if b is not None and girilen_soru > 0:
                soru_sayisi = girilen_soru
            else:
                soru_sayisi = soru_eslesme.get(ders_key, 10)
            lgs_agirlikli_net_top += ders_neti * katsayi
            lgs_max_agirlik += soru_sayisi * katsayi

    lgs_puan = None
    lgs_dilim = None
    tyt_puan = None
    ayt_puan = None
    yks_puan = None
    sds_puan = None

    if tur == "LGS":
        if lgs_max_agirlik > 0:
            lgs_puan, lgs_dilim = _lgs_agirlikli_netten_puan_ve_dilim(
                lgs_agirlikli_net_top,
                lgs_max_agirlik,
            )
        else:
            lgs_puan, lgs_dilim = _lgs_net_ten_puan_ve_dilim(lgs_net_top)

    elif tur == "TYT":
        tyt_puan = _tyt_ham_puan_hesapla(tyt_net_top, tyt_agirlikli_top)

    elif tur == "SDS":
        sds_soru_sayisi = toplam_dogru + toplam_yanlis + toplam_bos
        efektif_soru = (
            float(toplam_soru_olcegi)
            if (toplam_soru_olcegi and float(toplam_soru_olcegi) > 0)
            else (sds_soru_sayisi if sds_soru_sayisi > 0 else 120.0)
        )
        olcekli_sds_net = sds_net_top * (120.0 / efektif_soru)
        sds_puan = _tyt_ham_puan_hesapla(olcekli_sds_net)

    elif tur == "AYT":
        ayt_puan = round(min(500.0, 100.0 + (max(0.0, ayt_agirlikli_top) * 1.65)), 2)

    elif tur == "YKS":
        yks_puan = round(min(500.0, 100.0 + (max(0.0, tyt_net_top) * 1.33) + max(0.0, ayt_agirlikli_top)), 2)

    ozet = {
        "tyt_net": round(tyt_net_top, 2),
        "ayt_net": round(ayt_net_top, 2),
        "lgs_net": round(lgs_net_top, 2),
        "sds_net": round(sds_net_top, 2),
        "total_net": round(total_net_top, 2),
        "tyt_agirlikli": round(tyt_agirlikli_top, 2),
        "ayt_agirlikli": round(ayt_agirlikli_top, 2),
        "lgs_agirlikli": round(lgs_agirlikli_top, 2),
        "lgs_puan": lgs_puan,
        "yuzdelik_dilim": lgs_dilim,
        "tyt_puan": tyt_puan,
        "sds_puan": sds_puan,
        "ayt_puan": ayt_puan,
        "yks_puan": yks_puan,
        "ders_netleri": ders_net_map,
        "zayif_dersler": zayif_dersleri_bul(detaylar, ders_bos_haritasi=bos_map),
        "toplam_dogru": round(toplam_dogru, 2),
        "toplam_yanlis": round(toplam_yanlis, 2),
        "toplam_bos": round(toplam_bos, 2),
        "toplam_soru": round(toplam_dogru + toplam_yanlis + toplam_bos, 2),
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

    if secili_mod in ("TYT", "SDS"):
        puan = _tyt_ham_puan_hesapla(efektif_tyt if secili_mod == "TYT" else max(0.0, float(tyt_net or ayt_net or 0.0))) + obp_katkisi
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
    toplam_soru_olcegi=None,
):
    connection = None
    cursor = None
    tur = (sinav_turu or "YKS").upper()
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        if tur == "SDS":
            _exam_scores_sinav_turu_kisiti_hazirla(cursor)

        yil = int(exam_year or 2026)

        h_tyt = float(tyt_net) if tyt_net is not None else None
        h_ayt = float(ayt_net) if ayt_net is not None else None
        h_lgs = float(lgs_net) if lgs_net is not None else None
        total_net = None
        detaylar = []
        ozet = {}

        manuel_zayif = (zayif_dersler or "").strip() or None
        if ders_kayitlari:
            detaylar, ozet = ders_netlerini_ve_ozeti_hesapla(
                tur,
                ders_kayitlari,
                ayt_alan=ayt_alan,
                ders_bos_haritasi=ders_bos_haritasi,
                toplam_soru_olcegi=toplam_soru_olcegi or toplam_soru,
            )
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

        if tur in ("YKS", "TYT", "AYT", "SDS"):
            if calculated_placement_score is not None:
                calc_score = round(float(calculated_placement_score), 3)
            else:
                temel_puan = None
                if tur == "TYT":
                    temel_puan = ozet.get("tyt_puan")
                    if temel_puan is None and h_tyt is not None:
                        temel_puan = _tyt_ham_puan_hesapla(h_tyt)
                elif tur == "SDS":
                    temel_puan = ozet.get("sds_puan")
                    if temel_puan is None and total_net is not None:
                        olcek = float(toplam_soru_olcegi or toplam_soru or 120.0)
                        temel_puan = _tyt_ham_puan_hesapla(float(total_net) * (120.0 / max(1.0, olcek)))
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
                ogr_turu = None
                try:
                    cursor.execute(
                        'SELECT ogrenci_turu FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db WHERE ogrenci_id = :1',
                        (int(ogrenci_id),),
                    )
                    ogr_row = cursor.fetchone()
                    if ogr_row:
                        ogr_turu = ogr_row[0]
                except Exception:
                    ogr_turu = None
                h_dilim = _yks_puan_ten_dilim(calc_score, ogrenci_turu=ogr_turu)
        elif tur == "LGS":
            if calculated_placement_score is not None:
                calc_score = round(float(calculated_placement_score), 3)
            else:
                calc_score = ozet.get("lgs_puan")
            if h_dilim is None and ozet.get("yuzdelik_dilim") is not None:
                h_dilim = ozet.get("yuzdelik_dilim")

            net_yedek = h_lgs if h_lgs is not None else total_net
            if calc_score is None and net_yedek is not None:
                calc_score, yedek_dilim = _lgs_net_ten_puan_ve_dilim(net_yedek)
                if h_dilim is None:
                    h_dilim = yedek_dilim

        # Güvenlik: total_net boş kaldıysa mevcut netlerden doldur
        if total_net is None:
            if tur == "LGS" and h_lgs is not None:
                total_net = round(h_lgs, 2)
            elif tur in ("YKS", "TYT", "AYT", "SDS"):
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
        mukerrer = mukerrer_deneme_bul(
            cursor=cursor,
            ogrenci_id=cozulmus_ogr_id,
            sinav_turu=tur,
            deneme_adi=deneme_adi,
            exam_year=yil,
            total_net=total_net,
            calculated_placement_score=calc_score,
            ders_kayitlari=ders_kayitlari,
            deneme_id=deneme_id,
        )
        if mukerrer:
            raise DuplicateDenemeError(
                f"Bu deneme ('{deneme_adi}') bu öğrenci için zaten kayıtlı (#{mukerrer['score_id']}). Çift kayıt önlendi."
            )

        score_id_var = cursor.var(int)
        optik_bayrak = 1 if int(optik_okundu_mu or 0) else 0
        if toplam_dogru is None and ders_kayitlari:
            toplam_dogru = int(round(sum(float(x[2] or 0) for x in ders_kayitlari)))
        if toplam_yanlis is None and ders_kayitlari:
            toplam_yanlis = int(round(sum(float(x[3] or 0) for x in ders_kayitlari)))
        if toplam_bos is None and ders_kayitlari and (ders_bos_haritasi or ozet.get("toplam_bos")):
            toplam_bos = int(round(ozet.get("toplam_bos") or 0))
        if toplam_soru is None and toplam_dogru is not None:
            toplam_soru = int(round((toplam_dogru or 0) + (toplam_yanlis or 0) + (toplam_bos or 0)))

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
                 CASE WHEN :22 = 1 THEN CURRENT_TIMESTAMP ELSE NULL END)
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
                durum_v = k.get("eksik_durumu", "EKSIK")
                giderildi_v = 1 if durum_v == "IYI" else 0
                cursor.execute(
                    """
                    INSERT INTO "C##CAREER_PLANNING_ASSISTANT".exam_score_topics
                        (score_id, ogrenci_id, oturum, ders_adi, konu_adi,
                         dogru_sayisi, yanlis_sayisi, bos_sayisi, soru_notu,
                         eksik_durumu, giderildi_mi, giderilme_tarihi)
                    VALUES
                        (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, :11,
                         CASE WHEN :12 = 1 THEN CURRENT_TIMESTAMP ELSE NULL END)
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
                        durum_v,
                        giderildi_v,
                        giderildi_v,
                    ),
                )
                if durum_v == "IYI":
                    _onceki_eksik_konulari_giderildi_isaretle(
                        cursor,
                        cozulmus_ogr_id,
                        k["ders_adi"],
                        k["konu_adi"],
                        maks_score_id=score_id,
                        kaynak_bilgi=f"Deneme #{score_id} İYİ",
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

    except DuplicateDenemeError:
        if connection:
            connection.rollback()
        raise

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
    return [
        r for r in rows
        if "ozgun deneme" not in _norm_konu_tr(r[1] or "")
        and "(ogrenci cozumu)" not in _norm_konu_tr(r[1] or "")
    ]


def _norm_konu_tr(metin):
    import unicodedata
    s = " ".join(str(metin or "").strip().lower().split())
    s = s.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _onceki_eksik_konulari_giderildi_isaretle(
    cursor,
    ogrenci_id,
    ders_adi,
    konu_adi,
    maks_score_id=None,
    kaynak_bilgi="Deneme/Eksik Giderme İYİ",
):
    """Belirtilen ders+konu için önceki açık eksikleri DB'de giderildi (IYI) olarak işaretler."""
    if not cursor or not ogrenci_id or not ders_adi or not konu_adi:
        return 0
    d_hedef = _norm_konu_tr(ders_adi)
    k_hedef = _norm_konu_tr(konu_adi)
    if not d_hedef or not k_hedef:
        return 0
    cursor.execute(
        """
        SELECT topic_id, score_id, ders_adi, konu_adi
        FROM "C##CAREER_PLANNING_ASSISTANT".exam_score_topics
        WHERE ogrenci_id = :1
          AND (NVL(eksik_durumu, 'EKSIK') <> 'IYI' OR NVL(giderildi_mi, 0) = 0)
        """,
        (int(ogrenci_id),),
    )
    guncellenecek = []
    for r in cursor.fetchall():
        sc_v = int(r[1] or 0)
        if maks_score_id is not None and sc_v >= int(maks_score_id):
            continue
        if _norm_konu_tr(r[2]) == d_hedef and _norm_konu_tr(r[3]) == k_hedef:
            guncellenecek.append(int(r[0]))
    not_ek = (kaynak_bilgi or "Giderildi")[:60]
    for tid in guncellenecek:
        cursor.execute(
            """
            UPDATE "C##CAREER_PLANNING_ASSISTANT".exam_score_topics
            SET eksik_durumu = 'IYI',
                giderildi_mi = 1,
                giderilme_tarihi = CURRENT_TIMESTAMP,
                soru_notu = CASE
                    WHEN soru_notu IS NULL THEN SUBSTRB(:1, 1, 115)
                    WHEN INSTR(soru_notu, :2) > 0 THEN SUBSTRB(soru_notu, 1, 115)
                    ELSE SUBSTRB(soru_notu || ' | ' || :3, 1, 115)
                END
            WHERE topic_id = :4
            """,
            (not_ek, not_ek, not_ek, tid),
        )
    try:
        cursor.execute(
            """
            SELECT COUNT(*) FROM all_tables
            WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
              AND table_name = 'OGRENCI_KONU_GIDERILME'
            """
        )
        if int(cursor.fetchone()[0] or 0) > 0:
            cursor.execute(
                """
                SELECT giderilme_id FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_konu_giderilme
                WHERE ogrenci_id = :1 AND ders_norm = :2 AND konu_norm = :3
                """,
                (int(ogrenci_id), d_hedef[:120], k_hedef[:220]),
            )
            g_row = cursor.fetchone()
            if g_row:
                cursor.execute(
                    """
                    UPDATE "C##CAREER_PLANNING_ASSISTANT".ogrenci_konu_giderilme
                    SET giderilme_tarihi = CURRENT_TIMESTAMP,
                        kaynak_bilgi = :1
                    WHERE giderilme_id = :2
                    """,
                    ((kaynak_bilgi or "Giderildi")[:180], int(g_row[0])),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO "C##CAREER_PLANNING_ASSISTANT".ogrenci_konu_giderilme
                        (ogrenci_id, ders_adi, konu_adi, ders_norm, konu_norm, giderilme_tarihi, kaynak_bilgi)
                    VALUES (:1, :2, :3, :4, :5, CURRENT_TIMESTAMP, :6)
                    """,
                    (
                        int(ogrenci_id),
                        str(ders_adi).strip()[:120],
                        str(konu_adi).strip()[:220],
                        d_hedef[:120],
                        k_hedef[:220],
                        (kaynak_bilgi or "Giderildi")[:180],
                    ),
                )
    except Exception:
        pass
    return len(guncellenecek)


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
            kosullar.append("t.eksik_durumu <> 'IYI' AND NVL(t.giderildi_mi, 0) = 0")

        sql = f"""
            SELECT t.topic_id, t.score_id, t.oturum, t.ders_adi, t.konu_adi,
                   t.dogru_sayisi, t.yanlis_sayisi, t.bos_sayisi, t.soru_notu,
                   t.eksik_durumu, e.deneme_adi, e.sinav_turu,
                   e.created_at, NVL(t.giderildi_mi, 0), t.giderilme_tarihi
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
                    "deneme_tarihi": r[12] if len(r) > 12 else None,
                    "giderildi_mi": int(r[13] or 0) if len(r) > 13 else (1 if r[9] == "IYI" else 0),
                    "giderilme_tarihi": r[14] if len(r) > 14 else None,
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

        giderildi_v = 1 if durum == "IYI" else 0
        cursor.execute(
            """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".exam_score_topics
                (score_id, ogrenci_id, oturum, ders_adi, konu_adi,
                 dogru_sayisi, yanlis_sayisi, bos_sayisi, soru_notu,
                 eksik_durumu, giderildi_mi, giderilme_tarihi)
            VALUES
                (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, :11,
                 CASE WHEN :12 = 1 THEN CURRENT_TIMESTAMP ELSE NULL END)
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
                giderildi_v,
                giderildi_v,
            ),
        )
        if durum == "IYI":
            _onceki_eksik_konulari_giderildi_isaretle(
                cursor,
                int(ogrenci_id),
                ders_adi,
                konu_adi,
                maks_score_id=hedef_score_id,
                kaynak_bilgi="Rehber/Deneme İYİ",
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


TYT_MIN_PUAN = 100.0
TYT_TABAN_PUAN = 136.5
TYT_TAVAN_PUAN = 500.0
TYT_MAX_AGIRLIKLI = 160.0


def _tyt_ham_puan_hesapla(tyt_net, tyt_agirlikli=None):
    """
    TYT ham puanını ÖSYM/kurum kalibrasyonuna göre hesaplar.
    0 net için ~136.5 taban puan, 120 net (160 ağırlıklı puan) için 500.00 tavan puan alınır.
    """
    if tyt_net is None and tyt_agirlikli is None:
        return None
    try:
        net_val = float(tyt_net or 0.0)
    except (TypeError, ValueError):
        return None

    if tyt_agirlikli is not None and net_val >= 0.0:
        try:
            agir_val = float(tyt_agirlikli)
            oran = min(1.0, max(0.0, agir_val / TYT_MAX_AGIRLIKLI))
            ham_puan = TYT_TABAN_PUAN + (oran * (TYT_TAVAN_PUAN - TYT_TABAN_PUAN))
            return round(max(TYT_MIN_PUAN, min(TYT_TAVAN_PUAN, ham_puan)), 2)
        except (TypeError, ValueError):
            pass

    if net_val >= 0.0:
        oran = min(1.0, net_val / 120.0)
        ham_puan = TYT_TABAN_PUAN + (oran * (TYT_TAVAN_PUAN - TYT_TABAN_PUAN))
    else:
        neg_oran = min(1.0, abs(net_val) / 30.0)
        ham_puan = TYT_TABAN_PUAN - (neg_oran * (TYT_TABAN_PUAN - TYT_MIN_PUAN))
    return round(max(TYT_MIN_PUAN, min(TYT_TAVAN_PUAN, ham_puan)), 2)


def _yks_puan_ten_dilim(puan, ogrenci_turu=None):
    """
    YKS/TYT yerleştirme puanından tahmini yüzdelik dilim üretir.
    Ara sınıf (ARA) öğrencilerinde ara sınıf kohort dağılımı (daha düşük ortalama net) dikkate alınır.
    """
    if puan is None:
        return None
    try:
        puan_val = float(puan)
    except (TypeError, ValueError):
        return None
    tur = (ogrenci_turu or "").strip().upper()
    if tur == "ARA":
        oran = max(0.0, min(1.0, (puan_val - 120.0) / 380.0))
        dilim = 100.0 * ((1.0 - oran) ** 5.8)
    else:
        oran = max(0.0, min(1.0, (puan_val - 100.0) / 400.0))
        dilim = 100.0 * ((1.0 - oran) ** 2)
    return round(max(0.1, min(99.0, dilim)), 2)


LGS_TABAN_PUAN = 192.5
LGS_TAVAN_PUAN = 500.0
LGS_MIN_PUAN = 100.0


def _lgs_puan_dan_dilim(lgs_puan):
    """LGS puanını (MEB 100-500 puan-dilim dağılımı üzerinden) tahmini yüzdelik dilime çevirir."""
    if lgs_puan is None:
        return None
    try:
        puan_val = float(lgs_puan)
    except (TypeError, ValueError):
        return None
    oran = max(0.0, min(1.0, (LGS_TAVAN_PUAN - puan_val) / (LGS_TAVAN_PUAN - LGS_MIN_PUAN)))
    dilim = 100.0 * (oran ** 1.55)
    return round(max(0.1, min(99.0, dilim)), 2)


def _lgs_agirlikli_netten_puan_ve_dilim(agirlikli_net, max_agirlik=270.0):
    """
    Ağırlıklı LGS netinden yaklaşık MEB/kurum LGS puanı ve yüzdelik dilim hesaplar.
    0 net için taban (~192.50), tam net için 500.00, tümü yanlış için 100.00 alınır.
    """
    if agirlikli_net is None:
        return None, None
    try:
        net_val = float(agirlikli_net)
        max_w = float(max_agirlik) if max_agirlik and float(max_agirlik) > 0 else 270.0
    except (TypeError, ValueError):
        return None, None

    if net_val >= 0.0:
        oran = min(1.0, net_val / max_w)
        ham_puan = LGS_TABAN_PUAN + (oran * (LGS_TAVAN_PUAN - LGS_TABAN_PUAN))
    else:
        min_w = max_w / 3.0
        neg_oran = min(1.0, abs(net_val) / min_w)
        ham_puan = LGS_TABAN_PUAN - (neg_oran * (LGS_TABAN_PUAN - LGS_MIN_PUAN))

    lgs_puan = round(max(LGS_MIN_PUAN, min(LGS_TAVAN_PUAN, ham_puan)), 2)
    return lgs_puan, _lgs_puan_dan_dilim(lgs_puan)


def _lgs_net_ten_puan_ve_dilim(lgs_net):
    return _lgs_agirlikli_netten_puan_ve_dilim(lgs_net, 90.0)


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


def formdan_deneme_sonucu_kaydet(ogrenci_id, form, kayitli_tur=None, kaydet_fn=None):
    """
    Rehber veya öğrenci formundan gelen deneme verilerini doğrular ve exam_score_kaydet ile kaydeder.
    Dönüş: (score_id, konu_kayitlari, sinav_tur_u, hata_mesaji)
    """
    import json as _json

    sinav_turu = (form.get("sinav_turu") or "YKS").strip()
    deneme_adi = (form.get("deneme_adi") or "").strip()
    exam_year = form.get("exam_year") or 2026
    zayif_dersler = (form.get("zayif_dersler") or "").strip() or None

    tur_kontrol = (kayitli_tur or "").strip().upper()
    sinav_tur_u = (sinav_turu or "YKS").strip().upper()
    if tur_kontrol == "LGS" and sinav_tur_u in ("YKS", "TYT", "AYT", "SDS"):
        return None, [], sinav_tur_u, "LGS kayıtlı öğrenciler yalnızca LGS denemesi girebilir."
    if tur_kontrol in ("YKS", "ARA") and sinav_tur_u == "LGS":
        return None, [], sinav_tur_u, "YKS ve Ara Sınıf kayıtlı öğrenciler LGS denemesi giremez."
    if not deneme_adi:
        return None, [], sinav_tur_u, "Deneme adı boş bırakılamaz."

    ders_kayitlari = _ders_dy_formdan_topla(form, sinav_turu)
    form_bos_haritasi = _ders_bos_formdan_topla(form, sinav_turu)
    konu_kayitlari = _konu_eksiklerini_formdan_topla(form, sinav_turu)
    tyt_net = _float_veya_none(form.get("tyt_net"))
    ayt_net = _float_veya_none(form.get("ayt_net"))
    obp_puani = _float_veya_none(form.get("obp_puani"))
    lgs_net = _float_veya_none(form.get("lgs_net"))
    lgs_puani = _float_veya_none(form.get("lgs_puani"))
    yks_puani = _float_veya_none(form.get("yks_puani"))
    ayt_alan = (form.get("ayt_alan") or "SAY").strip().upper()
    yuzdelik_dilim = _float_veya_none(form.get("yuzdelik_dilim"))
    yks_yuzdelik_dilim = _float_veya_none(form.get("yks_yuzdelik_dilim"))
    sds_toplam_soru = _float_veya_none(form.get("sds_toplam_soru"))
    raw_deneme_id = form.get("deneme_id")
    deneme_id = int(raw_deneme_id) if raw_deneme_id and str(raw_deneme_id).isdigit() else None
    optik_okundu_mu = 1 if (form.get("optik_okundu_mu") or "").strip() == "1" else 0
    optik_dosya_adi = (form.get("optik_dosya_adi") or form.get("karne_dosya_adi") or "").strip() or None
    raw_top_soru = form.get("toplam_soru")
    raw_top_d = form.get("toplam_dogru")
    raw_top_y = form.get("toplam_yanlis")
    raw_top_b = form.get("toplam_bos")
    toplam_soru = int(raw_top_soru) if raw_top_soru and str(raw_top_soru).isdigit() else None
    toplam_dogru = int(raw_top_d) if raw_top_d and str(raw_top_d).isdigit() else None
    toplam_yanlis = int(raw_top_y) if raw_top_y and str(raw_top_y).isdigit() else None
    toplam_bos = int(raw_top_b) if raw_top_b and str(raw_top_b).isdigit() else None
    optik_cevaplar_raw = (form.get("optik_cevaplar_raw") or "").strip() or None
    optik_detay_json = (form.get("optik_detay_json") or "").strip() or None
    ders_bos_haritasi = None
    raw_bos_json = (form.get("optik_ders_bos_json") or "").strip()
    if raw_bos_json:
        try:
            parsed_bos = _json.loads(raw_bos_json)
            if isinstance(parsed_bos, dict):
                ders_bos_haritasi = parsed_bos
        except Exception:
            pass

    if form_bos_haritasi:
        if ders_bos_haritasi is None:
            ders_bos_haritasi = form_bos_haritasi
        else:
            birlesik_bos = dict(ders_bos_haritasi)
            birlesik_bos.update(form_bos_haritasi)
            ders_bos_haritasi = birlesik_bos

    if sinav_tur_u == "SDS" and toplam_soru is None and sds_toplam_soru is not None and sds_toplam_soru > 0:
        toplam_soru = int(round(sds_toplam_soru))

    if sinav_tur_u == "LGS" and yuzdelik_dilim is None:
        if lgs_puani is not None:
            yuzdelik_dilim = _lgs_puan_dan_dilim(lgs_puani)
        elif lgs_net is not None:
            _, yuzdelik_dilim = _lgs_net_ten_puan_ve_dilim(lgs_net)
    elif sinav_tur_u in ("YKS", "TYT", "AYT", "SDS"):
        if yks_yuzdelik_dilim is not None:
            yuzdelik_dilim = yks_yuzdelik_dilim
        elif yuzdelik_dilim is None and yks_puani is not None:
            yuzdelik_dilim = _yks_puan_ten_dilim(yks_puani, ogrenci_turu=tur_kontrol)

    manuel_puan = (
        lgs_puani
        if sinav_tur_u == "LGS"
        else (yks_puani if sinav_tur_u in ("YKS", "TYT", "AYT", "SDS") else None)
    )

    hedef_kaydet = kaydet_fn or exam_score_kaydet
    score_id = hedef_kaydet(
        ogrenci_id=ogrenci_id,
        sinav_turu=sinav_turu,
        deneme_adi=deneme_adi,
        tyt_net=tyt_net,
        ayt_net=ayt_net,
        obp_puani=obp_puani,
        lgs_net=lgs_net,
        yuzdelik_dilim=yuzdelik_dilim,
        zayif_dersler=zayif_dersler,
        exam_year=int(exam_year),
        calculated_placement_score=manuel_puan,
        ders_kayitlari=ders_kayitlari,
        ayt_alan=ayt_alan,
        konu_kayitlari=konu_kayitlari,
        deneme_id=deneme_id,
        optik_okundu_mu=optik_okundu_mu,
        optik_dosya_adi=optik_dosya_adi,
        toplam_soru=toplam_soru,
        toplam_dogru=toplam_dogru,
        toplam_yanlis=toplam_yanlis,
        toplam_bos=toplam_bos,
        optik_cevaplar_raw=optik_cevaplar_raw,
        optik_detay_json=optik_detay_json,
        ders_bos_haritasi=ders_bos_haritasi,
        toplam_soru_olcegi=sds_toplam_soru,
    )
    return score_id, konu_kayitlari, sinav_tur_u, None
