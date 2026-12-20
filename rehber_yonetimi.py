import traceback
from flask import g, request, session
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'
GECERLI_OGRENCI_TURLERI = ("LGS", "YKS", "ARA")

TUR_ETIKETLERI = {
    "LGS": "LGS (8. Sınıf)",
    "YKS": "YKS (Lise)",
    "ARA": "Ara Sınıf (9–12. Sınıf)",
}


def sorumlu_turu_normalize_et(ham_deger) -> str:
    """Seçilen sorumlu türlerini tutarlı bir metin biçimine dönüştürür."""
    if isinstance(ham_deger, (list, tuple, set)):
        parcalar = [str(x).strip().upper() for x in ham_deger if str(x).strip()]
    else:
        parcalar = [
            p.strip().upper()
            for p in str(ham_deger or "").replace(";", ",").split(",")
            if p.strip()
        ]

    if not parcalar:
        return ""
    if "TUMU" in parcalar or "ALL" in parcalar:
        return "TUMU"

    sirali = [t for t in GECERLI_OGRENCI_TURLERI if t in parcalar]
    if not sirali:
        return ""
    if len(sirali) == len(GECERLI_OGRENCI_TURLERI):
        return "TUMU"
    return ",".join(sirali)


def sorumlu_turleri_coz(sorumlu_turu: str | None) -> set[str]:
    """Rehberin sorumlu olduğu öğrenci türleri kümesini döndürür."""
    norm = sorumlu_turu_normalize_et(sorumlu_turu)
    if not norm or norm == "TUMU":
        return set(GECERLI_OGRENCI_TURLERI)
    return {t for t in norm.split(",") if t in GECERLI_OGRENCI_TURLERI}


def sorumlu_turu_etiketi(sorumlu_turu: str | None) -> str:
    norm = sorumlu_turu_normalize_et(sorumlu_turu)
    if not norm or norm == "TUMU":
        return "Tüm Öğrenciler (LGS / YKS / Ara Sınıf)"
    if norm == "YKS,ARA":
        return "YKS & Ara Sınıf (Lise)"
    return " • ".join(TUR_ETIKETLERI.get(t, t) for t in norm.split(","))


def _rehber_sozlugu_kur(row) -> dict:
    user_id, first_name, last_name, email, rehber_unvani, rehber_contact, sorumlu_turu = row
    ad_soyad = f"{first_name or ''} {last_name or ''}".strip()
    norm_tur = sorumlu_turu_normalize_et(sorumlu_turu) or "TUMU"
    return {
        "user_id": int(user_id),
        "first_name": first_name or "",
        "last_name": last_name or "",
        "ad_soyad": ad_soyad,
        "email": email or "",
        "rehber_unvani": rehber_unvani or "Rehber Öğretmen",
        "rehber_contact": rehber_contact or "",
        "sorumlu_turu": norm_tur,
        "izinli_turler": sorted(sorumlu_turleri_coz(norm_tur)),
        "sorumlu_turu_etiket": sorumlu_turu_etiketi(norm_tur),
    }


def _kolon_var_mi(cursor, table_name: str, column_name: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM all_tab_columns
        WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
          AND table_name = :1
          AND column_name = :2
        """,
        (table_name.upper(), column_name.upper()),
    )
    return int(cursor.fetchone()[0] or 0) > 0


def _kisit_var_mi(cursor, table_name: str, constraint_name: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM all_constraints
        WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
          AND table_name = :1
          AND constraint_name = :2
        """,
        (table_name.upper(), constraint_name.upper()),
    )
    return int(cursor.fetchone()[0] or 0) > 0


