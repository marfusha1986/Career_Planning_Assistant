import json
import math
import threading
import uuid
from flask import Blueprint, render_template, request, redirect, url_for, session, g, flash
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db_connection
from deneme_optik import deneme_bilgisi_ve_sorulari_getir, deneme_tanimlarini_getir
from deneme_uretici import _deneme_sorularini_topla, hazir_deneme_pdflerini_listele
from fonk import (
    _denemeleri_getir,
    _lgs_net_ten_puan_ve_dilim,
    _yks_puan_ten_dilim,
    exam_score_kaydet,
    konu_eksiklerini_getir,
)
from konu_icerik import TEST_SEVIYE_ADLARI, konu_calisma_paketi_uret
from konu_katalogu import KONU_KATALOGU
from ogrenci_coz import ogrenci_ozet_bilgisi_getir, ogrenci_turunu_getir
from ogrenci_profili import interaktif_cozum_grafik_hazirla, ogrenci_profil_analizi_olustur
from soru_motoru import ogrenci_sorularini_kaydet

ogrenci_portali_bp = Blueprint("ogrenci_portali_bp", __name__)

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'

_DENEME_SORU_ONBELLEK: dict[tuple[str, int], list[dict]] = {}
_KONU_TEST_ONBELLEK: dict[str, dict] = {}
_ONBELLEK_LOCK = threading.Lock()


