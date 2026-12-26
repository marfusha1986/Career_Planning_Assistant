"""
Sınıf / Sınav Kademesi Bazında (LGS, TYT, AYT) 10'ar Adet Özgün Deneme Sınavı PDF Üreticisi.

Toplam 30 tam kapsamlı deneme sınavı üretir:
- LGS (10 Deneme × 90 soru: Türkçe 20, İnkılap 10, Din 10, Yabancı Dil 10, Matematik 20, Fen 20)
- TYT (10 Deneme × 120 soru: Türkçe 40, Tarih 5, Coğrafya 5, Felsefe 5, Din 5, Matematik 40, Fizik 7, Kimya 7, Biyoloji 6)
- AYT (10 Deneme × 160 soru: Edebiyat 24, Tarih 21, Coğrafya 17, Felsefe 12, Din 6, AYT Matematik 30, AYT Geometri 10, AYT Fizik 14, AYT Kimya 13, AYT Biyoloji 13)

Her ders içindeki sorular kendi konularından kolaydan zora (Kolay -> Orta -> Yeni Nesil -> Zor)
dizilir ve Deneme 1..10 arasında soru tekrarı minimize edilir.
"""

from __future__ import annotations

import json
import os
import time

from internet_soru_havuzu import internet_havuzdan_sorular_getir
from konu_icerik import (
    KONU_PDF_KLASORU,
    _pdf_belgesi_derle,
    _pdf_metin_sar,
    _pdf_metin_temizle,
    konu_calisma_paketi_uret,
)
from konu_katalogu import KONU_KATALOGU
from soru_motoru import soru_imzasi_uret

DENEME_ARSIV_KLASORU = os.path.join(KONU_PDF_KLASORU, "deneme_arsivi")
DENEME_KATALOG_DOSYA = os.path.join(DENEME_ARSIV_KLASORU, "katalog.json")

DENEME_DAGILIMI = {
    "LGS": [
        ("Türkçe", 20, "Sözel Bölüm"),
        ("T.C. İnkılap Tarihi", 10, "Sözel Bölüm"),
        ("Din Kültürü", 10, "Sözel Bölüm"),
        ("Yabancı Dil", 10, "Sözel Bölüm"),
        ("Matematik", 20, "Sayısal Bölüm"),
        ("Fen Bilimleri", 20, "Sayısal Bölüm"),
    ],
    "TYT": [
        ("Türkçe", 40, "Türkçe Testi"),
        ("Tarih", 5, "Sosyal Bilimler Testi"),
        ("Coğrafya", 5, "Sosyal Bilimler Testi"),
        ("Felsefe", 5, "Sosyal Bilimler Testi"),
        ("Din Kültürü", 5, "Sosyal Bilimler Testi"),
        ("Matematik", 40, "Temel Matematik Testi"),
        ("Fizik", 7, "Fen Bilimleri Testi"),
        ("Kimya", 7, "Fen Bilimleri Testi"),
        ("Biyoloji", 6, "Fen Bilimleri Testi"),
    ],
    "AYT": [
        ("Türk Dili ve Edebiyatı", 24, "Türk Dili ve Edebiyatı - Sosyal 1"),
        ("Tarih", 10, "Türk Dili ve Edebiyatı - Sosyal 1"),
        ("Coğrafya", 6, "Türk Dili ve Edebiyatı - Sosyal 1"),
        ("Tarih", 11, "Sosyal Bilimler 2"),
        ("Coğrafya", 11, "Sosyal Bilimler 2"),
        ("Felsefe", 12, "Sosyal Bilimler 2"),
        ("Din Kültürü ve Ahlak Bilgisi", 6, "Sosyal Bilimler 2"),
        ("AYT Matematik", 30, "Matematik Testi"),
        ("AYT Geometri", 10, "Matematik Testi"),
        ("AYT Fizik", 14, "Fen Bilimleri Testi"),
        ("AYT Kimya", 13, "Fen Bilimleri Testi"),
        ("AYT Biyoloji", 13, "Fen Bilimleri Testi"),
    ],
    "SDS": [
        ("Türk Dili ve Edebiyatı", 20, "Türk Dili ve Edebiyatı Testi"),
        ("Tarih", 10, "Sosyal Bilimler Testi"),
        ("Coğrafya", 10, "Sosyal Bilimler Testi"),
        ("Felsefe", 5, "Sosyal Bilimler Testi"),
        ("Din Kültürü", 5, "Sosyal Bilimler Testi"),
        ("Matematik", 20, "Matematik Testi"),
        ("Fizik", 10, "Fen Bilimleri Testi"),
        ("Kimya", 10, "Fen Bilimleri Testi"),
        ("Biyoloji", 10, "Fen Bilimleri Testi"),
    ],
}

