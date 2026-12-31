import json
import math
import threading
import uuid
from flask import Blueprint, render_template, request, redirect, url_for, session, g, flash, Response, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db_connection
from ders_programi import kisisel_program_olustur
from deneme_optik import deneme_bilgisi_ve_sorulari_getir, deneme_tanimlarini_getir
from deneme_uretici import (
    SINAV_SURE_DK,
    _deneme_sorularini_topla,
    hazir_deneme_pdflerini_listele,
)
from fonk import (
    LGS_DERSLER,
    SDS_FORM_DERSLERI,
    YKS_AYT_FORM_DERSLERI,
    YKS_TYT_FORM_DERSLERI,
    _denemeleri_getir,
    _lgs_net_ten_puan_ve_dilim,
    _tyt_ham_puan_hesapla,
    _yks_puan_ten_dilim,
    exam_score_kaydet,
    formdan_deneme_sonucu_kaydet,
    konu_eksiklerini_getir,
)
from konu_icerik import TEST_SEVIYE_ADLARI, konu_calisma_paketi_uret
from konu_katalogu import KONU_KATALOGU
from mental_arena import (
    LGS_STRES_ADIMLARI,
    lgs_yanlis_kontrol_hesapla,
    mental_havuz_ozeti,
    rastgele_mental_tur_sec,
    sinav_stres_adimlarini_getir,
    sinav_yanlis_kontrol_hesapla,
)
from fetih_oyunu import (
    FETIH_DUNYA_DEKOR,
    FETIH_ULKELERI,
    fetih_havuz_ozeti,
    rastgele_fetih_sorulari,
)
from internet_soru_havuzu import (
    havuz_versiyonu_getir,
    internet_havuzu_ozeti,
    internetten_soru_topla,
    mebden_eksik_ders_sorulari_tamamla,
    sablon_dolgu_soru_mu,
)
from meb_sinav_havuzu import (
    KADEME_TANIMLARI,
    _ogrenci_turune_uygun_kademeler,
    meb_havuz_ozeti,
    meb_havuz_sinav_detay_getir,
    meb_havuz_sinavlarini_listele,
    meb_havuz_versiyonu_getir,
    meb_sinavlari_cek_ve_havuzu_guncelle,
    sinav_suresi_dk_hesapla,
)
from lgs_skill_gaps import stres_ve_yanlis_kontrol_olustur
from ogrenci_coz import ogrenci_ozet_bilgisi_getir, ogrenci_turunu_getir
from ogrenci_profili import (
    _konu_ilerleme_bul,
    _konu_sinav_turu_coz,
    _konu_test_ilerleme_bilgisi,
    cozulen_eksik_testler_arsivi_hazirla,
    deneme_cozumlerini_esle_ve_isaretle,
    eksik_ve_tamamlanan_konulari_planla,
    interaktif_cozum_grafik_hazirla,
    konu_cozulen_harita_hazirla,
    ogrenci_interaktif_analiz_ozeti_hazirla,
    ogrenci_profil_analizi_olustur,
)
from ogrenci_soru_takip import (
    _norm_tr as _takip_norm_tr,
    deneme_sorularini_tekrarsiz_uyarla,
    eksik_giderme_bekleyen_yanlislari_getir,
    eksik_giderme_cozulen_test_nolari,
    eksik_giderme_konu_arsiv_sayisi,
    meb_havuzundan_eksik_sorulari_cek,
    ogrenci_cozulmus_arsivi_getir,
    ogrenci_cozulmus_deneme_kaynaklari_getir,
    ogrenci_konu_cozum_durum_zamanlari,
    ogrenci_konu_giderildi_isaretle,
    ogrenci_konu_giderilme_tarihleri_getir,
    ogrenci_soru_anlik_cozuldu_isaretle,
    ogrenci_soru_durumlari_getir,
    ogrenci_soru_takip_kaydet,
    ogrenci_soru_takip_semasi_hazirla,
    ogrenci_tum_yasakli_hashler_getir,
)
from ogretmen_sistemi import (
    _gorsel_dosyasini_dogrula,
    ogrenci_odev_tamamla,
    ogretmen_bilgisi_getir,
    ogretmen_mesaji_kaydet,
    ogretmen_mesajlarini_getir,
    ogretmen_odevlerini_getir,
    ogretmen_ogrenci_yetkili_mi,
    ogretmenleri_listele,
)
from soru_motoru import (
    ogrenci_sorularini_kaydet,
    oturum_gorulen_sorulari_cikar,
    oturum_gorulen_sorulari_ekle,
    oturum_gorulen_sorulari_getir,
    soru_imzasi_uret,
)
from yanlis_tekrar_pdf import (
    kitapcik_cozum_kaydet,
    kitapcik_detay_getir,
    ogrenci_kitapciklarini_getir,
    yanlis_havuzu_cozuldu_isaretle,
    yanlis_havuzuna_ekle,
    yanlis_sorular_pdf_bytes_uret,
)

ogrenci_portali_bp = Blueprint("ogrenci_portali_bp", __name__)

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'

_DENEME_SORU_ONBELLEK: dict[tuple[str, int, int, int], list[dict]] = {}
_DENEME_SERVIS_ONBELLEK: dict[str, list[dict]] = {}
_KONU_TEST_ONBELLEK: dict[str, dict] = {}
_AKTIF_TEST_ANAHTARLARI: dict[tuple[int, tuple], str] = {}
_KILITLI_CEVAPLAR: dict[tuple[int, str], dict[str, str]] = {}
_ONBELLEK_LOCK = threading.Lock()


def _aktif_deneme_paket_al_veya_olustur(
    ogrenci_id: int,
    test_kimlik: tuple,
    sorular_uret_fn,
) -> tuple[str, list[dict], dict[str, str]]:
    """Devam eden testte kilitli cevap varsa aynı paketi ve kilitli cevapları döndürür."""
    oid = int(ogrenci_id)
    with _ONBELLEK_LOCK:
        mevcut_pk = _AKTIF_TEST_ANAHTARLARI.get((oid, test_kimlik))
        if mevcut_pk and mevcut_pk in _DENEME_SERVIS_ONBELLEK:
            kilitler = _KILITLI_CEVAPLAR.get((oid, mevcut_pk), {})
            if kilitler:
                return mevcut_pk, _DENEME_SERVIS_ONBELLEK[mevcut_pk], dict(kilitler)

    sorular = sorular_uret_fn()
    paket_anahtar = uuid.uuid4().hex
    with _ONBELLEK_LOCK:
        if len(_DENEME_SERVIS_ONBELLEK) > 120:
            _DENEME_SERVIS_ONBELLEK.clear()
        _DENEME_SERVIS_ONBELLEK[paket_anahtar] = sorular
        _AKTIF_TEST_ANAHTARLARI[(oid, test_kimlik)] = paket_anahtar
    return paket_anahtar, sorular, {}


def _kilitli_cevaplari_al_ve_temizle(
    ogrenci_id: int,
    paket_anahtar: str,
    test_kimlik: tuple | None = None,
) -> dict[str, str]:
    """Form gönderiminde sunucuda kilitlenmiş ilk cevapları alır ve aktif test kaydını kapatır."""
    oid = int(ogrenci_id)
    pk = (paket_anahtar or "").strip()
    with _ONBELLEK_LOCK:
        kilitler = dict(_KILITLI_CEVAPLAR.pop((oid, pk), {})) if pk else {}
        if test_kimlik is not None:
            aktif_pk = _AKTIF_TEST_ANAHTARLARI.get((oid, test_kimlik))
            if not pk or aktif_pk == pk:
                _AKTIF_TEST_ANAHTARLARI.pop((oid, test_kimlik), None)
                if aktif_pk and aktif_pk != pk:
                    kilitler = dict(_KILITLI_CEVAPLAR.pop((oid, aktif_pk), {}))
    return kilitler


def _gecerli_secim_ve_kilit_uygula(
    form_data,
    soru_no,
    kilitli_cevaplar: dict[str, str] | None,
) -> str:
    """Sunucuda kilitlenmiş cevap varsa formdan gelen olası değişikliği yoksayıp kilitli cevabı uygular."""
    kilitli = ((kilitli_cevaplar or {}).get(str(soru_no)) or "").strip().upper()
    if kilitli in ("A", "B", "C", "D", "E"):
        return kilitli
    return (form_data.get(f"cevap_{soru_no}") or "").strip().upper()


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
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.commit()
        try:
            cursor.execute(f"ALTER TABLE {SCHEMA}.ogrenci_cozum_kayitlari MODIFY (created_at DEFAULT CURRENT_TIMESTAMP)")
            connection.commit()
        except Exception:
            connection.rollback()
        try:
            cursor.execute(f"ALTER TABLE {SCHEMA}.ogrenci_cozum_kayitlari ADD (cozum_modu VARCHAR2(30))")
            connection.commit()
        except Exception as e:
            if "ORA-01430" not in str(e):
                connection.rollback()
        ogrenci_soru_takip_semasi_hazirla(cursor)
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