def ogrenci_portali_semasi_hazirla():
    """Öğrenci giriş şifre kolonu ve öğrenci interaktif çözüm tablosunu hazırlar."""
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return
        cursor = connection.cursor()

        try:
            cursor.execute(f"ALTER TABLE {SCHEMA}.ogrenci_user_db ADD (ogrenci_sifre_hash VARCHAR2(256))")
            connection.commit()
        except Exception as e:
            if "ORA-01430" not in str(e):
                connection.rollback()

        cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM all_tables
            WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
              AND table_name = 'OGRENCI_COZUM_KAYITLARI'
            """
        )
        if int(cursor.fetchone()[0] or 0) == 0:
            cursor.execute(
                f"""
                CREATE TABLE {SCHEMA}.ogrenci_cozum_kayitlari (
                    cozum_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    ogrenci_id NUMBER NOT NULL,
                    cozum_turu VARCHAR2(30) NOT NULL,
                    baslik VARCHAR2(250) NOT NULL,
                    sinav_turu VARCHAR2(20),
                    ders_adi VARCHAR2(120),
                    konu_adi VARCHAR2(200),
                    test_no NUMBER DEFAULT 1,
                    toplam_soru NUMBER DEFAULT 0,
                    dogru_sayisi NUMBER DEFAULT 0,
                    yanlis_sayisi NUMBER DEFAULT 0,
                    bos_sayisi NUMBER DEFAULT 0,
                    net_sayisi NUMBER(6,2) DEFAULT 0,
                    basari_yuzde NUMBER(5,2) DEFAULT 0,
                    puan NUMBER(6,2),
                    yuzdelik_dilim NUMBER(5,2),
                    score_id NUMBER,
                    created_at TIMESTAMP DEFAULT SYSTIMESTAMP
                )
                """
            )
            connection.commit()
    except Exception as e:
        print(f"⚠️ ogrenci_portali_semasi_hazirla uyarısı: {e}")
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def _ornek_ogrencileri_getir():
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return []
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT ogrenci_id, ad, soyad, tc_kimlik, NVL(ogrenci_turu, 'LGS')
            FROM {SCHEMA}.ogrenci_user_db
            WHERE tc_kimlik IS NOT NULL
            ORDER BY ogrenci_id ASC
            FETCH FIRST 5 ROWS ONLY
            """
        )
        return [
            {
                "ogrenci_id": int(r[0]),
                "ad_soyad": f"{r[1] or ''} {r[2] or ''}".strip(),
                "tc_kimlik": str(r[3]),
                "varsayilan_sifre": str(r[3])[-6:],
                "ogrenci_turu": str(r[4]).upper(),
            }
            for r in cursor.fetchall()
        ]
    except Exception:
        return []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_dogrula(tc_kimlik: str, sifre: str) -> dict | None:
    tc = (tc_kimlik or "").strip()
    parola = (sifre or "").strip()
    if not (tc.isdigit() and len(tc) == 11) or not parola:
        return None

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return None
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT ogrenci_id, ad, soyad, tc_kimlik, ogrenci_turu, rehber_id, ogrenci_sifre_hash
            FROM {SCHEMA}.ogrenci_user_db
            WHERE tc_kimlik = :1
            FETCH FIRST 1 ROWS ONLY
            """,
            (tc,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        kayitli_hash = row[6] or ""
        if kayitli_hash:
            if not check_password_hash(kayitli_hash, parola):
                return None
        else:
            # İlk girişte şifre belirlenmemişse TC son 6 hanesi ile giriş kabul edilir
            if parola != tc[-6:]:
                return None
        return ogrenci_ozet_bilgisi_getir(int(row[0]))
    except Exception as e:
        print(f"⚠️ ogrenci_dogrula hatası: {e}")
        return None
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_sifre_belirle(tc_kimlik: str, ad_kontrol: str, yeni_sifre: str) -> int:
    tc = (tc_kimlik or "").strip()
    ad_temiz = (ad_kontrol or "").strip().lower()
    sifre = (yeni_sifre or "").strip()
    if not (tc.isdigit() and len(tc) == 11):
        raise ValueError("Lütfen 11 haneli TC Kimlik Numaranızı girin.")
    if len(sifre) < 4:
        raise ValueError("Öğrenci şifresi en az 4 karakter olmalıdır.")

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT ogrenci_id, ad
            FROM {SCHEMA}.ogrenci_user_db
            WHERE tc_kimlik = :1
            FETCH FIRST 1 ROWS ONLY
            """,
            (tc,),
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError("Bu TC Kimlik No ile kayıtlı öğrenci bulunamadı. Önce rehberiniz sizi eklemelidir.")
        oid, kayitli_ad = int(row[0]), str(row[1] or "").strip().lower()
        if ad_temiz and kayitli_ad and ad_temiz not in kayitli_ad and kayitli_ad not in ad_temiz:
            raise ValueError("Girilen Ad bilgisi TC Kimlik No ile eşleşmiyor.")

        cursor.execute(
            f"""
            UPDATE {SCHEMA}.ogrenci_user_db
            SET ogrenci_sifre_hash = :1
            WHERE ogrenci_id = :2
            """,
            (generate_password_hash(sifre), oid),
        )
        connection.commit()
        return oid
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_cozum_kaydet(
    ogrenci_id: int,
    cozum_turu: str,
    baslik: str,
    sinav_turu: str,
    ders_adi: str | None = None,
    konu_adi: str | None = None,
    test_no: int = 1,
    toplam_soru: int = 0,
    dogru: float = 0,
    yanlis: float = 0,
    bos: float = 0,
    net: float = 0,
    basari_yuzde: float = 0,
    puan: float | None = None,
    dilim: float | None = None,
    score_id: int | None = None,
) -> int | None:
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return None
        cursor = connection.cursor()
        id_var = cursor.var(int)
        cursor.execute(
            f"""
            INSERT INTO {SCHEMA}.ogrenci_cozum_kayitlari (
                ogrenci_id, cozum_turu, baslik, sinav_turu, ders_adi, konu_adi,
                test_no, toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                net_sayisi, basari_yuzde, puan, yuzdelik_dilim, score_id
            ) VALUES (
                :1, :2, :3, :4, :5, :6,
                :7, :8, :9, :10, :11,
                :12, :13, :14, :15, :16
            ) RETURNING cozum_id INTO :17
            """,
            (
                int(ogrenci_id),
                cozum_turu,
                baslik[:240],
                sinav_turu,
                ders_adi,
                konu_adi,
                int(test_no or 1),
                int(toplam_soru or 0),
                float(dogru or 0),
                float(yanlis or 0),
                float(bos or 0),
                round(float(net or 0), 2),
                round(float(basari_yuzde or 0), 2),
                round(float(puan), 2) if puan is not None else None,
                round(float(dilim), 2) if dilim is not None else None,
                int(score_id) if score_id else None,
                id_var,
            ),
        )
        connection.commit()
        raw_id = id_var.getvalue()
        return int(raw_id[0] if isinstance(raw_id, list) else raw_id)
    except Exception as e:
        if connection:
            connection.rollback()
        print(f"⚠️ ogrenci_cozum_kaydet hatası: {e}")
        return None
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_cozumlerini_getir(ogrenci_id: int) -> list[dict]:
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
                   test_no, toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                   net_sayisi, basari_yuzde, puan, yuzdelik_dilim, score_id, created_at
            FROM {SCHEMA}.ogrenci_cozum_kayitlari
            WHERE ogrenci_id = :1
            ORDER BY cozum_id DESC
            """,
            (int(ogrenci_id),),
        )
        sonuc = []
        for r in cursor.fetchall():
            tarih = r[16].strftime("%d.%m.%Y %H:%M") if hasattr(r[16], "strftime") else str(r[16] or "")[:16]
            sonuc.append(
                {
                    "cozum_id": int(r[0]),
                    "cozum_turu": r[1],
                    "baslik": r[2],
                    "sinav_turu": r[3],
                    "ders_adi": r[4],
                    "konu_adi": r[5],
                    "test_no": int(r[6] or 1),
                    "toplam_soru": int(r[7] or 0),
                    "dogru": int(r[8] or 0),
                    "yanlis": int(r[9] or 0),
                    "bos": int(r[10] or 0),
                    "net": round(float(r[11] or 0), 2),
                    "basari_yuzde": round(float(r[12] or 0), 1),
                    "puan": round(float(r[13]), 2) if r[13] is not None else None,
                    "dilim": round(float(r[14]), 2) if r[14] is not None else None,
                    "score_id": int(r[15]) if r[15] is not None else None,
                    "tarih": tarih,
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


def _konu_testi_sonucunu_rehber_konusuna_yansit(
    ogrenci_id: int,
    sinav_turu: str,
    ders_adi: str,
    konu_adi: str,
    dogru: int,
    yanlis: int,
    bos: int,
    basari_yuzde: float,
):
    """Öğrenci interaktif konu testi çözdüğünde rehberin takip ettiği son denemenin konu durumunu da günceller."""
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT score_id
            FROM {SCHEMA}.exam_scores
            WHERE ogrenci_id = :1
            ORDER BY score_id DESC
            FETCH FIRST 1 ROWS ONLY
            """,
            (int(ogrenci_id),),
        )
        row = cursor.fetchone()
        if not row:
            return
        score_id = int(row[0])
        durum = "IYI" if basari_yuzde >= 75.0 else ("ORTA" if basari_yuzde >= 50.0 else "EKSIK")
        not_metni = f"Öğrenci interaktif çözümü: %{basari_yuzde:.0f} başarı ({dogru}D/{yanlis}Y/{bos}B)"
        cursor.execute(
            f"""
            SELECT topic_id
            FROM {SCHEMA}.exam_score_topics
            WHERE ogrenci_id = :1 AND score_id = :2
              AND LOWER(ders_adi) = LOWER(:3) AND LOWER(konu_adi) = LOWER(:4)
            FETCH FIRST 1 ROWS ONLY
            """,
            (int(ogrenci_id), score_id, ders_adi, konu_adi),
        )
        t_row = cursor.fetchone()
        if t_row:
            cursor.execute(
                f"""
                UPDATE {SCHEMA}.exam_score_topics
                SET dogru_sayisi = :1, yanlis_sayisi = :2, bos_sayisi = :3,
                    eksik_durumu = :4, soru_notu = :5
                WHERE topic_id = :6
                """,
                (dogru, yanlis, bos, durum, not_metni, int(t_row[0])),
            )
        else:
            cursor.execute(
                f"""
                INSERT INTO {SCHEMA}.exam_score_topics (
                    score_id, ogrenci_id, oturum, ders_adi, konu_adi,
                    dogru_sayisi, yanlis_sayisi, bos_sayisi, soru_notu, eksik_durumu
                ) VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10)
                """,
                (score_id, int(ogrenci_id), sinav_turu, ders_adi, konu_adi, dogru, yanlis, bos, not_metni, durum),
            )
        connection.commit()
    except Exception as e:
        if connection:
            connection.rollback()
        print(f"⚠️ Konu çözüm rehber yansıtma uyarısı: {e}")
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def _deneme_sorularini_getir(sinav_turu: str, deneme_no: int) -> list[dict]:
    anahtar = (sinav_turu.upper(), int(deneme_no))
    with _ONBELLEK_LOCK:
        if anahtar in _DENEME_SORU_ONBELLEK:
            return _DENEME_SORU_ONBELLEK[anahtar]
    sorular = _deneme_sorularini_topla(anahtar[0], anahtar[1], set())
    with _ONBELLEK_LOCK:
        _DENEME_SORU_ONBELLEK[anahtar] = sorular
    return sorular


