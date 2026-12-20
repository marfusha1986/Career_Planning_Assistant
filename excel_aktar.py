import argparse
import atexit
from datetime import date, datetime
import io
import os
import re
import threading
import time
from xml.sax.saxutils import escape
import zipfile

from database import get_db_connection, commit_sonrasi_kanca_kaydet

SCHEMA = '"C##CAREER_PLANNING_ASSISTANT"'
PROJE_KOKU = os.path.dirname(os.path.abspath(__file__))

_GECERSIZ_XML_KARAKTERLER = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_EXCEL_SAYFA_YASAK = re.compile(r"[:\\/?*\[\]]")


def _xml_temiz(deger) -> str:
    if deger is None:
        return ""
    if isinstance(deger, datetime):
        metin = deger.strftime("%Y-%m-%d %H:%M:%S")
    elif isinstance(deger, date):
        metin = deger.strftime("%Y-%m-%d")
    else:
        metin = str(deger)
    metin = _GECERSIZ_XML_KARAKTERLER.sub("", metin)
    # Excel tek hücre maksimum 32767 karakter destekler
    if len(metin) > 32000:
        metin = metin[:31997] + "..."
    return escape(metin)


def _sutun_harfi(indeks_1_tabanli: int) -> str:
    sonuc = []
    n = indeks_1_tabanli
    while n > 0:
        n, rem = divmod(n - 1, 26)
        sonuc.append(chr(65 + rem))
    return "".join(reversed(sonuc))


def _sayfa_adi_temizle(ad: str, mevcutlar: set[str]) -> str:
    temiz = _EXCEL_SAYFA_YASAK.sub("_", (ad or "Sayfa").strip())[:31] or "Sayfa"
    aday = temiz
    sayac = 2
    while aday.lower() in mevcutlar:
        ek = f"_{sayac}"
        aday = f"{temiz[: 31 - len(ek)]}{ek}"
        sayac += 1
    mevcutlar.add(aday.lower())
    return aday


