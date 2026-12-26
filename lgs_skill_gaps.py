"""
LGS öğrencileri için YKS'den bağımsız Beceri Eksik Analizi (Skill Gaps)
ve Lise Türü Yönlendirme motoru.

Öğrencinin LGS deneme sonuçları, ders bazlı net dağılımı (Sayısal / Sözel / Yabancı Dil),
konu bazlı yanlış haritası ve gelişim trendi kullanılarak:
  1. 4 ana LGS beceri boyutunda 0-100 hazırbulunuşluk skoru çıkarılır.
  2. Sayısal-Sözel-Dil eğilimi ile LGS puanı/OBP birlikte değerlendirilerek
     Fen Lisesi, Nitelikli Anadolu/Sosyal Bilimler/Dil ve OBP Anadolu/MTAL
     yönelimleri uygunluk yüzdesiyle sıralanır.
  3. Gerçek nitelikli ve OBP liselerinden eşleşen örnek okullar listelenir.
"""

from database import get_db_connection
from fonk import _float_veya_none, _lgs_net_ten_puan_ve_dilim, _lgs_puan_dan_dilim
from nitelikli_liseler import (
    ISTANBUL_NITELIKLI_LISELER_100,
    nitelikli_lise_projeksiyon_hesapla,
)
from obp_liseler import obp_lise_siralamasi_hesapla
from ogrenci_coz import ogrenci_ozet_bilgisi_getir
from ogrenci_profili import ogrenci_profil_analizi_olustur
from simulasyon import _skill_gaps_getir, skill_gaps_birlesik_kaydet

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'

LGS_DERS_MAKS_SORU = {
    "Türkçe": 20.0,
    "Matematik": 20.0,
    "Fen Bilimleri": 20.0,
    "T.C. İnkılap Tarihi": 10.0,
    "İnkılap Tarihi": 10.0,
    "Din Kültürü ve Ahlak Bilgisi": 10.0,
    "Din Kültürü": 10.0,
    "İngilizce": 10.0,
}

LGS_SAYISAL_DERSLER = {"Matematik", "Fen Bilimleri"}
LGS_SOZEL_DERSLER = {
    "Türkçe",
    "T.C. İnkılap Tarihi",
    "İnkılap Tarihi",
    "Din Kültürü ve Ahlak Bilgisi",
    "Din Kültürü",
}
LGS_DIL_DERSLER = {"İngilizce"}


def _kisa_okul_ozet(okul: dict, obp_modu: bool = False) -> dict:
    if obp_modu:
        return {
            "ad": okul.get("ad", ""),
            "ilce": okul.get("ilce", ""),
            "tur": okul.get("tur", "Anadolu / MTAL"),
            "puan_etiketi": f"OBP {okul.get('obp_taban', '-')}",
            "alan_turu": okul.get("alan_turu") or okul.get("tur", ""),
            "slug_url": f"/obp-liseler/{okul.get('slug')}" if okul.get("slug") else "/obp-liseler",
        }
    return {
        "ad": okul.get("ad", ""),
        "ilce": okul.get("ilce", ""),
        "tur": okul.get("tur", ""),
        "puan_etiketi": f"{okul.get('ortalama_puan', '-')} Puan (%{okul.get('yerlesim_dilimi', '-')})",
        "alan_turu": okul.get("alan_turu") or okul.get("tur", ""),
        "slug_url": f"/lise-secimi/{okul.get('slug')}" if okul.get("slug") else "/lise-secimi",
    }


def _uygun_nitelikli_okullar(
    alan_kodlari: tuple[str, ...],
    hedef_puan: float,
    limit: int = 3,
    exclude_kodlari: tuple[str, ...] = (),
) -> list[dict]:
    adaylar = []
    for o in ISTANBUL_NITELIKLI_LISELER_100:
        metin = (o.get("tur", "") + " " + o.get("alan_turu", "")).upper()
        if exclude_kodlari and any(ex in metin for ex in exclude_kodlari):
            continue
        if any(k in metin for k in alan_kodlari):
            adaylar.append(o)
    if not adaylar:
        adaylar = list(ISTANBUL_NITELIKLI_LISELER_100)

    yakin = sorted(
        adaylar,
        key=lambda o: (
            0 if o["ortalama_puan"] <= hedef_puan + 18.0 else 1,
            abs(float(o["ortalama_puan"]) - float(hedef_puan)),
        ),
    )
    return [_kisa_okul_ozet(o, obp_modu=False) for o in yakin[:limit]]


