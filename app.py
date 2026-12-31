
import os
from flask import Flask, render_template, request, redirect, url_for, session, g, flash, send_from_directory
from routes import routes_bp
from database import get_db_connection

from nitelikli_liseler import (
    init_nitelikli_liseler,
    nitelikli_lise_bp,
    son_lgs_denemesi_getir,
    nitelikli_lise_projeksiyon_hesapla,
)
from obp_liseler import init_obp_liseler, obp_lise_bp
from ogrenci_profili import ogrenci_profili_bp
from tercih_sistemi import tercih_bp
from ogrenci_portali import (
    ogrenci_portali_bp,
    ogrenci_portali_semasi_hazirla,
)
from ogretmen_sistemi import (
    ogretmen_bp,
    ogretmen_bilgisi_getir,
    ogretmen_ogrenci_yetkili_mi,
    ogretmen_semasi_hazirla,
)
from veli_sistemi import (
    veli_bp,
    veli_bilgisi_getir,
    veli_semasi_hazirla,
)

from fonk import _float_veya_none
from ogrenci_coz import ogrenci_ozet_bilgisi_getir
from rehber_yonetimi import (
    rehber_semasi_ve_varsayilanlar_hazirla,
    rehber_bilgisi_getir,
    rehber_ogrenci_yetkili_mi,
)
from deneme_optik import deneme_semasi_ve_ornekler_hazirla
from konu_icerik import konu_pdf_arsivi_hazirla
from excel_aktar import excel_otomatik_senkron_bagla
from internet_soru_havuzu import meb_otomatik_guncelleme_baslat
from meb_sinav_havuzu import meb_sinav_havuzu_semasi_hazirla
from ogrenci_soru_takip import ogrenci_soru_takip_semasi_hazirla

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "career-planning-assistant-secret-2026")
app.register_blueprint(routes_bp)

rehber_semasi_ve_varsayilanlar_hazirla()
deneme_semasi_ve_ornekler_hazirla()
konu_pdf_arsivi_hazirla()
ogrenci_portali_semasi_hazirla()
ogretmen_semasi_hazirla()
veli_semasi_hazirla()
meb_sinav_havuzu_semasi_hazirla()
ogrenci_soru_takip_semasi_hazirla()
excel_otomatik_senkron_bagla(baslangicta_yaz=True)
meb_otomatik_guncelleme_baslat()

_REHBER_GIRISSIZ_YOLLAR = {
    "/",
    "/rehber-giris",
    "/rehber-cikis",
    "/ogretmen-giris",
    "/ogretmen-cikis",
    "/ogrenci-giris",
    "/ogrenci-cikis",
    "/veli-giris",
    "/veli-cikis",
    "/manifest.json",
    "/sw.js",
}

_OGRETMEN_IZINLI_ROTA_ONEKLERI = (
    "/ogretmen-panel",
    "/ogretmen-odev-gonder",
    "/ogretmen-mesaj-gonder",
    "/ogretmen-mesaj-gorsel",
)

_VELI_IZINLI_ROTA_ONEKLERI = (
    "/veli-panel",
)

_OGRENCI_IZINLI_ROTA_ONEKLERI = (
    "/ogrenci-panel",
    "/ogrenci-deneme-coz",
    "/ogrenci-meb-deneme-coz",
    "/ogrenci-sistem-deneme-coz",
    "/ogrenci-konu-coz",
    "/ogrenci-kitapcik-coz",
    "/ogrenci-kitapcik-pdf",
    "/ogrenci-odev-tamamla",
    "/ogrenci-ogretmen-mesaj-gonder",
    "/ogrenci-karne-yukle",
    "/api/karne-oku",
    "/api/mukerrer-deneme-temizle",
    "/api/meb-sinav-havuzu",
    "/ogretmen-mesaj-gorsel",
    "/api/ogrenci-mental-sorular",
    "/api/ogrenci-fetih-sorular",
    "/api/ogrenci-soru-cevap-kilitle",
    "/deneme-arsivi/pdf",
    "/konu-calisma/pdf",
    "/tercih-listesi",
    "/lgs-tercih",
    "/obp-liseler",
    "/lise-secimi",
    "/ders_programi",
    "/ogrenci-profili",
    "/ogrenci_profili",
)

