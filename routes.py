from database import get_db_connection
import os
import pathlib
import traceback
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, Blueprint, Response, session, g, flash, jsonify, current_app

from simulasyon import (role_simulations_kaydet,
                        _skill_gaps_getir,
                        skill_gaps_birlesik_kaydet,
                        ai_eksik_tamamlama_uret)
from karsilastirma_katalogu import KARSILASTIRMA_SEMASI
from simulasyon_katalogu import SIMULASYON_VERILERI
from fonk import (
    _son_test_puani_getir,
    _son_lgs_denemesini_coz,
    _lgs_net_ten_puan_ve_dilim,
    _lgs_puan_dan_dilim,
    _yks_puan_ten_dilim,
    _denemeleri_getir,
    _ders_agirligi_bul,
    _ders_dy_formdan_topla,
    _ders_bos_formdan_topla,
    _konu_eksiklerini_formdan_topla,
    _float_veya_none,
    _son_zayif_dersler_getir,
    konu_eksiklerini_getir,
    ogrenci_konu_haritasi_getir,
    denemeye_konu_ekle,
    exam_score_kaydet,
    formdan_deneme_sonucu_kaydet,
    test_sonucu_kaydet,
    ders_netlerini_ve_ozeti_hesapla,
    yks_yerlestirme_puani_hesapla)
from karne_okuyucu import karne_cozumle
from deneme_tekrar_onleyici import mukerrer_deneme_bul, mukerrer_denemeleri_temizle
from gelecek_katalogu import GELECEK_TRENDLERI
from konu_katalogu import KONU_KATALOGU
from konu_icerik import (
    PROJE_KOKU,
    konu_calisma_paketi_uret,
    harmanlanmis_pdf_paketi_uret,
    konu_test_pdf_bytes_uret,
    html_den_pdf_bytes_uret,
    konu_pdf_kaydet,
    konu_pdf_bul,
    konu_pdf_listele,
    konu_pdf_cache_yolu,
    konu_hazir_testleri_getir,
    yayinevi_pdf_kaydet,
    yayinevi_pdflerini_listele,
    pdf_dosyalarini_harmanla_birlestir,
)
from soru_motoru import ogrenci_soru_gecmisi_sayisi, ogrenci_soru_gecmisini_temizle
from internet_soru_havuzu import internet_havuzu_ozeti, internetten_soru_topla
from meb_sinav_havuzu import meb_havuz_ozeti, meb_sinavlari_cek_ve_havuzu_guncelle
from deneme_uretici import deneme_pdf_hazirla_veya_oku, deneme_pdf_yolu, hazir_deneme_pdflerini_listele
from ogrenci_coz import ogrencileri_getir, ogrenci_turunu_getir, ogrenci_ozet_bilgisi_getir
from yanlis_tekrar_pdf import (
    kitapcik_120_uret_ve_gonder,
    kitapcik_detay_getir,
    kitapcik_ogrenciye_gonder,
    ogrenci_yanlis_havuz_ozeti,
    ogrenci_yanlis_sorularini_topla,
    yanlis_havuzu_tekrar_testi_olustur,
    yanlis_sorular_pdf_bytes_uret,
    yanlis_tekrar_gecmisine_kaydet,
    yanlis_tekrar_gecmisini_temizle,
)
from ara_sinif_yonelim import ara_sinif_yonelim_hesapla
from lgs_skill_gaps import lgs_skill_gaps_olustur
from nitelikli_liseler import son_lgs_denemesi_getir, nitelikli_lise_projeksiyon_hesapla
from ogrenci_profili import ogrenci_profil_analizi_olustur
from ders_programi import program_getir, kisisel_program_olustur
from rehber_yonetimi import (
    rehber_kaydet,
    rehber_dogrula,
    rehber_bilgisi_getir,
    aktif_ogrenci_id_coz,
)
from deneme_optik import (
    deneme_dosyasi_cozumle,
    deneme_tanimi_kaydet,
    deneme_tanimlarini_getir,
    deneme_bilgisi_ve_sorulari_getir,
    optik_degerlendir,
    ornek_deneme_csv_uret,
    ornek_deneme_pdf_uret,
    ornek_deneme_xlsx_uret,
    ornek_optik_txt_uret,
    ornek_optik_xlsx_uret,
)


routes_bp = Blueprint("main_routes",__name__)


def _cozulmus_ogrenci_id():
    return aktif_ogrenci_id_coz()


def _ogrenci_secim_yonlendirmesi():
    flash("İşlem yapmak için önce kendi listenizden bir öğrenci ekleyin veya seçin.", "info")
    return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))


def _katalog_verisi_bul(katalog:dict,alan:str):
    if alan in katalog:
        return katalog[alan]
    norm = " ".join(alan.lower().replace(" ", "").split())
    for k, v in katalog.items():
        if " ".join(k.lower().replace(",",", ").split()) == norm:
            return v
        return next(iter(katalog.values()),{})

@routes_bp.route("/")
def giris():
    aktif_rehber_id = session.get("aktif_rehber_id")
    if aktif_rehber_id and rehber_bilgisi_getir(aktif_rehber_id):
        return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))
    ogr_giris_id = session.get("aktif_ogrenci_giris_id")
    if ogr_giris_id and ogrenci_ozet_bilgisi_getir(ogr_giris_id):
        return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))
    if session.get("aktif_ogretmen_id"):
        return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi"))
    if session.get("aktif_veli_id"):
        return redirect(url_for("veli_bp.veli_panel_sayfasi"))
    return render_template("ana_sayfa.html")


@routes_bp.route("/rehber-giris", methods=["GET", "POST"])
def rehber_giris_sayfasi():
    mesaj = None
    tab_param = (request.args.get("tab") or "").strip().lower()
    aktif_tab = "kayit" if tab_param == "kayit" else "giris"

    if request.method == "POST":
        mod = (request.form.get("islem_modu") or "giris").strip().lower()
        aktif_tab = "kayit" if mod == "kayit" else "giris"

        if mod == "giris":
            email = (request.form.get("email") or "").strip()
            sifre = request.form.get("password") or ""
            rehber = rehber_dogrula(email, sifre)
            if rehber:
                session.pop("aktif_ogretmen_id", None)
                session.pop("aktif_ogretmen_ogrenci_id", None)
                session.pop("aktif_veli_id", None)
                session.pop("aktif_ogrenci_giris_id", None)
                session["aktif_rehber_id"] = rehber["user_id"]
                session.pop("aktif_ogrenci_id", None)
                return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))
            mesaj = "E-posta veya şifre hatalı."
        else:
            first_name = request.form.get("first_name", "")
            last_name = request.form.get("last_name", "")
            email = request.form.get("email", "")
            sifre = request.form.get("password", "")
            rehber_unvani = request.form.get("rehber_unvani", "")
            rehber_contact = request.form.get("rehber_contact", "")
            secilen_turler = request.form.getlist("sorumlu_turler")
            sorumlu_turu = secilen_turler if secilen_turler else (request.form.get("sorumlu_turu") or "")

            try:
                yeni_rehber_id = rehber_kaydet(
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    password=sifre,
                    rehber_unvani=rehber_unvani,
                    rehber_contact=rehber_contact,
                    sorumlu_turu=sorumlu_turu,
                )
                session["aktif_rehber_id"] = yeni_rehber_id
                session.pop("aktif_ogrenci_id", None)
                return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))
            except Exception as e:
                mesaj = str(e)

    return render_template("rehber_giris.html", mesaj=mesaj, aktif_tab=aktif_tab)


@routes_bp.route("/rehber-cikis")
def rehber_cikis():
    session.pop("aktif_rehber_id", None)
    session.pop("aktif_ogrenci_id", None)
    return redirect(url_for("main_routes.giris"))


@routes_bp.route("/ogrenci_kayit", methods=["GET", "POST"])
def ogrenci_kayit_sayfasi():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return redirect(url_for("main_routes.rehber_giris_sayfasi"))

    izinli_turler = rehber["izinli_turler"]
    mesaj = None
    connection = None
    cursor = None

    if request.method == "POST":
        mod = (request.form.get("islem_modu") or "kayit").strip().lower()
        tc_kimlik = (request.form.get("tc_kimlik") or "").strip()
        ad = request.form.get("ad", "").strip()
        soyad = request.form.get("soyad", "").strip()
        ogrenci_turu = (request.form.get("ogrenci_turu") or "").strip().upper()
        if mod != "giris" and not ogrenci_turu and len(izinli_turler) == 1:
            ogrenci_turu = izinli_turler[0]

        if not (tc_kimlik.isdigit() and len(tc_kimlik) == 11):
            mesaj = "Lütfen 11 haneli geçerli bir TC Kimlik No girin."
        elif mod != "giris" and ogrenci_turu not in ("LGS", "YKS", "ARA"):
            mesaj = "Lütfen öğrenci türünü seçin: LGS (8. Sınıf), YKS (Lise) veya Ara Sınıf (Hedef Geliştirme)."
        elif mod != "giris" and ogrenci_turu not in izinli_turler:
            mesaj = (
                f"Sorumluluk alanınız ({rehber['sorumlu_turu_etiket']}) yalnızca "
                f"{', '.join(izinli_turler)} öğrencilerini kapsamaktadır."
            )
        else:
            try:
                connection = get_db_connection()
                cursor = connection.cursor()

                cursor.execute(
                    """
                    SELECT ogrenci_id, ad, soyad, ogrenci_turu, rehber_id
                    FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                    WHERE tc_kimlik = :1
                    """,
                    (tc_kimlik,),
                )
                mevcut = cursor.fetchone()

                if mevcut:
                    ogr_id, ogr_ad, ogr_soyad, mevcut_tur_raw, mevcut_rehber_id = mevcut
                    mevcut_tur = (mevcut_tur_raw or "").strip().upper()
                    ad_soyad = f"{ogr_ad or ''} {ogr_soyad or ''}".strip()

                    if mevcut_rehber_id is not None and int(mevcut_rehber_id) != rehber["user_id"]:
                        mesaj = (
                            "Bu TC Kimlik No başka bir rehber öğretmene atanmıştır. "
                            "Yalnızca kendi sorumluluğunuzdaki öğrencilere erişebilirsiniz."
                        )
                    elif mevcut_tur and mevcut_tur not in izinli_turler:
                        mesaj = (
                            f"Bu öğrenci '{mevcut_tur}' türünde kayıtlıdır ve sorumluluk alanınız "
                            f"({rehber['sorumlu_turu_etiket']}) dışındadır."
                        )
                    else:
                        if mevcut_rehber_id is None:
                            cursor.execute(
                                """
                                UPDATE "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                                SET rehber_id = :1,
                                    ogrenci_turu = NVL(ogrenci_turu, :2)
                                WHERE ogrenci_id = :3
                                """,
                                (rehber["user_id"], ogrenci_turu or None, int(ogr_id)),
                            )
                            connection.commit()
                        session["aktif_ogrenci_id"] = int(ogr_id)
                        return redirect(
                            url_for(
                                "main_routes.exam_scores_sayfasi",
                                ogrenci_id=ogr_id,
                                ad_soyad=ad_soyad,
                            )
                        )
                elif mod == "giris":
                    mesaj = "Bu TC Kimlik No ile kayıtlı öğrenci bulunamadı. Yeni kayıt oluşturabilirsiniz."
                else:
                    if not ad or not soyad:
                        mesaj = "Yeni öğrenci kaydı için Ad ve Soyad zorunludur."
                    else:
                        new_id_var = cursor.var(int)
                        cursor.execute(
                            """
                            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                                (ad, soyad, tc_kimlik, ogrenci_turu, rehber_id, created_at)
                            VALUES (:1, :2, :3, :4, :5, SYSTIMESTAMP)
                            RETURNING ogrenci_id INTO :6
                            """,
                            (ad, soyad, tc_kimlik, ogrenci_turu, rehber["user_id"], new_id_var),
                        )
                        raw_id = new_id_var.getvalue()
                        ogr_id = int(raw_id[0] if isinstance(raw_id, list) else raw_id)
                        connection.commit()
                        ad_soyad = f"{ad} {soyad}".strip()
                        session["aktif_ogrenci_id"] = int(ogr_id)
                        return redirect(
                            url_for(
                                "main_routes.exam_scores_sayfasi",
                                ogrenci_id=ogr_id,
                                ad_soyad=ad_soyad,
                            )
                        )
            except Exception as e:
                if connection:
                    connection.rollback()
                mesaj = f"İşlem sırasında hata oluştu: {e}"
            finally:
                if cursor:
                    cursor.close()
                if connection:
                    connection.close()

    ogrenciler = ogrencileri_getir(
        rehber_id=rehber["user_id"],
        izinli_turler=izinli_turler,
    )
    return render_template(
        "ogrenci_kayit.html",
        mesaj=mesaj,
        ogrenciler=ogrenciler,
        rehber=rehber,
        izinli_turler=izinli_turler,
    )