SINAV_SURE_DK = {
    "LGS": 155,
    "TYT": 165,
    "AYT": 180,
    "SDS": 135,
}

SINAV_SURELERI = {
    "LGS": "155 Dakika (Sözel 75 dk + Sayısal 80 dk) • 4 Şıklı",
    "TYT": "165 Dakika • 120 Soru • 5 Şıklı",
    "AYT": "180 Dakika • 160 Soru (Çoklu Alan Testleri) • 5 Şıklı",
    "SDS": "135 Dakika • 100 Soru (Ara Sınıf 9–12) • 5 Şıklı",
}


def deneme_pdf_yolu(sinav_turu: str, deneme_no: int) -> str:
    tur = (sinav_turu or "LGS").strip().upper()
    return os.path.join(DENEME_ARSIV_KLASORU, tur, f"deneme_{int(deneme_no)}.pdf")


def _deneme_sorularini_topla(
    sinav_turu: str,
    deneme_no: int,
    kullanim_gecmisi: set[str],
) -> list[dict]:
    """
    Belirli bir sınav türü ve deneme numarası (1..10) için derslerin konularından
    kolaydan zora sıralı, tekrarsız soruları derler.
    """
    tur = (sinav_turu or "LGS").strip().upper()
    if tur == "ARA":
        tur = "SDS"
    plan = DENEME_DAGILIMI[tur]
    if tur == "SDS":
        katalog_dersler = dict(KONU_KATALOGU.get("TYT", {}))
        if "Türk Dili ve Edebiyatı" in KONU_KATALOGU.get("AYT", {}):
            katalog_dersler["Türk Dili ve Edebiyatı"] = KONU_KATALOGU["AYT"]["Türk Dili ve Edebiyatı"]
    else:
        katalog_dersler = KONU_KATALOGU.get(tur, {})
    tum_sorular: list[dict] = []
    global_no = 1

    for ders_adi, adet, bolum_adi in plan:
        konular = katalog_dersler.get(ders_adi) or [ders_adi]
        konu_sayisi = len(konular)
        ders_sorulari: list[dict] = []
        konu_basi = max(2, (adet // konu_sayisi) + 2)
        paket_tur = (
            "AYT"
            if (tur == "SDS" and ders_adi == "Türk Dili ve Edebiyatı")
            else ("TYT" if tur == "SDS" else tur)
        )

        # Öncelik: Güncel MEB / İnternet soru havuzundaki taze sorular
        for k_idx in range(konu_sayisi):
            konu_adi = konular[(k_idx + (deneme_no - 1)) % konu_sayisi]
            test_no = ((deneme_no + k_idx - 1) % 20) + 1
            for s in internet_havuzdan_sorular_getir(
                sinav_turu=paket_tur,
                ders_adi=ders_adi,
                konu_adi=konu_adi,
                test_no=test_no,
                haric_hashler=kullanim_gecmisi,
                limit=konu_basi,
                havuz_modu="deneme",
            ):
                h = s.get("soru_hash") or soru_imzasi_uret(s["soru"])
                if h in kullanim_gecmisi:
                    continue
                kullanim_gecmisi.add(h)
                kopya = dict(s)
                kopya["ders_adi"] = ders_adi
                kopya["konu_adi"] = konu_adi
                kopya["bolum_adi"] = bolum_adi
                ders_sorulari.append(kopya)
                if len(ders_sorulari) >= adet:
                    break
            if len(ders_sorulari) >= adet:
                break

        for k_idx in range(konu_sayisi):
            if len(ders_sorulari) >= adet:
                break
            konu_adi = konular[(k_idx + (deneme_no - 1)) % konu_sayisi]
            test_no = ((deneme_no + k_idx - 1) % 20) + 1
            paket = konu_calisma_paketi_uret(
                ders_adi=ders_adi,
                konu_adi=konu_adi,
                sinav_turu=paket_tur,
                hedef_soru_sayisi=konu_basi + 4,
                test_no=test_no,
                ogrenci_id=None,
                gecmisi_kaydet=False,
                tekrarsiz=False,
                havuz_modu="deneme",
                ek_haric_hashler=kullanim_gecmisi,
            )
            for s in paket.get("sorular", []):
                h = s.get("soru_hash") or soru_imzasi_uret(s["soru"])
                if h in kullanim_gecmisi:
                    continue
                kullanim_gecmisi.add(h)
                kopya = dict(s)
                kopya["ders_adi"] = ders_adi
                kopya["konu_adi"] = konu_adi
                kopya["bolum_adi"] = bolum_adi
                ders_sorulari.append(kopya)
                if len(ders_sorulari) >= adet:
                    break
            if len(ders_sorulari) >= adet:
                break

        # Eksik kalırsa ek test offsetiyle tamamla
        if len(ders_sorulari) < adet:
            for konu_adi in konular:
                if len(ders_sorulari) >= adet:
                    break
                paket = konu_calisma_paketi_uret(
                    ders_adi=ders_adi,
                    konu_adi=konu_adi,
                    sinav_turu=paket_tur,
                    hedef_soru_sayisi=adet,
                    test_no=1 + ((deneme_no + 2) % 20),
                    ogrenci_id=None,
                    gecmisi_kaydet=False,
                    tekrarsiz=False,
                    havuz_modu="deneme",
                    ek_haric_hashler=kullanim_gecmisi,
                )
                for s in paket.get("sorular", []):
                    kopya = dict(s)
                    kopya["ders_adi"] = ders_adi
                    kopya["konu_adi"] = konu_adi
                    kopya["bolum_adi"] = bolum_adi
                    ders_sorulari.append(kopya)
                    if len(ders_sorulari) >= adet:
                        break

        # Ders içinde kolay(1) -> orta(2) -> yeni nesil(3) -> zor(4) sıralama
        ders_sorulari = ders_sorulari[:adet]
        ders_sorulari.sort(key=lambda x: int(x.get("zorluk") or 2))
        for s in ders_sorulari:
            s["soru_no"] = global_no
            global_no += 1
            tum_sorular.append(s)

    return tum_sorular


def deneme_pdf_bytes_uret(sinav_turu: str, deneme_no: int, sorular: list[dict]) -> bytes:
    """Tam kapsamlı A4 deneme kitapçığı ve cevap anahtarı PDF'i üretir."""
    tur = sinav_turu.upper()
    paletler = {
        "LGS": ((0.192, 0.180, 0.506), (0.851, 0.467, 0.024), (0.933, 0.949, 1.000)),
        "TYT": ((0.118, 0.227, 0.541), (0.020, 0.588, 0.412), (0.937, 0.965, 1.000)),
        "AYT": ((0.298, 0.114, 0.584), (0.051, 0.580, 0.533), (0.961, 0.953, 1.000)),
        "SDS": ((0.067, 0.369, 0.349), (0.086, 0.639, 0.290), (0.941, 0.992, 0.957)),
    }
    (ana_r, ana_g, ana_b), (vrg_r, vrg_g, vrg_b), (ack_r, ack_g, ack_b) = paletler.get(
        tur, paletler["LGS"]
    )
    ust_baslik = _pdf_metin_temizle(f"{tur} OZGUN DENEME SINAVI - {deneme_no} | {len(sorular)} SORU")
    alt_baslik = _pdf_metin_temizle(f"Sure & Kurallar: {SINAV_SURELERI.get(tur, '')} | Kolaydan Zora Sirali")

    sayfalar: list[list[str]] = []
    aktif: list[str] = []
    y = 790.0
    ALT_SINIR = 58.0

    def yeni_sayfa(serit: bool = True):
        nonlocal aktif, y
        if aktif:
            sayfalar.append(aktif)
        aktif = []
        if serit:
            aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg 36 812 523 3 re f")
            aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 8.5 Tf 36 820 Td ({ust_baslik[:80]}) Tj ET")
            aktif.append(f"{vrg_r:.3f} {vrg_g:.3f} {vrg_b:.3f} rg BT /F2 8.5 Tf 460 820 Td (DENEME {deneme_no}) Tj ET")
            y = 794.0
        else:
            y = 806.0

    def kutu(x: float, ust_y: float, w: float, h: float, fill_rgb, border_rgb=None, serit_rgb=None):
        alt_y = ust_y - h
        fr, fg, fb = fill_rgb
        aktif.append(f"{fr:.3f} {fg:.3f} {fb:.3f} rg {x:.1f} {alt_y:.1f} {w:.1f} {h:.1f} re f")
        if border_rgb:
            br, bg, bb = border_rgb
            aktif.append(f"{br:.3f} {bg:.3f} {bb:.3f} RG 0.75 w {x:.1f} {alt_y:.1f} {w:.1f} {h:.1f} re S")
        if serit_rgb:
            sr, sg, sb = serit_rgb
            aktif.append(f"{sr:.3f} {sg:.3f} {sb:.3f} rg {x:.1f} {alt_y:.1f} 4.0 {h:.1f} re f")

    # Kapak bandı
    yeni_sayfa(serit=False)
    kutu(36, 812, 523, 62, (ana_r, ana_g, ana_b))
    aktif.append(f"{vrg_r:.3f} {vrg_g:.3f} {vrg_b:.3f} rg 36 750 523 4 re f")
    aktif.append(f"1 1 1 rg BT /F2 13.5 Tf 50 790 Td ({ust_baslik[:70]}) Tj ET")
    aktif.append(f"0.93 0.95 1.0 rg BT /F1 8.8 Tf 50 768 Td ({alt_baslik[:88]}) Tj ET")
    y = 738.0

    onceki_ders = None
    for idx, s in enumerate(sorular, 1):
        ders_ad = s.get("ders_adi", "")
        if ders_ad != onceki_ders:
            onceki_ders = ders_ad
            if y - 42 < ALT_SINIR:
                yeni_sayfa(serit=True)
            bolum_etiketi = _pdf_metin_temizle(f"{s.get('bolum_adi', '')} — {ders_ad.upper()}")
            kutu(36, y, 523, 22, (ack_r, ack_g, ack_b), None, (vrg_r, vrg_g, vrg_b))
            aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 9.5 Tf 48 {y - 14.5:.1f} Td ({bolum_etiketi[:82]}) Tj ET")
            y -= 28.0

        q_sat = _pdf_metin_sar(s["soru"], genislik=78)
        siklar = list(s["siklar"].items())
        maks_uz = max((len(_pdf_metin_temizle(m)) for _, m in siklar), default=0)
        iki_sutun = maks_uz <= 30

        sik_blok: list[tuple[str, float]] = []
        if iki_sutun:
            for j in range(0, len(siklar), 2):
                h1, m1 = siklar[j]
                sik_blok.append((_pdf_metin_temizle(f"[ ] {h1}) {m1}"), 48.0))
                if j + 1 < len(siklar):
                    h2, m2 = siklar[j + 1]
                    sik_blok.append((_pdf_metin_temizle(f"[ ] {h2}) {m2}"), 302.0))
            sik_satir = (len(siklar) + 1) // 2
        else:
            for h, m in siklar:
                for pi, p_sat in enumerate(_pdf_metin_sar(f"[ ] {h}) {m}", genislik=78)):
                    sik_blok.append((("" if pi == 0 else "      ") + p_sat, 48.0))
            sik_satir = len(sik_blok)

        kart_h = 18 + len(q_sat) * 12.0 + sik_satir * 11.8 + 8
        if y - kart_h < ALT_SINIR:
            yeni_sayfa(serit=True)

        bg = (0.980, 0.985, 0.996) if idx % 2 == 1 else (1.0, 1.0, 1.0)
        serit = (ana_r, ana_g, ana_b) if idx % 2 == 1 else (vrg_r, vrg_g, vrg_b)
        kutu(36, y, 523, kart_h, bg, (0.886, 0.910, 0.941), serit)

        z_kod = int(s.get("zorluk") or 2)
        z_kisa = {1: "KOLAY", 2: "ORTA", 3: "Y.NESIL", 4: "ZOR"}.get(z_kod, "ORTA")
        rozet = _pdf_metin_temizle(f"S{idx} | {z_kisa}")
        kutu(44, y - 5, 62, 13, (ack_r, ack_g, ack_b))
        aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 7.3 Tf 47 {y - 14.5:.1f} Td ({rozet}) Tj ET")

        qy = y - 14.5
        for qi, qline in enumerate(q_sat):
            qx = 112.0 if qi == 0 else 46.0
            aktif.append(f"0.059 0.090 0.165 rg BT /F2 8.7 Tf {qx:.1f} {qy:.1f} Td ({qline}) Tj ET")
            qy -= 12.0

        sy = qy - 2
        if iki_sutun:
            for k_i in range(0, len(sik_blok), 2):
                t1, x1 = sik_blok[k_i]
                aktif.append(f"0.20 0.25 0.33 rg BT /F1 8.4 Tf {x1:.1f} {sy:.1f} Td ({t1}) Tj ET")
                if k_i + 1 < len(sik_blok):
                    t2, x2 = sik_blok[k_i + 1]
                    aktif.append(f"0.20 0.25 0.33 rg BT /F1 8.4 Tf {x2:.1f} {sy:.1f} Td ({t2}) Tj ET")
                sy -= 11.8
        else:
            for txt, xp in sik_blok:
                aktif.append(f"0.20 0.25 0.33 rg BT /F1 8.4 Tf {xp:.1f} {sy:.1f} Td ({txt}) Tj ET")
                sy -= 11.8

        y -= (kart_h + 6)

    # Cevap Anahtarı Sayfası
    yeni_sayfa(serit=True)
    kutu(36, y, 523, 26, (ana_r, ana_g, ana_b))
    aktif.append(f"1 1 1 rg BT /F2 10.5 Tf 48 {y - 17:.1f} Td ({tur} DENEME {deneme_no} - CEVAP ANAHTARI & KONU DAGILIMI) Tj ET")
    y -= 34

    for idx, s in enumerate(sorular, 1):
        satir = _pdf_metin_sar(
            f"S{idx} [{s['dogru']}] ({s.get('ders_adi', '')} - {s.get('konu_adi', '')}): {s.get('aciklama', '')}",
            genislik=88,
        )
        blok_h = len(satir) * 11.2 + 3
        if y - blok_h < ALT_SINIR:
            yeni_sayfa(serit=True)
        for ai, asat in enumerate(satir):
            font = "/F2" if ai == 0 else "/F1"
            aktif.append(f"0.12 0.16 0.23 rg BT {font} 8.0 Tf 40 {y:.1f} Td ({asat}) Tj ET")
            y -= 11.2
        y -= 2

    if aktif:
        sayfalar.append(aktif)

    toplam_s = len(sayfalar)
    for s_no, k in enumerate(sayfalar, 1):
        k.append(f"{vrg_r:.3f} {vrg_g:.3f} {vrg_b:.3f} RG 0.8 w 36 38 m 559 38 l S")
        k.append(
            f"0.39 0.45 0.55 rg BT /F1 7.8 Tf 36 24 Td "
            f"({tur} Deneme Sinavi #{deneme_no} - Ozgun Yeni Nesil Kurgu | Sayfa {s_no} / {toplam_s}) Tj ET"
        )

    return _pdf_belgesi_derle(sayfalar)


def tum_deneme_pdflerini_uret(deneme_sayisi: int = 10) -> list[dict]:
    """LGS, TYT ve AYT için 10'ar adet (toplam 30) deneme PDF'i üretir ve kataloglar."""
    bas = time.time()
    os.makedirs(DENEME_ARSIV_KLASORU, exist_ok=True)
    katalog: list[dict] = []

    for tur in ("LGS", "TYT", "AYT"):
        os.makedirs(os.path.join(DENEME_ARSIV_KLASORU, tur), exist_ok=True)
        tur_gecmisi: set[str] = set()
        for d_no in range(1, deneme_sayisi + 1):
            sorular = _deneme_sorularini_topla(tur, d_no, tur_gecmisi)
            pdf_bytes = deneme_pdf_bytes_uret(tur, d_no, sorular)
            yol = deneme_pdf_yolu(tur, d_no)
            with open(yol, "wb") as f:
                f.write(pdf_bytes)
            katalog.append(
                {
                    "sinav_turu": tur,
                    "deneme_no": d_no,
                    "baslik": f"{tur} Özgün Deneme Sınavı #{d_no}",
                    "soru_sayisi": len(sorular),
                    "sure_dk": SINAV_SURE_DK.get(tur, 155),
                    "sure_bilgi": SINAV_SURELERI.get(tur, ""),
                    "dosya_adi": f"{tur.lower()}_ozgun_deneme_{d_no}.pdf",
                    "goreli_yol": os.path.relpath(yol, os.path.dirname(KONU_PDF_KLASORU)).replace("\\", "/"),
                }
            )

    with open(DENEME_KATALOG_DOSYA, "w", encoding="utf-8") as f:
        json.dump(katalog, f, ensure_ascii=False, indent=2)

    sure = round(time.time() - bas, 2)
    print(f"✅ Toplam {len(katalog)} deneme PDF'i ({deneme_sayisi}×3 kademe) {sure} saniyede oluşturuldu.")
    return katalog


def _sds_katalog_kayitlari_uret(deneme_sayisi: int = 10) -> list[dict]:
    return [
        {
            "sinav_turu": "SDS",
            "deneme_no": d_no,
            "baslik": f"Ara Sınıf (9–12) SDS Özgün Deneme Sınavı #{d_no}",
            "soru_sayisi": 100,
            "sure_dk": SINAV_SURE_DK["SDS"],
            "sure_bilgi": SINAV_SURELERI["SDS"],
            "dosya_adi": f"sds_ozgun_deneme_{d_no}.pdf",
            "goreli_yol": f"pdf/deneme_arsivi/SDS/deneme_{d_no}.pdf",
        }
        for d_no in range(1, deneme_sayisi + 1)
    ]


def deneme_pdf_hazirla_veya_oku(sinav_turu: str, deneme_no: int) -> bytes:
    tur = (sinav_turu or "LGS").strip().upper()
    if tur == "ARA":
        tur = "SDS"
    yol = deneme_pdf_yolu(tur, deneme_no)
    if os.path.exists(yol):
        with open(yol, "rb") as f:
            return f.read()
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    sorular = _deneme_sorularini_topla(tur, deneme_no, set())
    pdf_bytes = deneme_pdf_bytes_uret(tur, deneme_no, sorular)
    with open(yol, "wb") as f:
        f.write(pdf_bytes)
    return pdf_bytes


def hazir_deneme_pdflerini_listele(sinav_turu: str | None = None) -> list[dict]:
    if not os.path.exists(DENEME_KATALOG_DOSYA):
        veriler = []
    else:
        try:
            with open(DENEME_KATALOG_DOSYA, "r", encoding="utf-8") as f:
                veriler = json.load(f)
        except Exception:
            veriler = []
    for v in veriler:
        t_v = str(v.get("sinav_turu") or "LGS").upper()
        v.setdefault("sure_dk", SINAV_SURE_DK.get(t_v, 155))
        if not v.get("sure_bilgi"):
            v["sure_bilgi"] = SINAV_SURELERI.get(t_v, "")
    tur = (sinav_turu or "").strip().upper()
    if tur == "ARA":
        return _sds_katalog_kayitlari_uret() + [v for v in veriler if v.get("sinav_turu") in ("TYT", "AYT")]
    if tur == "SDS":
        return _sds_katalog_kayitlari_uret()
    if tur == "YKS":
        return [v for v in veriler if v.get("sinav_turu") in ("TYT", "AYT")]
    if tur in ("LGS", "TYT", "AYT"):
        return [v for v in veriler if v.get("sinav_turu") == tur]
    return veriler


def tum_kademe_denemelerini_listele(sinav_turu: str | None = None) -> list[dict]:
    """LGS, SDS (Ara Sınıf 9–12), TYT ve AYT kademelerinin tamamını listeler."""
    if sinav_turu:
        return hazir_deneme_pdflerini_listele(sinav_turu=sinav_turu)
    return hazir_deneme_pdflerini_listele(None) + _sds_katalog_kayitlari_uret()


if __name__ == "__main__":
    tum_deneme_pdflerini_uret()