_PWA_HEAD_ETIKETLERI = (
    '<link rel="stylesheet" href="/static/css/extracted.css?v=20261231_4" />'
    '<link rel="manifest" href="/manifest.json?v=20261231_3" />'
    '<meta name="theme-color" content="#4338ca" />'
    '<meta name="mobile-web-app-capable" content="yes" />'
    '<meta name="apple-mobile-web-app-capable" content="yes" />'
    '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />'
    '<meta name="apple-mobile-web-app-title" content="Kariyer Sınav" />'
    '<link rel="apple-touch-icon" href="/static/img/icon-192.png" />'
)

_PWA_SW_SCRIPT = (
    "<script>if('serviceWorker'in navigator){"
    "window.addEventListener('load',()=>navigator.serviceWorker.register('/sw.js?v=20261231_3').catch(()=>{}));"
    "}</script>"
)


@app.route("/manifest.json")
def pwa_manifest():
    resp = send_from_directory(
        os.path.join(app.root_path, "static"),
        "manifest.json",
        mimetype="application/manifest+json",
        max_age=0,
    )
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


@app.route("/sw.js")
def pwa_service_worker():
    resp = send_from_directory(
        os.path.join(app.root_path, "static"),
        "sw.js",
        mimetype="application/javascript",
        max_age=0,
    )
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


@app.after_request
def _pwa_etiketlerini_ekle(response):
    if (
        response.status_code == 200
        and response.mimetype == "text/html"
        and not response.direct_passthrough
    ):
        html = response.get_data(as_text=True)
        if 'rel="manifest"' not in html and "</head>" in html:
            html = html.replace("</head>", f"{_PWA_HEAD_ETIKETLERI}</head>", 1)
        if "serviceWorker.register" not in html and "</body>" in html:
            html = html.replace("</body>", f"{_PWA_SW_SCRIPT}</body>", 1)
        response.set_data(html)
    return response


