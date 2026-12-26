from datetime import datetime
import math
from flask import Blueprint, render_template, redirect, url_for, flash, request

from database import get_db_connection
from fonk import (
    _float_veya_none,
    _lgs_net_ten_puan_ve_dilim,
    _tyt_ham_puan_hesapla,
    _yks_puan_ten_dilim,
    konu_eksiklerini_getir,
)
from konu_katalogu import KONU_KATALOGU
from ogrenci_coz import ogrenci_ozet_bilgisi_getir, ogrenci_turunu_getir
from ogrenci_soru_takip import (
    _norm_tr as _takip_norm_tr,
    ogrenci_cozulmus_arsivi_getir,
    ogrenci_konu_cozum_durum_zamanlari,
)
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
    if tur == "TYT":
        return _tyt_ham_puan_hesapla(t_net)
    if tur == "SDS":
        return _tyt_ham_puan_hesapla(tot)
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

        ogr_turu = None
        try:
            ogr_turu = ogrenci_turunu_getir(ogrenci_id)
        except Exception:
            ogr_turu = None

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
                    dilim = _yks_puan_ten_dilim(puan, ogrenci_turu=ogr_turu)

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
                   net_sayisi, basari_yuzde, puan, yuzdelik_dilim, created_at,
                   NVL(test_no, 1)
            FROM {SCHEMA}.ogrenci_cozum_kayitlari
            WHERE ogrenci_id = :1
            ORDER BY cozum_id DESC
            FETCH FIRST 200 ROWS ONLY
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
                    "test_no": int(r[15] or 1) if len(r) > 15 else 1,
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


def _katalog_konulari_ders_icin(ders_adi, oturum=None, ogrenci_turu="LGS"):
    """Ders adı ve kademeye göre KONU_KATALOGU içinden kanonik (oturum, ders_adi, konular) döndürür."""
    ham_d = " ".join(str(ders_adi or "").strip().split())
    d_low = ham_d.lower()
    tur = (ogrenci_turu or "LGS").strip().upper()
    ot_ham = (oturum or "").strip().upper()

    alias_haritasi = {
        "inkilap": "t.c. inkılap tarihi",
        "t.c. inkılap tarihi ve atatürkçülük": "t.c. inkılap tarihi",
        "ingilizce": "yabancı dil",
        "yabancı dil": "yabancı dil",
        "din": "din kültürü",
        "din kültürü ve ahlak bilgisi": "din kültürü",
        "edebiyat": "türk dili ve edebiyatı",
        "türk dili ve edebiyatı": "türk dili ve edebiyatı",
    }
    hedef_d = alias_haritasi.get(d_low, d_low)

    oturum_sirasi = []
    if ot_ham in ("LGS", "TYT", "AYT"):
        oturum_sirasi.append(ot_ham)
    if tur == "LGS" and "LGS" not in oturum_sirasi:
        oturum_sirasi.append("LGS")
    elif tur in ("YKS", "ARA") or ot_ham == "SDS":
        if "edebiyat" in hedef_d or hedef_d.startswith("ayt"):
            oturum_sirasi.extend(["AYT", "TYT"])
        else:
            oturum_sirasi.extend(["TYT", "AYT"])
    for fallback_ot in ("LGS", "TYT", "AYT"):
        if fallback_ot not in oturum_sirasi:
            oturum_sirasi.append(fallback_ot)

    for ot in oturum_sirasi:
        kat = KONU_KATALOGU.get(ot) or {}
        for kat_ders, konular in kat.items():
            kl = kat_ders.strip().lower()
            if kl == d_low or kl == hedef_d:
                return ot, kat_ders, list(konular)
        for kat_ders, konular in kat.items():
            kl = kat_ders.strip().lower()
            if hedef_d in kl or kl in hedef_d:
                return ot, kat_ders, list(konular)
    return ot_ham or ("LGS" if tur == "LGS" else "TYT"), ham_d, []


def _kronik_konulari_analiz_et(konu_kayitlari, ders_satirlari=None, ogrenci_turu="LGS"):
    """
    Birden fazla denemede tekrarlanan veya çözülen konuları ayırır.
    Ayrıca karnelerde yalnızca Matematik/Türkçe konu detayı bulunsa bile
    ders_satirlari üzerinden tüm derslerdeki tekrarlayan eksikleri çıkarır
    ve tüm derslerden dengeli dağılım üretir.
    """
    konu_haritasi = {}
    for k in konu_kayitlari or []:
        anahtar = ((k.get("ders_adi") or "").strip(), (k.get("konu_adi") or "").strip())
        konu_haritasi.setdefault(anahtar, []).append(k)

    kronik = []
    duzelen = []
    duzelen_anahtar = set()
    aktif_kronik_dersler = set()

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
            "oturum": (kronolojik[-1].get("oturum") or "").strip().upper() or None,
            "tekrar_sayisi": len(kronolojik),
            "eksik_sayisi": eksik_sayisi,
            "toplam_yanlis": round(top_yanlis, 1),
            "toplam_bos": round(top_bos, 1),
            "son_durum": son_durum,
        }
        if eksik_sayisi >= 2 or (eksik_sayisi >= 1 and son_durum != "IYI"):
            kronik.append(veri)
            if ders:
                aktif_kronik_dersler.add(ders.strip().lower())
        elif son_durum == "IYI":
            duzelen_anahtar.add((ders.strip().lower(), konu.strip().lower()))
            if any(x.get("eksik_durumu") != "IYI" for x in kronolojik[:-1]):
                duzelen.append(veri)

    # Konu kaydı hiç bulunmayan (veya yalnızca başka derslere konu girilmiş) tüm diğer derslerden
    # yanlış/boş performansına göre otomatik kronik konu çıkarımı yap
    if ders_satirlari:
        ders_ozet = {}
        for sat in ders_satirlari:
            ham_d = (sat.get("ders_adi") or "").strip()
            if not ham_d:
                continue
            d_low = ham_d.lower()
            ot_s = (sat.get("oturum") or "").strip().upper()
            grup_k = (ot_s, d_low)
            bilgi = ders_ozet.setdefault(
                grup_k,
                {
                    "ders_adi": ham_d,
                    "oturum": ot_s,
                    "deneme_set": set(),
                    "eksik_deneme_set": set(),
                    "top_y": 0.0,
                    "top_b": 0.0,
                },
            )
            sc_id = sat.get("score_id") or len(bilgi["deneme_set"]) + 1
            bilgi["deneme_set"].add(sc_id)
            y_v = max(0.0, float(sat.get("yanlis") or 0.0))
            b_v = max(0.0, float(sat.get("bos") or 0.0))
            if (y_v + b_v) > 0:
                bilgi["eksik_deneme_set"].add(sc_id)
            bilgi["top_y"] += y_v
            bilgi["top_b"] += b_v

        for (_ot_s, d_low), bilgi in ders_ozet.items():
            eksik_d_say = len(bilgi["eksik_deneme_set"])
            if eksik_d_say <= 0 and (bilgi["top_y"] + bilgi["top_b"]) <= 0:
                continue
            eff_ot, kanonik_ders, konular = _katalog_konulari_ders_icin(
                bilgi["ders_adi"],
                oturum=bilgi["oturum"],
                ogrenci_turu=ogrenci_turu,
            )
            if d_low in aktif_kronik_dersler or kanonik_ders.strip().lower() in aktif_kronik_dersler:
                continue
            aday_konular = [
                k for k in konular
                if (kanonik_ders.strip().lower(), k.strip().lower()) not in duzelen_anahtar
                and (d_low, k.strip().lower()) not in duzelen_anahtar
            ]
            if not aday_konular:
                if not konular:
                    aday_konular = [f"{kanonik_ders} — Temel Kazanımlar"]
                else:
                    continue
            secim_say = 2 if (eksik_d_say >= 2 and len(aday_konular) >= 2) else 1
            for k_idx in range(secim_say):
                kronik.append(
                    {
                        "ders_adi": kanonik_ders,
                        "konu_adi": aday_konular[k_idx],
                        "oturum": eff_ot,
                        "tekrar_sayisi": max(1, len(bilgi["deneme_set"])),
                        "eksik_sayisi": max(1, eksik_d_say),
                        "toplam_yanlis": round(bilgi["top_y"] / secim_say, 1),
                        "toplam_bos": round(bilgi["top_b"] / secim_say, 1),
                        "son_durum": "EKSIK",
                        "kaynak": "Ders Analizi",
                    }
                )
            aktif_kronik_dersler.add(d_low)
            aktif_kronik_dersler.add(kanonik_ders.strip().lower())

    # Tüm derslerin dengeli görünmesi için ders grupları arasında round-robin sırala
    ders_gruplari = {}
    for item in kronik:
        d_key = (item.get("ders_adi") or "").strip().lower()
        ders_gruplari.setdefault(d_key, []).append(item)
    for liste in ders_gruplari.values():
        liste.sort(key=lambda x: (-x["eksik_sayisi"], -x["toplam_yanlis"], -x["toplam_bos"], x["konu_adi"]))

    sirali_gruplar = sorted(
        ders_gruplari.values(),
        key=lambda lst: (
            -max(x["eksik_sayisi"] for x in lst),
            -sum(x["toplam_yanlis"] + x["toplam_bos"] for x in lst),
            (lst[0].get("ders_adi") or "").lower(),
        ),
    )
    dengeli_kronik = []
    if sirali_gruplar:
        maks_uz = max(len(g) for g in sirali_gruplar)
        for tur_idx in range(maks_uz):
            for grp in sirali_gruplar:
                if tur_idx < len(grp):
                    dengeli_kronik.append(grp[tur_idx])

    return dengeli_kronik, duzelen


