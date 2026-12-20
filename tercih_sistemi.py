from flask import Blueprint, render_template, request, redirect, url_for, flash

from nitelikli_liseler import (
    ISTANBUL_NITELIKLI_LISELER_100,
    nitelikli_lise_projeksiyon_hesapla,
    son_lgs_denemesi_getir,
    lgs_obp_kaydet,
    _lgs_puan_ve_dilim_hesapla,
)
from obp_liseler import (
    obp_ilceleri_getir,
    obp_lise_siralamasi_hesapla,
    _tr_siralama_anahtari,
)
from fonk import _float_veya_none
from rehber_yonetimi import aktif_ogrenci_id_coz

tercih_bp = Blueprint("tercih_bp", __name__)


def _nitelikli_ilceler_getir():
    ilceler = {o["ilce"].strip() for o in ISTANBUL_NITELIKLI_LISELER_100 if o.get("ilce")}
    obp_ilceler = set(obp_ilceleri_getir())
    return sorted(ilceler | obp_ilceler, key=_tr_siralama_anahtari)


def _okul_turu_uygun_mu(okul_tur: str, tur_filtre: str) -> bool:
    kod = (tur_filtre or "TUMU").strip().upper()
    if kod == "TUMU":
        return True
    u = str(okul_tur or "").upper()
    if kod == "FEN":
        return "FEN" in u
    if kod == "ANADOLU":
        return "ANADOLU" in u and "MTAL" not in u and "İMAM" not in u and "IMAM" not in u
    if kod == "MTAL":
        return "MTAL" in u or "MESLEK" in u or "ÇOK PROGRAMLI" in u
    if kod == "SOSYAL":
        return "SOSYAL" in u
    if kod == "IMAM_HATIP":
        return "İMAM" in u or "IMAM" in u
    return True


def _bant_etiketleri(sira_no: int) -> tuple[str, str, str]:
    """1-10 arasındaki sıraya göre stratejik bant kodunu, başlığını ve rengini döner."""
    if sira_no <= 2:
        return (
            "ZORLAMA",
            "1–2. Sıra • Üst Hedef / Zorlama",
            "zorlama",
        )
    if sira_no <= 6:
        return (
            "TAM_HEDEF",
            "3–6. Sıra • Tam Hedef Bandı",
            "hedef",
        )
    if sira_no <= 8:
        return (
            "GUVENLI",
            "7–8. Sıra • Güvenli Tercih",
            "guvenli",
        )
    return (
        "EMNIYET",
        "9–10. Sıra • Mutlak Emniyet",
        "emniyet",
    )


def _1den_10a_nitelikli_sec(havuz: list[dict], ref_puan: float, oncelikli_ilce: str = "") -> list[dict]:
    """
    Verilen referans LGS puanına göre 10 nitelikli okulu ölü tercih oluşturmayacak şekilde
    1-2 Zorlama (+4..+28), 3-6 Tam Hedef (-5..+4), 7-8 Güvenli (-24..-6), 9-10 Emniyet (<-20)
    bantlarından seçer ve kesinlikle taban puana göre yüksekten düşüğe sıralar.
    """
    if not havuz:
        return []

    ilce_norm = oncelikli_ilce.strip().lower()
    def ilce_oncelik(x):
        return 0 if (ilce_norm and x["ilce"].strip().lower() == ilce_norm) else 1

    # Bant adayları
    ust_hedef = [x for x in havuz if 2.0 <= (x["ortalama_puan"] - ref_puan) <= 28.0]
    if len(ust_hedef) < 2:
        ust_hedef = sorted(
            [x for x in havuz if x["ortalama_puan"] > ref_puan],
            key=lambda x: (ilce_oncelik(x), x["ortalama_puan"] - ref_puan),
        )
    else:
        ust_hedef.sort(key=lambda x: (ilce_oncelik(x), abs((x["ortalama_puan"] - ref_puan) - 12.0)))

    tam_hedef = sorted(
        [x for x in havuz if -6.0 <= (x["ortalama_puan"] - ref_puan) <= 4.0],
        key=lambda x: (ilce_oncelik(x), abs(x["ortalama_puan"] - ref_puan)),
    )

    guvenli = sorted(
        [x for x in havuz if -26.0 <= (x["ortalama_puan"] - ref_puan) < -6.0],
        key=lambda x: (ilce_oncelik(x), abs((ref_puan - x["ortalama_puan"]) - 14.0)),
    )

    emniyet = sorted(
        [x for x in havuz if (x["ortalama_puan"] - ref_puan) < -18.0],
        key=lambda x: (ilce_oncelik(x), -x["ortalama_puan"]),
    )

    secilenler = []
    secilen_sluglar = set()

    def ekle_kotadan(adaylar, kota):
        say = 0
        for ok in adaylar:
            if ok["slug"] in secilen_sluglar:
                continue
            secilenler.append(dict(ok))
            secilen_sluglar.add(ok["slug"])
            say += 1
            if say >= kota:
                break

    ekle_kotadan(ust_hedef, 2)
    ekle_kotadan(tam_hedef, 4)
    ekle_kotadan(guvenli, 2)
    ekle_kotadan(emniyet, 2)

    # 10'a tamamlanmadıysa referans puana en yakın diğer okullarla doldur
    if len(secilenler) < 10:
        kalanlar = sorted(
            [x for x in havuz if x["slug"] not in secilen_sluglar],
            key=lambda x: (ilce_oncelik(x), abs(x["ortalama_puan"] - ref_puan)),
        )
        ekle_kotadan(kalanlar, 10 - len(secilenler))

    # ÖLÜ TERCİH ÖNLEME KURALI: Her zaman yüksek taban puandan (küçük dilim) düşüğe sırala!
    secilenler.sort(key=lambda x: (-x["ortalama_puan"], x["yerlesim_dilimi"], _tr_siralama_anahtari(x["ad"])))
    return secilenler[:10]