@routes_bp.route("/ana-sayfa")
def index():
    return render_template("index.html")


@routes_bp.route("/test", methods=["GET", "POST"])
def ilgi_testi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    if request.method == "POST":
        q1_score = int(request.form.get("q1"))
        q2_score = int(request.form.get("q2"))
        toplam_puan = q1_score + q2_score
        print(
            f"Alınan Test Puanları -> Soru 1: {q1_score}, Soru 2: {q2_score}, Toplam: {toplam_puan}"
        )
        return redirect(url_for("main_routes.sonuclar", puan=toplam_puan, ogrenci_id=ogrenci_id))

    return render_template("test.html", ogrenci_id=ogrenci_id)


@routes_bp.route("/sonuclar")
def sonuclar():
    aktif_ogrenci_id = _cozulmus_ogrenci_id()
    if not aktif_ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    secilen_maddeler = request.args.getlist("maddeler")

    puanlar = {
        "sayisal": 0,
        "sozel": 0,
        "esit": 0,
        "saglik": 0,
        "sanat": 0,
        "sosyal": 0,
    }

    for madde in secilen_maddeler:
        kategori = madde.split("_")[0]
        if kategori in puanlar:
            puanlar[kategori] += 1

    en_yuksek_kategori = max(puanlar, key=puanlar.get)
    toplam_isaretlenen = len(secilen_maddeler)

    sonuc_bilgileri = {
        "sayisal": {
            "alan": "Teknik, Mühendislik ve Yapay Zekâ",
            "aciklama": "Analitik düşünme, kodlama, sistem kurma ve teknik problemleri çözme konularında çok yüksek bir potansiyele adaysın. Yazılım mühendisliği ve ileri teknoloji alanları senin için biçilmiş kaftan!",
        },
        "sozel": {
            "alan": "Sözel, Dil ve Medya Yönetimi",
            "aciklama": "Güçlü ifade kabiliyetin, dil öğrenme becerin ve edebi/fikri yönün sayesinde kitleleri etkileyebileceğin, yazarlık, medya veya uluslararası iletişim alanlarında parlayabilirsin.",
        },
        "esit": {
            "alan": "Ekonomi, Yönetim ve Sosyal Bilimler",
            "aciklama": "Strateji kurma, bütçe yönetimi, liderlik ve analitik karar alma becerilerin yüksek. İşletme, iktisat ve yönetim bilişim sistemleri senin için ideal.",
        },
        "saglik": {
            "alan": "Sağlık ve Canlı Bilimleri",
            "aciklama": "Canlıların yapısına olan meraktan, insanlara yardım etme isteğinden ve doğa bilimlerine olan duyarlılığından ötürü sağlık, tıp destek teknolojileri ve biyoloji alanlarında harika işler çıkarabilirsin.",
        },
        "sanat": {
            "alan": "Tasarım, Mimari ve Sanat",
            "aciklama": "Görsel estetiğe verdiğin önem, el becerin ve yaratıcı bakış açınla mimariden dijital tasarıma, sanattan zanaatın inceliklerine kadar estetiğin olduğu her yerde başarılı olursun.",
        },
        "sosyal": {
            "alan": "Sosyoloji, Hukuk ve Araştırma",
            "aciklama": "İnsan davranışlarını inceleme, toplumsal sorunlara çözüm arama ve adalet duygusu gerektiren alanlarda (hukuk, psikoloji, sosyal araştırmalar) derinleşme potansiyelin çok yüksek.",
        },
    }

    secilen_sonuc = sonuc_bilgileri.get(
        en_yuksek_kategori,
        {
            "alan": "Çok Yönlü Kariyer Potansiyeli",
            "aciklama": "Farklı alanlarda dengeli ilgi alanlarına sahipsin. Kendi tutkularını harmanlayarak interdisipliner bir kariyer yolu çizebilirsin.",
        },
    )

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        sql = """
            INSERT INTO kariyer_sonuclari
                (toplam_puan, en_yuksek_alan, sayisal_puan, sozel_puan, esit_puan, saglik_puan, sanat_puan, sosyal_puan)
            VALUES (:1, :2, :3, :4, :5, :6, :7, :8)
        """
        cursor.execute(
            sql,
            (
                toplam_isaretlenen,
                secilen_sonuc["alan"],
                puanlar["sayisal"],
                puanlar["sozel"],
                puanlar["esit"],
                puanlar["saglik"],
                puanlar["sanat"],
                puanlar["sosyal"],
            ),
        )

        connection.commit()
        cursor.close()
        connection.close()
        print("✅ Test sonucu Oracle veritabanına başarıyla kaydedildi!")

    except Exception as e:
        print(f"❌ Veritabanı kayıt hatası: {e}")

    test_sonucu_kaydet(
        ogrenci_id=aktif_ogrenci_id,
        puanlar=puanlar,
        toplam_isaretlenen=toplam_isaretlenen,
        ilgi_kariyeri=secilen_sonuc["alan"],
    )

    return render_template(
        "sonuclar.html",
        puan=toplam_isaretlenen,
        alan=secilen_sonuc["alan"],
        aciklama=secilen_sonuc["aciklama"],
        puanlar=puanlar,
        ogrenci_id=aktif_ogrenci_id,
    )


@routes_bp.route("/gelecek-meslekleri")
def gelecek_meslekleri():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    meslekler_listesi = (
        GELECEK_TRENDLERI.get(alan)
        or GELECEK_TRENDLERI.get("Teknik, Mühendislik ve Yapay Zekâ")
        or next(iter(GELECEK_TRENDLERI.values()), [])
    )
    return render_template(
        "gelecek_meslekleri.html",
        alan=alan,
        meslekler=meslekler_listesi,
        ogrenci_id=ogrenci_id,
    )


@routes_bp.route("/karsilastirma")
def karsilastirma():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    aktif_kriter = request.args.get("kriter", "tumu")
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    secilen_veri = (
        KARSILASTIRMA_SEMASI.get(alan)
        or KARSILASTIRMA_SEMASI.get("Teknik, Mühendislik ve Yapay Zekâ")
        or next(iter(KARSILASTIRMA_SEMASI.values()), {})
    )
    return render_template(
        "karsilastirma.html",
        veri=secilen_veri,
        alan=alan,
        aktif_kriter=aktif_kriter,
        ogrenci_id=ogrenci_id,
    )


@routes_bp.route("/rol-simulasyonu")
def rol_simulasyonu():
    aktif_ogrenci_id = _cozulmus_ogrenci_id()
    if not aktif_ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    varsayilan_alan = "Teknik, Mühendislik ve Yapay Zekâ"
    alan = request.args.get("alan", varsayilan_alan)
    secilen_meslek_adi = request.args.get("meslek")

    secilen_veri = (
        SIMULASYON_VERILERI.get(alan) or SIMULASYON_VERILERI[varsayilan_alan]
    )
    meslekler = secilen_veri.get("meslekler", [])
    secilen_meslek = next(
        (m for m in meslekler if m["ad"] == secilen_meslek_adi),
        meslekler[0] if meslekler else {},
    )

    dept_id = secilen_veri.get("brans_adi", alan) if isinstance(secilen_veri, dict) else alan
    time_slot = request.args.get("time_slot") or "Genel Oturum"
    meslek_baslik = secilen_meslek.get("ad") or dept_id
    egitim_not = (
        secilen_meslek.get("egitim_zorluklari")
        or secilen_meslek.get("egitim_zorlukları")
        or f"{dept_id} simülasyonu"
    )
    task_description = f"{meslek_baslik}: {egitim_not}"
    outcome_summary = secilen_meslek.get("is_temposu")

    role_simulations_kaydet(
        ogrenci_id=aktif_ogrenci_id,
        dept_id=dept_id,
        time_slot=time_slot,
        task_description=task_description[:500],
        outcome_summary=outcome_summary[:500] if outcome_summary else None,
    )

    return render_template(
        "rol-simulasyonu.html",
        simulasyonlar=secilen_veri,
        alan=alan,
        secilen_meslek=secilen_meslek,
        secilen_meslek_adi=secilen_meslek_adi,
        ogrenci_id=aktif_ogrenci_id,
        kaynak=request.args.get("kaynak"),
    )


@routes_bp.route("/ara-sinif-yonelim", methods=["GET", "POST"])
def ara_sinif_yonelim_sayfasi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    if request.method == "POST":
        secili_dersler = [d.strip() for d in request.form.getlist("guclu_ders") if d.strip()]
    else:
        secili_dersler = [d.strip() for d in request.args.getlist("guclu_ders") if d.strip()]

    analiz = ara_sinif_yonelim_hesapla(
        ogrenci_id=ogrenci_id,
        secili_guclu_dersler=secili_dersler or None,
    )
    secili_ad_soyad = _ogrenci_ad_soyad_getir(ogrenci_id) or f"Öğrenci #{ogrenci_id}"
    ogrenci_turu = ogrenci_turunu_getir(ogrenci_id)

    tum_ders_secenekleri = [
        "Matematik", "Fizik", "Kimya", "Biyoloji",
        "Türkçe", "Türk Dili ve Edebiyatı", "Tarih", "Coğrafya", "Felsefe", "Din Kültürü",
    ]

    return render_template(
        "ara_sinif_yonelim.html",
        ogrenci_id=ogrenci_id,
        secili_ad_soyad=secili_ad_soyad,
        ogrenci_turu=ogrenci_turu,
        tum_ders_secenekleri=tum_ders_secenekleri,
        **analiz,
    )


