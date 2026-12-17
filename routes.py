from database import get_db_connection
import traceback
from flask import Flask, render_template, request, redirect, url_for,Blueprint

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
                  _denemeleri_getir,
    _ders_agirligi_bul,
    _ders_dy_formdan_topla,
    _float_veya_none,
    _son_zayif_dersler_getir,
                  exam_score_kaydet,
    test_sonucu_kaydet,
    ders_netlerini_ve_ozeti_hesapla,
                  yks_yerlestirme_puani_hesapla)
from gelecek_katalogu import GELECEK_TRENDLERI
from ogrenci_coz import ogrencileri_getir, ogrenci_turunu_getir
from nitelikli_liseler import son_lgs_denemesi_getir,nitelikli_lise_projeksiyon_hesapla
from ders_programi import program_getir


routes_bp = Blueprint("main_routes",__name__)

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
    return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))

@routes_bp.route("/ogrenci_kayit", methods=["GET", "POST"])
def ogrenci_kayit_sayfasi():
    mesaj = None
    connection = None
    cursor = None

    if request.method == "POST":
        mod = (request.form.get("islem_modu") or "kayit").strip().lower()
        tc_kimlik = (request.form.get("tc_kimlik") or "").strip()
        ad = request.form.get("ad", "").strip()
        soyad = request.form.get("soyad", "").strip()
        ogrenci_turu = (request.form.get("ogrenci_turu") or "").strip().upper()

        if not (tc_kimlik.isdigit() and len(tc_kimlik) == 11):
            mesaj = "Lütfen 11 haneli geçerli bir TC Kimlik No girin."
        elif mod != "giris" and ogrenci_turu not in ("LGS", "YKS", "ARA"):
            mesaj = "Lütfen öğrenci türünü seçin: LGS (8. Sınıf), YKS (Lise) veya Ara Sınıf (Hedef Geliştirme)."
        else:
            try:
                connection = get_db_connection()
                cursor = connection.cursor()

                cursor.execute(
                    """
                    SELECT ogrenci_id, ad, soyad
                    FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                    WHERE tc_kimlik = :1
                    """,
                    (tc_kimlik,),
                )
                mevcut = cursor.fetchone()

                if mod == "giris":
                    if mevcut:
                        ogr_id, ogr_ad, ogr_soyad = mevcut[0], mevcut[1] or "", mevcut[2] or ""
                        ad_soyad = f"{ogr_ad} {ogr_soyad}".strip()
                        return redirect(url_for("main_routes.exam_scores_sayfasi", ogrenci_id=ogr_id, ad_soyad=ad_soyad))
                    mesaj = "Bu TC Kimlik No ile kayıtlı öğrenci bulunamadı. Yeni kayıt oluşturabilirsiniz."
                else:
                    if not ad or not soyad:
                        mesaj = "Yeni öğrenci kaydı için Ad ve Soyad zorunludur."
                    elif mevcut:
                        ogr_id, ogr_ad, ogr_soyad = mevcut[0], mevcut[1] or "", mevcut[2] or ""
                        ad_soyad = f"{ogr_ad} {ogr_soyad}".strip()
                        return redirect(url_for("main_routes.exam_scores_sayfasi", ogrenci_id=ogr_id, ad_soyad=ad_soyad))
                    else:
                        new_id_var = cursor.var(int)
                        cursor.execute(
                            """
                            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                                (ad, soyad, tc_kimlik, ogrenci_turu, created_at)
                            VALUES (:1, :2, :3, :4, SYSTIMESTAMP) RETURNING ogrenci_id
                            INTO :5
                            """,
                            (ad, soyad, tc_kimlik, ogrenci_turu, new_id_var),
                        )
                        raw_id = new_id_var.getvalue()
                        ogr_id = int(raw_id[0] if isinstance(raw_id, list) else raw_id)
                        connection.commit()
                        ad_soyad = f"{ad} {soyad}".strip()
                        return redirect(url_for("main_routes.exam_scores_sayfasi", ogrenci_id=ogr_id, ad_soyad=ad_soyad))
            except Exception as e:
                if connection:
                    connection.rollback()
                mesaj = f"İşlem sırasında hata oluştu: {e}"
            finally:
                if cursor:
                    cursor.close()
                if connection:
                    connection.close()

    return render_template("ogrenci_kayit.html", mesaj=mesaj)

