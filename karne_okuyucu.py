"""
Karne Görseli (SS: PNG, JPG, JPEG, WEBP) ve PDF Okuma / Çözümleme Modülü.

Dış kurumlarda veya çevrimiçi platformlarda girilen deneme sınavlarının
karnelerini (ekran görüntüsü veya PDF) OCR ve metin ayrıştırma ile okuyarak
sistemdeki ders netleri, puan, yüzdelik dilim ve eksik konu yapılarına dönüştürür.
"""

from __future__ import annotations

import os
import re
import signal
import statistics
import subprocess
import tempfile
import time
from typing import Any

from deneme_optik import _TR_CEVIRI, _norm, ders_ve_oturum_coz
from fonk import (
    LGS_DERSLER,
    SDS_FORM_DERSLERI,
    YKS_AYT_FORM_DERSLERI,
    YKS_TYT_FORM_DERSLERI,
    _lgs_net_ten_puan_ve_dilim,
    _tyt_ham_puan_hesapla,
    _yks_puan_ten_dilim,
    ders_netlerini_ve_ozeti_hesapla,
)
from konu_katalogu import KONU_KATALOGU

IZINLI_KARNE_UZANTILARI = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".bmp", ".tif", ".tiff"}
GORSEL_UZANTILAR = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
MAKS_KARNE_BOYUT = 15 * 1024 * 1024  # 15 MB

_YKS_TYT_SORU_SAYILARI = {
    "Türkçe": 40,
    "Matematik": 40,
    "Tarih": 5,
    "Coğrafya": 5,
    "Felsefe": 5,
    "Din Kültürü": 5,
    "Fizik": 7,
    "Kimya": 7,
    "Biyoloji": 6,
}

_LGS_SORU_SAYILARI = {
    "Türkçe": 20,
    "Matematik": 20,
    "Fen Bilimleri": 20,
    "T.C. İnkılap Tarihi": 10,
    "Din Kültürü": 10,
    "Yabancı Dil": 10,
}

_LGS_EK_SORU_SAYILARI = {
    **_LGS_SORU_SAYILARI,
    "_SOSYAL_": 10,
    "_TYT_SOSYAL_": 10,
    "Tarih": 10,
    "Din Kültürü ve Ahlak Bilgisi": 10,
}


def _varsayilan_soru_bul(ders_kod: str, satir_bolen: float, sds_mi: bool = False) -> int | None:
    """Sınav türüne göre dersin standart soru sayısını döndürür."""
    if satir_bolen == 3.0:
        return _LGS_EK_SORU_SAYILARI.get(ders_kod)
    if sds_mi:
        return None
    return _YKS_TYT_SORU_SAYILARI.get(ders_kod)


def _lgs_metin_ipucu_var_mi(norm_t: str) -> bool:
    """Normalize edilmiş metinde LGS veya 8. sınıf belirteci olup olmadığını döndürür."""
    return (
        "lgs" in norm_t
        or "inkilap" in norm_t
        or bool(re.search(r"\b8\s*[.\-/]?\s*(?:sinif|snf)\b", norm_t))
    )


def _ara_sinif_metin_ipucu_var_mi(norm_t: str) -> bool:
    """Normalize edilmiş metinde 9/10/11. sınıf, GİS, Maarif Modeli veya SDS (Ara Sınıf) belirteci olup olmadığını döndürür."""
    return (
        "ara sinif" in norm_t
        or "maarif" in norm_t
        or "tymm" in norm_t
        or "gelisim izleme" in norm_t
        or bool(re.search(r"\b(?:sds|kds|gis)\b|\bgis[-–\s]*\d+\b", norm_t))
        or any(
            k in norm_t
            for k in (
                "sinif degerlendirme",
                "kazanim degerlendirme",
                "tarama sinavi",
                "ortak yazili",
                "karisik deneme",
                "karma deneme",
            )
        )
        or bool(re.search(r"\b(?:9|10|11)\s*[.\-/]?\s*(?:sinif|snf|say|ea|soz|mf|tm|ts)\b", norm_t))
        or bool(re.search(r"\b(?:ozdebir|toder|yks|tyt|ayt)[-/\s]*(?:9|10|11)\b", norm_t))
    )