def xlsx_sayfalardan_uret(sayfalar: list[dict]) -> bytes:
    """
    Saf Python ile standart OpenXML (.xlsx) çalışma kitabı üretir.
    Her sayfa öğesi: {"ad": str, "basliklar": list[str], "satirlar": list[list|tuple]}
    """
    if not sayfalar:
        sayfalar = [{"ad": "Bos", "basliklar": ["Bilgi"], "satirlar": [["Kayıt bulunamadı"]]}]

    gorulen_adlar: set[str] = set()
    hazir_sayfalar = []
    for s in sayfalar:
        hazir_sayfalar.append(
            {
                "ad": _sayfa_adi_temizle(s.get("ad", "Sayfa"), gorulen_adlar),
                "basliklar": list(s.get("basliklar") or []),
                "satirlar": list(s.get("satirlar") or []),
            }
        )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        sheet_overrides = "\n".join(
            f'  <Override PartName="/xl/worksheets/sheet{i}.xml" '
            f'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(hazir_sayfalar) + 1)
        )
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
            '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
            '  <Default Extension="xml" ContentType="application/xml"/>\n'
            '  <Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>\n'
            '  <Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>\n'
            f"{sheet_overrides}\n"
            "</Types>"
        )
        zf.writestr("[Content_Types].xml", content_types)

        root_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
            '  <Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/>\n'
            "</Relationships>"
        )
        zf.writestr("_rels/.rels", root_rels)

        sheets_xml = "\n".join(
            f'    <sheet name="{escape(s["ad"])}" sheetId="{i}" r:id="rId{i}"/>'
            for i, s in enumerate(hazir_sayfalar, start=1)
        )
        workbook_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">\n'
            "  <sheets>\n"
            f"{sheets_xml}\n"
            "  </sheets>\n"
            "</workbook>"
        )
        zf.writestr("xl/workbook.xml", workbook_xml)

        wb_rels = "\n".join(
            f'  <Relationship Id="rId{i}" '
            f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(hazir_sayfalar) + 1)
        )
        styles_rel_id = len(hazir_sayfalar) + 1
        workbook_rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
            f"{wb_rels}\n"
            f'  <Relationship Id="rId{styles_rel_id}" '
            f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            f'Target="styles.xml"/>\n'
            "</Relationships>"
        )
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)

        styles_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\n'
            '  <fonts count="2">\n'
            '    <font><sz val="11"/><name val="Calibri"/></font>\n'
            '    <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>\n'
            "  </fonts>\n"
            '  <fills count="3">\n'
            '    <fill><patternFill patternType="none"/></fill>\n'
            '    <fill><patternFill patternType="gray125"/></fill>\n'
            '    <fill><patternFill patternType="solid"><fgColor rgb="FF312E81"/><bgColor indexed="64"/></patternFill></fill>\n'
            "  </fills>\n"
            '  <borders count="1">\n'
            '    <border><left/><right/><top/><bottom/><diagonal/></border>\n'
            "  </borders>\n"
            '  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>\n'
            '  <cellXfs count="2">\n'
            '    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>\n'
            '    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>\n'
            "  </cellXfs>\n"
            "</styleSheet>"
        )
        zf.writestr("xl/styles.xml", styles_xml)

        for idx, sayfa in enumerate(hazir_sayfalar, start=1):
            basliklar = sayfa["basliklar"]
            satirlar = sayfa["satirlar"]
            kol_sayisi = max(
                len(basliklar),
                max((len(r) for r in satirlar), default=0),
                1,
            )
            genislikler = [12.0] * kol_sayisi
            for c_i, b in enumerate(basliklar):
                genislikler[c_i] = max(genislikler[c_i], min(44.0, len(str(b)) + 4.0))

            xml_satirlar = []
            # Başlık satırı
            if basliklar:
                hucreler = []
                for c_i, b in enumerate(basliklar, start=1):
                    ref = f"{_sutun_harfi(c_i)}1"
                    hucreler.append(
                        f'<c r="{ref}" t="inlineStr" s="1"><is><t>{_xml_temiz(b)}</t></is></c>'
                    )
                xml_satirlar.append(f'<row r="1">{"".join(hucreler)}</row>')
                baslangic_satir = 2
            else:
                baslangic_satir = 1

            for r_offset, satir in enumerate(satirlar):
                r_no = baslangic_satir + r_offset
                hucreler = []
                for c_i, val in enumerate(satir, start=1):
                    if c_i <= kol_sayisi and val is not None:
                        genislikler[c_i - 1] = max(
                            genislikler[c_i - 1],
                            min(48.0, len(str(val)[:44]) + 3.0),
                        )
                    ref = f"{_sutun_harfi(c_i)}{r_no}"
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        hucreler.append(f'<c r="{ref}" t="n"><v>{val}</v></c>')
                    elif val is not None:
                        hucreler.append(
                            f'<c r="{ref}" t="inlineStr"><is><t>{_xml_temiz(val)}</t></is></c>'
                        )
                xml_satirlar.append(f'<row r="{r_no}">{"".join(hucreler)}</row>')

            cols_xml = "".join(
                f'<col min="{i}" max="{i}" width="{round(w, 1)}" customWidth="1"/>'
                for i, w in enumerate(genislikler, start=1)
            )
            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\n'
                '  <sheetViews><sheetView workbookViewId="0">'
                '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                "</sheetView></sheetViews>\n"
                f"  <cols>{cols_xml}</cols>\n"
                f'  <sheetData>{"".join(xml_satirlar)}</sheetData>\n'
                "</worksheet>"
            )
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", sheet_xml)

    return buf.getvalue()


def _sorgu_sayfasi_cek(cursor, sayfa_adi: str, sql: str, params: tuple = ()) -> dict:
    try:
        cursor.execute(sql, params)
        basliklar = [d[0] for d in (cursor.description or [])]
        ham_satirlar = cursor.fetchall()
        satirlar = []
        for r in ham_satirlar:
            temiz_satir = []
            for v in r:
                # Oracle LOB nesnelerini metne çevir
                if hasattr(v, "read"):
                    try:
                        v = v.read()
                    except Exception:
                        v = str(v)
                temiz_satir.append(v)
            satirlar.append(temiz_satir)
        return {"ad": sayfa_adi, "basliklar": basliklar, "satirlar": satirlar}
    except Exception as e:
        return {
            "ad": sayfa_adi,
            "basliklar": ["Tablo", "Durum"],
            "satirlar": [[sayfa_adi, f"Okunamadı: {e}"]],
        }