@routes_bp.route("/ana-sayfa")
def index():
    return render_template("index.html")


@routes_bp.route("/test", methods=["GET", "POST"])
def ilgi_testi():
    if request.method == "POST":
        q1_score = int(request.form.get("q1"))
        q2_score = int(request.form.get("q2"))
        toplam_puan = q1_score + q2_score
        print(
            f"Alınan Test Puanları -> Soru 1: {q1_score}, Soru 2: {q2_score}, Toplam: {toplam_puan}"
        )
        return redirect(url_for("main_routes.sonuclar", puan=toplam_puan))

    return render_template("test.html")


@routes_bp.route("/sonuclar")
def sonuclar():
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

    aktif_ogrenci_id = 1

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
    )


@routes_bp.route("/gelecek-meslekleri")
def gelecek_meslekleri():
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    varsayilan_alan = "Teknik,ühendislik ve Yapay Zeka"
    meslekler_listesi = (
        GELECEK_TRENDLERI.get(alan) or GELECEK_TRENDLERI[varsayilan_alan]
    )
    return render_template(
        "gelecek_meslekleri.html", alan=alan, meslekler=meslekler_listesi
    )


@routes_bp.route("/karsilastirma")
def karsilastirma():
    aktif_kriter = request.args.get("kriter", "tumu")
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    varsayilan_alan = "Teknik,Mühendislik ve Yapay Zeka"
    secilen_veri = (
        KARSILASTIRMA_SEMASI.get(alan) or KARSILASTIRMA_SEMASI[varsayilan_alan]
    )
    return render_template(
        "karsilastirma.html", veri=secilen_veri, alan=alan, aktif_kriter=aktif_kriter
    )


@routes_bp.route("/rol-simulasyonu")
def rol_simulasyonu():
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    varsayilan_alan = "Teknik,Mühendislik ve Yapay Zeka"
    secilen_meslek_adi = request.args.get("meslek")

    secilen_veri = (
        SIMULASYON_VERILERI.get(alan) or SIMULASYON_VERILERI[varsayilan_alan]
    )
    meslekler = secilen_veri.get("meslekler", [])
    secilen_meslek = next(
        (m for m in meslekler if m["ad"] == secilen_meslek_adi),
        meslekler[0] if meslekler else {},
    )

    aktif_ogrenci_id = int(request.args.get("ogrenci_id") or 1)
    dept_id = secilen_veri.get("brans_adi", alan) if isinstance (secilen_veri,dict) else []
    time_slot = request.args.get("time_slot") or "Genel Oturum"
    task_description = (
        secilen_meslek.get("egitim_zorlukları") or f"{dept_id} simulasyonu"
    )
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
    )


@routes_bp.route("/yol-haritasi")
def yol_haritasi():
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
        "yol-haritasi.html", meslek_adi=meslek_adi, alan=alan, harita=harita
    )


@routes_bp.route("/ders_programi")
def ders_programi():
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    meslek = request.args.get("meslek", "Hedef Meslek")
    seviye_param = request.args.get("seviye")
    ogrenci_id = request.args.get("ogrenci_id")

    puan = _son_test_puani_getir(ogrenci_id) if not seviye_param else None
    zayif_dersler = _son_zayif_dersler_getir(ogrenci_id) if ogrenci_id else None
    aktif_seviye, program_adi, gunler = program_getir(
        alan=alan, seviye_param=seviye_param, puan=puan
    )

    return render_template(
        "ders_programi.html",
        program_adi=program_adi,
        gunler=gunler,
        alan=alan,
        meslek=meslek,
        zayif_dersler=zayif_dersler,
    )


