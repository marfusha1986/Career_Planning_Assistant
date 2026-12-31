"""
Sürekli MEB Sınav Çekici ve Tüm Sınıf Kademeleri İçin Güncel İnteraktif Deneme Havuzu.

Özellikler:
1. Resmi MEB ODSGM RSS akışı (`rss_duyurular.xml`), ODSGM ana sayfası ve
   MEB/EBA açık sınav arşiv sayfalarından güncel sınav PDF'lerini sürekli keşfeder.
2. `pdftotext` (varsayılan + `-layout`) kullanarak MEB soru kitapçıklarından
   5, 6, 7, 8. sınıf (LGS) ve 9–12. sınıf (Ara Sınıf / SDS / TYT / AYT)
   sorularını ve resmi `CEVAP ANAHTARI` eşleşmelerini çıkarır.
3. Çekilen soruları `INTERNET_SORU_HAVUZU` tablosuna, tam deneme sınavlarını ise
   `MEB_DENEME_HAVUZU` + `MEB_DENEME_SORULARI` tablolarına (ve JSON yedeğine)
   tekilleştirerek kaydeder.
4. Tüm sınıf kademeleri (`ORTAOKUL_5`, `ORTAOKUL_6`, `ORTAOKUL_7`, `LGS`, `SDS`,
   `TYT`, `AYT`) için her zaman güncel interaktif deneme havuzu hazır tutar.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from database import get_db_connection
from deneme_uretici import DENEME_DAGILIMI, SINAV_SURE_DK, SINAV_SURELERI
from internet_soru_havuzu import (
    _json_havuzu_yukle,
    havuza_sorular_ekle,
    soru_cekirdek_hash_hesapla,
    soru_hash_hesapla,
)
from konu_katalogu import KONU_KATALOGU

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'
PROJE_KOKU = os.path.dirname(os.path.abspath(__file__))
MEB_DENEME_JSON_YOLU = os.path.join(PROJE_KOKU, "data", "meb_deneme_havuzu.json")

MEB_RSS_URL = "https://odsgm.meb.gov.tr/meb_iys_dosyalar/xml/rss_duyurular.xml"
MEB_KESIF_SAYFALARI: tuple[str, ...] = (
    "https://odsgm.meb.gov.tr/",
    "https://odsgm.meb.gov.tr/www/2026-2027-egitim-ogretim-yili-acik-ogretim-kurumlari-1-donem-yazili-sinavi-soru-kitapciklari-ve-cevap-anahtarlari-yayimlandi/icerik/1804/tr",
    "https://odsgm.meb.gov.tr/www/20-21-aralik-2025-tarihlerinde-yapilan-acik-ogretim-kurumlari-1-donem-sinavlarinin-soru-kitapciklari-ve-cevap-anahtarlari-yayimlandi/icerik/1522/tr",
    "https://odsgm.meb.gov.tr/www/21-22-aralik-2024-tarihlerinde-yapilan-acik-ogretim-lisesimesleki-acik-ogretim-lisesiacik-ogretim-imam-hatip-lisesi-1-donem-sinavlarinin-soru-kitapciklari-ve-cevap-anahtarlari/icerik/1377/tr",
)

KADEME_TANIMLARI: dict[str, dict[str, Any]] = {
    "LGS": {
        "sinav_turu": "LGS",
        "etiket": "8. Sınıf (LGS)",
        "kisa": "LGS (8. Sınıf)",
        "sure_dk": 155,
        "hedef_soru": 90,
        "min_soru": 80,
    },
    "SDS": {
        "sinav_turu": "SDS",
        "etiket": "9–12. Sınıf (Ara Sınıf / SDS)",
        "kisa": "Ara Sınıf (9–12)",
        "sure_dk": 135,
        "hedef_soru": 100,
        "min_soru": 90,
    },
    "TYT": {
        "sinav_turu": "TYT",
        "etiket": "YKS 1. Oturum (TYT)",
        "kisa": "TYT",
        "sure_dk": 165,
        "hedef_soru": 120,
        "min_soru": 110,
    },
    "AYT": {
        "sinav_turu": "AYT",
        "etiket": "YKS 2. Oturum (AYT)",
        "kisa": "AYT",
        "sure_dk": 180,
        "hedef_soru": 160,
        "min_soru": 120,
    },
}


def sinav_suresi_dk_hesapla(kademe: str | None, soru_sayisi: int | None = None) -> int:
    """Sınav kademesi ve soru sayısına göre resmi süreyi (dakika) döndürür."""
    kad = (kademe or "LGS").strip().upper()
    if kad == "ARA":
        kad = "SDS"
    if kad == "YKS":
        kad = "TYT"
    bilgi = KADEME_TANIMLARI.get(kad, KADEME_TANIMLARI["LGS"])
    temel_sure = int(bilgi.get("sure_dk") or SINAV_SURE_DK.get(kad, 155))
    hedef_soru = int(bilgi.get("hedef_soru") or 90)
    if not soru_sayisi or int(soru_sayisi) <= 0:
        return temel_sure
    adet = int(soru_sayisi)
    if abs(adet - hedef_soru) <= 15:
        return temel_sure
    if adet > hedef_soru + 15:
        return min(240, max(temel_sure, int(round(temel_sure * (adet / max(1, hedef_soru))))))
    return max(15, int(round(temel_sure * (adet / max(1, hedef_soru)))))

_GORSEL_BAGIMLI_IFADELER = (
    "aşağıdaki grafik",
    "yukarıdaki grafik",
    "aşağıdaki şekilde",
    "yukarıdaki şekilde",
    "şekildeki",
    "verilen görsel",
    "aşağıdaki görsel",
    "yukarıdaki görsel",
    "haritada",
    "aşağıdaki harita",
    "yukarıdaki harita",
    "daire grafiğinde",
    "sütun grafiğinde",
    "tablodaki verilere",
    "verilen kroki",
)

_MEB_HAVUZ_LOCK = threading.Lock()
_HAVUZ_VERSIYONU = 1


def meb_havuz_versiyonu_getir() -> int:
    return _HAVUZ_VERSIYONU


def meb_havuz_versiyonu_artir() -> int:
    global _HAVUZ_VERSIYONU
    _HAVUZ_VERSIYONU += 1
    return _HAVUZ_VERSIYONU


def _norm_tr(metin: str) -> str:
    s = " ".join(str(metin or "").strip().lower().split())
    s = s.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _meb_sinav_kod_uret(anahtar: str) -> str:
    return hashlib.sha256(_norm_tr(anahtar).encode("utf-8")).hexdigest()[:32]


def _http_get_bytes(url: str, timeout: int = 10, max_bytes: int = 15_000_000) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "CareerPlanningAssistant-MEBCollector/2.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(max_bytes)


def _json_deneme_havuzu_yukle() -> list[dict[str, Any]]:
    if not os.path.exists(MEB_DENEME_JSON_YOLU):
        return []
    try:
        with open(MEB_DENEME_JSON_YOLU, "r", encoding="utf-8") as f:
            veri = json.load(f)
        return veri if isinstance(veri, list) else []
    except Exception:
        return []


def _json_deneme_havuzu_kaydet(sinavlar: list[dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(MEB_DENEME_JSON_YOLU), exist_ok=True)
    with open(MEB_DENEME_JSON_YOLU, "w", encoding="utf-8") as f:
        json.dump(sinavlar, f, ensure_ascii=False, indent=2)


def meb_sinav_havuzu_semasi_hazirla() -> None:
    """Oracle DB üzerinde MEB_DENEME_HAVUZU ve MEB_DENEME_SORULARI tablolarını oluşturur."""
    conn = get_db_connection()
    if not conn:
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM all_tables
            WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
              AND table_name = 'MEB_DENEME_HAVUZU'
            """
        )
        if int(cur.fetchone()[0] or 0) == 0:
            cur.execute(
                f"""
                CREATE TABLE {SCHEMA}.meb_deneme_havuzu (
                    sinav_id NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                    sinav_kodu VARCHAR2(64) NOT NULL,
                    baslik VARCHAR2(260) NOT NULL,
                    kademe VARCHAR2(30) NOT NULL,
                    sinav_turu VARCHAR2(20) NOT NULL,
                    sinif_etiketi VARCHAR2(80) NOT NULL,
                    kaynak_ad VARCHAR2(180),
                    kaynak_url VARCHAR2(500),
                    yayin_tarihi VARCHAR2(40),
                    soru_sayisi NUMBER(5) DEFAULT 0,
                    sure_dk NUMBER(5) DEFAULT 155,
                    guncel_mi NUMBER(1) DEFAULT 1,
                    cekilme_tarihi TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute(
                f"CREATE UNIQUE INDEX {SCHEMA}.idx_meb_dh_kod ON {SCHEMA}.meb_deneme_havuzu (sinav_kodu)"
            )
            cur.execute(
                f"CREATE INDEX {SCHEMA}.idx_meb_dh_kademe ON {SCHEMA}.meb_deneme_havuzu (kademe, sinav_turu)"
            )
            conn.commit()
        else:
            try:
                cur.execute(
                    f"ALTER TABLE {SCHEMA}.meb_deneme_havuzu ADD (sure_dk NUMBER(5) DEFAULT 155)"
                )
                conn.commit()
            except Exception as alt_e:
                if "ORA-01430" not in str(alt_e):
                    conn.rollback()

        cur.execute(
            """
            SELECT COUNT(*) FROM all_tables
            WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
              AND table_name = 'MEB_DENEME_SORULARI'
            """
        )
        if int(cur.fetchone()[0] or 0) == 0:
            cur.execute(
                f"""
                CREATE TABLE {SCHEMA}.meb_deneme_sorulari (
                    id NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                    sinav_id NUMBER NOT NULL,
                    soru_no NUMBER(5) NOT NULL,
                    oturum VARCHAR2(20) NOT NULL,
                    ders_adi VARCHAR2(120) NOT NULL,
                    konu_adi VARCHAR2(220) NOT NULL,
                    zorluk NUMBER(2) DEFAULT 2,
                    soru_metni CLOB NOT NULL,
                    sik_a VARCHAR2(600),
                    sik_b VARCHAR2(600),
                    sik_c VARCHAR2(600),
                    sik_d VARCHAR2(600),
                    sik_e VARCHAR2(600),
                    dogru_cevap VARCHAR2(5) NOT NULL,
                    aciklama CLOB,
                    soru_hash VARCHAR2(64),
                    CONSTRAINT fk_meb_ds_sinav
                        FOREIGN KEY (sinav_id)
                        REFERENCES {SCHEMA}.meb_deneme_havuzu(sinav_id)
                        ON DELETE CASCADE
                )
                """
            )
            cur.execute(
                f"CREATE INDEX {SCHEMA}.idx_meb_ds_sinav ON {SCHEMA}.meb_deneme_sorulari (sinav_id, soru_no)"
            )
            conn.commit()
    except Exception as e:
        print(f"⚠️ meb_sinav_havuzu şema uyarısı: {e}")
    finally:
        conn.close()


def _mevcut_sinav_kodlari_ve_urller(conn) -> tuple[set[str], set[str]]:
    kodlar: set[str] = set()
    urller: set[str] = set()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute(f"SELECT sinav_kodu, kaynak_url FROM {SCHEMA}.meb_deneme_havuzu")
            for r in cur.fetchall():
                if r[0]:
                    kodlar.add(str(r[0]))
                if r[1]:
                    urller.add(str(r[1]))
        except Exception:
            pass
    for item in _json_deneme_havuzu_yukle():
        if item.get("sinav_kodu"):
            kodlar.add(str(item["sinav_kodu"]))
        if item.get("kaynak_url"):
            urller.add(str(item["kaynak_url"]))
    return kodlar, urller


def _konu_tahmin_et(sinav_turu: str, ders_adi: str, soru_metni: str) -> str:
    """Soru metninden KONU_KATALOGU içindeki en uygun konu adını çıkarır."""
    katalog_tur = "AYT" if ders_adi == "Türk Dili ve Edebiyatı" and sinav_turu == "SDS" else (
        "TYT" if sinav_turu == "SDS" else sinav_turu
    )
    konular = KONU_KATALOGU.get(katalog_tur, {}).get(ders_adi)
    if not konular:
        for alt_tur in ("LGS", "TYT", "AYT"):
            konular = KONU_KATALOGU.get(alt_tur, {}).get(ders_adi)
            if konular:
                break
    if not konular:
        return f"{ders_adi} MEB Kazanım"

    s_norm = _norm_tr(soru_metni)
    d_norm = _norm_tr(ders_adi)

    # Türkçe soruları için doğrudan kavram ve soru kökü eşleştirme
    if "turkce" in d_norm:
        sozcuk_ipuclari = (
            "sozcuk", "sozcugu", "sozcugun", "sozcukler", "kelime",
            "alti cizili soz", "deyim", "atasoz", "mecaz", "gercek anlam",
            "terim anlam", "es anlam", "zit anlam", "karsit anlam", "sestes",
            "kazandigi anlam", "numaralanmis anlam", "hangi anlamda", "anlamina gel",
            "ikileme", "yansima", "ad aktarma", "dolaylama",
        )
        cumle_ipuclari = (
            "neden-sonuc", "amac-sonuc", "kosul-sonuc", "sart", "karsilastirma",
            "oznel", "nesnel", "yakinma", "hayiflanma", "sitem", "oneri", "varsayim",
            "numaralanmis cumlelerden hangisi", "cumlenin anlami",
        )
        if any(p in s_norm for p in ("yazim yanlis", "yazimi", "buyuk harf", "baglac", "birlesik sozcuk")):
            for k in konular:
                if "yazim" in _norm_tr(k):
                    return k
        if any(p in s_norm for p in ("fiilimsi", "eylemsi", "isim-fiil", "sifat-fiil", "zarf-fiil", "ortac", "ulac", "mastar")):
            for k in konular:
                if "fiilimsi" in _norm_tr(k):
                    return k
        if any(p in s_norm for p in ("anlatim bozuk", "duruluk", "gereksiz sozcuk", "ozne yuklem uyum")):
            for k in konular:
                if "bozuklu" in _norm_tr(k):
                    return k
        if any(p in s_norm for p in ("ozne", "yuklem", "nesne", "dolayli tumlec", "zarf tamlayicisi", "ogelerin")):
            for k in konular:
                if "oge" in _norm_tr(k):
                    return k
        if any(p in s_norm for p in sozcuk_ipuclari) and "cumlelerin hangisinde" not in s_norm[:45]:
            for k in konular:
                if "sozcukte anlam" in _norm_tr(k):
                    return k
        if any(p in s_norm for p in ("sozcugun", "sozcugu", "alti cizili soz", "deyim", "atasoz")):
            for k in konular:
                if "sozcukte anlam" in _norm_tr(k):
                    return k
        if any(p in s_norm for p in ("noktalama", "virgul", "noktali virgul", "iki nokta", "kesme isaret", "tirnak")) or (
            "yay ayrac" in s_norm and "anlam" not in s_norm
        ):
            for k in konular:
                if "noktalama" in _norm_tr(k):
                    return k
        if any(p in s_norm for p in cumle_ipuclari):
            for k in konular:
                if "cumlede anlam" in _norm_tr(k):
                    return k
        if any(
            p in s_norm
            for p in (
                "paragraf", "ana dusunce", "ana fikir", "ana fikri", "asil anlatilmak",
                "metinde", "metne gore", "metnin", "parcadan", "parcada", "parcaya gore",
                "deginilmemis", "cikarilamaz", "ulasilamaz", "soylenemez",
                "akisini boz", "dusuncenin akis", "iki paragraf",
                "anlatim bicim", "dusunceyi gelistir", "betimleme", "oykuleme",
                "tanik gosterme", "orneklendirme", "sayisal veri",
            )
        ):
            if any(p in s_norm for p in ("akisini boz", "dusuncenin akis", "iki paragraf", "bos birakilan", "siralam")):
                for k in konular:
                    if "yapi" in _norm_tr(k) or "akis" in _norm_tr(k):
                        return k
            if any(p in s_norm for p in ("anlatim bicim", "dusunceyi gelistir", "betimleme", "oykuleme", "tartisma", "aciklama", "tanik gosterme", "soz sanat", "kisilestirme")):
                for k in konular:
                    if "anlatim" in _norm_tr(k) or "soz sanat" in _norm_tr(k):
                        return k
            for k in konular:
                if "paragraf" in _norm_tr(k):
                    return k

    stop_kelimeler = {"temel", "kavramlar", "veya", "anlam", "turleri", "kurallari", "bilgisi", "ifadeler"}
    en_iyi = None
    en_skor = 0
    for k in konular:
        k_norm = _norm_tr(k)
        kelimeler = [w for w in re.findall(r"[a-z0-9]{4,}", k_norm) if w not in stop_kelimeler]
        skor = sum(1 for w in kelimeler if w in s_norm)
        if skor > en_skor:
            en_skor = skor
            en_iyi = k

    if en_iyi:
        return en_iyi
    if "turkce" in d_norm:
        for k in konular:
            if "paragraf" in _norm_tr(k) and len(s_norm) >= 160:
                return k
        for k in konular:
            if "cumlede anlam" in _norm_tr(k):
                return k
    return konular[0]


def _meb_ders_ve_kademe_coz(ham_baslik: str, varsayilan_ortaokul_mu: bool) -> tuple[str, str, str] | None:
    """
    MEB PDF başlığından (örn. '(831) MATEMATİK – 8', '(421) FİZİK – 1')
    (kademe, ders_adi, sinav_turu) döndürür; meslek/alan dışı seçmelileri None döndürür.
    """
    norm = _norm_tr(ham_baslik)
    if any(x in norm for x in ("almanca", "fransizca", "mesleki", "osmanli", "akaid", "kelam", "siyer", "peygamber")):
        return None

    m_seviye = re.search(r"[-–]\s*(\d+)\s*$", norm)
    seviye_no = int(m_seviye.group(1)) if m_seviye else None

    if "turkce" in norm:
        ders_adi = "Türkçe"
    elif "turk dili ve edebiyati" in norm or "edebiyat" in norm:
        ders_adi = "Türk Dili ve Edebiyatı"
    elif "inkilap" in norm:
        ders_adi = "T.C. İnkılap Tarihi"
    elif "din kul" in norm:
        ders_adi = "Din Kültürü"
    elif "sosyal" in norm:
        ders_adi = "Tarih" if not varsayilan_ortaokul_mu else "T.C. İnkılap Tarihi"
    elif "ingilizce" in norm:
        ders_adi = "Yabancı Dil"
    elif "matematik" in norm:
        ders_adi = "Matematik"
    elif "fen bil" in norm:
        ders_adi = "Fen Bilimleri"
    elif "fizik" in norm:
        ders_adi = "Fizik"
    elif "kimya" in norm:
        ders_adi = "Kimya"
    elif "biyoloji" in norm:
        ders_adi = "Biyoloji"
    elif "tarih" in norm:
        ders_adi = "Tarih"
    elif "cografya" in norm:
        ders_adi = "Coğrafya"
    elif "felsefe" in norm or "mantik" in norm:
        ders_adi = "Felsefe"
    else:
        return None

    if varsayilan_ortaokul_mu:
        if seviye_no in (5, 6, 7):
            return None
        return "LGS", ders_adi, "LGS"

    if seviye_no is not None and seviye_no >= 5:
        if ders_adi in ("Türk Dili ve Edebiyatı", "Tarih", "Coğrafya", "Felsefe"):
            return "AYT", ders_adi, "AYT"
        if ders_adi in ("Matematik", "Fizik", "Kimya", "Biyoloji"):
            return "AYT", f"AYT {ders_adi}", "AYT"
        if ders_adi == "Din Kültürü":
            return "AYT", "Din Kültürü ve Ahlak Bilgisi", "AYT"

    if seviye_no in (1, 2) and ders_adi in ("Türkçe", "Matematik", "Fizik", "Kimya", "Biyoloji", "Tarih", "Coğrafya", "Felsefe", "Din Kültürü"):
        return "SDS", ders_adi, "SDS"

    return "SDS", ders_adi, "SDS"


def _soru_metni_uygun_mu(stem: str, siklar: dict[str, str]) -> bool:
    if len(stem) < 18 or len(stem) > 1200:
        return False
    if any(not v or len(v) > 550 for v in siklar.values()):
        return False
    s_norm = stem.lower()
    if any(g in s_norm for g in _GORSEL_BAGIMLI_IFADELER):
        return False
    if len(set(siklar.values())) < 3:
        return False
    return True


def _cevap_anahtari_coz(txt_layout: str) -> dict[tuple[str, str], dict[int, str]]:
    """`pdftotext -layout` çıktısındaki sütun hizalı CEVAP ANAHTARI bloklarını çözer."""
    ak_idx = txt_layout.find("CEVAP ANAHTARI", max(0, len(txt_layout) // 2))
    if ak_idx == -1:
        ak_idx = txt_layout.find("CEVAP ANAHTARI")
    if ak_idx == -1:
        return {}

    lines = txt_layout[ak_idx:].splitlines()
    answers_by_key: dict[tuple[str, str], dict[int, str]] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        matches = list(re.finditer(r"\((\d{3})\)\s*([^\(\n]{2,45})", line))
        if matches:
            cols = [(m.start(), m.group(1), " ".join(m.group(2).split())) for m in matches]
            j = i + 1
            while j < len(lines):
                if re.search(r"\(\d{3}\)", lines[j]) or "CEVAP ANAHTARI" in lines[j]:
                    break
                for idx_c, (pos, code, subj) in enumerate(cols):
                    start_col = max(0, pos - 8)
                    end_col = cols[idx_c + 1][0] - 8 if idx_c + 1 < len(cols) else len(lines[j]) + 20
                    seg = lines[j][start_col:end_col]
                    ans_m = re.search(r"\b(\d{1,2})\s*\.\s*([A-E])\b", seg)
                    if ans_m:
                        first_tok = _norm_tr(subj.split()[0] if subj else "")
                        key = (code, first_tok)
                        answers_by_key.setdefault(key, {})[int(ans_m.group(1))] = ans_m.group(2)
                j += 1
            i = j
        else:
            i += 1
    return answers_by_key


def meb_pdf_sorularini_ayristir(
    pdf_bytes: bytes,
    kaynak_url: str,
    kaynak_baslik: str = "MEB Sınav Kitapçığı",
) -> dict[str, list[dict[str, Any]]]:
    """
    MEB resmi soru kitapçığı PDF'inden `pdftotext` ile kademelere göre doğrulanmış
    soruları ve cevap anahtarını ayırır. Dönüş: {kademe: [soru_dict, ...]}.
    """
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF"):
        return {}

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        tf.write(pdf_bytes)
        tpath = tf.name

    try:
        r_raw = subprocess.run(["pdftotext", tpath, "-"], capture_output=True, text=True, timeout=25)
        r_lay = subprocess.run(["pdftotext", "-layout", tpath, "-"], capture_output=True, text=True, timeout=25)
        if r_raw.returncode != 0 or not r_raw.stdout:
            return {}
        txt_raw = r_raw.stdout
        txt_lay = r_lay.stdout or txt_raw
        # İki sütunlu MEB kitapçıklarında sütun karışmasını önlemek için sayfa ortasından bölerek birleştir
        try:
            r_info = subprocess.run(["pdfinfo", tpath], capture_output=True, text=True, timeout=10)
            m_sz = re.search(r"Page size:\s*([\d.]+)\s*x\s*([\d.]+)", r_info.stdout or "")
            if m_sz:
                pg_w, pg_h = float(m_sz.group(1)), float(m_sz.group(2))
                mid_x = int(pg_w // 2)
                if mid_x >= 200:
                    r_col_l = subprocess.run(
                        ["pdftotext", "-x", "0", "-y", "0", "-W", str(mid_x), "-H", str(int(pg_h) + 10), tpath, "-"],
                        capture_output=True,
                        text=True,
                        timeout=25,
                    )
                    r_col_r = subprocess.run(
                        ["pdftotext", "-x", str(mid_x), "-y", "0", "-W", str(int(pg_w - mid_x) + 10), "-H", str(int(pg_h) + 10), tpath, "-"],
                        capture_output=True,
                        text=True,
                        timeout=25,
                    )
                    if r_col_l.returncode == 0 and r_col_r.returncode == 0 and r_col_l.stdout:
                        merged_pages = [
                            pl + "\n" + pr
                            for pl, pr in zip(r_col_l.stdout.split("\f"), r_col_r.stdout.split("\f"))
                        ]
                        txt_merged = "\n".join(merged_pages)
                        if len(txt_merged) > len(txt_raw) * 0.6:
                            txt_raw = txt_merged
        except Exception:
            pass
    except Exception:
        return {}
    finally:
        try:
            os.unlink(tpath)
        except OSError:
            pass

    answers_by_key = _cevap_anahtari_coz(txt_lay)
    if not answers_by_key:
        return {}

    varsayilan_ortaokul = "ortaokul" in _norm_tr(kaynak_url + " " + txt_raw[:1500])
    body_start = txt_raw.find("AÇMAYINIZ.")
    if body_start != -1:
        body_start += len("AÇMAYINIZ.")
    else:
        body_start = txt_raw.find("BAŞLAYINIZ DENMEDEN")
        if body_start == -1:
            body_start = min(len(txt_raw), 1200)
    body_end = txt_raw.find("CEVAP ANAHTARI", max(body_start, len(txt_raw) // 2))
    if body_end == -1:
        body_end = len(txt_raw)
    body = txt_raw[body_start:body_end]

    sec_pat = re.compile(r"\n\s*\((\d{3})\)\s*([^\n]+)")
    parts = list(sec_pat.finditer(body))
    kademe_sorulari: dict[str, list[dict[str, Any]]] = {}
    gorulen_hash: set[str] = set()

    for idx_p, m in enumerate(parts):
        code = m.group(1)
        subj = " ".join(m.group(2).split())
        cozum = _meb_ders_ve_kademe_coz(subj, varsayilan_ortaokul)
        if not cozum:
            continue
        kademe, ders_adi, sinav_turu = cozum
        first_tok = _norm_tr(subj.split()[0] if subj else "")
        ans_map = answers_by_key.get((code, first_tok), {})
        if not ans_map:
            continue

        s_start = m.end()
        s_end = parts[idx_p + 1].start() if idx_p + 1 < len(parts) else len(body)
        chunk = re.sub(
            r"ÖLÇME,\s*DEĞERLENDİRME\s*VE\s*SINAV\s*HİZMETLERİ\s*GENEL\s*MÜDÜRLÜĞÜ",
            " ",
            body[s_start:s_end],
        )
        q_matches = list(re.finditer(r"(?:^|\n)\s*(\d{1,2})\.\s+", chunk))
        max_qno = max(ans_map.keys())
        seen_qnos: set[int] = set()

        for qi, qm in enumerate(q_matches):
            qno = int(qm.group(1))
            if qno not in ans_map or qno in seen_qnos or qno > max_qno:
                continue
            q_end = q_matches[qi + 1].start() if qi + 1 < len(q_matches) else len(chunk)
            q_blk = chunk[qm.end():q_end].strip()
            opt_hits = list(re.finditer(r"(?:^|\s)([A-E])\)\s*", q_blk))
            if len(opt_hits) < 4:
                continue
            stem = " ".join(q_blk[:opt_hits[0].start()].split())
            opts: dict[str, str] = {}
            for oi, om in enumerate(opt_hits):
                h = om.group(1)
                if h in opts:
                    continue
                o_end = opt_hits[oi + 1].start() if oi + 1 < len(opt_hits) else len(q_blk)
                val = " ".join(q_blk[om.end():o_end].split())
                if val:
                    opts[h] = val

            dogru = ans_map.get(qno)
            if not dogru or dogru not in opts or not all(x in opts for x in ("A", "B", "C", "D")):
                continue
            if not _soru_metni_uygun_mu(stem, opts):
                continue

            sh = soru_hash_hesapla(stem)
            if sh in gorulen_hash:
                continue
            gorulen_hash.add(sh)
            seen_qnos.add(qno)

            konu_adi = _konu_tahmin_et(sinav_turu, ders_adi, stem)
            sirali_siklar = {h: opts[h] for h in ("A", "B", "C", "D", "E") if h in opts}
            kademe_sorulari.setdefault(kademe, []).append(
                {
                    "sinav_turu": sinav_turu,
                    "kademe": kademe,
                    "ders_adi": ders_adi,
                    "konu_adi": konu_adi,
                    "zorluk": 3 if kademe == "LGS" else 3,
                    "oturum": sinav_turu,
                    "soru": stem,
                    "siklar": sirali_siklar,
                    "dogru": dogru,
                    "aciklama": f"{kaynak_baslik} resmi MEB cevap anahtarı: {dogru} ({ders_adi}).",
                    "kaynak_ad": kaynak_baslik[:150],
                    "kaynak_url": kaynak_url[:400],
                    "cesit": "MEB Resmi Sınav",
                    "soru_hash": sh,
                    "cekirdek_hash": soru_cekirdek_hash_hesapla(stem),
                }
            )
    return kademe_sorulari


def meb_sinav_kaynaklarini_kesfet(max_sayfa: int = 12) -> list[dict[str, str]]:
    """
    MEB ODSGM RSS akışı ve resmi sınav sayfalarından güncel sınav PDF bağlantılarını keşfeder.
    Dönüş: [{'baslik': ..., 'page_url': ..., 'pdf_url': ..., 'yayin_tarihi': ...}, ...]
    """
    kesif_sayfalari: list[tuple[str, str, str]] = []
    gorulen_sayfa: set[str] = set()

    # 1) Öncelikle doğrudan PDF kitapçığı barındıran resmi MEB arşiv sayfaları
    for sabit in MEB_KESIF_SAYFALARI:
        if sabit not in gorulen_sayfa:
            gorulen_sayfa.add(sabit)
            kesif_sayfalari.append(("MEB ODSGM Sınav Arşivi", sabit, ""))

    # 2) Resmi ODSGM RSS akışı (yalnızca soru kitapçığı / örnek soru içeren sayfalar)
    try:
        rss_bytes = _http_get_bytes(MEB_RSS_URL, timeout=6, max_bytes=500_000)
        root = ET.fromstring(rss_bytes)
        for it in root.findall(".//item"):
            title = " ".join((it.findtext("title") or "").split())
            link = (it.findtext("link") or "").strip()
            pub = (it.findtext("pubDate") or "").strip()[:25]
            t_low = _norm_tr(title)
            if any(x in t_low for x in ("kilavuz", "tarih", "toplanti", "uzman", "burs", "basvuru")):
                continue
            if link and any(k in t_low for k in ("soru kitap", "cevap anahtar", "lgs", "bursluluk", "ornek soru", "yazili sinav")):
                if link not in gorulen_sayfa:
                    gorulen_sayfa.add(link)
                    kesif_sayfalari.append((title or "MEB ODSGM Sınav Duyurusu", link, pub))
    except Exception:
        pass

    pdf_kayitlari: list[dict[str, str]] = []
    gorulen_pdf: set[str] = set()
    yasakli_pdf = ("bgys", "kys", "alte_", "takvim", "kilavuz", "yonerge")

    for baslik, page_url, pub in kesif_sayfalari[:max_sayfa]:
        try:
            html = _http_get_bytes(page_url, timeout=6, max_bytes=500_000).decode("utf-8", "ignore")
        except Exception:
            continue

        # Ana sayfada yeni icerik linklerini de keşfe ekle
        if page_url.rstrip("/") == "https://odsgm.meb.gov.tr":
            for rel in re.findall(r'(?:https?://odsgm\.meb\.gov\.tr)?(/www/[^"\']+/icerik/\d+(?:/tr)?)', html, re.I):
                tam_rel = urllib.parse.urljoin("https://odsgm.meb.gov.tr/", rel)
                r_low = _norm_tr(tam_rel)
                if any(k in r_low for k in ("soru-kitap", "cevap-anahtar", "ornek-soru", "bursluluk")):
                    if tam_rel not in gorulen_sayfa and len(kesif_sayfalari) < max_sayfa + 4:
                        gorulen_sayfa.add(tam_rel)
                        kesif_sayfalari.append(("MEB Güncel Sınav", tam_rel, ""))

        for raw_pdf in re.findall(r'(?:https?://[^\s"\'<>]+|/meb_iys_dosyalar/[^\s"\'<>]+)\.pdf', html, re.I):
            tam_pdf = urllib.parse.urljoin(page_url, raw_pdf)
            p_low = _norm_tr(tam_pdf)
            if any(y in p_low for y in yasakli_pdf):
                continue
            if tam_pdf in gorulen_pdf:
                continue
            if not any(k in p_low for k in ("oturum", "ortaokul", "lise", "lgs", "sinav", "soru", "acikogretim")):
                continue
            gorulen_pdf.add(tam_pdf)
            pdf_kayitlari.append(
                {
                    "baslik": baslik,
                    "page_url": page_url,
                    "pdf_url": tam_pdf,
                    "yayin_tarihi": pub or datetime.now().strftime("%d.%m.%Y"),
                }
            )
    return pdf_kayitlari


def _deneme_sinavini_kaydet(
    sinav_kodu: str,
    baslik: str,
    kademe: str,
    sinav_turu: str,
    sorular: list[dict[str, Any]],
    kaynak_ad: str,
    kaynak_url: str = "",
    yayin_tarihi: str = "",
    sure_dk: int | None = None,
    json_guncelle: bool = True,
) -> int | None:
    if not sorular:
        return None
    meb_sinav_havuzu_semasi_hazirla()
    bilgi = KADEME_TANIMLARI.get(kademe, KADEME_TANIMLARI["LGS"])
    sinif_etiketi = bilgi["etiket"]
    yayin_t = (yayin_tarihi or datetime.now().strftime("%d.%m.%Y"))[:40]

    temiz_sorular: list[dict[str, Any]] = []
    gorulen: set[str] = set()
    for idx, s in enumerate(sorular, 1):
        metin = " ".join(str(s.get("soru") or s.get("soru_metni") or "").split())
        siklar = dict(s.get("siklar") or {})
        dogru = str(s.get("dogru") or s.get("dogru_cevap") or "A").strip().upper()
        if not metin or dogru not in siklar:
            continue
        sh = s.get("soru_hash") or soru_hash_hesapla(metin)
        if sh in gorulen:
            continue
        gorulen.add(sh)
        temiz_sorular.append(
            {
                "soru_no": len(temiz_sorular) + 1,
                "oturum": str(s.get("oturum") or sinav_turu)[:20],
                "ders_adi": str(s.get("ders_adi") or "Genel")[:120],
                "konu_adi": str(s.get("konu_adi") or "Genel")[:220],
                "zorluk": max(1, min(4, int(s.get("zorluk") or 2))),
                "soru": metin,
                "siklar": siklar,
                "dogru": dogru[:5],
                "aciklama": str(s.get("aciklama") or f"Doğru cevap {dogru}."),
                "soru_hash": sh,
            }
        )

    if not temiz_sorular:
        return None

    hesaplanan_sure = int(sure_dk or sinav_suresi_dk_hesapla(kademe, len(temiz_sorular)))
    sure_bilgi = f"{hesaplanan_sure} Dakika • {len(temiz_sorular)} Soru"

    sinav_id_donen: int | None = None
    conn = get_db_connection()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT sinav_id FROM {SCHEMA}.meb_deneme_havuzu WHERE sinav_kodu = :1",
                (sinav_kodu[:64],),
            )
            mevcut_r = cur.fetchone()
            if mevcut_r:
                sinav_id_donen = int(mevcut_r[0])
            else:
                id_var = cur.var(int)
                cur.execute(
                    f"""
                    INSERT INTO {SCHEMA}.meb_deneme_havuzu (
                        sinav_kodu, baslik, kademe, sinav_turu, sinif_etiketi,
                        kaynak_ad, kaynak_url, yayin_tarihi, soru_sayisi, sure_dk, guncel_mi
                    ) VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, 1)
                    RETURNING sinav_id INTO :11
                    """,
                    (
                        sinav_kodu[:64],
                        baslik[:260],
                        kademe[:30],
                        sinav_turu[:20],
                        sinif_etiketi[:80],
                        kaynak_ad[:180],
                        kaynak_url[:500],
                        yayin_t,
                        len(temiz_sorular),
                        hesaplanan_sure,
                        id_var,
                    ),
                )
                raw_id = id_var.getvalue()
                sinav_id_donen = int(raw_id[0] if isinstance(raw_id, list) else raw_id)

                rows = [
                    (
                        sinav_id_donen,
                        q["soru_no"],
                        q["oturum"],
                        q["ders_adi"],
                        q["konu_adi"],
                        q["zorluk"],
                        q["soru"],
                        str(q["siklar"].get("A") or "")[:600],
                        str(q["siklar"].get("B") or "")[:600],
                        str(q["siklar"].get("C") or "")[:600],
                        str(q["siklar"].get("D") or "")[:600],
                        str(q["siklar"].get("E") or "")[:600] if q["siklar"].get("E") else None,
                        q["dogru"],
                        q["aciklama"],
                        q["soru_hash"][:64],
                    )
                    for q in temiz_sorular
                ]
                cur.executemany(
                    f"""
                    INSERT INTO {SCHEMA}.meb_deneme_sorulari (
                        sinav_id, soru_no, oturum, ders_adi, konu_adi, zorluk,
                        soru_metni, sik_a, sik_b, sik_c, sik_d, sik_e,
                        dogru_cevap, aciklama, soru_hash
                    ) VALUES (
                        :1, :2, :3, :4, :5, :6,
                        :7, :8, :9, :10, :11, :12,
                        :13, :14, :15
                    )
                    """,
                    rows,
                )
                conn.commit()
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"⚠️ meb_deneme_havuzu kayıt uyarısı: {e}")
        finally:
            conn.close()

    if json_guncelle:
        mevcut_json = _json_deneme_havuzu_yukle()
        if not any(x.get("sinav_kodu") == sinav_kodu for x in mevcut_json):
            fallback_id = sinav_id_donen or (max((int(x.get("sinav_id") or 0) for x in mevcut_json), default=0) + 1)
            mevcut_json.append(
                {
                    "sinav_id": fallback_id,
                    "sinav_kodu": sinav_kodu,
                    "baslik": baslik,
                    "kademe": kademe,
                    "sinav_turu": sinav_turu,
                    "sinif_etiketi": sinif_etiketi,
                    "kaynak_ad": kaynak_ad,
                    "kaynak_url": kaynak_url,
                    "yayin_tarihi": yayin_t,
                    "soru_sayisi": len(temiz_sorular),
                    "sure_dk": hesaplanan_sure,
                    "sure_bilgi": sure_bilgi,
                    "guncel_mi": True,
                    "cekilme_tarihi": datetime.now().strftime("%d.%m.%Y %H:%M"),
                    "sorular": temiz_sorular,
                }
            )
            _json_deneme_havuzu_kaydet(mevcut_json)
            if sinav_id_donen is None:
                sinav_id_donen = fallback_id

    return sinav_id_donen


def _havuzdan_tum_sorulari_yukle() -> list[dict[str, Any]]:
    """INTERNET_SORU_HAVUZU (DB) ve JSON havuzundaki soruları tek seferde yükler."""
    havuz: list[dict[str, Any]] = []
    gorulen: set[str] = set()
    conn = get_db_connection()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT sinav_turu, ders_adi, konu_adi, zorluk, soru_metni,
                       sik_a, sik_b, sik_c, sik_d, sik_e, dogru_cevap, aciklama, kaynak_ad, soru_hash
                FROM {SCHEMA}.internet_soru_havuzu
                ORDER BY soru_id DESC
                """
            )
            for r in cur.fetchall():
                metin = r[4].read() if hasattr(r[4], "read") else str(r[4] or "")
                acik = r[11].read() if hasattr(r[11], "read") else str(r[11] or "")
                siklar = {"A": r[5] or "", "B": r[6] or "", "C": r[7] or "", "D": r[8] or ""}
                if r[9]:
                    siklar["E"] = r[9]
                sh = r[13] or soru_hash_hesapla(metin)
                if not metin or sh in gorulen:
                    continue
                gorulen.add(sh)
                havuz.append(
                    {
                        "sinav_turu": str(r[0] or "LGS").upper(),
                        "ders_adi": str(r[1] or "Genel"),
                        "konu_adi": str(r[2] or "Genel"),
                        "zorluk": int(r[3] or 2),
                        "soru": metin,
                        "siklar": siklar,
                        "dogru": str(r[10] or "A"),
                        "aciklama": acik,
                        "kaynak_ad": r[12] or "MEB Havuzu",
                        "soru_hash": sh,
                    }
                )
        except Exception:
            pass
        finally:
            conn.close()

    for item in _json_havuzu_yukle():
        metin = str(item.get("soru") or "")
        sh = item.get("soru_hash") or soru_hash_hesapla(metin)
        if not metin or sh in gorulen:
            continue
        gorulen.add(sh)
        havuz.append(
            {
                "sinav_turu": str(item.get("sinav_turu") or "LGS").upper(),
                "ders_adi": str(item.get("ders_adi") or "Genel"),
                "konu_adi": str(item.get("konu_adi") or "Genel"),
                "zorluk": int(item.get("zorluk") or 2),
                "soru": metin,
                "siklar": dict(item.get("siklar") or {}),
                "dogru": str(item.get("dogru") or "A"),
                "aciklama": str(item.get("aciklama") or ""),
                "kaynak_ad": str(item.get("kaynak_ad") or "MEB Havuzu"),
                "soru_hash": sh,
            }
        )
    return havuz