def _1den_10a_obp_sec(havuz: list[dict], obp_puan: float | None, oncelikli_ilce: str = "") -> list[dict]:
    """
    OBP yerel yerleştirme için 1-10 tercihi (1-2 Zorlama üst OBP, 3-6 OBP'ye tam uygun,
    7-8 Güvenli OBP, 9-10 Mutlak Garanti OBP) yüksek OBP'den düşüğe sıralar.
    """
    if not havuz:
        return []

    ref_obp = float(obp_puan) if obp_puan is not None else 80.0
    ilce_norm = oncelikli_ilce.strip().lower()
    ilce_ici = [x for x in havuz if ilce_norm and x["ilce"].strip().lower() == ilce_norm]
    ilce_disi = [x for x in havuz if not (ilce_norm and x["ilce"].strip().lower() == ilce_norm)]

    # Öncelik seçili ilçede; 10'dan az okul varsa diğer ilçelerden tamamlanır
    sirali_kaynak = ilce_ici if len(ilce_ici) >= 10 else (ilce_ici + ilce_disi)

    ust = sorted(
        [x for x in sirali_kaynak if 0.1 <= (x["obp_puan"] - ref_obp) <= 10.0],
        key=lambda x: (0 if (ilce_norm and x["ilce"].strip().lower() == ilce_norm) else 1, abs((x["obp_puan"] - ref_obp) - 4.0)),
    )
    tam = sorted(
        [x for x in sirali_kaynak if -6.0 <= (x["obp_puan"] - ref_obp) <= 0.1],
        key=lambda x: (0 if (ilce_norm and x["ilce"].strip().lower() == ilce_norm) else 1, abs(x["obp_puan"] - ref_obp)),
    )
    guvenli = sorted(
        [x for x in sirali_kaynak if -16.0 <= (x["obp_puan"] - ref_obp) < -6.0],
        key=lambda x: (0 if (ilce_norm and x["ilce"].strip().lower() == ilce_norm) else 1, -x["obp_puan"]),
    )
    emniyet = sorted(
        [x for x in sirali_kaynak if (x["obp_puan"] - ref_obp) < -16.0],
        key=lambda x: (0 if (ilce_norm and x["ilce"].strip().lower() == ilce_norm) else 1, -x["obp_puan"]),
    )

    secilenler = []
    secilen_sluglar = set()

    def ekle_kotadan(adaylar, kota):
        say = 0
        for ok in adaylar:
            if ok["slug"] in secilen_sluglar:
                continue
            item = dict(ok)
            item["ilce_ici_mi"] = (not ilce_norm) or (ok["ilce"].strip().lower() == ilce_norm)
            secilenler.append(item)
            secilen_sluglar.add(ok["slug"])
            say += 1
            if say >= kota:
                break

    ekle_kotadan(ust, 2)
    ekle_kotadan(tam, 4)
    ekle_kotadan(guvenli, 2)
    ekle_kotadan(emniyet, 2)

    if len(secilenler) < 10:
        kalanlar = sorted(
            [x for x in sirali_kaynak if x["slug"] not in secilen_sluglar],
            key=lambda x: (0 if (ilce_norm and x["ilce"].strip().lower() == ilce_norm) else 1, abs(x["obp_puan"] - ref_obp)),
        )
        ekle_kotadan(kalanlar, 10 - len(secilenler))

    # Yüksek OBP'den düşüğe sırala
    secilenler.sort(key=lambda x: (-x["obp_puan"], _tr_siralama_anahtari(x["ilce"]), _tr_siralama_anahtari(x["ad"])))
    return secilenler[:10]


