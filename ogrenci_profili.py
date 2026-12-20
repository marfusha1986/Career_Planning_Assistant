from datetime import datetime
import math
from flask import Blueprint, render_template, redirect, url_for, flash, request

from database import get_db_connection
from fonk import (
    _float_veya_none,
    _lgs_net_ten_puan_ve_dilim,
    _yks_puan_ten_dilim,
    konu_eksiklerini_getir,
)
from ogrenci_coz import ogrenci_ozet_bilgisi_getir, ogrenci_turunu_getir
from rehber_yonetimi import aktif_ogrenci_id_coz

ogrenci_profili_bp = Blueprint("ogrenci_profili_bp", __name__)

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'


def _tarih_str(val):
    if not val:
        return "-"
    if isinstance(val, datetime):
        return val.strftime("%d.%m.%Y")
    return str(val)[:10]


def _puan_tahmin_et(sinav_turu, calc_score, total_net, tyt_net, ayt_net, lgs_net):
    tur = (sinav_turu or "").strip().upper()
    if calc_score is not None:
        return round(float(calc_score), 2)
    if tur == "LGS" and lgs_net is not None:
        puan, _ = _lgs_net_ten_puan_ve_dilim(lgs_net)
        if puan is not None:
            return puan
    t_net = float(tyt_net or 0.0)
    a_net = float(ayt_net or 0.0)
    tot = float(total_net if total_net is not None else (t_net + a_net))
    # YKS/ARA tahmini ham yerleştirme skalası (100 - 500)
    oran = max(0.0, min(1.0, tot / 160.0))
    return round(100.0 + (oran * 400.0), 2)


def _ana_net_coz(sinav_turu, total_net, tyt_net, ayt_net, lgs_net):
    tur = (sinav_turu or "").strip().upper()
    if tur == "LGS":
        if lgs_net is not None:
            return round(float(lgs_net), 2)
        if total_net is not None:
            return round(float(total_net), 2)
        return 0.0
    if total_net is not None:
        return round(float(total_net), 2)
    return round(float(tyt_net or 0.0) + float(ayt_net or 0.0), 2)


def _lineer_egim_hesapla(degerler):
    n = len(degerler)
    if n < 2:
        return 0.0
    ort_x = (n - 1) / 2.0
    ort_y = sum(degerler) / n
    pay = sum((i - ort_x) * (y - ort_y) for i, y in enumerate(degerler))
    payda = sum((i - ort_x) ** 2 for i in range(n))
    if payda == 0:
        return 0.0
    return round(pay / payda, 3)


def _standart_sapma(degerler):
    n = len(degerler)
    if n < 2:
        return 0.0
    ort = sum(degerler) / n
    varyans = sum((y - ort) ** 2 for y in degerler) / n
    return round(math.sqrt(varyans), 2)


def _ogrenci_verilerini_yukle(ogrenci_id):
    connection = None
    cursor = None
    denemeler = []
    ders_satirlari = []
    telafi_ozet = {"toplam_soru": 0, "son_calisma": None, "calisilan_konu_sayisi": 0}
    kariyer_ozeti = None

    try:
        connection = get_db_connection()
        if not connection:
            return denemeler, ders_satirlari, telafi_ozet, kariyer_ozeti
        cursor = connection.cursor()

        cursor.execute(
            f"""
            SELECT score_id, sinav_turu, deneme_adi, tyt_net, ayt_net, lgs_net,
                   total_net, calculated_placement_score, obp_puani, yuzdelik_dilim,
                   zayif_dersler, toplam_soru, toplam_dogru, toplam_yanlis, toplam_bos,
                   created_at
            FROM {SCHEMA}.exam_scores
            WHERE ogrenci_id = :1
            ORDER BY score_id ASC
            """,
            (int(ogrenci_id),),
        )
        for idx, r in enumerate(cursor.fetchall(), start=1):
            sinav_turu = (r[1] or "YKS").strip().upper()
            tyt_net = _float_veya_none(r[3])
            ayt_net = _float_veya_none(r[4])
            lgs_net = _float_veya_none(r[5])
            total_net = _float_veya_none(r[6])
            calc_score = _float_veya_none(r[7])
            puan = _puan_tahmin_et(sinav_turu, calc_score, total_net, tyt_net, ayt_net, lgs_net)
            ana_net = _ana_net_coz(sinav_turu, total_net, tyt_net, ayt_net, lgs_net)
            dilim = _float_veya_none(r[9])
            if dilim is None and puan is not None:
                if sinav_turu == "LGS":
                    _, dilim = _lgs_net_ten_puan_ve_dilim(ana_net)
                else:
                    dilim = _yks_puan_ten_dilim(puan)

            denemeler.append(
                {
                    "sira": idx,
                    "score_id": int(r[0]),
                    "sinav_turu": sinav_turu,
                    "deneme_adi": r[2] or f"Deneme {idx}",
                    "tyt_net": tyt_net,
                    "ayt_net": ayt_net,
                    "lgs_net": lgs_net,
                    "ana_net": ana_net,
                    "puan": puan,
                    "obp_puani": _float_veya_none(r[8]),
                    "yuzdelik_dilim": dilim,
                    "zayif_dersler": r[10] or "",
                    "toplam_soru": int(r[11] or 0),
                    "toplam_dogru": float(r[12] or 0),
                    "toplam_yanlis": float(r[13] or 0),
                    "toplam_bos": float(r[14] or 0),
                    "tarih": _tarih_str(r[15]),
                }
            )

        cursor.execute(
            f"""
            SELECT s.score_id, e.deneme_adi, s.oturum, s.ders_adi,
                   s.dogru_sayisi, s.yanlis_sayisi, NVL(s.bos_sayisi, 0), s.ders_neti
            FROM {SCHEMA}.exam_score_subjects s
            JOIN {SCHEMA}.exam_scores e ON e.score_id = s.score_id
            WHERE e.ogrenci_id = :1
            ORDER BY s.score_id ASC, s.detail_id ASC
            """,
            (int(ogrenci_id),),
        )
        for r in cursor.fetchall():
            ders_satirlari.append(
                {
                    "score_id": int(r[0]),
                    "deneme_adi": r[1] or "",
                    "oturum": (r[2] or "").strip().upper(),
                    "ders_adi": (r[3] or "").strip(),
                    "dogru": float(r[4] or 0),
                    "yanlis": float(r[5] or 0),
                    "bos": float(r[6] or 0),
                    "net": round(float(r[7] or 0), 2),
                }
            )

        try:
            cursor.execute(
                f"""
                SELECT COUNT(*), MAX(olusturma_tarihi), COUNT(DISTINCT konu_adi)
                FROM {SCHEMA}.ogrenci_soru_gecmisi
                WHERE ogrenci_id = :1
                """,
                (int(ogrenci_id),),
            )
            tr = cursor.fetchone()
            if tr:
                telafi_ozet = {
                    "toplam_soru": int(tr[0] or 0),
                    "son_calisma": _tarih_str(tr[1]) if tr[1] else None,
                    "calisilan_konu_sayisi": int(tr[2] or 0),
                }
        except Exception:
            pass

        try:
            cursor.execute(
                f"""
                SELECT category_name, score_percentage, ilgi_kariyeri
                FROM {SCHEMA}.user_test_results
                WHERE ogrenci_id = :1
                ORDER BY score_percentage DESC
                FETCH FIRST 1 ROWS ONLY
                """,
                (int(ogrenci_id),),
            )
            kr = cursor.fetchone()
            if kr:
                kariyer_ozeti = {
                    "kategori": kr[0],
                    "yuzde": float(kr[1] or 0),
                    "ilgi": kr[2] or "",
                }
        except Exception:
            pass

    except Exception as e:
        print(f"⚠️ ogrenci_profili veri yükleme hatası: {e}")
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

    return denemeler, ders_satirlari, telafi_ozet, kariyer_ozeti