def ogrenci_kayit_ol(
    ad: str,
    soyad: str,
    tc_kimlik: str,
    ogrenci_turu: str,
    yeni_sifre: str,
) -> int:
    """Bireysel kullanıcıların kendi öğrenci hesabını oluşturup karne yükleyebilmesi için kayıt açar."""
    ad_temiz = (ad or "").strip()
    soyad_temiz = (soyad or "").strip()
    tc = (tc_kimlik or "").strip()
    tur = (ogrenci_turu or "").strip().upper()
    sifre = (yeni_sifre or "").strip()

    if not ad_temiz or not soyad_temiz:
        raise ValueError("Ad ve Soyad alanları zorunludur.")
    if not (tc.isdigit() and len(tc) == 11):
        raise ValueError("Lütfen 11 haneli geçerli bir TC Kimlik Numarası girin.")
    if tur not in ("LGS", "YKS", "ARA"):
        raise ValueError("Lütfen hedef kademenizi seçin: LGS, YKS veya ARA.")
    if len(sifre) < 4:
        raise ValueError("Şifreniz en az 4 karakter olmalıdır.")

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT ogrenci_id
            FROM {SCHEMA}.ogrenci_user_db
            WHERE tc_kimlik = :1
            FETCH FIRST 1 ROWS ONLY
            """,
            (tc,),
        )
        if cursor.fetchone():
            raise ValueError(
                "Bu TC Kimlik No sistemde zaten kayıtlı. "
                "'Öğrenci Girişi' veya 'İlk Giriş / Şifre Belirle' sekmesinden devam edebilirsiniz."
            )

        id_var = cursor.var(int)
        cursor.execute(
            f"""
            INSERT INTO {SCHEMA}.ogrenci_user_db
                (ad, soyad, tc_kimlik, ogrenci_turu, rehber_id, ogrenci_sifre_hash, created_at)
            VALUES
                (:1, :2, :3, :4, NULL, :5, SYSTIMESTAMP)
            RETURNING ogrenci_id INTO :6
            """,
            (ad_temiz[:80], soyad_temiz[:80], tc, tur, generate_password_hash(sifre), id_var),
        )
        raw_id = id_var.getvalue()
        oid = int(raw_id[0] if isinstance(raw_id, list) else raw_id)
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
    cozum_modu: str | None = None,
) -> int | None:
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return None
        cursor = connection.cursor()
        id_var = cursor.var(int)
        mod_v = (cozum_modu or "").strip().upper()[:30] or None
        try:
            cursor.execute(
                f"""
                INSERT INTO {SCHEMA}.ogrenci_cozum_kayitlari (
                    ogrenci_id, cozum_turu, baslik, sinav_turu, ders_adi, konu_adi,
                    test_no, toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                    net_sayisi, basari_yuzde, puan, yuzdelik_dilim, score_id, cozum_modu,
                    created_at
                ) VALUES (
                    :1, :2, :3, :4, :5, :6,
                    :7, :8, :9, :10, :11,
                    :12, :13, :14, :15, :16, :17,
                    CURRENT_TIMESTAMP
                ) RETURNING cozum_id INTO :18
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
                    mod_v,
                    id_var,
                ),
            )
        except Exception:
            cursor.execute(
                f"""
                INSERT INTO {SCHEMA}.ogrenci_cozum_kayitlari (
                    ogrenci_id, cozum_turu, baslik, sinav_turu, ders_adi, konu_adi,
                    test_no, toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                    net_sayisi, basari_yuzde, puan, yuzdelik_dilim, score_id,
                    created_at
                ) VALUES (
                    :1, :2, :3, :4, :5, :6,
                    :7, :8, :9, :10, :11,
                    :12, :13, :14, :15, :16,
                    CURRENT_TIMESTAMP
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
        try:
            cursor.execute(
                f"""
                SELECT cozum_id, cozum_turu, baslik, sinav_turu, ders_adi, konu_adi,
                       test_no, toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi,
                       net_sayisi, basari_yuzde, puan, yuzdelik_dilim, score_id, created_at,
                       cozum_modu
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
                    "created_at": r[16],
                    "cozum_modu": (str(r[17]).strip().upper() if len(r) > 17 and r[17] else None),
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
    konu_giderildi: bool = False,
):
    """Öğrenci interaktif konu testi çözdüğünde rehberin takip ettiği son denemenin konu durumunu da günceller;
    konu tamamen giderildiğinde önceki açık tüm eksik kayıtlarını DB'de giderildi (IYI) olarak işaretler."""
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
            if konu_giderildi:
                ogrenci_konu_giderildi_isaretle(
                    ogrenci_id,
                    ders_adi,
                    konu_adi,
                    kaynak_bilgi=f"Eksik Giderme İYİ (%{basari_yuzde:.0f})",
                    cursor=cursor,
                )
                connection.commit()
            return
        score_id = int(row[0])
        if konu_giderildi:
            durum = "IYI"
        else:
            durum = "GELISTIRILMELI" if (int(bos or 0) == 0 and basari_yuzde >= 75.0) else (
                "ORTA" if (int(bos or 0) == 0 and basari_yuzde >= 50.0) else "EKSIK"
            )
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
        if konu_giderildi:
            ogrenci_konu_giderildi_isaretle(
                ogrenci_id,
                ders_adi,
                konu_adi,
                kaynak_bilgi=f"Eksik Giderme Tamamlandı (%{basari_yuzde:.0f})",
                cursor=cursor,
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


def _anlik_cozum_aktif_mi(ogrenci_turu: str | None, sinav_turu: str | None) -> bool:
    """Tüm kademelerde (LGS, TYT, AYT, ARA/SDS) anlık doğru/yanlış ve kilitleme modunu açar."""
    return True


def _deneme_sorularini_getir(sinav_turu: str, deneme_no: int) -> list[dict]:
    tur = (sinav_turu or "LGS").strip().upper()
    if tur == "ARA":
        tur = "SDS"
    versiyon_key = (tur, int(deneme_no), int(havuz_versiyonu_getir()), int(meb_havuz_versiyonu_getir()))
    with _ONBELLEK_LOCK:
        if versiyon_key in _DENEME_SORU_ONBELLEK:
            return _DENEME_SORU_ONBELLEK[versiyon_key]
    sorular = _deneme_sorularini_topla(tur, int(deneme_no), set())
    with _ONBELLEK_LOCK:
        if len(_DENEME_SORU_ONBELLEK) > 120:
            _DENEME_SORU_ONBELLEK.clear()
        _DENEME_SORU_ONBELLEK[versiyon_key] = sorular
    return sorular


def _aktif_ogrenci_portal_id() -> int | None:
    ogr_hesap = getattr(g, "aktif_ogrenci_hesap", None)
    if ogr_hesap and ogr_hesap.get("ogrenci_id"):
        return int(ogr_hesap["ogrenci_id"])
    return session.get("aktif_ogrenci_giris_id")


@ogrenci_portali_bp.route("/ogrenci-giris", methods=["GET", "POST"])
def ogrenci_giris_sayfasi():
    mesaj = None
    tab_param = (request.args.get("tab") or "").strip().lower()
    aktif_tab = tab_param if tab_param in ("giris", "sifre", "kayit") else "giris"

    if request.method == "POST":
        mod = (request.form.get("islem_modu") or "giris").strip().lower()
        aktif_tab = mod if mod in ("giris", "sifre", "kayit") else "giris"
        tc = (request.form.get("tc_kimlik") or "").strip()

        if mod == "giris":
            sifre = request.form.get("password") or ""
            ogrenci = ogrenci_dogrula(tc, sifre)
            if ogrenci:
                session.pop("aktif_rehber_id", None)
                session.pop("aktif_ogrenci_id", None)
                session.pop("aktif_ogretmen_id", None)
                session.pop("aktif_veli_id", None)
                session["aktif_ogrenci_giris_id"] = ogrenci["ogrenci_id"]
                return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))
            mesaj = "TC Kimlik No veya öğrenci şifresi hatalı. İlk girişte şifreniz TC son 6 hanesidir."
        elif mod == "kayit":
            try:
                oid = ogrenci_kayit_ol(
                    ad=request.form.get("ad") or "",
                    soyad=request.form.get("soyad") or "",
                    tc_kimlik=tc,
                    ogrenci_turu=request.form.get("ogrenci_turu") or "",
                    yeni_sifre=request.form.get("new_password") or "",
                )
                session.pop("aktif_rehber_id", None)
                session.pop("aktif_ogrenci_id", None)
                session.pop("aktif_ogretmen_id", None)
                session.pop("aktif_veli_id", None)
                session["aktif_ogrenci_giris_id"] = oid
                flash("Hoş geldin! Hesabın oluşturuldu; artık karnelerini SS veya PDF olarak yükleyebilirsin.", "info")
                return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))
            except Exception as e:
                mesaj = str(e)
        else:
            ad_kontrol = request.form.get("ad") or ""
            yeni_sifre = request.form.get("new_password") or ""
            try:
                oid = ogrenci_sifre_belirle(tc, ad_kontrol, yeni_sifre)
                session.pop("aktif_rehber_id", None)
                session.pop("aktif_ogrenci_id", None)
                session.pop("aktif_ogretmen_id", None)
                session.pop("aktif_veli_id", None)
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
    return redirect(url_for("main_routes.giris"))


_HIZLI_PARAGRAF_KONULARI: dict[str, list[str]] = {
    "LGS": [
        "Paragraf (Ana Düşünce / Yardımcı Düşünce)",
        "Paragraf (Yapı / Akış)",
        "Paragraf (Anlatım Biçimi / Söz Sanatları)",
    ],
    "TYT": [
        "Paragraf (Ana Düşünce)",
        "Paragraf (Yardımcı Düşünce / Akış)",
        "Paragraf (Anlatım Biçimi / Söz Sanatları)",
    ],
    "AYT": [
        "Paragraf (Ana Düşünce ve Yorum)",
        "Paragraf (Yapı / Akış)",
        "Anlam ve Anlatım (Söz Sanatları / Anlatım Biçimleri)",
    ],
}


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
            if kademe_ad in _HIZLI_PARAGRAF_KONULARI:
                kademe_dersler["Paragraf"] = list(_HIZLI_PARAGRAF_KONULARI[kademe_ad])
            tum_konu_katalogu[kademe_ad] = kademe_dersler
            toplam_ders_sayisi += len(kademe_dersler)
            toplam_konu_sayisi += sum(len(v) for v in kademe_dersler.values())
    return tum_konu_katalogu, toplam_ders_sayisi, toplam_konu_sayisi


def _ek_deneme_cozum_kayitlari(ogrenci_id: int | None, analiz: dict | None = None) -> list[dict]:
    """OGRENCI_SORU_TAKIP ve öğrenci online deneme sonuçlarından ek çözüm eşleştirme kayıtları üretir."""
    ekler: list[dict] = []
    if ogrenci_id:
        ekler.extend(ogrenci_cozulmus_deneme_kaynaklari_getir(ogrenci_id))
    for dm in (analiz or {}).get("denemeler") or []:
        ad = str(dm.get("deneme_adi") or "").strip()
        if "öğrenci çözümü" in ad.lower() or "ogrenci cozumu" in _takip_norm_tr(ad):
            ekler.append(dm)
    return ekler


def _cozulen_konu_testleri_haritasi(cozum_gecmisi: list[dict]) -> dict[tuple[str, str], set[int]]:
    """Öğrencinin çözdüğü konu testlerini (ders_adi, konu_adi) -> {test_no} olarak döndürür."""
    bilgi = _konu_test_ilerleme_bilgisi(cozum_gecmisi)
    return {k: set(v["cozulen_set"]) for k, v in bilgi.items()}


def rehber_bekleyen_tekrar_gorevlerini_getir(cozum_gecmisi: list[dict] | None) -> list[dict]:
    """
    Rehber öğretmen tarafından 'Tekrar Çözdür' (`/rehber-tekrar-cozdur`) ile yeniden çözmeye
    açılan ve öğrencinin henüz yeniden çözüm göndermediği testleri döndürür.
    """
    gorulen_en_guncel: dict[tuple[str, str, int], dict] = {}
    for c in cozum_gecmisi or []:
        if (c.get("cozum_turu") or "").strip().upper() != "KONU":
            continue
        d_ad = (c.get("ders_adi") or "").strip()
        k_ad = (c.get("konu_adi") or "").strip()
        d_n, k_n = _takip_norm_tr(d_ad), _takip_norm_tr(k_ad)
        if not d_n or not k_n:
            continue
        t_no = int(c.get("test_no") or 1)
        anahtar = (d_n, k_n, t_no)
        if anahtar not in gorulen_en_guncel:
            gorulen_en_guncel[anahtar] = c

    bekleyenler: list[dict] = []
    for c in gorulen_en_guncel.values():
        if (c.get("cozum_modu") or "").strip().upper() == "REHBER_TEKRAR":
            bekleyenler.append(
                {
                    "sinav_turu": (c.get("sinav_turu") or "LGS").strip().upper(),
                    "ders_adi": (c.get("ders_adi") or "").strip(),
                    "konu_adi": (c.get("konu_adi") or "").strip(),
                    "test_no": int(c.get("test_no") or 1),
                    "baslik": c.get("baslik") or f"{c.get('ders_adi')} — {c.get('konu_adi')} (Test {int(c.get('test_no') or 1)})",
                    "tarih": c.get("tarih") or "",
                }
            )
    return bekleyenler