@routes_bp.route("/skill-gaps")
def skill_gaps_sayfasi():
    raw_id = request.args.get("ogrenci_id")
    try:
        ogrenci_id = int(raw_id) if raw_id and str(raw_id).strip() else 1
    except ValueError:
        ogrenci_id = 1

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


@routes_bp.route("/bitti")
def bitti():
    alan = request.args.get("alan", "Teknik, Mühendislik ve Yapay Zekâ")
    return render_template("bitti.html", alan=alan)

def exam_scores_sayfasi():
    ogrenciler = ogrencileri_getir()
    varsayilan_ogr_id = ogrenciler[0]["ogrenci_id"] if ogrenciler else 1

    raw_query_id = (request.args.get("ogrenci_id") or "").strip()
    ogrenci_id = (
        int(raw_query_id)
        if raw_query_id.isdigit() and int(raw_query_id) > 0
        else varsayilan_ogr_id
    )
    secili_ad_soyad = (request.args.get("ad_soyad") or "").strip()
    if not secili_ad_soyad and ogrenci_id:
        for ogr in ogrenciler or []:
            if isinstance(ogr, dict) and int(ogr.get("ogrenci_id", 0)) == int(ogrenci_id):
                ad = (ogr.get("ad") or "").strip()
                soyad = (ogr.get("soyad") or "").strip()
                secili_ad_soyad = (ogr.get("ad_soyad") or f"{ad} {soyad}").strip()
                break
    if not secili_ad_soyad and ogrenci_id:
        try:
            _conn = get_db_connection()
            _cur = _conn.cursor()
            _cur.execute(
                """
                SELECT ad, soyad
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE ogrenci_id = :1
                """,
                (int(ogrenci_id),),
            )
            _row = _cur.fetchone()
            if _row:
                secili_ad_soyad = f"{_row[0] or ''} {_row[1] or ''}".strip()
            _cur.close()
            _conn.close()
        except Exception:
            pass
    mesaj = None

    if request.method == "POST":
        ad_soyad_girdisi = (request.form.get("ogrenci_ad_soyad") or "").strip()
        secili_ad_soyad = ad_soyad_girdisi

        # Formda ad soyad girildiyse onu gönder; yoksa ogrenci_id alanına bak
        ogrenci_parametresi = (
                ad_soyad_girdisi
                or (request.form.get("ogrenci_id") or "").strip()
                or str(ogrenci_id)
        )

        sinav_turu = request.form.get("sinav_turu", "YKS")
        deneme_adi = request.form.get("deneme_adi", "").strip()
        exam_year = request.form.get("exam_year") or 2026
        zayif_dersler = request.form.get("zayif_dersler", "").strip() or None

        ders_kayitlari = _ders_dy_formdan_topla(request.form, sinav_turu)
        tyt_net = _float_veya_none(request.form.get("tyt_net"))
        ayt_net = _float_veya_none(request.form.get("ayt_net"))
        obp_puani = _float_veya_none(request.form.get("obp_puani"))
        lgs_net = _float_veya_none(request.form.get("lgs_net"))
        yuzdelik_dilim = _float_veya_none(request.form.get("yuzdelik_dilim"))

        if deneme_adi:
            try:
                cozulmus_id = exam_score_kaydet(
                    ogrenci_id=ogrenci_parametresi,
                    sinav_turu=sinav_turu,
                    deneme_adi=deneme_adi,
                    tyt_net=tyt_net,
                    ayt_net=ayt_net,
                    obp_puani=obp_puani,
                    lgs_net=lgs_net,
                    yuzdelik_dilim=yuzdelik_dilim,
                    zayif_dersler=zayif_dersler,
                    exam_year=int(exam_year),
                    ders_kayitlari=ders_kayitlari,
                )
                ogrenci_id = cozulmus_id
                ogrenciler = ogrencileri_getir()
                mesaj = f"✅ {sinav_turu} deneme sonucu başarıyla kaydedildi!"
            except Exception as e:
                print(f"❌ Deneme kayıt hatası: {e}")
                traceback.print_exc()
                mesaj = f"Kayıt sırasında hata oluştu: {e}"

    denemeler = _denemeleri_getir(ogrenci_id)

    son_lgs = son_lgs_denemesi_getir(ogrenci_id)
    if not son_lgs and isinstance(denemeler, list):
        for d in denemeler:
            if isinstance(d, dict) and str(d.get("sinav_turu", "")).upper() == "LGS":
                son_lgs = dict(d)
                break
            if isinstance(d, (list, tuple)) and len(d) >= 7 and str(d[0]).upper() == "LGS":
                # (sinav_turu, deneme_adi, tyt_net, ayt_net, calc_score, lgs_net, yuzdelik_dilim, zayif_dersler, total_net)
                son_lgs = {
                    "sinav_turu": d[0],
                    "deneme_adi": d[1],
                    "tyt_net": d[2],
                    "ayt_net": d[3],
                    "calculated_placement_score": _float_veya_none(d[4]),
                    "lgs_puan": _float_veya_none(d[4]),
                    "lgs_net": _float_veya_none(d[5]),
                    "yuzdelik_dilim": _float_veya_none(d[6]),
                    "zayif_dersler": d[7] if len(d) > 7 else None,
                    "total_net": _float_veya_none(d[8]) if len(d) > 8 else _float_veya_none(d[5]),
                }
                break
    elif isinstance(son_lgs, dict):
        son_lgs = dict(son_lgs)

    if isinstance(son_lgs, dict) and son_lgs.get("lgs_puan") is None:
        puan_adayi = _float_veya_none(son_lgs.get("calculated_placement_score"))
        if puan_adayi is None and _float_veya_none(son_lgs.get("lgs_net")) is not None:
            oran = max(0.0, min(1.0, float(son_lgs["lgs_net"]) / 90.0))
            kalibre_oran = oran ** 0.75
            puan_adayi = round(100.0 + (kalibre_oran * 400.0), 2)
        if puan_adayi is not None:
            son_lgs["lgs_puan"] = puan_adayi

    lgs_projeksiyon = nitelikli_lise_projeksiyon_hesapla(son_lgs) if son_lgs else None

    son_lgs_puan = None
    if isinstance(son_lgs, dict):
        son_lgs_puan = _float_veya_none(
            son_lgs.get("lgs_puan")
            or son_lgs.get("lgs_puani")
            or son_lgs.get("calculated_placement_score")
        )
    elif isinstance(son_lgs, (list, tuple)) and len(son_lgs) > 4:
        son_lgs_puan = _float_veya_none(son_lgs[4])

    if son_lgs_puan is None and isinstance(denemeler, list):
        for item in denemeler:
            if isinstance(item, (list, tuple)) and len(item) > 4 and str(item[0]).upper() == "LGS":
                p = _float_veya_none(item[4])
                if p is not None:
                    son_lgs_puan = p
                    break
            elif isinstance(item, dict) and str(item.get("sinav_turu", "")).upper() == "LGS":
                p = _float_veya_none(
                    item.get("lgs_puan")
                    or item.get("lgs_puani")
                    or item.get("calculated_placement_score")
                )
                if p is not None:
                    son_lgs_puan = p
                    break

    if son_lgs_puan is not None:
        if not isinstance(lgs_projeksiyon, dict):
            lgs_projeksiyon = {}
        lgs_projeksiyon["lgs_puan"] = son_lgs_puan
    print("DEBUG render secili_ad_soyad:", repr(secili_ad_soyad), "args:", dict(request.args))

    return render_template(
        "exam_score.html",
        ogrenci_id=ogrenci_id,
        ogrenciler=ogrenciler,
        secili_ad_soyad=secili_ad_soyad,
        denemeler=denemeler,
        mesaj=mesaj,
        son_deneme=son_lgs,
        projeksiyon=lgs_projeksiyon,
    )
