"""
Mükerrer (Çift) Deneme Kaydı Önleme ve Temizleme Modülü.

Hem yeni deneme kayıtlarında (manuel giriş, Karne SS/PDF, optik okuma) aynı denemenin
ikinci kez kaydedilmesini engeller, hem de veritabanında daha önce iki kez yüklenmiş
tekrar deneme kayıtlarını güvenli biçimde tespit edip kaldırır.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import re
from typing import Any

from database import get_db_connection

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'
_TR_CEVIRI = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


class DuplicateDenemeError(ValueError):
    """Aynı deneme ikinci kez kaydedilmeye çalışıldığında fırlatılır."""


def deneme_adi_normalize(deneme_adi: str | None) -> str:
    """Deneme adını büyük/küçük harf, Türkçe karakter ve noktalama farklarından arındırır."""
    temiz = str(deneme_adi or "").strip().translate(_TR_CEVIRI).lower()
    temiz = re.sub(r"[^a-z0-9]+", " ", temiz)
    return " ".join(temiz.split())


def _ders_imzasi_olustur(ders_kayitlari: list[tuple] | None) -> tuple[tuple[str, str, float, float], ...]:
    """[(oturum, ders_adi, d, y), ...] bilgisinden karşılaştırılabilir sıralı imza üretir."""
    parcalar = []
    for item in ders_kayitlari or []:
        if len(item) < 4:
            continue
        ot = str(item[0] or "").strip().upper()
        ad = deneme_adi_normalize(str(item[1] or ""))
        d = round(float(item[2] or 0.0), 1)
        y = round(float(item[3] or 0.0), 1)
        if d > 0.0 or y > 0.0:
            parcalar.append((ot, ad, d, y))
    parcalar.sort()
    return tuple(parcalar)


def _db_deneme_ders_imzasi(cursor, score_id: int) -> tuple[tuple[str, str, float, float], ...]:
    cursor.execute(
        f"""
        SELECT oturum, ders_adi, dogru_sayisi, yanlis_sayisi
        FROM {SCHEMA}.exam_score_subjects
        WHERE score_id = :1
        """,
        (int(score_id),),
    )
    return _ders_imzasi_olustur(cursor.fetchall())


def _interaktif_cozum_mu(norm_ad: str) -> bool:
    return "ogrenci cozumu" in norm_ad


def mukerrer_deneme_bul(
    cursor,
    ogrenci_id: int,
    sinav_turu: str,
    deneme_adi: str,
    exam_year: int = 2026,
    total_net: float | None = None,
    calculated_placement_score: float | None = None,
    ders_kayitlari: list[tuple] | None = None,
    deneme_id: int | None = None,
) -> dict[str, Any] | None:
    """
    Aynı öğrenci için daha önce kaydedilmiş eşdeğer bir deneme olup olmadığını kontrol eder.
    Eşleşme varsa {'score_id', 'deneme_adi', 'sebep'} döndürür; yoksa None.
    """
    norm_yeni = deneme_adi_normalize(deneme_adi)
    if not norm_yeni or not ogrenci_id:
        return None

    tur_u = (sinav_turu or "YKS").strip().upper()
    yil = int(exam_year or 2026)
    interaktif_mi = _interaktif_cozum_mu(norm_yeni)

    cursor.execute(
        f"""
        SELECT score_id, deneme_adi, total_net, calculated_placement_score, deneme_id, created_at
        FROM {SCHEMA}.exam_scores
        WHERE ogrenci_id = :1
          AND UPPER(sinav_turu) = :2
          AND NVL(exam_year, 2026) = :3
        ORDER BY score_id ASC
        """,
        (int(ogrenci_id), tur_u, yil),
    )
    mevcutlar = cursor.fetchall()
    if not mevcutlar:
        return None

    yeni_imza = _ders_imzasi_olustur(ders_kayitlari)
    simdi = datetime.now()

    for r_sid, r_ad, r_net, r_puan, r_deneme_id, r_tarih in mevcutlar:
        r_sid = int(r_sid)
        r_norm = deneme_adi_normalize(r_ad)

        # 1) Sistem deneme ID eşleşmesi (etkileşimli öğrenci çözümü değilse)
        if deneme_id and r_deneme_id and int(deneme_id) == int(r_deneme_id) and not interaktif_mi:
            return {
                "score_id": r_sid,
                "deneme_adi": r_ad or "",
                "sebep": "Aynı sistem denemesi bu öğrenci için zaten kayıtlı.",
            }

        # 2) Normalize deneme adı eşleşmesi
        if r_norm == norm_yeni:
            if interaktif_mi:
                # Öğrenci aynı hazır denemeyi farklı zamanda tekrar çözebilir;
                # sadece 60 saniye içindeki çift gönderim / birebir aynı net engellenir.
                yakin_zaman = isinstance(r_tarih, datetime) and abs((simdi - r_tarih).total_seconds()) <= 60
                ayni_net = (
                    total_net is not None
                    and r_net is not None
                    and abs(float(r_net) - float(total_net)) <= 0.05
                )
                if yakin_zaman and ayni_net:
                    return {
                        "score_id": r_sid,
                        "deneme_adi": r_ad or "",
                        "sebep": "Çift gönderim tespit edildi.",
                    }
            else:
                return {
                    "score_id": r_sid,
                    "deneme_adi": r_ad or "",
                    "sebep": f"'{r_ad}' denemesi bu öğrenci için zaten kayıtlı.",
                }

        # 3) Farklı başlık yazılsa bile aynı net + puan + ders D/Y imzası eşleşmesi
        if not interaktif_mi and len(yeni_imza) >= 2 and total_net is not None and r_net is not None:
            net_esit = abs(float(r_net) - float(total_net)) <= 0.05
            puan_esit = (
                calculated_placement_score is None
                or r_puan is None
                or abs(float(r_puan) - float(calculated_placement_score)) <= 0.1
            )
            if net_esit and puan_esit:
                mevcut_imza = _db_deneme_ders_imzasi(cursor, r_sid)
                if mevcut_imza and mevcut_imza == yeni_imza:
                    return {
                        "score_id": r_sid,
                        "deneme_adi": r_ad or "",
                        "sebep": f"Aynı ders doğru/yanlış ve net dağılımına sahip deneme ('{r_ad}') zaten kayıtlı.",
                    }

    return None


def mukerrer_denemeleri_analiz_et(
    cursor,
    ogrenci_id: int | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    """
    exam_scores tablosundaki mükerrer deneme gruplarını tespit eder.
    Dönüş: (incelenen_kayit_sayisi, [{'ogrenci_id', 'tutulan', 'silinecekler', 'sebep'}, ...])
    """
    if ogrenci_id is not None:
        cursor.execute(
            f"""
            SELECT e.score_id, e.ogrenci_id, UPPER(e.sinav_turu), NVL(e.exam_year, 2026),
                   e.deneme_adi, e.total_net, e.calculated_placement_score,
                   NVL(e.optik_okundu_mu, 0), e.created_at,
                   (SELECT COUNT(*) FROM {SCHEMA}.exam_score_subjects s WHERE s.score_id = e.score_id),
                   (SELECT COUNT(*) FROM {SCHEMA}.exam_score_topics t WHERE t.score_id = e.score_id)
            FROM {SCHEMA}.exam_scores e
            WHERE e.ogrenci_id = :1
            ORDER BY e.ogrenci_id ASC, e.score_id ASC
            """,
            (int(ogrenci_id),),
        )
    else:
        cursor.execute(
            f"""
            SELECT e.score_id, e.ogrenci_id, UPPER(e.sinav_turu), NVL(e.exam_year, 2026),
                   e.deneme_adi, e.total_net, e.calculated_placement_score,
                   NVL(e.optik_okundu_mu, 0), e.created_at,
                   (SELECT COUNT(*) FROM {SCHEMA}.exam_score_subjects s WHERE s.score_id = e.score_id),
                   (SELECT COUNT(*) FROM {SCHEMA}.exam_score_topics t WHERE t.score_id = e.score_id)
            FROM {SCHEMA}.exam_scores e
            ORDER BY e.ogrenci_id ASC, e.score_id ASC
            """
        )

    satirlar = cursor.fetchall()
    if not satirlar:
        return 0, []

    kayitlar = []
    for r in satirlar:
        sid = int(r[0])
        kayitlar.append(
            {
                "score_id": sid,
                "ogrenci_id": int(r[1]),
                "sinav_turu": str(r[2] or "YKS").upper(),
                "exam_year": int(r[3] or 2026),
                "deneme_adi": r[4] or "",
                "norm_ad": deneme_adi_normalize(r[4]),
                "total_net": float(r[5]) if r[5] is not None else None,
                "puan": float(r[6]) if r[6] is not None else None,
                "optik_okundu_mu": int(r[7] or 0),
                "created_at": r[8],
                "ders_sayisi": int(r[9] or 0),
                "konu_sayisi": int(r[10] or 0),
                "ders_imzasi": _db_deneme_ders_imzasi(cursor, sid),
            }
        )

    # Önce normalize ad bazlı grupla, ardından aynı D/Y imzası olanları birleştir
    gruplar: list[tuple[str, list[dict[str, Any]]]] = []
    atanan: set[int] = set()

    for i, k in enumerate(kayitlar):
        if k["score_id"] in atanan:
            continue
        grup = [k]
        atanan.add(k["score_id"])
        sebep = "Aynı deneme adı"

        for j in range(i + 1, len(kayitlar)):
            d = kayitlar[j]
            if d["score_id"] in atanan:
                continue
            if (
                d["ogrenci_id"] != k["ogrenci_id"]
                or d["sinav_turu"] != k["sinav_turu"]
                or d["exam_year"] != k["exam_year"]
            ):
                continue

            ayni_ad = bool(k["norm_ad"] and k["norm_ad"] == d["norm_ad"])
            interaktif = _interaktif_cozum_mu(k["norm_ad"])

            ayni_imza = (
                len(k["ders_imzasi"]) >= 2
                and k["ders_imzasi"] == d["ders_imzasi"]
                and k["total_net"] is not None
                and d["total_net"] is not None
                and abs(k["total_net"] - d["total_net"]) <= 0.05
            )

            if ayni_ad and not interaktif:
                grup.append(d)
                atanan.add(d["score_id"])
                sebep = "Aynı deneme adı (tekrar yükleme)"
            elif ayni_ad and interaktif and ayni_imza:
                zaman_farki = (
                    abs((d["created_at"] - k["created_at"]).total_seconds())
                    if isinstance(d["created_at"], datetime) and isinstance(k["created_at"], datetime)
                    else 9999
                )
                if zaman_farki <= 60:
                    grup.append(d)
                    atanan.add(d["score_id"])
                    sebep = "Çift gönderim"
            elif not interaktif and ayni_imza and (
                k["puan"] is None or d["puan"] is None or abs(k["puan"] - d["puan"]) <= 0.1
            ):
                grup.append(d)
                atanan.add(d["score_id"])
                sebep = "Birebir aynı ders D/Y ve net dağılımı"

        if len(grup) > 1:
            # En zengin ve en eski kaydı tut
            grup.sort(
                key=lambda x: (
                    -x["optik_okundu_mu"],
                    -x["konu_sayisi"],
                    -x["ders_sayisi"],
                    x["score_id"],
                )
            )
            gruplar.append(
                (
                    sebep,
                    grup,
                )
            )

    sonuc_gruplari = []
    for sebep, grp in gruplar:
        sonuc_gruplari.append(
            {
                "ogrenci_id": grp[0]["ogrenci_id"],
                "tutulan": grp[0],
                "silinecekler": grp[1:],
                "sebep": sebep,
            }
        )
    return len(kayitlar), sonuc_gruplari


def _score_id_kaydini_sil(cursor, score_id: int):
    sid = int(score_id)
    for tablo, kolon in (
        ("OGRENCI_YANLIS_HAVUZU", "SCORE_ID"),
        ("YANLIS_SORU_TEKRAR_GECMISI", "KAYNAK_SCORE_ID"),
        ("OGRENCI_COZUM_KAYITLARI", "SCORE_ID"),
        ("EXAM_SCORE_TOPICS", "SCORE_ID"),
        ("EXAM_SCORE_SUBJECTS", "SCORE_ID"),
        ("EXAM_SCORES", "SCORE_ID"),
    ):
        try:
            cursor.execute(f"DELETE FROM {SCHEMA}.{tablo} WHERE {kolon} = :1", (sid,))
        except Exception:
            pass


def mukerrer_denemeleri_temizle(
    ogrenci_id: int | None = None,
    kuru_calistirma: bool = False,
) -> dict[str, Any]:
    """
    Veritabanındaki mükerrer (2+ kez yüklenmiş) denemeleri bulur ve fazlalıkları temizler.
    """
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if not connection:
            raise RuntimeError("Veritabanına bağlanılamadı.")
        cursor = connection.cursor()

        incelenen, gruplar = mukerrer_denemeleri_analiz_et(cursor, ogrenci_id=ogrenci_id)
        silinenler = []
        kalanlar = []

        for grp in gruplar:
            tut = grp["tutulan"]
            kalanlar.append(
                {
                    "score_id": tut["score_id"],
                    "ogrenci_id": tut["ogrenci_id"],
                    "deneme_adi": tut["deneme_adi"],
                    "total_net": tut["total_net"],
                }
            )
            for sil in grp["silinecekler"]:
                if not kuru_calistirma:
                    _score_id_kaydini_sil(cursor, sil["score_id"])
                silinenler.append(
                    {
                        "score_id": sil["score_id"],
                        "ogrenci_id": sil["ogrenci_id"],
                        "deneme_adi": sil["deneme_adi"],
                        "total_net": sil["total_net"],
                        "sebep": grp["sebep"],
                        "tutulan_score_id": tut["score_id"],
                    }
                )

        if not kuru_calistirma and silinenler:
            connection.commit()

        return {
            "incelenen_kayit": incelenen,
            "tekrar_grup_sayisi": len(gruplar),
            "silinen_sayisi": len(silinenler),
            "silinenler": silinenler,
            "kalanlar": kalanlar,
            "kuru_calistirma": kuru_calistirma,
        }
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mükerrer deneme kayıtlarını tarar ve temizler.")
    parser.add_argument("--ogrenci-id", type=int, default=None, help="Yalnızca belirtilen öğrenciyi tara.")
    parser.add_argument("--dry-run", action="store_true", help="Silmeden sadece raporla.")
    args = parser.parse_args()

    rapor = mukerrer_denemeleri_temizle(
        ogrenci_id=args.ogrenci_id,
        kuru_calistirma=args.dry_run,
    )
    print(
        f"İncelenen: {rapor['incelenen_kayit']} | Mükerrer grup: {rapor['tekrar_grup_sayisi']} | "
        f"{'Silinecek' if args.dry_run else 'Silinen'}: {rapor['silinen_sayisi']}"
    )
    for s in rapor["silinenler"]:
        print(
            f"  - score_id={s['score_id']} (ogr={s['ogrenci_id']}) '{s['deneme_adi']}' "
            f"[{s['total_net']}N] -> tutulan #{s['tutulan_score_id']} ({s['sebep']})"
        )