_DERS_BAR_RENKLERI: dict[str, str] = {
    "türkçe": "#2563eb",
    "matematik": "#dc2626",
    "ayt matematik": "#b91c1c",
    "ayt geometri": "#ea580c",
    "fen bilimleri": "#059669",
    "t.c. i̇nkılap tarihi": "#d97706",
    "t.c. inkılap tarihi": "#d97706",
    "din kültürü": "#7c3aed",
    "din kültürü ve ahlak bilgisi": "#6d28d9",
    "yabancı dil": "#0891b2",
    "fizik": "#0284c7",
    "ayt fizik": "#0369a1",
    "kimya": "#16a34a",
    "ayt kimya": "#15803d",
    "biyoloji": "#65a30d",
    "ayt biyoloji": "#4d7c0f",
    "tarih": "#b45309",
    "coğrafya": "#0d9488",
    "felsefe": "#9333ea",
    "türk dili ve edebiyatı": "#be185d",
}

_YEDEK_BAR_PALETI: tuple[str, ...] = (
    "#2563eb",
    "#dc2626",
    "#059669",
    "#d97706",
    "#7c3aed",
    "#0891b2",
    "#db2777",
    "#65a30d",
    "#ea580c",
    "#4f46e5",
    "#0d9488",
    "#be123c",
    "#0284c7",
    "#9333ea",
)


def _trend_polyline_noktalari(degerler: list[float], w: int = 84, h: int = 24) -> str:
    """0-100 arası kronolojik başarı yüzdelerinden kompakt SVG polyline noktaları üretir."""
    if not degerler:
        return ""
    if len(degerler) == 1:
        y = round(h - 3 - (max(0.0, min(100.0, degerler[0])) / 100.0) * (h - 6), 1)
        return f"4,{y} {w - 4},{y}"
    n = len(degerler)
    noktalar = []
    for i, val in enumerate(degerler):
        x = round(4 + (i / (n - 1)) * (w - 8), 1)
        y = round(h - 3 - (max(0.0, min(100.0, val)) / 100.0) * (h - 6), 1)
        noktalar.append(f"{x},{y}")
    return " ".join(noktalar)


def _konu_sinav_turu_coz(
    ders_adi: str | None,
    ogrenci_turu: str | None = "LGS",
    ham_oturum: str | None = None,
) -> str:
    """Tüm sınıflar (LGS, TYT, AYT, YKS, ARA/SDS) için geçerli katalog oturumunu (LGS/TYT/AYT) çözer."""
    d_temiz = (ders_adi or "").strip()
    d_norm = d_temiz.lower()
    ot = (ham_oturum or "").strip().upper()
    ogr_t = (ogrenci_turu or "LGS").strip().upper()

    if d_temiz.upper().startswith("AYT ") or d_norm in {
        "türk dili ve edebiyatı",
        "turk dili ve edebiyati",
        "din kültürü ve ahlak bilgisi",
        "din kulturu ve ahlak bilgisi",
        "ayt matematik",
        "ayt geometri",
        "ayt fizik",
        "ayt kimya",
        "ayt biyoloji",
    }:
        return "AYT"

    if ot in ("LGS", "TYT", "AYT"):
        if ot in KONU_KATALOGU and any(k.lower() == d_norm for k in KONU_KATALOGU[ot].keys()):
            return ot
        if ot != "LGS":
            return ot

    if ot in ("YKS", "ARA", "SDS") or ogr_t in ("YKS", "ARA", "TYT", "AYT"):
        if any(k.lower() == d_norm for k in (KONU_KATALOGU.get("TYT") or {}).keys()):
            return "TYT"
        if any(k.lower() == d_norm for k in (KONU_KATALOGU.get("AYT") or {}).keys()):
            return "AYT"
        if ot == "AYT":
            return "AYT"
        return "TYT"

    return "LGS"