def veritabani_excel_bytes_uret(rehber_id: int | None = None) -> tuple[bytes, dict]:
    """
    Oracle veritabanındaki tüm tabloları çok sekmeli Excel (.xlsx) dosyasına çevirir.
    rehber_id verilirse yalnızca ilgili rehberin öğrencileri ve verileri aktarılır.
    """
    connection = get_db_connection(senkron_izle=False)
    if not connection:
        raise RuntimeError("Oracle veritabanına bağlanılamadı.")

    cursor = None
    try:
        cursor = connection.cursor()
        veri_sayfalari = []

        if rehber_id is not None:
            rid = int(rehber_id)
            ogr_kosul = "WHERE o.rehber_id = :1"
            ogr_params = (rid,)
            veri_sayfalari.append(
                _sorgu_sayfasi_cek(
                    cursor,
                    "Rehber_Bilgisi",
                    f"""
                    SELECT user_id, first_name, last_name, email, rehber_unvani,
                           rehber_contact, sorumlu_turu, created_at
                    FROM {SCHEMA}.users
                    WHERE user_id = :1
                    """,
                    (rid,),
                )
            )
        else:
            ogr_kosul = ""
            ogr_params = ()
            veri_sayfalari.append(
                _sorgu_sayfasi_cek(
                    cursor,
                    "Rehberler",
                    f"""
                    SELECT user_id, first_name, last_name, email, rehber_unvani,
                           rehber_contact, sorumlu_turu, created_at
                    FROM {SCHEMA}.users
                    ORDER BY user_id ASC
                    """,
                )
            )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Ogrenciler",
                f"""
                SELECT o.ogrenci_id, o.ad, o.soyad, o.tc_kimlik, o.ogrenci_turu,
                       o.rehber_id, o.created_at
                FROM {SCHEMA}.ogrenci_user_db o
                {ogr_kosul}
                ORDER BY o.ogrenci_id ASC
                """,
                ogr_params,
            )
        )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Denemeler",
                f"""
                SELECT e.score_id, e.ogrenci_id, o.ad || ' ' || o.soyad AS ogrenci_ad_soyad,
                       e.sinav_turu, e.deneme_adi, e.exam_year, e.tyt_net, e.ayt_net,
                       e.lgs_net, e.total_net, e.calculated_placement_score,
                       e.obp_puani, e.yuzdelik_dilim, e.zayif_dersler,
                       e.toplam_soru, e.toplam_dogru, e.toplam_yanlis, e.toplam_bos,
                       e.optik_okundu_mu, e.created_at
                FROM {SCHEMA}.exam_scores e
                JOIN {SCHEMA}.ogrenci_user_db o ON o.ogrenci_id = e.ogrenci_id
                {ogr_kosul}
                ORDER BY e.score_id DESC
                """,
                ogr_params,
            )
        )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Ders_Netleri",
                f"""
                SELECT s.detail_id, s.score_id, e.ogrenci_id, o.ad || ' ' || o.soyad AS ogrenci_ad_soyad,
                       e.deneme_adi, s.oturum, s.ders_adi,
                       s.dogru_sayisi, s.yanlis_sayisi, s.bos_sayisi, s.ders_neti
                FROM {SCHEMA}.exam_score_subjects s
                JOIN {SCHEMA}.exam_scores e ON e.score_id = s.score_id
                JOIN {SCHEMA}.ogrenci_user_db o ON o.ogrenci_id = e.ogrenci_id
                {ogr_kosul}
                ORDER BY s.score_id DESC, s.detail_id ASC
                """,
                ogr_params,
            )
        )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Konu_Eksikleri",
                f"""
                SELECT t.topic_id, t.score_id, t.ogrenci_id, o.ad || ' ' || o.soyad AS ogrenci_ad_soyad,
                       t.oturum, t.ders_adi, t.konu_adi, t.dogru_sayisi,
                       t.yanlis_sayisi, t.bos_sayisi, t.eksik_durumu, t.soru_notu, t.created_at
                FROM {SCHEMA}.exam_score_topics t
                JOIN {SCHEMA}.ogrenci_user_db o ON o.ogrenci_id = t.ogrenci_id
                {ogr_kosul}
                ORDER BY t.score_id DESC, t.topic_id ASC
                """,
                ogr_params,
            )
        )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Kariyer_Testleri",
                f"""
                SELECT r.result_id, r.ogrenci_id, o.ad || ' ' || o.soyad AS ogrenci_ad_soyad,
                       r.category_name, r.score_percentage, r.ilgi_kariyeri, r.created_at
                FROM {SCHEMA}.user_test_results r
                JOIN {SCHEMA}.ogrenci_user_db o ON o.ogrenci_id = r.ogrenci_id
                {ogr_kosul}
                ORDER BY r.result_id DESC
                """,
                ogr_params,
            )
        )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Beceri_Aciklari",
                f"""
                SELECT g.gap_id, g.ogrenci_id, o.ad || ' ' || o.soyad AS ogrenci_ad_soyad,
                       g.alan_adi, g.potansiyel_seviye, g.birlesik_skor,
                       g.eksik_beceri, g.edinim_yolu, g.created_at
                FROM {SCHEMA}.skill_gaps g
                JOIN {SCHEMA}.ogrenci_user_db o ON o.ogrenci_id = g.ogrenci_id
                {ogr_kosul}
                ORDER BY g.gap_id DESC
                """,
                ogr_params,
            )
        )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Rol_Simulasyonlari",
                f"""
                SELECT rs.sim_id, rs.ogrenci_id, o.ad || ' ' || o.soyad AS ogrenci_ad_soyad,
                       rs.dept_id, rs.time_slot, rs.task_description, rs.outcome_summary, rs.created_at
                FROM {SCHEMA}.role_simulations rs
                JOIN {SCHEMA}.ogrenci_user_db o ON o.ogrenci_id = rs.ogrenci_id
                {ogr_kosul}
                ORDER BY rs.sim_id DESC
                """,
                ogr_params,
            )
        )

        veri_sayfalari.append(
            _sorgu_sayfasi_cek(
                cursor,
                "Cozulen_Sorular",
                f"""
                SELECT q.gecmis_id, q.ogrenci_id, o.ad || ' ' || o.soyad AS ogrenci_ad_soyad,
                       q.sinav_turu, q.ders_adi, q.konu_adi, q.zorluk_seviyesi,
                       q.kaynak_etiket, q.olusturma_tarihi
                FROM {SCHEMA}.ogrenci_soru_gecmisi q
                JOIN {SCHEMA}.ogrenci_user_db o ON o.ogrenci_id = q.ogrenci_id
                {ogr_kosul}
                ORDER BY q.gecmis_id DESC
                """,
                ogr_params,
            )
        )

        if rehber_id is None:
            veri_sayfalari.append(
                _sorgu_sayfasi_cek(
                    cursor,
                    "Deneme_Tanimlari",
                    f"""
                    SELECT deneme_id, deneme_adi, sinav_turu, ayt_alan, exam_year,
                           kitapcik, toplam_soru, created_by_rehber_id, kaynak_dosya_adi, created_at
                    FROM {SCHEMA}.deneme_tanimlari
                    ORDER BY deneme_id DESC
                    """,
                )
            )
            veri_sayfalari.append(
                _sorgu_sayfasi_cek(
                    cursor,
                    "Bolum_Katalogu",
                    f"""
                    SELECT dept_id, dept_name, dept_type, difficulty_level,
                           work_environment, salary_potential, future_trend_score
                    FROM {SCHEMA}.departments
                    ORDER BY dept_id ASC
                    """,
                )
            )

        zaman_etiket = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        kapsam = f"Rehber ID={rehber_id}" if rehber_id is not None else "Tüm Veritabanı"
        ozet_satirlari = [
            ["Aktarım Zamanı", zaman_etiket, len(veri_sayfalari)],
            ["Aktarım Kapsamı", kapsam, sum(len(s["satirlar"]) for s in veri_sayfalari)],
        ]
        for s in veri_sayfalari:
            ozet_satirlari.append([s["ad"], "Tablo / Sekme", len(s["satirlar"])])

        tum_sayfalar = [
            {
                "ad": "Ozet",
                "basliklar": ["Bilgi / Sekme Adı", "Açıklama", "Kayıt Sayısı"],
                "satirlar": ozet_satirlari,
            }
        ] + veri_sayfalari

        excel_bytes = xlsx_sayfalardan_uret(tum_sayfalar)
        meta = {
            "sekme_sayisi": len(tum_sayfalar),
            "toplam_kayit": sum(len(s["satirlar"]) for s in veri_sayfalari),
            "kapsam": kapsam,
        }
        return excel_bytes, meta
    finally:
        if cursor:
            cursor.close()
        connection.close()