@routes_bp.route("/exam_score", methods=["GET", "POST"])
def exam_scores_sayfasi():
    ogrenci_id = int(
        request.args.get("ogrenci_id") or request.form.get("ogrenci_id") or 1
    )
    mesaj = None

    if request.method == "POST":
        sinav_turu = request.form.get("sinav_turu", "YKS")
        deneme_adi = request.form.get("deneme_adi", "").strip()
        exam_year = request.form.get("exam_year") or 2026
        zayif_dersler = request.form.get("zayif_dersler", "").strip() or None

        kayitli_tur = (ogrenci_turunu_getir(ogrenci_id) or "").upper()
        sinav_tur_u = (sinav_turu or "YKS").strip().upper()
        if kayitli_tur == "LGS" and sinav_tur_u in ("YKS", "TYT", "AYT"):
            mesaj = "LGS kayıtlı öğrenciler yalnızca LGS denemesi girebilir."
            deneme_adi = ""
        elif kayitli_tur in ("YKS", "ARA") and sinav_tur_u == "LGS":
            mesaj = "YKS ve Ara Sınıf kayıtlı öğrenciler LGS denemesi giremez."
            deneme_adi = ""

        ders_kayitlari = _ders_dy_formdan_topla(request.form, sinav_turu)
        tyt_net = _float_veya_none(request.form.get("tyt_net"))
        ayt_net = _float_veya_none(request.form.get("ayt_net"))
        obp_puani = _float_veya_none(request.form.get("obp_puani"))
        lgs_net = _float_veya_none(request.form.get("lgs_net"))
        lgs_puani = _float_veya_none(request.form.get("lgs_puani"))
        ayt_alan = (request.form.get("ayt_alan") or "SAY").strip().upper()
        yuzdelik_dilim = _float_veya_none(request.form.get("yuzdelik_dilim"))

        if sinav_turu.upper() == "LGS" and lgs_net is not None and yuzdelik_dilim is None:
            _, yuzdelik_dilim = _lgs_net_ten_puan_ve_dilim(lgs_net)

        if deneme_adi:
            try:
                exam_score_kaydet(
                    ogrenci_id=ogrenci_id,
                    sinav_turu=sinav_turu,
                    deneme_adi=deneme_adi,
                    tyt_net=tyt_net,
                    ayt_net=ayt_net,
                    obp_puani=obp_puani,
                    lgs_net=lgs_net,
                    yuzdelik_dilim=yuzdelik_dilim,
                    zayif_dersler=zayif_dersler,
                    exam_year=int(exam_year),
                    calculated_placement_score=lgs_puani if sinav_turu.upper() == "LGS" else None,
                    ders_kayitlari=ders_kayitlari,
                    ayt_alan=ayt_alan,
                )
                mesaj = f"✅ {sinav_turu} deneme sonucu başarıyla kaydedildi!"

            except Exception as e:
                print(f"❌ Deneme kayıt hatası: {e}")
                traceback.print_exc()
                mesaj = f"Kayıt sırasında hata oluştu: {e}"

    denemeler = _denemeleri_getir(ogrenci_id)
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
    secili_tc_kimlik = (request.args.get("tc_kimlik") or "").strip()


    try:
        _conn = get_db_connection()
        _cur = _conn.cursor()
        _cur.execute(
                """
                SELECT ad, soyad
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE ogrenci_id = :1
                """,
                (int(ogrenci_id),),
        )
        _row = _cur.fetchone()
        if _row:
            if not secili_ad_soyad:
                secili_ad_soyad = f"{_row[0] or ''} {_row[1] or ''}".strip()
            if not secili_tc_kimlik and len(_row) > 2:
                secili_tc_kimlik = (_row[2] or "").strip()
            _cur.close()
            _conn.close()
    except Exception:
        pass

    print("DEBUG GET exam_score:", dict(request.args), "secili_ad_soyad:", repr(secili_ad_soyad))
    ogrenci_turu = ogrenci_turunu_getir(ogrenci_id)
    return render_template(
        "exam_score.html",
        ogrenci_id=ogrenci_id,
        secili_ad_soyad = secili_ad_soyad,
        denemeler=denemeler,
        mesaj=mesaj,
        son_deneme=son_lgs,
        projeksiyon=lgs_projeksiyon,
        ogrenci_turu=ogrenci_turu,
    )