def _ders_eslesir_mi(hedef_kademe: str, hedef_ders: str, aday_tur: str, aday_ders: str) -> bool:
    hd = _norm_tr(hedef_ders)
    ad = _norm_tr(aday_ders)
    if hd == ad:
        return True
    if hedef_kademe == "LGS" and hd == "t.c. inkilap tarihi" and aday_tur == "LGS":
        return ad in ("t.c. inkilap tarihi", "tc inkilap tarihi", "inkilap tarihi", "tarih")
    if hedef_kademe == "AYT" and aday_tur == "AYT" and hd.startswith("ayt "):
        return ad == hd[4:].strip()
    return False


def _kademe_havuz_denemesi_derle(kademe: str, batch_etiketi: str) -> list[dict[str, Any]]:
    """
    Tüm sınıf kademeleri (LGS: 90, SDS: 100, TYT: 120, AYT: 160 soru) için
    resmi ders ve soru sayısı dağılımına birebir uygun tam kapsamlı deneme üretir.
    Öncelik MEB/İnternet soru havuzundadır; eksik kalan ders kotası kendi
    konu kataloğundan tamamlanır.
    """
    kad = (kademe or "LGS").strip().upper()
    if kad not in KADEME_TANIMLARI:
        kad = "LGS"
    bilgi = KADEME_TANIMLARI[kad]
    sinav_turu = bilgi["sinav_turu"]
    plan = DENEME_DAGILIMI.get(kad, DENEME_DAGILIMI["LGS"])
    havuz = _havuzdan_tum_sorulari_yukle()

    if kad == "LGS":
        tur_oncelik = ("LGS",)
    elif kad == "TYT":
        tur_oncelik = ("TYT", "SDS")
    elif kad == "AYT":
        tur_oncelik = ("AYT",)
    else:
        tur_oncelik = ("SDS", "TYT", "AYT")

    if kad == "SDS":
        katalog_dersler = dict(KONU_KATALOGU.get("TYT", {}))
        if "Türk Dili ve Edebiyatı" in KONU_KATALOGU.get("AYT", {}):
            katalog_dersler["Türk Dili ve Edebiyatı"] = KONU_KATALOGU["AYT"]["Türk Dili ve Edebiyatı"]
    else:
        katalog_dersler = KONU_KATALOGU.get(kad, {})

    batch_offset = int(hashlib.md5(f"{kad}|{batch_etiketi}".encode("utf-8")).hexdigest()[:6], 16)
    tum_sorular: list[dict[str, Any]] = []
    gorulen: set[str] = set()
    gorulen_cekirdek: set[str] = set()

    for ders_idx, (ders_adi, hedef_adet, bolum_adi) in enumerate(plan):
        ders_sorulari: list[dict[str, Any]] = []
        oncelik_listesi = (
            ("AYT", "SDS", "TYT")
            if (kad == "SDS" and ders_adi == "Türk Dili ve Edebiyatı")
            else tur_oncelik
        )

        # 1) MEB / İnternet havuzundan ilgili dersin sorularını öncelik sırasına göre topla
        adaylar: list[dict[str, Any]] = []
        for t_onc in oncelik_listesi:
            for item in havuz:
                if item["sinav_turu"] != t_onc:
                    continue
                if _ders_eslesir_mi(kad, ders_adi, item["sinav_turu"], item["ders_adi"]):
                    adaylar.append(item)

        if adaylar:
            kaydirma = (batch_offset + ders_idx) % len(adaylar)
            donen_adaylar = adaylar[kaydirma:] + adaylar[:kaydirma]
            for item in donen_adaylar:
                sh = item["soru_hash"]
                ch = soru_cekirdek_hash_hesapla(item["soru"])
                if sh in gorulen or ch in gorulen_cekirdek:
                    continue
                siklar = dict(item["siklar"] or {})
                if kad == "LGS" and "E" in siklar and item.get("dogru") != "E":
                    siklar.pop("E", None)
                if not siklar or item.get("dogru") not in siklar:
                    continue
                gorulen.add(sh)
                gorulen_cekirdek.add(ch)
                ders_sorulari.append(
                    {
                        "oturum": sinav_turu,
                        "ders_adi": ders_adi,
                        "konu_adi": str(item.get("konu_adi") or ders_adi),
                        "bolum_adi": bolum_adi,
                        "zorluk": int(item.get("zorluk") or 2),
                        "soru": item["soru"],
                        "siklar": siklar,
                        "dogru": str(item.get("dogru") or "A"),
                        "aciklama": str(item.get("aciklama") or ""),
                        "soru_hash": sh,
                    }
                )
                if len(ders_sorulari) >= hedef_adet:
                    break

        # 2) Eksik kalan ders kotasını kendi konu kataloğundan tamamla
        if len(ders_sorulari) < hedef_adet:
            from konu_icerik import konu_calisma_paketi_uret

            konular = katalog_dersler.get(ders_adi) or [ders_adi]
            paket_tur = (
                "AYT"
                if (kad == "SDS" and ders_adi == "Türk Dili ve Edebiyatı")
                else ("TYT" if kad == "SDS" else kad)
            )
            konu_sayisi = len(konular)
            tur_no = 0
            while len(ders_sorulari) < hedef_adet and tur_no < 4:
                for k_idx in range(konu_sayisi):
                    if len(ders_sorulari) >= hedef_adet:
                        break
                    konu_adi = konular[(k_idx + batch_offset) % konu_sayisi]
                    kalan = hedef_adet - len(ders_sorulari)
                    paket = konu_calisma_paketi_uret(
                        ders_adi=ders_adi,
                        konu_adi=konu_adi,
                        sinav_turu=paket_tur,
                        hedef_soru_sayisi=min(12, max(2, kalan)),
                        test_no=((batch_offset + k_idx + tur_no * 5) % 20) + 1,
                        ogrenci_id=None,
                        gecmisi_kaydet=False,
                        tekrarsiz=False,
                        havuz_modu="deneme",
                        ek_haric_hashler=gorulen,
                    )
                    for s in paket.get("sorular", []):
                        metin = " ".join(str(s.get("soru") or "").split())
                        sh = s.get("soru_hash") or soru_hash_hesapla(metin)
                        ch = soru_cekirdek_hash_hesapla(metin)
                        if not metin or sh in gorulen or ch in gorulen_cekirdek:
                            continue
                        gorulen.add(sh)
                        gorulen_cekirdek.add(ch)
                        ders_sorulari.append(
                            {
                                "oturum": sinav_turu,
                                "ders_adi": ders_adi,
                                "konu_adi": konu_adi,
                                "bolum_adi": bolum_adi,
                                "zorluk": int(s.get("zorluk") or 2),
                                "soru": metin,
                                "siklar": dict(s.get("siklar") or {}),
                                "dogru": str(s.get("dogru") or "A"),
                                "aciklama": str(s.get("aciklama") or ""),
                                "soru_hash": sh,
                            }
                        )
                        if len(ders_sorulari) >= hedef_adet:
                            break
                tur_no += 1

        ders_sorulari.sort(key=lambda q: int(q.get("zorluk") or 2))
        tum_sorular.extend(ders_sorulari[:hedef_adet])

    for i, q in enumerate(tum_sorular, 1):
        q["soru_no"] = i
    return tum_sorular