def canli_excel_yolu_bul() -> str:
    """Kullanıcının bilgisayarında canlı güncellenecek sabit Excel dosyası yolunu döner."""
    env_yol = (os.environ.get("KARIYER_EXCEL_YOLU") or "").strip()
    if env_yol:
        return os.path.abspath(env_yol)
    dosya_adi = "kariyer_asistani_veritabani.xlsx"
    ev = os.path.expanduser("~")
    for aday in (os.path.join(ev, "Masaüstü"), os.path.join(ev, "Desktop")):
        if os.path.isdir(aday) and os.access(aday, os.W_OK):
            return os.path.join(aday, dosya_adi)
    klasor = os.path.join(PROJE_KOKU, "disa_aktarim")
    os.makedirs(klasor, exist_ok=True)
    return os.path.join(klasor, dosya_adi)


def varsayilan_cikti_yolu_bul() -> str:
    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    dosya_adi = f"kariyer_veritabani_{zaman}.xlsx"
    ev = os.path.expanduser("~")
    for aday in (os.path.join(ev, "Masaüstü"), os.path.join(ev, "Desktop")):
        if os.path.isdir(aday) and os.access(aday, os.W_OK):
            return os.path.join(aday, dosya_adi)
    klasor = os.path.join(PROJE_KOKU, "disa_aktarim")
    os.makedirs(klasor, exist_ok=True)
    return os.path.join(klasor, dosya_adi)