def _aktif_ogrenci_portal_id() -> int | None:
    ogr_hesap = getattr(g, "aktif_ogrenci_hesap", None)
    if ogr_hesap and ogr_hesap.get("ogrenci_id"):
        return int(ogr_hesap["ogrenci_id"])
    return session.get("aktif_ogrenci_giris_id")


@ogrenci_portali_bp.route("/ogrenci-giris", methods=["GET", "POST"])
def ogrenci_giris_sayfasi():
    mesaj = None
    aktif_tab = "giris"

    if request.method == "POST":
        mod = (request.form.get("islem_modu") or "giris").strip().lower()
        aktif_tab = "sifre" if mod == "sifre" else "giris"
        tc = (request.form.get("tc_kimlik") or "").strip()

        if mod == "giris":
            sifre = request.form.get("password") or ""
            ogrenci = ogrenci_dogrula(tc, sifre)
            if ogrenci:
                session.pop("aktif_rehber_id", None)
                session.pop("aktif_ogrenci_id", None)
                session["aktif_ogrenci_giris_id"] = ogrenci["ogrenci_id"]
                return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))
            mesaj = "TC Kimlik No veya öğrenci şifresi hatalı. İlk girişte şifreniz TC son 6 hanesidir."
        else:
            ad_kontrol = request.form.get("ad") or ""
            yeni_sifre = request.form.get("new_password") or ""
            try:
                oid = ogrenci_sifre_belirle(tc, ad_kontrol, yeni_sifre)
                session.pop("aktif_rehber_id", None)
                session.pop("aktif_ogrenci_id", None)
                session["aktif_ogrenci_giris_id"] = oid
                flash("Şifreniz başarıyla belirlendi ve öğrenci paneline giriş yapıldı.", "info")
                return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))
            except Exception as e:
                mesaj = str(e)

    ornekler = _ornek_ogrencileri_getir()
    return render_template(
        "ogrenci_giris.html",
        mesaj=mesaj,
        aktif_tab=aktif_tab,
        ornek_ogrenciler=ornekler,
    )