def _ogrenci_cozumlerini_yukle(ogrenci_id):
    """Öğrenci portalında çözülen interaktif deneme ve konu testlerini döndürür."""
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
            f"""
            SELECT cozum_id, cozum_turu, baslik, sinav_turu, ders_adi, konu_adi,
                   toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                   net_sayisi, basari_yuzde, puan, yuzdelik_dilim, created_at
            FROM {SCHEMA}.ogrenci_cozum_kayitlari
            WHERE ogrenci_id = :1
            ORDER BY cozum_id DESC
            FETCH FIRST 30 ROWS ONLY
            """,
            (int(ogrenci_id),),
        )
        sonuc = []
        for r in cursor.fetchall():
            sonuc.append(
                {
                    "cozum_id": int(r[0]),
                    "cozum_turu": r[1],
                    "baslik": r[2],
                    "sinav_turu": r[3],
                    "ders_adi": r[4],
                    "konu_adi": r[5],
                    "toplam_soru": int(r[6] or 0),
                    "dogru": int(r[7] or 0),
                    "yanlis": int(r[8] or 0),
                    "bos": int(r[9] or 0),
                    "net": round(float(r[10] or 0), 2),
                    "basari_yuzde": round(float(r[11] or 0), 1),
                    "puan": round(float(r[12]), 2) if r[12] is not None else None,
                    "dilim": round(float(r[13]), 2) if r[13] is not None else None,
                    "tarih": _tarih_str(r[14]) if r[14] else "",
                }
            )
        return sonuc
    except Exception:
        return []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def _ders_trendlerini_hesapla(ders_satirlari, denemeler):
    """Her ders için ilk-son net değişimi, eğim ve yanlış oranını hesaplar."""
    gruplar = {}
    for row in ders_satirlari:
        anahtar = (row["oturum"], row["ders_adi"])
        gruplar.setdefault(anahtar, []).append(row)

    ders_analizleri = []
    for (oturum, ders_adi), kayitlar in gruplar.items():
        netler = [k["net"] for k in kayitlar]
        ilk_net = netler[0]
        son_net = netler[-1]
        degisim = round(son_net - ilk_net, 2)
        ort_net = round(sum(netler) / len(netler), 2)
        egim = _lineer_egim_hesapla(netler)
        top_d = sum(k["dogru"] for k in kayitlar)
        top_y = sum(k["yanlis"] for k in kayitlar)
        cevaplanan = top_d + top_y
        yanlis_orani = round((top_y / cevaplanan) * 100.0, 1) if cevaplanan > 0 else 0.0
        isabet_orani = round((top_d / cevaplanan) * 100.0, 1) if cevaplanan > 0 else 0.0

        if len(netler) < 2:
            durum = "Tek Ölçüm"
            renk = "notr"
        elif egim >= 0.4 or degisim >= 1.5:
            durum = "Yükselişte"
            renk = "yukselis"
        elif egim <= -0.4 or degisim <= -1.5:
            durum = "Düşüşte"
            renk = "dusus"
        else:
            durum = "Sabit / Durgun"
            renk = "durgun"

        ders_analizleri.append(
            {
                "oturum": oturum,
                "ders_adi": ders_adi,
                "deneme_sayisi": len(netler),
                "ilk_net": ilk_net,
                "son_net": son_net,
                "en_yuksek_net": max(netler),
                "ort_net": ort_net,
                "degisim": degisim,
                "egim": egim,
                "isabet_orani": isabet_orani,
                "yanlis_orani": yanlis_orani,
                "durum": durum,
                "renk": renk,
            }
        )

    ders_analizleri.sort(key=lambda x: (-x["degisim"], -x["son_net"]))
    return ders_analizleri