def meb_eksik_denemeleri_temizle(json_guncelle: bool = True) -> int:
    """
    Eski 30 soruluk veya tekil/eksik parça halindeki MEB deneme sınavlarını
    hem Oracle DB'den hem de JSON yedeğinden temizler ve mevcut sınavlara süre ekler.
    """
    meb_sinav_havuzu_semasi_hazirla()
    silinen = 0
    conn = get_db_connection()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT sinav_id, kademe, soru_sayisi, sure_dk, baslik, yayin_tarihi FROM {SCHEMA}.meb_deneme_havuzu ORDER BY sinav_id DESC"
            )
            sil_idler: list[int] = []
            guncelle_sure: list[tuple[int, int]] = []
            gorulen_gunluk: set[tuple[str, str]] = set()
            for r in cur.fetchall():
                sid = int(r[0])
                kad = str(r[1] or "LGS").upper()
                adet = int(r[2] or 0)
                sure_val = int(r[3] or 0) if r[3] is not None else 0
                baslik_val = str(r[4] or "")
                yayin_val = str(r[5] or "")
                min_esik = int(KADEME_TANIMLARI.get(kad, KADEME_TANIMLARI["LGS"]).get("min_soru") or 80)
                if adet < min_esik or adet <= 40:
                    sil_idler.append(sid)
                    continue
                if baslik_val.startswith("MEB Güncel Havuz Denemesi"):
                    anahtar = (kad, yayin_val)
                    if anahtar in gorulen_gunluk:
                        sil_idler.append(sid)
                        continue
                    gorulen_gunluk.add(anahtar)
                beklenen_sure = sinav_suresi_dk_hesapla(kad, adet)
                if sure_val != beklenen_sure:
                    guncelle_sure.append((beklenen_sure, sid))

            for sid in sil_idler:
                cur.execute(f"DELETE FROM {SCHEMA}.meb_deneme_sorulari WHERE sinav_id = :1", (sid,))
                cur.execute(f"DELETE FROM {SCHEMA}.meb_deneme_havuzu WHERE sinav_id = :1", (sid,))
                silinen += 1
            for y_sure, sid in guncelle_sure:
                cur.execute(
                    f"UPDATE {SCHEMA}.meb_deneme_havuzu SET sure_dk = :1 WHERE sinav_id = :2",
                    (y_sure, sid),
                )
            if sil_idler or guncelle_sure:
                conn.commit()
        except Exception as e:
            conn.rollback()
            print(f"⚠️ meb_eksik_denemeleri_temizle DB uyarısı: {e}")
        finally:
            conn.close()

    if json_guncelle:
        mevcut_json = _json_deneme_havuzu_yukle()
        temiz_json: list[dict[str, Any]] = []
        degisti = False
        gorulen_gunluk_j: set[tuple[str, str]] = set()
        for item in reversed(mevcut_json):
            kad = str(item.get("kademe") or "LGS").upper()
            adet = int(item.get("soru_sayisi") or len(item.get("sorular") or []))
            baslik_val = str(item.get("baslik") or "")
            yayin_val = str(item.get("yayin_tarihi") or "")
            min_esik = int(KADEME_TANIMLARI.get(kad, KADEME_TANIMLARI["LGS"]).get("min_soru") or 80)
            if adet < min_esik or adet <= 40:
                degisti = True
                silinen += 1
                continue
            if baslik_val.startswith("MEB Güncel Havuz Denemesi"):
                anahtar = (kad, yayin_val)
                if anahtar in gorulen_gunluk_j:
                    degisti = True
                    silinen += 1
                    continue
                gorulen_gunluk_j.add(anahtar)
            beklenen_sure = sinav_suresi_dk_hesapla(kad, adet)
            if int(item.get("sure_dk") or 0) != beklenen_sure:
                item["sure_dk"] = beklenen_sure
                item["sure_bilgi"] = f"{beklenen_sure} Dakika • {adet} Soru"
                degisti = True
            temiz_json.append(item)
        if degisti:
            temiz_json.reverse()
            _json_deneme_havuzu_kaydet(temiz_json)

    return silinen