@app.before_request
def _aktif_ogrenci_session_guncelle():
    yol = request.path or "/"
    if yol.startswith("/static/") or yol in _REHBER_GIRISSIZ_YOLLAR:
        return None

    aktif_rehber_id = session.get("aktif_rehber_id")
    rehber = rehber_bilgisi_getir(aktif_rehber_id) if aktif_rehber_id else None
    if rehber:
        g.aktif_rehber = rehber
        g.aktif_ogretmen = None
        g.aktif_veli = None
        g.aktif_ogrenci_hesap = None

        secili_oturum_ogr = session.get("aktif_ogrenci_id")
        if secili_oturum_ogr and not rehber_ogrenci_yetkili_mi(rehber["user_id"], secili_oturum_ogr):
            session.pop("aktif_ogrenci_id", None)

        raw_id = request.args.get("ogrenci_id") or request.form.get("ogrenci_id")
        if raw_id and str(raw_id).strip().isdigit() and int(raw_id) > 0:
            ogr_id = int(raw_id)
            if rehber_ogrenci_yetkili_mi(rehber["user_id"], ogr_id):
                session["aktif_ogrenci_id"] = ogr_id
            else:
                flash(
                    "Bu öğrenci sizin sorumluluk alanınızda değil veya başka bir rehbere atanmıştır.",
                    "error",
                )
                return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))
        return None

    aktif_ogretmen_id = session.get("aktif_ogretmen_id")
    ogretmen = ogretmen_bilgisi_getir(aktif_ogretmen_id) if aktif_ogretmen_id else None
    if ogretmen:
        g.aktif_rehber = None
        g.aktif_ogretmen = ogretmen
        g.aktif_veli = None
        g.aktif_ogrenci_hesap = None
        raw_id = request.args.get("ogrenci_id") or request.form.get("ogrenci_id")
        if raw_id and str(raw_id).strip().isdigit() and int(raw_id) > 0:
            if not ogretmen_ogrenci_yetkili_mi(ogretmen, int(raw_id)):
                flash("Bu öğrenci sizin ilgilendiğiniz kademe kapsamında değil.", "error")
                return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi"))
        if yol == "/" or not any(yol == o or yol.startswith(o + "/") for o in _OGRETMEN_IZINLI_ROTA_ONEKLERI):
            return redirect(url_for("ogretmen_bp.ogretmen_panel_sayfasi"))
        return None

    # Veli kendi hesabıyla giriş yaptıysa yalnızca eşleştiği kendi öğrencisinin gelişim & ödev verilerini görüntüler
    aktif_veli_id = session.get("aktif_veli_id")
    veli = veli_bilgisi_getir(aktif_veli_id) if aktif_veli_id else None
    if veli:
        g.aktif_rehber = None
        g.aktif_ogretmen = None
        g.aktif_veli = veli
        g.aktif_ogrenci_hesap = None
        raw_id = request.args.get("ogrenci_id") or request.form.get("ogrenci_id")
        if raw_id and str(raw_id).strip().isdigit() and int(raw_id) != int(veli["ogrenci_id"]):
            flash("Yalnızca kendi öğrencinizin verilerini görüntüleyebilirsiniz.", "error")
            return redirect(url_for("veli_bp.veli_panel_sayfasi"))
        if yol == "/" or not any(yol == o or yol.startswith(o + "/") for o in _VELI_IZINLI_ROTA_ONEKLERI):
            return redirect(url_for("veli_bp.veli_panel_sayfasi"))
        return None

    # Öğrenci kendi hesabıyla giriş yaptıysa yalnızca kendi paneli ve izinli öğrenci rotalarına erişir
    ogr_giris_id = session.get("aktif_ogrenci_giris_id")
    ogr_hesap = ogrenci_ozet_bilgisi_getir(ogr_giris_id) if ogr_giris_id else None
    if ogr_hesap:
        g.aktif_rehber = None
        g.aktif_ogretmen = None
        g.aktif_veli = None
        g.aktif_ogrenci_hesap = ogr_hesap
        raw_id = request.args.get("ogrenci_id") or request.form.get("ogrenci_id")
        if raw_id and str(raw_id).strip().isdigit() and int(raw_id) != int(ogr_hesap["ogrenci_id"]):
            flash("Yalnızca kendi öğrenci hesabınızın verilerini görüntüleyebilirsiniz.", "error")
            return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))
        if yol == "/" or not any(yol == o or yol.startswith(o + "/") for o in _OGRENCI_IZINLI_ROTA_ONEKLERI):
            return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))
        return None

    session.pop("aktif_rehber_id", None)
    session.pop("aktif_ogretmen_id", None)
    session.pop("aktif_ogretmen_ogrenci_id", None)
    session.pop("aktif_veli_id", None)
    session.pop("aktif_ogrenci_id", None)
    session.pop("aktif_ogrenci_giris_id", None)
    if yol != "/":
        flash("Devam etmek için lütfen hesabınızla giriş yapın.", "warning")
    return redirect(url_for("main_routes.giris"))


@app.context_processor
def _aktif_ogrenci_context():
    rehber = getattr(g, "aktif_rehber", None)
    if not rehber and session.get("aktif_rehber_id"):
        rehber = rehber_bilgisi_getir(session.get("aktif_rehber_id"))

    ogr_hesap = getattr(g, "aktif_ogrenci_hesap", None)
    aktif_ogrenci = ogr_hesap
    if rehber and not aktif_ogrenci:
        raw_id = (
            request.args.get("ogrenci_id")
            or request.form.get("ogrenci_id")
            or session.get("aktif_ogrenci_id")
        )
        if raw_id and str(raw_id).strip().isdigit() and int(raw_id) > 0:
            ogr_id = int(raw_id)
            if rehber_ogrenci_yetkili_mi(rehber["user_id"], ogr_id):
                aktif_ogrenci = ogrenci_ozet_bilgisi_getir(ogr_id)

    return {
        "aktif_rehber": rehber,
        "aktif_ogrenci": aktif_ogrenci,
        "aktif_ogrenci_hesap": ogr_hesap,
    }



init_nitelikli_liseler(get_db_connection, _float_veya_none)
app.register_blueprint(nitelikli_lise_bp)

init_obp_liseler(son_lgs_denemesi_getir, _float_veya_none)
app.register_blueprint(obp_lise_bp)
app.register_blueprint(ogrenci_profili_bp)
app.register_blueprint(tercih_bp)
app.register_blueprint(ogrenci_portali_bp)
app.register_blueprint(ogretmen_bp)
app.register_blueprint(veli_bp)

if __name__ == "__main__":
    host = os.environ.get("FLASK_HOST", "0.0.0.0")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    app.run(debug=True, host=host, port=port)