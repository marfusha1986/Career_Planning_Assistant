"""
Öğretmen Portalı, Öğrenci Takibi, Kitap/Sayfa Ödevlendirmesi ve
Öğretmen <-> Öğrenci İki Yönlü Soru-Cevap Mesajlaşma Modülü.
"""

from __future__ import annotations

import os
import traceback
from flask import Blueprint, flash, g, redirect, render_template, request, Response, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db_connection
from ogrenci_coz import ogrenci_ozet_bilgisi_getir, ogrenci_turunu_getir
from ogrenci_profili import ogrenci_profil_analizi_olustur
from rehber_yonetimi import (
    GECERLI_OGRENCI_TURLERI,
    sorumlu_turleri_coz,
    sorumlu_turu_etiketi,
    sorumlu_turu_normalize_et,
)

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'
ogretmen_bp = Blueprint("ogretmen_bp", __name__)

IZINLI_GORSEL_UZANTILAR = {".png", ".jpg", ".jpeg", ".webp"}
IZINLI_GORSEL_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
MAKS_GORSEL_BOYUT = 3 * 1024 * 1024  # 3 MB

VARSAYILAN_BRANSLAR = [
    "Matematik",
    "Türkçe",
    "Fen Bilimleri",
    "T.C. İnkılap Tarihi",
    "Din Kültürü",
    "Yabancı Dil (İngilizce)",
    "Türk Dili ve Edebiyatı",
    "Fizik",
    "Kimya",
    "Biyoloji",
    "Tarih",
    "Coğrafya",
    "Felsefe",
]

_TR_LOWER_TABLE = str.maketrans({
    "İ": "i",
    "I": "ı",
    "Ş": "ş",
    "Ğ": "ğ",
    "Ü": "ü",
    "Ö": "ö",
    "Ç": "ç",
})

_BRANS_ESLESME_HARITASI = {
    "matematik": {"matematik", "geometri"},
    "türkçe": {"türkçe"},
    "türk dili ve edebiyatı": {"türk dili ve edebiyatı", "edebiyat"},
    "fen bilimleri": {"fen bilimleri", "fen"},
    "t.c. inkılap tarihi": {"t.c. inkılap tarihi", "t.c. inkılap tarihi ve atatürkçülük", "inkılap tarihi", "inkılap"},
    "din kültürü": {"din kültürü", "din kültürü ve ahlak bilgisi"},
    "yabancı dil (ingilizce)": {"yabancı dil", "ingilizce", "yabancı dil (ingilizce)", "yabancı dil (almanca)"},
    "ingilizce": {"yabancı dil", "ingilizce", "yabancı dil (ingilizce)"},
    "fizik": {"fizik"},
    "kimya": {"kimya"},
    "biyoloji": {"biyoloji"},
    "tarih": {"tarih", "tarih-1", "tarih-2"},
    "coğrafya": {"coğrafya", "coğrafya-1", "coğrafya-2"},
    "felsefe": {"felsefe", "felsefe grubu"},
}


def _tr_norm(metin: str) -> str:
    temiz = " ".join((metin or "").strip().split())
    return temiz.translate(_TR_LOWER_TABLE).lower().replace("\u0307", "")


def brans_ders_eslesir_mi(brans: str, ders_adi: str) -> bool:
    """Öğretmen branşı ile deneme/konu ders adının eşleşip eşleşmediğini kontrol eder."""
    b = _tr_norm(brans)
    d = _tr_norm(ders_adi)
    if not b or not d:
        return False

    d_cekirdek = d
    for on_ek in ("tyt ", "ayt ", "lgs ", "sds "):
        if d_cekirdek.startswith(on_ek):
            d_cekirdek = d_cekirdek[len(on_ek):].strip()
            break

    if b == d or b == d_cekirdek:
        return True

    adaylar = _BRANS_ESLESME_HARITASI.get(b)
    if adaylar:
        if d in adaylar or d_cekirdek in adaylar:
            return True
        if any(
            d_cekirdek.startswith(a + " ") or d_cekirdek.startswith(a + "-")
            for a in adaylar
        ):
            return True
        if b == "t.c. inkılap tarihi" and "inkılap" in d_cekirdek:
            return True
        if b == "din kültürü" and "din kültürü" in d_cekirdek:
            return True
        if b in ("yabancı dil (ingilizce)", "ingilizce") and (
            "ingilizce" in d_cekirdek or "yabancı dil" in d_cekirdek
        ):
            return True
        if b == "türk dili ve edebiyatı" and "edebiyat" in d_cekirdek:
            return True
        return False

    return len(b) >= 4 and (b in d_cekirdek or d_cekirdek in b)


