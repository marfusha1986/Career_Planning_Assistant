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
            if puan_val < 45:
                return "temel"
            if puan_val < 75:
                return "gelisen"
            return "zirve"
        except (TypeError, ValueError):
            pass
    return "gelisen"


def _eksik_plani_olustur(ogrenci_turu, zayif_dersler=None, konu_eksikleri=None):
    """
    1. Aşama: Öğrencinin deneme sınavlarındaki konu ve ders eksikliklerinden
    'Konu Tekrarı -> Test Çözümü' odaklı öncelikli plan maddeleri üretir.
    """
    plan = []
    gorulen = set()

    for k in konu_eksikleri or []:
        ders = (k.get("ders_adi") or "").strip()
        konu = (k.get("konu_adi") or "").strip()
        if not ders or not konu:
            continue
        anahtar = (ders.lower(), konu.lower())
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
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

    if not plan and zayif_dersler:
        parcalar = [p.strip() for p in str(zayif_dersler).split(",") if p.strip()]
        for p in parcalar[:4]:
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


def _soru_hedefi_hesapla(tur: str, seviye: str, deneme_gunu: bool, hafta_sonu: bool) -> int:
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

    carpan = {"temel": 0.85, "gelisen": 1.0, "zirve": 1.15}.get(seviye, 1.0)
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
    s_pzt = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=False, hafta_sonu=False)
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
    s_sal = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=False)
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
                _blok("17:00 – 17:20", "Dinlenme Molası", "mola", "Deneme öncesi kısa nefes ve masa hazırlığı."),
                _blok("17:20 – 18:50", f"DENEME 1/4: {etiketler['deneme_ici_1']}", "deneme", f"Süre tutarak {d_sal} soruluk deneme çöz ve optiği değerlendir."),
                _blok("18:50 – 19:45", "Akşam Yemeği & Dinlenme", "mola", "Zihinsel toparlanma."),
                _blok("19:45 – 21:00", f"Deneme Analizi & Eksik Test ({e1_bas})", "eksik", f"Yanlışların konu özetini oku; {k_sal} soruluk pekiştirme testi çöz."),
                _blok("21:00 – 21:35", "Kitap Okuma Saati", "okuma", "35 dakika kesintisiz kitap okuma."),
            ],
        )
    )

    # ---- 3. ÇARŞAMBA (Eksik Kapatma + Okul/Ödev + Sözel/Karma Soru + Okuma) ----
    s_car = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=False, hafta_sonu=False)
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
    s_per = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=False)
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
    s_cum = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=False, hafta_sonu=False)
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
    s_cmt = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=True)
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
                _blok("09:30 – 12:00", f"DENEME 3/4: {etiketler['deneme_sonu_1']}", "deneme", f"Gerçek sınav kurallarıyla {d_cmt} soruyu tek oturuşta çöz."),
                _blok("12:00 – 13:00", "Öğle Yemeği & Dinlenme", "mola", "Uzun sınav molası."),
                _blok("13:00 – 14:30", "Deneme Optik Okuma & Konu Eksik Analizi", "eksik", f"Yanlış/boş çıkan konulardan konu özeti + {k_cmt} soruluk telafi testi çöz."),
                _blok("14:45 – 16:00", "Okul Ders Pekiştirme, Proje & Ödev Zamanı", "okul", "Okul derslerinin haftalık genel tekrarı, yazılı hazırlığı ve ödevler."),
                _blok("20:30 – 21:15", "Kitap Okuma Saati", "okuma", "45 dakika kitap okuma ile günü dinlendirerek tamamla."),
            ],
        )
    )

    # ---- 7. PAZAR (DENEME GÜNÜ 4/4: İkinci Deneme Provası + Yanlış Defteri + Okul Hazırlık + Okuma) ----
    s_paz = _soru_hedefi_hesapla(tur, seviye, deneme_gunu=True, hafta_sonu=True)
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


def kisisel_program_olustur(
    alan,
    ogrenci_turu=None,
    seviye_param=None,
    puan=None,
    zayif_dersler=None,
    konu_eksikleri=None,
):
    tur = (ogrenci_turu or "").strip().upper()
    if tur not in ("LGS", "ARA", "YKS"):
        tur = "YKS"

    grup = _grup_sec(alan or "")
    seviye = seviye_belirle(seviye_param, puan)
    eksik_plani = _eksik_plani_olustur(tur, zayif_dersler=zayif_dersler, konu_eksikleri=konu_eksikleri)
    gunler = _haftalik_gunleri_olustur(tur, grup, seviye, eksik_plani)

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
        "gunler": gunler,
    }


def program_getir(alan, seviye_param=None, puan=None, ogrenci_turu=None):
    veri = kisisel_program_olustur(
        alan=alan,
        ogrenci_turu=ogrenci_turu,
        seviye_param=seviye_param,
        puan=puan,
    )
    return veri["seviye"], veri["program_adi"], veri["gunler"]
