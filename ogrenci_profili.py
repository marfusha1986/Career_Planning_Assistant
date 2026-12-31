from datetime import datetime
import math
import re
from flask import Blueprint, g, jsonify, render_template, redirect, url_for, flash, request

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
    ogrenci_konu_giderilme_tarihleri_getir,
    rehber_konu_tekrar_cozdur,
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
        def _kurum_denemesi_mi(ad_str):
            d_n = _takip_norm_tr(ad_str or "")
            return ("ozgun deneme" not in d_n) and ("(ogrenci cozumu)" not in d_n)

        for r in cursor.fetchall():
            if not _kurum_denemesi_mi(r[2]):
                continue
            idx = len(denemeler) + 1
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
                    "created_at": r[15],
                }
            )

        cursor.execute(
            f"""
            SELECT s.score_id, e.deneme_adi, s.oturum, s.ders_adi,
                   s.dogru_sayisi, s.yanlis_sayisi, NVL(s.bos_sayisi, 0), s.ders_neti,
                   e.created_at
            FROM {SCHEMA}.exam_score_subjects s
            JOIN {SCHEMA}.exam_scores e ON e.score_id = s.score_id
            WHERE e.ogrenci_id = :1
            ORDER BY s.score_id ASC, s.detail_id ASC
            """,
            (int(ogrenci_id),),
        )
        for r in cursor.fetchall():
            if not _kurum_denemesi_mi(r[1]):
                continue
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
                    "deneme_tarihi": r[8],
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
        try:
            cursor.execute(
                f"""
                SELECT cozum_id, cozum_turu, baslik, sinav_turu, ders_adi, konu_adi,
                       toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                       net_sayisi, basari_yuzde, puan, yuzdelik_dilim, created_at,
                       NVL(test_no, 1), cozum_modu
                FROM {SCHEMA}.ogrenci_cozum_kayitlari
                WHERE ogrenci_id = :1
                ORDER BY cozum_id DESC
                """,
                (int(ogrenci_id),),
            )
        except Exception:
            cursor.execute(
                f"""
                SELECT cozum_id, cozum_turu, baslik, sinav_turu, ders_adi, konu_adi,
                       toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                       net_sayisi, basari_yuzde, puan, yuzdelik_dilim, created_at,
                       NVL(test_no, 1)
                FROM {SCHEMA}.ogrenci_cozum_kayitlari
                WHERE ogrenci_id = :1
                ORDER BY cozum_id DESC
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
                    "cozum_modu": (str(r[16]).strip().upper() if len(r) > 16 and r[16] else None),
                    "toplam_soru": int(r[6] or 0),
                    "dogru": int(r[7] or 0),
                    "yanlis": int(r[8] or 0),
                    "bos": int(r[9] or 0),
                    "net": round(float(r[10] or 0), 2),
                    "basari_yuzde": round(float(r[11] or 0), 1),
                    "puan": round(float(r[12]), 2) if r[12] is not None else None,
                    "dilim": round(float(r[13]), 2) if r[13] is not None else None,
                    "tarih": _tarih_str(r[14]) if r[14] else "",
                    "created_at": r[14],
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


def _kronik_konulari_analiz_et(
    konu_kayitlari,
    ders_satirlari=None,
    ogrenci_turu="LGS",
    giderilme_tarihleri=None,
):
    """
    Birden fazla denemede tekrarlanan veya çözülen konuları tarihe göre ayırır.
    Giderilmiş (IYI / giderildi_mi=1 / giderilme_tarihi >= deneme_tarihi) kayıtlar
    gelecekteki denemelerde kısır döngü oluşturmaz; yalnızca son giderilmeden sonraki
    yeni hatalar kronik eksik olarak değerlendirilir.
    """
    giderilme_map = giderilme_tarihleri or {}
    konu_haritasi = {}
    for k in konu_kayitlari or []:
        anahtar = ((k.get("ders_adi") or "").strip(), (k.get("konu_adi") or "").strip())
        konu_haritasi.setdefault(anahtar, []).append(k)

    kronik = []
    duzelen = []
    duzelen_anahtar = set()
    aktif_kronik_dersler = set()
    ders_giderilme_son_dt: dict[str, Any] = {}
    for (gd_d, _gd_k), gd_dt in giderilme_map.items():
        if gd_d and gd_dt is not None:
            if gd_d not in ders_giderilme_son_dt or gd_dt > ders_giderilme_son_dt[gd_d]:
                ders_giderilme_son_dt[gd_d] = gd_dt

    for (ders, konu), kayitlar in konu_haritasi.items():
        if not konu:
            continue
        # konu_eksiklerini_getir score_id DESC sırasıyla döner -> ters çevirip kronolojik yap
        kronolojik = list(reversed(kayitlar))
        d_norm = _takip_norm_tr(ders)
        k_norm = _takip_norm_tr(konu)
        gid_dt = giderilme_map.get((d_norm, k_norm))

        def _satir_giderildi_mi(x):
            if int(x.get("giderildi_mi") or 0) == 1:
                return True
            d_t = x.get("deneme_tarihi")
            if gid_dt is not None and d_t is not None and d_t <= gid_dt:
                return True
            if x.get("eksik_durumu") == "IYI":
                not_m = str(x.get("soru_notu") or "").strip()
                if not not_m.startswith("Öğrenci interaktif çözümü:"):
                    return True
            return False

        son_iyilesme_idx = -1
        for idx_k, x_k in enumerate(kronolojik):
            if _satir_giderildi_mi(x_k):
                son_iyilesme_idx = idx_k

        aktif_kayitlar = kronolojik[son_iyilesme_idx + 1:] if son_iyilesme_idx >= 0 else kronolojik
        eksik_sayisi = sum(1 for x in aktif_kayitlar if not _satir_giderildi_mi(x))
        son_durum = (
            "IYI"
            if (not aktif_kayitlar or _satir_giderildi_mi(aktif_kayitlar[-1]))
            else ("EKSIK" if aktif_kayitlar[-1].get("eksik_durumu") == "IYI" else aktif_kayitlar[-1].get("eksik_durumu"))
        )
        hesap_kaynak = aktif_kayitlar if aktif_kayitlar else kronolojik
        top_yanlis = sum(float(x.get("yanlis") or 0) for x in hesap_kaynak)
        top_bos = sum(float(x.get("bos") or 0) for x in hesap_kaynak)
        veri = {
            "ders_adi": ders,
            "konu_adi": konu,
            "oturum": (kronolojik[-1].get("oturum") or "").strip().upper() or None,
            "tekrar_sayisi": len(hesap_kaynak),
            "eksik_sayisi": eksik_sayisi,
            "toplam_yanlis": round(top_yanlis, 1),
            "toplam_bos": round(top_bos, 1),
            "son_durum": son_durum,
        }
        if eksik_sayisi >= 1 and son_durum != "IYI":
            kronik.append(veri)
            if ders:
                aktif_kronik_dersler.add(ders.strip().lower())
                aktif_kronik_dersler.add(d_norm)
        elif son_durum == "IYI":
            duzelen_anahtar.add((ders.strip().lower(), konu.strip().lower()))
            duzelen_anahtar.add((d_norm, k_norm))
            if any(x.get("eksik_durumu") != "IYI" or int(x.get("giderildi_mi") or 0) == 1 for x in kronolojik):
                duzelen.append(veri)

    # Konu kaydı bulunmayan derslerden tarihe göre kronik konu çıkarımı:
    # Son denemede hatasız (0Y/0B) olan veya son hatası giderilme tarihinden önce kalmış dersler tekrar üretilmez.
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
                    "satirlar": [],
                },
            )
            bilgi["satirlar"].append(sat)

        for (_ot_s, d_low), bilgi in ders_ozet.items():
            satirlar_sirali = sorted(
                bilgi["satirlar"],
                key=lambda s: int(s.get("score_id") or 0),
            )
            son_satir = satirlar_sirali[-1]
            if max(0.0, float(son_satir.get("yanlis") or 0.0)) + max(0.0, float(son_satir.get("bos") or 0.0)) <= 0:
                continue

            eff_ot, kanonik_ders, konular = _katalog_konulari_ders_icin(
                bilgi["ders_adi"],
                oturum=bilgi["oturum"],
                ogrenci_turu=ogrenci_turu,
            )
            kd_low = kanonik_ders.strip().lower()
            kd_norm = _takip_norm_tr(kanonik_ders)
            d_norm_s = _takip_norm_tr(bilgi["ders_adi"])
            if d_low in aktif_kronik_dersler or kd_low in aktif_kronik_dersler or d_norm_s in aktif_kronik_dersler or kd_norm in aktif_kronik_dersler:
                continue

            ders_gid_dt = ders_giderilme_son_dt.get(kd_norm) or ders_giderilme_son_dt.get(d_norm_s)
            aktif_satirlar = []
            for sat in satirlar_sirali:
                s_dt = sat.get("deneme_tarihi")
                if ders_gid_dt is not None and s_dt is not None and s_dt <= ders_gid_dt:
                    continue
                aktif_satirlar.append(sat)
            if not aktif_satirlar:
                continue

            eksik_deneme_set = set()
            top_y = 0.0
            top_b = 0.0
            for sat in aktif_satirlar:
                sc_id = sat.get("score_id") or (len(eksik_deneme_set) + 1)
                y_v = max(0.0, float(sat.get("yanlis") or 0.0))
                b_v = max(0.0, float(sat.get("bos") or 0.0))
                if (y_v + b_v) > 0:
                    eksik_deneme_set.add(sc_id)
                top_y += y_v
                top_b += b_v

            eksik_d_say = len(eksik_deneme_set)
            if eksik_d_say <= 0 and (top_y + top_b) <= 0:
                continue

            son_satir_dt = aktif_satirlar[-1].get("deneme_tarihi")
            aday_konular = []
            for k_kat in konular:
                k_kat_norm = _takip_norm_tr(k_kat)
                if (kd_low, k_kat.strip().lower()) in duzelen_anahtar or (d_low, k_kat.strip().lower()) in duzelen_anahtar:
                    continue
                if (kd_norm, k_kat_norm) in duzelen_anahtar or (d_norm_s, k_kat_norm) in duzelen_anahtar:
                    continue
                k_gid = giderilme_map.get((kd_norm, k_kat_norm)) or giderilme_map.get((d_norm_s, k_kat_norm))
                if k_gid is not None and (son_satir_dt is None or son_satir_dt <= k_gid):
                    continue
                aday_konular.append(k_kat)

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
                        "tekrar_sayisi": max(1, len(aktif_satirlar)),
                        "eksik_sayisi": max(1, eksik_d_say),
                        "toplam_yanlis": round(top_y / secim_say, 1),
                        "toplam_bos": round(top_b / secim_say, 1),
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
        if d_norm == "paragraf":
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


def _konu_test_no_coz(kayit: dict) -> int:
    """Kayıttan geçerli test numarasını (1-20) çıkarır; eksikse başlıktan ayrıştırır."""
    ham_no = kayit.get("test_no")
    if ham_no is not None:
        try:
            n = int(ham_no)
            if 1 <= n <= 20:
                return n
        except (TypeError, ValueError):
            pass
    baslik = str(kayit.get("baslik") or "")
    m = re.search(r"\(\s*Test\s*(\d+)\s*\)", baslik, flags=re.IGNORECASE)
    if m:
        return max(1, min(20, int(m.group(1))))
    return 1


def _konu_test_ilerleme_bilgisi(cozum_gecmisi: list[dict]) -> dict[tuple[str, str], dict]:
    """
    Her (ders_adi, konu_adi) için çözülen testleri, seri ilerlemesini ve öğrenme/başarı yükselişini döndürür.
    Çözülen her test (eksik tamamlama / hızlı konu testi, başarı yüzdesi veya boş durumuna bakılmaksızın)
    `cozulen_set` içinde işaretlenir. Eksik konunun arşive kalkması için kullanılan ustalık kümesi
    (`tamamlanan_set`) ayrıca tutulur.
    """
    harita: dict[tuple[str, str], dict] = {}
    for c in cozum_gecmisi or []:
        if (c.get("cozum_turu") or "").upper() != "KONU":
            continue
        if (c.get("cozum_modu") or "").strip().upper() == "REHBER_TEKRAR":
            continue
        d_ad = " ".join(str(c.get("ders_adi") or "").strip().lower().split())
        k_ad = " ".join(str(c.get("konu_adi") or "").strip().lower().split())
        if not d_ad or not k_ad:
            continue
        t_no = _konu_test_no_coz(c)
        basari = round(float(c.get("basari_yuzde") or 0.0), 1)
        bos_say = int(c.get("bos") or 0)
        kayit = harita.setdefault(
            (d_ad, k_ad),
            {
                "cozulen_set": set(),
                "tamamlanan_set": set(),
                "test_basari": {},
                "gecmis_tersten": [],
            },
        )
        kayit["cozulen_set"].add(t_no)
        if bos_say == 0 and basari >= 75.0:
            kayit["tamamlanan_set"].add(t_no)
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


def _konu_ilerleme_bul(
    ilerleme_haritasi: dict[tuple[str, str], dict],
    ders_adi: str | None,
    konu_adi: str | None,
) -> dict:
    """Türkçe büyük/küçük harf farklarına takılmadan konu ilerleme kaydını döndürür."""
    bos_kayit = {
        "cozulen_set": set(),
        "tamamlanan_set": set(),
        "test_basari": {},
        "ilk_basari": None,
        "son_basari": None,
        "ortalama_basari": None,
        "cozulen_toplam_deneme": 0,
        "yukselis_puani": 0.0,
        "trend_noktalari": "",
    }
    if not ilerleme_haritasi:
        return bos_kayit
    d_low = " ".join(str(ders_adi or "").strip().lower().split())
    k_low = " ".join(str(konu_adi or "").strip().lower().split())
    if (d_low, k_low) in ilerleme_haritasi:
        return ilerleme_haritasi[(d_low, k_low)]

    d_norm = _takip_norm_tr(ders_adi or "")
    k_norm = _takip_norm_tr(konu_adi or "")
    if not d_norm or not k_norm:
        return bos_kayit

    birlesik_cozulen: set[int] = set()
    birlesik_tamamlanan: set[int] = set()
    birlesik_basari: dict[int, float] = {}
    birlesik_tersten: list[dict] = []
    bulundu = False
    for (hd, hk), kayit in ilerleme_haritasi.items():
        if _takip_norm_tr(hd) == d_norm and _takip_norm_tr(hk) == k_norm:
            bulundu = True
            birlesik_cozulen.update(kayit.get("cozulen_set") or ())
            birlesik_tamamlanan.update(kayit.get("tamamlanan_set") or ())
            for tn, val in (kayit.get("test_basari") or {}).items():
                birlesik_basari.setdefault(tn, val)
            birlesik_tersten.extend(kayit.get("gecmis_tersten") or [])
    if not bulundu:
        return bos_kayit

    kronolojik = list(reversed(birlesik_tersten))
    degerler = [x["basari_yuzde"] for x in kronolojik]
    ilk = degerler[0] if degerler else None
    son = degerler[-1] if degerler else None
    yukselis = round(son - ilk, 1) if len(degerler) >= 2 else 0.0
    return {
        "cozulen_set": birlesik_cozulen,
        "tamamlanan_set": birlesik_tamamlanan,
        "test_basari": birlesik_basari,
        "ilk_basari": ilk,
        "son_basari": son,
        "ortalama_basari": round(sum(degerler) / len(degerler), 1) if degerler else None,
        "cozulen_toplam_deneme": len(degerler),
        "yukselis_puani": yukselis,
        "trend_noktalari": _trend_polyline_noktalari(degerler[-10:]) if degerler else "",
    }


def konu_cozulen_harita_hazirla(cozum_gecmisi: list[dict]) -> dict[str, dict[str, float | None]]:
    """JS seçici kutuları için `norm(ders)|norm(konu) -> {test_no_str: basari}` haritası üretir."""
    harita = _konu_test_ilerleme_bilgisi(cozum_gecmisi)
    sonuc: dict[str, dict[str, float | None]] = {}
    for (d_ad, k_ad), kayit in harita.items():
        anahtar = f"{_takip_norm_tr(d_ad)}|{_takip_norm_tr(k_ad)}"
        hedef = sonuc.setdefault(anahtar, {})
        test_basari = kayit.get("test_basari") or {}
        for t_no in sorted(kayit.get("cozulen_set") or ()):
            hedef[str(t_no)] = test_basari.get(t_no)
    return sonuc


def deneme_cozumlerini_esle_ve_isaretle(
    cozum_gecmisi: list[dict] | None,
    hazir_denemeler: list[dict] | None = None,
    meb_sinav_havuzu: list[dict] | None = None,
    sistem_denemeleri: list[dict] | None = None,
    ek_deneme_kayitlari: list[dict] | None = None,
) -> dict[str, int]:
    """
    Öğrencinin çözdüğü tüm denemeleri (Özgün Deneme, MEB Sınav Havuzu, Rehber Sistem Denemesi)
    istisnasız olarak eşleştirip her öğe üzerinde `cozuldu` ve `cozum_ozet` alanlarını işaretler.
    """
    kayitlar: list[dict] = []

    def _kayit_ekle(ham: dict, varsayilan_mod: str = ""):
        baslik_raw = str(ham.get("baslik") or ham.get("deneme_adi") or "").strip()
        if not baslik_raw:
            return
        baslik_temiz = re.sub(r"\s*\(\s*Öğrenci Çözümü\s*\)\s*$", "", baslik_raw, flags=re.IGNORECASE).strip()
        baslik_norm = _takip_norm_tr(baslik_temiz)
        tur = str(ham.get("sinav_turu") or "").strip().upper()
        if tur == "ARA":
            tur = "SDS"
        m_no = re.search(r"#\s*(\d+)\b", baslik_temiz)
        numara = int(m_no.group(1)) if m_no else None
        raw_tno = ham.get("test_no")
        try:
            t_no = int(raw_tno) if raw_tno is not None else None
        except (TypeError, ValueError):
            t_no = None
        ozet = None
        if ham.get("basari_yuzde") is not None or ham.get("net") is not None or ham.get("ana_net") is not None or ham.get("puan") is not None:
            net_v = ham.get("net") if ham.get("net") is not None else ham.get("ana_net")
            ozet = {
                "basari_yuzde": round(float(ham.get("basari_yuzde")), 1) if ham.get("basari_yuzde") is not None else None,
                "net": round(float(net_v), 2) if net_v is not None else None,
                "puan": round(float(ham.get("puan")), 2) if ham.get("puan") is not None else None,
                "tarih": ham.get("tarih") or "",
            }
        kayitlar.append(
            {
                "tur": tur,
                "baslik_norm": baslik_norm,
                "numara": numara,
                "test_no": t_no,
                "cozum_modu": str(ham.get("cozum_modu") or varsayilan_mod).strip().upper(),
                "ozet": ozet,
            }
        )

    for c in cozum_gecmisi or []:
        if (c.get("cozum_turu") or "").strip().upper() == "DENEME":
            _kayit_ekle(c)

    for ek in ek_deneme_kayitlari or []:
        _kayit_ekle(ek)

    ozgun_say = 0
    for d in hazir_denemeler or []:
        d_tur = str(d.get("sinav_turu") or "").strip().upper()
        if d_tur == "ARA":
            d_tur = "SDS"
        d_no = int(d.get("deneme_no") or 0)
        d_baslik_norm = _takip_norm_tr(d.get("baslik") or "")
        eslesen = None
        for rec in kayitlar:
            tur_uyumlu = (not rec["tur"]) or (rec["tur"] == d_tur)
            if not tur_uyumlu:
                continue
            if rec["baslik_norm"] == d_baslik_norm:
                eslesen = rec
                break
            if "ozgun deneme" in rec["baslik_norm"] and (rec["numara"] == d_no or rec["test_no"] == d_no):
                eslesen = rec
                break
            if rec["cozum_modu"] == "OZGUN_DENEME" and (rec["numara"] == d_no or rec["test_no"] == d_no):
                eslesen = rec
                break
        d["cozuldu"] = eslesen is not None
        d["cozum_ozet"] = (eslesen or {}).get("ozet")
        if d["cozuldu"]:
            ozgun_say += 1

    meb_say = 0
    for ms in meb_sinav_havuzu or []:
        ms_id = int(ms.get("sinav_id") or 0)
        ms_tur = str(ms.get("sinav_turu") or ms.get("kademe") or "").strip().upper()
        ms_baslik_norm = _takip_norm_tr(ms.get("baslik") or "")
        eslesen = None
        for rec in kayitlar:
            tur_uyumlu = (not rec["tur"]) or (not ms_tur) or (rec["tur"] == ms_tur)
            if tur_uyumlu and rec["baslik_norm"] == ms_baslik_norm:
                eslesen = rec
                break
            if rec["baslik_norm"] == f"meb guncel sinav #{ms_id}":
                eslesen = rec
                break
            if rec["cozum_modu"] == "MEB_DENEME" and rec["test_no"] == ms_id and tur_uyumlu:
                eslesen = rec
                break
        ms["cozuldu"] = eslesen is not None
        ms["cozum_ozet"] = (eslesen or {}).get("ozet")
        if ms["cozuldu"]:
            meb_say += 1

    sistem_say = 0
    for sd in sistem_denemeleri or []:
        sd_id = int(sd.get("deneme_id") or 0)
        sd_tur = str(sd.get("sinav_turu") or "").strip().upper()
        sd_baslik_norm = _takip_norm_tr(sd.get("deneme_adi") or "")
        eslesen = None
        for rec in kayitlar:
            tur_uyumlu = (not rec["tur"]) or (not sd_tur) or (rec["tur"] == sd_tur)
            if tur_uyumlu and rec["baslik_norm"] == sd_baslik_norm:
                eslesen = rec
                break
            if rec["baslik_norm"] == f"sistem denemesi #{sd_id}":
                eslesen = rec
                break
            if rec["cozum_modu"] == "SISTEM_DENEME" and rec["test_no"] == sd_id:
                eslesen = rec
                break
        sd["cozuldu"] = eslesen is not None
        sd["cozum_ozet"] = (eslesen or {}).get("ozet")
        if sd["cozuldu"]:
            sistem_say += 1

    return {
        "ozgun": ozgun_say,
        "meb": meb_say,
        "sistem": sistem_say,
        "toplam": ozgun_say + meb_say + sistem_say,
    }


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
    son_giderilme_dt = zaman_bilgileri.get("son_giderilme_tarihleri") or {}
    son_konu_dt = zaman_bilgileri.get("son_konu_test_tarihleri") or {}
    son_konu_hata_dt = zaman_bilgileri.get("son_konu_hata_tarihleri") or {}
    son_ders_hata_dt = zaman_bilgileri.get("son_ders_hata_tarihleri") or {}
    son_deneme_dt = zaman_bilgileri.get("son_deneme_tarihi")

    kronik_test_plani = []
    tamamlanan_konu_plani = []
    gorulen_konu_anahtari = set()
    tamamlanan_anahtarlar = set()

    def _konu_plan_ogesi_olustur(k_obj, e_tur_v, min_tarih=None):
        d_norm = _takip_norm_tr(k_obj.get("ders_adi") or "")
        k_norm = _takip_norm_tr(k_obj.get("konu_adi") or "")
        if min_tarih is not None:
            filtreli_gecmis = [
                c for c in gecmis
                if c.get("created_at") is None or c.get("created_at") > min_tarih
            ]
            yerel_harita = _konu_test_ilerleme_bilgisi(filtreli_gecmis)
            bilgi_v = _konu_ilerleme_bul(
                yerel_harita,
                k_obj.get("ders_adi"),
                k_obj.get("konu_adi"),
            )
        else:
            bilgi_v = _konu_ilerleme_bul(
                ilerleme_haritasi,
                k_obj.get("ders_adi"),
                k_obj.get("konu_adi"),
            )
        cozulen_set_v = bilgi_v["cozulen_set"]
        tamamlanan_set_v = bilgi_v.get("tamamlanan_set", cozulen_set_v)
        cozulen_10_v = sum(1 for t in range(1, 11) if t in cozulen_set_v)
        tamamlanan_10_v = sum(1 for t in range(1, 11) if t in tamamlanan_set_v)
        siradaki_v = next((i for i in range(1, 21) if i not in cozulen_set_v), 1)
        durum_b = konu_arsiv_harita.get((d_norm, k_norm)) or {}
        arsiv_say = int(durum_b.get("arsiv_sayisi") or 0)
        bekleyen_y = int(durum_b.get("bekleyen_yanlis") or 0)
        bekleyen_b = int(durum_b.get("bekleyen_bos") or 0)
        return {
            "konu": k_obj,
            "sinav_turu": e_tur_v,
            "cozulen_testler": sorted(cozulen_set_v),
            "tamamlanan_testler": sorted(tamamlanan_set_v),
            "test_basari": bilgi_v["test_basari"],
            "cozulen_ilk10_sayisi": cozulen_10_v,
            "tamamlanan_ilk10_sayisi": tamamlanan_10_v,
            "ilerleme_yuzde": int(round((cozulen_10_v / 10.0) * 100.0)),
            "ilk_basari": bilgi_v.get("ilk_basari"),
            "son_basari": bilgi_v.get("son_basari"),
            "ortalama_basari": bilgi_v.get("ortalama_basari"),
            "cozulen_toplam_deneme": bilgi_v.get("cozulen_toplam_deneme", 0),
            "yukselis_puani": bilgi_v.get("yukselis_puani", 0.0),
            "trend_noktalari": bilgi_v.get("trend_noktalari", ""),
            "siradaki_test_no": siradaki_v,
            "son_cozulen_test_no": max(cozulen_set_v) if cozulen_set_v else 1,
            "arsiv_soru_sayisi": arsiv_say,
            "bekleyen_yanlis_sayisi": bekleyen_y,
            "bekleyen_bos_sayisi": bekleyen_b,
        }

    # Rehber tarafından tekrar çözme atanan konular (sınav kaydı olmasa da) aktif listeye eklenir
    mevcut_anahtar = {
        (_takip_norm_tr(x.get("ders_adi") or ""), _takip_norm_tr(x.get("konu_adi") or ""))
        for x in kaynak_konular
    }
    for c in gecmis:
        if (c.get("cozum_modu") or "").strip().upper() != "REHBER_TEKRAR":
            continue
        d_ad = (c.get("ders_adi") or "").strip()
        k_ad = (c.get("konu_adi") or "").strip()
        d_low_r, k_low_r = _takip_norm_tr(d_ad), _takip_norm_tr(k_ad)
        if not d_low_r or not k_low_r or (d_low_r, k_low_r) in mevcut_anahtar:
            continue
        mevcut_anahtar.add((d_low_r, k_low_r))
        kaynak_konular.append(
            {
                "ders_adi": d_ad,
                "konu_adi": k_ad,
                "oturum": c.get("sinav_turu") or tur,
                "tekrar_sayisi": 1,
                "toplam_yanlis": int(c.get("yanlis") or 0),
                "toplam_bos": int(c.get("bos") or 0),
                "kaynak": "Rehber Tekrar Görevi",
            }
        )

    for k in kaynak_konular:
        e_tur = _konu_sinav_turu_coz(k.get("ders_adi"), tur, k.get("oturum"))
        d_low = _takip_norm_tr(k.get("ders_adi") or "")
        k_low = _takip_norm_tr(k.get("konu_adi") or "")
        k_anahtar = (e_tur, d_low, k_low)
        if k_anahtar in gorulen_konu_anahtari:
            continue
        gorulen_konu_anahtari.add(k_anahtar)

        son_gid_v = son_giderilme_dt.get((d_low, k_low))
        dt_adaylari = [
            dt for dt in (son_gid_v, son_arsiv_dt.get((d_low, k_low)), son_konu_dt.get((d_low, k_low)))
            if dt is not None
        ]
        son_cozum_v = max(dt_adaylari) if dt_adaylari else None
        if k.get("kaynak") == "Ders Analizi":
            son_hata_v = son_konu_hata_dt.get((d_low, k_low)) or son_ders_hata_dt.get(d_low)
        elif k.get("onerilen"):
            son_hata_v = None
        else:
            son_hata_v = son_konu_hata_dt.get((d_low, k_low))

        yeni_dongu_min_dt = (
            son_gid_v if (son_gid_v is not None and son_hata_v is not None and son_hata_v > son_gid_v) else None
        )
        kt = _konu_plan_ogesi_olustur(k, e_tur, min_tarih=yeni_dongu_min_dt)

        giderildi_onayi = (
            son_gid_v is not None
            and (son_hata_v is None or son_gid_v >= son_hata_v)
        )
        cozulmus_mu = (
            kt["bekleyen_yanlis_sayisi"] == 0
            and kt["bekleyen_bos_sayisi"] == 0
            and (
                giderildi_onayi
                or (
                    kt["tamamlanan_ilk10_sayisi"] >= 10
                    and (son_hata_v is None or (son_cozum_v is not None and son_cozum_v >= son_hata_v))
                )
            )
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
        son_gid_dk = son_giderilme_dt.get((d_low, k_low))
        if kt_dk["bekleyen_yanlis_sayisi"] == 0 and kt_dk["bekleyen_bos_sayisi"] == 0 and (
            son_gid_dk is not None or kt_dk["tamamlanan_ilk10_sayisi"] >= 10
        ):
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
        if kt_c["bekleyen_yanlis_sayisi"] == 0 and kt_c["bekleyen_bos_sayisi"] == 0 and kt_c["tamamlanan_ilk10_sayisi"] >= 10:
            tamamlanan_konu_plani.append(kt_c)
            tamamlanan_anahtarlar.add((d_low, k_low))

    return kronik_test_plani, tamamlanan_konu_plani, soru_takip_arsiv


def cozulen_eksik_testler_arsivi_hazirla(
    cozum_gecmisi: list[dict] | None,
    ogrenci_turu: str = "LGS",
    limit: int = 100,
) -> list[dict]:
    """
    Eksik giderme testlerinde çözülen her testi 'Çözüldü ✓' durumuyla arşive kaldırılmak
    üzere tekilleştirilmiş (en güncel deneme bazlı) liste olarak döndürür.
    """
    tur_v = (ogrenci_turu or "LGS").strip().upper()
    arsiv: list[dict] = []
    gorulen: set[tuple[str, str, int]] = set()
    for c in cozum_gecmisi or []:
        if (c.get("cozum_turu") or "").strip().upper() != "KONU":
            continue
        mod_u = (c.get("cozum_modu") or "").strip().upper()
        if mod_u in ("HIZLI_KONU", "REHBER_TEKRAR"):
            continue
        toplam_s = int(c.get("toplam_soru") or 0)
        if mod_u in ("EKSIK_GIDERME", "EKSIK"):
            if toplam_s <= 0:
                continue
        elif toplam_s < 20:
            continue
        d_ad = str(c.get("ders_adi") or "").strip()
        k_ad = str(c.get("konu_adi") or "").strip()
        if not d_ad or not k_ad:
            continue
        t_no = _konu_test_no_coz(c)
        anahtar = (_takip_norm_tr(d_ad), _takip_norm_tr(k_ad), t_no)
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        e_tur = _konu_sinav_turu_coz(d_ad, tur_v, c.get("sinav_turu"))
        arsiv.append(
            {
                "sinav_turu": e_tur,
                "ders_adi": d_ad,
                "konu_adi": k_ad,
                "test_no": t_no,
                "dogru": int(c.get("dogru") or 0),
                "yanlis": int(c.get("yanlis") or 0),
                "bos": int(c.get("bos") or 0),
                "basari_yuzde": round(float(c.get("basari_yuzde") or 0.0), 1),
                "tarih": c.get("tarih") or "",
                "durum": "Çözüldü ✓",
            }
        )
        if len(arsiv) >= max(5, int(limit or 30)):
            break
    return arsiv


def _ders_bazli_svg_bar_grafik_olustur(
    ogeler: list[dict],
    basari_anahtari: str = "basari",
    telafi_anahtari: str | None = None,
    min_genislik: int = 680,
    slot_genislik: int = 82,
    yukseklik: int = 220,
) -> dict | None:
    """Ders bazlı SVG sütun grafik koordinatlarını tek merkezden üretir."""
    if not ogeler:
        return None
    pad_l, pad_r, pad_t, pad_b = 42, 18, 22, 46
    ic_h = yukseklik - pad_t - pad_b
    n = len(ogeler)
    w = max(min_genislik, n * slot_genislik + pad_l + pad_r)
    ic_w = w - pad_l - pad_r
    slot_w = ic_w / max(1, n)
    bar_w = max(24.0, min(58.0, slot_w * 0.56))
    taban_y = round(pad_t + ic_h, 1)

    barlar = []
    for i, item in enumerate(ogeler):
        ham_b = item.get(basari_anahtari)
        if ham_b is None and telafi_anahtari:
            ham_b = item.get(telafi_anahtari) or 0.0
        bas = max(0.0, min(100.0, float(ham_b or 0.0)))
        bh = max(3.0, (bas / 100.0) * ic_h)
        cx = pad_l + (i + 0.5) * slot_w
        x = round(cx - bar_w / 2.0, 1)
        y = round(pad_t + ic_h - bh, 1)
        ad = str(item.get("ders_adi") or "Genel")
        kisa = (ad[:12] + "…") if len(ad) > 13 else ad
        kayit = {
            "x": x,
            "y": y,
            "cx": round(cx, 1),
            "bar_w": round(bar_w, 1),
            "bar_h": round(bh, 1),
            "ders_adi": ad,
            "kisa_ad": kisa,
            "basari": round(bas, 1),
            "dogru": int(item.get("dogru") or 0),
            "yanlis": int(item.get("yanlis") or 0),
            "bos": int(item.get("bos") or 0),
            "cozum_sayisi": int(item.get("cozum_sayisi") or 0),
            "renk": item.get("renk") or "#0ea5e9",
        }
        if "ort_net" in item:
            kayit["ort_net"] = item["ort_net"]
        if telafi_anahtari:
            kayit["telafi_yuzde"] = int(item.get(telafi_anahtari) or 0)
        barlar.append(kayit)

    yatay = [
        {"y": round(pad_t + ic_h - (val / 100.0) * ic_h, 1), "val": f"%{val}"}
        for val in (0, 25, 50, 75, 100)
    ]
    return {
        "width": w,
        "height": yukseklik,
        "ders_width": w,
        "pad_l": pad_l,
        "pad_r": pad_r,
        "pad_t": pad_t,
        "pad_b": pad_b,
        "taban_y": taban_y,
        "barlar": barlar,
        "yatay": yatay,
        "yatay_izgiler": yatay,
    }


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

    ders_svg = _ders_bazli_svg_bar_grafik_olustur(
        ders_listesi,
        basari_anahtari="basari",
        min_genislik=680,
        slot_genislik=82,
        yukseklik=h,
    ) or {}
    return {
        "width": w,
        "height": h,
        "ders_width": ders_svg.get("ders_width", w),
        "pad_l": pad_l,
        "pad_r": pad_r,
        "pad_t": pad_t,
        "pad_b": pad_b,
        "taban_y": ders_svg.get("taban_y", round(pad_t + ic_h, 1)),
        "barlar": barlar,
        "ders_barlari": ders_svg.get("barlar", []),
        "ders_tablosu": ders_listesi,
        "yatay_izgiler": ders_svg.get("yatay_izgiler", []),
    }


def ogrenci_interaktif_analiz_ozeti_hazirla(
    cozum_gecmisi: list[dict] | None,
    kronik_test_plani: list[dict] | None = None,
    tamamlanan_konu_plani: list[dict] | None = None,
    soru_takip_arsiv: dict | None = None,
    interaktif_grafik: dict | None = None,
) -> dict:
    """
    Öğrencinin portalda çözdüğü interaktif telafi (eksik giderme) testleri, hızlı konu testleri,
    interaktif denemeler ve soru takip havuzu verilerinden ilerleme & başarı analizi üretir.
    """
    gecmis = list(cozum_gecmisi or [])
    kronik = list(kronik_test_plani or [])
    tamam = list(tamamlanan_konu_plani or [])
    arsiv = dict(soru_takip_arsiv or {})
    grafik_v = interaktif_grafik if interaktif_grafik is not None else interaktif_cozum_grafik_hazirla(gecmis)

    toplam_test_deneme = len(gecmis)
    konu_say = sum(1 for c in gecmis if (c.get("cozum_turu") or "").upper() == "KONU")
    deneme_say = sum(1 for c in gecmis if (c.get("cozum_turu") or "").upper() != "KONU")
    rehber_tekrar_say = sum(
        1 for c in gecmis if (c.get("cozum_modu") or "").strip().upper() == "REHBER_TEKRAR"
    )

    toplam_soru = sum(int(c.get("toplam_soru") or 0) for c in gecmis)
    toplam_dogru = sum(int(c.get("dogru") or 0) for c in gecmis)
    toplam_yanlis = sum(int(c.get("yanlis") or 0) for c in gecmis)
    toplam_bos = sum(int(c.get("bos") or 0) for c in gecmis)
    genel_basari = round((toplam_dogru / max(1, toplam_soru)) * 100.0, 1) if toplam_soru > 0 else 0.0

    aktif_eksik_say = len(kronik)
    tamamlanan_say = len(tamam)
    toplam_telafi_konu = aktif_eksik_say + tamamlanan_say
    telafi_tamamlama_yuzde = (
        int(round((tamamlanan_say / toplam_telafi_konu) * 100.0)) if toplam_telafi_konu > 0 else 0
    )

    takip_cozulen = int(arsiv.get("toplam_cozulen") or 0)
    arsivlenen_soru = int(arsiv.get("toplam_arsivlenen") or 0)
    bekleyen_hata = int(arsiv.get("toplam_bekleyen_yanlis") or 0)

    kronolojik = list(reversed(gecmis))
    basarilar = [round(float(c.get("basari_yuzde") or 0.0), 1) for c in kronolojik]
    n_k = len(basarilar)
    ilk_basari = basarilar[0] if n_k else None
    son_basari = basarilar[-1] if n_k else None
    ort_basari = round(sum(basarilar) / n_k, 1) if n_k else 0.0

    if n_k >= 4:
        yari = n_k // 2
        ilk_y = sum(basarilar[:yari]) / max(1, yari)
        son_y = sum(basarilar[yari:]) / max(1, n_k - yari)
    elif n_k >= 2:
        ilk_y = basarilar[0]
        son_y = basarilar[-1]
    else:
        ilk_y = basarilar[0] if n_k else 0.0
        son_y = ilk_y
    basari_farki = round(son_y - ilk_y, 1) if n_k >= 2 else 0.0

    # Eğilim etiketi ve azme göre kişiselleştirilmiş yorum ders_ilerlemeleri sonrasında üretilir
    egilim_etiket = "🎯 İnteraktif Çözüm Bekleniyor"
    egilim_renk = "notr"
    egilim_ozet = ""

    # Ders bazlı SVG bar grafiği oluşturmak için ders_ilerlemeleri hazırlandıktan sonra üretilecek
    svg_grafik = None

    # Konu bazlı telafi & soru takip ilerleme listesi
    konu_ilerlemeleri: list[dict] = []
    gorulen_k: set[tuple[str, str]] = set()
    for tamamlandi_mi, kaynak_liste in ((False, kronik), (True, tamam)):
        for item in kaynak_liste:
            k_obj = item.get("konu") or {}
            d_ad = str(k_obj.get("ders_adi") or "").strip()
            k_ad = str(k_obj.get("konu_adi") or "").strip()
            if not d_ad or not k_ad:
                continue
            anahtar = (_takip_norm_tr(d_ad), _takip_norm_tr(k_ad))
            if anahtar in gorulen_k:
                continue
            gorulen_k.add(anahtar)
            bek_say = int(item.get("bekleyen_yanlis_sayisi") or 0) + int(item.get("bekleyen_bos_sayisi") or 0)
            coz_10 = int(item.get("cozulen_ilk10_sayisi") or 0)
            arsiv_s = int(item.get("arsiv_soru_sayisi") or 0)
            rehber_mi = str(k_obj.get("kaynak") or "") == "Rehber Tekrar Görevi"
            if tamamlandi_mi:
                durum_et = "Çözüldü ✓"
                durum_sinif = "tamam"
            elif bek_say > 0:
                durum_et = f"Hata Tekrarı ({bek_say})"
                durum_sinif = "uyari"
            elif rehber_mi:
                durum_et = "Rehber Tekrarı"
                durum_sinif = "uyari"
            elif coz_10 > 0:
                durum_et = "Devam Ediyor"
                durum_sinif = "aktif"
            else:
                durum_et = "Başlanmadı"
                durum_sinif = "bekliyor"
            konu_ilerlemeleri.append(
                {
                    "sinav_turu": item.get("sinav_turu") or "LGS",
                    "ders_adi": d_ad,
                    "konu_adi": k_ad,
                    "cozulen_10": coz_10,
                    "ilerleme_yuzde": int(item.get("ilerleme_yuzde") or 0),
                    "ilk_basari": item.get("ilk_basari"),
                    "son_basari": item.get("son_basari"),
                    "yukselis_puani": round(float(item.get("yukselis_puani") or 0.0), 1),
                    "bekleyen_hata": bek_say,
                    "arsiv_soru": arsiv_s,
                    "siradaki_test_no": int(item.get("siradaki_test_no") or 1),
                    "tamamlandi_mi": tamamlandi_mi,
                    "durum_etiket": durum_et,
                    "durum_sinif": durum_sinif,
                }
            )

    konu_ilerlemeleri.sort(
        key=lambda x: (
            1 if x["tamamlandi_mi"] else 0,
            -x["bekleyen_hata"],
            -x["cozulen_10"],
            -x["arsiv_soru"],
        )
    )

    # Ders bazlı özet (konular arttıkça ekranın karışmaması için tüm yüzdeler ders düzeyinde toplanır)
    ders_map: dict[str, dict] = {}

    def _ders_kaydi(d_isim: str, s_tur: str = "LGS") -> dict:
        anahtar_d = _takip_norm_tr(d_isim)
        if anahtar_d not in ders_map:
            renk_d = _DERS_BAR_RENKLERI.get(d_isim.strip().lower()) or _YEDEK_BAR_PALETI[len(ders_map) % len(_YEDEK_BAR_PALETI)]
            ders_map[anahtar_d] = {
                "ders_adi": d_isim,
                "sinav_turu": s_tur,
                "renk": renk_d,
                "cozum_sayisi": 0,
                "toplam_soru": 0,
                "dogru": 0,
                "yanlis": 0,
                "bos": 0,
                "toplam_konu": 0,
                "tamamlanan_konu": 0,
                "aktif_konu": 0,
                "telafi_yuzde_toplam": 0,
                "arsiv_soru": 0,
                "bekleyen_hata": 0,
                "hedef_konu": "",
                "hedef_test_no": 1,
                "hedef_sinav_turu": s_tur,
            }
        return ders_map[anahtar_d]

    for c in gecmis:
        ham_d = str(c.get("ders_adi") or "").strip()
        etiket_d = ham_d if ham_d else f"{(c.get('sinav_turu') or 'Genel').strip().upper()} Deneme"
        s_tur_c = str(c.get("sinav_turu") or "LGS").strip().upper()
        dk = _ders_kaydi(etiket_d, s_tur_c)
        dk["cozum_sayisi"] += 1
        dk["toplam_soru"] += int(c.get("toplam_soru") or 0)
        dk["dogru"] += int(c.get("dogru") or 0)
        dk["yanlis"] += int(c.get("yanlis") or 0)
        dk["bos"] += int(c.get("bos") or 0)

    for ki in konu_ilerlemeleri:
        dk = _ders_kaydi(ki["ders_adi"], ki["sinav_turu"])
        dk["toplam_konu"] += 1
        if ki["tamamlandi_mi"]:
            dk["tamamlanan_konu"] += 1
            dk["telafi_yuzde_toplam"] += 100
        else:
            dk["aktif_konu"] += 1
            dk["telafi_yuzde_toplam"] += int(ki["ilerleme_yuzde"] or 0)
            if not dk["hedef_konu"]:
                dk["hedef_konu"] = ki["konu_adi"]
                dk["hedef_test_no"] = ki["siradaki_test_no"]
                dk["hedef_sinav_turu"] = ki["sinav_turu"]
        dk["arsiv_soru"] += int(ki["arsiv_soru"] or 0)
        dk["bekleyen_hata"] += int(ki["bekleyen_hata"] or 0)

    ders_ilerlemeleri: list[dict] = []
    for dk in ders_map.values():
        top_s = dk["toplam_soru"]
        basari_d = round((dk["dogru"] / max(1, top_s)) * 100.0, 1) if top_s > 0 else None
        top_k = dk["toplam_konu"]
        if top_k > 0:
            telafi_y = int(round(dk["telafi_yuzde_toplam"] / top_k))
        elif basari_d is not None:
            telafi_y = int(round(basari_d))
        else:
            telafi_y = 0
        if top_k > 0 and dk["aktif_konu"] == 0:
            d_et, d_sn = "Tamamlandı ✓", "tamam"
        elif dk["bekleyen_hata"] > 0:
            d_et, d_sn = f"Hata Tekrarı ({dk['bekleyen_hata']})", "uyari"
        elif dk["cozum_sayisi"] > 0 or dk["tamamlanan_konu"] > 0:
            d_et, d_sn = "Devam Ediyor", "aktif"
        else:
            d_et, d_sn = "Başlanmadı", "bekliyor"
        ders_ilerlemeleri.append(
            {
                **dk,
                "basari_yuzde": basari_d,
                "telafi_yuzde": max(0, min(100, telafi_y)),
                "durum_etiket": d_et,
                "durum_sinif": d_sn,
            }
        )

    ders_ilerlemeleri.sort(
        key=lambda x: (
            -x["cozum_sayisi"],
            -x["bekleyen_hata"],
            -x["aktif_konu"],
            x["ders_adi"],
        )
    )

    svg_grafik = _ders_bazli_svg_bar_grafik_olustur(
        ders_ilerlemeleri,
        basari_anahtari="basari_yuzde",
        telafi_anahtari="telafi_yuzde",
        min_genislik=680,
        slot_genislik=88,
        yukseklik=216,
    )

    toplam_telafi_ders = sum(1 for d in ders_ilerlemeleri if d["toplam_konu"] > 0)
    tamamlanan_ders_say = sum(
        1 for d in ders_ilerlemeleri if d["toplam_konu"] > 0 and d["aktif_konu"] == 0
    )
    ders_telafi_yuzde = (
        int(round(sum(d["telafi_yuzde"] for d in ders_ilerlemeleri if d["toplam_konu"] > 0) / max(1, toplam_telafi_ders)))
        if toplam_telafi_ders > 0
        else telafi_tamamlama_yuzde
    )

    cozulen_dersler = [d for d in ders_ilerlemeleri if d["basari_yuzde"] is not None]
    en_guclu_d = max(cozulen_dersler, key=lambda d: (d["basari_yuzde"], d["toplam_soru"])) if cozulen_dersler else None
    en_zayif_d = min(cozulen_dersler, key=lambda d: (d["basari_yuzde"], -d["bekleyen_hata"])) if len(cozulen_dersler) >= 2 else (cozulen_dersler[0] if cozulen_dersler and cozulen_dersler[0]["basari_yuzde"] < 70.0 else None)

    yuksek_azim = toplam_test_deneme >= 20 or toplam_soru >= 400
    orta_azim = toplam_test_deneme >= 6 or toplam_soru >= 120

    kritik_notlar: list[str] = []
    if bekleyen_hata > 0:
        kritik_notlar.append(
            f"Ancak hata havuzunda çözülmeyi bekleyen {bekleyen_hata} yanlış/boş sorun var; "
            "bunları temizlemeden konuyu gerçekten kapatmış sayılmazsın."
        )
    if rehber_tekrar_say > 0:
        kritik_notlar.append(
            f"Rehber öğretmenin yetersiz görüp yeniden açtığı {rehber_tekrar_say} tekrar görevi seni bekliyor — "
            "bu testlerde dikkat ve özeni artırmalısın."
        )
    if en_zayif_d and en_zayif_d["basari_yuzde"] < 70.0 and (not en_guclu_d or en_zayif_d["ders_adi"] != en_guclu_d["ders_adi"] or en_zayif_d["basari_yuzde"] < 65.0):
        kritik_notlar.append(
            f"Öte yandan {en_zayif_d['ders_adi']} dersinde %{en_zayif_d['basari_yuzde']} oranıyla geridesin; "
            "iyi olduğun derslere sığınmak yerine doğrudan bu açığın üzerine gitmelisin."
        )
    if toplam_bos >= max(5, int(toplam_soru * 0.15)) and toplam_soru >= 20:
        kritik_notlar.append(
            f"Toplam {toplam_bos} boş bıraktığın soru dikkat çekiyor; bilmediğin kavramları pas geçmek yerine temel özete dön."
        )

    if n_k == 0:
        egilim_etiket = "🎯 İnteraktif Çözüm Bekleniyor"
        egilim_renk = "notr"
        if aktif_eksik_say > 0:
            egilim_ozet = (
                f"Şu an {aktif_eksik_say} eksik konun çözüm bekliyor ama henüz ilk adımı atmadın. "
                "Ertelemeden ilk 20 soruluk testini başlat ki azmini somut netlere dönüştürelim."
            )
        else:
            egilim_ozet = (
                "Henüz interaktif telafi veya konu testi çözmedin. İlk 20 soruluk testini çözdüğünde "
                "çabana özel değerlendirme ve ders bazlı grafik burada açılır."
            )
    elif n_k == 1:
        egilim_etiket = "🎯 İlk Adım Atıldı" if (son_basari or 0) >= 60.0 else "⚠️ Zorlu Başlangıç — Azmi Artır"
        egilim_renk = "notr" if (son_basari or 0) >= 60.0 else "dusus"
        temel_1 = (
            f"İlk interaktif oturumda %{son_basari} başarı elde ettin ({toplam_soru} soru). "
            + (
                "İyi bir kıvılcım yakaladın ama tek test gerçek istikrarı göstermez; seri devam etmeli."
                if (son_basari or 0) >= 60.0
                else "İlk ölçümün düşük gelmesi moralini bozmasın; yanlışlarını gözden geçirip temponu sertleştir."
            )
        )
        egilim_ozet = " ".join([temel_1] + kritik_notlar[:1])
    elif basari_farki >= 5.0 or (son_y >= 75.0 and basari_farki >= 0.0):
        egilim_etiket = "🚀 İnteraktif Başarı Yükseliyor"
        egilim_renk = "yukselis"
        if yuksek_azim:
            ovgu = (
                f"Tam {toplam_test_deneme} oturumda {toplam_soru} soru çözerek gerçek bir çalışma azmi ortaya koydun ve "
                f"başarını {basari_farki:+.1f} puan yukarı taşıdın (son ortalama %{round(son_y, 1)})."
            )
        elif orta_azim:
            ovgu = (
                f"{toplam_test_deneme} oturumluk düzenli emeğin karşılığını vermeye başladı; "
                f"başarın {basari_farki:+.1f} puan yükselerek %{round(son_y, 1)} bandına çıktı."
            )
        else:
            ovgu = (
                f"Başarın {basari_farki:+.1f} puan yükseldi (son ölçüm %{round(son_y, 1)}) ancak henüz {toplam_test_deneme} oturum ({toplam_soru} soru) "
                "ile azmin başlangıç aşamasında; bu çıkışı kalıcı kılmak için hacmi artırmalısın."
            )
        ekstra = []
        if en_guclu_d and en_guclu_d["basari_yuzde"] >= 75.0:
            ekstra.append(f"Özellikle {en_guclu_d['ders_adi']} dersindeki %{en_guclu_d['basari_yuzde']} performansın lokomotif görevi görüyor.")
        if kritik_notlar:
            ekstra.append(kritik_notlar[0])
        elif son_y < 75.0:
            ekstra.append(f"Yükseliş güzel olsa da %{round(son_y, 1)} seviyesi hedef için yeterli değil; %80 üstünü zorlamalısın.")
        elif aktif_eksik_say > 0:
            ekstra.append(f"Şimdi sırada bekleyen {aktif_eksik_say} eksik konuyu da aynı kararlılıkla kapatmak var.")
        egilim_ozet = " ".join([ovgu] + ekstra)
    elif son_y >= 75.0:
        egilim_etiket = "🛡️ Güçlü Telafi İstikrarı"
        egilim_renk = "yukselis"
        if yuksek_azim:
            ovgu = (
                f"Disiplinin takdire değer: {toplam_test_deneme} oturum ({toplam_soru} soru) boyunca tempoyu hiç düşürmedin, "
                f"son çözümlerde %{round(son_y, 1)} ile kaya gibi bir istikrar kurup {arsivlenen_soru} soruyu kalıcı arşive kazıdın."
            )
            if en_guclu_d:
                ovgu += f" {en_guclu_d['ders_adi']} (%{en_guclu_d['basari_yuzde']}) başta olmak üzere kontrol sende."
            if kritik_notlar:
                yorum_ek = kritik_notlar[0]
            elif aktif_eksik_say > 0:
                yorum_ek = (
                    f"Yine de önünde hâlâ {aktif_eksik_say} açık eksik konu duruyor; bu yüksek azmini gevşetmeden hepsini sıfırla."
                )
            else:
                yorum_ek = "Bu azim ve istikrarla zor denemelerde bile sürprizlere yer bırakmazsın; süreli tam denemelerde hızını keskinleştir."
        elif orta_azim:
            ovgu = (
                f"{toplam_test_deneme} oturumda %{round(son_y, 1)} ortalama yakalaman güzel bir kararlılık göstergesi "
                f"({arsivlenen_soru} soru arşivlendi)."
            )
            if kritik_notlar:
                yorum_ek = kritik_notlar[0]
            else:
                yorum_ek = (
                    "Ancak bu istikrarın tesadüf kalmaması için soru hacmini günlük yeni 20'li setlerle biraz daha büyütmelisin."
                )
        else:
            ovgu = (
                f"Son testlerde %{round(son_y, 1)} gibi yüksek bir oran yakalasan da toplamda sadece {toplam_test_deneme} oturum ({toplam_soru} soru) çözdün."
            )
            yorum_ek = kritik_notlar[0] if kritik_notlar else (
                "Az soru çözerek yüksek yüzde korumak seni yanıltmasın; gerçek azim farklı ders ve zorluklarda da bu oranı sürdürebilmektir."
            )
        egilim_ozet = f"{ovgu} {yorum_ek}".strip()
    elif basari_farki <= -5.0:
        egilim_etiket = "⚠️ Telafi Tekrarı Önerilir"
        egilim_renk = "dusus"
        if yuksek_azim:
            govde = (
                f"Çok emek veriyorsun ({toplam_test_deneme} oturum, {toplam_soru} soru) fakat son testlerde başarın "
                f"{basari_farki:+.1f} puan düşerek %{round(son_y, 1)} seviyesine indi. Yorulup dikkatsiz veya hızlı işaretlemeye kaymış olabilirsin; "
                "nicelik değil, hata analizi yaparak çözüm kalitesini geri kazanma zamanı."
            )
        elif orta_azim:
            govde = (
                f"Son çözümlerinde {basari_farki:+.1f} puanlık bir gerileme var (%{round(son_y, 1)}). "
                "Konuları tam sindirmeden sıradaki teste geçiyor olabilirsin; acele etmek yerine konu özetine dönüp sindirerek ilerle."
            )
        else:
            govde = (
                f"Hem az sayıda test çözdün ({toplam_test_deneme} oturum) hem de son çözümlerde {basari_farki:+.1f} puan geriledin (%{round(son_y, 1)}). "
                "Çalışma düzenini ciddiye alıp her gün en az bir 20 soruluk telafi setini eksiksiz tamamlamalısın."
            )
        egilim_ozet = " ".join([govde] + kritik_notlar[:1])
    else:
        egilim_etiket = "⚖️ Dengeli İlerleme"
        egilim_renk = "notr"
        if yuksek_azim:
            govde = (
                f"Tam {toplam_test_deneme} oturum ({toplam_soru} soru) çözerek çok ciddi bir gayret gösterdin, fakat %{ort_basari} ortalama "
                "emeklerinin henüz tam nete dönüşmediğini gösteriyor. Aynı tempoyla soru eritmek yerine yanlış yaptığın mantıkları tek tek deşifre etmelisin."
            )
        elif orta_azim:
            govde = (
                f"{toplam_test_deneme} oturumda %{ort_basari} ortalamayla istikrarlı ama orta viteste ilerliyorsun "
                f"({tamamlanan_say}/{max(1, toplam_telafi_konu)} konu tamam)."
            )
        else:
            govde = (
                f"Şu ana kadar {toplam_test_deneme} oturumda %{ort_basari} ortalama yakaladın; mevcut azmin daha yüksek bir sıçrama için henüz yeterli değil."
            )
        ekstra_d = []
        if en_guclu_d and en_zayif_d and en_guclu_d["ders_adi"] != en_zayif_d["ders_adi"]:
            ekstra_d.append(
                f"{en_guclu_d['ders_adi']} (%{en_guclu_d['basari_yuzde']}) iyi giderken {en_zayif_d['ders_adi']} (%{en_zayif_d['basari_yuzde']}) seni aşağı çekiyor."
            )
        elif kritik_notlar:
            ekstra_d.append(kritik_notlar[0])
        elif bekleyen_hata == 0:
            ekstra_d.append("Temponu bir kademe artırıp günlük çözümlerini %80 barajının üzerine taşımayı hedefle.")
        egilim_ozet = " ".join([govde] + ekstra_d)

    return {
        "veri_var_mi": bool(gecmis or takip_cozulen > 0 or toplam_telafi_konu > 0),
        "toplam_test_deneme": toplam_test_deneme,
        "konu_test_sayisi": konu_say,
        "deneme_sayisi": deneme_say,
        "rehber_tekrar_sayisi": rehber_tekrar_say,
        "toplam_soru": toplam_soru,
        "toplam_dogru": toplam_dogru,
        "toplam_yanlis": toplam_yanlis,
        "toplam_bos": toplam_bos,
        "genel_basari_yuzde": genel_basari,
        "ortalama_basari_yuzde": ort_basari,
        "ilk_basari": ilk_basari,
        "son_basari": son_basari,
        "basari_farki": basari_farki,
        "aktif_eksik_sayisi": aktif_eksik_say,
        "tamamlanan_konu_sayisi": tamamlanan_say,
        "toplam_telafi_konu": toplam_telafi_konu,
        "telafi_tamamlama_yuzde": telafi_tamamlama_yuzde,
        "tamamlanan_ders_sayisi": tamamlanan_ders_say,
        "toplam_telafi_ders": toplam_telafi_ders,
        "ders_telafi_yuzde": ders_telafi_yuzde,
        "takip_toplam_soru": takip_cozulen,
        "arsivlenen_soru": arsivlenen_soru,
        "bekleyen_hata_sayisi": bekleyen_hata,
        "bekleyen_hatalar": list(arsiv.get("bekleyen_yanlis_listesi") or [])[:6],
        "egilim_etiket": egilim_etiket,
        "egilim_renk": egilim_renk,
        "egilim_ozet": egilim_ozet,
        "svg_grafik": svg_grafik,
        "ders_ilerlemeleri": ders_ilerlemeleri,
        "konu_ilerlemeleri": konu_ilerlemeleri[:14],
        "ders_ozetleri": list((grafik_v or {}).get("ders_tablosu") or []),
    }


def _rehber_konu_tekrari_yorumu_olustur(
    ogrenci_cozumleri=None,
    cozulen_eksik_testler=None,
    tamamlanan_eksik_konular=None,
    aktif_eksik_plani=None,
    soru_takip_arsiv=None,
):
    """Rehber ekranındaki interaktif çözüm kartı için konu tekrarı odaklı değerlendirme üretir."""
    gecmis = list(ogrenci_cozumleri or [])
    testler = list(cozulen_eksik_testler or [])
    tamamlanan = list(tamamlanan_eksik_konular or [])
    aktif_eksik = list(aktif_eksik_plani or [])
    arsiv = dict(soru_takip_arsiv or {})

    cozum_say = len(gecmis)
    konu_say = sum(1 for g in gecmis if str(g.get("cozum_turu") or "").upper() != "DENEME")
    deneme_say = cozum_say - konu_say
    rehber_tekrar_say = sum(1 for g in gecmis if str(g.get("cozum_modu") or "").upper() == "REHBER_TEKRAR")

    toplam_soru = sum(int(g.get("toplam_soru") or 0) for g in gecmis)
    toplam_dogru = sum(int(g.get("dogru") or 0) for g in gecmis)
    toplam_yanlis = sum(int(g.get("yanlis") or 0) for g in gecmis)
    genel_basari = round((toplam_dogru / toplam_soru) * 100.0, 1) if toplam_soru > 0 else 0.0

    bekleyen_hata = int(arsiv.get("toplam_bekleyen_yanlis") or 0)
    arsivlenen_soru = int(arsiv.get("toplam_arsivlenen") or 0)
    aktif_say = len(aktif_eksik)

    zayif_adaylar = []
    gorulen_zayif = set()
    for t in testler:
        bas = float(t.get("basari_yuzde") if t.get("basari_yuzde") is not None else 100.0)
        if bas < 75.0:
            anahtar = (_takip_norm_tr(t.get("ders_adi")), _takip_norm_tr(t.get("konu_adi")))
            if anahtar not in gorulen_zayif:
                gorulen_zayif.add(anahtar)
                zayif_adaylar.append({
                    "ders_adi": t.get("ders_adi") or "Ders",
                    "konu_adi": t.get("konu_adi") or "Konu",
                    "basari": round(bas, 1),
                    "etiket": f"{t.get('ders_adi')} — {t.get('konu_adi')} (%{int(round(bas))})",
                })
    for tk in tamamlanan:
        k = tk.get("konu") if isinstance(tk, dict) else None
        if not k:
            continue
        bas = float(tk.get("son_basari") if tk.get("son_basari") is not None else 100.0)
        if bas < 75.0:
            anahtar = (_takip_norm_tr(k.get("ders_adi")), _takip_norm_tr(k.get("konu_adi")))
            if anahtar not in gorulen_zayif:
                gorulen_zayif.add(anahtar)
                zayif_adaylar.append({
                    "ders_adi": k.get("ders_adi") or "Ders",
                    "konu_adi": k.get("konu_adi") or "Konu",
                    "basari": round(bas, 1),
                    "etiket": f"{k.get('ders_adi')} — {k.get('konu_adi')} (%{int(round(bas))})",
                })
    zayif_adaylar.sort(key=lambda x: x["basari"])
    zayif_etiketler = [x["etiket"] for x in zayif_adaylar[:3]]

    if cozum_say == 0 and not testler and not tamamlanan:
        ozet = (
            f"Öğrenci henüz interaktif konu testi veya deneme çözmemiş görünüyor"
            + (
                f"; telafi planında {aktif_say} aktif eksik konu bekliyor. Öğrenciye ilk 20 soruluk konu tekrar testini başlatması için yönlendirme yapılması önerilir."
                if aktif_say > 0
                else ". İlk interaktif testini çözdüğünde konu tekrarı ve pekiştirme yorumları burada otomatik oluşacaktır."
            )
        )
        return {
            "baslik": "⏳ Henüz İnteraktif Konu Tekrarı Kaydı Yok",
            "renk": "notr",
            "ozet": ozet,
            "tekrar_onerilen_konular": [],
        }

    parcalar = [
        f"Öğrenci şu ana kadar {konu_say} konu testi ve {deneme_say} interaktif deneme (toplam {toplam_soru} soru) tamamlayıp %{genel_basari} başarı ortalaması yakaladı ({len(tamamlanan)} konu kapatıldı, {len(testler)} telafi testi arşivlendi)."
    ]
    if zayif_etiketler:
        en_dusuk = zayif_adaylar[0]["basari"]
        baslik = "⚠️ Düşük Başarılı Konularda Tekrar Önerilir" if en_dusuk < 60.0 else "🔁 Konu Tekrarı & Tekrar Çözdürme Önerisi"
        renk = "dusus" if en_dusuk < 60.0 else "uyari"
        konu_eki = "konusunda" if len(zayif_etiketler) == 1 else "konularında"
        parcalar.append(
            f"Özellikle {', '.join(zayif_etiketler)} {konu_eki} doğruluk %75'in altında kaldığı için bilgi kalıcılığı henüz tam oluşmamış olabilir; bu başlıkta '🔄 Tekrar Çözdür' butonuyla ek pekiştirme testi açmanız önerilir."
        )
    elif rehber_tekrar_say > 0:
        baslik = "📈 Rehber Tekrarı Takibi Sürüyor"
        renk = "yukselis" if genel_basari >= 75.0 else "uyari"
        parcalar.append(
            f"Rehber olarak yeniden açtığınız konularda {rehber_tekrar_say} ek tekrar oturumu çözüldü; güncel başarı %{genel_basari} düzeyinde."
        )
    elif genel_basari >= 80.0 and bekleyen_hata == 0 and (len(testler) >= 5 or konu_say >= 5):
        baslik = "✅ Konu Tekrarı & Telafi İstikrarı Yüksek"
        renk = "yukselis"
        parcalar.append(
            f"Soru takip havuzunda bekleyen hata kalmamış ({arsivlenen_soru} soru kalıcı arşive geçmiş). Konu tekrarlarında kalıcılık yüksek; "
            + (
                f"sırada bekleyen {aktif_say} aktif eksik konu için aynı temponun korunması yeterli."
                if aktif_say > 0
                else "öğrenciyi süreli tam deneme tekrarına yönlendirebilirsiniz."
            )
        )
    else:
        baslik = "🧭 Konu Tekrarı Gelişimi Takipte"
        renk = "uyari" if (bekleyen_hata > 0 or genel_basari < 70.0) else "notr"
        parcalar.append(
            f"Kapanan konu sayısının artırılması ve öğrenilenlerin kalıcı olması için yanlış yapılan ({toplam_yanlis}Y) soruların yeni tekrar setleriyle pekiştirilmesi faydalı olur."
        )

    if bekleyen_hata > 0:
        parcalar.append(
            f"Not: Soru takip havuzunda hâlâ {bekleyen_hata} bekleyen yanlış soru bulunuyor; aynı konuda ek test çözülerek bu hataların temizlenmesi önerilir."
        )
    elif aktif_say > 0 and not zayif_etiketler:
        parcalar.append(f"Eksik telafi listesinde hâlâ {aktif_say} konu çözüm bekliyor.")

    return {
        "baslik": baslik,
        "renk": renk,
        "ozet": " ".join(parcalar),
        "tekrar_onerilen_konular": zayif_etiketler,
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


def _ozgun_deneme_grafik_verisi_hazirla(ogrenci_cozumleri):
    """Çözülen Özgün (ve interaktif) denemelerden kronolojik SVG net grafiği ve özet üretir."""
    ozgunler = []
    for c in reversed(list(ogrenci_cozumleri or [])):
        if str(c.get("cozum_turu") or "").upper() != "DENEME":
            continue
        mod = str(c.get("cozum_modu") or "").strip().upper()
        baslik = str(c.get("baslik") or "")
        baslik_n = _takip_norm_tr(baslik)
        if mod in ("MEB_DENEME", "SISTEM_DENEME", "KITAPCIK") and "ozgun" not in baslik_n:
            continue
        net_val = float(c.get("net") if c.get("net") is not None else 0.0)
        puan_val = c.get("puan")
        ozgunler.append(
            {
                "ana_net": round(net_val, 2),
                "puan": round(float(puan_val), 2) if puan_val is not None else "-",
                "deneme_adi": baslik or "Özgün Deneme",
                "tarih": str(c.get("tarih") or "-"),
            }
        )
    if not ozgunler:
        return None, {"sayi": 0, "ilk_net": None, "son_net": None, "net_farki": 0.0}
    grafik = _svg_grafik_verisi_hazirla(ozgunler)
    ilk_n = ozgunler[0]["ana_net"]
    son_n = ozgunler[-1]["ana_net"]
    ozet = {
        "sayi": len(ozgunler),
        "ilk_net": ilk_n,
        "son_net": son_n,
        "net_farki": round(son_n - ilk_n, 2),
    }
    return grafik, ozet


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
    giderilme_tarihleri = (
        ogrenci_konu_giderilme_tarihleri_getir(ogrenci_id)
        if (denemeler_override is None and ogrenci_id)
        else {}
    )
    kronik_konular, duzelen_konular = _kronik_konulari_analiz_et(
        konu_kayitlari,
        ders_satirlari=ders_satirlari,
        ogrenci_turu=ogrenci_turu,
        giderilme_tarihleri=giderilme_tarihleri,
    )
    grafik = _svg_grafik_verisi_hazirla(denemeler)
    ders_degisim_grafik = _svg_ders_degisim_grafik_hazirla(ders_satirlari, denemeler)
    ders_tekil_grafikler = _svg_ders_tekil_bar_grafikler(ders_degisim_grafik)

    aktif_eksik_plani = []
    if tamamlanan_eksik_konular_override is not None:
        tamamlanan_eksik_konular = list(tamamlanan_eksik_konular_override)
    elif denemeler_override is None and ogrenci_id:
        try:
            aktif_eksik_plani, tamamlanan_eksik_konular, _ = eksik_ve_tamamlanan_konulari_planla(
                ogrenci_id,
                ogrenci_turu,
                {"kronik_konular": kronik_konular, "duzelen_konular": duzelen_konular},
                ogrenci_cozumleri,
            )
        except Exception:
            aktif_eksik_plani, tamamlanan_eksik_konular = [], []
    else:
        tamamlanan_eksik_konular = []

    cozulen_eksik_testler = cozulen_eksik_testler_arsivi_hazirla(ogrenci_cozumleri, ogrenci_turu=ogrenci_turu)
    try:
        arsiv_ozet = ogrenci_cozulmus_arsivi_getir(ogrenci_id) if (denemeler_override is None and ogrenci_id) else {}
    except Exception:
        arsiv_ozet = {}
    konu_tekrari_yorumu = _rehber_konu_tekrari_yorumu_olustur(
        ogrenci_cozumleri=ogrenci_cozumleri,
        cozulen_eksik_testler=cozulen_eksik_testler,
        tamamlanan_eksik_konular=tamamlanan_eksik_konular,
        aktif_eksik_plani=aktif_eksik_plani,
        soru_takip_arsiv=arsiv_ozet,
    )
    ozgun_deneme_grafik, ozgun_deneme_ozet = _ozgun_deneme_grafik_verisi_hazirla(ogrenci_cozumleri)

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
            "aktif_eksik_plani": aktif_eksik_plani,
            "tamamlanan_eksik_konular": tamamlanan_eksik_konular,
            "cozulen_eksik_testler": cozulen_eksik_testler,
            "soru_takip_arsiv": arsiv_ozet,
            "konu_tekrari_yorumu": konu_tekrari_yorumu,
            "ozgun_deneme_grafik": ozgun_deneme_grafik,
            "ozgun_deneme_ozet": ozgun_deneme_ozet,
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
        "aktif_eksik_plani": aktif_eksik_plani,
        "tamamlanan_eksik_konular": tamamlanan_eksik_konular,
        "cozulen_eksik_testler": cozulen_eksik_testler,
        "soru_takip_arsiv": arsiv_ozet,
        "konu_tekrari_yorumu": konu_tekrari_yorumu,
        "ozgun_deneme_grafik": ozgun_deneme_grafik,
        "ozgun_deneme_ozet": ozgun_deneme_ozet,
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

    from yanlis_tekrar_pdf import ogrenci_yanlis_havuz_ozeti

    analiz = ogrenci_profil_analizi_olustur(ogrenci_id)
    yanlis_havuz_ozet = ogrenci_yanlis_havuz_ozeti(ogrenci_id)
    return render_template(
        "ogrenci_profili.html",
        ogrenci_id=ogrenci_id,
        analiz=analiz,
        yanlis_havuz_ozet=yanlis_havuz_ozet,
    )


@ogrenci_profili_bp.route("/rehber-tekrar-cozdur", methods=["POST"])
def rehber_tekrar_cozdur():
    rehber = getattr(g, "aktif_rehber", None)
    istek_json = request.is_json or ("application/json" in (request.headers.get("Accept") or ""))
    if not rehber:
        if istek_json:
            return jsonify({"ok": False, "hata": "Bu işlem yalnızca rehber oturumuyla yapılabilir."}), 401
        flash("Bu işlem için rehber girişi gereklidir.", "error")
        return redirect(url_for("main_routes.rehber_giris_sayfasi"))

    ogrenci_id = aktif_ogrenci_id_coz()
    if not ogrenci_id:
        if istek_json:
            return jsonify({"ok": False, "hata": "Geçersiz öğrenci."}), 403
        flash("Öğrenci seçimi bulunamadı.", "error")
        return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))

    veri = request.get_json(silent=True) if request.is_json else request.form
    ders_adi = str((veri or {}).get("ders_adi") or "").strip()
    konu_adi = str((veri or {}).get("konu_adi") or "").strip()
    raw_tno = (veri or {}).get("test_no")
    test_no = int(raw_tno) if (raw_tno is not None and str(raw_tno).strip().isdigit() and int(raw_tno) > 0) else None

    sonuc = rehber_konu_tekrar_cozdur(
        ogrenci_id=ogrenci_id,
        ders_adi=ders_adi,
        konu_adi=konu_adi,
        test_no=test_no,
    )
    if istek_json:
        return jsonify(sonuc), (200 if sonuc.get("ok") else 400)

    if sonuc.get("ok"):
        hedef_etiket = f"{ders_adi} — {konu_adi}" + (f" (Test {test_no})" if test_no else "")
        flash(
            f"🔄 '{hedef_etiket}' çözülecek eksik giderme listesine geri eklendi. "
            "Öğrenci bu testi eski soruları tekrarlamadan yeni MEB sorularıyla tekrar çözecektir.",
            "success",
        )
    else:
        flash(f"⚠️ Tekrar çözme atanamadı: {sonuc.get('hata') or 'Bilinmeyen hata'}", "error")
    return redirect(url_for("ogrenci_profili_bp.ogrenci_profili_sayfasi", ogrenci_id=ogrenci_id))