def _kronik_konulari_analiz_et(konu_kayitlari):
    """Birden fazla denemede tekrarlanan veya çözülen konuları ayırır."""
    konu_haritasi = {}
    for k in konu_kayitlari:
        anahtar = (k.get("ders_adi") or "", k.get("konu_adi") or "")
        konu_haritasi.setdefault(anahtar, []).append(k)

    kronik = []
    duzelen = []
    for (ders, konu), kayitlar in konu_haritasi.items():
        if not konu:
            continue
        # konu_eksiklerini_getir score_id DESC sırasıyla döner -> ters çevirip kronolojik yap
        kronolojik = list(reversed(kayitlar))
        eksik_sayisi = sum(1 for x in kronolojik if x.get("eksik_durumu") != "IYI")
        son_durum = kronolojik[-1].get("eksik_durumu")
        top_yanlis = sum(float(x.get("yanlis") or 0) for x in kronolojik)
        top_bos = sum(float(x.get("bos") or 0) for x in kronolojik)
        veri = {
            "ders_adi": ders,
            "konu_adi": konu,
            "tekrar_sayisi": len(kronolojik),
            "eksik_sayisi": eksik_sayisi,
            "toplam_yanlis": round(top_yanlis, 1),
            "toplam_bos": round(top_bos, 1),
            "son_durum": son_durum,
        }
        if eksik_sayisi >= 2 or (eksik_sayisi >= 1 and son_durum != "IYI"):
            kronik.append(veri)
        elif son_durum == "IYI" and any(x.get("eksik_durumu") != "IYI" for x in kronolojik[:-1]):
            duzelen.append(veri)

    kronik.sort(key=lambda x: (-x["eksik_sayisi"], -x["toplam_yanlis"], -x["toplam_bos"]))
    return kronik, duzelen


def interaktif_cozum_grafik_hazirla(cozumler):
    """Öğrencinin çözdüğü interaktif deneme ve konu testleri için SVG çubuk grafik verisi üretir."""
    if not cozumler:
        return None
    # Liste cozum_id DESC geldiğinden kronolojik sıraya (eski -> yeni) çevir, en fazla son 10 kayıt
    kronolojik = list(reversed(cozumler[:10]))
    w, h = 680, 220
    pad_l, pad_r, pad_t, pad_b = 42, 18, 22, 46
    ic_w = w - pad_l - pad_r
    ic_h = h - pad_t - pad_b
    n = len(kronolojik)
    slot_w = ic_w / max(1, n)
    bar_w = max(18.0, min(52.0, slot_w * 0.56))

    barlar = []
    for i, c in enumerate(kronolojik):
        basari = max(0.0, min(100.0, float(c.get("basari_yuzde") or 0.0)))
        bar_h = max(3.0, (basari / 100.0) * ic_h)
        cx = pad_l + (i + 0.5) * slot_w
        x = round(cx - bar_w / 2.0, 1)
        y = round(pad_t + ic_h - bar_h, 1)
        if basari >= 70.0:
            renk = "#0f9d58"
        elif basari >= 45.0:
            renk = "#d97706"
        else:
            renk = "#dc2626"
        ham_ad = str(c.get("baslik") or "Test")
        kisa_ad = (ham_ad[:11] + "…") if len(ham_ad) > 12 else ham_ad
        barlar.append(
            {
                "x": x,
                "y": y,
                "cx": round(cx, 1),
                "bar_w": round(bar_w, 1),
                "bar_h": round(bar_h, 1),
                "basari": round(basari, 1),
                "net": c.get("net", 0),
                "puan": c.get("puan"),
                "tur": c.get("cozum_turu", "DENEME"),
                "kisa_ad": kisa_ad,
                "renk": renk,
            }
        )

    yatay_izgiler = []
    for val in (0, 25, 50, 75, 100):
        y = round(pad_t + ic_h - (val / 100.0) * ic_h, 1)
        yatay_izgiler.append({"y": y, "val": f"%{val}"})

    return {
        "width": w,
        "height": h,
        "pad_l": pad_l,
        "pad_r": pad_r,
        "pad_t": pad_t,
        "pad_b": pad_b,
        "taban_y": round(pad_t + ic_h, 1),
        "barlar": barlar,
        "yatay_izgiler": yatay_izgiler,
    }


