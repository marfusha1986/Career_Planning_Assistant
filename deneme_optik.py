import csv
import io
import json
import os
import re
import subprocess
import tempfile
import traceback
import xml.etree.ElementTree as ET
import zipfile
from xml.sax.saxutils import escape as _xml_escape

from database import get_db_connection
from deneme_tekrar_onleyici import deneme_adi_normalize
from fonk import (
    LGS_DERSLER,
    SDS_FORM_DERSLERI,
    YKS_AYT_FORM_DERSLERI,
    YKS_TYT_FORM_DERSLERI,
    ders_netlerini_ve_ozeti_hesapla,
)
from konu_icerik import _saf_python_basit_pdf
from konu_katalogu import KONU_KATALOGU

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'

_TR_CEVIRI = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def _norm(metin: str) -> str:
    temiz = str(metin or "").strip().translate(_TR_CEVIRI).lower()
    return " ".join(temiz.split())


def _ders_eslesme_haritasi() -> dict[tuple[str, str], tuple[str, str]]:
    """(oturum, norm_ders_adi) -> (kanonik_ders_adi, form_prefix)."""
    harita: dict[tuple[str, str], tuple[str, str]] = {}
    for ot, ad, prefix in LGS_DERSLER:
        harita[(ot, _norm(ad))] = (ad, prefix)
    for ot, ad, prefix in YKS_TYT_FORM_DERSLERI:
        harita[(ot, _norm(ad))] = (ad, prefix)
    for ot, ad, prefix in SDS_FORM_DERSLERI:
        harita[(ot, _norm(ad))] = (ad, prefix)
    for alan_list in YKS_AYT_FORM_DERSLERI.values():
        for ot, ad, prefix in alan_list:
            harita[(ot, _norm(ad))] = (ad, prefix)
    harita[("AYT", "ayt geometri")] = ("AYT Geometri", "ayt_mat")
    harita[("AYT", "geometri")] = ("AYT Geometri", "ayt_mat")
    return harita


_DERS_HARITASI = _ders_eslesme_haritasi()

_DERS_TAKMA_ADLAR = {
    "turkce": "Türkçe",
    "mat": "Matematik",
    "matematik": "Matematik",
    "fen": "Fen Bilimleri",
    "fen bilgisi": "Fen Bilimleri",
    "fen bilimleri": "Fen Bilimleri",
    "inkilap": "T.C. İnkılap Tarihi",
    "tc inkilap": "T.C. İnkılap Tarihi",
    "t.c. inkilap tarihi": "T.C. İnkılap Tarihi",
    "inkilap tarihi": "T.C. İnkılap Tarihi",
    "din": "Din Kültürü",
    "din kulturu": "Din Kültürü",
    "din kulturu ve ahlak bilgisi": "Din Kültürü",
    "ingilizce": "Yabancı Dil",
    "yabanci dil": "Yabancı Dil",
    "tarih": "Tarih",
    "cografya": "Coğrafya",
    "felsefe": "Felsefe",
    "fizik": "Fizik",
    "kimya": "Kimya",
    "biyoloji": "Biyoloji",
    "edebiyat": "Türk Dili ve Edebiyatı",
    "turk dili ve edebiyati": "Türk Dili ve Edebiyatı",
    "ayt mat": "AYT Matematik",
    "ayt matematik": "AYT Matematik",
    "ayt geo": "AYT Geometri",
    "ayt geometri": "AYT Geometri",
    "ayt fizik": "AYT Fizik",
    "ayt kimya": "AYT Kimya",
    "ayt biyoloji": "AYT Biyoloji",
}


def ders_ve_oturum_coz(
    ham_ders: str,
    ham_oturum: str | None = None,
    sinav_turu: str = "LGS",
) -> tuple[str, str, str | None]:
    """
    Ham ders adı ve oturum bilgisinden (oturum, kanonik_ders_adi, form_prefix) döndürür.
    """
    sinav_u = (sinav_turu or "LGS").strip().upper()
    ot = (ham_oturum or "").strip().upper()
    d_norm = _norm(ham_ders)

    if d_norm.startswith("tyt "):
        ot = "TYT"
        d_norm = d_norm[4:].strip()
    elif d_norm.startswith("ayt ") and ot != "AYT":
        ot = "AYT"

    if ot not in ("LGS", "TYT", "AYT", "SDS"):
        if sinav_u == "LGS":
            ot = "LGS"
        elif sinav_u == "SDS":
            ot = "SDS"
        elif sinav_u == "AYT":
            ot = "AYT"
        elif sinav_u == "TYT":
            ot = "TYT"
        else:
            if d_norm.startswith("ayt ") or d_norm in {
                "edebiyat",
                "turk dili ve edebiyati",
                "geometri",
            }:
                ot = "AYT"
            else:
                ot = "TYT"

    if ot == "AYT" and d_norm in {"mat", "matematik", "fizik", "kimya", "biyoloji"}:
        d_norm = f"ayt {d_norm}" if d_norm != "mat" else "ayt matematik"

    if ot == "LGS" and d_norm == "tarih":
        kanonik = "T.C. İnkılap Tarihi"
    elif ot == "SDS" and d_norm in {"turkce", "edebiyat", "turk dili ve edebiyati"}:
        kanonik = "Türk Dili ve Edebiyatı"
    elif ot == "AYT" and d_norm in {"din", "din kulturu", "din kulturu ve ahlak bilgisi"}:
        kanonik = "Din Kültürü ve Ahlak Bilgisi"
    else:
        kanonik = _DERS_TAKMA_ADLAR.get(d_norm, " ".join((ham_ders or "").strip().split()))

    eslesen = _DERS_HARITASI.get((ot, _norm(kanonik)))
    if eslesen:
        return ot, eslesen[0], eslesen[1]

    for diger_ot in ("TYT", "AYT", "LGS"):
        eslesen = _DERS_HARITASI.get((diger_ot, _norm(kanonik)))
        if eslesen:
            return diger_ot, eslesen[0], eslesen[1]

    return ot, kanonik or "Genel", None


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