# Karne satırlarında ders adını yakalamak için uzundan kısaya sıralı eşleşme kalıpları
# (norm_kalip, (zorunlu_oturum_veya_None, kanonik_ders_veya_ozel_kod))
_KARNE_DERS_KALIPLARI: list[tuple[str, tuple[str | None, str]]] = [
    ("t.c. inkilap tarihi ve ataturkculuk", ("LGS", "T.C. İnkılap Tarihi")),
    ("tc inkilap tarihi ve ataturkculuk", ("LGS", "T.C. İnkılap Tarihi")),
    ("inkilap tarihi ve ataturkculuk", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c. ink. tar. ve ataturkculuk", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c. ink. tar. ve ata.", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c. inkilap tarihi", ("LGS", "T.C. İnkılap Tarihi")),
    ("tc inkilap tarihi", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c. inkilap tar.", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c. ink. tar.", ("LGS", "T.C. İnkılap Tarihi")),
    ("ink. tar. ve ata.", ("LGS", "T.C. İnkılap Tarihi")),
    ("inkilap tarihi", ("LGS", "T.C. İnkılap Tarihi")),
    ("ink. tarihi", ("LGS", "T.C. İnkılap Tarihi")),
    ("ink. tar.", ("LGS", "T.C. İnkılap Tarihi")),
    ("inkilap t.", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c. ink.", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c inkilap", ("LGS", "T.C. İnkılap Tarihi")),
    ("tc ink.", ("LGS", "T.C. İnkılap Tarihi")),
    ("t.c ink.", ("LGS", "T.C. İnkılap Tarihi")),
    ("inkilap", ("LGS", "T.C. İnkılap Tarihi")),
    ("ataturkculuk", ("LGS", "T.C. İnkılap Tarihi")),
    ("din kulturu ve ahlak bilgisi", (None, "Din Kültürü ve Ahlak Bilgisi")),
    ("din kulturu ve ahlak", (None, "Din Kültürü")),
    ("din kulturu ve a.b.", (None, "Din Kültürü")),
    ("din kulturu ve ab", (None, "Din Kültürü")),
    ("din k. ve a.b.", (None, "Din Kültürü")),
    ("din kulturu", (None, "Din Kültürü")),
    ("din kul.", (None, "Din Kültürü")),
    ("din k.", (None, "Din Kültürü")),
    ("dkab", (None, "Din Kültürü")),
    ("ayt-edebiyat-sosyal", ("AYT", "_AYT_ED_SOS1_")),
    ("edebiyat-sosyal bilimler-1", ("AYT", "_AYT_ED_SOS1_")),
    ("edebiyat-sosyal bilimler 1", ("AYT", "_AYT_ED_SOS1_")),
    ("edebiyat-sosyal-1", ("AYT", "_AYT_ED_SOS1_")),
    ("edebiyat sosyal-1", ("AYT", "_AYT_ED_SOS1_")),
    ("edebiyat-sosyal", ("AYT", "_AYT_ED_SOS1_")),
    ("t.d.e.-sos.bil.-1", ("AYT", "_AYT_ED_SOS1_")),
    ("turk dili ve edebiyati", (None, "Türk Dili ve Edebiyatı")),
    ("t. dili ve edebiyati", (None, "Türk Dili ve Edebiyatı")),
    ("t.dili ve edebiyati", (None, "Türk Dili ve Edebiyatı")),
    ("t. dili ve edeb.", (None, "Türk Dili ve Edebiyatı")),
    ("t.dili ve edeb.", (None, "Türk Dili ve Edebiyatı")),
    ("turk dili ve edeb.", (None, "Türk Dili ve Edebiyatı")),
    ("turk dili ve edeb", (None, "Türk Dili ve Edebiyatı")),
    ("turk dili ve ed.", (None, "Türk Dili ve Edebiyatı")),
    ("turk dili ve edb.", (None, "Türk Dili ve Edebiyatı")),
    ("turk dili ed.", (None, "Türk Dili ve Edebiyatı")),
    ("turk dili edebiyati", (None, "Türk Dili ve Edebiyatı")),
    ("turk dili", (None, "Türk Dili ve Edebiyatı")),
    ("ayt edebiyat", ("AYT", "Türk Dili ve Edebiyatı")),
    ("t.d.e.", (None, "Türk Dili ve Edebiyatı")),
    ("tde", (None, "Türk Dili ve Edebiyatı")),
    ("edebiyati", (None, "Türk Dili ve Edebiyatı")),
    ("edebiyat", (None, "Türk Dili ve Edebiyatı")),
    ("edeb.", (None, "Türk Dili ve Edebiyatı")),
    ("yabanci dil (ingilizce)", (None, "Yabancı Dil")),
    ("yabanci dil / ingilizce", (None, "Yabancı Dil")),
    ("ingilizce (yabanci dil)", (None, "Yabancı Dil")),
    ("yabanci dil (ing)", (None, "Yabancı Dil")),
    ("yabanci dil", (None, "Yabancı Dil")),
    ("yab. dil", (None, "Yabancı Dil")),
    ("yab.dil", (None, "Yabancı Dil")),
    ("ingilizcesi", (None, "Yabancı Dil")),
    ("ingilizce", (None, "Yabancı Dil")),
    ("ing.", (None, "Yabancı Dil")),
    ("temel matematik", ("TYT", "Matematik")),
    ("temel mat.", ("TYT", "Matematik")),
    ("temel mat", ("TYT", "Matematik")),
    ("ileri matematik", ("AYT", "AYT Matematik")),
    ("tyt matematik", ("TYT", "Matematik")),
    ("tyt-matematik", ("TYT", "Matematik")),
    ("tyt turkce", ("TYT", "Türkçe")),
    ("tyt-turkce", ("TYT", "Türkçe")),
    ("tyt sosyal bilimler", ("TYT", "_TYT_SOSYAL_")),
    ("ayt-sosyal bilimler-2", ("AYT", "_AYT_SOS2_")),
    ("ayt-sosyal bilimler-1", ("AYT", "_AYT_SOS1_")),
    ("ayt-sosyal bilimler", ("AYT", "_AYT_SOS2_")),
    ("sosyal bilimler-2", ("AYT", "_AYT_SOS2_")),
    ("sosyal bilimler 2", ("AYT", "_AYT_SOS2_")),
    ("sosyal-2", ("AYT", "_AYT_SOS2_")),
    ("sos. bil.-2", ("AYT", "_AYT_SOS2_")),
    ("sosyal bilimler-1", ("AYT", "_AYT_SOS1_")),
    ("sosyal bilimler 1", ("AYT", "_AYT_SOS1_")),
    ("sosyal-1", ("AYT", "_AYT_SOS1_")),
    ("sos. bil.-1", ("AYT", "_AYT_SOS1_")),
    ("sosyal bilimler", (None, "_TYT_SOSYAL_")),
    ("sosyal bilgiler", (None, "_SOSYAL_")),
    ("sosyal bilg.", (None, "_SOSYAL_")),
    ("sosyal bil.", (None, "_SOSYAL_")),
    ("sosyal b.", (None, "_SOSYAL_")),
    ("sos. bilg.", (None, "_SOSYAL_")),
    ("sos. bil.", (None, "_SOSYAL_")),
    ("sosyal", (None, "_SOSYAL_")),
    ("tyt fen bilimleri", ("TYT", "_TYT_FEN_")),
    ("ayt-fen bilimleri", ("AYT", "_AYT_FEN_")),
    ("ayt fen bilimleri", ("AYT", "_AYT_FEN_")),
    ("fen bilimleri", (None, "Fen Bilimleri")),
    ("fen bilgisi", (None, "Fen Bilimleri")),
    ("fen bil.", (None, "Fen Bilimleri")),
    ("fen b.", (None, "Fen Bilimleri")),
    ("ayt matematik", ("AYT", "AYT Matematik")),
    ("ayt-matematik", ("AYT", "AYT Matematik")),
    ("ayt mat.", ("AYT", "AYT Matematik")),
    ("ayt mat", ("AYT", "AYT Matematik")),
    ("ayt geometri", ("AYT", "AYT Geometri")),
    ("ayt-geometri", ("AYT", "AYT Geometri")),
    ("ayt fizik", ("AYT", "AYT Fizik")),
    ("ayt-fizik", ("AYT", "AYT Fizik")),
    ("ayt kimya", ("AYT", "AYT Kimya")),
    ("ayt-kimya", ("AYT", "AYT Kimya")),
    ("ayt biyoloji", ("AYT", "AYT Biyoloji")),
    ("ayt-biyoloji", ("AYT", "AYT Biyoloji")),
    ("ayt-edebiyat", ("AYT", "Türk Dili ve Edebiyatı")),
    ("ayt-tarih", ("AYT", "Tarih")),
    ("ayt-cografya", ("AYT", "Coğrafya")),
    ("ayt-felsefe", ("AYT", "Felsefe")),
    ("felsefe grubu", (None, "Felsefe")),
    ("secmeli felsefe", (None, "Felsefe")),
    ("felsefesi", (None, "Felsefe")),
    ("felsefe", (None, "Felsefe")),
    ("psikoloji", ("AYT", "Psikoloji")),
    ("sosyoloji", ("AYT", "Sosyoloji")),
    ("mantik", ("AYT", "Mantık")),
    ("cografya-2", ("AYT", "Coğrafya")),
    ("cografya-1", ("AYT", "Coğrafya")),
    ("cografya 2", ("AYT", "Coğrafya")),
    ("cografya 1", ("AYT", "Coğrafya")),
    ("cografyasi", (None, "Coğrafya")),
    ("cografya", (None, "Coğrafya")),
    ("tarih-2", ("AYT", "Tarih")),
    ("tarih-1", ("AYT", "Tarih")),
    ("tarih 2", ("AYT", "Tarih")),
    ("tarih 1", ("AYT", "Tarih")),
    ("tarihi", (None, "Tarih")),
    ("tarih", (None, "Tarih")),
    ("geometri", (None, "_GEOMETRI_")),
    ("matematik-2", ("AYT", "AYT Matematik")),
    ("matematik 2", ("AYT", "AYT Matematik")),
    ("matematik-1", ("TYT", "Matematik")),
    ("matematik 1", ("TYT", "Matematik")),
    ("matematigi", (None, "Matematik")),
    ("matematik", (None, "Matematik")),
    ("mat.", (None, "Matematik")),
    ("turkcesi", (None, "Türkçe")),
    ("turkce", (None, "Türkçe")),
    ("tur.", (None, "Türkçe")),
    ("fizigi", (None, "Fizik")),
    ("fizik", (None, "Fizik")),
    ("kimyasi", (None, "Kimya")),
    ("kimya", (None, "Kimya")),
    ("biyolojisi", (None, "Biyoloji")),
    ("biyoloji", (None, "Biyoloji")),
]

_OCR_DERS_DUZELTME = {
    "tiirkce": "turkce",
    "tiirkçe": "turkce",
    "turkce": "turkce",
    "matematık": "matematik",
    "fen bılımlerı": "fen bilimleri",
    "inkılap": "inkilap",
    "ınkılap": "inkilap",
    "cografya": "cografya",
    "bıyolojı": "biyoloji",
    "fızık": "fizik",
    "flzik": "fizik",
    "fizlk": "fizik",
    "fiz1k": "fizik",
    "f1zik": "fizik",
    "f1z1k": "fizik",
    "klmya": "kimya",
    "k1mya": "kimya",
    "kımya": "kimya",
    "blyoloji": "biyoloji",
    "biyo1oji": "biyoloji",
    "ingılızce": "ingilizce",
    "ıngılızce": "ingilizce",
    "edebıyat": "edebiyat",
    "kultiirii": "kulturu",
    "ku1turu": "kulturu",
    "kültürii": "kulturu",
    "sosya1": "sosyal",
    "bi1giler": "bilgiler",
}

_GENEL_TOPLAM_BITIS_KELIMELERI = (
    "toplam",
    "genel toplam",
    "genel sonuc",
    "genel basari",
    "sinav ozeti",
    "tyt toplam",
    "ayt toplam",
    "lgs toplam",
)

_TOPLAM_SATIR_KELIMELERI = (
    *_GENEL_TOPLAM_BITIS_KELIMELERI,
    "sayisal bolum",
    "sozel bolum",
)

_DENEME_BASLIK_IPUCLARI = (
    "deneme",
    "sinav",
    "yayin",
    "ozdebir",
    "toder",
    "palme",
    "bilfen",
    "okyanus",
    "hiz",
    "limit",
    "3d",
    "bilgi sarmal",
    "apotemi",
    "karekok",
    "kr akademi",
    "isleyen zeka",
    "sinavza",
    "turkiye geneli",
    "kurumsal",
    "kazanim",
    "tyt-",
    "ayt-",
    "lgs-",
    "tarama",
)

_BASLIK_HARIC_KELIMELER = (
    "sinav sonuc belgesi",
    "ogrenci karnesi",
    "kariyer & sinav planlama",
    "sinav planlama platformu",
    "ders adi",
    "soru sayisi",
    "dogru yanlis",
    "tc kimlik",
    "ogrenci adi",
    "sayfa ",
    "basari orani",
    "konu analizi",
    "kazanim analizi",
)


def _ocr_turkce_normalize(metin: str) -> str:
    """Türkçe karakterleri ve yaygın Tesseract OCR harf kaymalarını normalize eder."""
    s = _norm(metin).replace("ı", "i")
    s = re.sub(r"t\.c\.(?=[a-z])", "t.c. ", s)
    s = re.sub(
        r"\b(tarih|cografya|matematik|sosyal bilimler|sosyal|edebiyat|felsefe)\s*[-–—]\s*([12])\b",
        r"\1-\2",
        s,
    )
    for bozuk, duzgun in _OCR_DERS_DUZELTME.items():
        s = s.replace(bozuk, duzgun)
    return s


def dosya_turu_algila(dosya_bytes: bytes, dosya_adi: str = "") -> str:
    """Dosya içeriği (magic bytes) ve uzantısından dosya biçimini döndürür."""
    if not dosya_bytes:
        raise ValueError("Yüklenen karne dosyası boş.")
    if len(dosya_bytes) > MAKS_KARNE_BOYUT:
        raise ValueError("Karne dosyası en fazla 15 MB olabilir.")

    if dosya_bytes[:4] == b"%PDF":
        return "pdf"
    if dosya_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if dosya_bytes[:3] == b"\xff\xd8\xff":
        return "jpg"
    if dosya_bytes[:4] == b"RIFF" and dosya_bytes[8:12] == b"WEBP":
        return "webp"
    if dosya_bytes[:2] == b"BM":
        return "bmp"
    if dosya_bytes[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if dosya_bytes[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"

    ext = os.path.splitext((dosya_adi or "").strip().lower())[1]
    if ext == ".pdf":
        return "pdf"
    if ext in GORSEL_UZANTILAR:
        return ext.lstrip(".")
    raise ValueError(
        "Desteklenmeyen dosya biçimi. Lütfen PDF, JPG, JPEG, PNG veya WEBP karne dosyası yükleyin."
    )


def _tsv_den_satirlari_olustur(tsv_metin: str) -> tuple[list[dict[str, Any]], int]:
    """
    Tesseract TSV çıktısından kelimeleri dikey merkezlerine göre tablo satırlarına gruplar.
    Her satır: {'text': str, 'words': [{'text', 'left', 'right', 'cy'}]}.
    """
    kelimeler = []
    yukseklikler = []

    for idx, satir in enumerate(tsv_metin.splitlines()):
        if idx == 0:
            continue
        parcalar = satir.split("\t")
        if len(parcalar) < 12:
            continue
        text = parcalar[11].strip()
        if not text:
            continue
        try:
            left = int(parcalar[6])
            top = int(parcalar[7])
            width = int(parcalar[8])
            height = int(parcalar[9])
            conf = float(parcalar[10])
        except ValueError:
            continue
        if conf < 0:
            continue
        if height > 0:
            yukseklikler.append(height)
        kelimeler.append(
            {
                "text": text,
                "left": left,
                "right": left + max(1, width),
                "cy": top + (height / 2.0),
                "height": max(8, height),
                "conf": conf,
            }
        )

    if not kelimeler:
        return [], 0

    medyan_h = statistics.median(yukseklikler) if yukseklikler else 16.0
    satir_esik = max(8.0, medyan_h * 0.62)

    kelimeler.sort(key=lambda w: (w["cy"], w["left"]))
    gruplar: list[list[dict[str, Any]]] = []
    grup_cy: list[float] = []

    for w in kelimeler:
        placed = False
        for gi in range(len(gruplar) - 1, -1, -1):
            if abs(w["cy"] - grup_cy[gi]) <= satir_esik:
                gruplar[gi].append(w)
                grup_cy[gi] = sum(x["cy"] for x in gruplar[gi]) / len(gruplar[gi])
                placed = True
                break
        if not placed:
            gruplar.append([w])
            grup_cy.append(w["cy"])

    satirlar: list[dict[str, Any]] = []
    alfa_sayac = 0
    for grp in gruplar:
        grp.sort(key=lambda w: w["left"])
        parca_metin = []
        onceki_sag = None
        for w in grp:
            if onceki_sag is not None:
                bosluk = w["left"] - onceki_sag
                parca_metin.append("  " if bosluk > medyan_h * 1.35 else " ")
            parca_metin.append(w["text"])
            onceki_sag = w["right"]
        satir_str = "".join(parca_metin).strip()
        if satir_str:
            alfa_sayac += sum(1 for c in satir_str if c.isalnum())
            satirlar.append({"text": satir_str, "words": grp})

    return satirlar, alfa_sayac


def _tesseract_calistir(img_path: str, psm: str = "6", zaman_asimi: int = 12) -> tuple[list[dict[str, Any]], int]:
    ocr_env = dict(os.environ)
    ocr_env["OMP_THREAD_LIMIT"] = "1"
    proc = None
    try:
        proc = subprocess.Popen(
            ["tesseract", img_path, "stdout", "-l", "tur+eng", "--psm", psm, "tsv"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=ocr_env,
            start_new_session=True,
        )
        stdout_str, _ = proc.communicate(timeout=zaman_asimi)
        if proc.returncode == 0 and stdout_str and stdout_str.strip():
            return _tsv_den_satirlari_olustur(stdout_str)
    except FileNotFoundError:
        raise RuntimeError("Sunucuda OCR motoru (tesseract) bulunamadı.")
    except subprocess.TimeoutExpired:
        if proc is not None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                proc.kill()
            proc.communicate()
        return [], 0
    return [], 0


def _ffmpeg_ile_goruntu_iyilestir(girdi_yolu: str, cikti_yolu: str, filtre: str) -> bool:
    try:
        res = subprocess.run(
            ["ffmpeg", "-y", "-i", girdi_yolu, "-vf", filtre, cikti_yolu],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.returncode == 0 and os.path.exists(cikti_yolu)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _satir_ders_puani_say(satirlar: list[dict[str, Any]]) -> int:
    """Çıkarılan satırlarda kaç adet olası ders/sayı satırı olduğunu hızlıca sayar."""
    skor = 0
    for s in satirlar:
        txt = _ocr_turkce_normalize(s["text"])
        for kalip, _ in _KARNE_DERS_KALIPLARI:
            if kalip in txt:
                if re.search(r"\d", txt):
                    skor += 3
                else:
                    skor += 1
                break
    return skor


def _gorselden_ocr_cikar(
    img_path: str,
    sadece_temel: bool = False,
    bitis_limiti: float | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Görsel dosyasından TSV satırları çıkarır; gerekirse büyütme ve koyu-tema tersleme dener."""
    satirlar1, alfa1 = _tesseract_calistir(img_path, psm="6")
    skor1 = _satir_ders_puani_say(satirlar1)

    if sadece_temel or (skor1 >= 5 and alfa1 >= 45):
        return satirlar1, "\n".join(s["text"] for s in satirlar1)

    en_iyi_satirlar = satirlar1
    en_iyi_skor = (skor1, alfa1)
    yuksek_boyut = os.path.getsize(img_path) > 350_000
    olcek_filtre = "format=gray" if yuksek_boyut else "scale=iw*2:-1:flags=lanczos,format=gray"

    with tempfile.TemporaryDirectory() as tmpdir:
        if (bitis_limiti is None or time.monotonic() < bitis_limiti) and not yuksek_boyut:
            up_path = os.path.join(tmpdir, "upscaled.png")
            if _ffmpeg_ile_goruntu_iyilestir(img_path, up_path, olcek_filtre):
                s2, a2 = _tesseract_calistir(up_path, psm="6")
                k2 = (_satir_ders_puani_say(s2), a2)
                if k2 > en_iyi_skor:
                    en_iyi_satirlar = s2
                    en_iyi_skor = k2

        if en_iyi_skor[0] < 6 and (bitis_limiti is None or time.monotonic() < bitis_limiti):
            neg_path = os.path.join(tmpdir, "negated.png")
            if _ffmpeg_ile_goruntu_iyilestir(img_path, neg_path, f"{olcek_filtre},negate"):
                s3, a3 = _tesseract_calistir(neg_path, psm="6")
                k3 = (_satir_ders_puani_say(s3), a3)
                if k3 > en_iyi_skor:
                    en_iyi_satirlar = s3
                    en_iyi_skor = k3

        if en_iyi_skor[0] < 4 and (bitis_limiti is None or time.monotonic() < bitis_limiti):
            s4, a4 = _tesseract_calistir(img_path, psm="4")
            k4 = (_satir_ders_puani_say(s4), a4)
            if k4 > en_iyi_skor:
                en_iyi_satirlar = s4

    return en_iyi_satirlar, "\n".join(s["text"] for s in en_iyi_satirlar)


def _pdf_gorselden_ocr_cikar(
    pdf_yolu: str,
    tmpdir: str,
    maks_sayfa: int = 2,
    sadece_temel: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    """PDF sayfalarını pdftoppm ile PNG'ye çevirip Tesseract OCR uygular."""
    sayfa_oneki = os.path.join(tmpdir, "sayfa")
    try:
        subprocess.run(
            ["pdftoppm", "-png", "-r", "150", "-f", "1", "-l", str(maks_sayfa), pdf_yolu, sayfa_oneki],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
    except FileNotFoundError:
        raise RuntimeError("Taranmış PDF okumak için pdftoppm aracı bulunamadı.")
    except subprocess.TimeoutExpired:
        raise ValueError("PDF sayfaları görüntüye dönüştürülürken zaman aşımı oluştu.")
    except subprocess.CalledProcessError as e:
        raise ValueError(f"PDF sayfaları görüntüye dönüştürülemedi: {e.stderr or e}")

    sayfa_gorselleri = sorted(
        os.path.join(tmpdir, ad)
        for ad in os.listdir(tmpdir)
        if ad.startswith("sayfa") and ad.endswith(".png")
    )
    tum_satirlar: list[dict[str, Any]] = []
    tum_metin: list[str] = []
    bitis_limiti = time.monotonic() + 18.0
    for img in sayfa_gorselleri:
        if time.monotonic() >= bitis_limiti and tum_satirlar:
            break
        s_lst, m_txt = _gorselden_ocr_cikar(img, sadece_temel=sadece_temel, bitis_limiti=bitis_limiti)
        tum_satirlar.extend(s_lst)
        if m_txt.strip():
            tum_metin.append(m_txt)
    return tum_satirlar, "\n".join(tum_metin)


def karne_dosyasindan_metin_ve_satirlar_cikar(
    dosya_bytes: bytes,
    dosya_adi: str = "",
) -> tuple[list[dict[str, Any]], str, str]:
    """
    PDF veya görsel (PNG, JPG, JPEG, WEBP) dosyasından satır listesi, ham metin ve
    okuma yöntemini döndürür.
    """
    bicim = dosya_turu_algila(dosya_bytes, dosya_adi)

    with tempfile.TemporaryDirectory() as tmpdir:
        girdi_yolu = os.path.join(tmpdir, f"karne.{bicim}")
        with open(girdi_yolu, "wb") as f:
            f.write(dosya_bytes)

        if bicim == "pdf":
            try:
                res = subprocess.run(
                    ["pdftotext", "-layout", girdi_yolu, "-"],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                pdf_metin = res.stdout or ""
                if res.returncode == 0 and len(re.sub(r"\s+", "", pdf_metin)) >= 40:
                    satirlar = [
                        {"text": line.strip(), "raw_text": line, "words": []}
                        for line in pdf_metin.splitlines()
                        if line.strip()
                    ]
                    if _satir_ders_puani_say(satirlar) >= 2 or len(satirlar) >= 3:
                        return satirlar, pdf_metin, "PDF Metin"
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass

            tum_satirlar, ocr_metin = _pdf_gorselden_ocr_cikar(girdi_yolu, tmpdir)
            return tum_satirlar, ocr_metin, "OCR (Taranmış PDF)"

        satirlar, metin = _gorselden_ocr_cikar(girdi_yolu)
        return satirlar, metin, "OCR (Görsel)"


def _sayi_ayristir(token: str) -> tuple[float | None, bool]:
    """Bir sayı belirtecini (float, yuzde_mi) olarak ayrıştırır."""
    t = token.strip()
    if not t:
        return None, False
    yuzde_mi = "%" in t
    t = t.replace("%", "").strip()
    if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?", t):
        return None, False
    try:
        val = float(t.replace(",", "."))
        return val, yuzde_mi
    except ValueError:
        return None, False


def _tam_sayi_mi(val: float) -> bool:
    return abs(val - round(val)) < 1e-6


def _sutun_basliklarini_coz(satir: dict[str, Any]) -> dict[str, float | int] | None:
    """Tablo başlık satırından Soru/Doğru/Yanlış/Boş/Net sütun x-koordinatlarını çıkarır."""
    norm_txt = _ocr_turkce_normalize(satir["text"])
    if not any(k in norm_txt for k in ("dogru", "yanlis", "net", "bos")):
        return None
    if len(norm_txt) > 120:
        return None

    harita: dict[str, float | int] = {}
    words = satir.get("words") or []
    if words:
        for w in words:
            wt = _ocr_turkce_normalize(w["text"]).strip(" .:|")
            cx = (w["left"] + w["right"]) / 2.0
            if wt in ("soru", "ss", "s.s", "soru sayisi"):
                harita.setdefault("soru", cx)
            elif wt in ("dogru", "d", "dog"):
                harita.setdefault("dogru", cx)
            elif wt in ("yanlis", "y", "yan"):
                harita.setdefault("yanlis", cx)
            elif wt in ("bos", "b"):
                harita.setdefault("bos", cx)
            elif wt in ("net", "n"):
                harita.setdefault("net", cx)
        if len(harita) >= 2 and ("dogru" in harita or "net" in harita):
            return harita
    return None


def _metin_baslik_konumlari_coz(raw_line: str) -> dict[str, float] | None:
    """
    pdftotext -layout başlık satırındaki Soru/Doğru/Yanlış/Boş/Net sütunlarının
    karakter merkezi konumlarını döndürür.
    """
    if not raw_line:
        return None
    norm_raw = _ocr_turkce_normalize(raw_line)
    # Karakter indekslerinin kaymaması için aynı uzunlukta ascii karşılık kullan
    duz_raw = raw_line.translate(_TR_CEVIRI).lower().replace("ı", "i")
    if not any(k in norm_raw for k in ("dogru", "yanlis", "net")):
        return None
    if len(duz_raw) > 220:
        return None

    harita: dict[str, float] = {}
    kaliplar = [
        ("soru", r"(?:(?<=\s)|^)(?:soru(?:\s*sayisi)?|s\.?\s*s\.?)(?=\s|$|\|)"),
        ("dogru", r"(?:(?<=\s)|^)(?:dogru|dog\.?|d\.?)(?=\s|$|\|)"),
        ("yanlis", r"(?:(?<=\s)|^)(?:yanlis|yan\.?|y\.?)(?=\s|$|\|)"),
        ("bos", r"(?:(?<=\s)|^)(?:bos|b\.?)(?=\s|$|\|)"),
        ("net", r"(?:(?<=\s)|^)(?:net|n\.?)(?=\s|$|\|)"),
    ]
    for ad, pat in kaliplar:
        m = re.search(pat, duz_raw)
        if m:
            harita[ad] = (m.start() + m.end()) / 2.0

    if len(harita) >= 3 and "dogru" in harita and ("yanlis" in harita or "net" in harita):
        return harita
    return None


def _konumlardan_dyb_dogrula(
    tokenlar: list[tuple[float, float]],
    col_pos: dict[str, float] | dict[str, float | int],
    tol: float,
    bolen: float,
    varsayilan_soru: int | None = None,
) -> dict[str, float] | None:
    """
    Her sayısal tokenı yalnızca en yakın tek sütuna (1'e 1) atayarak Soru/D/Y/B/Net çözer.
    Doğru hücresi boş (0 bile yazılmamış) olduğunda Yanlış'ın Doğru yerine kaymasını önler.
    """
    if not tokenlar or not col_pos:
        return None

    eslenen: dict[str, float] = {}
    en_yakin_mesafe: dict[str, float] = {}
    for cx, val in tokenlar:
        en_yakin_ad, h_cx = min(col_pos.items(), key=lambda kv: abs(cx - float(kv[1])))
        dist = abs(cx - float(h_cx))
        if dist <= tol:
            if en_yakin_ad not in en_yakin_mesafe or dist < en_yakin_mesafe[en_yakin_ad]:
                eslenen[en_yakin_ad] = val
                en_yakin_mesafe[en_yakin_ad] = dist

    if not eslenen:
        return None

    if "dogru" not in eslenen:
        # Doğru hücresi tamamen boşsa (0 bile yazılmamışsa) yalnızca Yanlış/Boş + Soru/Net doğrulanıyorsa d=0 say
        if "dogru" in col_pos and ("yanlis" in eslenen or "bos" in eslenen) and (
            "soru" in eslenen or ("net" in eslenen and eslenen["net"] <= 0.05)
        ):
            eslenen["dogru"] = 0.0
        else:
            return None

    if "soru" in col_pos and "soru" not in eslenen and "bos" not in eslenen:
        return None

    d = eslenen.get("dogru", 0.0)
    y = eslenen.get("yanlis", 0.0)
    b = eslenen.get("bos")
    s = eslenen.get("soru")
    net = eslenen.get("net")
    net_dogrulandi = net is not None and abs((d - y / bolen) - net) <= 0.15
    if s is not None and _tam_sayi_mi(s) and 1 <= s <= 45 and (d + y) <= s:
        ust = max(45.0, float(s)) if net_dogrulandi else float(s)
    elif net_dogrulandi:
        ust = 45.0
    else:
        ust = float(varsayilan_soru) if varsayilan_soru else 45.0

    if not (_tam_sayi_mi(d) and _tam_sayi_mi(y)):
        return None
    if d < 0 or y < 0 or d > ust or y > ust or (d + y) > ust:
        return None

    if b is None:
        if s is not None and _tam_sayi_mi(s) and s >= (d + y) and s <= ust:
            b = s - d - y
        elif varsayilan_soru and (d + y) <= varsayilan_soru:
            b = float(varsayilan_soru) - d - y
        else:
            b = 0.0
    if not _tam_sayi_mi(b) or b < 0 or (d + y + b) > ust:
        return None

    if s is not None and _tam_sayi_mi(s) and s > 0 and abs((d + y + b) - s) > 0.1:
        return None
    if net is not None and abs((d - y / bolen) - net) > 0.15:
        return None

    hesap_net = round(net if net is not None else (d - y / bolen), 2)
    return {
        "soru": s if s else (d + y + b),
        "d": d,
        "y": y,
        "b": b,
        "net": hesap_net,
        "kesin_net": 1.0,
    }


def _sutun_konumlarindan_dyb_coz(
    raw_line: str,
    col_pos: dict[str, float],
    bolen: float,
    varsayilan_soru: int | None = None,
) -> dict[str, float] | None:
    """pdftotext -layout satırındaki değerleri başlık karakter konumlarına göre 1'e 1 eşler."""
    if not raw_line or not col_pos:
        return None
    duz_raw = raw_line.translate(_TR_CEVIRI).lower().replace("ı", "i")
    sol_sinir = min(col_pos.values()) - 9.0

    tokenlar: list[tuple[float, float]] = []
    for m in re.finditer(r"(?<![a-z0-9])[+-]?\d+(?:[.,]\d+)?%?(?![a-z0-9])|(?<=\s)[\-–—](?=\s|$)", duz_raw):
        cx = (m.start() + m.end()) / 2.0
        if cx < sol_sinir:
            continue
        ham = m.group(0).strip()
        if ham in ("-", "–", "—"):
            tokenlar.append((cx, 0.0))
        else:
            val, yz = _sayi_ayristir(ham)
            if val is not None and not yz:
                tokenlar.append((cx, val))

    return _konumlardan_dyb_dogrula(
        tokenlar,
        col_pos=col_pos,
        tol=9.0,
        bolen=bolen,
        varsayilan_soru=varsayilan_soru,
    )


def _tsv_sutunlarindan_dyb_coz(
    satir: dict[str, Any],
    col_pos: dict[str, float | int],
    bolen: float,
    varsayilan_soru: int | None = None,
) -> dict[str, float] | None:
    """Tesseract TSV kelimelerinin x-merkezlerini tablo başlık sütunlarına göre 1'e 1 eşler."""
    words = satir.get("words") or []
    if not words or not col_pos:
        return None

    kolon_sirali = sorted((float(v), k) for k, v in col_pos.items())
    araliklar = [kolon_sirali[i + 1][0] - kolon_sirali[i][0] for i in range(len(kolon_sirali) - 1)]
    tol = max(35.0, (min(araliklar) * 0.52) if araliklar else 60.0)
    sol_sinir = kolon_sirali[0][0] - tol

    tokenlar: list[tuple[float, float]] = []
    wi = 0
    while wi < len(words):
        w = words[wi]
        cx = (w["left"] + w["right"]) / 2.0
        if cx < sol_sinir:
            wi += 1
            continue
        ham = str(w.get("text") or "").strip()
        if ham in ("-", "–", "—") and wi + 1 < len(words):
            wn = words[wi + 1]
            nham = re.sub(r"(?<=\d)[Oo]|[Oo](?=[.,]?\d)", "0", str(wn.get("text") or "").strip())
            if (wn["left"] - w["right"]) <= max(14, int(w.get("height", 16))):
                nval, nyz = _sayi_ayristir(nham)
                if nval is not None and not nyz and ("," in nham or "." in nham):
                    tokenlar.append(((w["left"] + wn["right"]) / 2.0, -abs(nval)))
                    wi += 2
                    continue
        if ham in ("-", "–", "—", "O", "o"):
            tokenlar.append((cx, 0.0))
            wi += 1
            continue
        ham = re.sub(r"(?<=\d)[Oo]|[Oo](?=[.,]?\d)", "0", ham)
        val, yz = _sayi_ayristir(ham)
        if val is not None and not yz:
            tokenlar.append((cx, val))
        wi += 1

    return _konumlardan_dyb_dogrula(
        tokenlar,
        col_pos=col_pos,
        tol=tol,
        bolen=bolen,
        varsayilan_soru=varsayilan_soru,
    )


def _satir_sayisal_adaylari_cikar(kalan_metin: str) -> list[tuple[float, bool]]:
    """
    Ders adından sonraki sayısal tokenları sırayla çıkarır.
    Tablolardaki yalnız '-' / '–' / '—' (0 yerine kullanılan tire) ve 'O' (0) işaretlerini '0' sayar.
    """
    temiz = re.sub(r"(?:^|(?<=\s)|(?<=\|))[Oo](?=$|\s|\|)", "0", kalan_metin)
    temiz = re.sub(r"(?<=\d)[Oo]|[Oo](?=[.,]?\d)", "0", temiz)
    if re.search(r"\d", temiz):
        temiz = re.sub(r"(?:(?<=\s)|(?<=\|))[\-–—](?=$|\s|\|)", "0", temiz)
    adaylar: list[tuple[float, bool]] = []
    for m in re.finditer(r"(?<![a-z0-9])[+-]?\d+(?:[.,]\d+)?%?(?![a-z0-9])|%[+-]?\d+(?:[.,]\d+)?(?![a-z0-9])", temiz):
        ham = m.group(0).strip()
        val, yuzde_mi = _sayi_ayristir(ham)
        if val is not None:
            adaylar.append((val, yuzde_mi))
    return adaylar


def _matematiksel_dyb_coz(
    adaylar: list[tuple[float, bool]],
    bolen: float,
    varsayilan_soru: int | None = None,
    has_soru_col: bool = False,
) -> dict[str, float] | None:
    """
    Sayı listesinden sınav net formülünü (Net = D - Y / bolen ve S = D + Y + B)
    sağlayan en tutarlı (soru, dogru, yanlis, bos, net) eşleşmesini bulur.
    """
    sayilar = [v for v, yuzde in adaylar if not yuzde]
    if len(sayilar) < 2:
        sayilar = [v for v, _ in adaylar]
    if len(sayilar) < 2:
        return None

    n = len(sayilar)
    max_s = 45.0
    ust_sinir = float(varsayilan_soru) if varsayilan_soru else max_s

    # 1) 5'li pencere: Soru, D, Y, B, Net
    for i in range(0, n - 4):
        s, d, y, b, net = sayilar[i : i + 5]
        if (
            0 < s <= max_s
            and 0 <= d <= s
            and 0 <= y <= s
            and 0 <= b <= s
            and all(_tam_sayi_mi(x) for x in (s, d, y, b))
            and abs((d + y + b) - s) <= 0.1
            and abs((d - y / bolen) - net) <= 0.15
        ):
            return {"soru": s, "d": d, "y": y, "b": b, "net": round(net, 2)}

    # 2) 4'lü pencere: D, Y, B, Net (Net matematiksel olarak doğrulandığı için 45 soruya kadar izin ver)
    for i in range(0, n - 3):
        d, y, b, net = sayilar[i : i + 4]
        if (
            0 <= d <= max_s
            and 0 <= y <= max_s
            and 0 <= b <= max_s
            and 0 < (d + y + b) <= max_s
            and all(_tam_sayi_mi(x) for x in (d, y, b))
            and abs((d - y / bolen) - net) <= 0.15
        ):
            return {"soru": d + y + b, "d": d, "y": y, "b": b, "net": round(net, 2)}

    # 3) 4'lü pencere: Soru, D, Y, Net (Boş sütunu yok)
    for i in range(0, n - 3):
        s, d, y, net = sayilar[i : i + 4]
        if (
            0 < s <= max_s
            and 0 <= d <= s
            and 0 <= y <= s
            and (d + y) <= s
            and all(_tam_sayi_mi(x) for x in (s, d, y))
            and abs((d - y / bolen) - net) <= 0.15
        ):
            return {"soru": s, "d": d, "y": y, "b": max(0.0, s - d - y), "net": round(net, 2)}

    # 3B) 4'lü pencere: Soru, D, B, Net (Yanlış sütunu 0/boş/tire olduğu için atlanmış)
    for i in range(0, n - 3):
        s, d, b, net = sayilar[i : i + 4]
        if (
            0 < s <= max_s
            and 0 <= d <= s
            and 0 <= b <= s
            and all(_tam_sayi_mi(x) for x in (s, d, b))
            and abs((d + b) - s) <= 0.1
            and abs(d - net) <= 0.1
        ):
            return {"soru": s, "d": d, "y": 0.0, "b": b, "net": round(net, 2)}

    # 4) 3'lü pencere: D, Y, Net
    for i in range(0, n - 2):
        d, y, net = sayilar[i : i + 3]
        if (
            0 <= d <= max_s
            and 0 <= y <= max_s
            and (d + y) <= max_s
            and all(_tam_sayi_mi(x) for x in (d, y))
            and abs((d - y / bolen) - net) <= 0.15
        ):
            b = max(0.0, varsayilan_soru - d - y) if varsayilan_soru and (d + y) <= varsayilan_soru else 0.0
            return {"soru": varsayilan_soru or (d + y), "d": d, "y": y, "b": b, "net": round(net, 2)}

    # 4B) Doğru hücresi tamamen boş bırakılmış (0 bile yazılmamış) negatif netli durum: (S, Y, B, Net), (S, Y, Net), (Y, B, Net)
    for i in range(0, max(0, n - 3)):
        s, y, b, net = sayilar[i : i + 4]
        if (
            0 < s <= max_s
            and 0 <= y <= s
            and 0 <= b <= s
            and all(_tam_sayi_mi(x) for x in (s, y, b))
            and abs((y + b) - s) <= 0.1
            and net <= 0.05
            and abs((0.0 - y / bolen) - net) <= 0.15
        ):
            return {"soru": s, "d": 0.0, "y": y, "b": b, "net": round(net, 2), "kesin_net": 1.0}

    for i in range(0, n - 2):
        s, y, net = sayilar[i : i + 3]
        if (
            0 < s <= max_s
            and 1 <= y <= s
            and _tam_sayi_mi(s)
            and _tam_sayi_mi(y)
            and net < -0.05
            and abs((0.0 - y / bolen) - net) <= 0.15
        ):
            return {"soru": s, "d": 0.0, "y": y, "b": max(0.0, s - y), "net": round(net, 2), "kesin_net": 1.0}

    for i in range(0, n - 2):
        y, b, net = sayilar[i : i + 3]
        if (
            1 <= y <= max_s
            and 0 <= b <= max_s
            and (y + b) <= max_s
            and all(_tam_sayi_mi(x) for x in (y, b))
            and net < -0.05
            and abs((0.0 - y / bolen) - net) <= 0.15
        ):
            return {"soru": varsayilan_soru or (y + b), "d": 0.0, "y": y, "b": b, "net": round(net, 2), "kesin_net": 1.0}

    # 4C) 5'li veya 4'lü SDS / Kurumsal alternatif net (3Y=1D veya yanlış götürmez D=Net, S=D+Y+B şartıyla)
    for i in range(0, max(0, n - 4)):
        s, d, y, b, net = sayilar[i : i + 5]
        if (
            0 < s <= max_s
            and 0 <= d <= s
            and 0 <= y <= s
            and 0 <= b <= s
            and all(_tam_sayi_mi(x) for x in (s, d, y, b))
            and abs((d + y + b) - s) <= 0.1
            and (abs((d - y / 3.0) - net) <= 0.15 or abs(d - net) <= 0.1)
        ):
            return {"soru": s, "d": d, "y": y, "b": b, "net": round(d - y / bolen, 2), "kesin_net": 1.0}

    for i in range(0, max(0, n - 3)):
        s, d, y, net = sayilar[i : i + 4]
        if (
            0 < s <= max_s
            and 0 <= d <= s
            and 0 <= y <= s
            and (d + y) <= s
            and all(_tam_sayi_mi(x) for x in (s, d, y))
            and (abs((d - y / 3.0) - net) <= 0.15 or abs(d - net) <= 0.1)
        ):
            return {"soru": s, "d": d, "y": y, "b": max(0.0, s - d - y), "net": round(d - y / bolen, 2), "kesin_net": 1.0}

    # 4C) 3'lü kısa satır veya satır başında tam S==D eşleşmesi: Soru, D, Net (Yanlış ve Boş 0/boş/tire)
    for i in range(0, n - 2):
        s, d, net = sayilar[i : i + 3]
        if (
            0 < s <= max_s
            and 0 <= d <= s
            and _tam_sayi_mi(s)
            and _tam_sayi_mi(d)
            and abs(d - net) <= 0.1
            and ((i == 0 and s == d) or (n <= 3 and (s == d or s == varsayilan_soru)))
        ):
            return {"soru": s, "d": d, "y": 0.0, "b": max(0.0, s - d), "net": round(net, 2), "kesin_net": 1.0}

    # 4D) 3'lü kısa satır veya satır başında tam S==B, Net=0 eşleşmesi (Doğru ve Yanlış 0/boş/tire)
    for i in range(0, n - 2):
        s, b, net = sayilar[i : i + 3]
        if (
            0 < s <= max_s
            and 0 <= b <= s
            and _tam_sayi_mi(s)
            and _tam_sayi_mi(b)
            and abs(net) <= 0.05
            and s == b
            and (i == 0 or n <= 3)
        ):
            return {"soru": s, "d": 0.0, "y": 0.0, "b": b, "net": 0.0, "kesin_net": 1.0}

    # 5) Net sütunu yoksa veya OCR neti kaydırdıysa tam sayılı (S, D, Y, B) / (D, Y, B) / (D, Y)
    for i in range(0, max(0, n - 3)):
        s, d, y, b = sayilar[i : i + 4]
        if (
            all(_tam_sayi_mi(x) for x in (s, d, y, b))
            and 0 < s <= max_s
            and 0 <= d <= s
            and 0 <= y <= s
            and 0 <= b <= s
            and abs((d + y + b) - s) <= 0.1
        ):
            return {"soru": s, "d": d, "y": y, "b": b, "net": round(d - y / bolen, 2), "kesin_net": 0.0}

    if n >= 3 and all(_tam_sayi_mi(x) for x in sayilar[:3]):
        first, second, third = sayilar[:3]
        ilk_soru_sayisi_mi = bool(
            (varsayilan_soru and first == varsayilan_soru and (second > 0 or third > 0))
            or (has_soru_col and 5 <= first <= max_s and second + third <= first)
        )
        if ilk_soru_sayisi_mi and 0 <= second <= first and 0 <= third <= first and (second + third) <= first:
            kalan_bos = max(0.0, float(first) - second - third)
            return {"soru": float(first), "d": second, "y": third, "b": kalan_bos, "net": round(second - third / bolen, 2), "kesin_net": 0.0}
        if (
            0 <= first <= ust_sinir
            and 0 <= second <= ust_sinir
            and 0 <= third <= ust_sinir
            and (first + second + third) <= ust_sinir
        ):
            return {"soru": first + second + third, "d": first, "y": second, "b": third, "net": round(first - second / bolen, 2), "kesin_net": 0.0}

    if n >= 2 and all(_tam_sayi_mi(x) for x in sayilar[:2]):
        d, y = sayilar[:2]
        ilk_soru_sayisi_mi = bool(varsayilan_soru and d == varsayilan_soru and y > 0)
        if not ilk_soru_sayisi_mi and 0 <= d <= ust_sinir and 0 <= y <= ust_sinir and (d + y) <= ust_sinir:
            b = max(0.0, varsayilan_soru - d - y) if varsayilan_soru and (d + y) <= varsayilan_soru else 0.0
            return {"soru": varsayilan_soru or (d + y), "d": d, "y": y, "b": b, "net": round(d - y / bolen, 2), "kesin_net": 0.0}

    return None


def _satirda_tum_dersleri_eslestir(satir_metin: str) -> list[tuple[str | None, str, str]]:
    """
    Bir satırdaki tüm ders etiketlerini (yan yana iki tablo sütunu dahil) bulur;
    her biri için (oturum_ipucu, ders_kodu, kendi_sayisal_kalan_metni) döndürür.
    """
    norm_s = _ocr_turkce_normalize(satir_metin)
    if re.match(r"^(?:genel\s+|tyt\s+|ayt\s+|lgs\s+|sds\s+|sinav\s+|bolum\s+|sayisal\s+|sozel\s+)?(?:toplam|genel\s+sonuc|genel\s+basari|sinav\s+ozeti)\b", norm_s):
        return []
    if any(t in norm_s for t in ("sayisal bolum", "sozel bolum")):
        return []

    bulunan_araliklar: list[tuple[int, int, str | None, str]] = []
    for kalip, (ot_ipucu, ders_kod) in _KARNE_DERS_KALIPLARI:
        for m in re.finditer(rf"(?<![a-z0-9]){re.escape(kalip)}(?![a-z0-9])", norm_s):
            st, en = m.start(), m.end()
            cakisti = any(not (en <= bst or st >= ben) for bst, ben, _, _ in bulunan_araliklar)
            if not cakisti:
                bulunan_araliklar.append((st, en, ot_ipucu, ders_kod))

    if not bulunan_araliklar:
        return []

    bulunan_araliklar.sort(key=lambda x: x[0])
    # Satır başındaki veya yan yana ikinci tablo sütunundaki ders etiketlerini al
    sonuclar: list[tuple[str | None, str, str]] = []
    for idx, (st, en, ot_ipucu, ders_kod) in enumerate(bulunan_araliklar):
        if idx == 0 and st > 65:
            continue
        bitis = bulunan_araliklar[idx + 1][0] if idx + 1 < len(bulunan_araliklar) else len(norm_s)
        kalan = norm_s[en:bitis].strip(" |:-\t")
        kalan = re.sub(
            r"^\s*(?:\(?\s*(?:9|10|11|12)\s*\.?\s*(?:sinif|snf)\s*\)?|\(\s*(?:9|10|11|12|tyt|ayt|sds|lgs|ea|say|soz|ydt|ortak|alan)\s*\)|[-–—]\s*[12](?=\s|$)|\(\s*\d{1,2}\s*soru\s*\))\s*",
            "",
            kalan,
        ).strip(" |:-\t")
        # Satır sonunda 'puan' / 'dilim' etiketi başlıyorsa öncesinde kes (başta 'toplam soru' varsa kesme)
        m_kes = re.search(r"\b(?:lgs|tyt|ayt|yks|sds|say|ea|soz|genel|sinav)?\s*(?:puan[i]?|dilim)\b", kalan)
        if m_kes:
            kalan = kalan[: m_kes.start()].strip()
        sonuclar.append((ot_ipucu, ders_kod, kalan))
    return sonuclar


def _satir_ders_eslestir(satir_metin: str) -> tuple[str | None, str, str] | None:
    """Satırdaki ilk ders eşleşmesini döndürür (geriye dönük yardımcı)."""
    liste = _satirda_tum_dersleri_eslestir(satir_metin)
    return liste[0] if liste else None


def _toplam_satiri_net_cikar(satirlar: list[dict[str, Any]], bolen: float) -> float | None:
    """Karnedeki 'GENEL TOPLAM' / 'TOPLAM' satırından toplam net değerini çıkarır."""
    en_iyi: tuple[int, float, float] | None = None  # (genel_oncelik, soru_sayisi, net)
    tyt_top: float | None = None
    ayt_top: float | None = None

    for s in satirlar:
        norm_s = _ocr_turkce_normalize(s["text"])
        if not any(t in norm_s for t in ("toplam", "genel toplam", "genel sonuc", "lgs toplam", "tyt toplam", "ayt toplam")):
            continue
        adaylar = _satir_sayisal_adaylari_cikar(norm_s)
        sayilar = [v for v, yz in adaylar if not yz]
        n = len(sayilar)
        bulunan_s = None
        bulunan_net = None

        for i in range(0, max(0, n - 4)):
            s_v, d_v, y_v, b_v, net_v = sayilar[i : i + 5]
            if (
                20 <= s_v <= 300
                and all(_tam_sayi_mi(x) for x in (s_v, d_v, y_v, b_v))
                and abs((d_v + y_v + b_v) - s_v) <= 0.1
                and abs((d_v - y_v / bolen) - net_v) <= 0.25
            ):
                bulunan_s, bulunan_net = float(s_v), round(net_v, 2)
                break

        if bulunan_net is None:
            for i in range(0, max(0, n - 3)):
                s_v, d_v, y_v, net_v = sayilar[i : i + 4]
                if (
                    20 <= s_v <= 300
                    and (d_v + y_v) <= s_v
                    and all(_tam_sayi_mi(x) for x in (s_v, d_v, y_v))
                    and abs((d_v - y_v / bolen) - net_v) <= 0.25
                ):
                    bulunan_s, bulunan_net = float(s_v), round(net_v, 2)
                    break

        if bulunan_net is not None and bulunan_s is not None:
            if "tyt toplam" in norm_s:
                tyt_top = bulunan_net
            elif "ayt toplam" in norm_s:
                ayt_top = bulunan_net
            genel_mi = 1 if any(k in norm_s for k in ("genel toplam", "genel sonuc", "sds toplam", "lgs toplam")) else 0
            aday = (genel_mi, bulunan_s, bulunan_net)
            if en_iyi is None or aday > en_iyi:
                en_iyi = aday

    if en_iyi and en_iyi[0] == 1:
        return en_iyi[2]
    if tyt_top is not None and ayt_top is not None:
        return round(tyt_top + ayt_top, 2)
    return en_iyi[2] if en_iyi else None


def _sinav_turu_algila(
    tum_metin: str,
    eslesen_dersler: list[tuple[str | None, str, dict[str, float]]],
    tercih_edilen_tur: str | None = None,
    ogrenci_kademe_ipucu: str | None = None,
) -> str:
    tercih = (tercih_edilen_tur or "").strip().upper()
    if tercih in ("LGS", "TYT", "AYT", "YKS", "SDS"):
        return tercih

    kademe = (ogrenci_kademe_ipucu or "").strip().upper()
    norm_t = _ocr_turkce_normalize(tum_metin)
    has_lgs_kelime = _lgs_metin_ipucu_var_mi(norm_t)
    has_ara_kelime = _ara_sinif_metin_ipucu_var_mi(norm_t)
    has_sts_kelime = bool(re.search(r"\bsts\b|\bsts[-–\s]*\d+\b|seviye tespit|surec takip", norm_t))
    has_tyt_kelime = "tyt" in norm_t or "temel matematik" in norm_t
    has_ayt_kelime = bool(re.search(r"\bayt\b|alan yeterlilik|edebiyat[-\s]*sosyal", norm_t))

    ders_kodlari = {kod for _, kod, _ in eslesen_dersler}
    oturumlar = {ot for ot, _, _ in eslesen_dersler if ot}

    # Çift oturumlu (hem TYT hem AYT bölümleri içeren) sınav kontrolü (ör. Özdebir 11. Sınıf GİS 120 soru)
    tyt_ve_ayt_cift = (
        ("TYT" in oturumlar and "AYT" in oturumlar)
        or ("Türkçe" in ders_kodlari and "Türk Dili ve Edebiyatı" in ders_kodlari)
        or ("Türkçe" in ders_kodlari and bool(oturumlar & {"AYT"}))
    )

    # Lise ara sınıf / Maarif Modeli karışık tek tablo (Edebiyat veya Yabancı Dil ile Fen/TYT dersleri birlikte)
    lise_karma_sds = (
        (
            "Türk Dili ve Edebiyatı" in ders_kodlari
            and (bool(ders_kodlari & {"Fizik", "Kimya", "Biyoloji", "Yabancı Dil"}) or has_ara_kelime or kademe == "ARA")
        )
        or (
            "Yabancı Dil" in ders_kodlari
            and bool(ders_kodlari & {"Matematik", "Fizik", "Kimya", "Biyoloji", "Fen Bilimleri", "_TYT_FEN_"})
            and (has_ara_kelime or kademe == "ARA" or "maarif" in norm_t)
        )
    ) and not tyt_ve_ayt_cift

    if has_lgs_kelime and not (has_tyt_kelime or has_ayt_kelime or has_ara_kelime) and kademe not in ("YKS", "ARA"):
        return "LGS"
    if tyt_ve_ayt_cift:
        return "YKS"
    if has_sts_kelime and (
        has_ara_kelime
        or kademe == "ARA"
        or (not has_lgs_kelime and not has_tyt_kelime and not has_ayt_kelime)
    ):
        return "SDS"
    if (
        has_tyt_kelime
        and not has_ayt_kelime
        and "Türk Dili ve Edebiyatı" not in ders_kodlari
        and "Yabancı Dil" not in ders_kodlari
        and not re.search(r"\b(?:sds|kds)\b", norm_t)
        and "sinif degerlendirme" not in norm_t
    ):
        return "TYT"
    if lise_karma_sds:
        return "SDS"
    if has_tyt_kelime and has_ayt_kelime and not has_ara_kelime:
        return "YKS"
    if has_ara_kelime and not has_ayt_kelime:
        return "SDS"
    if has_ayt_kelime or "AYT" in oturumlar or ("Türk Dili ve Edebiyatı" in ders_kodlari and kademe not in ("ARA",)):
        if kademe == "ARA" and not has_ayt_kelime and not has_tyt_kelime:
            return "SDS"
        return "AYT"
    if has_tyt_kelime or "TYT" in oturumlar:
        return "TYT"

    for _, kod, dyb in eslesen_dersler:
        if kod == "Fen Bilimleri" and dyb.get("soru", 0) >= 18 and kademe not in ("YKS", "ARA"):
            return "LGS"
        if kod == "Matematik" and dyb.get("soru", 0) >= 35:
            return "TYT"

    if kademe == "ARA":
        return "SDS"
    if kademe == "YKS":
        return "TYT"
    return "LGS"


def _puan_ve_dilim_cikar(tum_metin: str) -> tuple[float | None, float | None]:
    puan = None
    dilim = None

    for satir in tum_metin.splitlines():
        norm_l = _ocr_turkce_normalize(satir)

        if puan is None:
            m_puan = re.search(
                r"(?:lgs|tyt|ayt|yks|sds|say|ea|soz|sayisal|esit\s*agirlik|sozel|ydt|mf|tm|ts|yerlestirme|ham|genel|sinav|toplam)?\s*puan[i]?\s*[:=\-]?\s*(\d{2,3}[.,]\d{1,3})",
                norm_l,
            )
            if m_puan:
                val, _ = _sayi_ayristir(m_puan.group(1))
                if val is not None and 50.0 <= val <= 560.0:
                    puan = round(val, 2)

        if dilim is None:
            m_dilim = re.search(
                r"(?:yuzdelik\s*dilim|genel\s*dilim|yuzdelik|dilim)\s*[:=\-]?\s*(?:%|96\s*)?(\d{1,3}[.,]\d{1,3})",
                norm_l,
            )
            if m_dilim:
                ham_d = m_dilim.group(0)
                val, _ = _sayi_ayristir(m_dilim.group(1))
                if val is not None:
                    # OCR bazen '%' işaretini '96' olarak okur (örn: %3.45 -> 963.45)
                    if val > 100.0 and str(m_dilim.group(1)).startswith("96") and "96 " not in ham_d:
                        duz = str(m_dilim.group(1))[2:]
                        val2, _ = _sayi_ayristir(duz)
                        if val2 is not None:
                            val = val2
                    if 0.01 <= val <= 100.0:
                        dilim = round(val, 2)

    return puan, dilim


def _deneme_adi_ve_yil_cikar(satirlar: list[dict[str, Any]], dosya_adi: str = "") -> tuple[str, int]:
    yil = 2026
    for s in satirlar[:15]:
        m_yil = re.search(r"\b(202[0-9]|2030)\b", s["text"])
        if m_yil:
            yil = int(m_yil.group(1))
            break

    aday_baslik = ""
    for s in satirlar[:12]:
        txt = " ".join(s["text"].strip().split())
        if len(txt) < 4 or len(txt) > 120:
            continue
        norm_t = _ocr_turkce_normalize(txt)
        if any(haric in norm_t for haric in _BASLIK_HARIC_KELIMELER):
            continue
        if any(ipucu in norm_t for ipucu in _DENEME_BASLIK_IPUCLARI):
            aday_baslik = txt
            break

    if not aday_baslik:
        for s in satirlar[:5]:
            txt = " ".join(s["text"].strip().split())
            norm_t = _ocr_turkce_normalize(txt)
            if (
                4 <= len(txt) <= 100
                and sum(c.isalpha() for c in txt) >= 4
                and not any(haric in norm_t for haric in _BASLIK_HARIC_KELIMELER)
                and not re.match(r"^(?:ogrenci|ad\s*soyad|tc|okul|sinif)\b", norm_t)
            ):
                aday_baslik = txt
                break

    if not aday_baslik and dosya_adi:
        kok = os.path.splitext(os.path.basename(dosya_adi))[0]
        aday_baslik = re.sub(r"[_\-]+", " ", kok).strip()

    return (aday_baslik or "Yüklenen Karne Denemesi")[:140], yil


def _konu_analizi_cikar(
    satirlar: list[dict[str, Any]],
    sinav_turu: str,
) -> list[dict[str, Any]]:
    """Karnede 'Konu Analizi / Kazanım Analizi' bölümü varsa yanlış/boş yapılan konuları çıkarır."""
    konu_bolumunde = False
    bulunanlar: list[dict[str, Any]] = []
    gorulen_anahtar: set[tuple[str, str, str]] = set()
    aktif_ders: str | None = None
    aktif_oturum: str | None = None

    for s in satirlar:
        txt = s["text"].strip()
        norm_t = _ocr_turkce_normalize(txt)
        if not txt:
            continue

        if any(b in norm_t for b in ("konu analizi", "kazanim analizi", "eksik konular", "yanlis konular")):
            konu_bolumunde = True
            continue

        if not konu_bolumunde and "|" not in txt and ":" not in txt:
            continue

        # Konu bölümünde yalnızca ders adı içeren başlık satırını yakala
        if konu_bolumunde:
            es = _satir_ders_eslestir(txt)
            if es and not re.search(r"\d", es[2]) and len(es[2]) < 15:
                ot_c, d_c, _ = ders_ve_oturum_coz(es[1], es[0], sinav_turu)
                aktif_oturum, aktif_ders = ot_c, d_c
                continue

        # "Matematik | Üslü İfadeler | 2 | 1 | 0" veya "Türkçe - Sözcükte Anlam (2Y, 1B)"
        m_par = re.match(
            r"^(.{2,45}?)\s*[-:|]\s*(.{3,90}?)\s*(?:\(|[|:\s]+)\s*(\d+)\s*y(?:anlis)?(?:[,|\s]+(\d+)\s*b(?:os)?)?",
            norm_t,
        )
        if m_par:
            ham_ders, konu_ham = m_par.group(1).strip(), m_par.group(2).strip()
            y_val = int(m_par.group(3))
            b_val = int(m_par.group(4) or 0)
            if y_val > 0 or b_val > 0:
                ot_c, d_c, _ = ders_ve_oturum_coz(ham_ders, aktif_oturum, sinav_turu)
                konu_temiz = _katalog_konusu_eslestir(ot_c, d_c, konu_ham)
                anahtar = (ot_c, d_c, konu_temiz.lower())
                if anahtar not in gorulen_anahtar:
                    gorulen_anahtar.add(anahtar)
                    bulunanlar.append(
                        {
                            "oturum": ot_c,
                            "ders_adi": d_c,
                            "konu_adi": konu_temiz,
                            "dogru": 0,
                            "yanlis": y_val,
                            "bos": b_val,
                            "soru_notu": "Karneden okundu",
                            "eksik_durumu": "EKSIK",
                        }
                    )
                continue

        if konu_bolumunde and aktif_ders:
            # Sadece katalog konusu geçen ve sonunda sayı olan satır
            konu_eslesen = _katalog_konusu_bul_satirda(aktif_oturum or sinav_turu, aktif_ders, norm_t)
            if konu_eslesen:
                sayilar = [int(x) for x in re.findall(r"\b(\d{1,2})\b", norm_t)]
                y_val = sayilar[1] if len(sayilar) >= 3 else (sayilar[0] if sayilar else 1)
                b_val = sayilar[2] if len(sayilar) >= 3 else 0
                if y_val > 0 or b_val > 0:
                    anahtar = (aktif_oturum or sinav_turu, aktif_ders, konu_eslesen.lower())
                    if anahtar not in gorulen_anahtar:
                        gorulen_anahtar.add(anahtar)
                        bulunanlar.append(
                            {
                                "oturum": aktif_oturum or sinav_turu,
                                "ders_adi": aktif_ders,
                                "konu_adi": konu_eslesen,
                                "dogru": 0,
                                "yanlis": y_val,
                                "bos": b_val,
                                "soru_notu": "Karneden okundu",
                                "eksik_durumu": "EKSIK",
                            }
                        )

    return bulunanlar


def _katalog_konusu_eslestir(oturum: str, ders_adi: str, konu_ham: str) -> str:
    k_norm = _ocr_turkce_normalize(konu_ham)
    konular = (KONU_KATALOGU.get(oturum) or {}).get(ders_adi) or []
    for k in konular:
        if _ocr_turkce_normalize(k) == k_norm or k_norm in _ocr_turkce_normalize(k):
            return k
    return " ".join(konu_ham.strip().split()).title()[:120]


def _katalog_konusu_bul_satirda(oturum: str, ders_adi: str, norm_satir: str) -> str | None:
    konular = (KONU_KATALOGU.get(oturum) or {}).get(ders_adi) or []
    for k in konular:
        if _ocr_turkce_normalize(k) in norm_satir:
            return k
    return None


def _form_prefix_haritasi() -> dict[tuple[str, str], str]:
    harita: dict[tuple[str, str], str] = {}
    for ot, ad, prefix in LGS_DERSLER:
        harita[(ot, ad)] = prefix
    for ot, ad, prefix in YKS_TYT_FORM_DERSLERI:
        harita[(ot, ad)] = prefix
    for ot, ad, prefix in SDS_FORM_DERSLERI:
        harita[(ot, ad)] = prefix
    for alan_lst in YKS_AYT_FORM_DERSLERI.values():
        for ot, ad, prefix in alan_lst:
            harita[(ot, ad)] = prefix
    return harita


_PREFIX_HARITASI = _form_prefix_haritasi()


def _satirlardan_dersleri_topla(
    satirlar: list[dict[str, Any]],
    bolen_tahmini: float,
    sutun_tarama: bool = True,
    sds_mi: bool = False,
) -> list[tuple[str | None, str, dict[str, float]]]:
    """
    Satır listesinden oturum bağlamını izleyerek ham (oturum_ipucu, ders_kodu, dyb) listesi çıkarır.
    Yan yana iki ders sütununu, başlık karakter konumlarını ve iki satıra bölünmüş dersleri destekler.
    """
    aktif_oturum_baglami: str | None = None
    aktif_metin_sutunlar: dict[str, float] | None = None
    aktif_tsv_sutunlar: dict[str, float | int] | None = None
    eslesen_ham: list[tuple[str | None, str, dict[str, float]]] = []
    n_satir = len(satirlar)

    for idx, s in enumerate(satirlar):
        txt = s["text"]
        raw_txt = s.get("raw_text") or txt
        norm_s = _ocr_turkce_normalize(txt)

        if any(
            b in norm_s
            for b in (
                "konu analizi",
                "kazanim analizi",
                "konu degerlendirme",
                "kazanim degerlendirme",
                "konulara gore",
                "derslere gore analiz",
                "derslere gore kazanim",
                "eksik konular",
                "yanlis konular",
                "soru analizi",
                "soru bazli",
                "cevap anahtari",
                "soru cevap",
            )
        ):
            break

        # Yalnızca gerçek genel özet sonunda dur; 'TYT TOPLAM' gibi ara bölüm toplamlarında durma!
        if len(eslesen_ham) >= 3 and any(t in norm_s for t in ("genel toplam", "genel sonuc", "sinav ozeti")):
            if _satir_sayisal_adaylari_cikar(norm_s):
                break

        eslesmeler = _satirda_tum_dersleri_eslestir(txt)
        if (re.search(r"\btyt\b", norm_s) or (bolen_tahmini != 3.0 and re.search(r"1\.\s*oturum", norm_s))) and not re.search(r"\bayt\b", norm_s):
            if len(norm_s) < 60 or not eslesmeler:
                aktif_oturum_baglami = "TYT"
        elif (re.search(r"\bayt\b", norm_s) or (bolen_tahmini != 3.0 and re.search(r"2\.\s*oturum", norm_s))) and not re.search(r"\btyt\b", norm_s):
            if len(norm_s) < 60 or not eslesmeler:
                aktif_oturum_baglami = "AYT"
        elif re.search(r"\blgs\b", norm_s) and len(norm_s) < 60:
            aktif_oturum_baglami = "LGS"

        if sutun_tarama:
            tsv_baslik = _sutun_basliklarini_coz(s)
            metin_baslik = _metin_baslik_konumlari_coz(raw_txt)
            if metin_baslik:
                aktif_metin_sutunlar = metin_baslik
                if tsv_baslik:
                    aktif_tsv_sutunlar = tsv_baslik
                continue
            if tsv_baslik:
                aktif_tsv_sutunlar = tsv_baslik
                continue

        if not eslesmeler:
            continue

        for m_idx, (ot_ipucu, ders_kod, kalan) in enumerate(eslesmeler):
            ot_aday = ot_ipucu or aktif_oturum_baglami
            satir_bolen = 3.0 if ot_aday == "LGS" else (4.0 if ot_aday in ("TYT", "AYT", "SDS") else bolen_tahmini)
            varsayilan_soru = _varsayilan_soru_bul(ders_kod, satir_bolen, sds_mi=(sds_mi or ot_aday in ("SDS", "AYT")))

            dyb = None
            if len(eslesmeler) == 1 and aktif_metin_sutunlar and s.get("raw_text"):
                dyb = _sutun_konumlarindan_dyb_coz(
                    raw_txt,
                    aktif_metin_sutunlar,
                    bolen=satir_bolen,
                    varsayilan_soru=varsayilan_soru,
                )
            if not dyb and len(eslesmeler) == 1 and aktif_tsv_sutunlar and s.get("words"):
                dyb = _tsv_sutunlarindan_dyb_coz(
                    s,
                    aktif_tsv_sutunlar,
                    bolen=satir_bolen,
                    varsayilan_soru=varsayilan_soru,
                )

            has_soru_col = bool(
                (aktif_metin_sutunlar and "soru" in aktif_metin_sutunlar)
                or (aktif_tsv_sutunlar and "soru" in aktif_tsv_sutunlar)
            )
            if not dyb:
                adaylar = _satir_sayisal_adaylari_cikar(kalan)
                dyb = (
                    _matematiksel_dyb_coz(
                        adaylar,
                        bolen=satir_bolen,
                        varsayilan_soru=varsayilan_soru,
                        has_soru_col=has_soru_col,
                    )
                    if adaylar
                    else None
                )
                if (not dyb or dyb.get("kesin_net", 1.0) < 0.5) and re.search(r"[\-–—]\s+\d+[.,]\d+", kalan):
                    kalan_neg = re.sub(r"(?:(?<=\s)|(?<=\|))[\-–—]\s+(\d+[.,]\d+)", r"-\1", kalan)
                    neg_adaylar = _satir_sayisal_adaylari_cikar(kalan_neg)
                    if neg_adaylar:
                        dyb_neg = _matematiksel_dyb_coz(
                            neg_adaylar,
                            bolen=satir_bolen,
                            varsayilan_soru=varsayilan_soru,
                            has_soru_col=has_soru_col,
                        )
                        if dyb_neg and (not dyb or dyb_neg.get("kesin_net", 1.0) >= 0.5):
                            dyb = dyb_neg
                if not dyb and m_idx == len(eslesmeler) - 1 and idx + 1 < n_satir:
                    sonraki_txt = satirlar[idx + 1]["text"]
                    if not _satirda_tum_dersleri_eslestir(sonraki_txt):
                        sonraki_adaylar = _satir_sayisal_adaylari_cikar(_ocr_turkce_normalize(sonraki_txt))
                        if sonraki_adaylar:
                            birlesik_adaylar = list(adaylar) + sonraki_adaylar if adaylar else sonraki_adaylar
                            dyb = _matematiksel_dyb_coz(
                                birlesik_adaylar,
                                bolen=satir_bolen,
                                varsayilan_soru=varsayilan_soru,
                                has_soru_col=has_soru_col,
                            ) or _matematiksel_dyb_coz(
                                sonraki_adaylar,
                                bolen=satir_bolen,
                                varsayilan_soru=varsayilan_soru,
                                has_soru_col=has_soru_col,
                            )

            if dyb:
                eslesen_ham.append((ot_aday, ders_kod, dyb))

    return eslesen_ham


def _satirlardan_karne_sonucuna_donustur(
    satirlar: list[dict[str, Any]],
    metin: str,
    okuma_yontemi: str,
    dosya_adi: str = "",
    tercih_edilen_tur: str | None = None,
    ayt_alan_ipucu: str = "SAY",
    ogrenci_kademe_ipucu: str | None = None,
) -> tuple[dict[str, Any], float | None]:
    """Satır ve metin listesinden yapılandırılmış karne sonucunu ve karne TOPLAM netini üretir."""
    tercih_u = (tercih_edilen_tur or "").strip().upper()
    if tercih_u == "AUTO":
        tercih_u = ""

    kademe_u = (ogrenci_kademe_ipucu or "").strip().upper()
    norm_metin = _ocr_turkce_normalize(metin)
    lgs_ipucu = _lgs_metin_ipucu_var_mi(norm_metin)
    ara_ipucu = _ara_sinif_metin_ipucu_var_mi(norm_metin)
    yks_ipucu = any(k in norm_metin for k in ("tyt", "ayt", "yks", "edebiyat", "temel matematik"))
    ilk_bolen = (
        3.0
        if (tercih_u == "LGS" or (not tercih_u and lgs_ipucu and not yks_ipucu and not ara_ipucu and kademe_u not in ("ARA", "YKS")))
        else 4.0
    )

    eslesen_ham = _satirlardan_dersleri_topla(satirlar, bolen_tahmini=ilk_bolen, sds_mi=(tercih_u == "SDS" or ara_ipucu or kademe_u == "ARA"))
    sinav_turu = _sinav_turu_algila(
        metin,
        eslesen_ham,
        tercih_edilen_tur=tercih_u,
        ogrenci_kademe_ipucu=kademe_u or None,
    )
    bolen = 3.0 if sinav_turu == "LGS" else 4.0

    if bolen != ilk_bolen or (sinav_turu == "SDS" and not ara_ipucu and kademe_u != "ARA"):
        eslesen_ham = _satirlardan_dersleri_topla(satirlar, bolen_tahmini=bolen, sds_mi=(sinav_turu == "SDS"))

    ders_sonuclari: dict[str, dict[str, Any]] = {}
    tyt_sosyal_toplam: dict[str, float] | None = None
    tyt_fen_toplam: dict[str, float] | None = None
    ayt_ed_sos1_toplam: dict[str, float] | None = None
    ayt_sos1_toplam: dict[str, float] | None = None
    ayt_sos2_toplam: dict[str, float] | None = None
    ayt_fen_toplam: dict[str, float] | None = None
    uyarilar: list[str] = []

    def _ders_ekle(
        prefix: str,
        ot: str,
        ders_adi: str,
        d: float,
        y: float,
        b: float,
        birlestir: bool = False,
        kesin_net: bool = True,
    ):
        if prefix in ders_sonuclari:
            mev = ders_sonuclari[prefix]
            if not birlestir:
                # Daha önce netsiz tahmin alındıysa ve şimdi Net formülü doğrulanan satır geldiyse güncelle
                if kesin_net and not mev.get("_kesin_net", True):
                    ders_sonuclari[prefix] = {
                        "oturum": ot,
                        "ders_adi": ders_adi,
                        "d": round(d, 1),
                        "y": round(y, 1),
                        "b": round(b, 1),
                        "net": round(d - (y / bolen), 2),
                        "_kesin_net": True,
                    }
                return
            mev["d"] = round(mev["d"] + d, 1)
            mev["y"] = round(mev["y"] + y, 1)
            mev["b"] = round(mev["b"] + b, 1)
            mev["net"] = round(mev["d"] - (mev["y"] / bolen), 2)
        else:
            ders_sonuclari[prefix] = {
                "oturum": ot,
                "ders_adi": ders_adi,
                "d": round(d, 1),
                "y": round(y, 1),
                "b": round(b, 1),
                "net": round(d - (y / bolen), 2),
                "_kesin_net": kesin_net,
            }

    for ot_ipucu, ders_kod, dyb in eslesen_ham:
        d, y, b = dyb["d"], dyb["y"], dyb["b"]
        soru_say = dyb.get("soru", d + y + b)
        kesin_mi = bool(dyb.get("kesin_net", 1.0) >= 0.5)

        if ders_kod == "_TYT_SOSYAL_":
            if sinav_turu == "LGS":
                ot, kanonik, prefix = "LGS", "T.C. İnkılap Tarihi", "lgs_inkilap"
                _ders_ekle(prefix, ot, kanonik, d, y, b, kesin_net=kesin_mi)
            else:
                tyt_sosyal_toplam = dyb
            continue
        if ders_kod == "_TYT_FEN_" or (ders_kod == "Fen Bilimleri" and sinav_turu in ("TYT", "YKS", "SDS")):
            tyt_fen_toplam = dyb
            continue
        if ders_kod == "_AYT_FEN_":
            ayt_fen_toplam = dyb
            continue
        if ders_kod == "_AYT_ED_SOS1_":
            ayt_ed_sos1_toplam = dyb
            continue
        if ders_kod == "_AYT_SOS1_":
            ayt_sos1_toplam = dyb
            continue
        if ders_kod == "_AYT_SOS2_":
            ayt_sos2_toplam = dyb
            continue
        if ders_kod == "_SOSYAL_":
            if sinav_turu == "LGS":
                ot, kanonik, prefix = "LGS", "T.C. İnkılap Tarihi", "lgs_inkilap"
                _ders_ekle(prefix, ot, kanonik, d, y, b, kesin_net=kesin_mi)
            elif sinav_turu == "SDS":
                if (d + y + b) >= 12:
                    tyt_sosyal_toplam = dyb
                else:
                    _ders_ekle("sds_tarih", "SDS", "Tarih", d, y, b, kesin_net=kesin_mi)
            else:
                tyt_sosyal_toplam = dyb
            continue
        if ders_kod == "_GEOMETRI_":
            if sinav_turu == "SDS":
                _ders_ekle("sds_mat", "SDS", "Matematik", d, y, b, birlestir=True, kesin_net=kesin_mi)
            elif sinav_turu == "TYT" or ot_ipucu == "TYT":
                _ders_ekle("tyt_mat", "TYT", "Matematik", d, y, b, birlestir=True, kesin_net=kesin_mi)
            else:
                _ders_ekle("ayt_mat", "AYT", "AYT Matematik", d, y, b, birlestir=True, kesin_net=kesin_mi)
            continue

        hedef_ot = ot_ipucu
        if sinav_turu == "YKS" and not hedef_ot:
            _tyt_eski_pref = {
                "Tarih": "tyt_tarih",
                "Coğrafya": "tyt_cografya",
                "Felsefe": "tyt_felsefe",
                "Din Kültürü": "tyt_din",
                "Din Kültürü ve Ahlak Bilgisi": "tyt_din",
                "Fizik": "tyt_fizik",
                "Kimya": "tyt_kimya",
                "Biyoloji": "tyt_biyoloji",
                "Matematik": "tyt_mat",
            }
            if ders_kod in _tyt_eski_pref and _tyt_eski_pref[ders_kod] in ders_sonuclari:
                hedef_ot = "AYT"
            elif ders_kod in ("Fizik", "Kimya", "Biyoloji"):
                hedef_ot = "AYT" if soru_say >= 10 else "TYT"
            elif ders_kod == "Tarih":
                hedef_ot = "AYT" if soru_say >= 8 else "TYT"
            elif ders_kod == "Matematik":
                hedef_ot = "TYT"
            elif ders_kod == "Türkçe":
                hedef_ot = "TYT"
        elif sinav_turu == "AYT" and ders_kod in ("Matematik", "Fizik", "Kimya", "Biyoloji", "Din Kültürü"):
            hedef_ot = "AYT"
        elif sinav_turu == "SDS":
            hedef_ot = "SDS"
            _sds_kanonik_donusum = {
                "Türkçe": "Türk Dili ve Edebiyatı",
                "T.C. İnkılap Tarihi": "Tarih",
                "Din Kültürü ve Ahlak Bilgisi": "Din Kültürü",
                "AYT Matematik": "Matematik",
                "AYT Geometri": "Matematik",
                "AYT Fizik": "Fizik",
                "AYT Kimya": "Kimya",
                "AYT Biyoloji": "Biyoloji",
            }
            ders_kod = _sds_kanonik_donusum.get(ders_kod, ders_kod)
        elif sinav_turu == "TYT" and ders_kod == "Din Kültürü ve Ahlak Bilgisi":
            ders_kod = "Din Kültürü"

        birlestir = False
        if ders_kod in ("Psikoloji", "Sosyoloji", "Mantık"):
            kanonik = "Felsefe"
            ot = "SDS" if sinav_turu == "SDS" else "AYT"
            prefix = "sds_felsefe" if sinav_turu == "SDS" else "ayt_felsefe"
            birlestir = True
        else:
            ot, kanonik, prefix = ders_ve_oturum_coz(ders_kod, hedef_ot, sinav_turu)
            if sinav_turu == "SDS":
                ot = "SDS"
                kanonik = {
                    "AYT Matematik": "Matematik",
                    "AYT Geometri": "Matematik",
                    "AYT Fizik": "Fizik",
                    "AYT Kimya": "Kimya",
                    "AYT Biyoloji": "Biyoloji",
                    "Türkçe": "Türk Dili ve Edebiyatı",
                    "T.C. İnkılap Tarihi": "Tarih",
                    "Din Kültürü ve Ahlak Bilgisi": "Din Kültürü",
                }.get(kanonik, kanonik)
                prefix = _PREFIX_HARITASI.get(("SDS", kanonik))
            elif sinav_turu == "LGS":
                ot = "LGS"
                prefix = _PREFIX_HARITASI.get(("LGS", kanonik))
            else:
                if kanonik == "AYT Geometri":
                    prefix = "ayt_mat"
                    kanonik = "AYT Matematik"
                    birlestir = True
                else:
                    prefix = _PREFIX_HARITASI.get((ot, kanonik)) or prefix

        if prefix:
            _ders_ekle(prefix, ot, kanonik, d, y, b, birlestir=birlestir, kesin_net=kesin_mi)

    if sinav_turu in ("TYT", "YKS", "SDS"):
        hedef_dagitim_ot = "SDS" if sinav_turu == "SDS" else "TYT"
        sosyal_alt = (
            ("sds_tarih", "sds_cografya", "sds_felsefe", "sds_din")
            if sinav_turu == "SDS"
            else ("tyt_tarih", "tyt_cografya", "tyt_felsefe", "tyt_din")
        )
        if tyt_sosyal_toplam and not any(p in ders_sonuclari for p in sosyal_alt):
            sd, sy, sb = tyt_sosyal_toplam["d"], tyt_sosyal_toplam["y"], tyt_sosyal_toplam["b"]
            for pref, ad in zip(sosyal_alt, ("Tarih", "Coğrafya", "Felsefe", "Din Kültürü")):
                _ders_ekle(pref, hedef_dagitim_ot, ad, round(sd / 4.0, 1), round(sy / 4.0, 1), round(sb / 4.0, 1))
            uyarilar.append(f"Karnedeki toplu Sosyal Bilimler neti 4 {hedef_dagitim_ot} alt dersine eşit dağıtıldı; isterseniz düzenleyebilirsiniz.")

        fen_alt = (
            ("sds_fizik", "sds_kimya", "sds_biyoloji")
            if sinav_turu == "SDS"
            else ("tyt_fizik", "tyt_kimya", "tyt_biyoloji")
        )
        if tyt_fen_toplam and not any(p in ders_sonuclari for p in fen_alt):
            fd, fy, fb = tyt_fen_toplam["d"], tyt_fen_toplam["y"], tyt_fen_toplam["b"]
            for w, (pref, ad) in zip((7 / 20.0, 7 / 20.0, 6 / 20.0), zip(fen_alt, ("Fizik", "Kimya", "Biyoloji"))):
                _ders_ekle(pref, hedef_dagitim_ot, ad, round(fd * w, 1), round(fy * w, 1), round(fb * w, 1))
            uyarilar.append(f"Karnedeki toplu Fen Bilimleri neti {hedef_dagitim_ot} Fizik/Kimya/Biyoloji derslerine orantılı dağıtıldı.")

    if sinav_turu in ("AYT", "YKS", "SDS"):
        hedef_ayt_ot = "SDS" if sinav_turu == "SDS" else "AYT"
        ed_sos1_alt = (
            ("sds_edebiyat", "sds_tarih", "sds_cografya")
            if sinav_turu == "SDS"
            else ("ayt_edebiyat", "ayt_tarih", "ayt_cografya")
        )
        ed_sos1_ad = ("Türk Dili ve Edebiyatı", "Tarih", "Coğrafya")
        if ayt_ed_sos1_toplam:
            ed_pref = ed_sos1_alt[0]
            if not any(p in ders_sonuclari for p in ed_sos1_alt):
                d0, y0, b0 = ayt_ed_sos1_toplam["d"], ayt_ed_sos1_toplam["y"], ayt_ed_sos1_toplam["b"]
                for w, (pref, ad) in zip((24 / 40.0, 10 / 40.0, 6 / 40.0), zip(ed_sos1_alt, ed_sos1_ad)):
                    _ders_ekle(pref, hedef_ayt_ot, ad, round(d0 * w, 1), round(y0 * w, 1), round(b0 * w, 1))
                uyarilar.append("Karnedeki toplu Edebiyat-Sosyal-1 neti Edebiyat/Tarih/Coğrafya derslerine orantılı dağıtıldı.")
            elif ed_pref not in ders_sonuclari:
                _ders_ekle(
                    ed_pref,
                    hedef_ayt_ot,
                    "Türk Dili ve Edebiyatı",
                    ayt_ed_sos1_toplam["d"],
                    ayt_ed_sos1_toplam["y"],
                    ayt_ed_sos1_toplam["b"],
                )

        sos1_alt = ("sds_tarih", "sds_cografya") if sinav_turu == "SDS" else ("ayt_tarih", "ayt_cografya")
        if ayt_sos1_toplam and not any(p in ders_sonuclari for p in sos1_alt):
            d0, y0, b0 = ayt_sos1_toplam["d"], ayt_sos1_toplam["y"], ayt_sos1_toplam["b"]
            for w, (pref, ad) in zip((10 / 16.0, 6 / 16.0), zip(sos1_alt, ("Tarih", "Coğrafya"))):
                _ders_ekle(pref, hedef_ayt_ot, ad, round(d0 * w, 1), round(y0 * w, 1), round(b0 * w, 1))

        ayt_fen_alt = (
            ("sds_fizik", "sds_kimya", "sds_biyoloji")
            if sinav_turu == "SDS"
            else ("ayt_fizik", "ayt_kimya", "ayt_biyoloji")
        )
        ayt_fen_ad = ("Fizik", "Kimya", "Biyoloji") if sinav_turu == "SDS" else ("AYT Fizik", "AYT Kimya", "AYT Biyoloji")
        if ayt_fen_toplam and not any(p in ders_sonuclari for p in ayt_fen_alt):
            d0, y0, b0 = ayt_fen_toplam["d"], ayt_fen_toplam["y"], ayt_fen_toplam["b"]
            for w, (pref, ad) in zip((14 / 40.0, 13 / 40.0, 13 / 40.0), zip(ayt_fen_alt, ayt_fen_ad)):
                _ders_ekle(pref, hedef_ayt_ot, ad, round(d0 * w, 1), round(y0 * w, 1), round(b0 * w, 1))

        sos2_alt = (
            ("sds_tarih", "sds_cografya", "sds_felsefe", "sds_din")
            if sinav_turu == "SDS"
            else ("ayt_tarih", "ayt_cografya", "ayt_felsefe", "ayt_din")
        )
        sos2_ad = (
            ("Tarih", "Coğrafya", "Felsefe", "Din Kültürü")
            if sinav_turu == "SDS"
            else ("Tarih", "Coğrafya", "Felsefe", "Din Kültürü ve Ahlak Bilgisi")
        )
        if ayt_sos2_toplam and not any(p in ders_sonuclari for p in sos2_alt):
            d0, y0, b0 = ayt_sos2_toplam["d"], ayt_sos2_toplam["y"], ayt_sos2_toplam["b"]
            for w, (pref, ad) in zip((11 / 40.0, 11 / 40.0, 12 / 40.0, 6 / 40.0), zip(sos2_alt, sos2_ad)):
                _ders_ekle(pref, hedef_ayt_ot, ad, round(d0 * w, 1), round(y0 * w, 1), round(b0 * w, 1))

    ayt_alan = (ayt_alan_ipucu or "SAY").strip().upper()
    if ayt_alan not in ("SAY", "EA", "SÖZ"):
        ayt_alan = "SAY"
    if any(p in ders_sonuclari for p in ("ayt_fizik", "ayt_kimya", "ayt_biyoloji")):
        ayt_alan = "SAY"
    elif "ayt_mat" in ders_sonuclari and "ayt_edebiyat" in ders_sonuclari:
        ayt_alan = "EA"
    elif "ayt_edebiyat" in ders_sonuclari and any(p in ders_sonuclari for p in ("ayt_felsefe", "ayt_din")):
        ayt_alan = "SÖZ"

    ders_kayitlari = [
        (v["oturum"], v["ders_adi"], float(v["d"]), float(v["y"]))
        for v in ders_sonuclari.values()
    ]
    ders_bos_haritasi = {
        f"{v['oturum']}|{v['ders_adi']}": float(v["b"])
        for v in ders_sonuclari.values()
    }
    _, ozet = ders_netlerini_ve_ozeti_hesapla(
        sinav_turu,
        ders_kayitlari,
        ayt_alan=ayt_alan,
        ders_bos_haritasi=ders_bos_haritasi,
    )

    puan_karneden, dilim_karneden = _puan_ve_dilim_cikar(metin)
    puan = puan_karneden
    dilim = dilim_karneden

    if puan is None and ders_kayitlari:
        if sinav_turu == "LGS":
            puan = ozet.get("lgs_puan")
            if puan is None and ozet.get("lgs_net") is not None:
                puan, _ = _lgs_net_ten_puan_ve_dilim(ozet["lgs_net"])
        elif sinav_turu == "TYT":
            puan = ozet.get("tyt_puan") or _tyt_ham_puan_hesapla(ozet.get("tyt_net") or 0.0)
        elif sinav_turu == "SDS":
            puan = ozet.get("sds_puan") or _tyt_ham_puan_hesapla(ozet.get("total_net") or 0.0)

    if dilim is None and puan is not None:
        if sinav_turu == "LGS":
            _, dilim = _lgs_net_ten_puan_ve_dilim(ozet.get("lgs_net"))
        else:
            dilim = _yks_puan_ten_dilim(puan)

    deneme_adi, exam_year = _deneme_adi_ve_yil_cikar(satirlar, dosya_adi=dosya_adi)
    konu_sonuclari = _konu_analizi_cikar(satirlar, sinav_turu=sinav_turu)
    toplam_satir_net = _toplam_satiri_net_cikar(satirlar, bolen=bolen)

    toplam_d = round(sum(v["d"] for v in ders_sonuclari.values()), 1)
    toplam_y = round(sum(v["y"] for v in ders_sonuclari.values()), 1)
    toplam_b = round(sum(v["b"] for v in ders_sonuclari.values()), 1)
    toplam_soru = int(round(toplam_d + toplam_y + toplam_b))
    total_net = ozet.get("total_net", 0.0)

    if konu_sonuclari:
        eksikler = [f"{k['ders_adi']} ({k['konu_adi']})" for k in konu_sonuclari[:10]]
        zayif_metin = ", ".join(eksikler)[:280]
    else:
        zayif_metin = ", ".join(ozet.get("zayif_dersler") or [])[:280]

    if not ders_sonuclari:
        uyarilar.append(
            "Karneden ders satırları otomatik ayrıştırılamadı. "
            "Aşağıdaki ham OCR metnini kontrol edip sayıları elle girebilirsiniz."
        )
    elif toplam_satir_net is not None and abs(float(total_net) - toplam_satir_net) > 0.6:
        uyarilar.append(
            f"Karnedeki TOPLAM net ({toplam_satir_net}) ile okunan ders netleri toplamı ({total_net}) "
            f"arasında fark var; kaydetmeden önce ders D/Y/B değerlerini kontrol edin."
        )

    for v in ders_sonuclari.values():
        v.pop("_kesin_net", None)

    return {
        "deneme_adi": deneme_adi,
        "sinav_turu": sinav_turu,
        "ayt_alan": ayt_alan,
        "exam_year": exam_year,
        "puan": puan,
        "_puan_karneden": puan_karneden,
        "yuzdelik_dilim": dilim,
        "ders_prefix_dy": ders_sonuclari,
        "konu_sonuclari": konu_sonuclari,
        "zayif_dersler_metin": zayif_metin,
        "toplam_soru": toplam_soru,
        "toplam_dogru": toplam_d,
        "toplam_yanlis": toplam_y,
        "toplam_bos": toplam_b,
        "tyt_net": ozet.get("tyt_net"),
        "ayt_net": ozet.get("ayt_net"),
        "lgs_net": ozet.get("lgs_net"),
        "total_net": total_net,
        "okuma_yontemi": okuma_yontemi,
        "uyarilar": uyarilar,
        "ham_metin_onizleme": metin[:1800],
        "karne_dosya_adi": (os.path.basename(dosya_adi) if dosya_adi else "karne")[:255],
    }, toplam_satir_net


def _karne_kalite_puani(
    sonuc: dict[str, Any],
    referans_toplam_net: float | None,
    referans_puan: float | None = None,
) -> tuple[int, int, int, float]:
    """PDF çift geçiş karşılaştırmasında hangi sonucun daha tutarlı olduğunu puanlar."""
    dersler = sonuc.get("ders_prefix_dy") or {}
    gecerli_say = len(dersler)
    if sonuc.get("sinav_turu") == "LGS":
        for v in dersler.values():
            std = _LGS_SORU_SAYILARI.get(v["ders_adi"], 20)
            if (v["d"] + v["y"] + v["b"]) > std + 0.5:
                gecerli_say -= 1

    net_uyumlu = 0
    net_fark = 0.0
    if referans_toplam_net is not None and dersler:
        net_fark = abs(float(sonuc.get("total_net") or 0.0) - referans_toplam_net)
        if net_fark <= 0.6:
            net_uyumlu = 1

    puan_uyumlu = 1
    puan_ref = referans_puan if referans_puan is not None else sonuc.get("_puan_karneden")
    if sonuc.get("sinav_turu") == "LGS" and puan_ref is not None and dersler:
        tahmin_puan, _ = _lgs_net_ten_puan_ve_dilim(float(sonuc.get("total_net") or 0.0))
        if tahmin_puan is not None and abs(float(puan_ref) - tahmin_puan) > 45.0:
            puan_uyumlu = 0

    return (net_uyumlu, puan_uyumlu, gecerli_say, -net_fark)


def karne_cozumle(
    dosya_bytes: bytes | None = None,
    dosya_adi: str = "",
    ham_metin: str | None = None,
    tercih_edilen_tur: str | None = None,
    ayt_alan_ipucu: str = "SAY",
    ogrenci_kademe_ipucu: str | None = None,
) -> dict[str, Any]:
    """
    Karne görseli (PNG, JPG, JPEG, WEBP), PDF veya metin girdisinden ders bazlı
    Doğru/Yanlış/Boş/Net, sınav türü, puan, yüzdelik dilim ve varsa eksik konuları çıkarır.
    """
    if dosya_bytes:
        satirlar, metin, okuma_yontemi = karne_dosyasindan_metin_ve_satirlar_cikar(
            dosya_bytes, dosya_adi
        )
    elif ham_metin and ham_metin.strip():
        metin = ham_metin.strip("\r\n")
        satirlar = [{"text": ln.strip(), "raw_text": ln, "words": []} for ln in metin.splitlines() if ln.strip()]
        okuma_yontemi = "Metin"
    else:
        raise ValueError("Lütfen bir karne dosyası (PDF, JPG, PNG, JPEG) yükleyin veya karne metnini yapıştırın.")

    if not satirlar or not metin.strip():
        raise ValueError("Karne dosyasından okunabilir metin çıkarılamadı. Daha net bir görsel veya PDF deneyin.")

    sonuc, toplam_satir_net = _satirlardan_karne_sonucuna_donustur(
        satirlar=satirlar,
        metin=metin,
        okuma_yontemi=okuma_yontemi,
        dosya_adi=dosya_adi,
        tercih_edilen_tur=tercih_edilen_tur,
        ayt_alan_ipucu=ayt_alan_ipucu,
        ogrenci_kademe_ipucu=ogrenci_kademe_ipucu,
    )

    # Dijital PDF'te eksik ders veya TOPLAM net uyuşmazlığı varsa ilk 2 sayfanın görsel OCR'ı ile kontrol et
    if dosya_bytes and okuma_yontemi == "PDF Metin":
        eksik_lgs = sonuc.get("sinav_turu") == "LGS" and len(sonuc.get("ders_prefix_dy") or {}) < 6
        eksik_genel = len(sonuc.get("ders_prefix_dy") or {}) < 3
        net_uyumsuz = (
            toplam_satir_net is not None
            and abs(float(sonuc.get("total_net") or 0.0) - toplam_satir_net) > 0.6
        )
        if eksik_lgs or eksik_genel or net_uyumsuz:
            try:
                with tempfile.TemporaryDirectory() as tmpdir:
                    pdf_yolu = os.path.join(tmpdir, "karne.pdf")
                    with open(pdf_yolu, "wb") as f:
                        f.write(dosya_bytes)
                    ocr_satirlar, ocr_metin = _pdf_gorselden_ocr_cikar(pdf_yolu, tmpdir, maks_sayfa=1, sadece_temel=True)
                if ocr_satirlar and ocr_metin.strip():
                    ocr_sonuc, ocr_top_net = _satirlardan_karne_sonucuna_donustur(
                        satirlar=ocr_satirlar,
                        metin=ocr_metin,
                        okuma_yontemi="PDF Görsel OCR Doğrulama",
                        dosya_adi=dosya_adi,
                        tercih_edilen_tur=tercih_edilen_tur,
                        ayt_alan_ipucu=ayt_alan_ipucu,
                        ogrenci_kademe_ipucu=ogrenci_kademe_ipucu,
                    )
                    ref_net = toplam_satir_net if toplam_satir_net is not None else ocr_top_net
                    ref_puan = sonuc.get("_puan_karneden") or ocr_sonuc.get("_puan_karneden")
                    if _karne_kalite_puani(ocr_sonuc, ref_net, ref_puan) > _karne_kalite_puani(sonuc, ref_net, ref_puan):
                        ocr_sonuc.pop("_puan_karneden", None)
                        return ocr_sonuc
            except Exception:
                pass

    sonuc.pop("_puan_karneden", None)
    return sonuc