def _svg_grafik_verisi_hazirla(denemeler):
    """Inline SVG line chart koordinatlarını saf Python'da üretir."""
    if not denemeler:
        return None
    w, h = 680, 210
    pad_l, pad_r, pad_t, pad_b = 46, 24, 22, 34
    ic_w = w - pad_l - pad_r
    ic_h = h - pad_t - pad_b

    netler = [d["ana_net"] for d in denemeler]
    min_y = max(0.0, min(netler) - 5.0)
    max_y = max(netler) + 5.0
    if max_y - min_y < 10.0:
        max_y = min_y + 10.0

    n = len(denemeler)
    noktalar = []
    for i, d in enumerate(denemeler):
        x = pad_l + (ic_w / 2.0 if n == 1 else (i / (n - 1)) * ic_w)
        oran = (d["ana_net"] - min_y) / (max_y - min_y)
        y = pad_t + ic_h - (oran * ic_h)
        noktalar.append(
            {
                "x": round(x, 1),
                "y": round(y, 1),
                "net": d["ana_net"],
                "puan": d["puan"],
                "etiket": d["deneme_adi"][:18],
                "tarih": d["tarih"],
            }
        )

    polyline_pts = " ".join(f"{p['x']},{p['y']}" for p in noktalar)
    area_pts = f"{noktalar[0]['x']},{pad_t + ic_h} {polyline_pts} {noktalar[-1]['x']},{pad_t + ic_h}"

    yatay_izgiler = []
    for k in range(5):
        oran = k / 4.0
        val = round(min_y + oran * (max_y - min_y), 1)
        y = round(pad_t + ic_h - (oran * ic_h), 1)
        yatay_izgiler.append({"y": y, "val": val})

    return {
        "width": w,
        "height": h,
        "pad_l": pad_l,
        "pad_r": pad_r,
        "pad_t": pad_t,
        "pad_b": pad_b,
        "noktalar": noktalar,
        "polyline": polyline_pts,
        "area": area_pts,
        "yatay_izgiler": yatay_izgiler,
    }


