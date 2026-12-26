"""
Ara Sınıf (9–12. Sınıf) Deneme Analizi -> Hedef Alan, Meslek ve Simülasyon Yönlendirme Motoru.

Öğrencinin deneme sınavlarındaki ders bazlı Doğru/Yanlış/Net performansını analiz ederek:
1. Güçlü ve geliştirilmesi gereken (eksik) dersleri çıkarır.
2. Uygun YKS alanını (SAY / EA / SÖZ) belirler.
3. Güçlü ders kombinasyonlarına göre (ör. Fizik + Biyoloji -> Biyomedikal / Biyonik / Radyoloji /
   Biyoenformatik) SIMULASYON_VERILERI içerisindeki en uygun kariyer alanlarını ve meslekleri
   eşleştirir.
"""

from __future__ import annotations

from database import get_db_connection
from fonk import konu_eksiklerini_getir
from simulasyon_katalogu import SIMULASYON_VERILERI


DERS_SORU_REFERANS = {
    "türkçe": 40,
    "matematik": 40,
    "ayt matematik": 40,
    "tarih": 5,
    "coğrafya": 5,
    "felsefe": 5,
    "din kültürü": 5,
    "din kültürü ve ahlak bilgisi": 5,
    "fizik": 7,
    "ayt fizik": 14,
    "kimya": 7,
    "ayt kimya": 13,
    "biyoloji": 6,
    "ayt biyoloji": 13,
    "türk dili ve edebiyatı": 24,
}

# Ders bazlı kariyer alanı ağırlıkları (SIMULASYON_VERILERI anahtarlarıyla birebir eşleşir)
DERS_ALAN_AGIRLIKLARI = {
    "matematik": {
        "Teknik, Mühendislik ve Yapay Zekâ": 3.0,
        "Ekonomi, Yönetim ve Sosyal Bilimler": 2.2,
        "Tasarım, Mimari ve Sanat": 1.2,
        "Sağlık ve Canlı Bilimleri": 0.8,
    },
    "fizik": {
        "Teknik, Mühendislik ve Yapay Zekâ": 2.8,
        "Sağlık ve Canlı Bilimleri": 2.0,
        "Tasarım, Mimari ve Sanat": 1.6,
    },
    "kimya": {
        "Sağlık ve Canlı Bilimleri": 2.6,
        "Teknik, Mühendislik ve Yapay Zekâ": 1.6,
    },
    "biyoloji": {
        "Sağlık ve Canlı Bilimleri": 3.4,
        "Teknik, Mühendislik ve Yapay Zekâ": 1.0,
    },
    "türkçe": {
        "Sözel, Dil ve Medya Yönetimi": 2.4,
        "Sosyoloji, Hukuk ve Araştırma": 2.2,
        "Ekonomi, Yönetim ve Sosyal Bilimler": 1.5,
        "Tasarım, Mimari ve Sanat": 1.0,
    },
    "türk dili ve edebiyatı": {
        "Sözel, Dil ve Medya Yönetimi": 3.2,
        "Sosyoloji, Hukuk ve Araştırma": 2.4,
    },
    "tarih": {
        "Sosyoloji, Hukuk ve Araştırma": 2.8,
        "Sözel, Dil ve Medya Yönetimi": 2.0,
        "Ekonomi, Yönetim ve Sosyal Bilimler": 1.5,
    },
    "coğrafya": {
        "Ekonomi, Yönetim ve Sosyal Bilimler": 2.2,
        "Sosyoloji, Hukuk ve Araştırma": 1.8,
        "Tasarım, Mimari ve Sanat": 1.3,
    },
    "felsefe": {
        "Sosyoloji, Hukuk ve Araştırma": 3.0,
        "Sözel, Dil ve Medya Yönetimi": 1.8,
    },
    "din kültürü": {
        "Sosyoloji, Hukuk ve Araştırma": 1.8,
        "Sözel, Dil ve Medya Yönetimi": 1.5,
    },
    "yabancı dil": {
        "Sözel, Dil ve Medya Yönetimi": 2.6,
        "Ekonomi, Yönetim ve Sosyal Bilimler": 1.6,
    },
}

