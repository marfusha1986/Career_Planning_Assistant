from database import get_db_connection
import traceback

def role_simulations_kaydet(ogrenci_id, dept_id, time_slot, task_description, outcome_summary=None):
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        insert_sim_sql = """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".role_simulations
                (ogrenci_id, dept_id, time_slot, task_description, outcome_summary)
            VALUES (:1, :2, :3, :4, :5)
        """
        cursor.execute(
            insert_sim_sql,
            (
                int(ogrenci_id),
                str(dept_id)[:100],
                str(time_slot)[:50],
                str(task_description)[:500],
                str(outcome_summary)[:500] if outcome_summary else None,
            ),
        )

        connection.commit()
        print(f"✅ Öğrenci ID {ogrenci_id} için simülasyon kaydedildi ({dept_id}).")
        return True

    except Exception as e:
        if connection:
            connection.rollback()
        print(f"❌ Simülasyon kayıt hatası: {e}")
        traceback.print_exc()
        return False

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()



def ai_eksik_tamamlama_uret(sinav_turu, ders_detaylari, zayif_dersler=None):
    """
    ders_detaylari: [(oturum, ders_adi, dogru, yanlis, ders_neti), ...]
    Hem YKS hem LGS için öncelikli eksik tamamlama adımları üretir.
    """
    tur = (sinav_turu or "YKS").upper()
    oncelikli_dersler = []

    sirali = sorted(
        ders_detaylari or [],
        key=lambda item: (item[4], -item[3]),
    )
    for _, ders_adi, d, y, net in sirali:
        if y >= 3 or net < 5:
            oncelikli_dersler.append(f"{ders_adi} (D:{d:g} / Y:{y:g}, Net:{net})")

    if zayif_dersler and zayif_dersler.strip():
        oncelikli_dersler.append(zayif_dersler.strip())

    odak_metni = (
        ", ".join(oncelikli_dersler[:3])
        if oncelikli_dersler
        else "Genel temel konular ve soru pratiği"
    )

    if tur == "LGS":
        return {
            "odak_alanlari": odak_metni,
            "tekrar_plan": f"Önce {odak_metni} başlıklarında konu özeti çıkar ve yanlış yaptığın soru tiplerini analiz et.",
            "soru_hedefi": "Her eksik konu için önce kazanım/temel sorular, ardından yeni nesil muhakeme soruları çöz.",
            "projeksiyon_notu": "Bu eksikleri tamamladığında deneme netin ve yüzdelik dilim projeksiyonun üst banda doğru iyileşir.",
        }

    return {
        "odak_alanlari": odak_metni,
        "tekrar_plan": f"Önce {odak_metni} başlıklarında kısa konu tekrarı yap ve yanlış defterine hatalarını işle.",
        "soru_hedefi": "TYT/AYT temel soru bankasından kademeli set çözüp süre tutarak branş denemesi ekle.",
        "projeksiyon_notu": "Eksik ders netleri arttıkça tahmini yerleştirme puanın ve hedef meslek/bölüm eşleşmen güçlenir.",
    }