@ogrenci_portali_bp.route("/ogrenci-cikis")
def ogrenci_cikis():
    session.pop("aktif_ogrenci_giris_id", None)
    return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))


def _tum_konu_katalogu_hazirla():
    tum_konu_katalogu = {}
    toplam_ders_sayisi = 0
    toplam_konu_sayisi = 0
    for kademe_ad in ("LGS", "TYT", "AYT"):
        if kademe_ad in KONU_KATALOGU:
            kademe_dersler = {
                ders_ad: list(konular)
                for ders_ad, konular in KONU_KATALOGU[kademe_ad].items()
            }
            tum_konu_katalogu[kademe_ad] = kademe_dersler
            toplam_ders_sayisi += len(kademe_dersler)
            toplam_konu_sayisi += sum(len(v) for v in kademe_dersler.values())
    return tum_konu_katalogu, toplam_ders_sayisi, toplam_konu_sayisi


@ogrenci_portali_bp.route("/ogrenci-panel", methods=["GET"])
def ogrenci_panel_sayfasi():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    ogrenci_ozet = ogrenci_ozet_bilgisi_getir(ogrenci_id)
    ogrenci_turu = (ogrenci_ozet.get("ogrenci_turu") if ogrenci_ozet else None) or ogrenci_turunu_getir(ogrenci_id) or "LGS"
    analiz = ogrenci_profil_analizi_olustur(ogrenci_id)
    cozum_gecmisi = ogrenci_cozumlerini_getir(ogrenci_id)
    hazir_denemeler = hazir_deneme_pdflerini_listele(sinav_turu=ogrenci_turu)
    sistem_denemeleri = deneme_tanimlarini_getir(ogrenci_turu=ogrenci_turu)

    return render_template(
        "ogrenci_panel.html",
        ogrenci_id=ogrenci_id,
        ogrenci=ogrenci_ozet,
        ogrenci_turu=ogrenci_turu,
        analiz=analiz,
        cozum_gecmisi=cozum_gecmisi,
        interaktif_grafik=interaktif_cozum_grafik_hazirla(cozum_gecmisi),
        hazir_denemeler=hazir_denemeler,
        sistem_denemeleri=sistem_denemeleri,
    )


