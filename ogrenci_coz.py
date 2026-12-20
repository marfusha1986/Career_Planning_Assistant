from database import get_db_connection
import traceback


def ogrenci_kaydet(
    ad: str,
    soyad: str,
    rehber_id: int | None = None,
    ogrenci_turu: str | None = None,
) -> int:
    ad_temiz = " ".join((ad or "").strip().split())
    soyad_temiz = " ".join((soyad or "").strip().split())
    tur_temiz = (ogrenci_turu or "").strip().upper() or None

    if not ad_temiz or not soyad_temiz:
        raise ValueError("Ad ve Soyad alanları boş bırakılamaz.")

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        id_var = cursor.var(int)
        cursor.execute(
            """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                (ad, soyad, rehber_id, ogrenci_turu, created_at)
            VALUES
                (:1, :2, :3, :4, SYSTIMESTAMP)
            RETURNING ogrenci_id INTO :5
            """,
            (ad_temiz, soyad_temiz, rehber_id, tur_temiz, id_var),
        )
        connection.commit()
        raw_id = id_var.getvalue()
        return int(raw_id[0] if isinstance(raw_id, list) else raw_id)
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

def ogrenci_turunu_getir(ogrenci_id):
    """
    Öğrencinin takip türünü döndürür: 'LGS', 'YKS' veya None (belirsiz).
    ogrenci_user_db.ogrenci_turu doluysa onu kullanır; boşsa deneme geçmişinden
    (son denemenin sınav türünden) tahmin eder.
    """
    if not ogrenci_id:
        return None
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return None
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT ogrenci_turu
            FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
            WHERE ogrenci_id = :1
            """,
            (int(ogrenci_id),),
        )
        row = cursor.fetchone()
        kayitli_tur = (row[0] or "").strip().upper() if row else ""
        if kayitli_tur in ("LGS", "YKS", "ARA"):
            return kayitli_tur

        cursor.execute(
            """
            SELECT
                SUM(CASE WHEN sinav_turu = 'LGS' THEN 1 ELSE 0 END) AS lgs_sayisi,
                SUM(CASE WHEN sinav_turu IN ('YKS', 'TYT', 'AYT') THEN 1 ELSE 0 END) AS yks_sayisi
            FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
            WHERE ogrenci_id = :1
            """,
            (int(ogrenci_id),),
        )
        satir = cursor.fetchone()
        lgs_sayisi = int(satir[0] or 0) if satir else 0
        yks_sayisi = int(satir[1] or 0) if satir else 0
        # Tek seferlik deneme girişleri (deneme/deneme amaçlı) türü değiştirmesin:
        # LGS kayıtları, YKS ailesi kadar çoksa (veya daha çoksa) öğrenci LGS kabul edilir.
        if lgs_sayisi > 0 and lgs_sayisi >= yks_sayisi:
            return "LGS"
        if yks_sayisi > 0:
            return "YKS"
        if lgs_sayisi > 0:
            return "LGS"
        return None
    except Exception as e:
        print(f"⚠️ ogrenci_turunu_getir hatası: {e}")
        return None
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrencileri_getir(rehber_id=None, izinli_turler=None):
    """
    Yalnızca belirtilen rehbere (users.user_id) atanmış öğrencileri listeler.
    rehber_id verilmezse güvenlik gereği boş liste döndürür.
    """
    if not rehber_id:
        return []
    try:
        rid = int(rehber_id)
    except (TypeError, ValueError):
        return []

    turler_kumesi = (
        {str(t).strip().upper() for t in izinli_turler if str(t).strip()}
        if izinli_turler
        else None
    )

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return []
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT ogrenci_id, ad, soyad, tc_kimlik, ogrenci_turu, rehber_id
            FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
            WHERE rehber_id = :1
            ORDER BY ogrenci_id ASC
            """,
            (rid,),
        )
        sonuc = []
        for row in cursor.fetchall():
            kayit_turu = (row[4] or "").strip().upper() or None
            efektif_tur = kayit_turu or ogrenci_turunu_getir(int(row[0]))
            if turler_kumesi and efektif_tur and efektif_tur not in turler_kumesi:
                continue
            sonuc.append(
                {
                    "ogrenci_id": int(row[0]),
                    "ad": row[1] or "",
                    "soyad": row[2] or "",
                    "tc_kimlik": row[3] or "",
                    "ogrenci_turu": efektif_tur,
                    "rehber_id": int(row[5]) if row[5] is not None else None,
                }
            )
        return sonuc
    except Exception as e:
        print(f"⚠️ ogrencileri_getir hatası: {e}")
        traceback.print_exc()
        return []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_id_ad_soyaddan_coz_veya_olustur(
    ad_soyad: str,
    rehber_id: int | None = None,
    ogrenci_turu: str | None = None,
) -> int:
    """Ad Soyad metninden ogrenci_id bulur; yoksa ogrenci_user_db'ye ekleyip yeni ID döndürür."""
    temiz = " ".join((ad_soyad or "").strip().split())
    if not temiz:
        raise ValueError("Lütfen öğrenci Ad Soyad bilgisini girin.")

    parcalar = temiz.split(" ", 1)
    ad = parcalar[0]
    soyad = parcalar[1] if len(parcalar) > 1 and parcalar[1].strip() else "-"
    tur_temiz = (ogrenci_turu or "").strip().upper() or None

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        if rehber_id is not None:
            cursor.execute(
                """
                SELECT ogrenci_id
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE rehber_id = :1
                  AND (
                      LOWER(TRIM(ad || ' ' || NVL(soyad, ''))) = LOWER(:2)
                      OR LOWER(TRIM(ad)) = LOWER(:3)
                  )
                FETCH FIRST 1 ROWS ONLY
                """,
                (int(rehber_id), temiz, temiz),
            )
        else:
            cursor.execute(
                """
                SELECT ogrenci_id
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE LOWER(TRIM(ad || ' ' || NVL(soyad, ''))) = LOWER(:1)
                   OR LOWER(TRIM(ad)) = LOWER(:2)
                FETCH FIRST 1 ROWS ONLY
                """,
                (temiz, temiz),
            )
        row = cursor.fetchone()
        if row:
            return int(row[0])

        id_var = cursor.var(int)
        cursor.execute(
            """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                (ad, soyad, rehber_id, ogrenci_turu, created_at)
            VALUES
                (:1, :2, :3, :4, SYSTIMESTAMP)
            RETURNING ogrenci_id INTO :5
            """,
            (ad, soyad, rehber_id, tur_temiz, id_var),
        )
        connection.commit()
        raw_id = id_var.getvalue()
        return int(raw_id[0] if isinstance(raw_id, list) else raw_id)
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_ozet_bilgisi_getir(ogrenci_id):
    """
    Üst bilgi (header) için öğrencinin ad-soyad, öğrenci türü ve görünen bölüm etiketini döndürür.
    """
    if not ogrenci_id:
        return None
    try:
        oid = int(ogrenci_id)
    except (TypeError, ValueError):
        return None

    ad_soyad = ""
    kayitli_tur = ""
    rehber_id = None
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT ad, soyad, ogrenci_turu, rehber_id
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE ogrenci_id = :1
                """,
                (oid,),
            )
            row = cursor.fetchone()
            if row:
                ad_soyad = f"{row[0] or ''} {row[1] or ''}".strip()
                kayitli_tur = (row[2] or "").strip().upper()
                rehber_id = int(row[3]) if row[3] is not None else None
    except Exception as e:
        print(f"⚠️ ogrenci_ozet_bilgisi_getir hatası: {e}")
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

    if kayitli_tur not in ("LGS", "YKS", "ARA"):
        kayitli_tur = (ogrenci_turunu_getir(oid) or "").upper()

    etiket_haritasi = {
        "LGS": "LGS (8. Sınıf)",
        "ARA": "Ara Sınıf (9–12. Sınıf)",
        "YKS": "YKS (TYT / AYT)",
    }
    return {
        "ogrenci_id": oid,
        "ad_soyad": ad_soyad or f"Öğrenci #{oid}",
        "ogrenci_turu": kayitli_tur or None,
        "tur_etiket": etiket_haritasi.get(kayitli_tur, "Genel Öğrenci"),
        "rehber_id": rehber_id,
    }


def ogrenci_kimligini_coz(ogrenci_degeri, cursor=None, rehber_id=None) -> int:
    """
    Sayısal ogrenci_id veya 'Ad Soyad' metnini ortak şekilde işler.
    - Sayısal ID gelirse: ogrenci_user_db'de var mı (ve rehbere ait mi) bakar, yoksa hata fırlatır.
    - Ad Soyad gelirse: ogrenci_id_ad_soyaddan_coz_veya_olustur ile bulur veya oluşturur.
    """
    if ogrenci_degeri is None:
        raise ValueError("Öğrenci seçimi veya Ad Soyad bilgisi girilmelidir.")

    if isinstance(ogrenci_degeri, int) or (
        isinstance(ogrenci_degeri, str) and ogrenci_degeri.strip().isdigit()
    ):
        ogr_id = int(str(ogrenci_degeri).strip())
        dis_baglanti = cursor is not None
        connection = None
        yerel_cursor = cursor
        try:
            if not dis_baglanti:
                connection = get_db_connection()
                yerel_cursor = connection.cursor()

            if rehber_id is not None:
                yerel_cursor.execute(
                    """
                    SELECT ogrenci_id
                    FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                    WHERE ogrenci_id = :1
                      AND rehber_id = :2
                    """,
                    (ogr_id, int(rehber_id)),
                )
            else:
                yerel_cursor.execute(
                    """
                    SELECT ogrenci_id
                    FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                    WHERE ogrenci_id = :1
                    """,
                    (ogr_id,),
                )
            row = yerel_cursor.fetchone()
            if not row:
                raise ValueError(
                    f"Öğrenci ID {ogr_id} bulunamadı veya bu rehbere atanmamış."
                )
            return int(row[0])
        finally:
            if not dis_baglanti:
                if yerel_cursor:
                    yerel_cursor.close()
                if connection:
                    connection.close()

    return ogrenci_id_ad_soyaddan_coz_veya_olustur(
        str(ogrenci_degeri), rehber_id=rehber_id
    )


def safe_int(value, default=0):
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default

def _oturum_coz(ham_oturum: str | None, sinav_turu: str, ders_adi: str) -> str:
    ot = (ham_oturum or "").strip().upper()
    if ot in ("LGS", "TYT", "AYT"):
        return ot
    if sinav_turu == "LGS":
        return "LGS"
    d_lower = " ".join((ders_adi or "").strip().lower().split())
    if d_lower.startswith("ayt ") or d_lower in {
        "türk dili ve edebiyatı", "turk dili ve edebiyati",
        "tarih-1", "coğrafya-1", "cografya-1",
        "tarih-2", "coğrafya-2", "cografya-2",
        "felsefe grubu", "din kültürü ve ahlak bilgisi", "din kulturu ve ahlak bilgisi",
    }:
        return "AYT"
    return "TYT"