def lgs_tercih_listesi_olustur(
    son_deneme,
    lgs_puan_override=None,
    obp_override=None,
    ilce_filtre="",
    tur_filtre="TUMU",
):
    """
    Son LGS sonucuna (veya girilen simülasyon puanına) göre liseleri 1'den 10'a kadar
    doğru tercih mühendisliği sırasıyla (1-2 Zorlama -> 3-6 Tam Hedef -> 7-8 Güvenli -> 9-10 Emniyet)
    hazırlar. Puan nitelikli barajın (374) altındaysa ana tercih listesini OBP yerel yerleştirmeye göre kurar.
    """
    deneme_kopya = dict(son_deneme) if isinstance(son_deneme, dict) else {}
    if lgs_puan_override is not None:
        puan_v = round(max(100.0, min(500.0, float(lgs_puan_override))), 2)
        deneme_kopya["lgs_puan"] = puan_v
        deneme_kopya["calculated_placement_score"] = puan_v
        deneme_kopya["yuzdelik_dilim"] = None
        deneme_kopya.setdefault("sinav_turu", "LGS")
    if obp_override is not None:
        deneme_kopya["obp_puani"] = float(obp_override)

    if not deneme_kopya or (deneme_kopya.get("lgs_net") is None and deneme_kopya.get("calculated_placement_score") is None):
        return {
            "veri_var_mi": False,
            "yerlestirme_modu": "DENEME_YOK",
            "lgs_net": None,
            "lgs_puan": None,
            "harman_puan": None,
            "yuzdelik_dilim": None,
            "obp": obp_override,
            "min_nitelikli_puan": 374.0,
            "ana_tercihler": [],
            "yedek_tercihler": [],
            "mod_baslik": "Henüz LGS Deneme Sonucu Girilmedi",
            "mod_aciklama": "Son LGS sonucunuzu girdikten veya yukarıdan tahmini LGS puanı seçtikten sonra 1'den 10'a sıralı tercih listeniz oluşturulacaktır.",
            "kurallar": [],
        }

    proj = nitelikli_lise_projeksiyon_hesapla(deneme_kopya, obp_override=obp_override)
    lgs_puan = proj["lgs_puan"]
    harman_puan = proj["harman_puan"]
    ref_puan = harman_puan if harman_puan is not None else lgs_puan
    obp = proj["obp"] if proj["obp"] is not None else 80.0
    min_nitelikli = proj["min_nitelikli_puan"]

    if lgs_puan_override is not None and proj["yuzdelik_dilim"] is None:
        # Puan override edildiyse yaklaşık dilim türet
        oran = max(0.0, min(1.0, (float(lgs_puan_override) - 100.0) / 400.0))
        dilim = round(max(0.1, min(99.0, 100.0 - oran * 99.5)), 2)
    else:
        dilim = proj["yuzdelik_dilim"]

    # Okul türü filtresi
    nitelikli_havuz = [x for x in proj["tum_liseler"] if _okul_turu_uygun_mu(x["tur"], tur_filtre)]
    if not nitelikli_havuz:
        nitelikli_havuz = list(proj["tum_liseler"])

    obp_tum = obp_lise_siralamasi_hesapla(obp, sirala="obp_azalan")
    obp_havuz = [x for x in obp_tum if _okul_turu_uygun_mu(x["tur"], tur_filtre)]
    if not obp_havuz:
        obp_havuz = obp_tum

    nitelikli_ulasabilir = (ref_puan is not None and ref_puan >= min_nitelikli) or proj["nitelikli_uygun_sayisi"] > 0

    if nitelikli_ulasabilir:
        yerlestirme_modu = "MERKEZI_NITELIKLI"
        secilen_nitelikli = _1den_10a_nitelikli_sec(nitelikli_havuz, ref_puan, oncelikli_ilce=ilce_filtre)
        ana_tercihler = []
        for idx, okul in enumerate(secilen_nitelikli, start=1):
            bant_kod, bant_baslik, bant_renk = _bant_etiketleri(idx)
            fark = round(ref_puan - okul["ortalama_puan"], 2)
            if idx <= 2:
                neden = f"Puanının biraz üstünde ({okul['ortalama_puan']}); kontenjan kaymasında ilk şans olarak üste yazıldı."
            elif idx <= 6:
                neden = f"Mevcut profilinle ({ref_puan}) doğrudan eşleşen ana yerleşme bandı; taban puana göre yüksekten düşüğe dizildi."
            elif idx <= 8:
                neden = f"Puanının {abs(fark)} puan altında; dilim oynamalarına karşı güvenli basamak."
            else:
                neden = f"Açıkta kalmayı önleyen mutlak emniyet sırası ({okul['ortalama_puan']} taban)."

            ana_tercihler.append(
                {
                    "sira": idx,
                    "tip": "MERKEZI",
                    "slug": okul["slug"],
                    "detay_url": f"/lise-secimi/{okul['slug']}",
                    "ad": okul["ad"],
                    "ilce": okul["ilce"],
                    "tur": okul["tur"],
                    "taban_deger": okul["ortalama_puan"],
                    "taban_birim": "LGS Puanı",
                    "dilim": okul["yerlesim_dilimi"],
                    "fark": fark,
                    "bant_kod": bant_kod,
                    "bant_baslik": bant_baslik,
                    "bant_renk": bant_renk,
                    "neden": neden,
                }
            )

        # Zorunlu MEB 5'li OBP yerel yerleştirme emniyet listesi
        secilen_obp_5 = _1den_10a_obp_sec(obp_havuz, obp, oncelikli_ilce=ilce_filtre)[:5]
        yedek_tercihler = [
            {
                "sira": i,
                "tip": "OBP",
                "slug": o["slug"],
                "detay_url": f"/obp-liseler/{o['slug']}",
                "ad": o["ad"],
                "ilce": o["ilce"],
                "tur": o["tur"],
                "taban_deger": o["obp_puan"],
                "taban_birim": "OBP",
                "fark": o["obp_farki"],
                "bant_baslik": "MEB Yerel Yerleştirme Güvencesi",
                "neden": o["obp_notu"],
            }
            for i, o in enumerate(secilen_obp_5, start=1)
        ]

        mod_baslik = f"Merkezi Sınavlı 1–10 Tercih Sıralaması Hazır (Referans: {ref_puan} Puan)"
        mod_aciklama = (
            f"Son LGS puanın ({lgs_puan}) ve OBP ({obp}) dikkate alınarak 1. sıradan 10. sıraya doğru "
            f"'1–2 Zorlama → 3–6 Tam Hedef → 7–8 Güvenli → 9–10 Mutlak Emniyet' kuralıyla ölü tercih riski olmadan sıralandı."
        )
    else:
        yerlestirme_modu = "OBP_AGIRLIKLI"
        secilen_obp_10 = _1den_10a_obp_sec(obp_havuz, obp, oncelikli_ilce=ilce_filtre)
        ana_tercihler = []
        for idx, o in enumerate(secilen_obp_10, start=1):
            bant_kod, bant_baslik, bant_renk = _bant_etiketleri(idx)
            fark = round(float(obp) - o["obp_puan"], 2)
            ilce_notu = "" if o.get("ilce_ici_mi", True) else f" ({o['ilce']} komşu/il alternatifi)"
            if idx <= 2:
                neden = f"OBP puanının ({obp}) hemen üstündeki yerel hedef{ilce_notu}; ilk sıralarda şans denenir."
            elif idx <= 6:
                neden = f"OBP ({obp}) ile birebir uyumlu yerel yerleştirme bandı{ilce_notu}."
            elif idx <= 8:
                neden = f"OBP puanının {abs(fark):.2f} puan altında güvenli yerel tercih{ilce_notu}."
            else:
                neden = f"Yerleşmeyi garantileyen mutlak emniyet OBP tercihi{ilce_notu}."

            ana_tercihler.append(
                {
                    "sira": idx,
                    "tip": "OBP",
                    "slug": o["slug"],
                    "detay_url": f"/obp-liseler/{o['slug']}",
                    "ad": o["ad"],
                    "ilce": o["ilce"],
                    "tur": o["tur"],
                    "taban_deger": o["obp_puan"],
                    "taban_birim": "OBP",
                    "dilim": None,
                    "fark": fark,
                    "bant_kod": bant_kod,
                    "bant_baslik": bant_baslik,
                    "bant_renk": bant_renk,
                    "neden": neden,
                }
            )

        # Ek olarak puanı yükseltirse veya merkezi boş kalmasın diye en yakın 5 nitelikli öneri
        en_yakin_5 = sorted(
            nitelikli_havuz,
            key=lambda x: x["ortalama_puan"],
        )[:5]
        en_yakin_5.sort(key=lambda x: -x["ortalama_puan"])
        yedek_tercihler = [
            {
                "sira": i,
                "tip": "MERKEZI",
                "slug": k["slug"],
                "detay_url": f"/lise-secimi/{k['slug']}",
                "ad": k["ad"],
                "ilce": k["ilce"],
                "tur": k["tur"],
                "taban_deger": k["ortalama_puan"],
                "taban_birim": "LGS Puanı",
                "fark": round(ref_puan - k["ortalama_puan"], 2),
                "bant_baslik": "Puan Yükselirse / Merkezi Deneme Listesi",
                "neden": f"Taban puanı {k['ortalama_puan']}; son deneme puanını +{round(k['ortalama_puan'] - ref_puan, 1)} puan artırırsan açılır.",
            }
            for i, k in enumerate(en_yakin_5, start=1)
        ]

        mod_baslik = f"OBP Odaklı 1–10 Tercih Sıralaması ({lgs_puan} LGS → Nitelikli Baraj Altı)"
        mod_aciklama = (
            f"Son LGS puanın ({lgs_puan}) katalogdaki en düşük nitelikli sınavlı taban puanının ({min_nitelikli}) altında olduğu için "
            f"yerleşmeni güvenceye alan ana 1'den 10'a sıralama OBP ({obp}) üzerinden oluşturuldu. "
            f"Not: MEB yerel yerleştirme ekranında ilk 5 tercih geçerlidir ve aynı okul türünden en fazla 3 okul yazılabilir."
        )

    kurallar = [
        "1. Ölü Tercih Yapma (Azalan Puan Kuralı): 1. sıradan 10. sıraya doğru taban puanı / OBP puanı daima yüksekten düşüğe (yüzdelik dilimi küçükten büyüğe) yaz.",
        "2. 1–2. Sıra (Zorlama): Gerçekçi hayal okulları en başa koy; puanın birkaç puan altındaki oynama gelirse ilk buradan yerleşirsin.",
        "3. 3–6. Sıra (Tam Hedef): Puanının tam karşılığı olan okulları en çok istediğinden başlayarak sırala.",
        "4. 7–8. Sıra (Güvenli Basamak) & 9–10. Sıra (Mutlak Emniyet): Sınav zorluğuna göre puanlar yükselirse açıkta kalmamak için altına sağlam sigorta okullar ekle.",
        "5. Yerel (OBP) Kuralı: OBP ekranında maksimum 5 tercih yapılır, aynı okul türünden (ör. Anadolu Lisesi) en fazla 3 okul seçilebilir; ikamet kayıt alanı önceliklidir.",
    ]

    return {
        "veri_var_mi": True,
        "yerlestirme_modu": yerlestirme_modu,
        "lgs_net": proj["lgs_net"],
        "lgs_puan": lgs_puan,
        "harman_puan": harman_puan,
        "yuzdelik_dilim": dilim,
        "obp": obp,
        "min_nitelikli_puan": min_nitelikli,
        "ana_tercihler": ana_tercihler,
        "yedek_tercihler": yedek_tercihler,
        "mod_baslik": mod_baslik,
        "mod_aciklama": mod_aciklama,
        "kurallar": kurallar,
    }