def _sonuc_grafik_verisi_hazirla(toplam_soru: int, dogru: int, yanlis: int, bos: int, ders_sonuclari=None) -> dict:
    """Deneme veya konu testi sonucu için SVG halka (D/Y/B) ve ders bazlı yatay grafik verisi üretir."""
    toplam = max(1, int(toplam_soru or (dogru + yanlis + bos) or 1))
    d_val = max(0, int(dogru or 0))
    y_val = max(0, int(yanlis or 0))
    b_val = max(0, int(bos or 0))

    cevre = round(2 * math.pi * 68.0, 2)
    d_len = round((d_val / toplam) * cevre, 2)
    y_len = round((y_val / toplam) * cevre, 2)
    b_len = round(max(0.0, cevre - d_len - y_len), 2)

    ders_cubuklari = []
    for ds in ders_sonuclari or []:
        dd = int(ds.get("dogru") or 0)
        yy = int(ds.get("yanlis") or 0)
        bb = int(ds.get("bos") or 0)
        ds_top = max(1, dd + yy + bb)
        ders_cubuklari.append(
            {
                "ders_adi": ds.get("ders_adi") or "Genel",
                "oturum": ds.get("oturum") or "",
                "dogru": dd,
                "yanlis": yy,
                "bos": bb,
                "net": ds.get("net", 0),
                "toplam": ds_top,
                "d_pct": round((dd / ds_top) * 100.0, 1),
                "y_pct": round((yy / ds_top) * 100.0, 1),
                "b_pct": round((bb / ds_top) * 100.0, 1),
            }
        )

    return {
        "donut": {
            "cevre": cevre,
            "d_len": d_len,
            "y_len": y_len,
            "b_len": b_len,
            "d_offset": 0.0,
            "y_offset": round(-d_len, 2),
            "b_offset": round(-(d_len + y_len), 2),
            "d_yuzde": round((d_val / toplam) * 100.0, 1),
            "y_yuzde": round((y_val / toplam) * 100.0, 1),
            "b_yuzde": round((b_val / toplam) * 100.0, 1),
        },
        "ders_cubuklari": ders_cubuklari,
    }