def meb_sinavlari_cek_ve_havuzu_guncelle(
    web_tara: bool = True,
    zorla: bool = False,
    max_pdf: int = 8,
    json_guncelle: bool = True,
) -> dict[str, Any]:
    """
    MEB'den resmi sınav kitapçıklarını (Ortaokul 5-8, Lise 9-12) sürekli çeker,
    soru havuzunu (`INTERNET_SORU_HAVUZU`) ve tam kapsamlı interaktif deneme havuzunu
    (`MEB_DENEME_HAVUZU`) tüm sınıf kademeleri için güncel tutar.
    """
    with _MEB_HAVUZ_LOCK:
        meb_sinav_havuzu_semasi_hazirla()
        silinen_eksik = meb_eksik_denemeleri_temizle(json_guncelle=json_guncelle)
        conn = get_db_connection()
        mevcut_kodlar, mevcut_urller = _mevcut_sinav_kodlari_ve_urller(conn)
        if conn:
            conn.close()

        cekilen_pdf_sayisi = 0
        eklenen_sinav_sayisi = 0
        eklenen_havuz_soru = 0
        islenen_kaynaklar: list[dict[str, Any]] = []

        if web_tara:
            kesifler = meb_sinav_kaynaklarini_kesfet(max_sayfa=6)
            for k_item in kesifler:
                if cekilen_pdf_sayisi >= max_pdf:
                    break
                pdf_url = k_item["pdf_url"]
                if not zorla and pdf_url in mevcut_urller:
                    continue
                try:
                    pdf_bytes = _http_get_bytes(pdf_url, timeout=12, max_bytes=12_000_000)
                    cekilen_pdf_sayisi += 1
                    kademe_map = meb_pdf_sorularini_ayristir(
                        pdf_bytes,
                        kaynak_url=pdf_url,
                        kaynak_baslik=k_item["baslik"],
                    )
                    dosya_kisa = os.path.basename(urllib.parse.urlparse(pdf_url).path)[:45]
                    tum_pdf_sorulari: list[dict[str, Any]] = []
                    for kad, s_list in kademe_map.items():
                        if len(s_list) < 4:
                            continue
                        tum_pdf_sorulari.extend(s_list)
                        bilgi = KADEME_TANIMLARI.get(kad, KADEME_TANIMLARI["LGS"])
                        min_esik = int(bilgi.get("min_soru") or 80)
                        ders_say = len({str(q.get("ders_adi") or "") for q in s_list})
                        if len(s_list) < min_esik or ders_say < 4:
                            continue
                        kod = _meb_sinav_kod_uret(f"pdf|{pdf_url}|{kad}")
                        if kod in mevcut_kodlar:
                            continue
                        sinav_baslik = f"MEB {bilgi['kisa']} Güncel Sınavı ({dosya_kisa})"
                        sid = _deneme_sinavini_kaydet(
                            sinav_kodu=kod,
                            baslik=sinav_baslik,
                            kademe=kad,
                            sinav_turu=bilgi["sinav_turu"],
                            sorular=s_list,
                            kaynak_ad=f"MEB ODSGM ({dosya_kisa})",
                            kaynak_url=pdf_url,
                            yayin_tarihi=k_item.get("yayin_tarihi") or "",
                            sure_dk=sinav_suresi_dk_hesapla(kad, len(s_list)),
                            json_guncelle=json_guncelle,
                        )
                        if sid:
                            mevcut_kodlar.add(kod)
                            mevcut_urller.add(pdf_url)
                            eklenen_sinav_sayisi += 1

                    if tum_pdf_sorulari:
                        eklenen_havuz_soru += havuza_sorular_ekle(tum_pdf_sorulari, json_guncelle=False)
                        islenen_kaynaklar.append(
                            {
                                "url": pdf_url,
                                "soru_sayisi": len(tum_pdf_sorulari),
                                "kademeler": sorted(kademe_map.keys()),
                            }
                        )
                except Exception as exc:
                    islenen_kaynaklar.append({"url": pdf_url, "hata": str(exc)[:120]})

        # Tüm sınıf kademeleri (LGS: 90, SDS: 100, TYT: 120, AYT: 160 soru) için tam kapsamlı süreli havuz denemesi sağla
        mevcut_liste = meb_havuz_sinavlarini_listele()
        kademe_var = {x.get("kademe") for x in mevcut_liste}
        donem_etiket = datetime.now().strftime("%Y_%m") if not zorla else datetime.now().strftime("%Y_%m_%d")

        for kad, bilgi in KADEME_TANIMLARI.items():
            if not zorla and kad in kademe_var:
                continue
            kod = _meb_sinav_kod_uret(f"havuz_tam|{kad}|{donem_etiket}")
            if kod in mevcut_kodlar:
                continue
            karma_sorular = _kademe_havuz_denemesi_derle(kad, donem_etiket)
            if karma_sorular:
                sure_dk = sinav_suresi_dk_hesapla(kad, len(karma_sorular))
                sid = _deneme_sinavini_kaydet(
                    sinav_kodu=kod,
                    baslik=f"MEB Güncel Havuz Denemesi — {bilgi['etiket']} ({datetime.now().strftime('%d.%m.%Y')})",
                    kademe=kad,
                    sinav_turu=bilgi["sinav_turu"],
                    sorular=karma_sorular,
                    kaynak_ad="MEB Sürekli Güncellenen Sınav Havuzu",
                    kaynak_url="https://odsgm.meb.gov.tr/",
                    yayin_tarihi=datetime.now().strftime("%d.%m.%Y"),
                    sure_dk=sure_dk,
                    json_guncelle=json_guncelle,
                )
                if sid:
                    mevcut_kodlar.add(kod)
                    eklenen_sinav_sayisi += 1

        if eklenen_sinav_sayisi > 0 or eklenen_havuz_soru > 0 or silinen_eksik > 0:
            meb_havuz_versiyonu_artir()

        return {
            "cekilen_pdf": cekilen_pdf_sayisi,
            "silinen_eksik": silinen_eksik,
            "eklenen_sinav": eklenen_sinav_sayisi,
            "eklenen_soru": eklenen_havuz_soru,
            "islenen_kaynaklar": islenen_kaynaklar,
            "ozet": meb_havuz_ozeti(),
        }


