"""
Bozuk YKS/TYT/AYT deneme kayıtlarını exam_score_subjects satırlarından yeniden hesaplar
ve isteğe bağlı olarak boş kalan zayif_dersler kolonunu ders satırlarından otomatik doldurur.

Neden: _ders_dy_formdan_topla'daki yks hatası nedeniyle bir dönem YKS/TYT/AYT kayıtları
tyt_net/ayt_net NULL, total_net 0.0 ve puan ~ 100 + 0.6*OBP olarak kaydedildi.
Ders satırı (exam_score_subjects) olan kayıtlar bu scriptle düzeltilir; ders satırı
olmayan kayıtların ham D/Y verisi veritabanında bulunmadığı için yalnızca raporlanır
(isteğe bağlı olarak deneme_adi '[BOZUK-KAYIT]' ile işaretlenir).

Kullanım:
    python yks_kayit_onar.py                     # kuru çalıştırma (yalnızca raporlar)
    python yks_kayit_onar.py --uygula            # hesaplanan değerleri veritabanına yazar
    python yks_kayit_onar.py --isaretle          # ders satırı olmayan kayıtları --uygula ile birlikte işaretle
    python yks_kayit_onar.py --uygula --zayif-doldur
                                                 # boş zayif_dersler kolonlarını (LGS dahil) ders satırlarından doldur
"""

import argparse
import sys

from database import get_db_connection
from fonk import ders_netlerini_ve_ozeti_hesapla

SAYA_OZEL = {"ayt fizik", "ayt kimya", "ayt biyoloji"}
SOZE_OZEL = {
    "felsefe grubu",
    "din kültürü ve ahlak bilgisi",
    "din kulturu ve ahlak bilgisi",
    "tarih-2",
    "coğrafya-2",
    "cografya-2",
}
ISARET = "[BOZUK-KAYIT] "


def _norm(ad):
    return " ".join(str(ad or "").strip().lower().split())


def ayt_alan_tahmin_et(ders_adlari):
    """exam_scores'a ayt_alan kaydedilmediği için ders adlarından alan tahmini yapar."""
    normlar = {_norm(a) for a in ders_adlari}
    if normlar & SAYA_OZEL:
        return "SAY"
    if normlar & SOZE_OZEL:
        return "SÖZ"
    if "ayt matematik" in normlar or "ayt geometri" in normlar:
        return "EA"
    # Yalnızca EA/SÖZ ortak dersleri (edebiyat, tarih, coğrafya) girilmiş: EA varsayılır
    return "EA"


def _f(val):
    return None if val is None else float(val)


def _esit(a, b):
    """None-duyarlı, ondalık sapmayı tolere eden karşılaştırma."""
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= 0.005