def _sorulari_degerlendir_ve_kaydet(ogrenci_id: int, sinav_turu: str, baslik: str, sorular: list[dict], form_data):
    tur = sinav_turu.upper()
    yanlis_katsayi = 3.0 if tur == "LGS" else 4.0

    ders_dy: dict[tuple[str, str], list[int]] = {}
    konu_dy: dict[tuple[str, str, str], list[int]] = {}
    detay_listesi = []
    top_d = top_y = top_b = 0

    for idx, s in enumerate(sorular, start=1):
        s_no = s.get("soru_no") or idx
        secim = (form_data.get(f"cevap_{s_no}") or "").strip().upper()
        dogru_sik = (s.get("dogru") or "A").strip().upper()
        oturum = (s.get("oturum") or tur).strip().upper()
        ders = s.get("ders_adi") or "Genel"
        konu = s.get("konu_adi") or ders

        ders_dy.setdefault((oturum, ders), [0, 0, 0])
        konu_dy.setdefault((oturum, ders, konu), [0, 0, 0])

        if not secim or secim == "BOS":
            durum = "BOS"
            top_b += 1
            ders_dy[(oturum, ders)][2] += 1
            konu_dy[(oturum, ders, konu)][2] += 1
        elif secim == dogru_sik:
            durum = "DOGRU"
            top_d += 1
            ders_dy[(oturum, ders)][0] += 1
            konu_dy[(oturum, ders, konu)][0] += 1
        else:
            durum = "YANLIS"
            top_y += 1
            ders_dy[(oturum, ders)][1] += 1
            konu_dy[(oturum, ders, konu)][1] += 1

        detay_listesi.append(
            {
                "soru_no": s_no,
                "ders_adi": ders,
                "konu_adi": konu,
                "soru": s.get("soru", ""),
                "siklar": s.get("siklar", {}),
                "ogrenci_cevap": secim or "BOŞ",
                "dogru_cevap": dogru_sik,
                "durum": durum,
                "aciklama": s.get("aciklama", ""),
            }
        )

    ders_kayitlari = []
    ders_bos_haritasi = {}
    ders_sonuclari = []
    for (oturum, ders), (d_s, y_s, b_s) in ders_dy.items():
        ders_kayitlari.append((oturum, ders, float(d_s), float(y_s)))
        ders_bos_haritasi[f"{oturum}|{ders}"] = float(b_s)
        net = round(d_s - (y_s / yanlis_katsayi), 2)
        ders_sonuclari.append({"oturum": oturum, "ders_adi": ders, "dogru": d_s, "yanlis": y_s, "bos": b_s, "net": net})

    konu_kayitlari = []
    eksik_konular = []
    for (oturum, ders, konu), (d_s, y_s, b_s) in konu_dy.items():
        durum_kodu = "EKSIK" if (y_s > 0 or b_s > 0) else "IYI"
        konu_kayitlari.append(
            {
                "oturum": oturum[:10],
                "ders_adi": ders[:80],
                "konu_adi": konu[:150],
                "dogru": float(d_s),
                "yanlis": float(y_s),
                "bos": float(b_s),
                "soru_notu": "Öğrenci çevrimiçi deneme çözümü",
                "eksik_durumu": durum_kodu,
            }
        )
        if y_s > 0 or b_s > 0:
            eksik_konular.append({"ders_adi": ders, "konu_adi": konu, "dogru": d_s, "yanlis": y_s, "bos": b_s})

    toplam_soru = len(sorular)
    total_net = round(top_d - (top_y / yanlis_katsayi), 2)
    basari_yuzde = round((top_d / toplam_soru) * 100.0, 1) if toplam_soru else 0.0

    if tur == "LGS":
        olcek_net = total_net if toplam_soru >= 80 else max(0.0, min(90.0, (total_net / max(1, toplam_soru)) * 90.0))
        puan, dilim = _lgs_net_ten_puan_ve_dilim(olcek_net)
    else:
        puan = round(max(100.0, min(500.0, 100.0 + (max(0.0, total_net) / max(1, toplam_soru)) * 400.0)), 2)
        dilim = _yks_puan_ten_dilim(puan)

    score_id = exam_score_kaydet(
        ogrenci_id=ogrenci_id,
        sinav_turu=tur,
        deneme_adi=f"{baslik} (Öğrenci Çözümü)",
        tyt_net=total_net if tur == "TYT" else None,
        ayt_net=total_net if tur == "AYT" else None,
        lgs_net=total_net if tur == "LGS" else None,
        yuzdelik_dilim=dilim,
        calculated_placement_score=puan,
        ders_kayitlari=ders_kayitlari,
        konu_kayitlari=konu_kayitlari,
        optik_okundu_mu=1,
        toplam_soru=toplam_soru,
        toplam_dogru=top_d,
        toplam_yanlis=top_y,
        toplam_bos=top_b,
        ders_bos_haritasi=ders_bos_haritasi,
    )

    ogrenci_cozum_kaydet(
        ogrenci_id=ogrenci_id,
        cozum_turu="DENEME",
        baslik=baslik,
        sinav_turu=tur,
        toplam_soru=toplam_soru,
        dogru=top_d,
        yanlis=top_y,
        bos=top_b,
        net=total_net,
        basari_yuzde=basari_yuzde,
        puan=puan,
        dilim=dilim,
        score_id=score_id,
    )

    return {
        "baslik": baslik,
        "sinav_turu": tur,
        "toplam_soru": toplam_soru,
        "dogru": top_d,
        "yanlis": top_y,
        "bos": top_b,
        "net": total_net,
        "basari_yuzde": basari_yuzde,
        "puan": puan,
        "dilim": dilim,
        "score_id": score_id,
        "ders_sonuclari": ders_sonuclari,
        "eksik_konular": eksik_konular,
        "detaylar": detay_listesi,
        "grafik": _sonuc_grafik_verisi_hazirla(toplam_soru, top_d, top_y, top_b, ders_sonuclari),
    }