@tercih_bp.route("/tercih-listesi", methods=["GET", "POST"])
@tercih_bp.route("/lgs-tercih", methods=["GET", "POST"])
def tercih_listesi_sayfasi():
    ogrenci_id = aktif_ogrenci_id_coz()
    if not ogrenci_id:
        flash("Tercih listesi oluşturmak için önce bir öğrenci ekleyin veya seçin.", "info")
        return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))

    ilce_filtre = (request.values.get("ilce") or "").strip()
    tur_filtre = (request.values.get("tur") or "TUMU").strip().upper()
    lgs_puan_override = _float_veya_none(request.values.get("lgs_puan"))
    obp_override = _float_veya_none(request.values.get("obp_puani"))

    if request.method == "POST" and obp_override is not None:
        lgs_obp_kaydet(ogrenci_id, obp_override)

    son_deneme = son_lgs_denemesi_getir(ogrenci_id)
    tercih_plani = lgs_tercih_listesi_olustur(
        son_deneme,
        lgs_puan_override=lgs_puan_override,
        obp_override=obp_override,
        ilce_filtre=ilce_filtre,
        tur_filtre=tur_filtre,
    )
    tum_ilceler = _nitelikli_ilceler_getir()

    return render_template(
        "tercih_listesi.html",
        ogrenci_id=ogrenci_id,
        tercih_plani=tercih_plani,
        ilce_filtre=ilce_filtre,
        tur_filtre=tur_filtre,
        lgs_puan_override=lgs_puan_override,
        tum_ilceler=tum_ilceler,
    )