@ogrenci_portali_bp.route("/ogrenci-panel", methods=["GET"])
def ogrenci_panel_sayfasi():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    ogrenci_ozet = ogrenci_ozet_bilgisi_getir(ogrenci_id)
    ogrenci_turu = (ogrenci_ozet.get("ogrenci_turu") if ogrenci_ozet else None) or ogrenci_turunu_getir(ogrenci_id) or "LGS"
    analiz = ogrenci_profil_analizi_olustur(ogrenci_id)
    cozum_gecmisi = ogrenci_cozumlerini_getir(ogrenci_id)
    kronik_test_plani, tamamlanan_konu_plani, soru_takip_arsiv = eksik_ve_tamamlanan_konulari_planla(
        ogrenci_id=ogrenci_id,
        ogrenci_turu=ogrenci_turu,
        analiz=analiz,
        cozum_gecmisi=cozum_gecmisi,
    )

    hazir_denemeler = hazir_deneme_pdflerini_listele(sinav_turu=ogrenci_turu)
    sistem_denemeleri = deneme_tanimlarini_getir(ogrenci_turu=ogrenci_turu)
    meb_sinav_havuzu = meb_havuz_sinavlarini_listele(ogrenci_turu=ogrenci_turu)
    ek_deneme_kayitlari = _ek_deneme_cozum_kayitlari(ogrenci_id, analiz)
    cozulen_deneme_ozet = deneme_cozumlerini_esle_ve_isaretle(
        cozum_gecmisi=cozum_gecmisi,
        hazir_denemeler=hazir_denemeler,
        meb_sinav_havuzu=meb_sinav_havuzu,
        sistem_denemeleri=sistem_denemeleri,
        ek_deneme_kayitlari=ek_deneme_kayitlari,
    )
    meb_sinav_ozet = meb_havuz_ozeti(ogrenci_turu=ogrenci_turu)
    tum_konu_katalogu, toplam_ders_sayisi, toplam_konu_sayisi = _tum_konu_katalogu_hazirla()
    gonderilen_kitapciklar = ogrenci_kitapciklarini_getir(ogrenci_id, sadece_gonderilen=True)
    deneme_cozum_baslik_map = {
        _takip_norm_tr(c.get("baslik") or ""): c
        for c in cozum_gecmisi
        if (c.get("cozum_turu") or "").upper() == "DENEME" and c.get("baslik")
    }
    for kt in gonderilen_kitapciklar:
        if kt.get("durum") != "COZULDU":
            eslesen_kt = deneme_cozum_baslik_map.get(_takip_norm_tr(kt.get("baslik") or ""))
            if eslesen_kt:
                kt["durum"] = "COZULDU"
                kt["basari_yuzde"] = eslesen_kt.get("basari_yuzde")
    konu_cozulen_harita = konu_cozulen_harita_hazirla(cozum_gecmisi)

    maks_soru_say = 90.0 if ogrenci_turu == "LGS" else 120.0
    ornek_d = 65.0 if ogrenci_turu == "LGS" else (75.0 if ogrenci_turu == "YKS" else 65.0)
    ornek_y = 15.0 if ogrenci_turu == "LGS" else 16.0
    ornek_b = max(0.0, maks_soru_say - ornek_d - ornek_y)
    yanlis_orani = None
    if analiz and analiz.get("veri_var_mi"):
        son_d = (analiz.get("denemeler") or [{}])[-1]
        td = float(son_d.get("toplam_dogru") or 0.0)
        ty = float(son_d.get("toplam_yanlis") or 0.0)
        tb = float(son_d.get("toplam_bos") or 0.0)
        if (td + ty) > 0:
            ornek_d, ornek_y = td, ty
            ornek_b = tb if tb > 0 else max(0.0, maks_soru_say - td - ty)
        elif son_d.get("ana_net") is not None:
            ornek_d = max(0.0, min(maks_soru_say, float(son_d["ana_net"]) + 4.0))
            ornek_y = ornek_y
            ornek_b = max(0.0, maks_soru_say - ornek_d - ornek_y)
        yol_y = (analiz.get("yol_ozeti") or {}).get("genel_yanlis_orani")
        if yol_y is not None:
            yanlis_orani = float(yol_y)

    sinav_yanlis_kontrol = sinav_yanlis_kontrol_hesapla(
        ogrenci_turu=ogrenci_turu,
        yanlis_orani=yanlis_orani,
        ornek_dogru=ornek_d,
        ornek_yanlis=ornek_y,
        ornek_bos=ornek_b,
    )
    sinav_stres_adimlari = sinav_stres_adimlarini_getir(ogrenci_turu)
    stres_ve_yanlis_kontrol = stres_ve_yanlis_kontrol_olustur(
        sinav_yanlis_kontrol.get("yanlis_orani") or 0.0,
        ogrenci_turu=ogrenci_turu,
    )

    sinav_ders_haritasi = {
        "LGS": [{"oturum": ot, "ders": ad, "prefix": pr} for ot, ad, pr in LGS_DERSLER],
        "TYT": [{"oturum": ot, "ders": ad, "prefix": pr} for ot, ad, pr in YKS_TYT_FORM_DERSLERI],
        "AYT_SAY": [{"oturum": ot, "ders": ad, "prefix": pr} for ot, ad, pr in YKS_AYT_FORM_DERSLERI["SAY"]],
        "AYT_EA": [{"oturum": ot, "ders": ad, "prefix": pr} for ot, ad, pr in YKS_AYT_FORM_DERSLERI["EA"]],
        "AYT_SOZ": [{"oturum": ot, "ders": ad, "prefix": pr} for ot, ad, pr in YKS_AYT_FORM_DERSLERI["SÖZ"]],
        "SDS": [{"oturum": ot, "ders": ad, "prefix": pr} for ot, ad, pr in SDS_FORM_DERSLERI],
    }

    kariyer_alan = ((analiz.get("kariyer_ozeti") or {}).get("kategori") if analiz else None) or None
    son_puan_val = None
    son_zayif_metin = None
    zayif_gecmis_list = []
    if analiz and analiz.get("veri_var_mi"):
        denemeler_lst = analiz.get("denemeler") or []
        if denemeler_lst:
            son_puan_val = denemeler_lst[-1].get("puan")
            son_zayif_metin = denemeler_lst[-1].get("zayif_dersler")
        zayif_gecmis_list = [str(dm.get("zayif_dersler") or "").strip() for dm in denemeler_lst if dm.get("zayif_dersler")]
    konu_eksik_list = konu_eksiklerini_getir(ogrenci_id, sadece_eksik=True) if ogrenci_id else []
    kisisel_program = kisisel_program_olustur(
        alan=kariyer_alan,
        ogrenci_turu=ogrenci_turu,
        puan=son_puan_val,
        zayif_dersler=son_zayif_metin,
        konu_eksikleri=konu_eksik_list,
        yanlis_orani=yanlis_orani,
        ornek_dogru=ornek_d,
        ornek_yanlis=ornek_y,
        ornek_bos=ornek_b,
        zayif_gecmisi=zayif_gecmis_list,
        ders_trendleri=(analiz.get("ders_trendleri") or []) if analiz else [],
        analiz=analiz,
    )

    cozulen_eksik_testler = cozulen_eksik_testler_arsivi_hazirla(cozum_gecmisi, ogrenci_turu=ogrenci_turu)
    rehber_bekleyen_tekrarlar = rehber_bekleyen_tekrar_gorevlerini_getir(cozum_gecmisi)
    interaktif_grafik = interaktif_cozum_grafik_hazirla(cozum_gecmisi)
    interaktif_analiz = ogrenci_interaktif_analiz_ozeti_hazirla(
        cozum_gecmisi=cozum_gecmisi,
        kronik_test_plani=kronik_test_plani,
        tamamlanan_konu_plani=tamamlanan_konu_plani,
        soru_takip_arsiv=soru_takip_arsiv,
        interaktif_grafik=interaktif_grafik,
    )
    return render_template(
        "ogrenci_panel.html",
        ogrenci_id=ogrenci_id,
        ogrenci=ogrenci_ozet,
        ogrenci_turu=ogrenci_turu,
        analiz=analiz,
        kisisel_program=kisisel_program,
        kronik_test_plani=kronik_test_plani,
        tamamlanan_konu_plani=tamamlanan_konu_plani,
        cozulen_eksik_testler=cozulen_eksik_testler,
        internet_havuz_ozet=internet_havuzu_ozeti(),
        cozum_gecmisi=cozum_gecmisi,
        interaktif_grafik=interaktif_grafik,
        interaktif_analiz=interaktif_analiz,
        hazir_denemeler=hazir_denemeler,
        meb_sinav_havuzu=meb_sinav_havuzu,
        meb_sinav_ozet=meb_sinav_ozet,
        meb_kademe_tanimlari=KADEME_TANIMLARI,
        sistem_denemeleri=sistem_denemeleri,
        tum_konu_katalogu=tum_konu_katalogu,
        toplam_ders_sayisi=toplam_ders_sayisi,
        toplam_konu_sayisi=toplam_konu_sayisi,
        test_seviyeleri=TEST_SEVIYE_ADLARI,
        gonderilen_kitapciklar=gonderilen_kitapciklar,
        rehber_bekleyen_tekrarlar=rehber_bekleyen_tekrarlar,
        konu_cozulen_harita=konu_cozulen_harita,
        cozulen_deneme_ozet=cozulen_deneme_ozet,
        soru_takip_arsiv=soru_takip_arsiv,
        sinav_ders_haritasi=sinav_ders_haritasi,
        mental_ozet=mental_havuz_ozeti(),
        fetih_ozet=fetih_havuz_ozeti(),
        fetih_ulkeleri=FETIH_ULKELERI,
        fetih_dekor=FETIH_DUNYA_DEKOR,
        sinav_stres_adimlari=sinav_stres_adimlari,
        sinav_yanlis_kontrol=sinav_yanlis_kontrol,
        stres_ve_yanlis_kontrol=stres_ve_yanlis_kontrol,
        lgs_stres_adimlari=sinav_stres_adimlari if ogrenci_turu == "LGS" else [],
        lgs_yanlis_kontrol=sinav_yanlis_kontrol if ogrenci_turu == "LGS" else None,
        ogretmenler=ogretmenleri_listele(ogrenci_turu=ogrenci_turu),
        ogretmen_odevleri=ogretmen_odevlerini_getir(ogrenci_id=ogrenci_id),
        ogretmen_mesajlari=ogretmen_mesajlarini_getir(ogrenci_id=ogrenci_id),
    )


@ogrenci_portali_bp.route("/ogrenci-odev-tamamla/<int:odev_id>", methods=["POST"])
def ogrenci_odev_tamamla_route(odev_id):
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    if ogrenci_odev_tamamla(odev_id, ogrenci_id):
        flash("✅ Öğretmen ödevi tamamlandı olarak işaretlendi.")
    else:
        flash("⚠️ Ödev güncellenemedi.")
    return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))


@ogrenci_portali_bp.route("/ogrenci-ogretmen-mesaj-gonder", methods=["POST"])
def ogrenci_ogretmen_mesaj_gonder():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    raw_tid = request.form.get("ogretmen_id") or ""
    if not raw_tid.isdigit():
        flash("⚠️ Lütfen soruyu göndereceğiniz öğretmeni seçin.")
        return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))

    ogretmen = ogretmen_bilgisi_getir(int(raw_tid))
    if not ogretmen or not ogretmen_ogrenci_yetkili_mi(ogretmen, ogrenci_id):
        flash("⚠️ Seçilen öğretmene mesaj gönderme yetkiniz bulunmuyor.")
        return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))

    try:
        g_ad, g_mime, g_veri = _gorsel_dosyasini_dogrula(request.files.get("soru_gorseli"))
        mesaj_metni_v = (request.form.get("mesaj_metni") or "").strip()
        if not mesaj_metni_v and g_ad:
            mesaj_metni_v = "Soru görseli ektedir."
        ogretmen_mesaji_kaydet(
            ogretmen_id=ogretmen["ogretmen_id"],
            ogrenci_id=ogrenci_id,
            gonderen_rol="OGRENCI",
            ders_adi=request.form.get("ders_adi") or ogretmen["brans"],
            baslik=(request.form.get("baslik") or "").strip() or "Anlamadığım Soru",
            mesaj_metni=mesaj_metni_v,
            gorsel_adi=g_ad,
            gorsel_mime=g_mime,
            gorsel_bytes=g_veri,
        )
        flash(f"📨 Sorunuz {ogretmen['ad_soyad']} öğretmeninizin panosuna iletildi.")
    except Exception as e:
        flash(f"⚠️ {e}")
    return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi") + "#panel_ogretmen_mesaj_karti")


@ogrenci_portali_bp.route("/ogrenci-karne-yukle", methods=["POST"])
def ogrenci_karne_yukle():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    kayitli_tur = (ogrenci_turunu_getir(ogrenci_id) or "").strip().upper()
    try:
        score_id, konu_kayitlari, sinav_tur_u, hata_msg = formdan_deneme_sonucu_kaydet(
            ogrenci_id=ogrenci_id,
            form=request.form,
            kayitli_tur=kayitli_tur,
        )
        if hata_msg:
            flash(f"⚠️ {hata_msg}")
        elif konu_kayitlari:
            flash(
                f"✅ {sinav_tur_u} karne sonucun ve {len(konu_kayitlari)} eksik konu analizin "
                f"deneme listene eklendi! Grafiklerin ve telafi testlerin güncellendi."
            )
        else:
            flash(
                f"✅ {sinav_tur_u} karne sonucun deneme listene eklendi! Gelişim grafiğin güncellendi."
            )
    except Exception as e:
        flash(f"⚠️ Karne kaydedilirken hata oluştu: {e}")

    return redirect(url_for("ogrenci_portali_bp.ogrenci_panel_sayfasi"))


@ogrenci_portali_bp.route("/api/ogrenci-mental-sorular", methods=["GET"])
def api_ogrenci_mental_sorular():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return jsonify({"ok": False, "hata": "Öğrenci oturumu bulunamadı."}), 401

    raw_adet = request.args.get("adet", "20")
    adet = max(20, int(raw_adet) if str(raw_adet).isdigit() else 20)
    kategori = (request.args.get("kategori") or "").strip() or None
    oz = mental_havuz_ozeti()
    sorular = rastgele_mental_tur_sec(adet=adet, kategori=kategori)
    return jsonify({
        "ok": True,
        "toplam_havuz": oz["toplam_soru"],
        "sorular": sorular,
    })