# Özel ders kombinasyonu -> öne çıkarılacak meslek adları ve gerekçesi
KOMBINASYON_MESLEKLERI = [
    (
        {"fizik", "biyoloji"},
        "Sağlık ve Canlı Bilimleri",
        "Fizik + Biyoloji Gücü (Biyomedikal & Canlı Teknolojileri)",
        [
            "Biyomedikal Cihaz Teknikeri / Mühendisi",
            "Biyonik Organ Entegrasyon Uzmanı",
            "Radyoloji / Tıbbi Görüntüleme Uzmanı",
            "Nöroteknoloji ve Beyin-Bilgisayar Arayüz Uzmanı",
            "Robotik Cerrahi Asistan / Uzmanı",
            "Biyoenformatik Uzmanı",
        ],
    ),
    (
        {"kimya", "biyoloji"},
        "Sağlık ve Canlı Bilimleri",
        "Kimya + Biyoloji Gücü (Yaşam Bilimleri & İlaç/Genetik)",
        [
            "Kişiselleştirilmiş Genomik Danışmanı",
            "Biyoteknoloji Uzmanı",
            "Nanotıp ve Akıllı İlaç Tasarımcısı",
            "Eczacı / Klinik Eczacı",
            "Yapay Organ ve Doku Mühendisi",
            "Tıbbi Laboratuvar Teknikeri / Uzmanı",
        ],
    ),
    (
        {"matematik", "fizik"},
        "Teknik, Mühendislik ve Yapay Zekâ",
        "Matematik + Fizik Gücü (Mühendislik, Yazılım & Donanım)",
        [
            "Yapay Zekâ Mühendisi",
            "Otonom Sistemler Filo Mimarı",
            "Kuantum Yazılım Mühendisi",
            "Donanım ve PCB Tasarım Uzmanı",
            "Gömülü Sistemler Yazılımcısı",
            "Mimar",
        ],
    ),
    (
        {"matematik", "türkçe"},
        "Ekonomi, Yönetim ve Sosyal Bilimler",
        "Matematik + Türkçe Gücü (Analitik Yönetim, Finans & Hukuk)",
        [
            "Finansal Teknoloji Stratejisti",
            "İş Analisti",
            "Kıdemli Yönetim Danışmanı",
            "Veri ve Mali Hukuk Danışmanı",
            "Proje Yöneticisi",
            "Avukat / Hukuk Müşaviri",
        ],
    ),
    (
        {"türkçe", "tarih"},
        "Sosyoloji, Hukuk ve Araştırma",
        "Türkçe + Tarih/Sosyal Gücü (Hukuk, İletişim & Araştırma)",
        [
            "Avukat / Hukuk Müşaviri",
            "Bilişim ve Yapay Zekâ Hukuku Uzmanı",
            "Psikolojik Danışman / Rehberlik Uzmanı",
            "AI Metin ve Medya Stratejisti",
            "Küresel Jeopolitik Risk Analisti",
            "Sosyal Araştırmacı ve Saha Analisti",
        ],
    ),
    (
        {"felsefe", "türkçe"},
        "Sosyoloji, Hukuk ve Araştırma",
        "Felsefe + Türkçe Gücü (Etik, Hukuk, Psikoloji & Medya)",
        [
            "Yapay Zekâ ve Veri Etiği Danışmanı",
            "Psikolojik Danışman / Rehberlik Uzmanı",
            "Avukat / Hukuk Müşaviri",
            "AI Metin ve Medya Stratejisti",
            "Senarist ve Dijital Hikâye Anlatıcısı",
        ],
    ),
]


def _ders_kok_adi(ders_adi: str) -> str:
    d = " ".join(str(ders_adi or "").strip().lower().split())
    if d.startswith("ayt "):
        d = d[4:].strip()
    if d.startswith("tyt "):
        d = d[4:].strip()
    if d in ("türk dili ve edebiyatı", "edebiyat"):
        return "türk dili ve edebiyatı"
    if "din kültürü" in d:
        return "din kültürü"
    if "inkılap" in d:
        return "tarih"
    if "fen bilimleri" in d:
        return "fizik"
    return d


def _meslek_detay_bul(meslek_adi: str, tercih_alan: str | None = None) -> dict | None:
    if tercih_alan and tercih_alan in SIMULASYON_VERILERI:
        for m in SIMULASYON_VERILERI[tercih_alan].get("meslekler", []):
            if m["ad"].lower() == meslek_adi.lower():
                return {**m, "alan": tercih_alan}
    for alan, veri in SIMULASYON_VERILERI.items():
        for m in veri.get("meslekler", []):
            if m["ad"].lower() == meslek_adi.lower():
                return {**m, "alan": alan}
    return None