def skill_gaps_birlesik_kaydet(ogrenci_id, alan_adi, test_puani):
    """
    Son deneme sonucu (exam_scores) ile test puanı (user_test_results)
    birleştirilince skill_gaps kaydeder.
    """
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT sinav_turu, tyt_net, ayt_net, obp_puani, calculated_placement_score,
                   lgs_net, yuzdelik_dilim, zayif_dersler, score_id
            FROM "C##CAREER_PLANNING_ASSISTANT".exam_scores
            WHERE ogrenci_id = :1
            ORDER BY score_id DESC
            FETCH FIRST 1 ROWS ONLY
            """,
            (int(ogrenci_id),),
        )
        son_deneme = cursor.fetchone()

        test_skoru = max(0.0, min(100.0, float(test_puani or 0.0)))
        deneme_skoru_100 = test_skoru
        sinav_etiketi = "YKS"
        zayif_dersler = None
        konu_eksikleri_metni = None

        if son_deneme:
            (
                sinav_turu,
                tyt_net,
                ayt_net,
                obp_puani,
                calc_score,
                lgs_net,
                yuzdelik_dilim,
                zayif_dersler,
                son_score_id,
            ) = son_deneme
            try:
                cursor.execute(
                    """
                    SELECT ders_adi, konu_adi
                    FROM "C##CAREER_PLANNING_ASSISTANT".exam_score_topics
                    WHERE score_id = :1 AND eksik_durumu <> 'IYI'
                    ORDER BY yanlis_sayisi DESC, topic_id ASC
                    FETCH FIRST 4 ROWS ONLY
                    """,
                    (int(son_score_id),),
                )
                konu_satirlari = cursor.fetchall()
                if konu_satirlari:
                    konu_eksikleri_metni = ", ".join(
                        f"{r[0]}: {r[1]}" for r in konu_satirlari if r[0] and r[1]
                    )
            except Exception:
                konu_eksikleri_metni = None
            sinav_etiketi = (sinav_turu or "YKS").upper()

            if sinav_etiketi == "LGS":
                if calc_score is not None:
                    tahmini_lgs_puan = float(calc_score)
                    deneme_skoru_100 = max(
                        0.0, min(100.0, ((tahmini_lgs_puan - 100.0) / 400.0) * 100.0)
                    )
                elif lgs_net is not None:
                    from fonk import _lgs_net_ten_puan_ve_dilim
                    tahmini_lgs_puan, _ = _lgs_net_ten_puan_ve_dilim(float(lgs_net))
                    deneme_skoru_100 = max(
                        0.0, min(100.0, ((tahmini_lgs_puan - 100.0) / 400.0) * 100.0)
                    )
                elif yuzdelik_dilim is not None:
                    deneme_skoru_100 = max(
                        0.0, min(100.0, 100.0 - float(yuzdelik_dilim))
                    )
            else:
                if calc_score is not None:
                    deneme_skoru_100 = max(
                        0.0, min(100.0, ((float(calc_score) - 100.0) / 400.0) * 100.0)
                    )
                else:
                    t_norm = min(1.0, max(0.0, float(tyt_net or 0.0) / 120.0)) * 55.0
                    a_norm = min(1.0, max(0.0, float(ayt_net or 0.0) / 80.0)) * 35.0
                    o_norm = (
                        min(1.0, max(0.0, max(0.0, float(obp_puani or 50.0) - 50.0) / 50.0))
                        * 10.0
                    )
                    deneme_skoru_100 = round(t_norm + a_norm + o_norm, 2)

        birlesik_skor = round((deneme_skoru_100 * 0.5) + (test_skoru * 0.5), 2)

        if birlesik_skor < 45:
            potansiyel = "Temel / Gelişime Açık"
        elif birlesik_skor < 75:
            potansiyel = "Orta - Güçlenen"
        else:
            potansiyel = "Yüksek Potansiyel"

        eksik_ozet = (
            konu_eksikleri_metni
            if konu_eksikleri_metni
            else (
                zayif_dersler.strip()
                if zayif_dersler and zayif_dersler.strip()
                else (
                    "TYT/AYT temel konular ve süre yönetimi"
                    if sinav_etiketi == "YKS"
                    else f"{alan_adi} temel kavram ve uygulama pratiği"
                )
            )
        )

        if sinav_etiketi == "YKS":
            eksik_beceri = (
                f"[YKS] {eksik_ozet} - Konu kavrama, branş neti ve AYT geçiş dengesi"
            )
            edinim_yolu = (
                f"1) YKS denemesindeki {eksik_ozet} eksiklerini kısa konu tekrarı ve temel soru bankasıyla kapat; "
                f"2) {alan_adi} alanında düzenli TYT/AYT deneme analizi ve yanlış defteriyle birleşik puanını kademeli artır."
            )
        elif sinav_etiketi == "LGS":
            eksik_beceri = (
                f"[LGS] {eksik_ozet} — Okuduğunu anlama, yeni nesil muhakeme ve zaman yönetimi"
            )
            edinim_yolu = (
                f"1) LGS denemesindeki {eksik_ozet} başlıklarında temel kavram ve adım adım soru çözümü yap; "
                f"2) {alan_adi} ve sınav pratiğinde süre tutarak deneme çözüp yanlışlarını konu bazlı işle."
            )
        else:
            eksik_beceri = (
                f"{eksik_ozet} — Temel kavram kavrama, uygulama ve düzenli tekrar"
            )
            edinim_yolu = (
                f"1) {eksik_ozet} tarafındaki eksikleri kısa tekrar ve temel sorularla tamamla; "
                f"2) {alan_adi} alanında düzenli pratik ve analizle ilerle."
            )

        cursor.execute(
            """
            INSERT INTO "C##CAREER_PLANNING_ASSISTANT".skill_gaps
                (ogrenci_id, alan_adi, potansiyel_seviye, birlesik_skor, eksik_beceri, edinim_yolu)
            VALUES (:1, :2, :3, :4, :5, :6)
            """,
            (
                int(ogrenci_id),
                alan_adi,
                potansiyel,
                birlesik_skor,
                eksik_beceri[:250],
                edinim_yolu[:500],
            ),
        )
        connection.commit()
        print(
            f"✅ skill_gaps kaydedildi ({sinav_etiketi}) -> Öğrenci: {ogrenci_id}, Skor: {birlesik_skor}, Potansiyel: {potansiyel}"
        )
        return birlesik_skor, potansiyel

    except Exception as e:
        if connection:
            connection.rollback()
        print(f"❌ skill_gaps kayıt hatası: {e}")
        traceback.print_exc()
        return None, None

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def _skill_gaps_getir(ogrenci_id):
    connection = get_db_connection()
    if not connection:
        return []
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT gap_id, alan_adi, potansiyel_seviye, birlesik_skor, eksik_beceri, edinim_yolu, created_at
        FROM "C##CAREER_PLANNING_ASSISTANT".skill_gaps
        WHERE ogrenci_id = :1
        ORDER BY gap_id DESC
        """,
        (int(ogrenci_id),),
    )
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return rows