@routes_bp.route("/yol-haritasi")
def yol_haritasi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    meslek_adi = request.args.get("meslek", "Hedef Meslek")
    alan = request.args.get("alan", "Kariyer Alanı")

    ad_kucuk = meslek_adi.lower()
    alan_kucuk = alan.lower()

    if any(
        k in ad_kucuk
        for k in [
            "uzman",
            "mühendis",
            "cerrah",
            "mimar",
            "direktör",
            "stratejist",
            "analist",
            "lider",
        ]
    ):
        if any(k in alan_kucuk for k in ["teknik", "mühendislik", "sağlık", "canlı"]):
            siralama = "İlk 5.000 - 20.000 arası"
            puan = "490 - 540 Puan aralığı"
        else:
            siralama = "İlk 10.000 - 30.000 arası"
            puan = "440 - 490 Puan aralığı"
    elif any(
        k in ad_kucuk
        for k in ["asistan", "geliştirici", "programcı", "uzman yardımcısı", "operatör"]
    ):
        siralama = "İlk 25.000 - 60.000 arası"
        puan = "400 - 460 Puan aralığı"
    else:
        siralama = "İlk 15.000 - 50.000 arası (Rekabetçi Sektör)"
        puan = "420 - 500 Puan aralığı"

    if "teknik" in alan_kucuk or "mühendis" in alan_kucuk or "yapay zekâ" in alan_kucuk:
        puan_turu = "SAYISAL (SAY)"
        tavsiye_dersler = (
            "TYT-AYT Matematik, Geometri, Fizik ve analitik problem çözme becerileri."
        )
    elif "sağlık" in alan_kucuk or "canlı" in alan_kucuk:
        puan_turu = "SAYISAL (SAY)"
        tavsiye_dersler = (
            "TYT-AYT Matematik, Biyoloji (Kalıtım ve Sistemler) ve Kimya."
        )
    elif "ekonomi" in alan_kucuk or "yönetim" in alan_kucuk or "sosyal" in alan_kucuk:
        puan_turu = "EŞİT AĞIRLIK (EA)"
        tavsiye_dersler = (
            "TYT-AYT Matematik ve Türkçe (Türk Dili ve Edebiyatı)."
        )
    elif "sözel" in alan_kucuk or "medya" in alan_kucuk:
        puan_turu = "SÖZEL (SÖZ) / DİL"
        tavsiye_dersler = (
            "Türk Dili ve Edebiyatı, Tarih, Coğrafya ve Sosyal Bilimler."
        )
    else:
        puan_turu = "SAYISAL / EŞİT AĞIRLIK (Alan Esnek)"
        tavsiye_dersler = (
            "TYT temel matematik ve Türkçe netlerini tavan yapacak soru kampları."
        )

    harita = {
        "puan_turu": puan_turu,
        "taban_siralamasi": siralama,
        "son_yil_puan": puan,
        "agirlik_verilmesi_gereken_dersler": tavsiye_dersler,
        "nasil_calisilmali": f"'{meslek_adi}' hedefine ulaşmak için lise son sınıfta sadece konu çalışmak yetmez. Haftalık deneme analizleri yaparak yanlış yaptığın soru tipleri üzerine gitmeli, bu mesleğin gerektirdiği pratik yetkinlikleri şimdiden araştırmalısın.",
        "kazananlarin_zorlandigi_noktalar": f"Geçen sene bu alandaki vizyoner rollere yerleşen öğrenciler, ilk dönem lise ezber sisteminden çıkıp üniversite düzeyindeki analitik ve pratik tempo uyum sürecinde en çok zaman yönetimi ve istikrar konularında zorlandıklarını belirtiyorlar.",
    }

    return render_template(
        "yol-haritasi.html", meslek_adi=meslek_adi, alan=alan, harita=harita, ogrenci_id=ogrenci_id
    )


@routes_bp.route("/ders_programi")
def ders_programi():
    raw_alan = request.args.get("alan")
    alan = raw_alan if (raw_alan and raw_alan.strip()) else "Teknik, Mühendislik ve Yapay Zekâ"
    meslek = request.args.get("meslek", "Hedef Meslek")
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    seviye_param = request.args.get("seviye")
    puan = _son_test_puani_getir(ogrenci_id) if not seviye_param else None
    zayif_dersler = _son_zayif_dersler_getir(ogrenci_id) if ogrenci_id else None
    ogrenci_turu = ogrenci_turunu_getir(ogrenci_id) if ogrenci_id else None
    konu_eksikleri = konu_eksiklerini_getir(ogrenci_id, sadece_eksik=True) if ogrenci_id else []

    ornek_d, ornek_y, ornek_b, yanlis_orani = 65.0, 15.0, 10.0, None
    zayif_gecmisi = []
    ders_trendleri = []
    profil = None
    if ogrenci_id:
        conn_lgs = None
        cur_lgs = None
        try:
            conn_lgs = get_db_connection()
            if conn_lgs:
                cur_lgs = conn_lgs.cursor()
                cur_lgs.execute(
                    """
                    SELECT zayif_dersler
                    FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
                    WHERE ogrenci_id = :1 AND zayif_dersler IS NOT NULL
                    ORDER BY score_id DESC
                    """,
                    (int(ogrenci_id),),
                )
                zayif_gecmisi = [str(r[0]).strip() for r in cur_lgs.fetchall() if r[0] and str(r[0]).strip()]

                if (ogrenci_turu or "").upper() == "LGS":
                    cur_lgs.execute(
                        """
                        SELECT score_id, toplam_dogru, toplam_yanlis, toplam_bos, lgs_net
                        FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
                        WHERE ogrenci_id = :1
                          AND UPPER(NVL(sinav_turu, 'LGS')) = 'LGS'
                        ORDER BY score_id DESC
                        FETCH FIRST 1 ROWS ONLY
                        """,
                        (int(ogrenci_id),),
                    )
                    row_lgs = cur_lgs.fetchone()
                    if row_lgs:
                        sid, td, ty, tb, lnet = row_lgs
                        if td is None or ty is None:
                            cur_lgs.execute(
                                """
                                SELECT SUM(NVL(dogru_sayisi, 0)), SUM(NVL(yanlis_sayisi, 0))
                                FROM "C##CAREER_PLANNING_ASSISTANT".exam_score_subjects
                                WHERE score_id = :1
                                """,
                                (int(sid),),
                            )
                            srow = cur_lgs.fetchone()
                            if srow and (srow[0] or srow[1]):
                                td, ty = float(srow[0] or 0), float(srow[1] or 0)
                        if td is not None or ty is not None:
                            ornek_d = float(td or 0)
                            ornek_y = float(ty or 0)
                            ornek_b = float(tb) if tb is not None else max(0.0, 90.0 - ornek_d - ornek_y)
                            top_cevap = ornek_d + ornek_y
                            if top_cevap > 0:
                                yanlis_orani = round((ornek_y / top_cevap) * 100.0, 1)
                        elif lnet is not None:
                            ornek_d = max(0.0, min(90.0, float(lnet) + 5.0))
                            ornek_y = 15.0
                            ornek_b = max(0.0, 90.0 - ornek_d - ornek_y)
        except Exception:
            pass
        finally:
            if cur_lgs:
                cur_lgs.close()
            if conn_lgs:
                conn_lgs.close()

        try:
            profil = ogrenci_profil_analizi_olustur(ogrenci_id, ogrenci_turu_override=ogrenci_turu)
            ders_trendleri = profil.get("ders_trendleri") or []
            if yanlis_orani is None and profil.get("veri_var_mi"):
                yanlis_orani = (profil.get("yol_ozeti") or {}).get("genel_yanlis_orani")
            if (puan is None) and profil.get("veri_var_mi"):
                puan = ((profil.get("denemeler") or [{}])[-1]).get("puan")
            if not raw_alan and profil.get("kariyer_ozeti") and profil["kariyer_ozeti"].get("kategori"):
                alan = profil["kariyer_ozeti"]["kategori"]
        except Exception:
            ders_trendleri = []
            profil = None

    program = kisisel_program_olustur(
        alan=(raw_alan if (raw_alan and raw_alan.strip()) else (alan if profil and profil.get("kariyer_ozeti") else None)),
        ogrenci_turu=ogrenci_turu,
        seviye_param=seviye_param,
        puan=puan,
        zayif_dersler=zayif_dersler,
        konu_eksikleri=konu_eksikleri,
        yanlis_orani=yanlis_orani,
        ornek_dogru=ornek_d,
        ornek_yanlis=ornek_y,
        ornek_bos=ornek_b,
        zayif_gecmisi=zayif_gecmisi,
        ders_trendleri=ders_trendleri,
        analiz=profil,
    )

    return render_template(
        "ders_programi.html",
        program_adi=program["program_adi"],
        alt_baslik=program["alt_baslik"],
        ozet=program.get("ozet", {}),
        seviye=program.get("seviye", "gelisen"),
        eksik_plani=program["eksik_plani"],
        gunler=program["gunler"],
        mental_paket=program.get("mental_paket"),
        zayif_ozet_listesi=program.get("zayif_ozet_listesi", []),
        gelisim_plani=program.get("gelisim_plani"),
        alan=alan,
        meslek=meslek,
        zayif_dersler=program.get("tum_zayif_dersler_metni") or zayif_dersler,
        ogrenci_id=ogrenci_id,
        ogrenci_turu=ogrenci_turu or program["ogrenci_turu"],
        konu_eksikleri=konu_eksikleri,
    )


@routes_bp.route("/skill-gaps")
def skill_gaps_sayfasi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    ogrenci_turu = (ogrenci_turunu_getir(ogrenci_id) or "YKS").upper()
    if ogrenci_turu == "LGS":
        yeniden = request.args.get("guncelle") == "1"
        lgs_analiz = lgs_skill_gaps_olustur(ogrenci_id, yeniden_hesapla=yeniden)
        return render_template(
            "lgs_skill_gaps.html",
            ogrenci_id=ogrenci_id,
            ogrenci_turu=ogrenci_turu,
            lgs_analiz=lgs_analiz,
        )

    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    kayitlar = _skill_gaps_getir(ogrenci_id)

    if not kayitlar:
        son_puan = _son_test_puani_getir(ogrenci_id)
        if son_puan is not None:
            skill_gaps_birlesik_kaydet(
                ogrenci_id=ogrenci_id, alan_adi=alan, test_puani=son_puan
            )
            kayitlar = _skill_gaps_getir(ogrenci_id)

    return render_template(
        "skill_gaps.html",
        ogrenci_id=ogrenci_id,
        alan=alan,
        kayitlar=kayitlar,
    )


@routes_bp.route("/lgs-skill-gaps")
def lgs_skill_gaps_sayfasi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    yeniden = request.args.get("guncelle") == "1"
    lgs_analiz = lgs_skill_gaps_olustur(ogrenci_id, yeniden_hesapla=yeniden)
    return render_template(
        "lgs_skill_gaps.html",
        ogrenci_id=ogrenci_id,
        ogrenci_turu="LGS",
        lgs_analiz=lgs_analiz,
    )


@routes_bp.route("/bitti")
def bitti():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    return render_template("bitti.html", alan=alan, ogrenci_id=ogrenci_id)