_SENKRON_KOSUL = threading.Condition()
_SENKRON_YAZMA_KILIDI = threading.Lock()
_SENKRON_ISTEK_SURUM = 0
_SENKRON_TAMAM_SURUM = 0
_SENKRON_WORKER_BASLADI = False
_SENKRON_DURDUR = False
_SENKRON_THREAD = None


def _atomik_excel_yaz(hedef_yol: str, excel_bytes: bytes):
    os.makedirs(os.path.dirname(os.path.abspath(hedef_yol)), exist_ok=True)
    tmp_yol = f"{hedef_yol}.tmp.{threading.get_ident()}"
    with open(tmp_yol, "wb") as f:
        f.write(excel_bytes)
    os.replace(tmp_yol, hedef_yol)


def _senkron_worker():
    global _SENKRON_TAMAM_SURUM
    while True:
        with _SENKRON_KOSUL:
            while _SENKRON_ISTEK_SURUM <= _SENKRON_TAMAM_SURUM and not _SENKRON_DURDUR:
                _SENKRON_KOSUL.wait()
            if _SENKRON_DURDUR and _SENKRON_ISTEK_SURUM <= _SENKRON_TAMAM_SURUM:
                return
            hedef_surum = _SENKRON_ISTEK_SURUM

        # Çoklu hızlı ardışık commit'leri tek Excel yazımında birleştirmek için kısa bekleme
        time.sleep(0.05)
        with _SENKRON_KOSUL:
            hedef_surum = max(hedef_surum, _SENKRON_ISTEK_SURUM)

        try:
            with _SENKRON_YAZMA_KILIDI:
                hedef = canli_excel_yolu_bul()
                excel_bytes, _ = veritabani_excel_bytes_uret(rehber_id=None)
                _atomik_excel_yaz(hedef, excel_bytes)
        except Exception as e:
            print(f"⚠️ Otomatik Excel senkronizasyon uyarısı: {e}")
        finally:
            with _SENKRON_KOSUL:
                if hedef_surum > _SENKRON_TAMAM_SURUM:
                    _SENKRON_TAMAM_SURUM = hedef_surum
                _SENKRON_KOSUL.notify_all()


_ATEXIT_KAYITLI = False


def _worker_emin_ol():
    global _SENKRON_WORKER_BASLADI, _SENKRON_THREAD, _SENKRON_DURDUR, _ATEXIT_KAYITLI
    with _SENKRON_KOSUL:
        if not _SENKRON_WORKER_BASLADI or (_SENKRON_THREAD and not _SENKRON_THREAD.is_alive()):
            _SENKRON_DURDUR = False
            t = threading.Thread(target=_senkron_worker, daemon=True, name="excel-live-sync")
            t.start()
            _SENKRON_THREAD = t
            _SENKRON_WORKER_BASLADI = True
        if not _ATEXIT_KAYITLI:
            atexit.register(excel_senkron_kapat)
            _ATEXIT_KAYITLI = True