def main():
    parser = argparse.ArgumentParser(description="Bozuk YKS kayıtlarını ders satırlarından yeniden hesaplar.")
    parser.add_argument("--uygula", action="store_true", help="Değişiklikleri veritabanına yazar (aksi hâlde kuru çalıştırma).")
    parser.add_argument("--isaretle", action="store_true", help="Ders satırı olmayan kayıtların deneme_adi'ni işaretle (yalnızca --uygula ile yazılır).")
    parser.add_argument("--zayif-doldur", action="store_true", help="Boş zayif_dersler kolonlarını (LGS dahil) ders satırlarından otomatik doldur.")
    args = parser.parse_args()

    connection = get_db_connection()
    if connection is None:
        print("❌ Veritabanına bağlanılamadı; script sonlandırıldı.")
        sys.exit(1)
    cursor = connection.cursor()

    tur_filtresi = "'YKS', 'TYT', 'AYT', 'LGS'" if args.zayif_doldur else "'YKS', 'TYT', 'AYT'"
    cursor.execute(
        f"""
        SELECT score_id, ogrenci_id, sinav_turu, deneme_adi, tyt_net, ayt_net,
               total_net, calculated_placement_score, obp_puani, zayif_dersler
        FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
        WHERE sinav_turu IN ({tur_filtresi})
        ORDER BY score_id
        """
    )
    kayitlar = cursor.fetchall()

    onarilan = 0
    degisen = 0
    isaretlenen = 0
    zayif_doldurulan = 0
    derssiz = []

    for row in kayitlar:
        (score_id, ogr_id, tur, deneme_adi,
         tyt_net, ayt_net, total_net, calc_score, obp_puani, mevcut_zayif) = row

        cursor.execute(
            """
            SELECT oturum, ders_adi, dogru_sayisi, yanlis_sayisi
            FROM "C##CAREER_PLANNING_ASSISTANT".exam_score_subjects
            WHERE score_id = :1
            ORDER BY detail_id
            """,
            (score_id,),
        )
        satirlar = cursor.fetchall()

        if not satirlar:
            derssiz.append((score_id, ogr_id, tur, deneme_adi))
            if args.isaretle and deneme_adi and not str(deneme_adi).startswith(ISARET.strip()):
                print(f"  #{score_id} işaretlenecek: {deneme_adi!r} -> {ISARET + deneme_adi!r}")
                if args.uygula:
                    cursor.execute(
                        """
                        UPDATE "C##CAREER_PLANNING_ASSISTANT".exam_scores
                        SET deneme_adi = :1
                        WHERE score_id = :2
                        """,
                        (ISARET + str(deneme_adi), score_id),
                    )
                isaretlenen += 1
            continue

        ders_kayitlari = [
            (ot, ad, float(d or 0), float(y or 0))
            for ot, ad, d, y in satirlar
        ]
        ayt_dersler = [ad for ot, ad, *_ in satirlar if str(ot).upper() == "AYT"]
        alan = ayt_alan_tahmin_et(ayt_dersler) if ayt_dersler else "SAY"

        _, ozet = ders_netlerini_ve_ozeti_hesapla(tur, ders_kayitlari, ayt_alan=alan)

        tur_u = (tur or "YKS").upper()

        # LGS kayıtlarında net/puan zaten doğru: yalnızca zayıf ders doldurma kapsamına girer
        if tur_u in ("YKS", "TYT", "AYT"):
            # exam_score_kaydet ile ayni kural: oturum satiri yoksa ve net 0 ise NULL korunur
            tyt_var = any(str(ot).upper() == "TYT" for ot, *_ in satirlar)
            ayt_var = any(str(ot).upper() == "AYT" for ot, *_ in satirlar)
            yeni_tyt = ozet["tyt_net"] if (tyt_var or ozet["tyt_net"] != 0) else None
            yeni_ayt = ozet["ayt_net"] if (ayt_var or ozet["ayt_net"] != 0) else None
            yeni_total = ozet["total_net"]
            temel_puan = ozet["yks_puan"] if tur_u == "YKS" else (ozet["tyt_puan"] if tur_u == "TYT" else ozet["ayt_puan"])
            obp_katkisi = (_f(obp_puani) or 0.0) * 0.6
            yeni_calc = round(min(560.0, temel_puan + obp_katkisi), 2) if temel_puan is not None else None
            degisti = (
                not _esit(yeni_tyt, tyt_net)
                or not _esit(yeni_ayt, ayt_net)
                or not _esit(yeni_total, total_net)
                or not _esit(yeni_calc, calc_score)
            )
        else:
            yeni_tyt = yeni_ayt = yeni_total = yeni_calc = None
            degisti = False

        zayif_liste = ozet.get("zayif_dersler") or []
        zayif_gerekli = bool(
            args.zayif_doldur
            and not (mevcut_zayif or "").strip()
            and zayif_liste
        )
        yeni_zayif = ", ".join(zayif_liste) if zayif_gerekli else None

        durum = "GÜNCELLENECEK" if degisti else "değişiklik yok"
        print(f"#{score_id} [{tur_u}] {deneme_adi!r} (ogr={ogr_id}, alan={alan})")
        if tur_u in ("YKS", "TYT", "AYT"):
            print(f"   eski : tyt={tyt_net} ayt={ayt_net} total={total_net} puan={calc_score}")
            print(f"   yeni : tyt={yeni_tyt} ayt={yeni_ayt} total={yeni_total} puan={yeni_calc}  -> {durum}")
        if zayif_gerekli:
            print(f"   zayıf ders eklenecek: {yeni_zayif!r}")
        elif args.zayif_doldur and not (mevcut_zayif or "").strip():
            print("   zayıf ders türetilemedi (denenmiş ders yok)")

        if degisti and args.uygula:
            cursor.execute(
                """
                UPDATE "C##CAREER_PLANNING_ASSISTANT".exam_scores
                SET tyt_net = :1,
                    ayt_net = :2,
                    total_net = :3,
                    calculated_placement_score = :4
                WHERE score_id = :5
                """,
                (yeni_tyt, yeni_ayt, yeni_total, yeni_calc, score_id),
            )
        if zayif_gerekli and args.uygula:
            cursor.execute(
                """
                UPDATE "C##CAREER_PLANNING_ASSISTANT".exam_scores
                SET zayif_dersler = :1
                WHERE score_id = :2
                """,
                (yeni_zayif, score_id),
            )
        onarilan += 1
        if degisti:
            degisen += 1
        if zayif_gerekli:
            zayif_doldurulan += 1

    print()
    print(f"Taranan kayıt                : {len(kayitlar)}")
    print(f"Ders satırı olan kayıt       : {onarilan} (net/puanı değişecek: {degisen})")
    if args.zayif_doldur:
        print(f"Zayıf dersi doldurulacak     : {zayif_doldurulan}")
    print(f"Ders satırı OLMAYAN kayıt    : {len(derssiz)}")
    for score_id, ogr_id, tur, deneme_adi in derssiz:
        print(f"   #{score_id} [{tur}] {deneme_adi!r} (ogr={ogr_id}) -> ham veri yok, yeniden hesaplanamaz")

    if args.uygula:
        connection.commit()
        print(f"\n✅ Değişiklikler kaydedildi (net/puan: {degisen} kayıt, işaret: {isaretlenen} kayıt, zayıf ders: {zayif_doldurulan} kayıt).")
    else:
        print("\n(kuru çalıştırma — hiçbir değişiklik yazılmadı; uygulamak için aynı komuta --uygula ekleyin)")

    cursor.close()
    connection.close()


if __name__ == "__main__":
    main()