def _konu_test_ilerleme_bilgisi(cozum_gecmisi: list[dict]) -> dict[tuple[str, str], dict]:
    """
    Her (ders_adi, konu_adi) için çözülen testleri, seri ilerlemesini ve öğrenme/başarı yükselişini döndürür.
    Boş bırakılan (`bos > 0`) veya başarısı %75'in altında kalan (sallama / eksik) denemeler
    tamamlanan test (`cozulen_set`) olarak işaretlenmez.
    """
    harita: dict[tuple[str, str], dict] = {}
    for c in cozum_gecmisi or []:
        if (c.get("cozum_turu") or "").upper() != "KONU":
            continue
        d_ad = (c.get("ders_adi") or "").strip().lower()
        k_ad = (c.get("konu_adi") or "").strip().lower()
        if not d_ad or not k_ad:
            continue
        t_no = max(1, min(20, int(c.get("test_no") or 1)))
        basari = round(float(c.get("basari_yuzde") or 0.0), 1)
        bos_say = int(c.get("bos") or 0)
        kayit = harita.setdefault(
            (d_ad, k_ad),
            {"cozulen_set": set(), "test_basari": {}, "gecmis_tersten": []},
        )
        if bos_say == 0 and basari >= 75.0:
            kayit["cozulen_set"].add(t_no)
        kayit["gecmis_tersten"].append({"test_no": t_no, "basari_yuzde": basari})
        if t_no not in kayit["test_basari"]:
            kayit["test_basari"][t_no] = basari

    for kayit in harita.values():
        kronolojik = list(reversed(kayit["gecmis_tersten"]))
        degerler = [x["basari_yuzde"] for x in kronolojik]
        kayit["kronolojik_basarilar"] = kronolojik[-10:]
        if degerler:
            ilk = degerler[0]
            son = degerler[-1]
            yukselis = round(son - ilk, 1) if len(degerler) >= 2 else 0.0
            kayit["ilk_basari"] = ilk
            kayit["son_basari"] = son
            kayit["ortalama_basari"] = round(sum(degerler) / len(degerler), 1)
            kayit["cozulen_toplam_deneme"] = len(degerler)
            kayit["yukselis_puani"] = yukselis
            kayit["trend_noktalari"] = _trend_polyline_noktalari(degerler[-10:])
        else:
            kayit["ilk_basari"] = None
            kayit["son_basari"] = None
            kayit["ortalama_basari"] = None
            kayit["cozulen_toplam_deneme"] = 0
            kayit["yukselis_puani"] = 0.0
            kayit["trend_noktalari"] = ""
    return harita


def eksik_ve_tamamlanan_konulari_planla(
    ogrenci_id: int | None,
    ogrenci_turu: str,
    analiz: dict | None,
    cozum_gecmisi: list[dict] | None,
    kaynak_konular_override: list[dict] | None = None,
) -> tuple[list[dict], list[dict], dict]:
    """
    Öğrencinin kronik eksik giderme test planını ve tamamlanıp arşive taşınan
    eksik giderme konularını (tek kaynak kuralıyla) döndürür.
    """
    tur = (ogrenci_turu or "LGS").strip().upper()
    gecmis = list(cozum_gecmisi or [])
    ilerleme_haritasi = _konu_test_ilerleme_bilgisi(gecmis)
    kaynak_konular = (
        list(kaynak_konular_override)
        if kaynak_konular_override is not None
        else list((analiz or {}).get("kronik_konular") or [])[:24]
    )
    if not kaynak_konular and kaynak_konular_override is None:
        if tur == "LGS":
            varsayilan_konular = [
                ("LGS", "Türkçe", "Yazım Kuralları"),
                ("LGS", "Matematik", "Çarpanlar ve Katlar / EBOB-EKOK"),
                ("LGS", "Fen Bilimleri", "Mevsimler ve İklim"),
                ("LGS", "T.C. İnkılap Tarihi", "Atatürk'ün Hayatı ve Eserleri"),
                ("LGS", "Din Kültürü", "İbadetler (Namaz, Oruç, Hac, Zekât)"),
                ("LGS", "Yabancı Dil", "Dialogue (Karşılıklı Konuşma)"),
            ]
        elif tur == "ARA":
            varsayilan_konular = [
                ("AYT", "Türk Dili ve Edebiyatı", "Divan Edebiyatı (Fuzuli / Baki / Nedim)"),
                ("TYT", "Matematik", "Problemler (Sayı / Yaş / İşçi)"),
                ("TYT", "Fizik", "Hareket ve Kuvvet"),
                ("TYT", "Kimya", "Atom ve Periyodik Sistem"),
                ("TYT", "Biyoloji", "Hücre ve Organeller"),
                ("TYT", "Tarih", "Osmanlı Kuruluş ve Yükselme"),
            ]
        else:
            varsayilan_konular = [
                ("TYT", "Türkçe", "Paragraf (Ana Düşünce)"),
                ("TYT", "Matematik", "Problemler (Sayı / Yaş / İşçi)"),
                ("TYT", "Fizik", "Hareket ve Kuvvet"),
                ("TYT", "Kimya", "Atom ve Periyodik Sistem"),
                ("TYT", "Biyoloji", "Hücre ve Organeller"),
                ("AYT", "AYT Matematik", "Türev (Temel Kavramlar / Uygulamalar)"),
                ("AYT", "Türk Dili ve Edebiyatı", "Divan Edebiyatı (Fuzuli / Baki / Nedim)"),
            ]
        kaynak_konular = [
            {
                "ders_adi": d_ad,
                "konu_adi": k_ad,
                "oturum": o_tur,
                "tekrar_sayisi": 0,
                "toplam_yanlis": 0,
                "toplam_bos": 0,
                "onerilen": True,
            }
            for o_tur, d_ad, k_ad in varsayilan_konular
        ]

    soru_takip_arsiv = ogrenci_cozulmus_arsivi_getir(ogrenci_id) if ogrenci_id else {"konu_durum_haritasi": {}}
    konu_arsiv_harita = soru_takip_arsiv.get("konu_durum_haritasi") or {}
    zaman_bilgileri = ogrenci_konu_cozum_durum_zamanlari(ogrenci_id) if ogrenci_id else {}
    son_arsiv_dt = zaman_bilgileri.get("son_arsiv_tarihleri") or {}
    son_konu_dt = zaman_bilgileri.get("son_konu_test_tarihleri") or {}
    son_konu_hata_dt = zaman_bilgileri.get("son_konu_hata_tarihleri") or {}
    son_ders_hata_dt = zaman_bilgileri.get("son_ders_hata_tarihleri") or {}
    son_deneme_dt = zaman_bilgileri.get("son_deneme_tarihi")

    kronik_test_plani = []
    tamamlanan_konu_plani = []
    gorulen_konu_anahtari = set()
    tamamlanan_anahtarlar = set()

    def _konu_plan_ogesi_olustur(k_obj, e_tur_v):
        d_low = (k_obj.get("ders_adi") or "").strip().lower()
        k_low = (k_obj.get("konu_adi") or "").strip().lower()
        d_norm = _takip_norm_tr(k_obj.get("ders_adi") or "")
        k_norm = _takip_norm_tr(k_obj.get("konu_adi") or "")
        bilgi_v = ilerleme_haritasi.get(
            (d_low, k_low),
            {
                "cozulen_set": set(),
                "test_basari": {},
                "ilk_basari": None,
                "son_basari": None,
                "ortalama_basari": None,
                "cozulen_toplam_deneme": 0,
                "yukselis_puani": 0.0,
                "trend_noktalari": "",
            },
        )
        cozulen_set_v = bilgi_v["cozulen_set"]
        cozulen_10_v = sum(1 for t in range(1, 11) if t in cozulen_set_v)
        siradaki_v = next((i for i in range(1, 21) if i not in cozulen_set_v), 1)
        durum_b = konu_arsiv_harita.get((d_norm, k_norm)) or {}
        arsiv_say = int(durum_b.get("arsiv_sayisi") or 0)
        bekleyen_y = int(durum_b.get("bekleyen_yanlis") or 0)
        bekleyen_b = int(durum_b.get("bekleyen_bos") or 0)
        return {
            "konu": k_obj,
            "sinav_turu": e_tur_v,
            "cozulen_testler": sorted(cozulen_set_v),
            "test_basari": bilgi_v["test_basari"],
            "cozulen_ilk10_sayisi": cozulen_10_v,
            "ilerleme_yuzde": int(round((cozulen_10_v / 10.0) * 100.0)),
            "ilk_basari": bilgi_v.get("ilk_basari"),
            "son_basari": bilgi_v.get("son_basari"),
            "ortalama_basari": bilgi_v.get("ortalama_basari"),
            "cozulen_toplam_deneme": bilgi_v.get("cozulen_toplam_deneme", 0),
            "yukselis_puani": bilgi_v.get("yukselis_puani", 0.0),
            "trend_noktalari": bilgi_v.get("trend_noktalari", ""),
            "siradaki_test_no": siradaki_v,
            "arsiv_soru_sayisi": arsiv_say,
            "bekleyen_yanlis_sayisi": bekleyen_y,
            "bekleyen_bos_sayisi": bekleyen_b,
        }

    for k in kaynak_konular:
        e_tur = _konu_sinav_turu_coz(k.get("ders_adi"), tur, k.get("oturum"))
        d_low = _takip_norm_tr(k.get("ders_adi") or "")
        k_low = _takip_norm_tr(k.get("konu_adi") or "")
        k_anahtar = (e_tur, d_low, k_low)
        if k_anahtar in gorulen_konu_anahtari:
            continue
        gorulen_konu_anahtari.add(k_anahtar)

        kt = _konu_plan_ogesi_olustur(k, e_tur)
        dt_adaylari = [dt for dt in (son_arsiv_dt.get((d_low, k_low)), son_konu_dt.get((d_low, k_low))) if dt is not None]
        son_cozum_v = max(dt_adaylari) if dt_adaylari else None
        son_hata_v = (
            son_konu_hata_dt.get((d_low, k_low))
            or son_ders_hata_dt.get(d_low)
            or (None if k.get("onerilen") else son_deneme_dt)
        )
        cozulmus_mu = (
            kt["bekleyen_yanlis_sayisi"] == 0
            and kt["bekleyen_bos_sayisi"] == 0
            and kt["cozulen_ilk10_sayisi"] >= 10
            and (son_hata_v is None or (son_cozum_v is not None and son_cozum_v >= son_hata_v))
        )
        if cozulmus_mu:
            tamamlanan_konu_plani.append(kt)
            tamamlanan_anahtarlar.add((d_low, k_low))
        else:
            kronik_test_plani.append(kt)

    for dk in (analiz or {}).get("duzelen_konular") or []:
        d_low = _takip_norm_tr(dk.get("ders_adi") or "")
        k_low = _takip_norm_tr(dk.get("konu_adi") or "")
        if not d_low or not k_low or (d_low, k_low) in tamamlanan_anahtarlar:
            continue
        e_tur = _konu_sinav_turu_coz(dk.get("ders_adi"), tur, dk.get("oturum"))
        if (e_tur, d_low, k_low) in gorulen_konu_anahtari:
            continue
        kt_dk = _konu_plan_ogesi_olustur(dk, e_tur)
        if kt_dk["bekleyen_yanlis_sayisi"] == 0 and kt_dk["bekleyen_bos_sayisi"] == 0 and kt_dk["cozulen_ilk10_sayisi"] >= 10:
            tamamlanan_konu_plani.append(kt_dk)
            tamamlanan_anahtarlar.add((d_low, k_low))

    for c in gecmis:
        if (c.get("cozum_turu") or "").upper() != "KONU":
            continue
        d_ad = (c.get("ders_adi") or "").strip()
        k_ad = (c.get("konu_adi") or "").strip()
        d_low, k_low = _takip_norm_tr(d_ad), _takip_norm_tr(k_ad)
        if not d_low or not k_low or (d_low, k_low) in tamamlanan_anahtarlar:
            continue
        if any(_takip_norm_tr(x["konu"].get("ders_adi") or "") == d_low and _takip_norm_tr(x["konu"].get("konu_adi") or "") == k_low for x in kronik_test_plani):
            continue
        e_tur = _konu_sinav_turu_coz(d_ad, tur, c.get("sinav_turu"))
        kt_c = _konu_plan_ogesi_olustur(
            {"ders_adi": d_ad, "konu_adi": k_ad, "oturum": e_tur, "tekrar_sayisi": 1, "toplam_yanlis": 0, "toplam_bos": 0},
            e_tur,
        )
        if kt_c["bekleyen_yanlis_sayisi"] == 0 and kt_c["bekleyen_bos_sayisi"] == 0 and kt_c["cozulen_ilk10_sayisi"] >= 10:
            tamamlanan_konu_plani.append(kt_c)
            tamamlanan_anahtarlar.add((d_low, k_low))

    return kronik_test_plani, tamamlanan_konu_plani, soru_takip_arsiv