def ogretmen_brans_analiz_filtrele(brans: str, analiz: dict | None) -> dict:
    """Öğrencinin analiz verisinden sadece öğretmenin branşına ait grafik, trend ve konuları süzer."""
    if not analiz or not analiz.get("veri_var_mi"):
        return {
            "grafikler": [],
            "trendler": [],
            "kronik_konular": [],
        }

    grafikler = [
        dg for dg in (analiz.get("ders_tekil_grafikler") or [])
        if brans_ders_eslesir_mi(brans, dg.get("ders_adi", ""))
    ]
    trendler = [
        dt for dt in (analiz.get("ders_trendleri") or [])
        if brans_ders_eslesir_mi(brans, dt.get("ders_adi", ""))
    ]
    kronik_konular = [
        kk for kk in (analiz.get("kronik_konular") or [])
        if brans_ders_eslesir_mi(brans, kk.get("ders_adi", ""))
    ]
    return {
        "grafikler": grafikler,
        "trendler": trendler,
        "kronik_konular": kronik_konular,
    }


def _tablo_var_mi(cursor, table_name: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM all_tables
        WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
          AND table_name = :1
        """,
        (table_name.upper(),),
    )
    return int(cursor.fetchone()[0] or 0) > 0


def _tarih_str(val) -> str:
    if not val:
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%d.%m.%Y %H:%M")
    return str(val)[:16]


def ogretmen_semasi_hazirla() -> bool:
    """OGRETMENLER, OGRETMEN_ODEVLERI ve OGRETMEN_MESAJLARI tablolarını hazırlar."""
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return False
        cur = conn.cursor()

        if not _tablo_var_mi(cur, "OGRETMENLER"):
            cur.execute(
                f"""
                CREATE TABLE {SCHEMA}.OGRETMENLER (
                    ogretmen_id NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                    ad VARCHAR2(80) NOT NULL,
                    soyad VARCHAR2(80) NOT NULL,
                    brans VARCHAR2(80) NOT NULL,
                    email VARCHAR2(150) UNIQUE NOT NULL,
                    password_hash VARCHAR2(255) NOT NULL,
                    sorumlu_turu VARCHAR2(30) DEFAULT 'TUMU',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

        if not _tablo_var_mi(cur, "OGRETMEN_ODEVLERI"):
            cur.execute(
                f"""
                CREATE TABLE {SCHEMA}.OGRETMEN_ODEVLERI (
                    odev_id NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                    ogretmen_id NUMBER NOT NULL,
                    ogrenci_id NUMBER NOT NULL,
                    ders_adi VARCHAR2(100) NOT NULL,
                    kitap_adi VARCHAR2(200),
                    sayfa_araligi VARCHAR2(100),
                    soru_hedefi NUMBER,
                    aciklama VARCHAR2(1000),
                    teslim_tarihi VARCHAR2(30),
                    durum VARCHAR2(20) DEFAULT 'BEKLIYOR',
                    okundu_mu NUMBER(1) DEFAULT 0,
                    tamamlanma_tarihi TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

        if not _tablo_var_mi(cur, "OGRETMEN_MESAJLARI"):
            cur.execute(
                f"""
                CREATE TABLE {SCHEMA}.OGRETMEN_MESAJLARI (
                    mesaj_id NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                    ogretmen_id NUMBER NOT NULL,
                    ogrenci_id NUMBER NOT NULL,
                    gonderen_rol VARCHAR2(20) NOT NULL,
                    ders_adi VARCHAR2(100),
                    baslik VARCHAR2(200),
                    mesaj_metni CLOB NOT NULL,
                    gorsel_adi VARCHAR2(255),
                    gorsel_mime VARCHAR2(80),
                    gorsel_blob BLOB,
                    okundu_mu NUMBER(1) DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

        cur.execute(f"SELECT COUNT(*) FROM {SCHEMA}.OGRETMENLER")
        if int(cur.fetchone()[0] or 0) == 0:
            varsayilan_ogretmenler = [
                ("Zeynep", "Arslan", "Matematik", "mat@dersane.com", "ogretmen123", "TUMU"),
                ("Emre", "Yıldız", "Fen Bilimleri", "fen@dersane.com", "ogretmen123", "TUMU"),
                ("Selin", "Çelik", "Türkçe", "turkce@dersane.com", "ogretmen123", "TUMU"),
            ]
            for ad, soyad, brans, mail, sifre, tur in varsayilan_ogretmenler:
                cur.execute(
                    f"""
                    INSERT INTO {SCHEMA}.OGRETMENLER
                        (ad, soyad, brans, email, password_hash, sorumlu_turu, created_at)
                    VALUES (:1, :2, :3, :4, :5, :6, SYSTIMESTAMP)
                    """,
                    (ad, soyad, brans, mail, generate_password_hash(sifre), tur),
                )
        else:
            cur.execute(
                f"""
                UPDATE {SCHEMA}.OGRETMENLER
                SET sorumlu_turu = 'TUMU'
                WHERE LOWER(email) IN ('fen@dersane.com', 'turkce@dersane.com')
                  AND UPPER(NVL(sorumlu_turu, 'LGS')) = 'LGS'
                """
            )

        conn.commit()
        return True
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"⚠️ ogretmen_semasi_hazirla hatası: {e}")
        traceback.print_exc()
        return False
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def _ogretmen_sozlugu_kur(row) -> dict:
    oid, ad, soyad, brans, email, sorumlu_turu = row
    norm_tur = sorumlu_turu_normalize_et(sorumlu_turu) or "TUMU"
    return {
        "ogretmen_id": int(oid),
        "ad": ad or "",
        "soyad": soyad or "",
        "ad_soyad": f"{ad or ''} {soyad or ''}".strip(),
        "brans": brans or "Branş Öğretmeni",
        "email": email or "",
        "sorumlu_turu": norm_tur,
        "izinli_turler": sorted(sorumlu_turleri_coz(norm_tur)),
        "sorumlu_turu_etiket": sorumlu_turu_etiketi(norm_tur),
    }


def ogretmen_kaydet(
    ad: str,
    soyad: str,
    brans: str,
    email: str,
    password: str,
    sorumlu_turu: str = "TUMU",
) -> int:
    ad_t = " ".join((ad or "").strip().split())
    soyad_t = " ".join((soyad or "").strip().split())
    brans_t = " ".join((brans or "").strip().split()) or "Branş Öğretmeni"
    eposta = (email or "").strip().lower()
    sifre = password or ""
    norm_tur = sorumlu_turu_normalize_et(sorumlu_turu) or "TUMU"

    if not ad_t or not soyad_t:
        raise ValueError("Öğretmen Ad ve Soyad alanları zorunludur.")
    if not eposta or "@" not in eposta:
        raise ValueError("Lütfen geçerli bir e-posta adresi girin.")
    if len(sifre) < 4:
        raise ValueError("Şifre en az 4 karakter olmalıdır.")

    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cur = conn.cursor()
        cur.execute(
            f"SELECT ogretmen_id FROM {SCHEMA}.OGRETMENLER WHERE LOWER(email) = :1",
            (eposta,),
        )
        if cur.fetchone():
            raise ValueError("Bu e-posta adresi ile kayıtlı bir öğretmen zaten var.")

        id_var = cur.var(int)
        cur.execute(
            f"""
            INSERT INTO {SCHEMA}.OGRETMENLER
                (ad, soyad, brans, email, password_hash, sorumlu_turu, created_at)
            VALUES (:1, :2, :3, :4, :5, :6, SYSTIMESTAMP)
            RETURNING ogretmen_id INTO :7
            """,
            (ad_t, soyad_t, brans_t[:80], eposta, generate_password_hash(sifre), norm_tur, id_var),
        )
        conn.commit()
        raw_id = id_var.getvalue()
        return int(raw_id[0] if isinstance(raw_id, list) else raw_id)
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogretmen_dogrula(email: str, password: str) -> dict | None:
    eposta = (email or "").strip().lower()
    sifre = password or ""
    if not eposta or not sifre:
        return None
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return None
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT ogretmen_id, ad, soyad, brans, email, sorumlu_turu, password_hash
            FROM {SCHEMA}.OGRETMENLER
            WHERE LOWER(email) = :1
            """,
            (eposta,),
        )
        row = cur.fetchone()
        if not row:
            return None
        kayitli_hash = row[6] or ""
        gecerli = (
            check_password_hash(kayitli_hash, sifre)
            if kayitli_hash.startswith(("scrypt:", "pbkdf2:"))
            else kayitli_hash == sifre
        )
        if not gecerli:
            return None
        return _ogretmen_sozlugu_kur(row[:6])
    except Exception:
        return None
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogretmen_bilgisi_getir(ogretmen_id) -> dict | None:
    if not ogretmen_id:
        return None
    try:
        oid = int(ogretmen_id)
    except (TypeError, ValueError):
        return None
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return None
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT ogretmen_id, ad, soyad, brans, email, sorumlu_turu
            FROM {SCHEMA}.OGRETMENLER
            WHERE ogretmen_id = :1
            """,
            (oid,),
        )
        row = cur.fetchone()
        return _ogretmen_sozlugu_kur(row) if row else None
    except Exception:
        return None
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogretmenleri_listele(ogrenci_turu: str | None = None) -> list[dict]:
    """Öğrencinin kademesine uygun öğretmen listesini döndürür."""
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return []
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT ogretmen_id, ad, soyad, brans, email, sorumlu_turu
            FROM {SCHEMA}.OGRETMENLER
            ORDER BY brans ASC, ad ASC, soyad ASC
            """
        )
        hedef_tur = (ogrenci_turu or "").strip().upper()
        sonuc = []
        for r in cur.fetchall():
            item = _ogretmen_sozlugu_kur(r)
            if hedef_tur in GECERLI_OGRENCI_TURLERI and hedef_tur not in item["izinli_turler"]:
                continue
            sonuc.append(item)
        return sonuc
    except Exception:
        return []
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogretmen_ogrencilerini_getir(ogretmen: dict | None) -> list[dict]:
    """Yetkili branş öğretmeninin kademesindeki (LGS/YKS/ARA) ortak öğrencileri listeler."""
    if not ogretmen:
        return []
    turler = {str(t).strip().upper() for t in ogretmen.get("izinli_turler", []) if str(t).strip()}
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return []
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT ogrenci_id, ad, soyad, tc_kimlik, ogrenci_turu, rehber_id
            FROM {SCHEMA}.ogrenci_user_db
            ORDER BY ogrenci_id ASC
            """
        )
        sonuc = []
        for row in cur.fetchall():
            kayit_turu = (row[4] or "").strip().upper() or None
            efektif_tur = kayit_turu or ogrenci_turunu_getir(int(row[0]))
            if turler and efektif_tur and efektif_tur not in turler:
                continue
            sonuc.append(
                {
                    "ogrenci_id": int(row[0]),
                    "ad": row[1] or "",
                    "soyad": row[2] or "",
                    "tc_kimlik": row[3] or "",
                    "ogrenci_turu": efektif_tur,
                    "rehber_id": int(row[5]) if row[5] is not None else None,
                }
            )
        return sonuc
    except Exception:
        return []
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogretmen_ogrenci_yetkili_mi(ogretmen: dict | None, ogrenci_id) -> bool:
    if not ogretmen or not ogrenci_id:
        return False
    try:
        oid = int(ogrenci_id)
    except (TypeError, ValueError):
        return False
    ozet = ogrenci_ozet_bilgisi_getir(oid)
    if not ozet:
        return False
    ogr_tur = (ozet.get("ogrenci_turu") or "").strip().upper()
    if ogr_tur in GECERLI_OGRENCI_TURLERI:
        return ogr_tur in ogretmen.get("izinli_turler", [])
    return True


def ogretmen_odevi_kaydet(
    ogretmen_id: int,
    ogrenci_id: int,
    ders_adi: str,
    kitap_adi: str = "",
    sayfa_araligi: str = "",
    soru_hedefi: int | None = None,
    aciklama: str = "",
    teslim_tarihi: str = "",
) -> int:
    ders = " ".join((ders_adi or "").strip().split())
    kitap = " ".join((kitap_adi or "").strip().split())
    sayfa = " ".join((sayfa_araligi or "").strip().split())
    not_metni = (aciklama or "").strip()
    teslim = (teslim_tarihi or "").strip()[:30]

    if not ders:
        raise ValueError("Lütfen ödev için ders adını belirtin.")
    if not kitap and not sayfa and not not_metni:
        raise ValueError("Lütfen kitap adı, sayfa aralığı veya ödev açıklaması girin.")

    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cur = conn.cursor()
        id_var = cur.var(int)
        cur.execute(
            f"""
            INSERT INTO {SCHEMA}.OGRETMEN_ODEVLERI
                (ogretmen_id, ogrenci_id, ders_adi, kitap_adi, sayfa_araligi,
                 soru_hedefi, aciklama, teslim_tarihi, durum, okundu_mu, created_at)
            VALUES (:1, :2, :3, :4, :5, :6, :7, :8, 'BEKLIYOR', 0, SYSTIMESTAMP)
            RETURNING odev_id INTO :9
            """,
            (
                int(ogretmen_id),
                int(ogrenci_id),
                ders[:100],
                kitap[:200] if kitap else None,
                sayfa[:100] if sayfa else None,
                int(soru_hedefi) if soru_hedefi else None,
                not_metni[:1000] if not_metni else None,
                teslim or None,
                id_var,
            ),
        )
        conn.commit()
        raw_id = id_var.getvalue()
        return int(raw_id[0] if isinstance(raw_id, list) else raw_id)
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogretmen_odevlerini_getir(ogrenci_id: int | None = None, ogretmen_id: int | None = None) -> list[dict]:
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return []
        cur = conn.cursor()
        kosul = []
        params = []
        if ogrenci_id:
            kosul.append(f"o.ogrenci_id = :{len(params) + 1}")
            params.append(int(ogrenci_id))
        if ogretmen_id:
            kosul.append(f"o.ogretmen_id = :{len(params) + 1}")
            params.append(int(ogretmen_id))
        where_sql = f"WHERE {' AND '.join(kosul)}" if kosul else ""
        cur.execute(
            f"""
            SELECT o.odev_id, o.ogretmen_id, o.ogrenci_id, o.ders_adi, o.kitap_adi,
                   o.sayfa_araligi, o.soru_hedefi, o.aciklama, o.teslim_tarihi,
                   o.durum, o.okundu_mu, o.created_at,
                   t.ad, t.soyad, t.brans
            FROM {SCHEMA}.OGRETMEN_ODEVLERI o
            JOIN {SCHEMA}.OGRETMENLER t ON t.ogretmen_id = o.ogretmen_id
            {where_sql}
            ORDER BY o.odev_id DESC
            """,
            tuple(params),
        )
        cikti = []
        for r in cur.fetchall():
            cikti.append(
                {
                    "odev_id": int(r[0]),
                    "ogretmen_id": int(r[1]),
                    "ogrenci_id": int(r[2]),
                    "ders_adi": r[3] or "",
                    "kitap_adi": r[4] or "",
                    "sayfa_araligi": r[5] or "",
                    "soru_hedefi": int(r[6]) if r[6] is not None else None,
                    "aciklama": r[7] or "",
                    "teslim_tarihi": r[8] or "",
                    "durum": r[9] or "BEKLIYOR",
                    "okundu_mu": int(r[10] or 0),
                    "tarih": _tarih_str(r[11]),
                    "ogretmen_ad_soyad": f"{r[12] or ''} {r[13] or ''}".strip(),
                    "ogretmen_brans": r[14] or "",
                }
            )
        return cikti
    except Exception:
        return []
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogrenci_odev_tamamla(odev_id: int, ogrenci_id: int) -> bool:
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return False
        cur = conn.cursor()
        cur.execute(
            f"""
            UPDATE {SCHEMA}.OGRETMEN_ODEVLERI
            SET durum = 'TAMAMLANDI', okundu_mu = 1, tamamlanma_tarihi = SYSTIMESTAMP
            WHERE odev_id = :1 AND ogrenci_id = :2
            """,
            (int(odev_id), int(ogrenci_id)),
        )
        guncellenen = cur.rowcount or 0
        conn.commit()
        return guncellenen > 0
    except Exception:
        if conn:
            conn.rollback()
        return False
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def _gorsel_dosyasini_dogrula(dosya) -> tuple[str | None, str | None, bytes | None]:
    if not dosya or not getattr(dosya, "filename", ""):
        return None, None, None
    ad = os.path.basename(dosya.filename)
    _, ext = os.path.splitext(ad)
    ext_l = ext.lower()
    if ext_l not in IZINLI_GORSEL_UZANTILAR:
        raise ValueError("Yalnızca PNG, JPG, JPEG veya WEBP soru görseli yükleyebilirsiniz.")
    veri = dosya.read()
    if len(veri) > MAKS_GORSEL_BOYUT:
        raise ValueError("Görsel boyutu en fazla 3 MB olabilir.")
    return ad[:255], IZINLI_GORSEL_MIME[ext_l], veri


def ogretmen_mesaji_kaydet(
    ogretmen_id: int,
    ogrenci_id: int,
    gonderen_rol: str,
    mesaj_metni: str,
    ders_adi: str = "",
    baslik: str = "",
    gorsel_adi: str | None = None,
    gorsel_mime: str | None = None,
    gorsel_bytes: bytes | None = None,
) -> int:
    rol = (gonderen_rol or "").strip().upper()
    if rol not in ("OGRETMEN", "OGRENCI"):
        raise ValueError("Geçersiz gönderen rolü.")
    metin = (mesaj_metni or "").strip()
    if not metin:
        raise ValueError("Lütfen mesaj veya soru metni yazın.")

    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cur = conn.cursor()
        id_var = cur.var(int)
        cur.execute(
            f"""
            INSERT INTO {SCHEMA}.OGRETMEN_MESAJLARI
                (ogretmen_id, ogrenci_id, gonderen_rol, ders_adi, baslik,
                 mesaj_metni, gorsel_adi, gorsel_mime, gorsel_blob, okundu_mu, created_at)
            VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, 0, SYSTIMESTAMP)
            RETURNING mesaj_id INTO :10
            """,
            (
                int(ogretmen_id),
                int(ogrenci_id),
                rol,
                (ders_adi or "").strip()[:100] or None,
                (baslik or "").strip()[:200] or None,
                metin,
                gorsel_adi,
                gorsel_mime,
                gorsel_bytes,
                id_var,
            ),
        )
        conn.commit()
        raw_id = id_var.getvalue()
        return int(raw_id[0] if isinstance(raw_id, list) else raw_id)
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def ogretmen_mesajlarini_getir(
    ogrenci_id: int | None = None,
    ogretmen_id: int | None = None,
) -> list[dict]:
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return []
        cur = conn.cursor()
        kosul = []
        params = []
        if ogrenci_id:
            kosul.append(f"m.ogrenci_id = :{len(params) + 1}")
            params.append(int(ogrenci_id))
        if ogretmen_id:
            kosul.append(f"m.ogretmen_id = :{len(params) + 1}")
            params.append(int(ogretmen_id))
        where_sql = f"WHERE {' AND '.join(kosul)}" if kosul else ""
        cur.execute(
            f"""
            SELECT m.mesaj_id, m.ogretmen_id, m.ogrenci_id, m.gonderen_rol, m.ders_adi,
                   m.baslik, m.mesaj_metni, m.gorsel_adi, m.okundu_mu, m.created_at,
                   t.ad, t.soyad, t.brans,
                   s.ad, s.soyad
            FROM {SCHEMA}.OGRETMEN_MESAJLARI m
            JOIN {SCHEMA}.OGRETMENLER t ON t.ogretmen_id = m.ogretmen_id
            JOIN {SCHEMA}.ogrenci_user_db s ON s.ogrenci_id = m.ogrenci_id
            {where_sql}
            ORDER BY m.mesaj_id DESC
            """,
            tuple(params),
        )
        cikti = []
        for r in cur.fetchall():
            metin_obj = r[6]
            metin_str = metin_obj.read() if hasattr(metin_obj, "read") else str(metin_obj or "")
            cikti.append(
                {
                    "mesaj_id": int(r[0]),
                    "ogretmen_id": int(r[1]),
                    "ogrenci_id": int(r[2]),
                    "gonderen_rol": r[3] or "OGRETMEN",
                    "ders_adi": r[4] or "",
                    "baslik": r[5] or "",
                    "mesaj_metni": metin_str,
                    "gorsel_adi": r[7] or "",
                    "gorsel_var": bool(r[7]),
                    "okundu_mu": int(r[8] or 0),
                    "tarih": _tarih_str(r[9]),
                    "ogretmen_ad_soyad": f"{r[10] or ''} {r[11] or ''}".strip(),
                    "ogretmen_brans": r[12] or "",
                    "ogrenci_ad_soyad": f"{r[13] or ''} {r[14] or ''}".strip(),
                }
            )
        return cikti
    except Exception:
        return []
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def _mesaj_gorsel_getir(mesaj_id: int) -> dict | None:
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        if not conn:
            return None
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT ogretmen_id, ogrenci_id, gorsel_adi, gorsel_mime, gorsel_blob
            FROM {SCHEMA}.OGRETMEN_MESAJLARI
            WHERE mesaj_id = :1
            """,
            (int(mesaj_id),),
        )
        row = cur.fetchone()
        if not row or not row[4]:
            return None
        blob = row[4]
        veri = blob.read() if hasattr(blob, "read") else bytes(blob)
        return {
            "ogretmen_id": int(row[0]),
            "ogrenci_id": int(row[1]),
            "gorsel_adi": row[2] or f"soru_{mesaj_id}.png",
            "gorsel_mime": row[3] or "image/png",
            "veri": veri,
        }
    except Exception:
        return None
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def _aktif_ogretmen() -> dict | None:
    ogr = getattr(g, "aktif_ogretmen", None)
    if ogr:
        return ogr
    oid = session.get("aktif_ogretmen_id")
    return ogretmen_bilgisi_getir(oid) if oid else None


@ogretmen_bp.route("/ogretmen-giris", methods=["GET", "POST"])
def ogretmen_giris_sayfasi():
    mesaj = None
    tab_param = (request.args.get("tab") or "").strip().lower()
    aktif_tab = "kayit" if tab_param == "kayit" else "giris"

    if request.method == "POST":
        mod = (request.form.get("islem_modu") or "giris").strip().lower()
        aktif_tab = "kayit" if mod == "kayit" else "giris"
        if mod == "giris":
            email = (request.form.get("email") or "").strip()
            sifre = request.form.get("password") or ""
            ogretmen = ogretmen_dogrula(email, sifre)
            if ogretmen:
                session.clear()
                session["aktif_ogretmen_id"] = ogretmen["ogretmen_id"]
                return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi"))
            mesaj = "E-posta veya şifre hatalı."
        else:
            ad = request.form.get("ad", "")
            soyad = request.form.get("soyad", "")
            brans = request.form.get("brans", "")
            email = request.form.get("email", "")
            sifre = request.form.get("password", "")
            secilen_turler = request.form.getlist("sorumlu_turler")
            sorumlu_turu = secilen_turler if secilen_turler else (request.form.get("sorumlu_turu") or "TUMU")
            try:
                yeni_id = ogretmen_kaydet(ad, soyad, brans, email, sifre, sorumlu_turu=sorumlu_turu)
                session.clear()
                session["aktif_ogretmen_id"] = yeni_id
                return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi"))
            except Exception as e:
                mesaj = str(e)

    return render_template(
        "ogretmen_giris.html",
        mesaj=mesaj,
        aktif_tab=aktif_tab,
        branslar=VARSAYILAN_BRANSLAR,
    )


@ogretmen_bp.route("/ogretmen-cikis")
def ogretmen_cikis():
    session.pop("aktif_ogretmen_id", None)
    session.pop("aktif_ogretmen_ogrenci_id", None)
    return redirect(url_for("main_routes.giris"))


@ogretmen_bp.route("/ogretmen-panel", methods=["GET"])
def ogretmen_panel_sayfasi():
    ogretmen = _aktif_ogretmen()
    if not ogretmen:
        return redirect(url_for("ogretmen_bp.ogretmen_giris_sayfasi"))

    ogrenciler = ogretmen_ogrencilerini_getir(ogretmen)
    raw_oid = request.args.get("ogrenci_id") or session.get("aktif_ogretmen_ogrenci_id")
    secili_ogrenci = None
    if raw_oid and str(raw_oid).strip().isdigit():
        aday_id = int(raw_oid)
        secili_ogrenci = next((o for o in ogrenciler if int(o["ogrenci_id"]) == aday_id), None)
    if not secili_ogrenci and ogrenciler:
        secili_ogrenci = ogrenciler[0]

    secili_oid = int(secili_ogrenci["ogrenci_id"]) if secili_ogrenci else None
    if secili_oid:
        session["aktif_ogretmen_ogrenci_id"] = secili_oid

    analiz = ogrenci_profil_analizi_olustur(secili_oid) if secili_oid else None
    brans_verisi = ogretmen_brans_analiz_filtrele(ogretmen.get("brans", ""), analiz)
    odevler = ogretmen_odevlerini_getir(ogrenci_id=secili_oid, ogretmen_id=ogretmen["ogretmen_id"]) if secili_oid else []
    mesajlar = ogretmen_mesajlarini_getir(ogrenci_id=secili_oid, ogretmen_id=ogretmen["ogretmen_id"]) if secili_oid else []

    return render_template(
        "ogretmen_panel.html",
        ogretmen=ogretmen,
        ogrenciler=ogrenciler,
        secili_ogrenci=secili_ogrenci,
        ogrenci_id=secili_oid,
        analiz=analiz,
        brans_grafikler=brans_verisi["grafikler"],
        brans_trendler=brans_verisi["trendler"],
        brans_kronik_konular=brans_verisi["kronik_konular"],
        odevler=odevler,
        mesajlar=mesajlar,
        branslar=VARSAYILAN_BRANSLAR,
    )


@ogretmen_bp.route("/ogretmen-odev-gonder", methods=["POST"])
def ogretmen_odev_gonder():
    ogretmen = _aktif_ogretmen()
    if not ogretmen:
        return redirect(url_for("ogretmen_bp.ogretmen_giris_sayfasi"))

    raw_oid = request.form.get("ogrenci_id") or session.get("aktif_ogretmen_ogrenci_id")
    if not raw_oid or not str(raw_oid).strip().isdigit() or not ogretmen_ogrenci_yetkili_mi(ogretmen, int(raw_oid)):
        flash("Seçilen öğrenciye ödev gönderme yetkiniz bulunmuyor.")
        return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi"))

    ogrenci_id = int(raw_oid)
    ders_adi = request.form.get("ders_adi") or ogretmen["brans"]
    kitap_adi = request.form.get("kitap_adi") or ""
    sayfa_araligi = request.form.get("sayfa_araligi") or ""
    raw_hedef = request.form.get("soru_hedefi") or ""
    soru_hedefi = int(raw_hedef) if str(raw_hedef).strip().isdigit() else None
    aciklama = request.form.get("aciklama") or ""
    teslim_tarihi = request.form.get("teslim_tarihi") or ""

    try:
        ogretmen_odevi_kaydet(
            ogretmen_id=ogretmen["ogretmen_id"],
            ogrenci_id=ogrenci_id,
            ders_adi=ders_adi,
            kitap_adi=kitap_adi,
            sayfa_araligi=sayfa_araligi,
            soru_hedefi=soru_hedefi,
            aciklama=aciklama,
            teslim_tarihi=teslim_tarihi,
        )
        flash("✅ Ödev öğrenci panosuna iletildi.")
    except Exception as e:
        flash(f"⚠️ {e}")
    return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi", ogrenci_id=ogrenci_id))


@ogretmen_bp.route("/ogretmen-mesaj-gonder", methods=["POST"])
def ogretmen_mesaj_gonder():
    ogretmen = _aktif_ogretmen()
    if not ogretmen:
        return redirect(url_for("ogretmen_bp.ogretmen_giris_sayfasi"))

    raw_oid = request.form.get("ogrenci_id") or session.get("aktif_ogretmen_ogrenci_id")
    if not raw_oid or not str(raw_oid).strip().isdigit() or not ogretmen_ogrenci_yetkili_mi(ogretmen, int(raw_oid)):
        flash("Bu öğrenciye mesaj gönderme yetkiniz bulunmuyor.")
        return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi"))

    ogrenci_id = int(raw_oid)
    try:
        g_ad, g_mime, g_veri = _gorsel_dosyasini_dogrula(request.files.get("soru_gorseli"))
        ogretmen_mesaji_kaydet(
            ogretmen_id=ogretmen["ogretmen_id"],
            ogrenci_id=ogrenci_id,
            gonderen_rol="OGRETMEN",
            ders_adi=request.form.get("ders_adi") or ogretmen["brans"],
            baslik=request.form.get("baslik") or "Öğretmen Yönlendirmesi",
            mesaj_metni=request.form.get("mesaj_metni") or "",
            gorsel_adi=g_ad,
            gorsel_mime=g_mime,
            gorsel_bytes=g_veri,
        )
        flash("📨 Mesajınız öğrencinin okuma panosuna iletildi.")
    except Exception as e:
        flash(f"⚠️ {e}")
    return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi", ogrenci_id=ogrenci_id))


@ogretmen_bp.route("/ogretmen-mesaj-gorsel/<int:mesaj_id>", methods=["GET"])
def ogretmen_mesaj_gorsel_indir(mesaj_id):
    veri = _mesaj_gorsel_getir(mesaj_id)
    if not veri:
        return "Görsel bulunamadı.", 404

    ogretmen = _aktif_ogretmen()
    ogr_id = session.get("aktif_ogrenci_giris_id")
    yetkili = False
    if ogretmen and int(veri["ogretmen_id"]) == int(ogretmen["ogretmen_id"]):
        yetkili = True
    elif ogr_id and int(veri["ogrenci_id"]) == int(ogr_id):
        yetkili = True
    if not yetkili:
        return "Bu görsele erişim yetkiniz yok.", 403

    return Response(
        veri["veri"],
        mimetype=veri["gorsel_mime"],
        headers={"X-Content-Type-Options": "nosniff"},
    )