@ogrenci_portali_bp.route("/ogrenci-deneme-coz/<sinav_turu>/<int:deneme_no>", methods=["GET", "POST"])
def ogrenci_deneme_coz_sayfasi(sinav_turu, deneme_no):
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    tur = (sinav_turu or "LGS").strip().upper()
    if tur not in ("LGS", "TYT", "AYT") or not (1 <= deneme_no <= 10):
        return "Geçersiz deneme numarası.", 400

    sorular = _deneme_sorularini_getir(tur, deneme_no)
    baslik = f"{tur} Özgün Deneme #{deneme_no}"
    sonuc = None

    if request.method == "POST":
        sonuc = _sorulari_degerlendir_ve_kaydet(ogrenci_id, tur, baslik, sorular, request.form)

    return render_template(
        "ogrenci_deneme_coz.html",
        ogrenci_id=ogrenci_id,
        baslik=baslik,
        sinav_turu=tur,
        deneme_no=deneme_no,
        pdf_url=f"/deneme-arsivi/pdf/{tur}/{deneme_no}",
        sorular=sorular,
        sonuc=sonuc,
    )


@ogrenci_portali_bp.route("/ogrenci-sistem-deneme-coz/<int:deneme_id>", methods=["GET", "POST"])
def ogrenci_sistem_deneme_coz_sayfasi(deneme_id):
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    tanim, ham_sorular = deneme_bilgisi_ve_sorulari_getir(deneme_id)
    if not tanim:
        return "Deneme bulunamadı.", 404

    tur = (tanim.get("sinav_turu") or "LGS").upper()
    sorular = []
    for s in ham_sorular:
        sik_say = 4 if tur == "LGS" else 5
        harfler = ["A", "B", "C", "D", "E"][:sik_say]
        sorular.append(
            {
                "soru_no": s["soru_no"],
                "oturum": s.get("oturum") or tur,
                "ders_adi": s.get("ders_adi") or "Genel",
                "konu_adi": s.get("konu_adi") or "Genel",
                "soru": s.get("soru_metni") or f"Soru #{s['soru_no']} ({s.get('ders_adi')} - {s.get('konu_adi')})",
                "siklar": {h: f"{h} şıkkı" for h in harfler},
                "dogru": s.get("dogru_cevap") or "A",
                "aciklama": f"Doğru cevap {s.get('dogru_cevap')} ({s.get('konu_adi')}).",
            }
        )

    baslik = tanim.get("deneme_adi") or f"Sistem Denemesi #{deneme_id}"
    sonuc = None
    if request.method == "POST":
        sonuc = _sorulari_degerlendir_ve_kaydet(ogrenci_id, tur, baslik, sorular, request.form)

    return render_template(
        "ogrenci_deneme_coz.html",
        ogrenci_id=ogrenci_id,
        baslik=baslik,
        sinav_turu=tur,
        deneme_no=None,
        pdf_url=None,
        sorular=sorular,
        sonuc=sonuc,
    )