def ogrenci_ders_performansi_getir(ogrenci_id: int) -> list[dict]:
    """
    Öğrencinin exam_score_subjects tablosundaki tüm ders kayıtlarını ders bazında toplar.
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
        cursor.execute(
            """
            SELECT s.oturum, s.ders_adi,
                   SUM(s.dogru_sayisi) AS top_d,
                   SUM(s.yanlis_sayisi) AS top_y,
                   AVG(s.ders_neti) AS ort_net,
                   COUNT(*) AS deneme_sayisi
            FROM "C##CAREER_PLANNING_ASSISTANT".exam_score_subjects s
            JOIN "C##CAREER_PLANNING_ASSISTANT".exam_scores e
              ON e.score_id = s.score_id
            WHERE e.ogrenci_id = :1
            GROUP BY s.oturum, s.ders_adi
            ORDER BY ort_net DESC
            """,
            (int(ogrenci_id),),
        )
        rows = cursor.fetchall()
        ozetler = {}
        for oturum, ders_adi, top_d, top_y, ort_net, deneme_sayisi in rows:
            d_val = float(top_d or 0.0)
            y_val = float(top_y or 0.0)
            toplam_cevap = d_val + y_val
            if toplam_cevap <= 0:
                continue
            kok = _ders_kok_adi(ders_adi)
            basari_orani = round((d_val / toplam_cevap) * 100.0, 1)
            ref_soru = DERS_SORU_REFERANS.get(str(ders_adi).strip().lower(), 20)
            ort_net_val = round(float(ort_net or 0.0), 2)
            kayit = {
                "oturum": oturum,
                "ders_adi": ders_adi,
                "kok": kok,
                "dogru": round(d_val, 1),
                "yanlis": round(y_val, 1),
                "ort_net": ort_net_val,
                "deneme_sayisi": int(deneme_sayisi or 1),
                "basari_orani": basari_orani,
                "ref_soru": ref_soru,
            }
            if kok not in ozetler or basari_orani > ozetler[kok]["basari_orani"]:
                ozetler[kok] = kayit
        sonuc = list(ozetler.values())
        sonuc.sort(key=lambda x: (x["basari_orani"], x["ort_net"]), reverse=True)
        return sonuc
    except Exception as e:
        print(f"⚠️ ogrenci_ders_performansi_getir hatası: {e}")
        return []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ara_sinif_yonelim_hesapla(
    ogrenci_id: int,
    secili_guclu_dersler: list[str] | None = None,
) -> dict:
    """
    Öğrencinin denemelerindeki güçlü/eksik derslere (veya kullanıcının simüle ettiği
    güçlü ders seçimine) göre hedef YKS alanını, kariyer alanını ve meslek simülasyonlarını döndürür.
    """
    performanslar = ogrenci_ders_performansi_getir(ogrenci_id)
    konu_eksikleri = konu_eksiklerini_getir(ogrenci_id, sadece_eksik=True)

    simulasyon_modu = bool(secili_guclu_dersler)
    if secili_guclu_dersler:
        guclu_dersler = [
            {
                "ders_adi": d,
                "kok": _ders_kok_adi(d),
                "basari_orani": 88.0,
                "ort_net": DERS_SORU_REFERANS.get(d.lower(), 10) * 0.85,
                "dogru": None,
                "yanlis": None,
                "oturum": "Simülasyon",
            }
            for d in secili_guclu_dersler
            if d.strip()
        ]
        secili_kokler = {g["kok"] for g in guclu_dersler}
        eksik_dersler = [p for p in performanslar if p["kok"] not in secili_kokler]
    else:
        guclu_dersler = [p for p in performanslar if p["basari_orani"] >= 60.0]
        if not guclu_dersler and performanslar:
            guclu_dersler = performanslar[:2]
        guclu_kokler = {g["kok"] for g in guclu_dersler}
        eksik_dersler = [
            p for p in reversed(performanslar)
            if p["kok"] not in guclu_kokler or p["basari_orani"] < 55.0
        ]

    # Alan puanlaması
    alan_skorlari = {alan: 0.0 for alan in SIMULASYON_VERILERI.keys()}
    yks_puan_turleri = {"SAY (Sayısal)": 0.0, "EA (Eşit Ağırlık)": 0.0, "SÖZ (Sözel)": 0.0}

    puan_kaynagi = guclu_dersler if guclu_dersler else performanslar
    for item in puan_kaynagi:
        kok = item["kok"]
        carpan = max(0.3, float(item.get("basari_orani", 70.0)) / 100.0)
        for alan, agirlik in DERS_ALAN_AGIRLIKLARI.get(kok, {}).items():
            if alan in alan_skorlari:
                alan_skorlari[alan] += agirlik * carpan

        if kok in ("matematik", "fizik", "kimya", "biyoloji"):
            yks_puan_turleri["SAY (Sayısal)"] += 1.5 * carpan
        if kok in ("matematik", "türkçe", "türk dili ve edebiyatı", "tarih", "coğrafya"):
            yks_puan_turleri["EA (Eşit Ağırlık)"] += 1.1 * carpan
        if kok in ("türkçe", "türk dili ve edebiyatı", "tarih", "coğrafya", "felsefe", "din kültürü"):
            yks_puan_turleri["SÖZ (Sözel)"] += 1.2 * carpan

    guclu_kok_kumesi = {g["kok"] for g in guclu_dersler}

    # Özel kombinasyon tespiti (ör. Fizik + Biyoloji!)
    eslesen_kombinasyon = None
    for gerekli_kokler, alan_adi, baslik, meslek_adlari in KOMBINASYON_MESLEKLERI:
        if gerekli_kokler.issubset(guclu_kok_kumesi):
            eslesen_kombinasyon = (gerekli_kokler, alan_adi, baslik, meslek_adlari)
            alan_skorlari[alan_adi] = alan_skorlari.get(alan_adi, 0.0) + 3.5
            break

    sirali_alanlar = sorted(alan_skorlari.items(), key=lambda x: x[1], reverse=True)
    onerilen_alan = (
        sirali_alanlar[0][0]
        if sirali_alanlar and sirali_alanlar[0][1] > 0
        else "Teknik, Mühendislik ve Yapay Zekâ"
    )
    ikinci_alan = sirali_alanlar[1][0] if len(sirali_alanlar) > 1 and sirali_alanlar[1][1] > 0 else None

    sirali_yks = sorted(yks_puan_turleri.items(), key=lambda x: x[1], reverse=True)
    onerilen_yks_turu = sirali_yks[0][0] if sirali_yks and sirali_yks[0][1] > 0 else "SAY (Sayısal)"

    # Meslek önerilerini oluştur
    onerilen_meslekler = []
    gorulen_meslekler = set()
    if eslesen_kombinasyon:
        _, kombi_alan, kombi_baslik, meslek_listesi = eslesen_kombinasyon
        for m_ad in meslek_listesi:
            detay = _meslek_detay_bul(m_ad, tercih_alan=kombi_alan)
            if detay and detay["ad"] not in gorulen_meslekler:
                gorulen_meslekler.add(detay["ad"])
                detay["eslesme_nedeni"] = kombi_baslik
                onerilen_meslekler.append(detay)

    for alan_aday in [onerilen_alan, ikinci_alan]:
        if not alan_aday or alan_aday not in SIMULASYON_VERILERI:
            continue
        for m in SIMULASYON_VERILERI[alan_aday].get("meslekler", []):
            if m["ad"] in gorulen_meslekler:
                continue
            gorulen_meslekler.add(m["ad"])
            onerilen_meslekler.append(
                {
                    **m,
                    "alan": alan_aday,
                    "eslesme_nedeni": f"{alan_aday} alan uyumu",
                }
            )
            if len(onerilen_meslekler) >= 8:
                break
        if len(onerilen_meslekler) >= 8:
            break

    # Açıklama metni
    if guclu_dersler:
        guclu_isimler = ", ".join(g["ders_adi"] for g in guclu_dersler[:3])
        if eslesen_kombinasyon:
            aciklama = (
                f"{guclu_isimler} derslerindeki yüksek performansın ({eslesen_kombinasyon[2]}) seni "
                f"özellikle {onerilen_alan} alanındaki mesleklere yönlendiriyor."
            )
        else:
            aciklama = (
                f"{guclu_isimler} derslerindeki güçlü performansına göre {onerilen_yks_turu} rotası "
                f"ve {onerilen_alan} alanı senin için en uygun hedef görünüyor."
            )
    else:
        aciklama = (
            "Henüz ders bazlı Doğru/Yanlış deneme verisi girilmedi. Aşağıdaki hızlı ders seçici ile "
            "güçlü olduğun dersleri işaretleyip hedef alan ve meslek simülasyonunu anında görebilirsin."
        )

    tum_alan_skorlari = [
        {"alan": a, "skor": round(s, 2)}
        for a, s in sirali_alanlar
        if s > 0
    ]

    return {
        "performanslar": performanslar,
        "guclu_dersler": guclu_dersler,
        "eksik_dersler": eksik_dersler[:5],
        "konu_eksikleri": konu_eksikleri[:8],
        "onerilen_alan": onerilen_alan,
        "ikinci_alan": ikinci_alan,
        "onerilen_yks_turu": onerilen_yks_turu,
        "aciklama": aciklama,
        "kombinasyon_baslik": eslesen_kombinasyon[2] if eslesen_kombinasyon else None,
        "onerilen_meslekler": onerilen_meslekler[:8],
        "tum_alan_skorlari": tum_alan_skorlari,
        "simulasyon_modu": simulasyon_modu,
        "secili_guclu_kokler": list(guclu_kok_kumesi),
    }