@ogrenci_portali_bp.route("/api/ogrenci-fetih-sorular", methods=["GET"])
def api_ogrenci_fetih_sorular():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return jsonify({"ok": False, "hata": "Öğrenci oturumu bulunamadı."}), 401

    raw_adet = request.args.get("adet", "40")
    adet = max(20, int(raw_adet) if str(raw_adet).isdigit() else 40)
    kategori = (request.args.get("kategori") or "").strip() or None
    oz = fetih_havuz_ozeti()
    sorular = rastgele_fetih_sorulari(adet=adet, kategori=kategori)
    return jsonify({
        "ok": True,
        "havuz_toplam": oz["toplam_soru"],
        "ulke_sayisi": oz["toplam_ulke"],
        "sorular": sorular,
    })


@ogrenci_portali_bp.route("/api/ogrenci-soru-cevap-kilitle", methods=["POST"])
def api_ogrenci_soru_cevap_kilitle():
    """Tüm test ve denemelerde öğrencinin ilk tıkladığı cevabı sunucuda kilitler."""
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return jsonify({"ok": False, "hata": "Öğrenci oturumu bulunamadı."}), 401

    veri = request.get_json(silent=True) or {}
    paket_anahtar = str(veri.get("paket_anahtar") or "").strip()
    soru_no = str(veri.get("soru_no") or "").strip()
    secim = str(veri.get("secim") or "").strip().upper()
    if not paket_anahtar or not soru_no or secim not in ("A", "B", "C", "D", "E"):
        return jsonify({"ok": False, "hata": "Geçersiz cevap kilitleme verisi."}), 400

    oid = int(ogrenci_id)
    takip_icin_kayit = None
    with _ONBELLEK_LOCK:
        in_konu = paket_anahtar in _KONU_TEST_ONBELLEK
        in_deneme = paket_anahtar in _DENEME_SERVIS_ONBELLEK
        if not in_konu and not in_deneme:
            return jsonify({"ok": False, "hata": "Aktif test oturumu bulunamadı."}), 404
        if len(_KILITLI_CEVAPLAR) > 300:
            _KILITLI_CEVAPLAR.clear()
        k_map = _KILITLI_CEVAPLAR.setdefault((oid, paket_anahtar), {})
        if soru_no in k_map:
            return jsonify({"ok": True, "kilitli_secim": k_map[soru_no], "zaten_kilitli": True})
        k_map[soru_no] = secim

        if soru_no.isdigit():
            idx = int(soru_no) - 1
            if in_konu:
                pkt_k = _KONU_TEST_ONBELLEK[paket_anahtar]
                s_list = pkt_k.get("sorular") or []
                if 0 <= idx < len(s_list):
                    meta = pkt_k.get("_meta") or {}
                    soru_kopya = dict(s_list[idx])
                    if not soru_kopya.get("ders_adi") and meta.get("ders_adi"):
                        soru_kopya["ders_adi"] = meta["ders_adi"]
                    if not soru_kopya.get("konu_adi") and meta.get("konu_adi"):
                        soru_kopya["konu_adi"] = meta["konu_adi"]
                    takip_icin_kayit = (
                        str(meta.get("cozum_modu") or "HIZLI_KONU"),
                        str(meta.get("sinav_turu") or "LGS"),
                        soru_kopya,
                        int(meta.get("test_no") or 1),
                        f"{soru_kopya.get('ders_adi', 'Konu')} — {soru_kopya.get('konu_adi', 'Test')} (Test {meta.get('test_no', 1)})",
                    )
            elif in_deneme:
                d_list = _DENEME_SERVIS_ONBELLEK[paket_anahtar] or []
                if 0 <= idx < len(d_list):
                    soru_kopya = dict(d_list[idx])
                    takip_icin_kayit = (
                        "OZGUN_DENEME",
                        str(soru_kopya.get("oturum") or "LGS"),
                        soru_kopya,
                        1,
                        f"İnteraktif Deneme — {soru_kopya.get('ders_adi', 'Genel')}",
                    )

    if takip_icin_kayit is not None:
        try:
            c_mod, c_tur, s_obj, t_n, k_et = takip_icin_kayit
            ogrenci_soru_anlik_cozuldu_isaretle(
                ogrenci_id=oid,
                cozum_modu=c_mod,
                sinav_turu=c_tur,
                soru_bilgi=s_obj,
                secim=secim,
                test_no=t_n,
                kaynak_etiket=k_et,
            )
        except Exception:
            pass

    return jsonify({"ok": True, "kilitli_secim": secim, "zaten_kilitli": False})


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


def _sure_bilgisi_coz(form_data) -> tuple[int | None, str | None, bool]:
    raw_sn = str(form_data.get("harcanan_sure_sn") or "").strip()
    sure_bitti = str(form_data.get("sure_bitti") or "").strip() == "1"
    if not raw_sn.isdigit():
        return None, None, sure_bitti
    sn = max(0, int(raw_sn))
    if sn <= 0:
        return None, None, sure_bitti
    dk, kalan_sn = divmod(sn, 60)
    saat, kalan_dk = divmod(dk, 60)
    if saat > 0:
        metin = f"{saat} sa {kalan_dk} dk {kalan_sn} sn"
    elif dk > 0:
        metin = f"{dk} dk {kalan_sn} sn"
    else:
        metin = f"{kalan_sn} sn"
    return sn, metin, sure_bitti


def _sorulari_degerlendir_ve_kaydet(
    ogrenci_id: int,
    sinav_turu: str,
    baslik: str,
    sorular: list[dict],
    form_data,
    cozum_modu: str = "OZGUN_DENEME",
    kilitli_cevaplar: dict[str, str] | None = None,
    test_no: int = 1,
    kayitli_denemelere_ekle: bool | None = None,
):
    tur = sinav_turu.upper()
    yanlis_katsayi = 3.0 if tur == "LGS" else 4.0
    harcanan_sn, harcanan_metin, sure_bitti = _sure_bilgisi_coz(form_data)

    ders_dy: dict[tuple[str, str], list[int]] = {}
    konu_dy: dict[tuple[str, str, str], list[int]] = {}
    detay_listesi = []
    top_d = top_y = top_b = 0

    for idx, s in enumerate(sorular, start=1):
        s_no = s.get("soru_no") or idx
        secim = _gecerli_secim_ve_kilit_uygula(form_data, s_no, kilitli_cevaplar)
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
                "ot": oturum,
                "soru_no": s_no,
                "ders_adi": ders,
                "konu_adi": konu,
                "soru": s.get("soru", ""),
                "siklar": s.get("siklar", {}),
                "ogrenci_cevap": secim or "BOŞ",
                "dogru_cevap": dogru_sik,
                "durum": durum,
                "aciklama": s.get("aciklama", ""),
                "zorluk": s.get("zorluk", 2),
                "soru_hash": s.get("soru_hash") or soru_imzasi_uret(s.get("soru", "")),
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
    elif tur in ("TYT", "SDS"):
        olcek_net = total_net if toplam_soru >= 100 else max(0.0, min(120.0, (total_net / max(1, toplam_soru)) * 120.0))
        puan = _tyt_ham_puan_hesapla(olcek_net)
        efektif_tur = "ARA" if tur == "SDS" else ogrenci_turunu_getir(ogrenci_id)
        dilim = _yks_puan_ten_dilim(puan, ogrenci_turu=efektif_tur)
    else:
        puan = round(max(100.0, min(500.0, 100.0 + (max(0.0, total_net) / max(1, toplam_soru)) * 400.0)), 2)
        dilim = _yks_puan_ten_dilim(puan, ogrenci_turu=ogrenci_turunu_getir(ogrenci_id))

    # Özgün Deneme çözümleri Kayıtlı Denemeler (exam_scores) listesine karışmaz;
    # kendi interaktif deneme/geçmiş bölümüne (`ogrenci_cozum_kaydet`) gider.
    mod_u = str(cozum_modu or "").strip().upper()
    if kayitli_denemelere_ekle is None:
        kayitliya_yaz = mod_u != "OZGUN_DENEME"
    else:
        kayitliya_yaz = bool(kayitli_denemelere_ekle)

    score_id = None
    if kayitliya_yaz:
        score_id = exam_score_kaydet(
            ogrenci_id=ogrenci_id,
            sinav_turu=tur,
            deneme_adi=f"{baslik} (Öğrenci Çözümü)",
            tyt_net=total_net if tur in ("TYT", "SDS") else None,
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
            optik_detay_json=json.dumps(detay_listesi, ensure_ascii=False),
            ders_bos_haritasi=ders_bos_haritasi,
        )

    ogrenci_cozum_kaydet(
        ogrenci_id=ogrenci_id,
        cozum_turu="DENEME",
        baslik=baslik,
        sinav_turu=tur,
        test_no=int(test_no or 1),
        toplam_soru=toplam_soru,
        dogru=top_d,
        yanlis=top_y,
        bos=top_b,
        net=total_net,
        basari_yuzde=basari_yuzde,
        puan=puan,
        dilim=dilim,
        score_id=score_id,
        cozum_modu=cozum_modu,
    )
    try:
        ogrenci_soru_takip_kaydet(
            ogrenci_id=ogrenci_id,
            cozum_modu=cozum_modu,
            sinav_turu=tur,
            sorular_ve_cevaplar=detay_listesi,
            kaynak_etiket=baslik,
        )
    except Exception:
        pass

    yanlis_detaylar = [d for d in detay_listesi if d.get("durum") == "YANLIS"]
    if yanlis_detaylar:
        yanlis_havuzuna_ekle(ogrenci_id, score_id, tur, baslik, yanlis_detaylar)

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
        "harcanan_sure_sn": harcanan_sn,
        "harcanan_sure_metin": harcanan_metin,
        "sure_bitti": sure_bitti,
        "ders_sonuclari": ders_sonuclari,
        "eksik_konular": eksik_konular,
        "detaylar": detay_listesi,
        "grafik": _sonuc_grafik_verisi_hazirla(toplam_soru, top_d, top_y, top_b, ders_sonuclari),
    }