def rehber_semasi_ve_varsayilanlar_hazirla():
    """
    users ve ogrenci_user_db tabloları arasındaki rehber_id (FK) bağlantısını
    ve sorumlu_turu kolonunu garanti altına alır; users boşsa başlangıç rehberlerini ekler.
    """
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return
        cursor = connection.cursor()

        if not _kolon_var_mi(cursor, "USERS", "SORUMLU_TURU"):
            cursor.execute(
                f'ALTER TABLE {SCHEMA}.users ADD (sorumlu_turu VARCHAR2(30))'
            )

        if not _kolon_var_mi(cursor, "OGRENCI_USER_DB", "REHBER_ID"):
            cursor.execute(
                f'ALTER TABLE {SCHEMA}.ogrenci_user_db ADD (rehber_id NUMBER)'
            )

        if not _kisit_var_mi(cursor, "OGRENCI_USER_DB", "FK_OGRENCI_REHBER"):
            cursor.execute(
                f"""
                ALTER TABLE {SCHEMA}.ogrenci_user_db
                ADD CONSTRAINT fk_ogrenci_rehber
                FOREIGN KEY (rehber_id)
                REFERENCES {SCHEMA}.users(user_id)
                """
            )

        cursor.execute(
            """
            SELECT COUNT(*)
            FROM all_indexes
            WHERE owner = 'C##CAREER_PLANNING_ASSISTANT'
              AND index_name = 'IDX_OGRENCI_REHBER'
            """
        )
        if int(cursor.fetchone()[0] or 0) == 0:
            cursor.execute(
                f"""
                CREATE INDEX idx_ogrenci_rehber
                ON {SCHEMA}.ogrenci_user_db (rehber_id, ogrenci_turu)
                """
            )

        cursor.execute(f"SELECT COUNT(*) FROM {SCHEMA}.users")
        if int(cursor.fetchone()[0] or 0) == 0:
            lgs_id_var = cursor.var(int)
            cursor.execute(
                f"""
                INSERT INTO {SCHEMA}.users
                    (first_name, last_name, email, password_hash, rehber_unvani, rehber_contact, sorumlu_turu, created_at)
                VALUES
                    (:1, :2, :3, :4, :5, :6, :7, SYSTIMESTAMP)
                RETURNING user_id INTO :8
                """,
                (
                    "Ayşe",
                    "Demir",
                    "lgs@dersane.com",
                    generate_password_hash("lgs123"),
                    "LGS Rehber Öğretmeni",
                    "lgs@dersane.com",
                    "LGS",
                    lgs_id_var,
                ),
            )
            raw_lgs = lgs_id_var.getvalue()
            lgs_rehber_id = int(raw_lgs[0] if isinstance(raw_lgs, list) else raw_lgs)

            yks_id_var = cursor.var(int)
            cursor.execute(
                f"""
                INSERT INTO {SCHEMA}.users
                    (first_name, last_name, email, password_hash, rehber_unvani, rehber_contact, sorumlu_turu, created_at)
                VALUES
                    (:1, :2, :3, :4, :5, :6, :7, SYSTIMESTAMP)
                RETURNING user_id INTO :8
                """,
                (
                    "Mehmet",
                    "Kaya",
                    "yks@dersane.com",
                    generate_password_hash("yks123"),
                    "YKS Rehber Öğretmeni",
                    "yks@dersane.com",
                    "YKS,ARA",
                    yks_id_var,
                ),
            )
            raw_yks = yks_id_var.getvalue()
            yks_rehber_id = int(raw_yks[0] if isinstance(raw_yks, list) else raw_yks)

            cursor.execute(
                f"""
                UPDATE {SCHEMA}.ogrenci_user_db
                SET rehber_id = :1
                WHERE rehber_id IS NULL
                  AND UPPER(NVL(ogrenci_turu, '')) = 'LGS'
                """,
                (lgs_rehber_id,),
            )
            cursor.execute(
                f"""
                UPDATE {SCHEMA}.ogrenci_user_db
                SET rehber_id = :1
                WHERE rehber_id IS NULL
                  AND UPPER(NVL(ogrenci_turu, '')) IN ('YKS', 'ARA')
                """,
                (yks_rehber_id,),
            )

        connection.commit()
    except Exception as e:
        if connection:
            connection.rollback()
        print(f"⚠️ rehber_semasi_ve_varsayilanlar_hazirla hatası: {e}")
        traceback.print_exc()
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def rehber_kaydet(
    first_name: str,
    last_name: str,
    email: str,
    password: str,
    rehber_unvani: str = "",
    rehber_contact: str = "",
    sorumlu_turu: str = "LGS",
) -> int:
    ad = " ".join((first_name or "").strip().split())
    soyad = " ".join((last_name or "").strip().split())
    eposta = (email or "").strip().lower()
    sifre = password or ""
    unvan = " ".join((rehber_unvani or "").strip().split()) or "Rehber Öğretmen"
    iletisim = " ".join((rehber_contact or "").strip().split()) or eposta
    norm_tur = sorumlu_turu_normalize_et(sorumlu_turu)

    if not ad or not soyad:
        raise ValueError("Rehber Ad ve Soyad alanları zorunludur.")
    if not eposta or "@" not in eposta:
        raise ValueError("Lütfen geçerli bir e-posta adresi girin.")
    if len(sifre) < 4:
        raise ValueError("Şifre en az 4 karakter olmalıdır.")
    if not norm_tur:
        raise ValueError("Lütfen rehberin ilgileneceği öğrenci türünü seçin (LGS, YKS veya Ara Sınıf).")

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cursor = connection.cursor()

        cursor.execute(
            f"SELECT user_id FROM {SCHEMA}.users WHERE LOWER(email) = :1",
            (eposta,),
        )
        if cursor.fetchone():
            raise ValueError("Bu e-posta adresi ile kayıtlı bir rehber zaten var.")

        id_var = cursor.var(int)
        cursor.execute(
            f"""
            INSERT INTO {SCHEMA}.users
                (first_name, last_name, email, password_hash, rehber_unvani, rehber_contact, sorumlu_turu, created_at)
            VALUES
                (:1, :2, :3, :4, :5, :6, :7, SYSTIMESTAMP)
            RETURNING user_id INTO :8
            """,
            (
                ad,
                soyad,
                eposta,
                generate_password_hash(sifre),
                unvan,
                iletisim,
                norm_tur,
                id_var,
            ),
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


def rehber_dogrula(email: str, password: str) -> dict | None:
    eposta = (email or "").strip().lower()
    sifre = password or ""
    if not eposta or not sifre:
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
            SELECT user_id, first_name, last_name, email, rehber_unvani,
                   rehber_contact, sorumlu_turu, password_hash
            FROM {SCHEMA}.users
            WHERE LOWER(email) = :1
            """,
            (eposta,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        kayitli_hash = row[7] or ""
        gecerli = False
        if kayitli_hash.startswith(("scrypt:", "pbkdf2:")):
            gecerli = check_password_hash(kayitli_hash, sifre)
        else:
            gecerli = kayitli_hash == sifre
        if not gecerli:
            return None
        return _rehber_sozlugu_kur(row[:7])
    except Exception as e:
        print(f"⚠️ rehber_dogrula hatası: {e}")
        return None
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def rehber_bilgisi_getir(user_id) -> dict | None:
    if not user_id:
        return None
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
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
            SELECT user_id, first_name, last_name, email, rehber_unvani,
                   rehber_contact, sorumlu_turu
            FROM {SCHEMA}.users
            WHERE user_id = :1
            """,
            (uid,),
        )
        row = cursor.fetchone()
        return _rehber_sozlugu_kur(row) if row else None
    except Exception as e:
        print(f"⚠️ rehber_bilgisi_getir hatası: {e}")
        return None
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def rehber_ogrenci_yetkili_mi(rehber_id, ogrenci_id) -> bool:
    """
    Öğrencinin bu rehbere atanmış olup olmadığını ve öğrenci türünün
    rehberin sorumluluk alanıyla eşleşip eşleşmediğini kontrol eder.
    """
    if not rehber_id or not ogrenci_id:
        return False
    try:
        rid = int(rehber_id)
        oid = int(ogrenci_id)
    except (TypeError, ValueError):
        return False

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            return False
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT o.rehber_id, o.ogrenci_turu, u.sorumlu_turu
            FROM {SCHEMA}.ogrenci_user_db o
            JOIN {SCHEMA}.users u ON u.user_id = :1
            WHERE o.ogrenci_id = :2
            """,
            (rid, oid),
        )
        row = cursor.fetchone()
        if not row:
            return False
        atanan_rehber_id, ogrenci_turu, sorumlu_turu = row
        if atanan_rehber_id is None or int(atanan_rehber_id) != rid:
            return False
        ogr_tur = (ogrenci_turu or "").strip().upper()
        if ogr_tur in GECERLI_OGRENCI_TURLERI:
            return ogr_tur in sorumlu_turleri_coz(sorumlu_turu)
        return True
    except Exception as e:
        print(f"⚠️ rehber_ogrenci_yetkili_mi hatası: {e}")
        return False
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def aktif_ogrenci_id_coz() -> int | None:
    """
    Giriş yapmış rehberin yetkili olduğu aktif ogrenci_id değerini veya
    doğrudan giriş yapmış öğrencinin kendi ogrenci_id değerini çözer.
    """
    ogrenci_hesap = getattr(g, "aktif_ogrenci_hesap", None)
    if ogrenci_hesap and ogrenci_hesap.get("ogrenci_id"):
        return int(ogrenci_hesap["ogrenci_id"])

    rehber = getattr(g, "aktif_rehber", None)
    if not rehber:
        return None

    raw = (
        request.args.get("ogrenci_id")
        or request.form.get("ogrenci_id")
        or session.get("aktif_ogrenci_id")
    )
    if raw and str(raw).strip().isdigit() and int(raw) > 0:
        oid = int(raw)
        if rehber_ogrenci_yetkili_mi(rehber["user_id"], oid):
            session["aktif_ogrenci_id"] = oid
            return oid

    from ogrenci_coz import ogrencileri_getir

    ogrenciler = ogrencileri_getir(
        rehber_id=rehber["user_id"],
        izinli_turler=rehber["izinli_turler"],
    )
    if ogrenciler:
        ilk_id = int(ogrenciler[0]["ogrenci_id"])
        session["aktif_ogrenci_id"] = ilk_id
        return ilk_id
    return None