def _kolon_var_mi(cursor, table_name: str, column_name: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM all_tab_columns
        WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
          AND table_name = :1
          AND column_name = :2
        """,
        (table_name.upper(), column_name.upper()),
    )
    return int(cursor.fetchone()[0] or 0) > 0


def _ornek_lgs_sorulari_uret() -> list[dict]:
    dagilim = [
        ("LGS", "Türkçe", 20),
        ("LGS", "Matematik", 20),
        ("LGS", "Fen Bilimleri", 20),
        ("LGS", "T.C. İnkılap Tarihi", 10),
        ("LGS", "Din Kültürü", 10),
        ("LGS", "Yabancı Dil", 10),
    ]
    secenekler = ("A", "B", "C", "D")
    sorular = []
    for ot, ders, adet in dagilim:
        konular = KONU_KATALOGU.get(ot, {}).get(ders, [f"{ders} Genel"])
        for no in range(1, adet + 1):
            konu = konular[(no - 1) % len(konular)]
            cevap = secenekler[((no * 3) + len(ders)) % 4]
            sorular.append(
                {
                    "oturum": ot,
                    "ders_adi": ders,
                    "soru_no": no,
                    "konu_adi": konu,
                    "dogru_cevap": cevap,
                }
            )
    return sorular


def _ornek_yks_sorulari_uret() -> list[dict]:
    dagilim = [
        ("TYT", "Türkçe", 40),
        ("TYT", "Tarih", 5),
        ("TYT", "Coğrafya", 5),
        ("TYT", "Felsefe", 5),
        ("TYT", "Din Kültürü", 5),
        ("TYT", "Matematik", 40),
        ("TYT", "Fizik", 7),
        ("TYT", "Kimya", 7),
        ("TYT", "Biyoloji", 6),
        ("AYT", "AYT Matematik", 40),
        ("AYT", "AYT Fizik", 14),
        ("AYT", "AYT Kimya", 13),
        ("AYT", "AYT Biyoloji", 13),
    ]
    secenekler = ("A", "B", "C", "D", "E")
    sorular = []
    for ot, ders, adet in dagilim:
        konular = KONU_KATALOGU.get(ot, {}).get(ders, [f"{ders} Genel"])
        for no in range(1, adet + 1):
            konu = konular[(no - 1) % len(konular)]
            cevap = secenekler[((no * 7) + len(ders)) % 5]
            sorular.append(
                {
                    "oturum": ot,
                    "ders_adi": ders,
                    "soru_no": no,
                    "konu_adi": konu,
                    "dogru_cevap": cevap,
                }
            )
    return sorular


def deneme_semasi_ve_ornekler_hazirla():
    """
    deneme_tanimlari ve deneme_sorulari tablolarını hazırlar;
    sistemde henüz deneme yoksa 1 LGS ve 1 YKS örnek denemesi yükler.
    """
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return
        cursor = connection.cursor()

        if not _tablo_var_mi(cursor, "DENEME_TANIMLARI"):
            cursor.execute(
                f"""
                CREATE TABLE {SCHEMA}.deneme_tanimlari (
                    deneme_id             NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                    deneme_adi            VARCHAR2(150) NOT NULL,
                    sinav_turu            VARCHAR2(10) NOT NULL,
                    ayt_alan              VARCHAR2(10) DEFAULT 'SAY',
                    exam_year             NUMBER(4) DEFAULT 2026,
                    kitapcik              VARCHAR2(10) DEFAULT 'A',
                    toplam_soru           NUMBER DEFAULT 0,
                    created_by_rehber_id  NUMBER REFERENCES {SCHEMA}.users(user_id),
                    created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

        if not _tablo_var_mi(cursor, "DENEME_SORULARI"):
            cursor.execute(
                f"""
                CREATE TABLE {SCHEMA}.deneme_sorulari (
                    soru_id      NUMBER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                    deneme_id    NUMBER NOT NULL,
                    oturum       VARCHAR2(10) NOT NULL,
                    ders_adi     VARCHAR2(80) NOT NULL,
                    soru_no      NUMBER(4) NOT NULL,
                    konu_adi     VARCHAR2(150) NOT NULL,
                    dogru_cevap  VARCHAR2(5) NOT NULL,
                    soru_metni   VARCHAR2(500),
                    CONSTRAINT fk_deneme_sorulari_deneme
                        FOREIGN KEY (deneme_id)
                        REFERENCES {SCHEMA}.deneme_tanimlari(deneme_id)
                        ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                f"""
                CREATE INDEX idx_deneme_sorulari_deneme
                ON {SCHEMA}.deneme_sorulari (deneme_id, oturum, ders_adi, soru_no)
                """
            )

        yeni_exam_scores_kolonlari = [
            ("DENEME_ID", "NUMBER"),
            ("OPTIK_OKUNDU_MU", "NUMBER(1) DEFAULT 0"),
            ("OPTIK_DOSYA_ADI", "VARCHAR2(255)"),
            ("TOPLAM_SORU", "NUMBER(4)"),
            ("TOPLAM_DOGRU", "NUMBER(4)"),
            ("TOPLAM_YANLIS", "NUMBER(4)"),
            ("TOPLAM_BOS", "NUMBER(4)"),
            ("OPTIK_CEVAPLAR_RAW", "CLOB"),
            ("OPTIK_DETAY_JSON", "CLOB"),
            ("OPTIK_OKUNMA_TARIHI", "TIMESTAMP"),
        ]
        for kol_ad, kol_tip in yeni_exam_scores_kolonlari:
            if not _kolon_var_mi(cursor, "EXAM_SCORES", kol_ad):
                cursor.execute(
                    f'ALTER TABLE {SCHEMA}.exam_scores ADD ({kol_ad.lower()} {kol_tip})'
                )

        if not _kolon_var_mi(cursor, "EXAM_SCORE_SUBJECTS", "BOS_SAYISI"):
            cursor.execute(
                f'ALTER TABLE {SCHEMA}.exam_score_subjects ADD (bos_sayisi NUMBER(4,1) DEFAULT 0)'
            )

        if not _kolon_var_mi(cursor, "DENEME_TANIMLARI", "KAYNAK_DOSYA_ADI"):
            cursor.execute(
                f'ALTER TABLE {SCHEMA}.deneme_tanimlari ADD (kaynak_dosya_adi VARCHAR2(255))'
            )

        connection.commit()
    except Exception as e:
        if connection:
            connection.rollback()
        print(f"⚠️ deneme_semasi_ve_ornekler_hazirla hatası: {e}")
        traceback.print_exc()
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ornek_denemeleri_yukle():
    """İsteğe bağlı olarak 1 LGS ve 1 YKS örnek denemesi ekler."""
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return
        cursor = connection.cursor()
        _deneme_ekle_cursor(
            cursor,
            deneme_adi="Türkiye Geneli LGS Deneme - 1 (Örnek)",
            sinav_turu="LGS",
            ayt_alan="SAY",
            exam_year=2026,
            kitapcik="A",
            sorular=_ornek_lgs_sorulari_uret(),
            rehber_id=None,
        )
        _deneme_ekle_cursor(
            cursor,
            deneme_adi="Türkiye Geneli YKS (TYT+AYT) Deneme - 1 (Örnek)",
            sinav_turu="YKS",
            ayt_alan="SAY",
            exam_year=2026,
            kitapcik="A",
            sorular=_ornek_yks_sorulari_uret(),
            rehber_id=None,
        )
        connection.commit()
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def _deneme_ekle_cursor(
    cursor,
    deneme_adi: str,
    sinav_turu: str,
    ayt_alan: str,
    exam_year: int,
    kitapcik: str,
    sorular: list[dict],
    rehber_id: int | None,
    kaynak_dosya_adi: str | None = None,
) -> int:
    id_var = cursor.var(int)
    cursor.execute(
        f"""
        INSERT INTO {SCHEMA}.deneme_tanimlari
            (deneme_adi, sinav_turu, ayt_alan, exam_year, kitapcik, toplam_soru, created_by_rehber_id, kaynak_dosya_adi, created_at)
        VALUES
            (:1, :2, :3, :4, :5, :6, :7, :8, SYSTIMESTAMP)
        RETURNING deneme_id INTO :9
        """,
        (
            deneme_adi.strip()[:150],
            sinav_turu.strip().upper()[:10],
            (ayt_alan or "SAY").strip().upper()[:10],
            int(exam_year or 2026),
            (kitapcik or "A").strip().upper()[:10],
            len(sorular),
            rehber_id,
            (kaynak_dosya_adi or "")[:255] or None,
            id_var,
        ),
    )
    raw_id = id_var.getvalue()
    deneme_id = int(raw_id[0] if isinstance(raw_id, list) else raw_id)

    satirlar = [
        (
            deneme_id,
            s["oturum"][:10],
            s["ders_adi"][:80],
            int(s["soru_no"]),
            s["konu_adi"][:150],
            s["dogru_cevap"][:5],
            (s.get("soru_metni") or "")[:500] or None,
        )
        for s in sorular
    ]
    if satirlar:
        cursor.executemany(
            f"""
            INSERT INTO {SCHEMA}.deneme_sorulari
                (deneme_id, oturum, ders_adi, soru_no, konu_adi, dogru_cevap, soru_metni)
            VALUES
                (:1, :2, :3, :4, :5, :6, :7)
            """,
            satirlar,
        )
    return deneme_id


def _sutun_harfini_indekse_cevir(hucre_ref: str) -> int | None:
    m = re.match(r"^([A-Za-z]+)", str(hucre_ref or ""))
    if not m:
        return None
    idx = 0
    for ch in m.group(1).upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _xlsx_metne_cevir(dosya_bytes: bytes) -> str:
    """
    Harici kütüphane gerektirmeden .xlsx / .xlsm dosyasındaki tüm çalışma sayfalarını
    'hucre1 | hucre2 | ...' satırlarına çevirir.
    """
    with zipfile.ZipFile(io.BytesIO(dosya_bytes)) as zf:
        isimler = set(zf.namelist())
        paylasilan_metinler: list[str] = []
        if "xl/sharedStrings.xml" in isimler:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    parcalar = [
                        t.text or ""
                        for t in si.iter()
                        if t.tag.endswith("}t") or t.tag == "t"
                    ]
                    paylasilan_metinler.append("".join(parcalar))

        sayfa_dosyalari = sorted(
            n
            for n in isimler
            if re.match(r"^xl/worksheets/sheet\d+\.xml$", n)
        )
        if not sayfa_dosyalari:
            return ""

        tum_satirlar: list[str] = []
        for sf in sayfa_dosyalari:
            root = ET.fromstring(zf.read(sf))
            for row_el in root.iter():
                if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                    continue
                hucreler: dict[int, str] = {}
                siradaki_idx = 0
                for c_el in row_el:
                    if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                        continue
                    ref = c_el.attrib.get("r", "")
                    col_idx = _sutun_harfini_indekse_cevir(ref)
                    if col_idx is None:
                        col_idx = siradaki_idx
                    siradaki_idx = col_idx + 1

                    c_tip = c_el.attrib.get("t", "")
                    deger = ""
                    if c_tip == "inlineStr":
                        deger = "".join(
                            t.text or ""
                            for t in c_el.iter()
                            if t.tag.endswith("}t") or t.tag == "t"
                        )
                    else:
                        v_el = next(
                            (ch for ch in c_el if ch.tag.endswith("}v") or ch.tag == "v"),
                            None,
                        )
                        ham_v = (v_el.text or "") if v_el is not None else ""
                        if c_tip == "s" and ham_v.isdigit():
                            s_idx = int(ham_v)
                            deger = (
                                paylasilan_metinler[s_idx]
                                if 0 <= s_idx < len(paylasilan_metinler)
                                else ""
                            )
                        else:
                            deger = ham_v
                            # Excel tam sayıları '1.0' olarak saklayabildiği için temizle
                            if c_tip != "str" and re.fullmatch(r"\d+\.0+", deger.strip()):
                                deger = deger.strip().split(".")[0]

                    deger = " ".join(str(deger).strip().split())
                    if deger:
                        hucreler[col_idx] = deger

                if hucreler:
                    max_col = max(hucreler.keys())
                    satir_parcalari = [hucreler.get(i, "") for i in range(max_col + 1)]
                    # Sondaki boş hücreleri at, ortadaki boşları koru
                    while satir_parcalari and not satir_parcalari[-1]:
                        satir_parcalari.pop()
                    if any(satir_parcalari):
                        tum_satirlar.append(" | ".join(satir_parcalari))

        return "\n".join(tum_satirlar)


def _libreoffice_excel_metne_cevir(dosya_bytes: bytes, uzanti: str = ".xls") -> str:
    """Eski .xls veya .ods dosyalarını LibreOffice ile CSV'ye çevirip okur."""
    with tempfile.TemporaryDirectory() as tmpdir:
        girdi_yolu = os.path.join(tmpdir, f"belge{uzanti}")
        with open(girdi_yolu, "wb") as f:
            f.write(dosya_bytes)
        for bin_adi in ("libreoffice", "soffice"):
            try:
                res = subprocess.run(
                    [bin_adi, "--headless", "--convert-to", "csv", "--outdir", tmpdir, girdi_yolu],
                    capture_output=True,
                    text=True,
                    timeout=25,
                )
                csv_yolu = os.path.join(tmpdir, "belge.csv")
                if res.returncode == 0 and os.path.exists(csv_yolu):
                    with open(csv_yolu, "r", encoding="utf-8-sig", errors="replace") as cf:
                        return cf.read()
            except FileNotFoundError:
                continue
    return ""


def dosyadan_metin_cikar(dosya_bytes: bytes, dosya_adi: str = "") -> str:
    """
    Yüklenen Excel (.xlsx/.xlsm/.xls/.ods), PDF, CSV, TXT veya JSON dosyasından düz metin çıkarır.
    PDF dosyaları için pdftotext (-layout), .xlsx için yerleşik OOXML okuyucu kullanır.
    """
    if not dosya_bytes:
        return ""

    ad_kucuk = (dosya_adi or "").strip().lower()

    # 1. Excel (.xlsx / .xlsm)
    zip_mi = dosya_bytes[:4] == b"PK\x03\x04"
    xlsx_mi = ad_kucuk.endswith((".xlsx", ".xlsm")) or (
        zip_mi and b"xl/workbook.xml" in dosya_bytes[:4096]
    )
    if xlsx_mi:
        try:
            metin = _xlsx_metne_cevir(dosya_bytes)
            if metin.strip():
                return metin
        except Exception:
            pass
        return _libreoffice_excel_metne_cevir(dosya_bytes, ".xlsx")

    # 2. Eski Excel (.xls) veya OpenDocument (.ods)
    ole_mi = dosya_bytes[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    if ad_kucuk.endswith((".xls", ".ods")) or ole_mi:
        uz = ".ods" if ad_kucuk.endswith(".ods") else ".xls"
        metin = _libreoffice_excel_metne_cevir(dosya_bytes, uz)
        if metin.strip():
            return metin

    # 3. PDF
    pdf_mi = ad_kucuk.endswith(".pdf") or dosya_bytes[:4] == b"%PDF"

    if pdf_mi:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                tf.write(dosya_bytes)
                tmp_path = tf.name

            for flags in (["-layout"], []):
                try:
                    res = subprocess.run(
                        ["pdftotext", *flags, tmp_path, "-"],
                        capture_output=True,
                        text=True,
                        timeout=20,
                    )
                    if res.returncode == 0 and res.stdout.strip():
                        return res.stdout
                except FileNotFoundError:
                    break
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        # pdftotext bulunamazsa ham metin akışı yedek okuması
        parcalar = re.findall(rb"\(([^()]{1,300})\)", dosya_bytes)
        if parcalar:
            return "\n".join(p.decode("latin-1", errors="ignore") for p in parcalar)
        return ""

    for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
        try:
            return dosya_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return dosya_bytes.decode("utf-8", errors="replace")


def _satir_parcala(satir: str) -> list[str]:
    """CSV/piped/tab/çoklu boşluk ayrılmış bir satırı sütunlara böler."""
    s = satir.strip()
    if not s:
        return []
    for ayirici in ("|", ";", "\t"):
        if ayirici in s:
            return [p.strip() for p in s.split(ayirici)]
    if "," in s:
        try:
            parsed = next(csv.reader([s]))
            if len(parsed) >= 3:
                return [p.strip() for p in parsed]
        except Exception:
            pass
    # PDF -layout çıktısındaki 2+ boşluk sütunlarını ayır
    if re.search(r"\s{2,}", s):
        return [p.strip() for p in re.split(r"\s{2,}", s) if p.strip()]
    return [s]


def deneme_dosyasi_cozumle(
    dosya_bytes: bytes,
    dosya_adi: str = "",
    sinav_turu: str = "LGS",
    ayt_alan: str = "SAY",
) -> list[dict]:
    """
    PDF/CSV/TXT/JSON deneme dosyasından soru listesini çıkarır.
    Dönen her eleman: {oturum, ders_adi, soru_no, konu_adi, dogru_cevap, soru_metni}
    """
    metin = dosyadan_metin_cikar(dosya_bytes, dosya_adi)
    if not metin or not metin.strip():
        raise ValueError("Dosyadan okunabilir metin çıkarılamadı.")

    temiz_metin = metin.strip()
    if temiz_metin.startswith("{") or temiz_metin.startswith("["):
        try:
            veri = json.loads(temiz_metin)
            ham_sorular = veri.get("sorular", []) if isinstance(veri, dict) else veri
            sonuc = []
            for idx, item in enumerate(ham_sorular, 1):
                if not isinstance(item, dict):
                    continue
                cevap = str(item.get("dogru_cevap") or item.get("cevap") or "").strip().upper()
                if cevap not in ("A", "B", "C", "D", "E"):
                    continue
                ot, ders, _ = ders_ve_oturum_coz(
                    item.get("ders_adi") or item.get("ders") or "",
                    item.get("oturum"),
                    sinav_turu,
                )
                sonuc.append(
                    {
                        "oturum": ot,
                        "ders_adi": ders,
                        "soru_no": int(item.get("soru_no") or idx),
                        "konu_adi": str(item.get("konu_adi") or item.get("konu") or f"{ders} Genel").strip(),
                        "dogru_cevap": cevap,
                        "soru_metni": str(item.get("soru_metni") or "").strip() or None,
                    }
                )
            if sonuc:
                return sonuc
        except json.JSONDecodeError:
            pass

    sorular = []
    aktif_ders = ""
    aktif_oturum = None
    otomatik_no: dict[tuple[str, str], int] = {}

    for ham_satir in metin.splitlines():
        satir = ham_satir.strip()
        if not satir or satir.startswith("#") or satir.startswith("---"):
            continue

        # Başlık satırını atla
        norm_s = _norm(satir)
        if ("soru" in norm_s and "konu" in norm_s and "cevap" in norm_s) or (
            norm_s.startswith("oturum") and "ders" in norm_s
        ):
            continue

        # [Türkçe] veya DERS: Matematik biçimli bölüm başlığı
        baslik_eslesme = re.match(r"^\[([^\]]+)\]$", satir)
        if baslik_eslesme:
            ot_c, d_c, _ = ders_ve_oturum_coz(baslik_eslesme.group(1), None, sinav_turu)
            aktif_oturum, aktif_ders = ot_c, d_c
            continue

        parcalar = _satir_parcala(satir)

        # Örn: "1 | Türkçe | Paragrafta Anlam | A" veya "LGS | 1 | Türkçe | Konu | A"
        # veya "Türkçe | 1 | Konu | A"
        if len(parcalar) >= 3:
            # Son sütun veya sondan bir önceki doğru cevap (tek harf A-E)
            cevap_idx = None
            for i in range(len(parcalar) - 1, -1, -1):
                aday = parcalar[i].strip().upper().rstrip(".")
                if aday in ("A", "B", "C", "D", "E"):
                    cevap_idx = i
                    break

            if cevap_idx is not None:
                dogru_cevap = parcalar[cevap_idx].strip().upper().rstrip(".")
                kalan = [p for j, p in enumerate(parcalar) if j != cevap_idx and p.strip()]
                soru_metni = None
                if cevap_idx < len(parcalar) - 1 and parcalar[-1].strip():
                    soru_metni = parcalar[-1].strip()
                    kalan = [p for j, p in enumerate(parcalar[:cevap_idx]) if p.strip()]

                ot_aday = None
                if kalan and kalan[0].strip().upper() in ("LGS", "TYT", "AYT"):
                    ot_aday = kalan.pop(0).strip().upper()

                soru_no = None
                for j, p in enumerate(list(kalan)):
                    m_no = re.match(r"^(?:s(?:oru)?\s*)?(\d{1,3})\.?$", p.strip(), re.IGNORECASE)
                    if m_no:
                        soru_no = int(m_no.group(1))
                        kalan.pop(j)
                        break

                if len(kalan) >= 2:
                    ham_ders = kalan[0]
                    konu = " - ".join(kalan[1:]).strip()
                elif len(kalan) == 1:
                    ham_ders = aktif_ders or kalan[0]
                    konu = kalan[0] if aktif_ders else f"{kalan[0]} Genel"
                else:
                    ham_ders = aktif_ders
                    konu = f"{aktif_ders} Genel" if aktif_ders else ""

                if ham_ders:
                    ot, ders, _ = ders_ve_oturum_coz(ham_ders, ot_aday or aktif_oturum, sinav_turu)
                    if soru_no is None:
                        key = (ot, ders)
                        otomatik_no[key] = otomatik_no.get(key, 0) + 1
                        soru_no = otomatik_no[key]
                    sorular.append(
                        {
                            "oturum": ot,
                            "ders_adi": ders,
                            "soru_no": soru_no,
                            "konu_adi": konu or f"{ders} Genel",
                            "dogru_cevap": dogru_cevap,
                            "soru_metni": soru_metni,
                        }
                    )
                    continue

        # Tek satırlık format: "1-A (Paragraf)" veya "1. A - Üslü İfadeler"
        m_tek = re.match(
            r"^(?:s(?:oru)?\s*)?(\d{1,3})\s*[-.:)]\s*([A-Ea-e])\s*(?:[-|:(]\s*(.+?)\s*\)?)?$",
            satir,
        )
        if m_tek and aktif_ders:
            soru_no = int(m_tek.group(1))
            dogru_cevap = m_tek.group(2).upper()
            konu = (m_tek.group(3) or "").strip() or f"{aktif_ders} Genel"
            ot, ders, _ = ders_ve_oturum_coz(aktif_ders, aktif_oturum, sinav_turu)
            sorular.append(
                {
                    "oturum": ot,
                    "ders_adi": ders,
                    "soru_no": soru_no,
                    "konu_adi": konu,
                    "dogru_cevap": dogru_cevap,
                    "soru_metni": None,
                }
            )

    if not sorular:
        raise ValueError(
            "Dosyada geçerli soru-konu-cevap satırı bulunamadı. "
            "Örnek satır biçimi: '1 | Türkçe | Sözcükte Anlam | A' (PDF, CSV veya TXT)."
        )

    return sorular


def deneme_tanimi_kaydet(
    deneme_adi: str,
    sinav_turu: str,
    sorular: list[dict],
    ayt_alan: str = "SAY",
    exam_year: int = 2026,
    kitapcik: str = "A",
    rehber_id: int | None = None,
    kaynak_dosya_adi: str | None = None,
) -> int:
    if not (deneme_adi or "").strip():
        raise ValueError("Deneme adı boş bırakılamaz.")
    if not sorular:
        raise ValueError("En az 1 soru içeren cevap anahtarı gereklidir.")

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cursor = connection.cursor()
        norm_yeni_ad = deneme_adi_normalize(deneme_adi)
        tur_u = (sinav_turu or "LGS").strip().upper()
        kitapcik_u = (kitapcik or "A").strip().upper()
        yil = int(exam_year or 2026)
        cursor.execute(
            f"""
            SELECT deneme_id, deneme_adi
            FROM {SCHEMA}.deneme_tanimlari
            WHERE UPPER(sinav_turu) = :1
              AND UPPER(NVL(kitapcik, 'A')) = :2
              AND NVL(exam_year, 2026) = :3
            """,
            (tur_u, kitapcik_u, yil),
        )
        for _, m_ad in cursor.fetchall():
            if deneme_adi_normalize(m_ad) == norm_yeni_ad:
                raise ValueError(
                    f"'{deneme_adi}' ({tur_u} • Kitapçık {kitapcik_u}) sistemde zaten kayıtlı. Çift tanımlama engellendi."
                )
        deneme_id = _deneme_ekle_cursor(
            cursor=cursor,
            deneme_adi=deneme_adi,
            sinav_turu=sinav_turu,
            ayt_alan=ayt_alan,
            exam_year=exam_year,
            kitapcik=kitapcik,
            sorular=sorular,
            rehber_id=rehber_id,
            kaynak_dosya_adi=kaynak_dosya_adi,
        )
        connection.commit()
        return deneme_id
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def deneme_tanimlarini_getir(ogrenci_turu: str | None = None) -> list[dict]:
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return []
        cursor = connection.cursor()
        tur = (ogrenci_turu or "").strip().upper()
        if tur == "LGS":
            cursor.execute(
                f"""
                SELECT deneme_id, deneme_adi, sinav_turu, ayt_alan, exam_year, kitapcik, toplam_soru
                FROM {SCHEMA}.deneme_tanimlari
                WHERE UPPER(sinav_turu) = 'LGS'
                ORDER BY deneme_id DESC
                """
            )
        elif tur in ("YKS", "ARA"):
            cursor.execute(
                f"""
                SELECT deneme_id, deneme_adi, sinav_turu, ayt_alan, exam_year, kitapcik, toplam_soru
                FROM {SCHEMA}.deneme_tanimlari
                WHERE UPPER(sinav_turu) IN ('YKS', 'TYT', 'AYT', 'SDS')
                ORDER BY deneme_id DESC
                """
            )
        else:
            cursor.execute(
                f"""
                SELECT deneme_id, deneme_adi, sinav_turu, ayt_alan, exam_year, kitapcik, toplam_soru
                FROM {SCHEMA}.deneme_tanimlari
                ORDER BY deneme_id DESC
                """
            )

        return [
            {
                "deneme_id": int(r[0]),
                "deneme_adi": r[1] or "",
                "sinav_turu": (r[2] or "LGS").upper(),
                "ayt_alan": (r[3] or "SAY").upper(),
                "exam_year": int(r[4] or 2026),
                "kitapcik": r[5] or "A",
                "toplam_soru": int(r[6] or 0),
            }
            for r in cursor.fetchall()
        ]
    except Exception as e:
        print(f"⚠️ deneme_tanimlarini_getir hatası: {e}")
        return []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def deneme_bilgisi_ve_sorulari_getir(deneme_id: int) -> tuple[dict | None, list[dict]]:
    if not deneme_id:
        return None, []
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return None, []
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT deneme_id, deneme_adi, sinav_turu, ayt_alan, exam_year, kitapcik, toplam_soru
            FROM {SCHEMA}.deneme_tanimlari
            WHERE deneme_id = :1
            """,
            (int(deneme_id),),
        )
        row = cursor.fetchone()
        if not row:
            return None, []
        deneme = {
            "deneme_id": int(row[0]),
            "deneme_adi": row[1] or "",
            "sinav_turu": (row[2] or "LGS").upper(),
            "ayt_alan": (row[3] or "SAY").upper(),
            "exam_year": int(row[4] or 2026),
            "kitapcik": row[5] or "A",
            "toplam_soru": int(row[6] or 0),
        }
        cursor.execute(
            f"""
            SELECT soru_id, oturum, ders_adi, soru_no, konu_adi, dogru_cevap, soru_metni
            FROM {SCHEMA}.deneme_sorulari
            WHERE deneme_id = :1
            ORDER BY soru_id ASC
            """,
            (int(deneme_id),),
        )
        sorular = [
            {
                "soru_id": int(r[0]),
                "oturum": (r[1] or "LGS").upper(),
                "ders_adi": r[2] or "",
                "soru_no": int(r[3] or 0),
                "konu_adi": r[4] or "",
                "dogru_cevap": (r[5] or "").strip().upper(),
                "soru_metni": r[6] or "",
            }
            for r in cursor.fetchall()
        ]
        return deneme, sorular
    except Exception as e:
        print(f"⚠️ deneme_bilgisi_ve_sorulari_getir hatası: {e}")
        return None, []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def _cevap_karakteri_coz(deger: str) -> str:
    c = (deger or "").strip().upper()
    if c in ("A", "B", "C", "D", "E"):
        return c
    if c in ("", "-", "*", "_", ".", "?", "X", "BOS", "BOŞ"):
        return ""
    return ""


def optik_metni_cozumle(
    ham_metin: str,
    sorular: list[dict],
    sinav_turu: str = "LGS",
) -> dict[tuple[str, str, int], str]:
    """
    Öğrencinin optik dosya/metninden her soru için verdiği cevabı (A-E veya '' boş) çıkarır.
    Desteklenen biçimler:
      1) JSON: {"cevap_dizisi": "ABCD..."} veya {"cevaplar": [...]}
      2) Ders bazlı satırlar: "Türkçe: ABCDB*E..." veya "Türkçe | 1 | A" veya "Türkçe,1,A"
      3) Sıralı OMR satırı / dizisi: "61285516846;Hamza Turhan;ABCDB-E..." veya düz "ABCDB*EA..."
      4) Numara:Cevap listesi: "1:A 2:B 3:- 4:D"
    """
    if not ham_metin or not ham_metin.strip():
        raise ValueError("Öğrenci optik metni/dosyası boş.")

    cevap_haritasi: dict[tuple[str, str, int], str] = {}
    metin = ham_metin.strip()

    # 1. JSON desteği
    if metin.startswith("{") or metin.startswith("["):
        try:
            veri = json.loads(metin)
            if isinstance(veri, dict) and isinstance(veri.get("cevap_dizisi"), str):
                dizi = veri["cevap_dizisi"]
                for idx, s in enumerate(sorular):
                    cevap_haritasi[(s["oturum"], s["ders_adi"], s["soru_no"])] = (
                        _cevap_karakteri_coz(dizi[idx]) if idx < len(dizi) else ""
                    )
                return cevap_haritasi
            if isinstance(veri, dict) and isinstance(veri.get("cevaplar"), list):
                for item in veri["cevaplar"]:
                    ot, ders, _ = ders_ve_oturum_coz(
                        item.get("ders_adi") or item.get("ders") or "",
                        item.get("oturum"),
                        sinav_turu,
                    )
                    no = int(item.get("soru_no") or 0)
                    cevap_haritasi[(ot, ders, no)] = _cevap_karakteri_coz(item.get("cevap") or "")
                if cevap_haritasi:
                    return cevap_haritasi
        except json.JSONDecodeError:
            pass

    # Derslere göre gruplanmış sorular (sıralı eşleme için)
    ders_sorulari: dict[tuple[str, str], list[dict]] = {}
    for s in sorular:
        ders_sorulari.setdefault((s["oturum"], s["ders_adi"]), []).append(s)

    # 2. Ders: cevap dizisi veya tablo satırları
    numara_cevap_eslesen = False
    for ham_satir in metin.splitlines():
        satir = ham_satir.strip()
        if not satir or satir.startswith("#"):
            continue
        norm_s = _norm(satir)
        if "soru" in norm_s and "cevap" in norm_s:
            continue

        # "Türkçe: ABCDB*E..." veya "TYT Matematik = AB-CD..."
        m_ders_dizi = re.match(r"^([^:|=]{2,50})\s*[:=]\s*([A-Ea-e\-\*_\.\?\s]+)$", satir)
        if m_ders_dizi:
            ham_ders = m_ders_dizi.group(1).strip()
            ham_dizi = m_ders_dizi.group(2).strip()
            # Eğer "TC: 12345..." gibi bir meta satırsa atla
            if _norm(ham_ders) in ("tc", "tc kimlik", "ogrenci", "ad soyad", "kitapcik", "deneme"):
                continue
            ot, ders, _ = ders_ve_oturum_coz(ham_ders, None, sinav_turu)
            hedef_sorular = ders_sorulari.get((ot, ders))
            if not hedef_sorular:
                # Yalnızca ders adıyla eşleşme dene
                for (k_ot, k_ders), lst in ders_sorulari.items():
                    if _norm(k_ders) == _norm(ders):
                        hedef_sorular = lst
                        ot, ders = k_ot, k_ders
                        break
            if hedef_sorular:
                # Boşluklu "A B - C" veya bitişik "AB-C"
                if " " in ham_dizi and all(len(t) == 1 for t in ham_dizi.split()):
                    karakterler = ham_dizi.split()
                else:
                    karakterler = list(re.sub(r"\s+", "", ham_dizi))
                for idx, s in enumerate(hedef_sorular):
                    cevap_haritasi[(s["oturum"], s["ders_adi"], s["soru_no"])] = (
                        _cevap_karakteri_coz(karakterler[idx]) if idx < len(karakterler) else ""
                    )
                numara_cevap_eslesen = True
                continue

        # "Türkçe | 1 | A" veya "LGS | Fen Bilimleri | 4 | C" veya "Türkçe | ABCD..." veya "1 | A"
        parcalar = _satir_parcala(satir)
        if len(parcalar) == 2:
            kol1, kol2 = parcalar[0].strip(), parcalar[1].strip()
            if re.match(r"^\d{1,3}$", kol1) and re.fullmatch(r"[A-Ea-e\-\*_\.\?]+", kol2):
                idx = int(kol1) - 1
                if 0 <= idx < len(sorular):
                    s = sorular[idx]
                    cevap_haritasi[(s["oturum"], s["ders_adi"], s["soru_no"])] = _cevap_karakteri_coz(kol2)
                    numara_cevap_eslesen = True
                    continue
            if re.fullmatch(r"[A-Ea-e\-\*_\.\?\s]+", kol2) and _norm(kol1) not in (
                "tc", "tc kimlik", "ogrenci", "ad soyad", "kitapcik", "deneme"
            ):
                ot, ders, _ = ders_ve_oturum_coz(kol1, None, sinav_turu)
                hedef_sorular = ders_sorulari.get((ot, ders))
                if not hedef_sorular:
                    for (k_ot, k_ders), lst in ders_sorulari.items():
                        if _norm(k_ders) == _norm(ders):
                            hedef_sorular = lst
                            break
                if hedef_sorular:
                    if " " in kol2 and all(len(t) == 1 for t in kol2.split()):
                        karakterler = kol2.split()
                    else:
                        karakterler = list(re.sub(r"\s+", "", kol2))
                    for idx, s in enumerate(hedef_sorular):
                        cevap_haritasi[(s["oturum"], s["ders_adi"], s["soru_no"])] = (
                            _cevap_karakteri_coz(karakterler[idx]) if idx < len(karakterler) else ""
                        )
                    numara_cevap_eslesen = True
                    continue

        if len(parcalar) >= 3:
            ot_aday = None
            kalan = list(parcalar)
            if kalan[0].strip().upper() in ("LGS", "TYT", "AYT"):
                ot_aday = kalan.pop(0).strip().upper()
            if len(kalan) >= 3 and re.match(r"^\d{1,3}$", kalan[1].strip()):
                ot, ders, _ = ders_ve_oturum_coz(kalan[0], ot_aday, sinav_turu)
                no = int(kalan[1].strip())
                cevap_haritasi[(ot, ders, no)] = _cevap_karakteri_coz(kalan[2])
                numara_cevap_eslesen = True
                continue

    if numara_cevap_eslesen and cevap_haritasi:
        return cevap_haritasi

    # 3. "1:A 2:B 3:-" veya "1-A, 2-C" biçimi
    ikililer = re.findall(r"(\d{1,3})\s*[:\-]\s*([A-Ea-e\-\*_\.\?])", metin)
    if len(ikililer) >= max(3, min(10, len(sorular) // 2)):
        for no_str, cev in ikililer:
            idx = int(no_str) - 1
            if 0 <= idx < len(sorular):
                s = sorular[idx]
                cevap_haritasi[(s["oturum"], s["ders_adi"], s["soru_no"])] = _cevap_karakteri_coz(cev)
        return cevap_haritasi

    # 4. Klasik OMR satırı: "61285516846;Hamza Turhan;ABCDB*EA..." veya ham cevap dizisi
    duz_dizi = ""
    for ham_satir in metin.splitlines():
        s = ham_satir.strip()
        if not s or s.startswith("#"):
            continue
        if ";" in s or "|" in s:
            bolumler = [p.strip() for p in re.split(r"[;|]", s) if p.strip()]
            aday = max(bolumler, key=lambda x: len(re.findall(r"[A-Ea-e\-\*_\.]", x)))
            duz_dizi += re.sub(r"[^A-Ea-e\-\*_\.\?]", "", aday)
        else:
            # Sadece şık ve boşluk işaretlerinden oluşan satırları topla
            if re.fullmatch(r"[A-Ea-e\-\*_\.\?\s]+", s):
                duz_dizi += re.sub(r"\s+", "", s)

    if duz_dizi:
        for idx, s in enumerate(sorular):
            cevap_haritasi[(s["oturum"], s["ders_adi"], s["soru_no"])] = (
                _cevap_karakteri_coz(duz_dizi[idx]) if idx < len(duz_dizi) else ""
            )
        return cevap_haritasi

    raise ValueError(
        "Optik dosyadan öğrenci cevapları çözümlenemedi. "
        "Ders bazlı ('Türkçe: ABCD...') veya sıralı OMR ('ABCD*...') biçiminde yükleyin."
    )


def optik_degerlendir(
    deneme_id: int,
    optik_bytes_veya_metin: bytes | str,
    dosya_adi: str = "",
) -> dict:
    """
    Sistemdeki deneme soruları ile öğrenci optiğini karşılaştırır;
    ders bazlı Doğru/Yanlış/Boş/Net, puan/dilim ve konu bazlı eksiklikleri otomatik hesaplar.
    """
    deneme, sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme or not sorular:
        raise ValueError("Seçilen deneme sınavı veya soruları sistemde bulunamadı.")

    if isinstance(optik_bytes_veya_metin, bytes):
        ham_metin = dosyadan_metin_cikar(optik_bytes_veya_metin, dosya_adi)
    else:
        ham_metin = str(optik_bytes_veya_metin or "")

    cevap_haritasi = optik_metni_cozumle(
        ham_metin, sorular=sorular, sinav_turu=deneme["sinav_turu"]
    )

    ders_gruplari: dict[tuple[str, str], dict] = {}
    konu_gruplari: dict[tuple[str, str, str], dict] = {}

    toplam_d = 0
    toplam_y = 0
    toplam_b = 0
    optik_detay_sorular = []
    sirali_cevaplar = []

    for s in sorular:
        ot = s["oturum"]
        ders = s["ders_adi"]
        no = s["soru_no"]
        konu = s["konu_adi"]
        dogru_cevap = s["dogru_cevap"]
        ogr_cevap = cevap_haritasi.get((ot, ders, no), "")
        sirali_cevaplar.append(ogr_cevap if ogr_cevap else "-")

        _, kanonik_ders, prefix = ders_ve_oturum_coz(ders, ot, deneme["sinav_turu"])
        ders_anahtar = (ot, prefix or kanonik_ders)
        if ders_anahtar not in ders_gruplari:
            # Formda AYT Geometri, AYT Matematik kutusuna yazılır ama konu adı korunur
            gorunen_ders = "AYT Matematik" if prefix == "ayt_mat" and kanonik_ders == "AYT Geometri" else kanonik_ders
            ders_gruplari[ders_anahtar] = {
                "oturum": ot,
                "ders_adi": gorunen_ders,
                "prefix": prefix,
                "dogru": 0,
                "yanlis": 0,
                "bos": 0,
            }

        konu_anahtar = (ot, kanonik_ders, konu)
        if konu_anahtar not in konu_gruplari:
            konu_gruplari[konu_anahtar] = {
                "oturum": ot,
                "ders_adi": kanonik_ders,
                "konu_adi": konu,
                "dogru": 0,
                "yanlis": 0,
                "bos": 0,
                "yanlis_sorular": [],
                "bos_sorular": [],
            }

        if not ogr_cevap:
            durum_harf = "B"
            toplam_b += 1
            ders_gruplari[ders_anahtar]["bos"] += 1
            konu_gruplari[konu_anahtar]["bos"] += 1
            konu_gruplari[konu_anahtar]["bos_sorular"].append(f"S{no}")
        elif ogr_cevap == dogru_cevap:
            durum_harf = "D"
            toplam_d += 1
            ders_gruplari[ders_anahtar]["dogru"] += 1
            konu_gruplari[konu_anahtar]["dogru"] += 1
        else:
            durum_harf = "Y"
            toplam_y += 1
            ders_gruplari[ders_anahtar]["yanlis"] += 1
            konu_gruplari[konu_anahtar]["yanlis"] += 1
            konu_gruplari[konu_anahtar]["yanlis_sorular"].append(f"S{no}")

        optik_detay_sorular.append(
            {
                "ot": ot,
                "ders": kanonik_ders,
                "no": no,
                "konu": konu,
                "dogru": dogru_cevap,
                "cevap": ogr_cevap or "-",
                "durum": durum_harf,
                "soru": s.get("soru_metni") or "",
            }
        )

    ders_kayitlari = [
        (g["oturum"], g["ders_adi"], float(g["dogru"]), float(g["yanlis"]))
        for g in ders_gruplari.values()
    ]
    ders_bos_haritasi = {
        f"{g['oturum']}|{g['ders_adi']}": float(g["bos"])
        for g in ders_gruplari.values()
    }
    detaylar, ozet = ders_netlerini_ve_ozeti_hesapla(
        deneme["sinav_turu"],
        ders_kayitlari,
        ayt_alan=deneme["ayt_alan"],
        ders_bos_haritasi=ders_bos_haritasi,
    )
    if isinstance(ozet.get("ders_netleri"), dict):
        ozet["ders_netleri"] = {
            (f"{k[0]} - {k[1]}" if isinstance(k, tuple) else str(k)): v
            for k, v in ozet["ders_netleri"].items()
        }

    ders_prefix_dy = {}
    bolen = 3.0 if deneme["sinav_turu"] == "LGS" else 4.0
    for g in ders_gruplari.values():
        if not g["prefix"]:
            continue
        net = round(g["dogru"] - (g["yanlis"] / bolen), 2)
        ders_prefix_dy[g["prefix"]] = {
            "oturum": g["oturum"],
            "ders_adi": g["ders_adi"],
            "d": g["dogru"],
            "y": g["yanlis"],
            "b": g["bos"],
            "net": net,
        }

    konu_sonuclari = []
    eksik_konular_ozet = []
    for k in konu_gruplari.values():
        y = k["yanlis"]
        b = k["bos"]
        d = k["dogru"]
        if y == 0 and b == 0:
            durum = "IYI"
        elif d > y and b == 0:
            durum = "GELISTIRILMELI"
        else:
            durum = "EKSIK"

        not_parcalari = []
        if k["yanlis_sorular"]:
            not_parcalari.append("Y: " + ", ".join(k["yanlis_sorular"][:6]))
        if k["bos_sorular"]:
            not_parcalari.append("B: " + ", ".join(k["bos_sorular"][:6]))
        soru_notu = " | ".join(not_parcalari)[:120]

        konu_sonuclari.append(
            {
                "oturum": k["oturum"],
                "ders_adi": k["ders_adi"],
                "konu_adi": k["konu_adi"],
                "dogru": d,
                "yanlis": y,
                "bos": b,
                "soru_notu": soru_notu,
                "eksik_durumu": durum,
            }
        )
        if durum != "IYI":
            eksik_konular_ozet.append(f"{k['ders_adi']} ({k['konu_adi']})")

    # Eksik konuları üste al (en çok yanlışı olanlar önce)
    konu_sonuclari.sort(
        key=lambda x: (0 if x["eksik_durumu"] != "IYI" else 1, -(x["yanlis"] * 2 + x["bos"]), x["ders_adi"])
    )

    zayif_metin = ", ".join(eksik_konular_ozet[:12])
    while len(zayif_metin.encode("utf-8")) > 280:
        zayif_metin = zayif_metin[:-1]
    zayif_metin = zayif_metin.rstrip(", ")

    return {
        "deneme": deneme,
        "toplam_soru": len(sorular),
        "toplam_dogru": toplam_d,
        "toplam_yanlis": toplam_y,
        "toplam_bos": toplam_b,
        "ders_prefix_dy": ders_prefix_dy,
        "konu_sonuclari": konu_sonuclari,
        "zayif_dersler_metin": zayif_metin,
        "ozet": ozet,
        "optik_dosya_adi": (dosya_adi or "optik_metin")[:255],
        "optik_cevaplar_raw": "".join(sirali_cevaplar),
        "optik_detay_json": json.dumps(optik_detay_sorular, ensure_ascii=False),
    }


def ornek_deneme_csv_uret(deneme_id: int) -> str:
    deneme, sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return ""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Oturum", "Ders", "SoruNo", "Konu", "DogruCevap"])
    for s in sorular:
        writer.writerow([s["oturum"], s["ders_adi"], s["soru_no"], s["konu_adi"], s["dogru_cevap"]])
    return buf.getvalue()


def ornek_deneme_pdf_uret(deneme_id: int) -> bytes:
    deneme, sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return b""
    satirlar = [
        f"{deneme['deneme_adi']} ({deneme['sinav_turu']}) - Cevap Anahtari ve Konu Haritasi",
        "Oturum | Ders | SoruNo | Konu | DogruCevap",
    ]
    for s in sorular:
        satirlar.append(
            f"{s['oturum']} | {s['ders_adi']} | {s['soru_no']} | {s['konu_adi']} | {s['dogru_cevap']}"
        )
    return _saf_python_basit_pdf(satirlar)


def ornek_optik_txt_uret(deneme_id: int, ogrenci_ad: str = "Ogrenci") -> str:
    deneme, sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return ""
    satirlar = [f"# {deneme['deneme_adi']} - Ornek Ogrenci Optigi ({ogrenci_ad})"]
    gruplar: dict[tuple[str, str], list[dict]] = {}
    for s in sorular:
        gruplar.setdefault((s["oturum"], s["ders_adi"]), []).append(s)

    secenekler = ("A", "B", "C", "D")
    for (ot, ders), lst in gruplar.items():
        dizi = []
        for idx, s in enumerate(lst, 1):
            if idx % 7 == 0:
                dizi.append("-")  # boş
            elif idx % 5 == 0:
                # yanlış şık üret
                yanlis = next(c for c in secenekler if c != s["dogru_cevap"])
                dizi.append(yanlis)
            else:
                dizi.append(s["dogru_cevap"])
        etiket = f"{ot} {ders}" if deneme["sinav_turu"] == "YKS" and ot == "TYT" and ders in ("Türkçe", "Matematik", "Tarih", "Coğrafya", "Felsefe", "Din Kültürü") else ders
        satirlar.append(f"{etiket}: {''.join(dizi)}")
    return "\n".join(satirlar)


def _sutun_indeksten_harfe(idx: int) -> str:
    harf = ""
    n = idx + 1
    while n > 0:
        n, kalan = divmod(n - 1, 26)
        harf = chr(ord("A") + kalan) + harf
    return harf


def _satirlardan_xlsx_uret(satirlar: list[list], sayfa_adi: str = "Deneme") -> bytes:
    """Harici kütüphane olmadan standart bir .xlsx çalışma kitabı üretir."""
    satir_xml_parcalari = []
    for r_idx, satir in enumerate(satirlar, 1):
        hucre_xml = []
        for c_idx, deger in enumerate(satir):
            ref = f"{_sutun_indeksten_harfe(c_idx)}{r_idx}"
            if isinstance(deger, (int, float)) and not isinstance(deger, bool):
                hucre_xml.append(f'<c r="{ref}"><v>{deger}</v></c>')
            else:
                metin = _xml_escape(str(deger if deger is not None else ""))
                hucre_xml.append(
                    f'<c r="{ref}" t="inlineStr"><is><t>{metin}</t></is></c>'
                )
        satir_xml_parcalari.append(f'<row r="{r_idx}">{"".join(hucre_xml)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(satir_xml_parcalari)}</sheetData>'
        '</worksheet>'
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{_xml_escape(sayfa_adi[:31])}" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>'
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def ornek_deneme_xlsx_uret(deneme_id: int) -> bytes:
    deneme, sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return b""
    satirlar = [["Oturum", "Ders", "SoruNo", "Konu", "DogruCevap"]]
    for s in sorular:
        satirlar.append([s["oturum"], s["ders_adi"], s["soru_no"], s["konu_adi"], s["dogru_cevap"]])
    return _satirlardan_xlsx_uret(satirlar, sayfa_adi="CevapAnahtari")


def ornek_optik_xlsx_uret(deneme_id: int, ogrenci_ad: str = "Ogrenci") -> bytes:
    deneme, sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return b""
    satirlar = [["Oturum", "Ders", "SoruNo", "OgrenciCevabi"]]
    secenekler = ("A", "B", "C", "D")
    for idx, s in enumerate(sorular, 1):
        if idx % 7 == 0:
            cev = "-"
        elif idx % 5 == 0:
            cev = next(c for c in secenekler if c != s["dogru_cevap"])
        else:
            cev = s["dogru_cevap"]
        satirlar.append([s["oturum"], s["ders_adi"], s["soru_no"], cev])
    return _satirlardan_xlsx_uret(satirlar, sayfa_adi="OgrenciOptik")