def _ogrenci_ad_soyad_getir(ogrenci_id):
    if not ogrenci_id:
        return ""
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return ""
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT ad, soyad
            FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
            WHERE ogrenci_id = :1
            """,
            (int(ogrenci_id),),
        )
        row = cursor.fetchone()
        if row:
            return f"{row[0] or ''} {row[1] or ''}".strip()
    except Exception:
        pass
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
    return ""


@routes_bp.route("/exam_score", methods=["GET", "POST"])
@routes_bp.route("/exam-scores", methods=["GET", "POST"])
def exam_scores_sayfasi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    rehber = getattr(g, "aktif_rehber", None)
    mesaj = None
    son_kayit_score_id = None

    if request.method == "POST":
        kayitli_tur = (ogrenci_turunu_getir(ogrenci_id) or "").upper()
        try:
            son_kayit_score_id, konu_kayitlari, sinav_tur_u, hata_msg = formdan_deneme_sonucu_kaydet(
                ogrenci_id=ogrenci_id,
                form=request.form,
                kayitli_tur=kayitli_tur,
                kaydet_fn=exam_score_kaydet,
            )
            if hata_msg:
                mesaj = hata_msg
            elif konu_kayitlari:
                mesaj = (
                    f"✅ {sinav_tur_u} deneme sonucu ve {len(konu_kayitlari)} ders/konu "
                    f"eksikliği kaydedildi! Konu tekrarı, test ve PDF çıktısı hazır."
                )
            else:
                mesaj = f"✅ {sinav_tur_u} deneme sonucu başarıyla kaydedildi!"
        except Exception as e:
            print(f"❌ Deneme kayıt hatası: {e}")
            traceback.print_exc()
            mesaj = f"Kayıt sırasında hata oluştu: {e}"

    denemeler = _denemeleri_getir(ogrenci_id)
    konu_haritasi = ogrenci_konu_haritasi_getir(ogrenci_id)
    son_lgs = _son_lgs_denemesini_coz(ogrenci_id, denemeler)

    if son_lgs:
        lgs_puan, dilim_tahmin = _lgs_net_ten_puan_ve_dilim(son_lgs.get("lgs_net"))
        if son_lgs.get("lgs_puan") is None and lgs_puan is not None:
            son_lgs["lgs_puan"] = lgs_puan
        if son_lgs.get("yuzdelik_dilim") is None and dilim_tahmin is not None:
            son_lgs["yuzdelik_dilim"] = dilim_tahmin

    lgs_projeksiyon = nitelikli_lise_projeksiyon_hesapla(son_lgs) if son_lgs else None
    if isinstance(lgs_projeksiyon, dict) and son_lgs:
        if lgs_projeksiyon.get("lgs_puan") is None and son_lgs.get("lgs_puan") is not None:
            lgs_projeksiyon["lgs_puan"] = son_lgs["lgs_puan"]
    secili_ad_soyad = (request.args.get("ad_soyad") or request.form.get("ogrenci_ad_soyad") or "").strip()
    if not secili_ad_soyad:
        secili_ad_soyad = _ogrenci_ad_soyad_getir(ogrenci_id)

    print("DEBUG GET exam_score:", dict(request.args), "secili_ad_soyad:", repr(secili_ad_soyad))
    ogrenci_turu = ogrenci_turunu_getir(ogrenci_id)
    rehber_ogrencileri = (
        ogrencileri_getir(
            rehber_id=rehber["user_id"],
            izinli_turler=rehber["izinli_turler"],
        )
        if rehber
        else []
    )
    sistem_denemeleri = deneme_tanimlarini_getir(ogrenci_turu=ogrenci_turu)
    hazir_deneme_pdfleri = hazir_deneme_pdflerini_listele(sinav_turu=ogrenci_turu)
    yayinevi_pdfleri = yayinevi_pdflerini_listele()
    yanlis_havuz_ozet = ogrenci_yanlis_havuz_ozeti(ogrenci_id)
    return render_template(
        "exam_score.html",
        ogrenci_id=ogrenci_id,
        secili_ad_soyad=secili_ad_soyad,
        ogrenciler=rehber_ogrencileri,
        sistem_denemeleri=sistem_denemeleri,
        hazir_deneme_pdfleri=hazir_deneme_pdfleri,
        yayinevi_pdfleri=yayinevi_pdfleri,
        denemeler=denemeler,
        mesaj=mesaj,
        son_deneme=son_lgs,
        projeksiyon=lgs_projeksiyon,
        ogrenci_turu=ogrenci_turu,
        konu_katalogu=KONU_KATALOGU,
        konu_haritasi=konu_haritasi,
        son_kayit_score_id=son_kayit_score_id,
        yanlis_havuz_ozet=yanlis_havuz_ozet,
    )


@routes_bp.route("/api/deneme-yukle", methods=["POST"])
def api_deneme_yukle():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401

    deneme_adi = (request.form.get("deneme_adi") or "").strip()
    sinav_turu = (request.form.get("sinav_turu") or "LGS").strip().upper()
    ayt_alan = (request.form.get("ayt_alan") or "SAY").strip().upper()
    exam_year = int(request.form.get("exam_year") or 2026)
    kitapcik = (request.form.get("kitapcik") or "A").strip().upper()

    izinli = set(rehber["izinli_turler"])
    if sinav_turu == "LGS" and "LGS" not in izinli:
        return jsonify({"ok": False, "hata": "Yalnızca kendi sorumluluk alanınızdaki denemeleri yükleyebilirsiniz."}), 403
    if sinav_turu in ("YKS", "TYT", "AYT") and not (izinli & {"YKS", "ARA"}):
        return jsonify({"ok": False, "hata": "Yalnızca LGS denemeleri yükleyebilirsiniz."}), 403

    dosya = request.files.get("deneme_dosyasi")
    ham_metin = (request.form.get("deneme_metni") or "").strip()
    if dosya and dosya.filename:
        dosya_bytes = dosya.read()
        dosya_adi = dosya.filename
        if not deneme_adi:
            deneme_adi = dosya.filename.rsplit(".", 1)[0]
    elif ham_metin:
        dosya_bytes = ham_metin.encode("utf-8")
        dosya_adi = "manuel_deneme.txt"
    else:
        return jsonify({"ok": False, "hata": "Lütfen Excel (.xlsx/.xls), PDF, CSV veya TXT deneme dosyası seçin ya da soru listesini yapıştırın."}), 400

    try:
        sorular = deneme_dosyasi_cozumle(
            dosya_bytes=dosya_bytes,
            dosya_adi=dosya_adi,
            sinav_turu=sinav_turu,
            ayt_alan=ayt_alan,
        )
        deneme_id = deneme_tanimi_kaydet(
            deneme_adi=deneme_adi,
            sinav_turu=sinav_turu,
            sorular=sorular,
            ayt_alan=ayt_alan,
            exam_year=exam_year,
            kitapcik=kitapcik,
            rehber_id=rehber["user_id"],
            kaynak_dosya_adi=dosya_adi,
        )
        return jsonify({
            "ok": True,
            "deneme": {
                "deneme_id": deneme_id,
                "deneme_adi": deneme_adi,
                "sinav_turu": sinav_turu,
                "ayt_alan": ayt_alan,
                "exam_year": exam_year,
                "kitapcik": kitapcik,
                "toplam_soru": len(sorular),
            },
            "mesaj": f"✅ '{deneme_adi}' ({len(sorular)} soru, konu ve cevap anahtarı) sisteme yüklendi.",
        })
    except Exception as e:
        return jsonify({"ok": False, "hata": str(e)}), 400


@routes_bp.route("/api/deneme-sorulari/<int:deneme_id>")
def api_deneme_sorulari(deneme_id):
    deneme, sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return jsonify({"ok": False, "hata": "Deneme bulunamadı."}), 404
    return jsonify({"ok": True, "deneme": deneme, "sorular": sorular})


@routes_bp.route("/api/optik-degerlendir", methods=["POST"])
def api_optik_degerlendir():
    raw_deneme = request.form.get("deneme_id")
    if not raw_deneme or not str(raw_deneme).isdigit():
        return jsonify({"ok": False, "hata": "Lütfen önce sistemden bir deneme sınavı seçin."}), 400
    deneme_id = int(raw_deneme)

    ogrenci_id = _cozulmus_ogrenci_id()
    deneme, _ = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return jsonify({"ok": False, "hata": "Seçilen deneme bulunamadı."}), 404

    if ogrenci_id:
        ogr_tur = (ogrenci_turunu_getir(ogrenci_id) or "").upper()
        if ogr_tur == "LGS" and deneme["sinav_turu"] != "LGS":
            return jsonify({"ok": False, "hata": "LGS öğrencisine yalnızca LGS denemesi okutulabilir."}), 400
        if ogr_tur in ("YKS", "ARA") and deneme["sinav_turu"] == "LGS":
            return jsonify({"ok": False, "hata": "YKS/Ara sınıf öğrencisine LGS denemesi okutulamaz."}), 400

    dosya = request.files.get("optik_dosyasi")
    ham_metin = (request.form.get("optik_metni") or "").strip()
    if dosya and dosya.filename:
        optik_girdi = dosya.read()
        dosya_adi = dosya.filename
    elif ham_metin:
        optik_girdi = ham_metin
        dosya_adi = "optik.txt"
    else:
        return jsonify({"ok": False, "hata": "Lütfen öğrencinin optik dosyasını (.xlsx/.xls/.pdf/.txt/.csv) yükleyin veya optik metnini yapıştırın."}), 400

    try:
        sonuc = optik_degerlendir(
            deneme_id=deneme_id,
            optik_bytes_veya_metin=optik_girdi,
            dosya_adi=dosya_adi,
        )
        return jsonify({"ok": True, **sonuc})
    except Exception as e:
        return jsonify({"ok": False, "hata": str(e)}), 400


@routes_bp.route("/api/karne-oku", methods=["POST"])
def api_karne_oku():
    rehber = getattr(g, "aktif_rehber", None)
    ogr_hesap = getattr(g, "aktif_ogrenci_hesap", None)
    if not rehber and not ogr_hesap:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401

    ogrenci_id = ogr_hesap["ogrenci_id"] if ogr_hesap else _cozulmus_ogrenci_id()
    ogr_turu = (ogrenci_turunu_getir(ogrenci_id) or "").strip().upper() if ogrenci_id else ""

    tercih_tur = (request.form.get("sinav_turu") or "AUTO").strip().upper()
    if ogr_turu == "LGS":
        if tercih_tur in ("YKS", "TYT", "AYT", "SDS"):
            return jsonify({"ok": False, "hata": "LGS öğrencisi için yalnızca LGS karnesi okutulabilir."}), 400
        tercih_tur = "LGS"
    elif ogr_turu in ("YKS", "ARA") and tercih_tur == "LGS":
        return jsonify({"ok": False, "hata": "YKS ve Ara Sınıf öğrencileri için LGS karnesi yüklenemez."}), 400

    ayt_alan = (request.form.get("ayt_alan") or "SAY").strip().upper()
    dosya = request.files.get("karne_dosyasi")
    ham_metin = (request.form.get("karne_metni") or "").strip()

    dosya_bytes = None
    dosya_adi = ""
    if dosya and dosya.filename:
        dosya_bytes = dosya.read()
        dosya_adi = dosya.filename
    elif not ham_metin:
        return jsonify(
            {
                "ok": False,
                "hata": "Lütfen bir karne dosyası (PDF, JPG, PNG, JPEG, WEBP) seçin, ekran görüntüsü yapıştırın veya karne metni girin.",
            }
        ), 400

    try:
        sonuc = karne_cozumle(
            dosya_bytes=dosya_bytes,
            dosya_adi=dosya_adi,
            ham_metin=ham_metin,
            tercih_edilen_tur=tercih_tur,
            ayt_alan_ipucu=ayt_alan,
            ogrenci_kademe_ipucu=ogr_turu or None,
        )
        if ogr_turu in ("YKS", "ARA") and sonuc.get("sinav_turu") == "LGS":
            hedef_tur = "SDS" if ogr_turu == "ARA" else "TYT"
            sonuc = karne_cozumle(
                dosya_bytes=dosya_bytes,
                dosya_adi=dosya_adi,
                ham_metin=ham_metin,
                tercih_edilen_tur=hedef_tur,
                ayt_alan_ipucu=ayt_alan,
                ogrenci_kademe_ipucu=ogr_turu,
            )
            sonuc.setdefault("uyarilar", []).append(
                f"Öğrenci {'Ara Sınıf' if ogr_turu == 'ARA' else 'YKS'} kademesinde olduğu için sınav türü {hedef_tur} olarak uyarlandı."
            )

        zaten_kayitli = False
        mukerrer_uyari = None
        if ogrenci_id:
            conn_chk = get_db_connection()
            if conn_chk:
                cur_chk = None
                try:
                    cur_chk = conn_chk.cursor()
                    ders_lst = [
                        (v["oturum"], v["ders_adi"], v["d"], v["y"])
                        for v in (sonuc.get("ders_prefix_dy") or {}).values()
                    ]
                    mukerrer = mukerrer_deneme_bul(
                        cursor=cur_chk,
                        ogrenci_id=int(ogrenci_id),
                        sinav_turu=sonuc.get("sinav_turu") or "LGS",
                        deneme_adi=sonuc.get("deneme_adi") or "",
                        exam_year=int(sonuc.get("exam_year") or 2026),
                        total_net=sonuc.get("total_net"),
                        calculated_placement_score=sonuc.get("puan"),
                        ders_kayitlari=ders_lst,
                    )
                    if mukerrer:
                        zaten_kayitli = True
                        mukerrer_uyari = (
                            f"⚠️ Dikkat: Bu deneme ('{mukerrer['deneme_adi']}') zaten kayıtlı görünüyor. "
                            f"Çift yüklemeyi önlemek için tekrar kaydedilmeyecektir."
                        )
                finally:
                    if cur_chk:
                        cur_chk.close()
                    conn_chk.close()

        return jsonify(
            {
                "ok": True,
                "zaten_kayitli": zaten_kayitli,
                "mukerrer_uyari": mukerrer_uyari,
                **sonuc,
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "hata": str(e)}), 400


@routes_bp.route("/api/mukerrer-deneme-temizle", methods=["POST"])
def api_mukerrer_deneme_temizle():
    rehber = getattr(g, "aktif_rehber", None)
    ogr_hesap = getattr(g, "aktif_ogrenci_hesap", None)
    if not rehber and not ogr_hesap:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401

    ogrenci_id = ogr_hesap["ogrenci_id"] if ogr_hesap else _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return jsonify({"ok": False, "hata": "Öğrenci seçilmedi."}), 400

    try:
        rapor = mukerrer_denemeleri_temizle(ogrenci_id=int(ogrenci_id), kuru_calistirma=False)
        silinen = int(rapor.get("silinen_sayisi") or 0)
        if silinen > 0:
            mesaj = f"🧹 {silinen} adet mükerrer (çift) deneme kaydı güvenli şekilde kaldırıldı."
        else:
            mesaj = "✅ Çift (mükerrer) deneme kaydı bulunamadı; listeniz temiz."
        return jsonify({"ok": True, "mesaj": mesaj, **rapor})
    except Exception as e:
        return jsonify({"ok": False, "hata": str(e)}), 400


@routes_bp.route("/deneme-sablonu/<int:deneme_id>")
def deneme_sablonu_indir(deneme_id):
    fmt = (request.args.get("format") or "csv").strip().lower()
    deneme, _ = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not deneme:
        return "Deneme bulunamadı.", 404

    if fmt == "pdf":
        data = ornek_deneme_pdf_uret(deneme_id)
        return Response(
            data,
            mimetype="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="deneme_{deneme_id}_cevap_anahtari.pdf"'},
        )
    if fmt == "xlsx":
        data = ornek_deneme_xlsx_uret(deneme_id)
        return Response(
            data,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="deneme_{deneme_id}_cevap_anahtari.xlsx"'},
        )
    if fmt == "optik_xlsx":
        ogrenci_id = _cozulmus_ogrenci_id()
        ad = _ogrenci_ad_soyad_getir(ogrenci_id) if ogrenci_id else "Ogrenci"
        data = ornek_optik_xlsx_uret(deneme_id, ogrenci_ad=ad or "Ogrenci")
        return Response(
            data,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="ornek_ogrenci_optik_{deneme_id}.xlsx"'},
        )
    if fmt == "optik":
        ogrenci_id = _cozulmus_ogrenci_id()
        ad = _ogrenci_ad_soyad_getir(ogrenci_id) if ogrenci_id else "Ogrenci"
        txt = ornek_optik_txt_uret(deneme_id, ogrenci_ad=ad or "Ogrenci")
        return Response(
            txt.encode("utf-8"),
            mimetype="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="ornek_ogrenci_optik_{deneme_id}.txt"'},
        )

    csv_data = ornek_deneme_csv_uret(deneme_id)
    return Response(
        csv_data.encode("utf-8-sig"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="deneme_{deneme_id}_cevap_anahtari.csv"'},
    )


def _konu_calisma_verisi_hazirla(
    ogrenci_id,
    score_id=None,
    ders=None,
    konu=None,
    sinav_turu=None,
    hedef_soru_sayisi=20,
    test_no=1,
    gecmisi_kaydet=False,
    tekrarsiz=True,
):
    ogrenci_turu = ogrenci_turunu_getir(ogrenci_id)
    secili_ad_soyad = _ogrenci_ad_soyad_getir(ogrenci_id)
    denemeler = _denemeleri_getir(ogrenci_id)
    db_konular = konu_eksiklerini_getir(ogrenci_id, score_id=score_id)

    ham_tur = (sinav_turu or ogrenci_turu or "LGS").upper()
    if ham_tur in ("LGS", "TYT", "AYT"):
        aktif_tur = ham_tur
    elif ham_tur in ("YKS", "ARA"):
        aktif_tur = "AYT" if (ders and ders.strip().upper().startswith("AYT")) else "TYT"
    else:
        aktif_tur = "LGS"

    if ogrenci_turu in ("YKS", "ARA") and aktif_tur == "LGS" and not sinav_turu:
        aktif_tur = "TYT"

    t_no = max(1, min(20, int(test_no or 1)))
    paketler = []
    sayfa_gorulen = set()
    if ders and konu:
        p = konu_calisma_paketi_uret(
            ders,
            konu,
            sinav_turu=aktif_tur,
            hedef_soru_sayisi=hedef_soru_sayisi,
            test_no=t_no,
            ogrenci_id=ogrenci_id,
            gecmisi_kaydet=gecmisi_kaydet,
            tekrarsiz=tekrarsiz,
            havuz_modu="eksik",
            ek_haric_hashler=sayfa_gorulen,
        )
        for s_item in p.get("sorular", []):
            if s_item.get("soru_hash"):
                sayfa_gorulen.add(s_item["soru_hash"])
            if s_item.get("cekirdek_hash"):
                sayfa_gorulen.add(s_item["cekirdek_hash"])
        p["kaynak"] = "Özel / Seçili Konu"
        p["dogru"] = 0
        p["yanlis"] = 1
        p["bos"] = 0
        p["soru_notu"] = None
        p["yuklu_pdf"] = konu_pdf_bul(p["sinav_turu"], p["ders_adi"], p["konu_adi"], test_no=t_no)
        p["hazir_testler"] = konu_hazir_testleri_getir(p["sinav_turu"], p["ders_adi"], p["konu_adi"])
        paketler.append(p)
    elif db_konular:
        eksikler = [k for k in db_konular if k.get("eksik_durumu") != "IYI"]
        hedef_liste = eksikler if eksikler else db_konular
        gorulen = set()
        for item in hedef_liste:
            key = (item["ders_adi"].lower(), item["konu_adi"].lower())
            if key in gorulen:
                continue
            gorulen.add(key)
            p = konu_calisma_paketi_uret(
                item["ders_adi"],
                item["konu_adi"],
                sinav_turu=item.get("oturum") or item.get("sinav_turu") or aktif_tur,
                hedef_soru_sayisi=hedef_soru_sayisi,
                test_no=t_no,
                ogrenci_id=ogrenci_id,
                dogru=item.get("dogru", 0) or 0,
                yanlis=item.get("yanlis", 1) or 0,
                bos=item.get("bos", 0) or 0,
                gecmisi_kaydet=gecmisi_kaydet,
                tekrarsiz=tekrarsiz,
                havuz_modu="eksik",
                ek_haric_hashler=sayfa_gorulen,
            )
            for s_item in p.get("sorular", []):
                if s_item.get("soru_hash"):
                    sayfa_gorulen.add(s_item["soru_hash"])
                if s_item.get("cekirdek_hash"):
                    sayfa_gorulen.add(s_item["cekirdek_hash"])
            p["kaynak"] = item.get("deneme_adi") or "Deneme Analizi"
            p["dogru"] = item.get("dogru", 0)
            p["yanlis"] = item.get("yanlis", 0)
            p["bos"] = item.get("bos", 0)
            p["soru_notu"] = item.get("soru_notu")
            p["oturum"] = item.get("oturum")
            p["yuklu_pdf"] = konu_pdf_bul(p["sinav_turu"], p["ders_adi"], p["konu_adi"], test_no=t_no)
            p["hazir_testler"] = konu_hazir_testleri_getir(p["sinav_turu"], p["ders_adi"], p["konu_adi"])
            paketler.append(p)

    # Konu kaydı yoksa ama denemede zayif_dersler varsa bilgi amaçlı aktar
    zayif_dersler_metni = None
    secili_deneme_adi = None
    if denemeler:
        for d in denemeler:
            d_score_id = d[9] if len(d) > 9 else None
            if score_id and d_score_id != score_id:
                continue
            secili_deneme_adi = d[1]
            zayif_dersler_metni = d[7]
            if not sinav_turu and d[0]:
                d_tur = str(d[0]).upper()
                if d_tur in ("LGS", "TYT", "AYT"):
                    aktif_tur = d_tur
                elif d_tur in ("YKS", "ARA"):
                    aktif_tur = "TYT"
            break

    return {
        "ogrenci_id": ogrenci_id,
        "secili_ad_soyad": secili_ad_soyad or f"Öğrenci #{ogrenci_id}",
        "ogrenci_turu": ogrenci_turu,
        "aktif_tur": aktif_tur,
        "score_id": score_id,
        "secili_deneme_adi": secili_deneme_adi,
        "zayif_dersler_metni": zayif_dersler_metni,
        "denemeler": denemeler,
        "db_konular": db_konular,
        "paketler": paketler,
        "secili_ders": ders,
        "secili_konu": konu,
        "tarih": datetime.now().strftime("%d.%m.%Y"),
    }


@routes_bp.route("/konu-calisma", methods=["GET", "POST"])
def konu_calisma_sayfasi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    raw_score = request.args.get("score_id") or request.form.get("score_id")
    score_id = int(raw_score) if raw_score and str(raw_score).isdigit() else None
    ders = (request.args.get("ders") or "").strip() or None
    konu = (request.args.get("konu") or "").strip() or None
    sinav_turu = (request.args.get("sinav_turu") or "").strip().upper() or None
    mesaj = None

    if request.method == "POST":
        form_ders = (request.form.get("ders_adi") or "").strip()
        form_konu = (request.form.get("konu_adi") or "").strip()
        ogr_tur_kayit = (ogrenci_turunu_getir(ogrenci_id) or "").upper()
        varsayilan_ot = "TYT" if ogr_tur_kayit in ("YKS", "ARA") else "LGS"
        form_oturum = (request.form.get("oturum") or sinav_turu or varsayilan_ot).strip().upper()
        if form_oturum in ("YKS", "ARA"):
            form_oturum = "AYT" if form_ders.upper().startswith("AYT") else "TYT"
        sinav_turu = form_oturum
        form_d = _float_veya_none(request.form.get("dogru_sayisi")) or 0.0
        form_y = _float_veya_none(request.form.get("yanlis_sayisi"))
        form_b = _float_veya_none(request.form.get("bos_sayisi")) or 0.0
        if form_y is None:
            form_y = 1.0
        soru_notu = (request.form.get("soru_notu") or "").strip() or None
        kaydet_bayrak = request.form.get("db_kaydet") == "1"

        if form_ders and form_konu:
            if kaydet_bayrak:
                kaydedilen_score_id = denemeye_konu_ekle(
                    ogrenci_id=ogrenci_id,
                    ders_adi=form_ders,
                    konu_adi=form_konu,
                    score_id=score_id,
                    oturum=form_oturum,
                    dogru=form_d,
                    yanlis=form_y,
                    bos=form_b,
                    soru_notu=soru_notu,
                )
                if kaydedilen_score_id:
                    score_id = kaydedilen_score_id
                    mesaj = f"✅ '{form_ders} — {form_konu}' veritabanına kaydedildi; konu tekrarı ve testi güncellendi."
                else:
                    ders = form_ders
                    konu = form_konu
                    mesaj = f"ℹ️ '{form_ders} — {form_konu}' için anlık konu tekrarı ve testi üretildi."
            else:
                ders = form_ders
                konu = form_konu
                mesaj = f"✨ '{form_ders} — {form_konu}' için konu tekrarı ve testi üretildi."

    veri = _konu_calisma_verisi_hazirla(
        ogrenci_id=ogrenci_id,
        score_id=score_id,
        ders=ders,
        konu=konu,
        sinav_turu=sinav_turu,
        hedef_soru_sayisi=20,
    )
    veri["mesaj"] = mesaj
    veri["secili_ders"] = ders
    veri["secili_konu"] = konu
    veri["konu_katalogu"] = KONU_KATALOGU
    veri["yuklu_pdfler"] = konu_pdf_listele()
    veri["yayinevi_pdfleri"] = yayinevi_pdflerini_listele()
    veri["gorulen_soru_sayisi"] = ogrenci_soru_gecmisi_sayisi(ogrenci_id)
    veri["internet_havuz_ozet"] = internet_havuzu_ozeti()
    veri["hazir_deneme_pdfleri"] = hazir_deneme_pdflerini_listele(sinav_turu=veri["ogrenci_turu"])
    return render_template("konu_calisma.html", **veri)


@routes_bp.route("/api/konu-pdf-yukle", methods=["POST"])
def api_konu_pdf_yukle():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401

    sinav_turu = (request.form.get("sinav_turu") or "LGS").strip().upper()
    ders_adi = (request.form.get("ders_adi") or "").strip()
    konu_adi = (request.form.get("konu_adi") or "").strip()
    baslik = (request.form.get("baslik") or "").strip() or None
    raw_test_no = request.form.get("test_no")
    test_no = int(raw_test_no) if raw_test_no and str(raw_test_no).isdigit() else 1
    dosya = request.files.get("pdf_dosyasi")
    if not dosya or not dosya.filename:
        return jsonify({"ok": False, "hata": "Lütfen bir PDF dosyası seçin."}), 400

    try:
        kayit = konu_pdf_kaydet(
            sinav_turu=sinav_turu,
            ders_adi=ders_adi,
            konu_adi=konu_adi,
            dosya_bytes=dosya.read(),
            dosya_adi=dosya.filename,
            rehber_id=rehber["user_id"],
            baslik=baslik,
            test_no=test_no,
        )
        return jsonify({
            "ok": True,
            "pdf": kayit,
            "mesaj": f"✅ '{kayit['ders_adi']} — {kayit['konu_adi']} (Test {kayit['test_no']})' için PDF arşive yüklendi.",
        })
    except Exception as e:
        return jsonify({"ok": False, "hata": str(e)}), 400


@routes_bp.route("/konu-calisma/yazdir")
def konu_calisma_yazdir():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    raw_score = request.args.get("score_id")
    score_id = int(raw_score) if raw_score and str(raw_score).isdigit() else None
    ders = (request.args.get("ders") or "").strip() or None
    konu = (request.args.get("konu") or "").strip() or None
    sinav_turu = (request.args.get("sinav_turu") or "").strip().upper() or None
    cevap_anahtari = request.args.get("cevap_anahtari", "1") != "0"
    autoprint = request.args.get("autoprint") == "1"
    raw_test_no = request.args.get("test_no")
    test_no = int(raw_test_no) if raw_test_no and str(raw_test_no).isdigit() else 1

    veri = _konu_calisma_verisi_hazirla(
        ogrenci_id=ogrenci_id,
        score_id=score_id,
        ders=ders,
        konu=konu,
        sinav_turu=sinav_turu,
        hedef_soru_sayisi=50,
        test_no=test_no,
    )
    veri["cevap_anahtari"] = cevap_anahtari
    veri["autoprint"] = autoprint
    veri["pdf_modu"] = False
    return render_template("konu_calisma_yazdir.html", **veri)


@routes_bp.route("/konu-calisma/pdf")
def konu_calisma_pdf():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    raw_score = request.args.get("score_id")
    score_id = int(raw_score) if raw_score and str(raw_score).isdigit() else None
    ders = (request.args.get("ders") or "").strip() or None
    konu = (request.args.get("konu") or "").strip() or None
    sinav_turu = (request.args.get("sinav_turu") or "").strip().upper() or None
    cevap_anahtari = request.args.get("cevap_anahtari", "1") != "0"
    raw_test_no = request.args.get("test_no")
    test_no = int(raw_test_no) if raw_test_no and str(raw_test_no).isdigit() else 1
    kisisel = request.args.get("kisisel", "0") == "1"
    raw_mod = (request.args.get("mod") or "eksik").strip().lower()
    havuz_modu = "hizli" if raw_mod == "hizli" else "eksik"
    raw_soru_say = request.args.get("soru_sayisi")
    hedef_soru_pdf = max(20, min(50, int(raw_soru_say))) if (raw_soru_say and str(raw_soru_say).isdigit()) else 50

    # Kişiye özel tekrarsız + eksiğe göre uyarlı PDF istendiyse canlı üret ve çözülenleri geçmişe kaydet
    if kisisel and ders and konu:
        eff_tur = sinav_turu or ogrenci_turunu_getir(ogrenci_id) or "LGS"
        paket = konu_calisma_paketi_uret(
            ders_adi=ders,
            konu_adi=konu,
            sinav_turu=eff_tur,
            hedef_soru_sayisi=hedef_soru_pdf,
            test_no=test_no,
            ogrenci_id=ogrenci_id,
            gecmisi_kaydet=True,
            tekrarsiz=True,
            havuz_modu=havuz_modu,
        )
        pdf_bytes = konu_test_pdf_bytes_uret(paket, test_no=test_no, cevap_anahtari=cevap_anahtari)
        dosya_adi = f"kisisel_tekrarsiz_{test_no}_ogrenci_{ogrenci_id}.pdf"
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{dosya_adi}"',
                "Cache-Control": "no-store",
            },
        )

    # 1. Tek konu isteniyorsa önce pdf/ klasöründeki hazır test PDF'ine, yoksa disk önbelleğine bak
    cache_yolu = None
    if ders and konu:
        eff_tur = sinav_turu or ogrenci_turunu_getir(ogrenci_id) or "LGS"
        if cevap_anahtari:
            yuklu = konu_pdf_bul(eff_tur, ders, konu, test_no=test_no)
            if yuklu:
                with open(yuklu["dosya_yolu"], "rb") as pf:
                    return Response(
                        pf.read(),
                        mimetype="application/pdf",
                        headers={
                            "Content-Disposition": f'attachment; filename="{yuklu["dosya_adi"]}"',
                            "Cache-Control": "no-store",
                        },
                    )
        cache_yolu = konu_pdf_cache_yolu(
            eff_tur, ders, konu, cevap_anahtari=cevap_anahtari, test_no=test_no
        )
        if os.path.exists(cache_yolu):
            with open(cache_yolu, "rb") as cf:
                dosya_adi = f"konu_tekrari_test_{test_no}_ogrenci_{ogrenci_id}.pdf"
                return Response(
                    cf.read(),
                    mimetype="application/pdf",
                    headers={
                        "Content-Disposition": f'attachment; filename="{dosya_adi}"',
                        "Cache-Control": "no-store",
                    },
                )

    veri = _konu_calisma_verisi_hazirla(
        ogrenci_id=ogrenci_id,
        score_id=score_id,
        ders=ders,
        konu=konu,
        sinav_turu=sinav_turu,
        hedef_soru_sayisi=50,
        test_no=test_no,
        gecmisi_kaydet=True,
        tekrarsiz=True,
    )
    veri["cevap_anahtari"] = cevap_anahtari
    veri["autoprint"] = False
    veri["pdf_modu"] = True
    css_dosya = os.path.join(current_app.static_folder, "css", "konu_calisma_yazdir.css")
    veri["css_href"] = pathlib.Path(css_dosya).as_uri() if os.path.exists(css_dosya) else None

    html_cikti = render_template("konu_calisma_yazdir.html", **veri)

    duz_satirlar = [
        f"Konu Tekrari ve Test Calisma Kagidi - {veri['secili_ad_soyad']} ({veri['tarih']})",
        f"Sinav: {veri['aktif_tur']} | Deneme: {veri['secili_deneme_adi'] or '-'}",
        "",
    ]
    for p in veri["paketler"]:
        duz_satirlar.append(f"=== {p['ders_adi']} - {p['konu_adi']} ===")
        for m in p["ozet_maddeleri"]:
            duz_satirlar.append(f"* {m}")
        if p.get("sema"):
            duz_satirlar.append(f"[Sema: {p['sema'].get('baslik', '')}]")
        duz_satirlar.append(f"Ornek: {p['ornek_soru']}")
        if p.get("ornek_adimlari"):
            for adim in p["ornek_adimlari"]:
                duz_satirlar.append(f"  {adim}")
        else:
            duz_satirlar.append(f"Cozum: {p['ornek_cozum']}")
        for puf in p.get("puf_noktalar") or []:
            duz_satirlar.append(f"Puf Nokta: {puf}")
        for hiz in p.get("hizli_cozum_taktikleri") or []:
            duz_satirlar.append(f"Hizli Cozum: {hiz}")
        if p.get("sinav_tuzagi"):
            duz_satirlar.append(f"Sinav Tuzagi: {p['sinav_tuzagi']}")
        for idx, s in enumerate(p["sorular"], 1):
            duz_satirlar.append(f"{idx}) {s['soru']}")
            for harf, metin in s["siklar"].items():
                duz_satirlar.append(f"   {harf}) {metin}")
            if cevap_anahtari:
                duz_satirlar.append(f"   [Cevap: {s['dogru']}] {s['aciklama']}")
        duz_satirlar.append("")

    pdf_bytes = html_den_pdf_bytes_uret(html_cikti, duz_satirlar=duz_satirlar)
    if cache_yolu and pdf_bytes and pdf_bytes[:4] == b"%PDF":
        try:
            with open(cache_yolu, "wb") as cf:
                cf.write(pdf_bytes)
        except OSError:
            pass

    dosya_adi = f"konu_tekrari_test_ogrenci_{ogrenci_id}.pdf"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{dosya_adi}"',
            "Cache-Control": "no-store",
        },
    )


@routes_bp.route("/konu-calisma/harmanla-pdf", methods=["GET", "POST"])
def konu_calisma_harmanla_pdf():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    kaynak = request.values
    raw_yayinevi_ids = request.values.getlist("yayinevi_pdf_id")
    if raw_yayinevi_ids:
        tum_yayinevi = {k["id"]: k for k in yayinevi_pdflerini_listele()}
        yollar = []
        for pid in raw_yayinevi_ids:
            kayit = tum_yayinevi.get(pid)
            if kayit:
                yollar.append(os.path.join(PROJE_KOKU, kayit["goreli_yol"]))
        if yollar:
            pdf_bytes = pdf_dosyalarini_harmanla_birlestir(yollar)
            return Response(
                pdf_bytes,
                mimetype="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="harman_yayinevi_ogrenci_{ogrenci_id}.pdf"',
                    "Cache-Control": "no-store",
                },
            )

    raw_testler = request.values.getlist("test_no")
    test_nolar = [int(t) for t in raw_testler if str(t).isdigit()] or [1, 4]
    raw_soru = kaynak.get("toplam_soru")
    toplam_soru = int(raw_soru) if raw_soru and str(raw_soru).isdigit() else 50
    tekrarsiz = kaynak.get("tekrarsiz", "1") != "0"
    cevap_anahtari = kaynak.get("cevap_anahtari", "1") != "0"
    raw_score = kaynak.get("score_id")
    score_id = int(raw_score) if raw_score and str(raw_score).isdigit() else None

    konu_kalemleri: list[dict] = []
    secili_konular = request.values.getlist("konu_secim")
    for item in secili_konular:
        if "|||" in item:
            parcalar = item.split("|||")
            if len(parcalar) >= 3:
                konu_kalemleri.append(
                    {
                        "sinav_turu": parcalar[0],
                        "ders_adi": parcalar[1],
                        "konu_adi": parcalar[2],
                        "dogru": float(parcalar[3]) if len(parcalar) > 3 else 0.0,
                        "yanlis": float(parcalar[4]) if len(parcalar) > 4 else 1.0,
                        "bos": float(parcalar[5]) if len(parcalar) > 5 else 0.0,
                    }
                )

    if not konu_kalemleri:
        ders = (kaynak.get("ders") or "").strip()
        konu = (kaynak.get("konu") or "").strip()
        sinav_turu = (kaynak.get("sinav_turu") or ogrenci_turunu_getir(ogrenci_id) or "LGS").strip().upper()
        if ders and konu:
            konu_kalemleri.append(
                {"ders_adi": ders, "konu_adi": konu, "sinav_turu": sinav_turu, "dogru": 0.0, "yanlis": 1.0, "bos": 0.0}
            )
        else:
            db_konular = konu_eksiklerini_getir(ogrenci_id, score_id=score_id)
            eksikler = [k for k in db_konular if k.get("eksik_durumu") != "IYI"] or db_konular
            for k in eksikler[:6]:
                konu_kalemleri.append(
                    {
                        "ders_adi": k["ders_adi"],
                        "konu_adi": k["konu_adi"],
                        "sinav_turu": k.get("oturum") or k.get("sinav_turu") or sinav_turu,
                        "dogru": k.get("dogru", 0) or 0,
                        "yanlis": k.get("yanlis", 1) or 0,
                        "bos": k.get("bos", 0) or 0,
                    }
                )

    paket = harmanlanmis_pdf_paketi_uret(
        konu_kalemleri=konu_kalemleri,
        test_nolar=test_nolar,
        toplam_soru=toplam_soru,
        ogrenci_id=ogrenci_id,
        tekrarsiz=tekrarsiz,
        gecmisi_kaydet=True,
    )
    pdf_bytes = konu_test_pdf_bytes_uret(
        paket,
        test_no=test_nolar[0],
        cevap_anahtari=cevap_anahtari,
    )
    etiket = "_".join(str(t) for t in sorted(set(test_nolar)))
    dosya_adi = f"harman_test_{etiket}_ogrenci_{ogrenci_id}.pdf"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{dosya_adi}"',
            "Cache-Control": "no-store",
        },
    )


@routes_bp.route("/yanlis-tekrar", methods=["GET"])
def yanlis_tekrar_sayfasi():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    raw_score = request.args.get("score_id")
    score_id = int(raw_score) if raw_score and str(raw_score).isdigit() else None
    bos_dahil = (request.args.get("bos_dahil") or "0") == "1"
    secili_ders = (request.args.get("ders") or "TUMU").strip()

    veri = ogrenci_yanlis_sorularini_topla(
        ogrenci_id=ogrenci_id,
        score_id=score_id,
        bos_dahil=bos_dahil,
        ders_filtre=secili_ders,
        tekrarsiz=True,
    )
    return render_template(
        "yanlis_tekrar.html",
        ogrenci_id=ogrenci_id,
        veri=veri,
        secili_score_id=score_id,
        secili_ders=secili_ders,
        bos_dahil=bos_dahil,
    )


@routes_bp.route("/yanlis-tekrar/pdf", methods=["GET"])
def yanlis_tekrar_pdf_indir():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()

    raw_score = request.args.get("score_id")
    score_id = int(raw_score) if raw_score and str(raw_score).isdigit() else None
    bos_dahil = (request.args.get("bos_dahil") or "0") == "1"
    secili_ders = (request.args.get("ders") or "TUMU").strip()
    tekrarsiz = (request.args.get("tekrarsiz") or "1") != "0"
    cevap_anahtari = (request.args.get("cevap_anahtari") or "1") != "0"
    raw_limit = request.args.get("limit")
    limit = int(raw_limit) if raw_limit and str(raw_limit).isdigit() else None

    veri = ogrenci_yanlis_sorularini_topla(
        ogrenci_id=ogrenci_id,
        score_id=score_id,
        bos_dahil=bos_dahil,
        ders_filtre=secili_ders,
        tekrarsiz=tekrarsiz,
        limit=limit,
    )
    sorular = veri["sorular"]
    ad_soyad = _ogrenci_ad_soyad_getir(ogrenci_id) or f"Öğrenci #{ogrenci_id}"
    sinav_turu = (ogrenci_turunu_getir(ogrenci_id) or "YKS").upper()
    baslik_ek = secili_ders if (secili_ders and secili_ders != "TUMU") else ""

    pdf_bytes = yanlis_sorular_pdf_bytes_uret(
        ogrenci_ad_soyad=ad_soyad,
        sinav_turu=sinav_turu,
        sorular=sorular,
        cevap_anahtari=cevap_anahtari,
        baslik_ek=baslik_ek,
    )
    if tekrarsiz and sorular:
        yanlis_tekrar_gecmisine_kaydet(ogrenci_id, sorular)

    dosya_adi = f"yanlis_tekrar_ogrenci_{ogrenci_id}.pdf"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{dosya_adi}"',
            "Cache-Control": "no-store",
        },
    )


@routes_bp.route("/api/yanlis-tekrar-sifirla", methods=["POST"])
def api_yanlis_tekrar_sifirla():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return jsonify({"ok": False, "hata": "Geçersiz öğrenci."}), 403
    silinen = yanlis_tekrar_gecmisini_temizle(ogrenci_id)
    return jsonify({"ok": True, "silinen": silinen})


@routes_bp.route("/api/yanlis-kitapcik-gonder", methods=["POST"])
def api_yanlis_kitapcik_gonder():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return jsonify({"ok": False, "hata": "Geçersiz öğrenci."}), 403

    veri = (request.get_json(silent=True) or {}) if request.is_json else request.form
    raw_soru = veri.get("hedef_soru")
    if raw_soru is None or str(raw_soru).strip() == "":
        hedef_soru = None
    else:
        try:
            hedef_soru = int(raw_soru)
        except (TypeError, ValueError):
            hedef_soru = 120
    baslik = (veri.get("baslik") or "").strip() or None
    ders_filtre = (veri.get("ders_filtre") or "").strip() or None
    sadece_havuz = str(veri.get("sadece_havuz") or "").strip().lower() in ("1", "true", "evet")

    if sadece_havuz:
        sonuc = yanlis_havuzu_tekrar_testi_olustur(
            ogrenci_id=ogrenci_id,
            rehber_id=rehber["user_id"],
            hedef_soru=hedef_soru,
            baslik=baslik,
            ders_filtre=ders_filtre,
        )
    else:
        sonuc = kitapcik_120_uret_ve_gonder(
            ogrenci_id=ogrenci_id,
            rehber_id=rehber["user_id"],
            hedef_soru=hedef_soru if hedef_soru is not None else 120,
            baslik=baslik,
            ders_filtre=ders_filtre,
        )
    if not sonuc.get("ok"):
        return jsonify(sonuc), 400
    etiket = "yanlış havuzu tekrar testi" if sadece_havuz else "hata ağırlıklı karışık kitapçık"
    return jsonify(
        {
            "ok": True,
            "kitapcik_id": sonuc["kitapcik_id"],
            "baslik": sonuc["baslik"],
            "toplam_soru": sonuc["toplam_soru"],
            "havuzdan_gelen": sonuc["havuzdan_gelen"],
            "ders_dagilimi": sonuc["ders_dagilimi"],
            "pdf_url": f"/kitapcik-pdf/{sonuc['kitapcik_id']}?ogrenci_id={ogrenci_id}",
            "mesaj": f"✅ {sonuc['toplam_soru']} soruluk {etiket} öğrenciye oluşturuldu ve gönderildi!",
        }
    )


@routes_bp.route("/api/yanlis-havuzu-tekrar-test-olustur", methods=["POST"])
def api_yanlis_havuzu_tekrar_test_olustur():
    rehber = getattr(g, "aktif_rehber", None)
    istek_json = request.is_json or ("application/json" in (request.headers.get("Accept") or ""))
    if not rehber:
        if istek_json:
            return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401
        return redirect(url_for("main_routes.rehber_giris_sayfasi"))

    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        if istek_json:
            return jsonify({"ok": False, "hata": "Geçersiz öğrenci."}), 403
        return _ogrenci_secim_yonlendirmesi()

    veri = (request.get_json(silent=True) or {}) if request.is_json else request.form
    raw_soru = veri.get("hedef_soru")
    if raw_soru is None or str(raw_soru).strip() == "":
        hedef_soru = None
    else:
        try:
            hedef_soru = int(raw_soru)
        except (TypeError, ValueError):
            hedef_soru = None
    baslik = (veri.get("baslik") or "").strip() or None
    ders_filtre = (veri.get("ders_filtre") or "").strip() or None
    raw_hg = veri.get("hemen_gonder")
    hemen_gonder = True if raw_hg is None else str(raw_hg).strip().lower() not in ("0", "false", "hayir")

    sonuc = yanlis_havuzu_tekrar_testi_olustur(
        ogrenci_id=ogrenci_id,
        rehber_id=rehber["user_id"],
        hedef_soru=hedef_soru,
        baslik=baslik,
        ders_filtre=ders_filtre,
        hemen_gonder=hemen_gonder,
    )
    if istek_json:
        if not sonuc.get("ok"):
            return jsonify(sonuc), 400
        mesaj_v = (
            f"✅ Yanlış havuzundan {sonuc['toplam_soru']} soruluk tekrar testi oluşturulup öğrenciye gönderildi!"
            if hemen_gonder
            else f"✅ Yanlış havuzundan {sonuc['toplam_soru']} soruluk tekrar testi / kitapçığı oluşturuldu! 'Öğrenciye Gönder' ile öğrenciye iletebilirsiniz."
        )
        return jsonify(
            {
                "ok": True,
                "kitapcik_id": sonuc["kitapcik_id"],
                "baslik": sonuc["baslik"],
                "toplam_soru": sonuc["toplam_soru"],
                "havuzdan_gelen": sonuc["havuzdan_gelen"],
                "ders_dagilimi": sonuc["ders_dagilimi"],
                "durum": sonuc.get("durum") or ("GONDERILDI" if hemen_gonder else "HAZIRLANDI"),
                "pdf_url": f"/kitapcik-pdf/{sonuc['kitapcik_id']}?ogrenci_id={ogrenci_id}",
                "send_url": f"/api/kitapcik-ogrenciye-gonder/{sonuc['kitapcik_id']}?ogrenci_id={ogrenci_id}",
                "mesaj": mesaj_v,
            }
        )

    if sonuc.get("ok"):
        if hemen_gonder:
            flash(
                f"✅ '{sonuc['baslik']}' ({sonuc['toplam_soru']} soru) yanlış havuzundan oluşturuldu ve öğrenci portalına gönderildi.",
                "success",
            )
        else:
            flash(
                f"✅ '{sonuc['baslik']}' ({sonuc['toplam_soru']} soru) oluşturuldu. Aşağıdaki 'Öğrenciye Gönder' butonuyla öğrenciye iletebilirsiniz.",
                "success",
            )
    else:
        flash(f"⚠️ Tekrar testi oluşturulamadı: {sonuc.get('hata') or 'Bilinmeyen hata'}", "error")
    hedef_donus = (veri.get("donus_url") or "").strip()
    if hedef_donus.startswith("/"):
        return redirect(hedef_donus)
    return redirect(url_for("ogrenci_profili_bp.ogrenci_profili_sayfasi", ogrenci_id=ogrenci_id))


@routes_bp.route("/api/kitapcik-ogrenciye-gonder/<int:kitapcik_id>", methods=["POST"])
def api_kitapcik_ogrenciye_gonder(kitapcik_id):
    rehber = getattr(g, "aktif_rehber", None)
    istek_json = request.is_json or ("application/json" in (request.headers.get("Accept") or ""))
    if not rehber:
        if istek_json:
            return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401
        return redirect(url_for("main_routes.rehber_giris_sayfasi"))

    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        if istek_json:
            return jsonify({"ok": False, "hata": "Geçersiz öğrenci."}), 403
        return _ogrenci_secim_yonlendirmesi()

    sonuc = kitapcik_ogrenciye_gonder(kitapcik_id=kitapcik_id, ogrenci_id=ogrenci_id)
    if istek_json:
        if not sonuc.get("ok"):
            return jsonify(sonuc), 400
        return jsonify(
            {
                **sonuc,
                "pdf_url": f"/kitapcik-pdf/{kitapcik_id}?ogrenci_id={ogrenci_id}",
                "mesaj": f"📤 '{sonuc['baslik']}' ({sonuc['toplam_soru']} soru) öğrenci portalına gönderildi!",
            }
        )

    if sonuc.get("ok"):
        flash(f"📤 '{sonuc['baslik']}' ({sonuc['toplam_soru']} soru) öğrenci portalına gönderildi!", "success")
    else:
        flash(f"⚠️ Gönderilemedi: {sonuc.get('hata') or 'Bilinmeyen hata'}", "error")
    veri = request.form or {}
    hedef_donus = (veri.get("donus_url") or "").strip()
    if hedef_donus.startswith("/"):
        return redirect(hedef_donus)
    return redirect(url_for("ogrenci_profili_bp.ogrenci_profili_sayfasi", ogrenci_id=ogrenci_id))


@routes_bp.route("/kitapcik-pdf/<int:kitapcik_id>")
def rehber_kitapcik_pdf_indir(kitapcik_id):
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return _ogrenci_secim_yonlendirmesi()
    kitapcik = kitapcik_detay_getir(kitapcik_id)
    if not kitapcik or int(kitapcik["ogrenci_id"]) != int(ogrenci_id):
        return "Kitapçık bulunamadı.", 404

    ad_soyad = _ogrenci_ad_soyad_getir(ogrenci_id) or f"Öğrenci #{ogrenci_id}"
    pdf_bytes = yanlis_sorular_pdf_bytes_uret(
        ogrenci_ad_soyad=ad_soyad,
        sinav_turu=kitapcik["sinav_turu"],
        sorular=kitapcik["sorular"],
        cevap_anahtari=True,
        baslik_ek=kitapcik["baslik"],
    )
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="kitapcik_{kitapcik_id}_ogrenci_{ogrenci_id}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@routes_bp.route("/api/yayinevi-pdf-yukle", methods=["POST"])
def api_yayinevi_pdf_yukle():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401
    sinav_turu = (request.form.get("sinav_turu") or "LGS").strip().upper()
    yayinevi_adi = (request.form.get("yayinevi_adi") or "Yüklenen Kaynak").strip()
    ders_adi = (request.form.get("ders_adi") or "Genel").strip()
    konu_adi = (request.form.get("konu_adi") or "Deneme / Karma").strip()
    dosya = request.files.get("pdf_dosyasi")
    if not dosya or not dosya.filename:
        return jsonify({"ok": False, "hata": "Lütfen bir PDF dosyası seçin."}), 400
    try:
        kayit = yayinevi_pdf_kaydet(
            sinav_turu=sinav_turu,
            yayinevi_adi=yayinevi_adi,
            ders_adi=ders_adi,
            konu_adi=konu_adi,
            dosya_bytes=dosya.read(),
            dosya_adi=dosya.filename,
        )
        return jsonify({
            "ok": True,
            "pdf": kayit,
            "mesaj": f"✅ '{kayit['yayinevi']} — {kayit['ders_adi']} ({kayit['konu_adi']})' yasal PDF arşivine kaydedildi.",
        })
    except Exception as e:
        return jsonify({"ok": False, "hata": str(e)}), 400


@routes_bp.route("/yayinevi-pdf/indir/<pdf_id>")
def yayinevi_pdf_indir(pdf_id):
    for k in yayinevi_pdflerini_listele():
        if k.get("id") == pdf_id:
            tam_yol = os.path.join(PROJE_KOKU, k["goreli_yol"])
            if os.path.exists(tam_yol):
                with open(tam_yol, "rb") as f:
                    return Response(
                        f.read(),
                        mimetype="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{k["dosya_adi"]}"'},
                    )
    return "PDF bulunamadı.", 404


@routes_bp.route("/api/ogrenci-soru-gecmisi/sifirla", methods=["POST"])
def api_ogrenci_soru_gecmisi_sifirla():
    ogrenci_id = _cozulmus_ogrenci_id()
    if not ogrenci_id:
        return jsonify({"ok": False, "hata": "Öğrenci seçili değil."}), 400
    silinen = ogrenci_soru_gecmisini_temizle(ogrenci_id)
    return jsonify({"ok": True, "silinen": silinen, "mesaj": f"✅ Öğrencinin {silinen} soruluk tekrar geçmişi sıfırlandı."})


@routes_bp.route("/api/internet-soru-havuzu/ozet", methods=["GET"])
def api_internet_soru_havuzu_ozet():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber and not session.get("aktif_ogrenci_giris_id"):
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401
    return jsonify({"ok": True, **internet_havuzu_ozeti()})


@routes_bp.route("/api/internet-soru-havuzu/senkronize", methods=["POST"])
def api_internet_soru_havuzu_senkronize():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return jsonify({"ok": False, "hata": "Yetkisiz erişim."}), 401
    veri = request.get_json(silent=True) or {}
    urller = veri.get("urller") if isinstance(veri.get("urller"), list) else None
    sonuc = internetten_soru_topla(urller=urller)
    sinav_sonuc = meb_sinavlari_cek_ve_havuzu_guncelle(web_tara=True, zorla=True)
    return jsonify({"ok": True, **sonuc, "sinav_havuzu": sinav_sonuc, "meb_havuz_ozet": meb_havuz_ozeti()})


@routes_bp.route("/deneme-arsivi/pdf/<sinav_turu>/<int:deneme_no>")
def deneme_arsivi_pdf_indir(sinav_turu, deneme_no):
    tur = (sinav_turu or "LGS").strip().upper()
    if tur == "ARA":
        tur = "SDS"
    if tur not in ("LGS", "TYT", "AYT", "SDS") or not (1 <= deneme_no <= 20):
        return "Geçersiz deneme parametresi.", 400
    yol = deneme_pdf_yolu(tur, deneme_no)
    if os.path.exists(yol):
        with open(yol, "rb") as f:
            pdf_bytes = f.read()
    elif tur == "SDS" and 1 <= deneme_no <= 10:
        pdf_bytes = deneme_pdf_hazirla_veya_oku(tur, deneme_no)
    else:
        return "Deneme PDF dosyası henüz oluşturulmamış.", 404
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{tur.lower()}_ozgun_deneme_{deneme_no}.pdf"',
            "Cache-Control": "no-store",
        },
    )