def _nitelikli_mtal_adaylari(son_puan: float, tam_caba_puan: float, limit: int = 6) -> list[dict]:
    """LGS puanı ile öğrenci alan Nitelikli MTAL okullarını öğrenci bandına göre sıralar."""
    mtal_tum = [
        o for o in ISTANBUL_NITELIKLI_LISELER_100
        if "MTAL" in str(o.get("tur", "")).upper()
    ]
    if not mtal_tum:
        return []

    ref = max(float(son_puan), min(465.0, float(tam_caba_puan)))
    if son_puan >= 374.0:
        sirali = sorted(
            mtal_tum,
            key=lambda o: (
                0 if o["ortalama_puan"] <= son_puan + 15.0 else 1,
                abs(float(o["ortalama_puan"]) - ref),
            ),
        )
    else:
        # 374 altında iken önce ulaşılabilir ilk LGS puanlı MTAL'ler (374-400),
        # ardından iyi bir sıçramada açılacak üst band MTAL'ler listelenir.
        sirali = sorted(mtal_tum, key=lambda o: float(o["ortalama_puan"]))

    sonuc = []
    for o in sirali[:limit]:
        ozet = _kisa_okul_ozet(o, obp_modu=False)
        ozet["taban_puan"] = float(o.get("ortalama_puan", 374.0))
        ozet["fark"] = round(float(son_puan) - float(o.get("ortalama_puan", 374.0)), 1)
        ozet["erisebilir"] = float(son_puan) >= float(o.get("ortalama_puan", 374.0))
        ozet["brans"] = o.get("agirlikli_brans", "")
        sonuc.append(ozet)
    return sonuc