def interaktif_cozum_grafik_hazirla(cozumler):
    """Öğrencinin çözdüğü interaktif deneme ve konu testleri için SVG çubuk grafik ve ders tablosu üretir."""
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

    # Çözülen tüm dersleri (ve deneme oturumlarını) ders bazında gruplayıp her derse farklı renk ata
    ders_gruplari: dict[str, dict] = {}
    for c in cozumler:
        ham_ders = (c.get("ders_adi") or "").strip()
        if ham_ders:
            etiket = ham_ders
            tur_etiket = "KONU"
        else:
            st = (c.get("sinav_turu") or "DENEME").strip().upper()
            etiket = f"{st} Deneme"
            tur_etiket = "DENEME"
        grp = ders_gruplari.setdefault(
            etiket,
            {
                "ders_adi": etiket,
                "tur": tur_etiket,
                "cozum_sayisi": 0,
                "dogru": 0,
                "yanlis": 0,
                "bos": 0,
                "toplam_net": 0.0,
                "toplam_basari": 0.0,
                "son_tarih": c.get("tarih") or "",
            },
        )
        grp["cozum_sayisi"] += 1
        grp["dogru"] += int(c.get("dogru") or 0)
        grp["yanlis"] += int(c.get("yanlis") or 0)
        grp["bos"] += int(c.get("bos") or 0)
        grp["toplam_net"] += float(c.get("net") or 0.0)
        grp["toplam_basari"] += float(c.get("basari_yuzde") or 0.0)

    ders_listesi = list(ders_gruplari.values())
    kullanilan_renkler: set[str] = set()
    for idx_d, grp in enumerate(ders_listesi):
        d_low = grp["ders_adi"].strip().lower()
        aday_renk = _DERS_BAR_RENKLERI.get(d_low)
        if not aday_renk or aday_renk in kullanilan_renkler:
            aday_renk = next(
                (r for r in _YEDEK_BAR_PALETI if r not in kullanilan_renkler),
                _YEDEK_BAR_PALETI[idx_d % len(_YEDEK_BAR_PALETI)],
            )
        kullanilan_renkler.add(aday_renk)
        say = max(1, grp["cozum_sayisi"])
        grp["renk"] = aday_renk
        grp["ort_net"] = round(grp["toplam_net"] / say, 2)
        grp["basari"] = round(max(0.0, min(100.0, grp["toplam_basari"] / say)), 1)

    d_n = max(1, len(ders_listesi))
    d_w = max(680, d_n * 82 + pad_l + pad_r)
    d_ic_w = d_w - pad_l - pad_r
    d_slot_w = d_ic_w / d_n
    d_bar_w = max(24.0, min(58.0, d_slot_w * 0.56))
    ders_barlari = []
    for i, grp in enumerate(ders_listesi):
        bas = grp["basari"]
        bh = max(3.0, (bas / 100.0) * ic_h)
        cx = pad_l + (i + 0.5) * d_slot_w
        x = round(cx - d_bar_w / 2.0, 1)
        y = round(pad_t + ic_h - bh, 1)
        ad = grp["ders_adi"]
        kisa = (ad[:12] + "…") if len(ad) > 13 else ad
        ders_barlari.append(
            {
                "x": x,
                "y": y,
                "cx": round(cx, 1),
                "bar_w": round(d_bar_w, 1),
                "bar_h": round(bh, 1),
                "ders_adi": ad,
                "kisa_ad": kisa,
                "basari": bas,
                "dogru": grp["dogru"],
                "yanlis": grp["yanlis"],
                "bos": grp["bos"],
                "ort_net": grp["ort_net"],
                "cozum_sayisi": grp["cozum_sayisi"],
                "renk": grp["renk"],
            }
        )

    yatay_izgiler = []
    for val in (0, 25, 50, 75, 100):
        y = round(pad_t + ic_h - (val / 100.0) * ic_h, 1)
        yatay_izgiler.append({"y": y, "val": f"%{val}"})

    return {
        "width": w,
        "height": h,
        "ders_width": d_w,
        "pad_l": pad_l,
        "pad_r": pad_r,
        "pad_t": pad_t,
        "pad_b": pad_b,
        "taban_y": round(pad_t + ic_h, 1),
        "barlar": barlar,
        "ders_barlari": ders_barlari,
        "ders_tablosu": ders_listesi,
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


def _svg_ders_degisim_grafik_hazirla(ders_satirlari, denemeler=None):
    """Her ders için denemelere göre renk kodlu dikey bar (gruplu sütun) SVG grafiği üretir."""
    if not ders_satirlari:
        return None

    palet = [
        "#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899",
        "#06b6d4", "#6366f1", "#14b8a6", "#f97316", "#84cc16",
        "#e11d48", "#0ea5e9", "#a855f7", "#22c55e", "#eab308",
        "#ef4444", "#0284c7", "#7c3aed", "#d946ef", "#0d9488",
    ]

    deneme_meta = {}
    for d in denemeler or []:
        sid = d.get("score_id")
        if sid is not None:
            deneme_meta[int(sid)] = {
                "score_id": int(sid),
                "deneme_adi": str(d.get("deneme_adi") or f"Deneme #{sid}").strip(),
                "ana_net": d.get("ana_net"),
            }

    mevcut_sidler = []
    gorulen_sid = set()
    for s in ders_satirlari:
        sid = s.get("score_id")
        if sid is None:
            continue
        sid_int = int(sid)
        if sid_int not in gorulen_sid:
            gorulen_sid.add(sid_int)
            mevcut_sidler.append(sid_int)
            if sid_int not in deneme_meta:
                deneme_meta[sid_int] = {
                    "score_id": sid_int,
                    "deneme_adi": str(s.get("deneme_adi") or f"Deneme #{sid_int}").strip(),
                    "ana_net": None,
                }

    if denemeler:
        sirali_sidler = [
            int(d["score_id"])
            for d in denemeler
            if d.get("score_id") is not None and int(d["score_id"]) in gorulen_sid
        ]
        for sid_int in mevcut_sidler:
            if sid_int not in sirali_sidler:
                sirali_sidler.append(sid_int)
    else:
        sirali_sidler = mevcut_sidler

    if not sirali_sidler:
        return None

    secili_sidler = sirali_sidler
    secili_kume = set(secili_sidler)

    sid_renk_map = {}
    sid_ad_map = {}
    for idx, sid in enumerate(secili_sidler):
        renk = palet[idx % len(palet)]
        meta = deneme_meta.get(sid, {})
        ad = meta.get("deneme_adi") or f"Deneme #{sid}"
        sid_renk_map[sid] = renk
        sid_ad_map[sid] = ad

    ders_sirasi = []
    ders_hucreleri = {}
    all_nets = []
    for s in ders_satirlari:
        sid = s.get("score_id")
        if sid is None or int(sid) not in secili_kume:
            continue
        sid_int = int(sid)
        ot = str(s.get("oturum") or "").strip().upper()
        ad = str(s.get("ders_adi") or "").strip()
        if not ad:
            continue
        key = (ot, ad)
        if key not in ders_hucreleri:
            ders_sirasi.append(key)
            ders_hucreleri[key] = {}
        net_v = round(float(s.get("net") or 0.0), 2)
        ders_hucreleri[key][sid_int] = {
            "net": net_v,
            "dogru": float(s.get("dogru") or 0.0),
            "yanlis": float(s.get("yanlis") or 0.0),
            "bos": float(s.get("bos") or 0.0),
        }
        all_nets.append(net_v)

    if not ders_sirasi or not all_nets:
        return None

    n_exams = len(secili_sidler)
    bar_w = 24 if n_exams <= 2 else (18 if n_exams <= 4 else (16 if n_exams <= 8 else 14))
    bar_gap = 6 if n_exams <= 8 else 4
    group_inner_w = n_exams * bar_w + max(0, n_exams - 1) * bar_gap
    group_w = max(92, group_inner_w + 24)

    pad_l, pad_r, pad_t, pad_b = 42, 18, 24, 54
    w = max(680, pad_l + (len(ders_sirasi) * group_w) + pad_r)
    if len(ders_sirasi) > 0:
        ek_bosluk = (w - pad_l - pad_r) / len(ders_sirasi)
        group_w = max(group_w, ek_bosluk)
    h = 250
    ic_h = h - pad_t - pad_b

    min_net = min([0.0] + all_nets)
    max_net = max([5.0] + all_nets)
    min_y = 0.0 if min_net >= 0 else float(int(min_net - 1.99))
    max_y = float(((int(max_net + 2.0) + 4) // 5) * 5)
    if max_y - min_y < 10.0:
        max_y = min_y + 10.0

    zero_y = pad_t + ic_h * (max_y / (max_y - min_y))

    yatay_izgiler = []
    for k in range(5):
        oran = k / 4.0
        val = round(min_y + oran * (max_y - min_y), 1)
        y = round(pad_t + ic_h - (oran * ic_h), 1)
        yatay_izgiler.append({"y": y, "val": int(val) if val == int(val) else val})

    kisa_ders_adlari = {
        "T.C. İnkılap Tarihi": "İnkılap",
        "Fen Bilimleri": "Fen Bil.",
        "Din Kültürü": "Din Kül.",
        "Din Kültürü ve Ahlak Bilgisi": "Din Kül.",
        "Yabancı Dil": "Yab. Dil",
        "Türk Dili ve Edebiyatı": "Edebiyat",
        "AYT Matematik": "AYT Mat.",
        "AYT Fizik": "AYT Fiz.",
        "AYT Kimya": "AYT Kim.",
        "AYT Biyoloji": "AYT Biy.",
    }

    gruplar = []
    for g_idx, (ot, ders_ad) in enumerate(ders_sirasi):
        group_x = pad_l + g_idx * group_w
        group_cx = group_x + (group_w / 2.0)
        start_x = group_cx - (group_inner_w / 2.0)

        barlar = []
        ders_net_serisi = []
        for e_idx, sid in enumerate(secili_sidler):
            hucre = ders_hucreleri[(ot, ders_ad)].get(sid)
            if hucre is None:
                continue
            val = hucre["net"]
            ders_net_serisi.append(val)
            bx = start_x + e_idx * (bar_w + bar_gap)
            y_val = pad_t + ic_h * ((max_y - val) / (max_y - min_y))
            if val >= 0:
                by = y_val
                bh = max(3.0, zero_y - y_val)
                label_y = by - 5.0
            else:
                by = zero_y
                bh = max(3.0, y_val - zero_y)
                label_y = by + bh + 11.0

            val_kisa = f"{val:.1f}" if abs(val - round(val)) >= 0.05 else f"{int(round(val))}"
            barlar.append(
                {
                    "score_id": sid,
                    "deneme_adi": sid_ad_map[sid],
                    "renk": sid_renk_map[sid],
                    "x": round(bx, 1),
                    "y": round(by, 1),
                    "w": bar_w,
                    "h": round(bh, 1),
                    "cx": round(bx + bar_w / 2.0, 1),
                    "label_y": round(label_y, 1),
                    "net": val,
                    "val_kisa": val_kisa,
                    "dogru": int(round(hucre["dogru"])),
                    "yanlis": int(round(hucre["yanlis"])),
                    "bos": int(round(hucre["bos"])),
                }
            )

        deg_metin = ""
        deg_renk = "#64748b"
        if len(ders_net_serisi) >= 2:
            fark = round(ders_net_serisi[-1] - ders_net_serisi[0], 2)
            if fark > 0:
                deg_metin = f"+{fark:.1f}"
                deg_renk = "#047857"
            elif fark < 0:
                deg_metin = f"{fark:.1f}"
                deg_renk = "#b91c1c"
            else:
                deg_metin = "0.0"

        kisa_ad = kisa_ders_adlari.get(ders_ad, ders_ad if len(ders_ad) <= 11 else ders_ad[:10] + "…")
        arkaplan = "#cbd5e1" if g_idx % 2 == 1 else "#e2e8f0"
        gruplar.append(
            {
                "idx": g_idx,
                "oturum": ot,
                "ders_adi": ders_ad,
                "kisa_ad": kisa_ad,
                "arkaplan": arkaplan,
                "cx": round(group_cx, 1),
                "x": round(group_x, 1),
                "w": round(group_w, 1),
                "deg_metin": deg_metin,
                "deg_renk": deg_renk,
                "barlar": barlar,
            }
        )

    return {
        "width": round(w, 1),
        "height": h,
        "pad_l": pad_l,
        "pad_r": pad_r,
        "pad_t": pad_t,
        "pad_b": pad_b,
        "zero_y": round(zero_y, 1),
        "yatay_izgiler": yatay_izgiler,
        "gruplar": gruplar,
    }


def _svg_ders_tekil_bar_grafikler(ders_degisim_grafik):
    """Öğrenci tarafında alt alta gösterilmek üzere her ders için ayrı tam genişlikte bar grafik üretir."""
    if not ders_degisim_grafik or not ders_degisim_grafik.get("gruplar"):
        return []

    grafikler = []
    for g in ders_degisim_grafik["gruplar"]:
        bar_ham = g.get("barlar") or []
        if not bar_ham:
            continue
        n_b = len(bar_ham)
        pad_l, pad_r, pad_t, pad_b = 40, 18, 22, 26
        bar_w = 34 if n_b <= 8 else (28 if n_b <= 14 else 24)
        bar_gap = 12 if n_b <= 10 else 9
        content_w = n_b * bar_w + max(0, n_b - 1) * bar_gap
        w = max(580, pad_l + content_w + pad_r)
        h = 155
        ic_h = h - pad_t - pad_b

        netler = [float(b["net"]) for b in bar_ham]
        min_net = min([0.0] + netler)
        max_net = max([5.0] + netler)
        min_y = 0.0 if min_net >= 0 else float(int(min_net - 1.99))
        max_y = float(((int(max_net + 2.0) + 4) // 5) * 5)
        if max_y - min_y < 10.0:
            max_y = min_y + 10.0

        zero_y = pad_t + ic_h * (max_y / (max_y - min_y))

        yatay_izgiler = []
        for k in range(4):
            oran = k / 3.0
            val = round(min_y + oran * (max_y - min_y), 1)
            y = round(pad_t + ic_h - (oran * ic_h), 1)
            yatay_izgiler.append({"y": y, "val": int(val) if val == int(val) else val})

        ic_w = w - pad_l - pad_r
        if n_b > 0 and content_w < ic_w:
            step = min(64.0, ic_w / n_b)
            toplam_span = (n_b - 1) * step + bar_w
            start_x = pad_l + (ic_w - toplam_span) / 2.0
        else:
            step = float(bar_w + bar_gap)
            start_x = float(pad_l)

        barlar = []
        for i, b in enumerate(bar_ham):
            val = float(b["net"])
            bx = start_x + i * step
            y_val = pad_t + ic_h * ((max_y - val) / (max_y - min_y))
            if val >= 0:
                by = y_val
                bh = max(4.0, zero_y - y_val)
                label_y = by - 5.0
            else:
                by = zero_y
                bh = max(4.0, y_val - zero_y)
                label_y = by + bh + 11.0

            barlar.append(
                {
                    "sira": i + 1,
                    "deneme_adi": b["deneme_adi"],
                    "renk": b["renk"],
                    "x": round(bx, 1),
                    "y": round(by, 1),
                    "w": bar_w,
                    "h": round(bh, 1),
                    "cx": round(bx + bar_w / 2.0, 1),
                    "label_y": round(label_y, 1),
                    "net": val,
                    "val_kisa": b["val_kisa"],
                    "dogru": b["dogru"],
                    "yanlis": b["yanlis"],
                    "bos": b["bos"],
                }
            )

        grafikler.append(
            {
                "ders_adi": g["ders_adi"],
                "oturum": g["oturum"],
                "deg_metin": g["deg_metin"],
                "deg_renk": g["deg_renk"],
                "ilk_net": netler[0],
                "son_net": netler[-1],
                "width": round(w, 1),
                "height": h,
                "pad_l": pad_l,
                "pad_r": pad_r,
                "zero_y": round(zero_y, 1),
                "yatay_izgiler": yatay_izgiler,
                "barlar": barlar,
            }
        )

    return grafikler


def ogrenci_profil_analizi_olustur(
    ogrenci_id,
    denemeler_override=None,
    ders_satirlari_override=None,
    konu_kayitlari_override=None,
    telafi_ozet_override=None,
    kariyer_ozeti_override=None,
    ogrenci_turu_override=None,
    ogrenci_cozumleri_override=None,
    tamamlanan_eksik_konular_override=None,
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

    baz_sinav_tur = (denemeler[-1]["sinav_turu"] if denemeler else ogrenci_turu) or ogrenci_turu
    baz_soru_say = (
        float(denemeler[-1].get("toplam_dogru", 0) or 0)
        + float(denemeler[-1].get("toplam_yanlis", 0) or 0)
        + float(denemeler[-1].get("toplam_bos", 0) or 0)
    ) if denemeler else 0.0
    if baz_sinav_tur == "LGS" or ogrenci_turu == "LGS":
        maks_net = 90.0
    elif baz_sinav_tur == "TYT":
        maks_net = 120.0
    elif baz_sinav_tur == "AYT":
        maks_net = 80.0
    elif baz_sinav_tur == "SDS":
        maks_net = float(baz_soru_say) if 20.0 <= baz_soru_say <= 240.0 else 120.0
    else:
        maks_net = float(baz_soru_say) if baz_soru_say >= 140.0 else 200.0
    n = len(denemeler)
    ders_trendleri = _ders_trendlerini_hesapla(ders_satirlari, denemeler)
    kronik_konular, duzelen_konular = _kronik_konulari_analiz_et(
        konu_kayitlari,
        ders_satirlari=ders_satirlari,
        ogrenci_turu=ogrenci_turu,
    )
    grafik = _svg_grafik_verisi_hazirla(denemeler)
    ders_degisim_grafik = _svg_ders_degisim_grafik_hazirla(ders_satirlari, denemeler)
    ders_tekil_grafikler = _svg_ders_tekil_bar_grafikler(ders_degisim_grafik)

    if tamamlanan_eksik_konular_override is not None:
        tamamlanan_eksik_konular = list(tamamlanan_eksik_konular_override)
    elif denemeler_override is None and ogrenci_id:
        try:
            _, tamamlanan_eksik_konular, _ = eksik_ve_tamamlanan_konulari_planla(
                ogrenci_id,
                ogrenci_turu,
                {"kronik_konular": kronik_konular, "duzelen_konular": duzelen_konular},
                ogrenci_cozumleri,
            )
        except Exception:
            tamamlanan_eksik_konular = []
    else:
        tamamlanan_eksik_konular = []

    if n == 0:
        return {
            "veri_var_mi": False,
            "deneme_sayisi": 0,
            "ogrenci_turu": ogrenci_turu,
            "maks_net": maks_net,
            "ogrenci_ozet": ogrenci_ozet,
            "denemeler": [],
            "ders_trendleri": [],
            "kronik_konular": [],
            "duzelen_konular": [],
            "telafi_ozet": telafi_ozet,
            "kariyer_ozeti": kariyer_ozeti,
            "ogrenci_cozumleri": ogrenci_cozumleri,
            "interaktif_grafik": interaktif_cozum_grafik_hazirla(ogrenci_cozumleri),
            "tamamlanan_eksik_konular": tamamlanan_eksik_konular,
            "grafik": None,
            "ders_degisim_grafik": None,
            "ders_tekil_grafikler": [],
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
                "caba_senaryolari": [],
            },
            "potansiyel": {
                "duzey": "Başlangıç Ölçümü Bekleniyor",
                "puan_artisi": 0.0,
                "net_artisi": 0.0,
                "hedef_bandi": "-",
                "ozet": "İlk deneme girildikten sonra öğrencinin ulaşabileceği puan bandı ve gerçekçi üst sınırı hesaplanır.",
            },
            "beklenti": {
                "kisa_vade_baslik": "Başlangıç Verisi Yok",
                "kisa_vade_aciklama": "İlk deneme sonrası başlangıç profili oluşacaktır.",
                "kisa_vade_net": 0.0,
                "kisa_vade_puan": 0.0,
                "kisa_vade_dilim": 0.0,
                "tam_caba_net": 0.0,
                "tam_caba_puan": 0.0,
                "tam_caba_dilim": 0.0,
                "ust_sinir_net": 0.0,
                "ust_sinir_puan": 0.0,
                "ust_sinir_dilim": 0.0,
                "ust_sinir_aciklama": "",
                "hedef_bandi": "-",
                "eylem_adimlari": [
                    {"metin": "Deneme Girişi sayfasından en az 2 deneme kaydedin.", "url": f"/exam_score?ogrenci_id={ogrenci_id or 1}"},
                    {"metin": "Kişiselleştirilmiş Haftalık Ders Programını Aç", "url": f"/ders_programi?ogrenci_id={ogrenci_id or 1}"},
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

    # 3. Bu Öğrenciden Ne Beklenir, Üst Sınır Puanı ve Potansiyeli Nedir?
    yanlis_kaybi_telafi = round(min(12.0, (top_y / max(1, n)) * (0.33 if ogrenci_turu == "LGS" else 0.25) * 0.45), 1)
    kronik_kazanc = round(min(15.0, max(2.0, len(kronik_konular) * 1.4)), 1)
    if trend_kod in ("GUCLU_YUKSELIS", "YUKSELIS"):
        kisa_vade_net = min(maks_net, round(son["ana_net"] + max(2.0, egim_net * 3.0), 1))
    elif trend_kod in ("DURGUN", "DALGALI", "TEK_DENEME"):
        kisa_vade_net = min(maks_net, round(son["ana_net"] + max(1.0, yanlis_kaybi_telafi * 0.5), 1))
    else:
        # Düşüşteyse mevcut gidişatta önce düşüşü durdurma vs hafif kayıp riski
        kisa_vade_net = max(0.0, round(son["ana_net"] + egim_net * 2.0, 1))

    tam_caba_net = min(maks_net, round(max(son["ana_net"], en_yuksek_net) + yanlis_kaybi_telafi + kronik_kazanc, 1))
    kalan_net_payi = max(0.0, maks_net - tam_caba_net)
    ek_ust_pay = round(min(kalan_net_payi, max(3.0, kalan_net_payi * 0.35 + (3.0 if caba_skor >= 65 else 1.5))), 1)
    ust_sinir_net = min(maks_net, round(max(tam_caba_net, en_yuksek_net) + ek_ust_pay, 1))

    def _net_to_puan_ve_dilim_kademe(hedef_net: float) -> tuple[float, float]:
        if ogrenci_turu == "LGS" or baz_sinav_tur == "LGS":
            return _lgs_net_ten_puan_ve_dilim(hedef_net)
        if baz_sinav_tur == "TYT":
            p_val = _tyt_ham_puan_hesapla(hedef_net)
        elif baz_sinav_tur == "SDS":
            efektif_s = maks_net if maks_net > 0 else 120.0
            olcekli_n = hedef_net * (120.0 / efektif_s)
            p_val = _tyt_ham_puan_hesapla(olcekli_n)
        elif baz_sinav_tur == "AYT":
            oran_ayt = max(0.0, min(1.0, hedef_net / 80.0))
            p_val = round(100.0 + (oran_ayt * 400.0), 2)
        else:
            p_val = _puan_tahmin_et(ogrenci_turu, None, hedef_net, None, None, None)
        return p_val, _yks_puan_ten_dilim(p_val, ogrenci_turu=ogrenci_turu)

    kisa_vade_puan, kisa_vade_dilim = _net_to_puan_ve_dilim_kademe(kisa_vade_net)
    tam_caba_puan, tam_caba_dilim = _net_to_puan_ve_dilim_kademe(tam_caba_net)
    ust_sinir_puan, ust_sinir_dilim = _net_to_puan_ve_dilim_kademe(ust_sinir_net)

    puan_artisi = round(max(0.0, ust_sinir_puan - son["puan"]), 2)
    net_artisi = round(max(0.0, ust_sinir_net - son["ana_net"]), 2)

    if ogrenci_turu == "LGS":
        if ust_sinir_puan >= 440:
            hedef_bandi = "Fen / Üst Dilim Proje Anadolu Liseleri (%1–5)"
        elif ust_sinir_puan >= 374:
            hedef_bandi = "Nitelikli Anadolu / Sınavlı Lise Bandı"
        else:
            hedef_bandi = "Yüksek OBP Güvenceli Anadolu Liseleri + Baraj Zorlama"
        if tam_caba_puan >= 420:
            hedef_ozet = (
                f"Tam çaba ile {tam_caba_puan} puan (% {tam_caba_dilim}), üst sınırı zorladığında {ust_sinir_puan} puana "
                f"(~%{ust_sinir_dilim} dilim) ulaşarak Fen/Proje Anadolu lisesi bandını yakalayabilir."
            )
        elif tam_caba_puan >= 374:
            hedef_ozet = (
                f"Düzenli eksik kapatma ile {tam_caba_puan} puana çıkabilir; üst sınırı zorladığında {ust_sinir_puan} puan "
                f"(%{ust_sinir_dilim} dilim) bandını görebilir. Mevcut puanda OBP alternatifleri hazır tutulmalı."
            )
        else:
            hedef_ozet = (
                f"Mevcut puan ({son['puan']}) OBP ile yerleştirmeyi öne çıkarıyor; ancak yöntem disipliniyle tam çabada "
                f"{tam_caba_puan}, üst sınırı zorlarsa {ust_sinir_puan} puan bandına kadar çıkabilir."
            )
    elif ogrenci_turu == "ARA":
        if ust_sinir_puan >= 410:
            hedef_bandi = "Yüksek YKS Hazırlık Bandı (İlk %5–10 Hedef)"
        elif ust_sinir_puan >= 330:
            hedef_bandi = "Üst Orta Sıralama / Güçlü Alan Temeli"
        else:
            hedef_bandi = "Ara Sınıf Konu Temeli Güçlendirme Bandı"
        hedef_ozet = (
            f"12. sınıfa geçmeden mevcut okul/SDS konuları oturtulursa {tam_caba_puan} puan bandı beklenir; "
            f"üst sınırı zorladığında {ust_sinir_puan} puan (~%{ust_sinir_dilim} dilim) düzeyine tırmanabilir."
        )
    else:
        if ust_sinir_puan >= 430:
            hedef_bandi = "İlk 10–30 Bin Derece Bandı"
        elif ust_sinir_puan >= 350:
            hedef_bandi = "İlk 50–120 Bin Mühendislik / İktisadi İdari / Eğitim Bandı"
        else:
            hedef_bandi = "TYT Temeli Güçlendirme ve Bölüm Seçim Bandı"
        if tam_caba_puan >= 400:
            hedef_ozet = (
                f"Eksik konular tamamlanırsa {tam_caba_puan} puan, üst sınırı zorladığında ise {ust_sinir_puan} puan "
                f"(~%{ust_sinir_dilim} dilim) ile üst sıralama bölümleri hedeflenebilir."
            )
        elif tam_caba_puan >= 300:
            hedef_ozet = (
                f"Mevcut tempoda {kisa_vade_puan}, düzenli telafide {tam_caba_puan}, üst sınırı zorlarsa {ust_sinir_puan} puan "
                f"(~%{ust_sinir_dilim} dilim) bandı beklenir."
            )
        else:
            hedef_ozet = (
                f"Önce temel netleri sabitlemek gerekiyor; yöntem düzeltilirse {tam_caba_puan} puana, üst sınırı zorlarsa "
                f"{ust_sinir_puan} puan bandına kadar taşınabilir."
            )

    if caba_skor >= 68 and (ust_sinir_net >= maks_net * 0.72 or puan_artisi >= 35):
        potansiyel_duzey = "Yüksek Potansiyel (Zirve Zorlayabilir)"
    elif caba_skor >= 45 or (en_yuksek_net - son["ana_net"] >= 4.0) or puan_artisi >= 25:
        potansiyel_duzey = "Güçlü Gelişim Potansiyeli (Yöntemle Sıçrama)"
    else:
        potansiyel_duzey = "Temel İnşa Potansiyeli (Adım Adım Toparlama)"

    potansiyel_ozet = (
        f"En iyi gördüğü net ({en_yuksek_net}) ile {ust_sinir_net} net tavanı arasında "
        f"+{net_artisi:.1f} net (+{puan_artisi:.1f} puan) büyüme alanı bulunuyor. "
        f"Yanlışları azaltarak +{yanlis_kaybi_telafi} net, kronik eksikleri kapatarak +{kronik_kazanc} net geri kazanılabilir."
    )
    ust_sinir_aciklama = (
        f"Hatasız deneme stratejisi, günlük soru hedefi ve tüm kronik konu testlerinin tamamlanmasıyla "
        f"mevcut {son['puan']} puandan {ust_sinir_puan} puana ({ust_sinir_net}/{int(maks_net)} net, ~%{ust_sinir_dilim} dilim) çıkabilir."
    )

    gunluk_baz_soru = 90 if ogrenci_turu == "LGS" else (75 if ogrenci_turu == "ARA" else 120)
    caba_senaryolari = [
        {
            "etiket": "Mevcut Tempo (Şimdi Devam Ederse)",
            "gereken_caba": f"Günde ~{int(round(gunluk_baz_soru * 0.7))} soru • mevcut tekrar düzeni",
            "hedef_net": kisa_vade_net,
            "hedef_puan": kisa_vade_puan,
            "hedef_dilim": kisa_vade_dilim,
        },
        {
            "etiket": "Tam Çaba + Eksik Konu Kampı (4–6 Hafta)",
            "gereken_caba": f"Günde {gunluk_baz_soru}–{gunluk_baz_soru + 20} soru + günde 1 adet 20 soruluk telafi testi + haftada 4 deneme",
            "hedef_net": tam_caba_net,
            "hedef_puan": tam_caba_puan,
            "hedef_dilim": tam_caba_dilim,
        },
        {
            "etiket": "Üst Sınırı Zorlarsa (Maksimum Tavan)",
            "gereken_caba": f"Günde {gunluk_baz_soru + 30}+ soru + yanlış oranı <%10 boş disiplini + tüm zayıf ders telafileri",
            "hedef_net": ust_sinir_net,
            "hedef_puan": ust_sinir_puan,
            "hedef_dilim": ust_sinir_dilim,
        },
    ]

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
                "metin": "LGS Skill Gaps & Lise Türü Yönlendirmesi",
                "url": f"/skill-gaps?ogrenci_id={ogrenci_id or 1}",
            }
        )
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
        "maks_net": maks_net,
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
        "tamamlanan_eksik_konular": tamamlanan_eksik_konular,
        "grafik": grafik,
        "ders_degisim_grafik": ders_degisim_grafik,
        "ders_tekil_grafikler": ders_tekil_grafikler,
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
            "caba_senaryolari": caba_senaryolari,
        },
        "potansiyel": {
            "duzey": potansiyel_duzey,
            "puan_artisi": puan_artisi,
            "net_artisi": net_artisi,
            "hedef_bandi": hedef_bandi,
            "ozet": potansiyel_ozet,
        },
        "beklenti": {
            "kisa_vade_net": kisa_vade_net,
            "kisa_vade_puan": kisa_vade_puan,
            "kisa_vade_dilim": kisa_vade_dilim,
            "tam_caba_net": tam_caba_net,
            "tam_caba_puan": tam_caba_puan,
            "tam_caba_dilim": tam_caba_dilim,
            "ust_sinir_net": ust_sinir_net,
            "ust_sinir_puan": ust_sinir_puan,
            "ust_sinir_dilim": ust_sinir_dilim,
            "ust_sinir_aciklama": ust_sinir_aciklama,
            "hedef_bandi": hedef_bandi,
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
