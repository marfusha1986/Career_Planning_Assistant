from database import get_db_connection
import traceback


def ogrenci_kaydet(ad: str, soyad: str) -> int:
    ad_temiz = " ".join((ad or "").strip().split())
    soyad_temiz = " ".join((soyad or "").strip().split())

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
                (ad, soyad, created_at)
            VALUES
                (:1, :2, SYSTIMESTAMP)
            RETURNING ogrenci_id INTO :3
            """,
            (ad_temiz, soyad_temiz, id_var),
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
    try:
        connection = get_db_connection()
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


def ogrencileri_getir():
    """ogrenci_user_db tablosundan kayıtlı öğrencileri listeler."""
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT ogrenci_id, ad, soyad
            FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
            ORDER BY ogrenci_id ASC
            """
        )
        return [
            {
                "ogrenci_id": int(row[0]),
                "ad": row[1] or "",
                "soyad": row[2] or "",
            }
            for row in cursor.fetchall()
        ]
    except Exception as e:
        print(f"⚠️ ogrencileri_getir hatası: {e}")
        traceback.print_exc()
        return []
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def ogrenci_id_ad_soyaddan_coz_veya_olustur(ad_soyad: str) -> int:
    """Ad Soyad metninden ogrenci_id bulur; yoksa ogrenci_user_db'ye ekleyip yeni ID döndürür."""
    temiz = " ".join((ad_soyad or "").strip().split())
    if not temiz:
        raise ValueError("Lütfen öğrenci Ad Soyad bilgisini girin.")

    parcalar = temiz.split(" ", 1)
    ad = parcalar[0]
    soyad = parcalar[1] if len(parcalar) > 1 and parcalar[1].strip() else "-"

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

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
                (ad, soyad, created_at)
            VALUES
                (:1, :2, SYSTIMESTAMP)
            RETURNING ogrenci_id INTO :3
            """,
            (ad, soyad, id_var),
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


def ogrenci_kimligini_coz(ogrenci_degeri, cursor=None) -> int:
    """
    Sayısal ogrenci_id veya 'Ad Soyad' metnini ortak şekilde işler.
    - Sayısal ID gelirse: ogrenci_user_db'de var mı bakar, yoksa hata fırlatır.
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
                    f"Öğrenci ID {ogr_id} bulunamadı. Lütfen önce ogrenci_user_db tablosunda kayıtlı bir öğrenci seçin."
                )
            return int(row[0])
        finally:
            if not dis_baglanti:
                if yerel_cursor:
                    yerel_cursor.close()
                if connection:
                    connection.close()

    return ogrenci_id_ad_soyaddan_coz_veya_olustur(str(ogrenci_degeri))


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