def ogrenci_profil_analizi_olustur(
    ogrenci_id,
    denemeler_override=None,
    ders_satirlari_override=None,
    konu_kayitlari_override=None,
    telafi_ozet_override=None,
    kariyer_ozeti_override=None,
    ogrenci_turu_override=None,
    ogrenci_cozumleri_override=None,
):
    """
    Öğrencinin tüm denemeleri, ders/konu netleri ve soru telafi geçmişi üzerinden
    kat ettiği yolu, yükseliş/düşüş yönünü, çaba-verim teşhisini ("yapabilir mi / boşa mı kürek çekiyor")
    ve gelecek projeksiyonunu hesaplar.
    """
    if denemeler_override is not None:
        denemeler = list(denemeler_override)
        ders_satirlari = list(ders_satirlari_override or [])
        konu_kayitlari = list(konu_kayitlari_override or [])
        telafi_ozet = dict(telafi_ozet_override or {"toplam_soru": 0, "son_calisma": None, "calisilan_konu_sayisi": 0})
        kariyer_ozeti = kariyer_ozeti_override
        ogrenci_cozumleri = list(ogrenci_cozumleri_override or [])
    else:
        denemeler, ders_satirlari, telafi_ozet, kariyer_ozeti = _ogrenci_verilerini_yukle(ogrenci_id)
        konu_kayitlari = konu_eksiklerini_getir(ogrenci_id) if ogrenci_id else []
        ogrenci_cozumleri = list(ogrenci_cozumleri_override) if ogrenci_cozumleri_override is not None else _ogrenci_cozumlerini_yukle(ogrenci_id)

    ogrenci_ozet = ogrenci_ozet_bilgisi_getir(ogrenci_id) if ogrenci_id else None
    ogrenci_turu = (
        ogrenci_turu_override
        or (ogrenci_ozet.get("ogrenci_turu") if ogrenci_ozet else None)
        or (denemeler[-1]["sinav_turu"] if denemeler else None)
        or (ogrenci_turunu_getir(ogrenci_id) if ogrenci_id else "YKS")
        or "YKS"
    ).upper()

    maks_net = 90.0 if ogrenci_turu == "LGS" else 200.0
    n = len(denemeler)
    ders_trendleri = _ders_trendlerini_hesapla(ders_satirlari, denemeler)
    kronik_konular, duzelen_konular = _kronik_konulari_analiz_et(konu_kayitlari)
    grafik = _svg_grafik_verisi_hazirla(denemeler)

    if n == 0:
        return {
            "veri_var_mi": False,
            "deneme_sayisi": 0,
            "ogrenci_turu": ogrenci_turu,
            "ogrenci_ozet": ogrenci_ozet,
            "denemeler": [],
            "ders_trendleri": [],
            "kronik_konular": [],
            "duzelen_konular": [],
            "telafi_ozet": telafi_ozet,
            "kariyer_ozeti": kariyer_ozeti,
            "ogrenci_cozumleri": ogrenci_cozumleri,
            "interaktif_grafik": interaktif_cozum_grafik_hazirla(ogrenci_cozumleri),
            "grafik": None,
            "yol_ozeti": {
                "baslik": "Henüz Deneme Kaydı Bulunmuyor",
                "aciklama": "Öğrencinin gelişim eğrisini, yükseliş/düşüş yönünü ve potansiyel analizini oluşturmak için en az 1–2 deneme sonucu girin.",
            },
            "trend": {
                "kod": "VERI_YOK",
                "etiket": "Veri Bekleniyor",
                "renk": "notr",
                "egim_net": 0.0,
                "egim_puan": 0.0,
                "std_net": 0.0,
                "aciklama": "Deneme kayıtları eklendikçe otomatik trend analizi hesaplanır.",
            },
            "caba_teshisi": {
                "kod": "VERI_YOK",
                "baslik": "Analiz İçin Deneme Girişi Bekleniyor",
                "renk": "notr",
                "puan": 0,
                "ozet": "Denemeler girildikten sonra öğrencinin emeğinin karşılık verip vermediği teşhis edilir.",
                "nedenler": [],
                "tavsiye": "Önce Deneme Girişi sayfasından mevcut deneme sonuçlarını ekleyin.",
            },
            "beklenti": {
                "kisa_vade_baslik": "Başlangıç Verisi Yok",
                "kisa_vade_aciklama": "İlk deneme sonrası başlangıç profili oluşacaktır.",
                "hedef_bandi": "-",
                "eylem_adimlari": [
                    {"metin": "Deneme Girişi sayfasından en az 2 deneme kaydedin.", "url": f"/exam_score?ogrenci_id={ogrenci_id or 1}"},
                ],
            },
        }

    netler = [d["ana_net"] for d in denemeler]
    puanlar = [d["puan"] for d in denemeler]
    ilk = denemeler[0]
    son = denemeler[-1]

    net_farki = round(son["ana_net"] - ilk["ana_net"], 2)
    puan_farki = round(son["puan"] - ilk["puan"], 2)
    son_iki_net_fark = round(son["ana_net"] - denemeler[-2]["ana_net"], 2) if n >= 2 else 0.0
    son_iki_puan_fark = round(son["puan"] - denemeler[-2]["puan"], 2) if n >= 2 else 0.0

    ort_net = round(sum(netler) / n, 2)
    ort_puan = round(sum(puanlar) / n, 2)
    en_yuksek_net = max(netler)
    en_dusuk_net = min(netler)
    en_yuksek_puan = max(puanlar)
    en_dusuk_puan = min(puanlar)

    yari = max(1, n // 2)
    ilk_yari_ort = round(sum(netler[:yari]) / len(netler[:yari]), 2)
    son_yari_ort = round(sum(netler[-yari:]) / len(netler[-yari:]), 2)
    yari_fark = round(son_yari_ort - ilk_yari_ort, 2)

    egim_net = _lineer_egim_hesapla(netler)
    egim_puan = _lineer_egim_hesapla(puanlar)
    std_net = _standart_sapma(netler)

    # Toplam yanlış oranı (hatalı/boş strateji tespiti için)
    top_d = sum(d["toplam_dogru"] for d in denemeler)
    top_y = sum(d["toplam_yanlis"] for d in denemeler)
    if (top_d + top_y) == 0 and ders_satirlari:
        top_d = sum(s["dogru"] for s in ders_satirlari)
        top_y = sum(s["yanlis"] for s in ders_satirlari)
    genel_yanlis_orani = round((top_y / (top_d + top_y)) * 100.0, 1) if (top_d + top_y) > 0 else 0.0

    # 1. Trend sınıflandırması (Yükseliş mi, Düşüş mü, Durgun mu?)
    if n == 1:
        trend_kod = "TEK_DENEME"
        trend_etiket = "Başlangıç Ölçümü (1 Deneme)"
        trend_renk = "notr"
        trend_aciklama = (
            f"Şu ana kadar 1 deneme girildiği için ({son['ana_net']} net / {son['puan']} puan) "
            f"başlangıç seviyesi belirlendi. Yükseliş veya düşüş trendi için en az 2. deneme girişi gerekir."
        )
    elif egim_net >= 1.5 or (net_farki >= 5.0 and yari_fark >= 3.0):
        trend_kod = "GUCLU_YUKSELIS"
        trend_etiket = "Güçlü Yükseliş Trendi"
        trend_renk = "yukselis"
        trend_aciklama = (
            f"İlk denemeden son denemeye {net_farki:+.2f} net ({puan_farki:+.2f} puan) sıçrama var. "
            f"Deneme başına ortalama {egim_net:+.2f} net artış ivmesi yakalanmış durumda."
        )
    elif egim_net >= 0.35 or (net_farki >= 1.5 and yari_fark > 0):
        trend_kod = "YUKSELIS"
        trend_etiket = "Yükseliş Trendi"
        trend_renk = "yukselis"
        trend_aciklama = (
            f"Öğrenci istikrarlı biçimde yukarı yönlü ilerliyor ({net_farki:+.2f} net / {puan_farki:+.2f} puan). "
            f"Son yarı ortalaması ilk yarıdan {yari_fark:+.2f} net daha yüksek."
        )
    elif egim_net <= -1.2 or (net_farki <= -4.0 and yari_fark <= -2.0):
        trend_kod = "BELIRGIN_DUSUS"
        trend_etiket = "Belirgin Düşüş Trendi"
        trend_renk = "dusus"
        trend_aciklama = (
            f"İlk denemeden bu yana {net_farki:.2f} net ({puan_farki:.2f} puan) gerileme görünüyor. "
            f"Deneme başına ortalama {egim_net:.2f} net kayıp yaşanıyor."
        )
    elif egim_net <= -0.35 or (net_farki <= -1.5 and yari_fark < 0):
        trend_kod = "HAFIF_DUSUS"
        trend_etiket = "Düşüş Eğilimi"
        trend_renk = "dusus"
        trend_aciklama = (
            f"Son denemelerde aşağı yönlü bir kırılma var ({net_farki:.2f} net, son iki deneme farkı {son_iki_net_fark:+.2f} net)."
        )
    elif std_net >= 6.0 and abs(egim_net) < 0.35:
        trend_kod = "DALGALI"
        trend_etiket = "Dalgalı / İstikrarsız Seyir"
        trend_renk = "uyari"
        trend_aciklama = (
            f"Netler {en_dusuk_net} ile {en_yuksek_net} arasında geniş bir bantta gidip geliyor (sapma: ±{std_net}). "
            f"Belirli denemelerde potansiyel ortaya çıksa da kalıcı oturma henüz yok."
        )
    else:
        trend_kod = "DURGUN"
        trend_etiket = "Platoda / Sabit Seyir"
        trend_renk = "durgun"
        trend_aciklama = (
            f"{n} denemedir netler {ort_net} civarında yatay seyrediyor (değişim: {net_farki:+.2f} net). "
            f"Çalışma yoğunluğu deneme netine henüz sıçrama olarak yansımıyor."
        )

    # 2. Çabalarsa Yapabilir mi Yoksa Boşa mı Kürek Çekiyor?
    nedenler = []
    yukselis_dersleri = [d for d in ders_trendleri if d["durum"] == "Yükselişte"]
    dusus_dersleri = [d for d in ders_trendleri if d["durum"] == "Düşüşte"]

    if n < 2:
        caba_kod = "ERKEN_ASAMA"
        caba_baslik = "Başlangıç Aşaması — 2. Deneme Sonrası Netleşir"
        caba_renk = "notr"
        caba_skor = 50
        caba_ozet = (
            "Tek deneme ile çabanın karşılık verip vermediği kesin söylenemez. "
            "Ancak ilk yanlışlar üzerinden konu tekrarı yapılıp 2. ve 3. deneme girildiğinde yükseliş hızı netleşir."
        )
        if genel_yanlis_orani >= 35:
            nedenler.append(f"İlk denemede yanlış oranı yüksek (%{genel_yanlis_orani}); emin olunmayan soruları boş bırakmak hemen net kazandırır.")
        caba_tavsiye = "Eksik konular için Konu Tekrarı PDF'lerini çalışıp 1–2 hafta sonra yeni deneme ekleyin."
    else:
        # Puan bazlı verim değerlendirmesi (0-100)
        caba_skor = 55
        if trend_kod in ("GUCLU_YUKSELIS", "YUKSELIS"):
            caba_skor += 25
            nedenler.append(f"Denemeler arası net eğilimi pozitif ({egim_net:+.2f} net/deneme): harcanan emek doğrudan nete dönüşüyor.")
        elif trend_kod in ("DURGUN", "DALGALI"):
            caba_skor -= 15
            nedenler.append(f"{n} deneme girilmesine rağmen ortalama net yerinde sayıyor veya dalgalanıyor (yarı farkı: {yari_fark:+.2f} net).")
        else:
            caba_skor -= 28
            nedenler.append(f"Deneme sayısı artmasına rağmen eğri aşağı dönmüş ({net_farki:.2f} net, eğim {egim_net:.2f}).")

        if yukselis_dersleri:
            caba_skor += 8
            ornekler = ", ".join(d["ders_adi"] for d in yukselis_dersleri[:3])
            nedenler.append(f"Yükselen dersler var ({ornekler}); doğru çalışıldığında net artırabildiği kanıtlanmış.")
        if dusus_dersleri:
            caba_skor -= 8
            ornekler = ", ".join(d["ders_adi"] for d in dusus_dersleri[:3])
            nedenler.append(f"Gerileyen dersler dikkat çekiyor ({ornekler}); bu derslerde konu veya tekrar açığı büyüyor.")

        if en_yuksek_net - son["ana_net"] >= 4.0 and en_yuksek_net > ilk["ana_net"]:
            caba_skor += 7
            nedenler.append(f"Daha önce {en_yuksek_net} neti görmüş olması gerçek tavan potansiyelinin mevcut düzeyin üzerinde olduğunu gösteriyor.")

        kronik_tekrar_sayisi = sum(1 for k in kronik_konular if k["eksik_sayisi"] >= 2)
        if kronik_tekrar_sayisi >= 2:
            caba_skor -= 12
            tekrar_adlari = ", ".join(f"{k['ders_adi']} ({k['konu_adi']})" for k in kronik_konular[:2])
            nedenler.append(f"Aynı konu eksikleri üst üste tekrarlanıyor: {tekrar_adlari}. Konu kapanmadan yeni deneme çözmek verimi düşürüyor.")
        if duzelen_konular:
            caba_skor += 8
            nedenler.append(f"Daha önce eksik çıkan {len(duzelen_konular)} konu sonraki denemelerde İYİ seviyesine taşınmış.")

        if genel_yanlis_orani >= 35.0:
            caba_skor -= 12
            nedenler.append(f"Cevaplanan soruların %{genel_yanlis_orani}'i yanlış: tahmin/acelecilik nedeniyle doğru netler eriyor.")

        if telafi_ozet["toplam_soru"] >= 10:
            caba_skor += 7
            nedenler.append(f"Sistemde {telafi_ozet['toplam_soru']} adet telafi/pekiştirme sorusu üretilmiş ve çalışılmış.")
        elif n >= 3 and trend_kod not in ("GUCLU_YUKSELIS", "YUKSELIS"):
            caba_skor -= 6
            nedenler.append("Deneme girişi yapılmasına rağmen eksik giderme soru/PDF çalışmalarına henüz hiç başlanmamış.")

        caba_skor = max(5, min(98, caba_skor))

        if caba_skor >= 68:
            caba_kod = "YAPABILIR"
            caba_baslik = "Çabalarsa Kesinlikle Yapabilir • Verimli Gelişim"
            caba_renk = "yukselis"
            caba_ozet = (
                "Öğrencinin emeği boşa gitmiyor; net grafiği veya ders içi sıçramalar çalışmanın karşılık verdiğini gösteriyor. "
                "Eksik kaldığı 1–2 derse odaklanırsa üst puan bandına rahatlıkla çıkabilir."
            )
            caba_tavsiye = "Mevcut çalışma temposunu koruyup sadece kronik yanlış gelen konulara kısa telafi PDF'i uygulayın."
        elif caba_skor >= 42:
            caba_kod = "KISMEN_VERIMSIZ"
            caba_baslik = "Çabalıyor Ama Yöntem Revizyonu Şart (Yapabilir, Ancak Aynı Yöntemle Zor)"
            caba_renk = "uyari"
            caba_ozet = (
                "Potansiyeli var ancak çalışmanın bir kısmı boşa gidiyor: ya aynı konular üst üste yanlış çıkıyor "
                "ya da yanlış/boş dengesi nedeniyle kazanılan doğrular götürülüyor. Çaba yönü düzeltilirse hızlı toparlanır."
            )
            caba_tavsiye = "Yeni deneme çözmeden önce kronik eksik konuları Konu Tekrarı PDF'inden kapatın ve yanlışları sıfırlayın."
        else:
            caba_kod = "BOSA_KUREK"
            caba_baslik = "Mevcut Yöntemle Boşa Kürek Çekiyor — Acil Strateji Değişikliği Gerekli"
            caba_renk = "dusus"
            caba_ozet = (
                f"Son {n} denemenin verisi, öğrencinin mevcut çalışma/çözüm tarzıyla ilerleyemediğini gösteriyor. "
                "Temel konu boşluklarını kapatmadan arka arkaya deneme girmek neti artırmıyor; aynı hatalar tekrarlanıyor. "
                "Ancak bu 'yapamaz' demek değil: yöntem değişirse (konu temeli + boş bırakma disiplini) tablo tersine dönebilir."
            )
            caba_tavsiye = "1 hafta boyunca deneme sayısını azaltıp tamamen temel konu anlatımı, çözümlü örnekler ve kolay-orta telafi testlerine geçin."

    # 3. Bu Öğrenciden Ne Beklenir? (Gerçekçi Projeksiyon)
    # Yanlış azaltma ve kronik konu kapatma kazancı
    yanlis_kaybi_telafi = round(min(12.0, (top_y / max(1, n)) * (0.33 if ogrenci_turu == "LGS" else 0.25) * 0.45), 1)
    kronik_kazanc = round(min(15.0, max(2.0, len(kronik_konular) * 1.4)), 1)
    if trend_kod in ("GUCLU_YUKSELIS", "YUKSELIS"):
        kisa_vade_net = min(maks_net, round(son["ana_net"] + max(2.0, egim_net * 3.0), 1))
    elif trend_kod in ("DURGUN", "DALGALI"):
        kisa_vade_net = min(maks_net, round(son["ana_net"] + max(1.0, yanlis_kaybi_telafi * 0.5), 1))
    else:
        # Düşüşteyse mevcut gidişatta önce düşüşü durdurma vs hafif kayıp riski
        kisa_vade_net = max(0.0, round(son["ana_net"] + egim_net * 2.0, 1))

    tam_caba_net = min(maks_net, round(max(son["ana_net"], en_yuksek_net) + yanlis_kaybi_telafi + kronik_kazanc, 1))

    if ogrenci_turu == "LGS":
        kisa_vade_puan, kisa_vade_dilim = _lgs_net_ten_puan_ve_dilim(kisa_vade_net)
        tam_caba_puan, tam_caba_dilim = _lgs_net_ten_puan_ve_dilim(tam_caba_net)
        if tam_caba_puan >= 420:
            hedef_ozet = f"Tam çaba ve konu telafisiyle 420+ puan (%7–10 dilim) nitelikli Anadolu/Fen lisesi bandına ulaşma potansiyeli var."
        elif tam_caba_puan >= 374:
            hedef_ozet = f"Düzenli eksik kapatma ile 374+ nitelikli lise sınırını zorlayabilir ({kisa_vade_puan} → {tam_caba_puan}); mevcut puanda OBP alternatifleri hazır tutulmalı."
        else:
            hedef_ozet = (
                f"Mevcut puan ({son['puan']}) ve kısa vadeli seyir ({kisa_vade_puan}) sınavlı nitelikli barajın altında; "
                f"yerleştirme güvencesi için OBP lise seçimi ön planda tutulmalı, tam çabayla {tam_caba_puan} bandı hedeflenmeli."
            )
    else:
        kisa_vade_puan = _puan_tahmin_et(ogrenci_turu, None, kisa_vade_net, None, None, None)
        tam_caba_puan = _puan_tahmin_et(ogrenci_turu, None, tam_caba_net, None, None, None)
        kisa_vade_dilim = _yks_puan_ten_dilim(kisa_vade_puan)
        tam_caba_dilim = _yks_puan_ten_dilim(tam_caba_puan)
        if tam_caba_puan >= 400:
            hedef_ozet = f"Eksik konular tamamlanırsa {tam_caba_puan} puan (~%{tam_caba_dilim} dilim) üst sıralama bölümleri beklenebilir."
        elif tam_caba_puan >= 300:
            hedef_ozet = f"Mevcut tempoda {kisa_vade_puan} puan bandı, hedefli konu çalışmasıyla {tam_caba_puan} puan (~%{tam_caba_dilim} dilim) beklenir."
        else:
            hedef_ozet = f"Önce TYT temel netlerini sabitlemek gerekiyor; yöntem düzeltilirse {kisa_vade_puan} → {tam_caba_puan} puan bandına taşınabilir."

    eylem_adimlari = [
        {
            "metin": "Kronik Eksikler İçin Konu Tekrarı & Çok Seviyeli Telafi PDF'i Üret",
            "url": f"/konu-calisma?ogrenci_id={ogrenci_id or 1}",
        },
        {
            "metin": "Haftalık Ders Programını (Soru Hedefi + 4 Deneme Günü) Uygula",
            "url": f"/ders_programi?ogrenci_id={ogrenci_id or 1}",
        },
    ]
    if ogrenci_turu == "LGS":
        eylem_adimlari.append(
            {
                "metin": "Son Sonuca Göre 1–10 Lise Tercih Sıralamasını Oluştur",
                "url": f"/tercih-listesi?ogrenci_id={ogrenci_id or 1}",
            }
        )
        if son["puan"] < 374.0:
            eylem_adimlari.append(
                {
                    "metin": "Mevcut Puan İçin OBP Lise Seçimini Planla (İlçe & Puan Sıralı)",
                    "url": f"/obp-liseler?ogrenci_id={ogrenci_id or 1}",
                }
            )
        else:
            eylem_adimlari.append(
                {
                    "metin": "Nitelikli Lise Projeksiyonunu Güncelle",
                    "url": f"/lise-secimi?ogrenci_id={ogrenci_id or 1}",
                }
            )
    elif ogrenci_turu == "ARA":
        eylem_adimlari.append(
            {
                "metin": "Ara Sınıf Bölüm & Alan Yönelimini İncele",
                "url": f"/ara-sinif-yonelim?ogrenci_id={ogrenci_id or 1}",
            }
        )
    else:
        eylem_adimlari.append(
            {
                "metin": "Meslek & Yetenek Uyumu Testi / Skill Gaps Analizi",
                "url": f"/skill-gaps?ogrenci_id={ogrenci_id or 1}",
            }
        )

    return {
        "veri_var_mi": True,
        "deneme_sayisi": n,
        "ogrenci_turu": ogrenci_turu,
        "ogrenci_ozet": ogrenci_ozet,
        "denemeler": denemeler,
        "ders_trendleri": ders_trendleri,
        "yukselis_dersleri": yukselis_dersleri,
        "dusus_dersleri": dusus_dersleri,
        "kronik_konular": kronik_konular,
        "duzelen_konular": duzelen_konular,
        "telafi_ozet": telafi_ozet,
        "kariyer_ozeti": kariyer_ozeti,
        "ogrenci_cozumleri": ogrenci_cozumleri,
        "interaktif_grafik": interaktif_cozum_grafik_hazirla(ogrenci_cozumleri),
        "grafik": grafik,
        "yol_ozeti": {
            "ilk_deneme": ilk["deneme_adi"],
            "son_deneme": son["deneme_adi"],
            "ilk_net": ilk["ana_net"],
            "son_net": son["ana_net"],
            "net_farki": net_farki,
            "ilk_puan": ilk["puan"],
            "son_puan": son["puan"],
            "puan_farki": puan_farki,
            "son_iki_net_fark": son_iki_net_fark,
            "son_iki_puan_fark": son_iki_puan_fark,
            "ort_net": ort_net,
            "ort_puan": ort_puan,
            "en_yuksek_net": en_yuksek_net,
            "en_dusuk_net": en_dusuk_net,
            "en_yuksek_puan": en_yuksek_puan,
            "en_dusuk_puan": en_dusuk_puan,
            "ilk_yari_ort": ilk_yari_ort,
            "son_yari_ort": son_yari_ort,
            "yari_fark": yari_fark,
            "genel_yanlis_orani": genel_yanlis_orani,
        },
        "trend": {
            "kod": trend_kod,
            "etiket": trend_etiket,
            "renk": trend_renk,
            "egim_net": egim_net,
            "egim_puan": egim_puan,
            "std_net": std_net,
            "aciklama": trend_aciklama,
        },
        "caba_teshisi": {
            "kod": caba_kod,
            "baslik": caba_baslik,
            "renk": caba_renk,
            "puan": caba_skor,
            "ozet": caba_ozet,
            "nedenler": nedenler,
            "tavsiye": caba_tavsiye,
        },
        "beklenti": {
            "kisa_vade_net": kisa_vade_net,
            "kisa_vade_puan": kisa_vade_puan,
            "kisa_vade_dilim": kisa_vade_dilim,
            "tam_caba_net": tam_caba_net,
            "tam_caba_puan": tam_caba_puan,
            "tam_caba_dilim": tam_caba_dilim,
            "yanlis_telafi_potansiyel": yanlis_kaybi_telafi,
            "konu_telafi_potansiyel": kronik_kazanc,
            "hedef_ozet": hedef_ozet,
            "eylem_adimlari": eylem_adimlari,
        },
    }


@ogrenci_profili_bp.route("/ogrenci-profili", methods=["GET"])
@ogrenci_profili_bp.route("/ogrenci_profili", methods=["GET"])
def ogrenci_profili_sayfasi():
    ogrenci_id = aktif_ogrenci_id_coz()
    if not ogrenci_id:
        flash("Öğrenci profili analizini görmek için önce bir öğrenci ekleyin veya seçin.", "info")
        return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))

    analiz = ogrenci_profil_analizi_olustur(ogrenci_id)
    return render_template(
        "ogrenci_profili.html",
        ogrenci_id=ogrenci_id,
        analiz=analiz,
    )