def _ogrenci_turune_uygun_kademeler(ogrenci_turu: str | None) -> set[str] | None:
    tur = (ogrenci_turu or "").strip().upper()
    if not tur or tur in ("TUMU", "ALL"):
        return None
    if tur == "LGS":
        return {"LGS"}
    if tur == "ARA":
        return {"SDS", "TYT", "AYT"}
    if tur == "YKS":
        return {"TYT", "AYT"}
    if tur in KADEME_TANIMLARI:
        return {tur}
    return None


def meb_havuz_sinavlarini_listele(
    ogrenci_turu: str | None = None,
    kademe_filtre: str | None = None,
) -> list[dict[str, Any]]:
    """MEB deneme havuzundaki güncel interaktif sınavları listeler."""
    sonuc: list[dict[str, Any]] = []
    conn = get_db_connection()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT sinav_id, sinav_kodu, baslik, kademe, sinav_turu, sinif_etiketi,
                       kaynak_ad, kaynak_url, yayin_tarihi, soru_sayisi,
                       NVL(sure_dk, 0), guncel_mi, cekilme_tarihi
                FROM {SCHEMA}.meb_deneme_havuzu
                ORDER BY sinav_id DESC
                """
            )
            for r in cur.fetchall():
                ct = r[12].strftime("%d.%m.%Y %H:%M") if hasattr(r[12], "strftime") else str(r[12] or "")[:16]
                adet = int(r[9] or 0)
                kad = str(r[3] or "LGS")
                sure_dk = int(r[10] or 0) or sinav_suresi_dk_hesapla(kad, adet)
                sonuc.append(
                    {
                        "sinav_id": int(r[0]),
                        "sinav_kodu": r[1],
                        "baslik": r[2],
                        "kademe": kad,
                        "sinav_turu": r[4],
                        "sinif_etiketi": r[5],
                        "kaynak_ad": r[6] or "MEB ODSGM",
                        "kaynak_url": r[7] or "",
                        "yayin_tarihi": r[8] or "",
                        "soru_sayisi": adet,
                        "sure_dk": sure_dk,
                        "sure_bilgi": f"{sure_dk} Dakika • {adet} Soru",
                        "guncel_mi": bool(int(r[11] or 0)),
                        "cekilme_tarihi": ct,
                    }
                )
        except Exception:
            sonuc = []
        finally:
            conn.close()

    if not sonuc:
        for item in reversed(_json_deneme_havuzu_yukle()):
            adet = int(item.get("soru_sayisi") or len(item.get("sorular") or []))
            kad = str(item.get("kademe") or "LGS")
            sure_dk = int(item.get("sure_dk") or 0) or sinav_suresi_dk_hesapla(kad, adet)
            sonuc.append(
                {
                    "sinav_id": int(item.get("sinav_id") or 0),
                    "sinav_kodu": item.get("sinav_kodu") or "",
                    "baslik": item.get("baslik") or "MEB Sınavı",
                    "kademe": kad,
                    "sinav_turu": item.get("sinav_turu") or "LGS",
                    "sinif_etiketi": item.get("sinif_etiketi") or "8. Sınıf (LGS)",
                    "kaynak_ad": item.get("kaynak_ad") or "MEB ODSGM",
                    "kaynak_url": item.get("kaynak_url") or "",
                    "yayin_tarihi": item.get("yayin_tarihi") or "",
                    "soru_sayisi": adet,
                    "sure_dk": sure_dk,
                    "sure_bilgi": item.get("sure_bilgi") or f"{sure_dk} Dakika • {adet} Soru",
                    "guncel_mi": bool(item.get("guncel_mi", True)),
                    "cekilme_tarihi": item.get("cekilme_tarihi") or "",
                }
            )

    if kademe_filtre and kademe_filtre.strip().upper() in KADEME_TANIMLARI:
        kf = kademe_filtre.strip().upper()
        return [s for s in sonuc if s["kademe"] == kf]

    uygun = _ogrenci_turune_uygun_kademeler(ogrenci_turu)
    if uygun is not None:
        return [s for s in sonuc if s["kademe"] in uygun]
    return sonuc


def meb_havuz_sinav_detay_getir(sinav_id: int) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Belirtilen `sinav_id` için MEB sınav başlığını ve tüm sorularını döndürür."""
    sid = int(sinav_id or 0)
    if sid <= 0:
        return None, []

    conn = get_db_connection()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT sinav_id, sinav_kodu, baslik, kademe, sinav_turu, sinif_etiketi,
                       kaynak_ad, kaynak_url, yayin_tarihi, soru_sayisi, NVL(sure_dk, 0), cekilme_tarihi
                FROM {SCHEMA}.meb_deneme_havuzu
                WHERE sinav_id = :1
                """,
                (sid,),
            )
            r = cur.fetchone()
            if r:
                ct = r[11].strftime("%d.%m.%Y %H:%M") if hasattr(r[11], "strftime") else str(r[11] or "")[:16]
                adet = int(r[9] or 0)
                kad = str(r[3] or "LGS")
                sure_dk = int(r[10] or 0) or sinav_suresi_dk_hesapla(kad, adet)
                meta = {
                    "sinav_id": int(r[0]),
                    "sinav_kodu": r[1],
                    "baslik": r[2],
                    "kademe": kad,
                    "sinav_turu": r[4],
                    "sinif_etiketi": r[5],
                    "kaynak_ad": r[6] or "MEB ODSGM",
                    "kaynak_url": r[7] or "",
                    "yayin_tarihi": r[8] or "",
                    "soru_sayisi": adet,
                    "sure_dk": sure_dk,
                    "sure_bilgi": f"{sure_dk} Dakika • {adet} Soru",
                    "cekilme_tarihi": ct,
                }
                cur.execute(
                    f"""
                    SELECT soru_no, oturum, ders_adi, konu_adi, zorluk,
                           soru_metni, sik_a, sik_b, sik_c, sik_d, sik_e,
                           dogru_cevap, aciklama, soru_hash
                    FROM {SCHEMA}.meb_deneme_sorulari
                    WHERE sinav_id = :1
                    ORDER BY soru_no ASC
                    """,
                    (sid,),
                )
                sorular = []
                for sr in cur.fetchall():
                    metin = sr[5].read() if hasattr(sr[5], "read") else str(sr[5] or "")
                    acik = sr[12].read() if hasattr(sr[12], "read") else str(sr[12] or "")
                    siklar = {"A": sr[6] or "", "B": sr[7] or "", "C": sr[8] or "", "D": sr[9] or ""}
                    if sr[10]:
                        siklar["E"] = sr[10]
                    sorular.append(
                        {
                            "soru_no": int(sr[0]),
                            "oturum": sr[1],
                            "ders_adi": sr[2],
                            "konu_adi": sr[3],
                            "zorluk": int(sr[4] or 2),
                            "soru": metin,
                            "siklar": siklar,
                            "dogru": str(sr[11] or "A"),
                            "aciklama": acik,
                            "soru_hash": sr[13] or soru_hash_hesapla(metin),
                        }
                    )
                return meta, sorular
        except Exception:
            pass
        finally:
            conn.close()

    for item in _json_deneme_havuzu_yukle():
        if int(item.get("sinav_id") or 0) == sid:
            kopya = dict(item)
            adet = int(kopya.get("soru_sayisi") or len(kopya.get("sorular") or []))
            kad = str(kopya.get("kademe") or "LGS")
            sure_dk = int(kopya.get("sure_dk") or 0) or sinav_suresi_dk_hesapla(kad, adet)
            kopya["sure_dk"] = sure_dk
            kopya["sure_bilgi"] = kopya.get("sure_bilgi") or f"{sure_dk} Dakika • {adet} Soru"
            return kopya, list(kopya.get("sorular") or [])
    return None, []


def meb_havuz_ozeti(ogrenci_turu: str | None = None) -> dict[str, Any]:
    """MEB İnteraktif Deneme Havuzu özet istatistiklerini (istenirse kademeye göre) döndürür."""
    tum = meb_havuz_sinavlarini_listele(ogrenci_turu=ogrenci_turu)
    kademe_dagilim: dict[str, int] = {}
    toplam_soru = 0
    son_tarih = None
    son_kaynak = None
    for s in tum:
        k = s.get("kademe") or "LGS"
        kademe_dagilim[k] = kademe_dagilim.get(k, 0) + 1
        toplam_soru += int(s.get("soru_sayisi") or 0)
        if not son_tarih and s.get("cekilme_tarihi"):
            son_tarih = s["cekilme_tarihi"]
        if not son_kaynak and s.get("kaynak_ad"):
            son_kaynak = s["kaynak_ad"]

    return {
        "toplam_sinav": len(tum),
        "toplam_soru": toplam_soru,
        "kademe_dagilimi": kademe_dagilim,
        "kademe_sayisi": len(kademe_dagilim),
        "son_cekilme_tarihi": son_tarih,
        "son_kaynak": son_kaynak,
        "havuz_versiyonu": _HAVUZ_VERSIYONU,
    }