def excel_senkron_kapat():
    """Uygulama kapanmadan önce bekleyen Excel senkronizasyonunu güvenle bitirir."""
    global _SENKRON_DURDUR, _SENKRON_WORKER_BASLADI
    excel_senkron_bekle(timeout=4.0)
    with _SENKRON_KOSUL:
        _SENKRON_DURDUR = True
        _SENKRON_KOSUL.notify_all()
        t = _SENKRON_THREAD
    if t and t.is_alive():
        t.join(timeout=4.0)
    _SENKRON_WORKER_BASLADI = False


def canli_excel_senkronize_et(bekle: bool = False, timeout: float = 10.0) -> str:
    """
    Veritabanındaki güncel tüm verileri kullanıcının canlı Excel dosyasına yazar.
    bekle=False iken arka plan işçisini uyandırır (web isteklerini yavaşlatmaz).
    """
    if (os.environ.get("KARIYER_EXCEL_DEVRE_DISI") or "").strip() == "1":
        return ""
    if bekle or (os.environ.get("KARIYER_EXCEL_SENKRON_MODU") or "").strip().lower() == "sync":
        with _SENKRON_YAZMA_KILIDI:
            hedef = canli_excel_yolu_bul()
            excel_bytes, _ = veritabani_excel_bytes_uret(rehber_id=None)
            _atomik_excel_yaz(hedef, excel_bytes)
            return hedef

    _worker_emin_ol()
    with _SENKRON_KOSUL:
        global _SENKRON_ISTEK_SURUM
        _SENKRON_ISTEK_SURUM += 1
        hedef_surum = _SENKRON_ISTEK_SURUM
        _SENKRON_KOSUL.notify_all()

    if bekle:
        excel_senkron_bekle(hedef_surum=hedef_surum, timeout=timeout)
    return canli_excel_yolu_bul()


def excel_senkron_bekle(hedef_surum: int | None = None, timeout: float = 10.0) -> bool:
    """Bekleyen arka plan Excel senkronizasyonunun tamamlanmasını bekler."""
    bitis = time.monotonic() + timeout
    with _SENKRON_KOSUL:
        istenen = _SENKRON_ISTEK_SURUM if hedef_surum is None else hedef_surum
        while _SENKRON_TAMAM_SURUM < istenen:
            kalan = bitis - time.monotonic()
            if kalan <= 0:
                return False
            _SENKRON_KOSUL.wait(timeout=kalan)
        return True


def excel_otomatik_senkron_bagla(baslangicta_yaz: bool = True) -> str:
    """
    Her Oracle commit() işlemini otomatik olarak canlı Excel dosyasına bağlar
    ve başlangıçta mevcut veriyi Excel'e eşitler.
    """
    commit_sonrasi_kanca_kaydet(lambda: canli_excel_senkronize_et(bekle=False))
    if baslangicta_yaz and (os.environ.get("KARIYER_EXCEL_DEVRE_DISI") or "").strip() != "1":
        try:
            return canli_excel_senkronize_et(bekle=True)
        except Exception as e:
            print(f"⚠️ Başlangıç Excel senkronizasyon uyarısı: {e}")
    return canli_excel_yolu_bul()


def excel_dosyasina_kaydet(cikti_yolu: str | None = None, rehber_id: int | None = None) -> tuple[str, dict]:
    hedef = os.path.abspath(cikti_yolu) if cikti_yolu else varsayilan_cikti_yolu_bul()
    excel_bytes, meta = veritabani_excel_bytes_uret(rehber_id=rehber_id)
    _atomik_excel_yaz(hedef, excel_bytes)
    return hedef, meta


def main():
    parser = argparse.ArgumentParser(
        description="Oracle veritabanındaki tüm kayıtları kullanıcının bilgisayarında Excel (.xlsx) dosyasına aktarır."
    )
    parser.add_argument(
        "--cikti",
        "-o",
        default=None,
        help="Oluşturulacak .xlsx dosyasının tam yolu (varsayılan: Masaüstü / disa_aktarim klasörü).",
    )
    parser.add_argument(
        "--rehber-id",
        type=int,
        default=None,
        help="Yalnızca belirli bir rehbere ait verileri aktarmak için rehber user_id.",
    )
    args = parser.parse_args()
    dosya_yolu, meta = excel_dosyasina_kaydet(cikti_yolu=args.cikti, rehber_id=args.rehber_id)
    print(f"Excel dosyası oluşturuldu: {dosya_yolu}")
    print(f"Sekme sayısı: {meta['sekme_sayisi']} | Toplam kayıt: {meta['toplam_kayit']} | Kapsam: {meta['kapsam']}")


if __name__ == "__main__":
    main()