@ogrenci_portali_bp.route("/ogrenci-kitapcik-coz/<int:kitapcik_id>", methods=["GET", "POST"])
def ogrenci_kitapcik_coz_sayfasi(kitapcik_id):
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    kitapcik = kitapcik_detay_getir(kitapcik_id)
    if not kitapcik or int(kitapcik["ogrenci_id"]) != int(ogrenci_id):
        return "Kitapçık bulunamadı.", 404

    tur = kitapcik["sinav_turu"]
    baslik = kitapcik["baslik"]
    ham_sorular = [
        {**s, "soru_no": s.get("soru_no") or idx}
        for idx, s in enumerate(kitapcik["sorular"], 1)
    ]
    test_kimlik = ("KITAPCIK", int(kitapcik_id))
    sonuc = None
    kilitli_cevaplar: dict[str, str] = {}
    paket_anahtar = ""

    if request.method == "POST":
        paket_anahtar = (request.form.get("paket_anahtar") or "").strip()
        with _ONBELLEK_LOCK:
            kayitli_sorular = _DENEME_SERVIS_ONBELLEK.pop(paket_anahtar, None)
        kilitli_cevaplar = _kilitli_cevaplari_al_ve_temizle(ogrenci_id, paket_anahtar, test_kimlik)
        sorular = kayitli_sorular if kayitli_sorular is not None else ham_sorular

        yanlis_katsayi = 3.0 if tur == "LGS" else 4.0
        ders_dy: dict[tuple[str, str], list[int]] = {}
        detay_listesi = []
        eksik_konular = []
        ders_sonuclari = []
        top_d = top_y = top_b = 0

        for idx, s in enumerate(sorular, 1):
            s_no = s.get("soru_no") or idx
            secim = _gecerli_secim_ve_kilit_uygula(request.form, s_no, kilitli_cevaplar)
            dogru_sik = (s.get("dogru") or "A").strip().upper()
            oturum = (s.get("oturum") or tur).strip().upper()
            ders = s.get("ders_adi") or "Genel"
            konu = s.get("konu_adi") or ders
            ders_dy.setdefault((oturum, ders), [0, 0, 0])

            if not secim or secim == "BOS":
                durum = "BOS"
                top_b += 1
                ders_dy[(oturum, ders)][2] += 1
            elif secim == dogru_sik:
                durum = "DOGRU"
                top_d += 1
                ders_dy[(oturum, ders)][0] += 1
            else:
                durum = "YANLIS"
                top_y += 1
                ders_dy[(oturum, ders)][1] += 1
                eksik_konular.append({"ders_adi": ders, "konu_adi": konu, "dogru": 0, "yanlis": 1, "bos": 0})

            detay_listesi.append(
                {
                    "ot": oturum,
                    "soru_no": s_no,
                    "ders_adi": ders,
                    "konu_adi": konu,
                    "soru": s.get("soru", ""),
                    "siklar": s.get("siklar", {}),
                    "ogrenci_cevap": secim or "BOŞ",
                    "dogru_cevap": dogru_sik,
                    "durum": durum,
                    "aciklama": s.get("aciklama", ""),
                    "soru_hash": s.get("soru_hash") or soru_imzasi_uret(s.get("soru", "")),
                }
            )

        for (oturum, ders), (d_s, y_s, b_s) in ders_dy.items():
            ders_sonuclari.append(
                {
                    "oturum": oturum,
                    "ders_adi": ders,
                    "dogru": d_s,
                    "yanlis": y_s,
                    "bos": b_s,
                    "net": round(d_s - (y_s / yanlis_katsayi), 2),
                }
            )

        toplam_soru = len(sorular)
        total_net = round(top_d - (top_y / yanlis_katsayi), 2)
        basari_yuzde = round((top_d / toplam_soru) * 100.0, 1) if toplam_soru else 0.0
        puan = round(max(100.0, min(500.0, 136.5 + (max(0.0, total_net) / max(1, toplam_soru)) * 363.5)), 2)
        dilim = _yks_puan_ten_dilim(puan, ogrenci_turu=ogrenci_turunu_getir(ogrenci_id))

        kitapcik_cozum_kaydet(kitapcik_id, ogrenci_id, top_d, top_y, top_b, total_net, basari_yuzde)
        try:
            ogrenci_soru_takip_kaydet(
                ogrenci_id=ogrenci_id,
                cozum_modu="KITAPCIK",
                sinav_turu=tur,
                sorular_ve_cevaplar=detay_listesi,
                kaynak_etiket=baslik,
            )
        except Exception:
            pass
        yanlis_tekrarlar = [d for d in detay_listesi if d["durum"] == "YANLIS"]
        if yanlis_tekrarlar:
            yanlis_havuzuna_ekle(ogrenci_id, None, tur, baslik, yanlis_tekrarlar)
        dogru_hashler = [d.get("soru_hash") for d in detay_listesi if d["durum"] == "DOGRU" and d.get("soru_hash")]
        if dogru_hashler:
            yanlis_havuzu_cozuldu_isaretle(ogrenci_id, dogru_hashler)

        ogrenci_cozum_kaydet(
            ogrenci_id=ogrenci_id,
            cozum_turu="DENEME",
            baslik=baslik,
            sinav_turu=tur,
            test_no=int(kitapcik_id),
            toplam_soru=toplam_soru,
            dogru=top_d,
            yanlis=top_y,
            bos=top_b,
            net=total_net,
            basari_yuzde=basari_yuzde,
            puan=puan,
            dilim=dilim,
        )

        harcanan_sn, harcanan_metin, sure_bitti = _sure_bilgisi_coz(request.form)
        sonuc = {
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
            "harcanan_sure_sn": harcanan_sn,
            "harcanan_sure_metin": harcanan_metin,
            "sure_bitti": sure_bitti,
            "ders_sonuclari": ders_sonuclari,
            "eksik_konular": eksik_konular,
            "detaylar": detay_listesi,
            "grafik": _sonuc_grafik_verisi_hazirla(toplam_soru, top_d, top_y, top_b, ders_sonuclari),
        }
        paket_anahtar = ""
    else:
        paket_anahtar, sorular, kilitli_cevaplar = _aktif_deneme_paket_al_veya_olustur(
            ogrenci_id,
            test_kimlik,
            lambda: ham_sorular,
        )

    ogrenci_turu = (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper()
    sure_dk = sinav_suresi_dk_hesapla(tur, len(sorular))
    onceki_cozum = None
    if not sonuc and kitapcik.get("durum") == "COZULDU":
        onceki_cozum = {
            "basari_yuzde": kitapcik.get("basari_yuzde"),
            "net": kitapcik.get("net"),
            "puan": None,
            "tarih": kitapcik.get("tarih") or "",
        }
    return render_template(
        "ogrenci_deneme_coz.html",
        ogrenci_id=ogrenci_id,
        ogrenci_turu=ogrenci_turu,
        anlik_cozum_aktif=_anlik_cozum_aktif_mi(ogrenci_turu, tur),
        baslik=baslik,
        sinav_turu=tur,
        deneme_no=None,
        paket_anahtar=paket_anahtar,
        kilitli_cevaplar=kilitli_cevaplar,
        sure_dk=sure_dk,
        pdf_url=url_for("ogrenci_portali_bp.ogrenci_kitapcik_pdf_indir", kitapcik_id=kitapcik_id),
        sorular=sorular,
        sonuc=sonuc,
        onceki_cozum=onceki_cozum,
    )


@ogrenci_portali_bp.route("/ogrenci-kitapcik-pdf/<int:kitapcik_id>")
def ogrenci_kitapcik_pdf_indir(kitapcik_id):
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    kitapcik = kitapcik_detay_getir(kitapcik_id)
    if not kitapcik or int(kitapcik["ogrenci_id"]) != int(ogrenci_id):
        return "Kitapçık bulunamadı.", 404

    ogrenci_ozet = ogrenci_ozet_bilgisi_getir(ogrenci_id)
    ad_soyad = (ogrenci_ozet.get("ad_soyad") if ogrenci_ozet else None) or f"Öğrenci #{ogrenci_id}"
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


@ogrenci_portali_bp.route("/ogrenci-deneme-coz/<sinav_turu>/<int:deneme_no>", methods=["GET", "POST"])
def ogrenci_deneme_coz_sayfasi(sinav_turu, deneme_no):
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    tur = (sinav_turu or "LGS").strip().upper()
    if tur == "ARA":
        tur = "SDS"
    if tur not in ("LGS", "TYT", "AYT", "SDS") or not (1 <= deneme_no <= 10):
        return "Geçersiz deneme numarası.", 400

    ogrenci_turu = (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper()
    if ogrenci_turu == "LGS" and tur != "LGS":
        return "LGS öğrencisi yalnızca LGS denemelerini çözebilir.", 403
    if ogrenci_turu in ("YKS", "ARA") and tur == "LGS":
        return "YKS ve Ara Sınıf öğrencileri LGS denemesi çözemez.", 403

    ham_sorular = _deneme_sorularini_getir(tur, deneme_no)
    kademe_ad = "Ara Sınıf (9–12) SDS" if tur == "SDS" else tur
    baslik = f"{kademe_ad} Özgün Deneme #{deneme_no}"
    test_kimlik = ("OZGUN_DENEME", tur, int(deneme_no))
    sonuc = None
    kilitli_cevaplar: dict[str, str] = {}

    if request.method == "POST":
        paket_anahtar = (request.form.get("paket_anahtar") or "").strip()
        with _ONBELLEK_LOCK:
            kayitli_sorular = _DENEME_SERVIS_ONBELLEK.pop(paket_anahtar, None)
        kilitli_cevaplar = _kilitli_cevaplari_al_ve_temizle(ogrenci_id, paket_anahtar, test_kimlik)
        sorular = kayitli_sorular if kayitli_sorular is not None else ham_sorular
        sonuc = _sorulari_degerlendir_ve_kaydet(
            ogrenci_id,
            tur,
            baslik,
            sorular,
            request.form,
            cozum_modu="OZGUN_DENEME",
            kilitli_cevaplar=kilitli_cevaplar,
            test_no=deneme_no,
        )
        paket_anahtar = ""
    else:
        def _ozgun_uret():
            s_list = deneme_sorularini_tekrarsiz_uyarla(ogrenci_id, "OZGUN_DENEME", tur, ham_sorular)
            oturum_gorulen_sorulari_ekle(ogrenci_id, s_list)
            return s_list

        paket_anahtar, sorular, kilitli_cevaplar = _aktif_deneme_paket_al_veya_olustur(
            ogrenci_id, test_kimlik, _ozgun_uret
        )

    sure_dk = SINAV_SURE_DK.get(tur, sinav_suresi_dk_hesapla(tur, len(sorular)))
    onceki_cozum = None
    if not sonuc:
        gec_den = [{"sinav_turu": tur, "deneme_no": int(deneme_no), "baslik": baslik}]
        deneme_cozumlerini_esle_ve_isaretle(
            ogrenci_cozumlerini_getir(ogrenci_id),
            hazir_denemeler=gec_den,
            ek_deneme_kayitlari=_ek_deneme_cozum_kayitlari(ogrenci_id),
        )
        if gec_den[0].get("cozuldu"):
            onceki_cozum = gec_den[0].get("cozum_ozet") or {}
    return render_template(
        "ogrenci_deneme_coz.html",
        ogrenci_id=ogrenci_id,
        ogrenci_turu=ogrenci_turu,
        anlik_cozum_aktif=_anlik_cozum_aktif_mi(ogrenci_turu, tur),
        baslik=baslik,
        sinav_turu=tur,
        deneme_no=deneme_no,
        paket_anahtar=paket_anahtar,
        kilitli_cevaplar=kilitli_cevaplar,
        sure_dk=sure_dk,
        pdf_url=f"/deneme-arsivi/pdf/{tur}/{deneme_no}",
        sorular=sorular,
        sonuc=sonuc,
        onceki_cozum=onceki_cozum,
        meb_kaynak_bilgi="MEB & Kazanım Havuzundan Güncel",
    )


@ogrenci_portali_bp.route("/ogrenci-meb-deneme-coz/<int:meb_sinav_id>", methods=["GET", "POST"])
def ogrenci_meb_deneme_coz_sayfasi(meb_sinav_id):
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    meta, ham_sorular = meb_havuz_sinav_detay_getir(meb_sinav_id)
    if not meta or not ham_sorular:
        return "MEB havuz sınavı bulunamadı.", 404

    ogrenci_turu = (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper()
    izinli_kademeler = _ogrenci_turune_uygun_kademeler(ogrenci_turu)
    if izinli_kademeler is not None and meta.get("kademe") not in izinli_kademeler:
        return "Bu sınav sizin sınıf kademenizde yer almıyor.", 403

    tur = (meta.get("sinav_turu") or "LGS").strip().upper()
    if tur not in ("LGS", "TYT", "AYT", "SDS"):
        tur = "LGS"
    baslik = meta.get("baslik") or f"MEB Güncel Sınav #{meb_sinav_id}"
    test_kimlik = ("MEB_DENEME", int(meb_sinav_id))
    sonuc = None
    kilitli_cevaplar: dict[str, str] = {}

    if request.method == "POST":
        paket_anahtar = (request.form.get("paket_anahtar") or "").strip()
        with _ONBELLEK_LOCK:
            kayitli_sorular = _DENEME_SERVIS_ONBELLEK.pop(paket_anahtar, None)
        kilitli_cevaplar = _kilitli_cevaplari_al_ve_temizle(ogrenci_id, paket_anahtar, test_kimlik)
        sorular = kayitli_sorular if kayitli_sorular is not None else ham_sorular
        sonuc = _sorulari_degerlendir_ve_kaydet(
            ogrenci_id,
            tur,
            baslik,
            sorular,
            request.form,
            cozum_modu="MEB_DENEME",
            kilitli_cevaplar=kilitli_cevaplar,
            test_no=meb_sinav_id,
        )
        paket_anahtar = ""
    else:
        def _meb_uret():
            s_list = deneme_sorularini_tekrarsiz_uyarla(ogrenci_id, "MEB_DENEME", tur, ham_sorular)
            oturum_gorulen_sorulari_ekle(ogrenci_id, s_list)
            return s_list

        paket_anahtar, sorular, kilitli_cevaplar = _aktif_deneme_paket_al_veya_olustur(
            ogrenci_id, test_kimlik, _meb_uret
        )

    sure_dk = int(meta.get("sure_dk") or sinav_suresi_dk_hesapla(meta.get("kademe") or tur, len(sorular)))
    onceki_cozum = None
    if not sonuc:
        gec_meb = [{"sinav_id": int(meb_sinav_id), "sinav_turu": tur, "kademe": meta.get("kademe"), "baslik": baslik}]
        deneme_cozumlerini_esle_ve_isaretle(
            ogrenci_cozumlerini_getir(ogrenci_id),
            meb_sinav_havuzu=gec_meb,
            ek_deneme_kayitlari=_ek_deneme_cozum_kayitlari(ogrenci_id),
        )
        if gec_meb[0].get("cozuldu"):
            onceki_cozum = gec_meb[0].get("cozum_ozet") or {}
    return render_template(
        "ogrenci_deneme_coz.html",
        ogrenci_id=ogrenci_id,
        ogrenci_turu=ogrenci_turu,
        anlik_cozum_aktif=_anlik_cozum_aktif_mi(ogrenci_turu, tur),
        baslik=baslik,
        sinav_turu=tur,
        deneme_no=None,
        paket_anahtar=paket_anahtar,
        kilitli_cevaplar=kilitli_cevaplar,
        sure_dk=sure_dk,
        pdf_url=None,
        sorular=sorular,
        sonuc=sonuc,
        onceki_cozum=onceki_cozum,
        meb_kaynak_bilgi=f"{meta.get('sinif_etiketi', tur)} • {meta.get('kaynak_ad', 'MEB')}",
    )


@ogrenci_portali_bp.route("/api/meb-sinav-havuzu/liste", methods=["GET"])
def api_meb_sinav_havuzu_liste():
    ogrenci_id = _aktif_ogrenci_portal_id()
    rehber = getattr(g, "aktif_rehber", None)
    if not ogrenci_id and not rehber:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401

    kademe = (request.args.get("kademe") or "").strip().upper() or None
    tur = (
        (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper()
        if ogrenci_id
        else ((request.args.get("sinav_turu") or "").strip().upper() or None)
    )
    izinli = _ogrenci_turune_uygun_kademeler(tur)
    if kademe and izinli is not None and kademe not in izinli:
        kademe = None
    sinavlar = meb_havuz_sinavlarini_listele(ogrenci_turu=tur, kademe_filtre=kademe)
    if ogrenci_id:
        deneme_cozumlerini_esle_ve_isaretle(
            ogrenci_cozumlerini_getir(ogrenci_id),
            meb_sinav_havuzu=sinavlar,
            ek_deneme_kayitlari=_ek_deneme_cozum_kayitlari(ogrenci_id),
        )
    return jsonify({"ok": True, "sinavlar": sinavlar, "ozet": meb_havuz_ozeti(ogrenci_turu=tur)})


@ogrenci_portali_bp.route("/api/meb-sinav-havuzu/cek", methods=["POST"])
def api_meb_sinav_havuzu_cek():
    ogrenci_id = _aktif_ogrenci_portal_id()
    rehber = getattr(g, "aktif_rehber", None)
    if not ogrenci_id and not rehber:
        return jsonify({"ok": False, "hata": "Oturum bulunamadı."}), 401

    veri = request.get_json(silent=True) or {}
    web_tara = bool(veri.get("web_tara", True))
    soru_sonuc = internetten_soru_topla() if web_tara else {}
    sinav_sonuc = meb_sinavlari_cek_ve_havuzu_guncelle(web_tara=web_tara, zorla=True, max_pdf=4)
    tur = (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper() if ogrenci_id else None
    sinavlar = meb_havuz_sinavlarini_listele(ogrenci_turu=tur)
    if ogrenci_id:
        deneme_cozumlerini_esle_ve_isaretle(
            ogrenci_cozumlerini_getir(ogrenci_id),
            meb_sinav_havuzu=sinavlar,
            ek_deneme_kayitlari=_ek_deneme_cozum_kayitlari(ogrenci_id),
        )
    return jsonify(
        {
            "ok": True,
            "cekilen_pdf": sinav_sonuc.get("cekilen_pdf", 0),
            "eklenen_sinav": sinav_sonuc.get("eklenen_sinav", 0),
            "eklenen_soru": sinav_sonuc.get("eklenen_soru", 0) + int(soru_sonuc.get("toplam_eklenen") or 0),
            "ozet": meb_havuz_ozeti(ogrenci_turu=tur),
            "sinavlar": sinavlar,
        }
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
    test_kimlik = ("SISTEM_DENEME", int(deneme_id))
    sonuc = None
    kilitli_cevaplar: dict[str, str] = {}
    paket_anahtar = ""

    if request.method == "POST":
        paket_anahtar = (request.form.get("paket_anahtar") or "").strip()
        with _ONBELLEK_LOCK:
            kayitli_sorular = _DENEME_SERVIS_ONBELLEK.pop(paket_anahtar, None)
        kilitli_cevaplar = _kilitli_cevaplari_al_ve_temizle(ogrenci_id, paket_anahtar, test_kimlik)
        sorular = kayitli_sorular if kayitli_sorular is not None else sorular
        sonuc = _sorulari_degerlendir_ve_kaydet(
            ogrenci_id,
            tur,
            baslik,
            sorular,
            request.form,
            cozum_modu="SISTEM_DENEME",
            kilitli_cevaplar=kilitli_cevaplar,
            test_no=deneme_id,
        )
        paket_anahtar = ""
    else:
        def _sistem_uret():
            oturum_gorulen_sorulari_ekle(ogrenci_id, sorular)
            return sorular

        paket_anahtar, sorular, kilitli_cevaplar = _aktif_deneme_paket_al_veya_olustur(
            ogrenci_id, test_kimlik, _sistem_uret
        )

    ogrenci_turu = (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper()
    sure_dk = sinav_suresi_dk_hesapla(tur, len(sorular))
    onceki_cozum = None
    if not sonuc:
        gec_sis = [{"deneme_id": int(deneme_id), "sinav_turu": tur, "deneme_adi": baslik}]
        deneme_cozumlerini_esle_ve_isaretle(
            ogrenci_cozumlerini_getir(ogrenci_id),
            sistem_denemeleri=gec_sis,
            ek_deneme_kayitlari=_ek_deneme_cozum_kayitlari(ogrenci_id),
        )
        if gec_sis[0].get("cozuldu"):
            onceki_cozum = gec_sis[0].get("cozum_ozet") or {}
    return render_template(
        "ogrenci_deneme_coz.html",
        ogrenci_id=ogrenci_id,
        ogrenci_turu=ogrenci_turu,
        anlik_cozum_aktif=_anlik_cozum_aktif_mi(ogrenci_turu, tur),
        baslik=baslik,
        sinav_turu=tur,
        deneme_no=None,
        paket_anahtar=paket_anahtar,
        kilitli_cevaplar=kilitli_cevaplar,
        sure_dk=sure_dk,
        pdf_url=None,
        sorular=sorular,
        sonuc=sonuc,
        onceki_cozum=onceki_cozum,
    )


def _testi_en_az_hedefe_tamamla(
    baslangic_sorulari: list[dict],
    ders_adi: str,
    konu_adi: str,
    sinav_turu: str,
    test_no: int,
    ogrenci_id: int | None,
    havuz_modu: str,
    haric_hashler: set[str],
    hedef_adet: int = 20,
    meb_oncelikli: bool = True,
) -> tuple[dict, list[dict]]:
    """
    Eksik giderme dahil tüm test kategorilerinde tek test içinde en az `hedef_adet` (20)
    benzersiz soru bulunmasını garanti eder; eksik kalan kontenjanı öncelikle MEB havuzundan,
    ardından tekrarsız konu paketinden doldurur.
    """
    from ogrenci_soru_takip import soru_saf_govde_hashi

    hedef = max(20, int(hedef_adet or 20))
    secilen: list[dict] = []
    gorulen_h = set(haric_hashler or set())
    for s in baslangic_sorulari or []:
        kopya = dict(s)
        met = str(kopya.get("soru") or "")
        if not met or sablon_dolgu_soru_mu(met):
            continue
        sh = str(kopya.get("soru_hash") or soru_imzasi_uret(met)).strip()
        ch = str(kopya.get("cekirdek_hash") or "").strip()
        saf_h = soru_saf_govde_hashi(met)
        if (sh and sh in gorulen_h) or (ch and ch in gorulen_h) or (saf_h and saf_h in gorulen_h):
            continue
        if sh:
            gorulen_h.add(sh)
        if ch:
            gorulen_h.add(ch)
        if saf_h:
            gorulen_h.add(saf_h)
        secilen.append(kopya)
        if len(secilen) >= hedef:
            break

    if len(secilen) < hedef:
        try:
            mebden_eksik_ders_sorulari_tamamla(
                sinav_turu=sinav_turu,
                ders_adi=ders_adi,
                konu_adi=konu_adi,
                haric_hashler=gorulen_h,
                hedef_adet=hedef - len(secilen),
                havuz_modu=havuz_modu,
            )
        except Exception:
            pass

    if meb_oncelikli and len(secilen) < hedef and havuz_modu == "eksik":
        kalan = hedef - len(secilen)
        meb_ek = meb_havuzundan_eksik_sorulari_cek(
            sinav_turu=sinav_turu,
            ders_adi=ders_adi,
            konu_adi=konu_adi,
            haric_hashler=gorulen_h,
            limit=kalan,
        )
        for ms in meb_ek:
            if len(secilen) >= hedef:
                break
            met = str(ms.get("soru") or "")
            if not met or sablon_dolgu_soru_mu(met):
                continue
            sh = str(ms.get("soru_hash") or "").strip()
            ch = str(ms.get("cekirdek_hash") or "").strip()
            saf_h = soru_saf_govde_hashi(met) if met else ""
            if (sh and sh in gorulen_h) or (ch and ch in gorulen_h) or (saf_h and saf_h in gorulen_h):
                continue
            if sh:
                gorulen_h.add(sh)
            if ch:
                gorulen_h.add(ch)
            if saf_h:
                gorulen_h.add(saf_h)
            secilen.append(dict(ms))

    paket = konu_calisma_paketi_uret(
        ders_adi=ders_adi,
        konu_adi=konu_adi,
        sinav_turu=sinav_turu,
        hedef_soru_sayisi=hedef,
        test_no=test_no,
        ogrenci_id=ogrenci_id,
        gecmisi_kaydet=False,
        tekrarsiz=True,
        havuz_modu=havuz_modu,
        ek_haric_hashler=gorulen_h,
    )

    if len(secilen) < hedef:
        for ps in paket.get("sorular", []):
            if len(secilen) >= hedef:
                break
            met = str(ps.get("soru") or "")
            if not met or sablon_dolgu_soru_mu(met):
                continue
            sh = str(ps.get("soru_hash") or "").strip()
            ch = str(ps.get("cekirdek_hash") or "").strip()
            saf_h = soru_saf_govde_hashi(met) if met else ""
            if (sh and sh in gorulen_h) or (ch and ch in gorulen_h) or (saf_h and saf_h in gorulen_h):
                continue
            if sh:
                gorulen_h.add(sh)
            if ch:
                gorulen_h.add(ch)
            if saf_h:
                gorulen_h.add(saf_h)
            secilen.append(dict(ps))

    deneme_no = 0
    while len(secilen) < hedef and deneme_no < 5:
        deneme_no += 1
        alt_test_no = ((int(test_no or 1) + deneme_no - 1) % 20) + 1
        alt_pkt = konu_calisma_paketi_uret(
            ders_adi=ders_adi,
            konu_adi=konu_adi,
            sinav_turu=sinav_turu,
            hedef_soru_sayisi=hedef,
            test_no=alt_test_no,
            ogrenci_id=ogrenci_id,
            gecmisi_kaydet=False,
            tekrarsiz=True,
            havuz_modu=havuz_modu,
            ek_haric_hashler=gorulen_h,
        )
        eklenen_bu_tur = 0
        for ps in alt_pkt.get("sorular", []):
            if len(secilen) >= hedef:
                break
            met = str(ps.get("soru") or "")
            if not met or sablon_dolgu_soru_mu(met):
                continue
            sh = str(ps.get("soru_hash") or "").strip()
            ch = str(ps.get("cekirdek_hash") or "").strip()
            saf_h = soru_saf_govde_hashi(met) if met else ""
            if (sh and sh in gorulen_h) or (ch and ch in gorulen_h) or (saf_h and saf_h in gorulen_h):
                continue
            if sh:
                gorulen_h.add(sh)
            if ch:
                gorulen_h.add(ch)
            if saf_h:
                gorulen_h.add(saf_h)
            secilen.append(dict(ps))
            eklenen_bu_tur += 1
        if eklenen_bu_tur == 0 and deneme_no >= 2:
            alt_pkt = konu_calisma_paketi_uret(
                ders_adi=ders_adi,
                konu_adi=konu_adi,
                sinav_turu=sinav_turu,
                hedef_soru_sayisi=hedef,
                test_no=alt_test_no,
                ogrenci_id=None,
                gecmisi_kaydet=False,
                tekrarsiz=False,
                havuz_modu=f"{havuz_modu}_ek{deneme_no}",
                ek_haric_hashler=gorulen_h,
            )
            for ps in alt_pkt.get("sorular", []):
                if len(secilen) >= hedef:
                    break
                met = str(ps.get("soru") or "")
                if not met or sablon_dolgu_soru_mu(met):
                    continue
                sh = str(ps.get("soru_hash") or "").strip()
                saf_h = soru_saf_govde_hashi(met) if met else ""
                if (sh and sh in gorulen_h) or (saf_h and saf_h in gorulen_h):
                    continue
                if sh:
                    gorulen_h.add(sh)
                if saf_h:
                    gorulen_h.add(saf_h)
                secilen.append(dict(ps))

    for bi, bq in enumerate(secilen[:hedef], 1):
        bq["soru_no"] = bi
    paket["sorular"] = secilen[:hedef]
    return paket, paket["sorular"]


@ogrenci_portali_bp.route("/ogrenci-konu-coz", methods=["GET", "POST"])
def ogrenci_konu_coz_sayfasi():
    ogrenci_id = _aktif_ogrenci_portal_id()
    if not ogrenci_id:
        return redirect(url_for("ogrenci_portali_bp.ogrenci_giris_sayfasi"))

    ogrenci_turu = (ogrenci_turunu_getir(ogrenci_id) or "LGS").upper()
    ham_sinav_turu = (request.values.get("sinav_turu") or "").strip().upper() or None
    ders_adi = (request.values.get("ders") or ("Türkçe" if ogrenci_turu in ("YKS", "ARA") else "Matematik")).strip()
    if "|" in ders_adi:
        kademe_parca, gercek_ders = ders_adi.split("|", 1)
        if kademe_parca.strip().upper() in KONU_KATALOGU:
            ham_sinav_turu = kademe_parca.strip().upper()
        ders_adi = gercek_ders.strip() or "Matematik"
    sinav_turu = _konu_sinav_turu_coz(ders_adi, ogrenci_turu, ham_sinav_turu)
    konu_adi = (request.values.get("konu") or "").strip()
    if not konu_adi:
        tum_kat, _, _ = _tum_konu_katalogu_hazirla()
        katalog = tum_kat.get(sinav_turu) or KONU_KATALOGU.get(sinav_turu, {})
        konular = katalog.get(ders_adi) or []
        konu_adi = konular[0] if konular else "Temel Kavramlar"
    test_no = max(1, min(20, int(request.values.get("test_no") or 1)))
    ham_mod = (request.values.get("mod") or "hizli").strip().lower()
    havuz_modu = "eksik" if ham_mod == "eksik" else "hizli"
    takip_mod = "EKSIK_GIDERME" if havuz_modu == "eksik" else "HIZLI_KONU"
    tekrar_mi = (request.values.get("tekrar") or "0").strip() == "1"
    sadece_yanlis_mi = (request.values.get("sadece_yanlis") or "0").strip() == "1"
    oturum_haric = ogrenci_tum_yasakli_hashler_getir(ogrenci_id, cozum_modu=takip_mod)
    eksik_mod_durum = None
    test_kimlik = ("KONU", sinav_turu, ders_adi, konu_adi, int(test_no), havuz_modu, sadece_yanlis_mi)
    kilitli_cevaplar: dict[str, str] = {}
    cozum_gecmisi_ogr = ogrenci_cozumlerini_getir(ogrenci_id)
    konu_dongu_min_dt = None
    if takip_mod == "EKSIK_GIDERME":
        try:
            d_n = _takip_norm_tr(ders_adi)
            k_n = _takip_norm_tr(konu_adi)
            gid_dt = ogrenci_konu_giderilme_tarihleri_getir(ogrenci_id).get((d_n, k_n))
            if gid_dt is not None:
                zaman_b = ogrenci_konu_cozum_durum_zamanlari(ogrenci_id)
                son_hata_dt = (zaman_b.get("son_konu_hata_tarihleri") or {}).get((d_n, k_n))
                if son_hata_dt is not None and son_hata_dt > gid_dt:
                    konu_dongu_min_dt = gid_dt
        except Exception:
            konu_dongu_min_dt = None

    def _dongu_ilerleme_bul(cozumler_list):
        if konu_dongu_min_dt is not None:
            filtreli = [
                c for c in (cozumler_list or [])
                if c.get("created_at") is None or c.get("created_at") > konu_dongu_min_dt
            ]
        else:
            filtreli = list(cozumler_list or [])
        return _konu_ilerleme_bul(_konu_test_ilerleme_bilgisi(filtreli), ders_adi, konu_adi)

    mevcut_ilerleme_bilgi = _dongu_ilerleme_bul(cozum_gecmisi_ogr)

    sonuc = None
    if request.method == "POST":
        paket_anahtar = (request.form.get("paket_anahtar") or "").strip()
        with _ONBELLEK_LOCK:
            kayitli_paket = _KONU_TEST_ONBELLEK.pop(paket_anahtar, None)
        kilitli_cevaplar = _kilitli_cevaplari_al_ve_temizle(ogrenci_id, paket_anahtar, test_kimlik)
        if not kayitli_paket:
            kayitli_paket, _ = _testi_en_az_hedefe_tamamla(
                baslangic_sorulari=[],
                ders_adi=ders_adi,
                konu_adi=konu_adi,
                sinav_turu=sinav_turu,
                test_no=test_no,
                ogrenci_id=ogrenci_id,
                havuz_modu=havuz_modu,
                haric_hashler=oturum_haric,
                hedef_adet=20,
                meb_oncelikli=(takip_mod == "EKSIK_GIDERME"),
            )
        sorular = kayitli_paket.get("sorular", [])
        yanlis_katsayi = 3.0 if sinav_turu == "LGS" else 4.0
        top_d = top_y = top_b = 0
        detaylar = []
        gorulen = []
        for idx, s in enumerate(sorular, start=1):
            secim = _gecerli_secim_ve_kilit_uygula(request.form, idx, kilitli_cevaplar)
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
                    "ders_adi": ders_adi,
                    "konu_adi": konu_adi,
                    "soru": s.get("soru", ""),
                    "siklar": s.get("siklar", {}),
                    "ogrenci_cevap": secim or "BOŞ",
                    "dogru_cevap": dogru_sik,
                    "durum": durum,
                    "aciklama": s.get("aciklama", ""),
                    "zorluk": s.get("zorluk", 2),
                    "zorluk_etiket": s.get("zorluk_etiket", ""),
                    "soru_hash": s.get("soru_hash") or soru_imzasi_uret(s.get("soru", "")),
                    "cekirdek_hash": s.get("cekirdek_hash") or "",
                }
            )

        toplam_soru = len(sorular)
        net = round(top_d - (top_y / yanlis_katsayi), 2)
        basari_yuzde = round((top_d / toplam_soru) * 100.0, 1) if toplam_soru else 0.0
        kaynak_etiket = f"{ders_adi} — {konu_adi} (Test {test_no})"
        takip_ozet = ogrenci_soru_takip_kaydet(
            ogrenci_id=ogrenci_id,
            cozum_modu=takip_mod,
            sinav_turu=sinav_turu,
            sorular_ve_cevaplar=detaylar,
            kaynak_etiket=kaynak_etiket,
            test_no=test_no,
        )
        tekrar_bekleyenler = [d for d in detaylar if d.get("durum") != "DOGRU"]
        if tekrar_bekleyenler:
            try:
                oturum_gorulen_sorulari_cikar(ogrenci_id, tekrar_bekleyenler)
            except Exception:
                pass

        yanlis_detaylar = [d for d in detaylar if d.get("durum") == "YANLIS"]
        dogru_detaylar = [d for d in detaylar if d.get("durum") == "DOGRU"]
        if dogru_detaylar:
            try:
                yanlis_havuzu_cozuldu_isaretle(ogrenci_id, dogru_detaylar)
            except Exception:
                pass
        havuz_eklenen = 0
        if yanlis_detaylar:
            try:
                havuz_kaynak = f"Eksik Giderme: {kaynak_etiket}" if takip_mod == "EKSIK_GIDERME" else kaynak_etiket
                havuz_eklenen = int(
                    yanlis_havuzuna_ekle(ogrenci_id, None, sinav_turu, havuz_kaynak, yanlis_detaylar) or 0
                )
            except Exception:
                havuz_eklenen = 0
        takip_ozet["havuza_eklenen"] = havuz_eklenen

        ogrenci_cozum_kaydet(
            ogrenci_id=ogrenci_id,
            cozum_turu="KONU",
            baslik=kaynak_etiket,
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
            cozum_modu=takip_mod,
        )
        cozum_gecmisi_ogr = ogrenci_cozumlerini_getir(ogrenci_id)

        konu_tam_giderildi = False
        if takip_mod == "EKSIK_GIDERME":
            try:
                guncel_ilerleme = _dongu_ilerleme_bul(cozum_gecmisi_ogr)
                tamamlanan_10 = sum(1 for t in range(1, 11) if t in (guncel_ilerleme.get("tamamlanan_set") or set()))
                bekleyen_kaldi = int(takip_ozet.get("yanlis_bekleyen") or 0) > 0 or bool(
                    eksik_giderme_bekleyen_yanlislari_getir(ogrenci_id, ders_adi, konu_adi, sinav_turu=sinav_turu)
                )
                if not bekleyen_kaldi and tamamlanan_10 >= 10:
                    konu_tam_giderildi = True
            except Exception:
                konu_tam_giderildi = False
        takip_ozet["konu_giderildi"] = konu_tam_giderildi

        _konu_testi_sonucunu_rehber_konusuna_yansit(
            ogrenci_id,
            sinav_turu,
            ders_adi,
            konu_adi,
            top_d,
            top_y,
            top_b,
            basari_yuzde,
            konu_giderildi=konu_tam_giderildi,
        )
        sonuc = {
            "toplam_soru": toplam_soru,
            "dogru": top_d,
            "yanlis": top_y,
            "bos": top_b,
            "net": net,
            "basari_yuzde": basari_yuzde,
            "detaylar": detaylar,
            "takip_ozet": takip_ozet,
            "grafik": _sonuc_grafik_verisi_hazirla(toplam_soru, top_d, top_y, top_b),
        }
        paket = kayitli_paket
        paket_anahtar = uuid.uuid4().hex
    else:
        oid = int(ogrenci_id)
        yeniden_paket_gerekli = True
        with _ONBELLEK_LOCK:
            mevcut_pk = _AKTIF_TEST_ANAHTARLARI.get((oid, test_kimlik))
            if mevcut_pk and mevcut_pk in _KONU_TEST_ONBELLEK:
                mevcut_kilitler = _KILITLI_CEVAPLAR.get((oid, mevcut_pk), {})
                if mevcut_kilitler and not tekrar_mi:
                    paket = _KONU_TEST_ONBELLEK[mevcut_pk]
                    paket_anahtar = mevcut_pk
                    kilitli_cevaplar = dict(mevcut_kilitler)
                    eksik_mod_durum = paket.get("_eksik_mod_durum")
                    yeniden_paket_gerekli = False

        if yeniden_paket_gerekli:
            bekleyen_yanlis = (
                eksik_giderme_bekleyen_yanlislari_getir(
                    ogrenci_id,
                    ders_adi,
                    konu_adi,
                    sinav_turu=sinav_turu,
                    test_no=test_no,
                    cozum_modu=takip_mod,
                )
                if (takip_mod == "EKSIK_GIDERME" or tekrar_mi)
                else []
            )
            takip_cozulen_nolar = (
                eksik_giderme_cozulen_test_nolari(ogrenci_id, ders_adi, konu_adi, min_tarih=konu_dongu_min_dt)
                if takip_mod == "EKSIK_GIDERME"
                else set()
            )
            test_zaten_cozuldu = (test_no in mevcut_ilerleme_bilgi["cozulen_set"]) or (test_no in takip_cozulen_nolar)

            if sadece_yanlis_mi:
                secilen_yanlislar = [
                    b for b in bekleyen_yanlis if b.get("test_no") == int(test_no)
                ] or list(bekleyen_yanlis)
                paket = konu_calisma_paketi_uret(
                    ders_adi=ders_adi,
                    konu_adi=konu_adi,
                    sinav_turu=sinav_turu,
                    hedef_soru_sayisi=max(1, len(secilen_yanlislar)),
                    test_no=test_no,
                    ogrenci_id=None,
                    gecmisi_kaydet=False,
                    tekrarsiz=False,
                    havuz_modu=havuz_modu,
                )
                hazir_sorular = []
                for idx_y, bq in enumerate(secilen_yanlislar, start=1):
                    kopya_bq = dict(bq)
                    kopya_bq["soru_no"] = idx_y
                    etiket_t = "Önceki Boş" if str(bq.get("son_sonuc") or "").upper() == "BOS" else "Önceki Yanlış"
                    kopya_bq["kaynak_etiket"] = f"🔁 {etiket_t} (Tekrar)"
                    hazir_sorular.append(kopya_bq)
                paket["sorular"] = hazir_sorular
                eksik_mod_durum = "SADECE_YANLIS" if hazir_sorular else "SADECE_YANLIS_BOS"
            elif bekleyen_yanlis:
                from ogrenci_soru_takip import soru_saf_govde_hashi

                bekleyen_secilen = []
                bekleyen_h: set[str] = set()
                for bq in bekleyen_yanlis[:20]:
                    kopya_bq = dict(bq)
                    kopya_bq["kaynak_etiket"] = "🔁 Önceki Hatandan Tekrar (Soru Havuzu)"
                    bekleyen_secilen.append(kopya_bq)
                    for hv in (
                        str(kopya_bq.get("soru_hash") or "").strip(),
                        str(kopya_bq.get("cekirdek_hash") or "").strip(),
                        soru_saf_govde_hashi(kopya_bq.get("soru") or ""),
                    ):
                        if hv:
                            bekleyen_h.add(hv)
                paket, _ = _testi_en_az_hedefe_tamamla(
                    baslangic_sorulari=bekleyen_secilen,
                    ders_adi=ders_adi,
                    konu_adi=konu_adi,
                    sinav_turu=sinav_turu,
                    test_no=test_no,
                    ogrenci_id=ogrenci_id,
                    havuz_modu="eksik",
                    haric_hashler=oturum_haric - bekleyen_h,
                    hedef_adet=20,
                    meb_oncelikli=True,
                )
                eksik_mod_durum = "YANLIS_TEKRARI" if (tekrar_mi or test_zaten_cozuldu) else "YANLIS_DESTEKLI"
            else:
                arsiv_say = (
                    eksik_giderme_konu_arsiv_sayisi(ogrenci_id, ders_adi, konu_adi)
                    if takip_mod == "EKSIK_GIDERME"
                    else 0
                )
                if takip_mod == "EKSIK_GIDERME" and arsiv_say > 0:
                    meb_yeniler = meb_havuzundan_eksik_sorulari_cek(
                        sinav_turu=sinav_turu,
                        ders_adi=ders_adi,
                        konu_adi=konu_adi,
                        haric_hashler=oturum_haric,
                        limit=20,
                    )
                    paket, _ = _testi_en_az_hedefe_tamamla(
                        baslangic_sorulari=meb_yeniler,
                        ders_adi=ders_adi,
                        konu_adi=konu_adi,
                        sinav_turu=sinav_turu,
                        test_no=test_no,
                        ogrenci_id=ogrenci_id,
                        havuz_modu="eksik",
                        haric_hashler=oturum_haric,
                        hedef_adet=20,
                        meb_oncelikli=False,
                    )
                    eksik_mod_durum = "MEB_YENI"
                else:
                    try:
                        mebden_eksik_ders_sorulari_tamamla(
                            sinav_turu=sinav_turu,
                            ders_adi=ders_adi,
                            konu_adi=konu_adi,
                            haric_hashler=oturum_haric,
                            hedef_adet=20,
                            havuz_modu=havuz_modu,
                        )
                    except Exception:
                        pass
                    paket = konu_calisma_paketi_uret(
                        ders_adi=ders_adi,
                        konu_adi=konu_adi,
                        sinav_turu=sinav_turu,
                        hedef_soru_sayisi=20,
                        test_no=test_no,
                        ogrenci_id=ogrenci_id,
                        gecmisi_kaydet=False,
                        tekrarsiz=True,
                        havuz_modu=havuz_modu,
                        ek_haric_hashler=oturum_haric,
                    )
                    if len(paket.get("sorular", [])) < 20:
                        paket, _ = _testi_en_az_hedefe_tamamla(
                            baslangic_sorulari=paket.get("sorular", []),
                            ders_adi=ders_adi,
                            konu_adi=konu_adi,
                            sinav_turu=sinav_turu,
                            test_no=test_no,
                            ogrenci_id=ogrenci_id,
                            havuz_modu=havuz_modu,
                            haric_hashler=oturum_haric,
                            hedef_adet=20,
                            meb_oncelikli=(takip_mod == "EKSIK_GIDERME"),
                        )
            paket["_eksik_mod_durum"] = eksik_mod_durum
            paket["_meta"] = {
                "sinav_turu": sinav_turu,
                "ders_adi": ders_adi,
                "konu_adi": konu_adi,
                "test_no": int(test_no),
                "cozum_modu": takip_mod,
            }
            bekleyen_hash_kumesi = {s.get("soru_hash") for s in bekleyen_yanlis if s.get("soru_hash")}
            oturum_eklenecek = (
                []
                if sadece_yanlis_mi
                else [
                    s for s in paket.get("sorular", [])
                    if s.get("soru_hash") not in bekleyen_hash_kumesi
                ]
            )
            oturum_gorulen_sorulari_ekle(ogrenci_id, oturum_eklenecek)
            paket_anahtar = uuid.uuid4().hex
            with _ONBELLEK_LOCK:
                if len(_KONU_TEST_ONBELLEK) > 100:
                    _KONU_TEST_ONBELLEK.clear()
                _KONU_TEST_ONBELLEK[paket_anahtar] = paket
                _AKTIF_TEST_ANAHTARLARI[(oid, test_kimlik)] = paket_anahtar

    ilerleme_haritasi = _konu_test_ilerleme_bilgisi(cozum_gecmisi_ogr)
    ilerleme_bilgi = _dongu_ilerleme_bul(cozum_gecmisi_ogr)
    konu_cozulen_harita = konu_cozulen_harita_hazirla(cozum_gecmisi_ogr)
    cozulen_test_nolar = sorted(ilerleme_bilgi["cozulen_set"])
    cozulen_ilk10 = sum(1 for t in range(1, 11) if t in cozulen_test_nolar)
    konu_ilerleme = {
        "cozulen_ilk10": cozulen_ilk10,
        "ilerleme_yuzde": int(round((cozulen_ilk10 / 10.0) * 100.0)),
        "test_basari": ilerleme_bilgi["test_basari"],
        "ilk_basari": ilerleme_bilgi.get("ilk_basari"),
        "son_basari": ilerleme_bilgi.get("son_basari"),
        "ortalama_basari": ilerleme_bilgi.get("ortalama_basari"),
        "cozulen_toplam_deneme": ilerleme_bilgi.get("cozulen_toplam_deneme", 0),
        "yukselis_puani": ilerleme_bilgi.get("yukselis_puani", 0.0),
        "trend_noktalari": ilerleme_bilgi.get("trend_noktalari", ""),
    }
    tum_konu_katalogu, toplam_ders_sayisi, toplam_konu_sayisi = _tum_konu_katalogu_hazirla()
    onceki_test_cozum = None
    cozulen_test_hatalari: dict[int, int] = {}
    d_norm_h = _takip_norm_tr(ders_adi)
    k_norm_h = _takip_norm_tr(konu_adi)
    for c in cozum_gecmisi_ogr or []:
        if (c.get("cozum_turu") or "").strip().upper() != "KONU":
            continue
        if (c.get("cozum_modu") or "").strip().upper() == "REHBER_TEKRAR":
            continue
        if konu_dongu_min_dt is not None and c.get("created_at") is not None and c.get("created_at") <= konu_dongu_min_dt:
            continue
        if _takip_norm_tr(c.get("ders_adi") or "") == d_norm_h and _takip_norm_tr(c.get("konu_adi") or "") == k_norm_h:
            t_k = int(c.get("test_no") or 1)
            if t_k not in cozulen_test_hatalari:
                cozulen_test_hatalari[t_k] = int(c.get("yanlis") or 0) + int(c.get("bos") or 0)
            if not sonuc and not tekrar_mi and onceki_test_cozum is None and t_k == int(test_no) and t_k in cozulen_test_nolar:
                onceki_test_cozum = {
                    "dogru": int(c.get("dogru") or 0),
                    "yanlis": int(c.get("yanlis") or 0),
                    "bos": int(c.get("bos") or 0),
                    "basari_yuzde": round(float(c.get("basari_yuzde") or 0.0), 1),
                    "tarih": c.get("tarih") or "",
                }
    if not sonuc and ogrenci_id and paket and paket.get("sorular"):
        try:
            from ogrenci_soru_takip import soru_saf_govde_hashi

            durum_haritasi = ogrenci_soru_durumlari_getir(ogrenci_id, cozum_modu=takip_mod)
            for s in paket.get("sorular", []):
                if "önceki hatandan tekrar" in str(s.get("kaynak_etiket") or "").lower():
                    s["onceki_durum"] = "YANLIS"
                    continue
                sh = str(s.get("soru_hash") or "").strip()
                ch = str(s.get("cekirdek_hash") or "").strip()
                saf = soru_saf_govde_hashi(s.get("soru") or "")
                st = durum_haritasi.get(sh) or durum_haritasi.get(ch) or durum_haritasi.get(saf)
                if st:
                    sonuc_v = str(st.get("son_sonuc") or "").strip().upper()
                    if st.get("arsivlendi_mi") and sonuc_v == "DOGRU":
                        s["onceki_durum"] = "DOGRU"
                    elif sonuc_v in ("YANLIS", "BOS"):
                        s["onceki_durum"] = "YANLIS"
                    elif sonuc_v == "DOGRU" and st.get("cozuldu_mu"):
                        s["onceki_durum"] = "DOGRU"
                    else:
                        s["onceki_durum"] = sonuc_v or None
        except Exception:
            pass
    return render_template(
        "ogrenci_konu_coz.html",
        ogrenci_id=ogrenci_id,
        ogrenci_turu=ogrenci_turu,
        havuz_modu=havuz_modu,
        eksik_mod_durum=eksik_mod_durum,
        anlik_cozum_aktif=_anlik_cozum_aktif_mi(ogrenci_turu, sinav_turu),
        sinav_turu=sinav_turu,
        ders_adi=ders_adi,
        konu_adi=konu_adi,
        test_no=test_no,
        paket=paket,
        paket_anahtar=paket_anahtar,
        kilitli_cevaplar=kilitli_cevaplar,
        sonuc=sonuc,
        sadece_yanlis_mi=sadece_yanlis_mi,
        onceki_test_cozum=onceki_test_cozum,
        cozulen_test_hatalari=cozulen_test_hatalari,
        cozulen_test_nolar=cozulen_test_nolar,
        konu_ilerleme=konu_ilerleme,
        konu_cozulen_harita=konu_cozulen_harita,
        internet_havuz_ozet=internet_havuzu_ozeti(),
        tum_konu_katalogu=tum_konu_katalogu,
        toplam_ders_sayisi=toplam_ders_sayisi,
        toplam_konu_sayisi=toplam_konu_sayisi,
        test_seviyeleri=TEST_SEVIYE_ADLARI,
    )