def _lgs_denemeleri_ve_dersler(ogrenci_id: int) -> dict:
    """Öğrencinin LGS denemelerini, ders ortalamalarını ve eksik konularını toplar."""
    conn = get_db_connection()
    if not conn:
        return {"denemeler": [], "ders_ozetleri": {}, "eksik_konular": []}

    cur = None
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT score_id, deneme_adi, lgs_net, calculated_placement_score,
                   yuzdelik_dilim, obp_puani, zayif_dersler
            FROM {SCHEMA}.exam_scores
            WHERE ogrenci_id = :1
              AND UPPER(NVL(sinav_turu, 'LGS')) = 'LGS'
            ORDER BY score_id DESC
            """,
            (int(ogrenci_id),),
        )
        deneme_satirlari = cur.fetchall()
        denemeler = []
        score_ids = []
        for r in deneme_satirlari:
            sid = int(r[0])
            score_ids.append(sid)
            lgs_net = _float_veya_none(r[2])
            puan = _float_veya_none(r[3])
            dilim = _float_veya_none(r[4])
            if puan is None and lgs_net is not None:
                puan, dilim_hes = _lgs_net_ten_puan_ve_dilim(lgs_net)
                if dilim is None:
                    dilim = dilim_hes
            elif puan is not None and dilim is None:
                dilim = _lgs_puan_dan_dilim(puan)
            denemeler.append({
                "score_id": sid,
                "deneme_adi": r[1] or f"LGS Deneme #{sid}",
                "lgs_net": lgs_net,
                "lgs_puan": puan,
                "yuzdelik_dilim": dilim,
                "obp_puani": _float_veya_none(r[5]),
                "zayif_dersler": r[6] or "",
            })

        ders_toplayici: dict[str, dict] = {}
        eksik_konular = []
        if score_ids:
            # Son en fazla 10 LGS denemesinden ders ve konu profili çıkar
            son_ids = score_ids[:10]
            placeholders = ", ".join(f":{i + 1}" for i in range(len(son_ids)))
            cur.execute(
                f"""
                SELECT ders_adi,
                       AVG(dogru_sayisi),
                       AVG(yanlis_sayisi),
                       AVG(ders_neti),
                       COUNT(*)
                FROM {SCHEMA}.exam_score_subjects
                WHERE score_id IN ({placeholders})
                GROUP BY ders_adi
                """,
                son_ids,
            )
            for dr in cur.fetchall():
                ders = str(dr[0] or "").strip()
                if not ders:
                    continue
                ort_d = round(float(dr[1] or 0.0), 1)
                ort_y = round(float(dr[2] or 0.0), 1)
                ort_net = round(float(dr[3] or 0.0), 2)
                maks = LGS_DERS_MAKS_SORU.get(ders, 20.0)
                basari_yuzde = round(max(0.0, min(100.0, (ort_net / maks) * 100.0)), 1)
                ders_toplayici[ders] = {
                    "ders_adi": ders,
                    "ort_dogru": ort_d,
                    "ort_yanlis": ort_y,
                    "ort_net": ort_net,
                    "maks_soru": int(maks),
                    "basari_yuzde": basari_yuzde,
                    "ornek_sayisi": int(dr[4] or 1),
                }

            cur.execute(
                f"""
                SELECT ders_adi, konu_adi,
                       SUM(NVL(yanlis_sayisi, 0)),
                       SUM(NVL(bos_sayisi, 0)),
                       COUNT(*)
                FROM {SCHEMA}.exam_score_topics
                WHERE score_id IN ({placeholders})
                  AND eksik_durumu <> 'IYI'
                GROUP BY ders_adi, konu_adi
                ORDER BY SUM(NVL(yanlis_sayisi, 0)) DESC, COUNT(*) DESC
                FETCH FIRST 8 ROWS ONLY
                """,
                son_ids,
            )
            for kr in cur.fetchall():
                eksik_konular.append({
                    "ders_adi": kr[0] or "",
                    "konu_adi": kr[1] or "",
                    "yanlis": int(kr[2] or 0),
                    "bos": int(kr[3] or 0),
                    "tekrar_sayisi": int(kr[4] or 1),
                })

        return {
            "denemeler": denemeler,
            "ders_ozetleri": ders_toplayici,
            "eksik_konular": eksik_konular,
        }
    except Exception:
        return {"denemeler": [], "ders_ozetleri": {}, "eksik_konular": []}
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def _grup_basari_yuzde(ders_ozetleri: dict[str, dict], grup_kumesi: set[str], varsayilan: float) -> float:
    net_top = 0.0
    maks_top = 0.0
    for d_adi, info in ders_ozetleri.items():
        if d_adi in grup_kumesi:
            net_top += max(0.0, float(info.get("ort_net", 0.0)))
            maks_top += float(info.get("maks_soru", 20.0))
    if maks_top <= 0:
        return varsayilan
    return round(max(0.0, min(100.0, (net_top / maks_top) * 100.0)), 1)


def _lise_yonelimlerini_hesapla(
    son_puan: float,
    tam_caba_puan: float,
    obp: float | None,
    sayisal_skor: float,
    sozel_skor: float,
    dil_skor: float,
    eksik_dersler: list[dict],
    istikrar_skor: float = 60.0,
) -> dict:
    """
    Sayısal/Sözel/Dil beceri profili + mevcut & potansiyel LGS puanına göre
    Fen, Nitelikli Anadolu, Nitelikli (LGS Puanlı) MTAL ve OBP Anadolu/MTAL
    lise türlerini puanlar ve 1. sıradaki lise yönlendirmesini döner.
    """
    efektif_puan = max(son_puan, min(500.0, son_puan * 0.65 + tam_caba_puan * 0.35))
    obp_deger = float(obp) if obp is not None else 82.0
    sayisal_fark = sayisal_skor - sozel_skor

    eksik_metin_say = ", ".join(
        f"{d['ders_adi']} ({d['ort_net']}/{d['maks_soru']} net)"
        for d in eksik_dersler if d["ders_adi"] in LGS_SAYISAL_DERSLER
    ) or "Matematik ve Fen Bilimleri yeni nesil soru pratiği"
    eksik_metin_soz = ", ".join(
        f"{d['ders_adi']} ({d['ort_net']}/{d['maks_soru']} net)"
        for d in eksik_dersler if d["ders_adi"] in (LGS_SOZEL_DERSLER | LGS_DIL_DERSLER)
    ) or "Türkçe paragraf, mantık-muhakeme ve sözel hız"

    # 1) Fen Lisesi / Sayısal Odaklı Proje Anadolu
    fen_puan_uyum = max(15.0, min(100.0, ((efektif_puan - 350.0) / 130.0) * 100.0))
    fen_uygunluk = round(
        max(12.0, min(98.0, (sayisal_skor * 0.55) + (fen_puan_uyum * 0.45) + (4.0 if sayisal_fark >= 5 else 0.0))),
        1,
    )
    fen_okullar = _uygun_nitelikli_okullar(
        ("FEN", "SAYISAL"),
        max(efektif_puan, 420.0),
        limit=3,
        exclude_kodlari=("MTAL",),
    )

    # 2) Nitelikli Anadolu / Sosyal Bilimler / Yabancı Dil Hazırlıklı Lise
    anadolu_puan_uyum = max(20.0, min(100.0, ((efektif_puan - 330.0) / 135.0) * 100.0))
    sozel_dil_karma = (sozel_skor * 0.72) + (dil_skor * 0.28)
    anadolu_uygunluk = round(
        max(18.0, min(97.0, (sozel_dil_karma * 0.52) + (anadolu_puan_uyum * 0.48) + (5.0 if sayisal_fark < 5 else 0.0))),
        1,
    )
    anadolu_okullar = _uygun_nitelikli_okullar(
        ("ANADOLU", "SOSYAL", "EŞİT", "SÖZEL"),
        max(efektif_puan, 374.0),
        limit=3,
        exclude_kodlari=("MTAL", "FEN LİSESİ"),
    )

    # 3) Nitelikli MTAL (LGS Puanlı Teknoloji, Bilişim, Mühendislik & Tasarım Liseleri)
    uygulamali_skor = (sayisal_skor * 0.45) + (dil_skor * 0.25) + (istikrar_skor * 0.30)
    mtal_puan_uyum = max(25.0, min(100.0, ((efektif_puan - 320.0) / 130.0) * 100.0))
    nitelikli_mtal_uygunluk = round(
        max(22.0, min(96.0, (uygulamali_skor * 0.52) + (mtal_puan_uyum * 0.48))),
        1,
    )
    nitelikli_mtal_adaylar = _nitelikli_mtal_adaylari(son_puan, tam_caba_puan, limit=6)
    nitelikli_mtal_okullar = [
        {
            "ad": m["ad"],
            "ilce": m["ilce"],
            "tur": m["tur"],
            "puan_etiketi": m["puan_etiketi"],
            "alan_turu": m["alan_turu"],
            "slug_url": m["slug_url"],
        }
        for m in nitelikli_mtal_adaylar[:3]
    ]
    if son_puan >= 374.0:
        nitelikli_mtal_etiket = "LGS Puanlı Güçlü Hedef" if nitelikli_mtal_uygunluk >= 70 else "LGS Puanlı Uygun Rota"
        nitelikli_mtal_neden = (
            f"Mevcut {son_puan} LGS puanınla sınavla öğrenci alan Nitelikli MTAL'lere (Teknopark, İTÜ, Haydarpaşa, İTOSB vb.) "
            f"yerleşebilirsin; M.T.O.K. üniversite avantajı ve proje atölyeleri teknik beceriyle güçlü örtüşüyor."
        )
    else:
        puan_farki = round(374.0 - son_puan, 1)
        nitelikli_mtal_etiket = f"İyi Sonuç Gelirse Açılır (+{puan_farki} Puan)"
        nitelikli_mtal_neden = (
            f"Öğrenci MTAL / uygulamalı eğitime yatkın; şu an {son_puan} puanla OBP bandında olsa da "
            f"iyi bir LGS sonucu (374–462 puan, +{puan_farki} artış) elde ederse aşağıdaki LGS puanlı Nitelikli MTAL'ler listelenir ve açılır."
        )

    # 4) OBP Puanlı Güçlü Anadolu & Sınavsız Mesleki-Teknik (MTAL) Güvencesi
    obp_uyum_taban = max(35.0, min(96.0, obp_deger))
    if son_puan < 374.0:
        obp_uygunluk = round(min(98.0, obp_uyum_taban * 0.65 + 34.0), 1)
    else:
        obp_uygunluk = round(max(45.0, obp_uyum_taban * 0.55 + 15.0), 1)

    mtal_vurgusu = "Bilişim/Mühendislik Odaklı MTAL veya Anadolu" if sayisal_skor >= sozel_skor else "Anadolu Lisesi veya Sosyal/Dil Odaklı OBP Okulları"
    try:
        obp_sirali = obp_lise_siralamasi_hesapla(ogrenci_obp=obp_deger)
        obp_okullar = [_kisa_okul_ozet(o, obp_modu=True) for o in obp_sirali[:3]]
    except Exception:
        obp_okullar = []

    yonelimler = [
        {
            "kod": "FEN_SAYISAL",
            "baslik": "Fen Lisesi & Sayısal Proje Anadolu Lisesi",
            "uygunluk": fen_uygunluk,
            "uygunluk_etiketi": "Güçlü Hedef" if fen_uygunluk >= 72 else ("Zorlanabilir Hedef" if fen_uygunluk >= 52 else "Gelişim Gerektirir"),
            "neden": (
                f"Sayısal beceri skorun %{sayisal_skor} ve tam çaba LGS projeksiyonun {tam_caba_puan} puan. "
                + ("Matematik ve Fen ağırlıklı müfredata yatkınlık yüksek." if sayisal_fark >= 0 else "Sayısal netler desteklendiğinde Fen/Sayısal bandı açılabilir.")
            ),
            "kapatilacak_beceriler": f"Öncelik: {eksik_metin_say}.",
            "ornek_okullar": fen_okullar,
            "hedef_url": "/lise-secimi?tur=FEN",
        },
        {
            "kod": "ANADOLU_SOZEL_DIL",
            "baslik": "Nitelikli Anadolu, Sosyal Bilimler & Dil Hazırlıklı Liseler",
            "uygunluk": anadolu_uygunluk,
            "uygunluk_etiketi": "Güçlü Hedef" if anadolu_uygunluk >= 72 else ("Dengeli Hedef" if anadolu_uygunluk >= 52 else "Gelişim Gerektirir"),
            "neden": (
                f"Sözel beceri skorun %{sozel_skor}, yabancı dil skorun %{dil_skor}. "
                "Eşit Ağırlık, Sosyal Bilimler ve hazırlık sınıfı bulunan Anadolu liseleri profilinle dengeli örtüşüyor."
            ),
            "kapatilacak_beceriler": f"Öncelik: {eksik_metin_soz} + Matematik temel net desteği.",
            "ornek_okullar": anadolu_okullar,
            "hedef_url": "/lise-secimi?tur=ANADOLU",
        },
        {
            "kod": "NITELIKLI_MTAL",
            "baslik": "🛠️ Nitelikli MTAL (LGS Puanlı Teknoloji & Proje Mesleki Liseleri)",
            "uygunluk": nitelikli_mtal_uygunluk,
            "uygunluk_etiketi": nitelikli_mtal_etiket,
            "neden": nitelikli_mtal_neden,
            "kapatilacak_beceriler": f"LGS 374–462 bandı için: {eksik_metin_say} ve deneme istikrarı.",
            "ornek_okullar": nitelikli_mtal_okullar,
            "hedef_url": "/lise-secimi?tur=MTAL",
        },
        {
            "kod": "OBP_ANADOLU_MTAL",
            "baslik": f"OBP Yerleştirme Güvencesi ({mtal_vurgusu})",
            "uygunluk": obp_uygunluk,
            "uygunluk_etiketi": "Birincil Güvence" if son_puan < 374.0 else "Emniyet & Yedek Plan",
            "neden": (
                f"Mevcut LGS puanı {son_puan} (374 barajı {'altında' if son_puan < 374.0 else 'üzerinde'}), "
                f"OBP {obp_deger:.1f}. Yerleştirmede açıkta kalmamak ve ilçe içi güvenli tercih kurmak için sınavsız OBP güvencesi."
            ),
            "kapatilacak_beceriler": "OBP puanını yüksek tutarken Türkçe & Matematik temel kazanım açıklarını kapatma.",
            "ornek_okullar": obp_okullar,
            "hedef_url": "/obp-liseler",
        },
    ]

    yonelimler.sort(key=lambda y: y["uygunluk"], reverse=True)
    birincil = yonelimler[0]

    if son_puan >= 430.0 and sayisal_fark >= 3.0:
        karar_ozeti = (
            f"Öğrenci {son_puan} LGS puanı ve %{sayisal_skor} Sayısal yetkinliği ile doğrudan Fen / Sayısal Proje Anadolu "
            f"ve üst segment Nitelikli MTAL (Teknopark/İTÜ MTAL) bandına yönlendirilebilir."
        )
    elif son_puan >= 374.0:
        karar_ozeti = (
            f"Öğrenci {son_puan} puan ile sınavlı nitelikli lise bandında. "
            f"Beceri profili en çok '{birincil['baslik']}' yönelimi ile örtüşüyor; ayrıca LGS puanlı Nitelikli MTAL "
            f"seçenekleri de (374–462 puan aralığında) açık durumdadır."
        )
    else:
        net_fark_mesaj = f"tam çabayla {tam_caba_puan} puan bandına çıkabilir" if tam_caba_puan > son_puan else "temel kazanım tekrarı gerekir"
        karar_ozeti = (
            f"Mevcut LGS puanı ({son_puan}) 374 nitelikli lise sınırının altında olduğu için şu an öncelik OBP ({obp_deger:.1f}) ile alan "
            f"güçlü Anadolu / MTAL güvencesinde tutulmalı; ancak öğrenci iyi bir LGS sonucu (374+) çıkarırsa "
            f"LGS puanlı Nitelikli MTAL'ler de (Zeytinburnu TRİSAD 374, Sultanahmet 382, İTOSB 391+) açılır ({net_fark_mesaj})."
        )

    return {
        "birincil": birincil,
        "yonelimler": yonelimler,
        "nitelikli_mtal_adaylar": nitelikli_mtal_adaylar,
        "karar_ozeti": karar_ozeti,
    }


def stres_ve_yanlis_kontrol_olustur(yanlis_orani: float, ogrenci_turu: str = "LGS") -> dict:
    """Sınav stresi yönetimi ve 3/4 yanlış 1 doğruyu götürür net koruma püf noktalarını döndürür."""
    tur = (ogrenci_turu or "LGS").strip().upper()
    oran = round(float(yanlis_orani or 0.0), 1)
    lgs_mi = tur == "LGS"
    yanlis_kural = "3 Yanlış = 1 Doğru Net Kaybı (-0,33 Net)" if lgs_mi else "4 Yanlış = 1 Doğru Net Kaybı (-0,25 Net)"
    yanlis_say_metin = "3" if lgs_mi else "4"

    if oran >= 25.0:
        yanlis_durum_mesaji = (
            f"Mevcut genel yanlış oranın %{oran} ile yüksek risk bandında; rastgele veya iki şıkka inmeden yapılan işaretlemeler "
            f"kazandığın doğruları eritiyor."
        )
    else:
        yanlis_durum_mesaji = (
            f"Mevcut genel yanlış oranın %{oran}; kontrollü boş bırakma ve dikkat bariyeriyle netlerini daha da yukarı sabitleyebilirsin."
        )

    stres_yonetimi = [
        {
            "baslik": "İlk 3 Dakika Nefes & Adapte Olma",
            "aciklama": "Kitapçık açıldığında hemen zor soruya dalma; 4 saniye al – 4 saniye tut – 4 saniye ver nefesiyle nabzı düşürüp ilk 2 kolay soruyu gözden geçir.",
        },
        {
            "baslik": "Soruyla İnatlaşmama (45–60 Sn Kuralı)",
            "aciklama": "Tek bir soruda 60 saniyeden fazla takılırsan panik artar. Soruyu yuvarlak içine alıp geç; ikinci turda taze zihinle çok daha hızlı çözersin.",
        },
        {
            "baslik": "Turlama Tekniği ile Özgüven İnşası",
            "aciklama": "1. turda kesin bildiğin ve hızlı çözülen soruları topla. Optik doldukça sınav stresi azalır, kalan süreyi uzun yeni nesil sorulara güvenle ayırırsın.",
        },
        {
            "baslik": "Sözel–Sayısal Arası Zihni Sıfırlama" if lgs_mi else "Oturum / Bölüm Geçişlerinde Zihni Sıfırlama",
            "aciklama": (
                "Sözel oturum bitiminde cevap karşılaştırma; kısa molada su içip nefeslenerek Sayısal oturuma sıfır geçmiş kaygısıyla başla."
                if lgs_mi
                else "Bir dersten diğerine geçerken önceki zor soruyu zihninden bırak; derin bir nefesle yeni bölüme taze odakla başla."
            ),
        },
    ]

    yanlis_puf_noktalar = [
        {
            "baslik": yanlis_kural,
            "aciklama": f"{yanlis_durum_mesaji} Her {yanlis_say_metin} tahmin yanlışı, emek verdiğin 1 tam doğrunu siler.",
        },
        {
            "baslik": "2 Şıkka İndirme Eşiği (Tahmin Kuralı)",
            "aciklama": "Hiç bilmediğin veya 3–4 şık arasında kaldığın soruda boş bırakmak netini korur. Yalnızca kesin olarak 2 şıkkı eleyebildiysen kontrollü işaretle.",
        },
        {
            "baslik": "Olumsuz Kök & Tuzak Kelime İşaretleme",
            "aciklama": f"'Değildir, yanlıştır, ulaşılamaz, kesinlikle, en az/en çok' ifadelerini kalemle yuvarlak içine al; {tur} hatalarının çoğu bilgi eksikliğinden değil kök kaçırmaktan gelir.",
        },
        {
            "baslik": "İşlem Kontrolü & 5 Soruda Bir Optik Eşleştirme",
            "aciklama": "Sayısalda bulduğun ilk ara değeri değil, sorunun sonunda istenen birimi (m/cm, saat/dk, kalan/toplam) doğrula; her 5 soruda kitapçık–optik numarasını kontrol et.",
        },
    ]

    return {
        "yanlis_orani": oran,
        "yanlis_durum_mesaji": yanlis_durum_mesaji,
        "stres_baslik": f"🧠 Öncelik: {tur} Sınav Stres Yönetimi",
        "yanlis_baslik": f"{yanlis_say_metin} Yanlış 1 Doğruyu Götürür Kontrolü (Püf Noktalar)",
        "stres_yonetimi": stres_yonetimi,
        "yanlis_puf_noktalar": yanlis_puf_noktalar,
    }


def lgs_skill_gaps_olustur(ogrenci_id: int, yeniden_hesapla: bool = False) -> dict:
    """
    LGS öğrencisi için ders, beceri, konu açığı ve lise yönlendirmesi raporu üretir.
    """
    ogrenci_ozet = ogrenci_ozet_bilgisi_getir(ogrenci_id) or {}
    ham_veri = _lgs_denemeleri_ve_dersler(ogrenci_id)
    denemeler = ham_veri["denemeler"]
    ders_ozetleri = ham_veri["ders_ozetleri"]
    eksik_konular = ham_veri["eksik_konular"]

    if not denemeler:
        return {
            "veri_var_mi": False,
            "ogrenci_id": ogrenci_id,
            "ogrenci_ozet": ogrenci_ozet,
            "gecmis_kayitlar": _skill_gaps_getir(ogrenci_id),
        }

    son_deneme = denemeler[0]
    son_net = float(son_deneme["lgs_net"] if son_deneme["lgs_net"] is not None else 0.0)
    son_puan = float(son_deneme["lgs_puan"] if son_deneme["lgs_puan"] is not None else 200.0)
    son_dilim = float(son_deneme["yuzdelik_dilim"] if son_deneme["yuzdelik_dilim"] is not None else _lgs_puan_dan_dilim(son_puan))
    obp = son_deneme["obp_puani"]

    profil = ogrenci_profil_analizi_olustur(ogrenci_id, ogrenci_turu_override="LGS")
    caba_puan = float((profil.get("caba_teshisi") or {}).get("puan") or 55.0)
    yol_ozeti = profil.get("yol_ozeti") or {}
    yanlis_orani = float(yol_ozeti.get("genel_yanlis_orani") or 0.0)
    beklenti = profil.get("beklenti") or {}
    tam_caba_puan = float(beklenti.get("tam_caba_puan") or son_puan)
    kisa_vade_puan = float(beklenti.get("kisa_vade_puan") or son_puan)

    genel_net_yuzde = round(max(0.0, min(100.0, (son_net / 90.0) * 100.0)), 1)
    sayisal_skor = _grup_basari_yuzde(ders_ozetleri, LGS_SAYISAL_DERSLER, genel_net_yuzde)
    sozel_skor = _grup_basari_yuzde(ders_ozetleri, LGS_SOZEL_DERSLER, genel_net_yuzde)
    dil_skor = _grup_basari_yuzde(ders_ozetleri, LGS_DIL_DERSLER, genel_net_yuzde)
    istikrar_skor = round(max(10.0, min(100.0, (caba_puan * 0.6) + (max(0.0, 100.0 - yanlis_orani) * 0.4))), 1)

    puan_norm = max(0.0, min(100.0, ((son_puan - 100.0) / 400.0) * 100.0))
    beceri_ort = (sayisal_skor + sozel_skor + dil_skor + istikrar_skor) / 4.0
    birlesik_skor = round((puan_norm * 0.6) + (beceri_ort * 0.4), 1)

    if birlesik_skor >= 75.0:
        potansiyel = "Yüksek Potansiyel"
    elif birlesik_skor >= 48.0:
        potansiyel = "Orta - Güçlenen"
    else:
        potansiyel = "Temel / Gelişime Açık"

    beceri_boyutlari = [
        {
            "ad": "Sayısal Akıl Yürütme (Matematik & Fen)",
            "skor": sayisal_skor,
            "durum": "Güçlü" if sayisal_skor >= 70 else ("Gelişmeli" if sayisal_skor >= 45 else "Kritik Açık"),
            "renk": "#10b981" if sayisal_skor >= 70 else ("#f59e0b" if sayisal_skor >= 45 else "#ef4444"),
            "aciklama": "Fen Lisesi ve Sayısal Proje Anadolu liselerine girişte belirleyici beceri.",
        },
        {
            "ad": "Sözel Anlama & Muhakeme (Türkçe, İnkılap, Din)",
            "skor": sozel_skor,
            "durum": "Güçlü" if sozel_skor >= 70 else ("Gelişmeli" if sozel_skor >= 45 else "Kritik Açık"),
            "renk": "#10b981" if sozel_skor >= 70 else ("#f59e0b" if sozel_skor >= 45 else "#ef4444"),
            "aciklama": "Paragraf hızı, yorumlama ve Sosyal Bilimler / Anadolu lisesi uyumu.",
        },
        {
            "ad": "Yabancı Dil Becerisi (İngilizce)",
            "skor": dil_skor,
            "durum": "Güçlü" if dil_skor >= 70 else ("Gelişmeli" if dil_skor >= 45 else "Kritik Açık"),
            "renk": "#10b981" if dil_skor >= 70 else ("#f59e0b" if dil_skor >= 45 else "#ef4444"),
            "aciklama": "Hazırlık sınıfı olan Anadolu ve proje liselerinde avantaj sağlar.",
        },
        {
            "ad": "Sınav İstikrarı & Yanlış Yönetimi",
            "skor": istikrar_skor,
            "durum": "Güçlü" if istikrar_skor >= 70 else ("Gelişmeli" if istikrar_skor >= 45 else "Kritik Açık"),
            "renk": "#10b981" if istikrar_skor >= 70 else ("#f59e0b" if istikrar_skor >= 45 else "#ef4444"),
            "aciklama": "3 yanlışın 1 doğruyu götürdüğü LGS'de gereksiz hata kaybını kontrol becerisi.",
        },
    ]

    sirali_dersler = sorted(ders_ozetleri.values(), key=lambda x: x["basari_yuzde"])
    eksik_dersler = [d for d in sirali_dersler if d["basari_yuzde"] < 65.0] or sirali_dersler[:2]

    lise_yonlendirmesi = _lise_yonelimlerini_hesapla(
        son_puan=son_puan,
        tam_caba_puan=tam_caba_puan,
        obp=obp,
        sayisal_skor=sayisal_skor,
        sozel_skor=sozel_skor,
        dil_skor=dil_skor,
        eksik_dersler=eksik_dersler,
        istikrar_skor=istikrar_skor,
    )

    projeksiyon = nitelikli_lise_projeksiyon_hesapla(
        {
            "lgs_net": son_net,
            "calculated_placement_score": son_puan,
            "yuzdelik_dilim": son_dilim,
            "obp_puani": obp,
            "zayif_dersler": son_deneme.get("zayif_dersler"),
        },
        obp_override=obp,
    )

    # Sınav stres yönetimi ve yanlış kontrolü yardımcı fonksiyonu (Öğrenci Paneli ile paylaşılır)
    stres_ve_yanlis_kontrol = stres_ve_yanlis_kontrol_olustur(yanlis_orani, ogrenci_turu="LGS")

    # Beceri edinim yol haritası (Stres ve yanlış kontrolü öğrenci paneline taşındığı için 3 net eylem adımı)
    en_zayif_boyut = min(beceri_boyutlari, key=lambda b: b["skor"])
    ilk_eksik_ders = eksik_dersler[0]["ders_adi"] if eksik_dersler else "Matematik"
    konu_ornekleri = ", ".join(
        f"{k['ders_adi']}: {k['konu_adi']}" for k in eksik_konular[:3]
    ) or (son_deneme.get("zayif_dersler") or f"{ilk_eksik_ders} temel kazanımları")

    edinim_adimlari = [
        f"Öncelikli Beceri Açığı ({en_zayif_boyut['ad']}): Haftalık planda ilk 2 günü {ilk_eksik_ders} kazanım tekrarlarına ve süreli branş pratiklerine ayır.",
        f"Konu Eksiklerini Kapatma: {konu_ornekleri} başlıklarında Konu Tekrarı ve kazanım → yeni nesil geçiş testleri çöz.",
        f"Lise Yönlendirme Aksiyonu: '{lise_yonlendirmesi['birincil']['baslik']}' hedefi doğrultusunda 1–10 tercih robotu ile LGS puanlı Nitelikli MTAL / OBP planını birlikte kilitle.",
    ]

    # DB'deki skill_gaps geçmişinde LGS kaydı yoksa veya yenileme istendiyse kaydet
    mevcut_kayitlar = _skill_gaps_getir(ogrenci_id)
    lgs_kayit_var = any("[LGS]" in str(k[4] or "") or "LGS" in str(k[1] or "").upper() for k in mevcut_kayitlar)
    if yeniden_hesapla or not lgs_kayit_var:
        lgs_alan_etiket = f"LGS • {lise_yonlendirmesi['birincil']['baslik'][:70]}"
        skill_gaps_birlesik_kaydet(
            ogrenci_id=ogrenci_id,
            alan_adi=lgs_alan_etiket,
            test_puani=beceri_ort,
        )
        mevcut_kayitlar = _skill_gaps_getir(ogrenci_id)

    return {
        "veri_var_mi": True,
        "ogrenci_id": ogrenci_id,
        "ogrenci_ozet": ogrenci_ozet,
        "deneme_sayisi": len(denemeler),
        "son_deneme": son_deneme,
        "son_puan": round(son_puan, 2),
        "son_net": round(son_net, 2),
        "son_dilim": round(son_dilim, 2),
        "obp": obp,
        "kisa_vade_puan": kisa_vade_puan,
        "tam_caba_puan": tam_caba_puan,
        "birlesik_skor": birlesik_skor,
        "potansiyel": potansiyel,
        "beceri_boyutlari": beceri_boyutlari,
        "ders_ozetleri": sirali_dersler,
        "eksik_konular": eksik_konular,
        "lise_yonlendirmesi": lise_yonlendirmesi,
        "projeksiyon": projeksiyon,
        "stres_ve_yanlis_kontrol": stres_ve_yanlis_kontrol,
        "edinim_adimlari": edinim_adimlari,
        "gecmis_kayitlar": mevcut_kayitlar,
    }