@ogrenci_portali_bp.route("/ogrenci-konu-coz", methods=["GET", "POST"])
def ogrenci_konu_coz_sayfasi():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    ogrenci_turu = (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper()
    sinav_turu = (request.values.get("sinav_turu") or ("LGS" if ogrenci_turu == "LGS" else "TYT")).strip().upper()
    ders_adi = (request.values.get("ders") or "Matematik").strip()
    if "|" in ders_adi:
        kademe_parca, gercek_ders = ders_adi.split("|", 1)
        if kademe_parca.strip().upper() in KONU_KATALOGU:
            sinav_turu = kademe_parca.strip().upper()
        ders_adi = gercek_ders.strip() or "Matematik"
    konu_adi = (request.values.get("konu") or "").strip()
    if not konu_adi:
        katalog = KONU_KATALOGU.get(sinav_turu, {})
        konular = katalog.get(ders_adi) or []
        konu_adi = konular[0] if konular else "Temel Kavramlar"
    test_no = max(1, min(20, int(request.values.get("test_no") or 1)))

    sonuc = None
    if request.method == "POST":
        paket_anahtar = (request.form.get("paket_anahtar") or "").strip()
        with _ONBELLEK_LOCK:
            kayitli_paket = _KONU_TEST_ONBELLEK.pop(paket_anahtar, None)
        if not kayitli_paket:
            kayitli_paket = konu_calisma_paketi_uret(
                ders_adi=ders_adi,
                konu_adi=konu_adi,
                sinav_turu=sinav_turu,
                hedef_soru_sayisi=15,
                test_no=test_no,
                ogrenci_id=ogrenci_id,
                gecmisi_kaydet=False,
                tekrarsiz=False,
            )
        sorular = kayitli_paket.get("sorular", [])
        yanlis_katsayi = 3.0 if sinav_turu == "LGS" else 4.0
        top_d = top_y = top_b = 0
        detaylar = []
        gorulen = []
        for idx, s in enumerate(sorular, start=1):
            secim = (request.form.get(f"cevap_{idx}") or "").strip().upper()
            dogru_sik = (s.get("dogru") or "A").strip().upper()
            if not secim or secim == "BOS":
                durum = "BOS"
                top_b += 1
            elif secim == dogru_sik:
                durum = "DOGRU"
                top_d += 1
            else:
                durum = "YANLIS"
                top_y += 1
            if s.get("soru_hash") or s.get("soru"):
                gorulen.append(s)
            detaylar.append(
                {
                    "soru_no": idx,
                    "soru": s.get("soru", ""),
                    "siklar": s.get("siklar", {}),
                    "ogrenci_cevap": secim or "BOŞ",
                    "dogru_cevap": dogru_sik,
                    "durum": durum,
                    "aciklama": s.get("aciklama", ""),
                    "zorluk_etiket": s.get("zorluk_etiket", ""),
                }
            )

        toplam_soru = len(sorular)
        net = round(top_d - (top_y / yanlis_katsayi), 2)
        basari_yuzde = round((top_d / toplam_soru) * 100.0, 1) if toplam_soru else 0.0
        if gorulen:
            ogrenci_sorularini_kaydet(
                ogrenci_id,
                sinav_turu,
                ders_adi,
                konu_adi,
                gorulen,
                kaynak_etiket=f"Öğrenci Test {test_no}",
            )

        ogrenci_cozum_kaydet(
            ogrenci_id=ogrenci_id,
            cozum_turu="KONU",
            baslik=f"{ders_adi} — {konu_adi} (Test {test_no})",
            sinav_turu=sinav_turu,
            ders_adi=ders_adi,
            konu_adi=konu_adi,
            test_no=test_no,
            toplam_soru=toplam_soru,
            dogru=top_d,
            yanlis=top_y,
            bos=top_b,
            net=net,
            basari_yuzde=basari_yuzde,
        )
        _konu_testi_sonucunu_rehber_konusuna_yansit(
            ogrenci_id, sinav_turu, ders_adi, konu_adi, top_d, top_y, top_b, basari_yuzde
        )
        sonuc = {
            "toplam_soru": toplam_soru,
            "dogru": top_d,
            "yanlis": top_y,
            "bos": top_b,
            "net": net,
            "basari_yuzde": basari_yuzde,
            "detaylar": detaylar,
            "grafik": _sonuc_grafik_verisi_hazirla(toplam_soru, top_d, top_y, top_b),
        }
        paket = kayitli_paket
        paket_anahtar = uuid.uuid4().hex
    else:
        paket = konu_calisma_paketi_uret(
            ders_adi=ders_adi,
            konu_adi=konu_adi,
            sinav_turu=sinav_turu,
            hedef_soru_sayisi=15,
            test_no=test_no,
            ogrenci_id=ogrenci_id,
            gecmisi_kaydet=False,
            tekrarsiz=True,
        )
        paket_anahtar = uuid.uuid4().hex
        with _ONBELLEK_LOCK:
            if len(_KONU_TEST_ONBELLEK) > 100:
                _KONU_TEST_ONBELLEK.clear()
            _KONU_TEST_ONBELLEK[paket_anahtar] = paket

    tum_konu_katalogu, toplam_ders_sayisi, toplam_konu_sayisi = _tum_konu_katalogu_hazirla()
    return render_template(
        "ogrenci_konu_coz.html",
        ogrenci_id=ogrenci_id,
        sinav_turu=sinav_turu,
        ders_adi=ders_adi,
        konu_adi=konu_adi,
        test_no=test_no,
        paket=paket,
        paket_anahtar=paket_anahtar,
        sonuc=sonuc,
        tum_konu_katalogu=tum_konu_katalogu,
        toplam_ders_sayisi=toplam_ders_sayisi,
        toplam_konu_sayisi=toplam_konu_sayisi,
        test_seviyeleri=TEST_SEVIYE_ADLARI,
    )
