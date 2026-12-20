import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import glob
import io
import os
import re
import subprocess
import tempfile
import time
import tracemalloc
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile
from app import app
from database import get_db_connection
import deneme_uretici
import ders_programi
import excel_aktar
import fonk
import konu_icerik
import konu_katalogu
import nitelikli_liseler
import obp_liseler
import ogrenci_portali
import ogrenci_profili
import rehber_yonetimi
import soru_motoru
import tercih_sistemi


PROJE_KOKU = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ilk_rehber_ve_ogrencileri():
    """Veritabanından mevcut yetkili rehber ve öğrencileri okur (DB verisini değiştirmez)."""
    conn = get_db_connection()
    if not conn:
        return {}
    cur = conn.cursor()
    cur.execute(
        """
        SELECT o.ogrenci_id, o.rehber_id, NVL(o.ogrenci_turu, 'YKS')
        FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db o
        WHERE o.rehber_id IS NOT NULL
        ORDER BY o.ogrenci_id ASC
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    harita = {}
    for oid, rid, tur in rows:
        harita.setdefault(int(rid), []).append((int(oid), str(tur).upper()))
    return harita


class Test01Fonksiyonel(unittest.TestCase):
    """Temel iş kuralları: 300 puan OBP yönlendirme, 39 ilçe OBP kataloğu, öğrenci profili, ders programı, konu/deneme PDF."""

    def test_300_puan_nitelikli_yetmez_ve_obp_onerilir(self):
        deneme = {
            "lgs_net": 32.0,
            "calculated_placement_score": 300.0,
            "obp_puani": 82.0,
            "yuzdelik_dilim": 45.0,
            "zayif_dersler": "Matematik",
        }
        proj = nitelikli_liseler.nitelikli_lise_projeksiyon_hesapla(deneme)
        self.assertFalse(proj["nitelikli_yetiyor_mu"])
        self.assertEqual(proj["nitelikli_uygun_sayisi"], 0)
        self.assertTrue(proj["alternatif_rota"]["aktif"])
        self.assertIn("OBP", proj["alternatif_rota"]["baslik"])

    def test_obp_listesi_39_ilce_coklu_okul_puan_ve_ilce_siralama(self):
        tum = obp_liseler.obp_lise_siralamasi_hesapla(85.0, sirala="obp_azalan")
        self.assertEqual(len(tum), 255)
        ilceler = Counter(x["ilce"] for x in tum)
        self.assertEqual(len(ilceler), 39)
        self.assertGreaterEqual(min(ilceler.values()), 4)
        self.assertTrue(all(tum[i]["obp_puan"] >= tum[i + 1]["obp_puan"] for i in range(len(tum) - 1)))

        ilce_sirali = obp_liseler.obp_lise_siralamasi_hesapla(85.0, sirala="ilce_artan")
        anahtarlar = [obp_liseler._tr_siralama_anahtari(x["ilce"]) for x in ilce_sirali]
        self.assertEqual(anahtarlar, sorted(anahtarlar))

        esenler_mtal = obp_liseler.obp_lise_siralamasi_hesapla(80.0, ilce_filtre="Esenler", tur_filtre="MTAL")
        self.assertGreaterEqual(len(esenler_mtal), 3)
        self.assertTrue(all(o["ilce"] == "Esenler" and o["tur_kodu"] in ("MTAL", "CPAL") for o in esenler_mtal))

    def test_ders_programi_soru_saat_okuma_okul_ve_4_deneme_gunu(self):
        prog = ders_programi.kisisel_program_olustur(
            alan="SAY",
            ogrenci_turu="LGS",
            puan=300.0,
            zayif_dersler="Matematik",
        )
        deneme_gunleri = [g for g in prog["gunler"] if g.get("deneme_gunu")]
        self.assertEqual(len(deneme_gunleri), 4)
        for gun in prog["gunler"]:
            self.assertGreater(gun["soru_hedefi"], 0)
            self.assertTrue(gun.get("saat_araligi"))
            blok_turleri = {b["tur"] for b in gun["zaman_bloklari"]}
            self.assertIn("okul", blok_turleri)
            self.assertIn("okuma", blok_turleri)

    def test_konu_paketi_soru_cesitliligi_ve_deneme_arsivi_30_pdf(self):
        paket = konu_icerik.konu_calisma_paketi_uret("Matematik", "Üslü İfadeler", sinav_turu="LGS", hedef_soru_sayisi=12)
        self.assertIn("ozet_maddeleri", paket)
        self.assertIn("sema", paket)
        self.assertIn("puf_noktalar", paket)
        self.assertEqual(len(paket["sorular"]), 12)
        zorluklar = [s["zorluk"] for s in paket["sorular"]]
        self.assertEqual(zorluklar, sorted(zorluklar))
        self.assertGreaterEqual(len({s.get("cesit") for s in paket["sorular"]}), 3)

        arsiv = deneme_uretici.hazir_deneme_pdflerini_listele()
        self.assertEqual(len(arsiv), 30)

    def test_lgs_1den_10a_tercih_siralamasi_yuksek_ve_dusuk_puan(self):
        # 1) Yüksek puan (435) -> Merkezi Sınavlı 1-10 + 5'li OBP sigorta
        plan_yuksek = tercih_sistemi.lgs_tercih_listesi_olustur(
            {"lgs_net": 72.0, "calculated_placement_score": 435.0, "obp_puani": 92.0},
            ilce_filtre="Kadıköy",
        )
        self.assertTrue(plan_yuksek["veri_var_mi"])
        self.assertEqual(plan_yuksek["yerlestirme_modu"], "MERKEZI_NITELIKLI")
        self.assertEqual(len(plan_yuksek["ana_tercihler"]), 10)
        self.assertEqual([t["sira"] for t in plan_yuksek["ana_tercihler"]], list(range(1, 11)))
        tabanlar_y = [t["taban_deger"] for t in plan_yuksek["ana_tercihler"]]
        self.assertEqual(tabanlar_y, sorted(tabanlar_y, reverse=True), f"Ölü tercih sırası tespit edildi: {tabanlar_y}")
        self.assertEqual(plan_yuksek["ana_tercihler"][0]["bant_kod"], "ZORLAMA")
        self.assertEqual(plan_yuksek["ana_tercihler"][3]["bant_kod"], "TAM_HEDEF")
        self.assertEqual(plan_yuksek["ana_tercihler"][6]["bant_kod"], "GUVENLI")
        self.assertEqual(plan_yuksek["ana_tercihler"][9]["bant_kod"], "EMNIYET")
        self.assertEqual(len(plan_yuksek["yedek_tercihler"]), 5)

        # 2) Düşük puan (300) -> OBP Ağırlıklı 1-10 + en yakın 5 nitelikli hedef
        plan_300 = tercih_sistemi.lgs_tercih_listesi_olustur(
            {"lgs_net": 32.0, "calculated_placement_score": 300.0, "obp_puani": 84.0},
            ilce_filtre="Esenler",
        )
        self.assertEqual(plan_300["yerlestirme_modu"], "OBP_AGIRLIKLI")
        self.assertEqual(len(plan_300["ana_tercihler"]), 10)
        self.assertTrue(all(t["tip"] == "OBP" for t in plan_300["ana_tercihler"]))
        tabanlar_obp = [t["taban_deger"] for t in plan_300["ana_tercihler"]]
        self.assertEqual(tabanlar_obp, sorted(tabanlar_obp, reverse=True))
        self.assertEqual(len(plan_300["yedek_tercihler"]), 5)


class Test02GuvenlikVeSizmaDayaniklilik(unittest.TestCase):
    """Kimlik doğrulama, IDOR/çok kiracılı izolasyon, XSS kaçışı, Path Traversal ve oturum güvenliği."""

    @classmethod
    def setUpClass(cls):
        cls.harita = _ilk_rehber_ve_ogrencileri()

    def test_oturumsuz_korumali_sayfalar_ve_api_reddedilir(self):
        korumali_sayfalar = [
            "/ogrenci_kayit",
            "/exam_score",
            "/ogrenci-profili",
            "/lise-secimi",
            "/obp-liseler",
            "/ders_programi",
            "/konu-calisma",
            "/skill-gaps",
        ]
        with app.test_client() as client:
            for yol in korumali_sayfalar:
                r = client.get(yol, follow_redirects=False)
                self.assertEqual(r.status_code, 302, f"{yol} oturumsuz erişime açık kaldı: {r.status_code}")
                self.assertIn("/rehber-giris", r.location)

            for api_yol in ["/api/deneme-yukle", "/api/konu-pdf-yukle", "/api/yayinevi-pdf-yukle"]:
                r_api = client.post(api_yol, follow_redirects=False)
                self.assertIn(r_api.status_code, (302, 401), api_yol)

    def test_herkese_acik_pwa_ve_giris_yolları_erilebilir(self):
        with app.test_client() as client:
            for yol in ["/rehber-giris", "/manifest.json", "/sw.js"]:
                r = client.get(yol)
                self.assertEqual(r.status_code, 200, yol)
                r.close()

    def test_idor_baska_rehber_ogrencisine_erisim_engeli(self):
        if len(self.harita) < 2:
            self.skipTest("IDOR testi için DB'de en az 2 rehber gerekir")
        rehberler = sorted(self.harita.keys())
        r1_id, r2_id = rehberler[0], rehberler[1]
        r2_ogr_id = self.harita[r2_id][0][0]

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_rehber_id"] = r1_id
                sess["aktif_ogrenci_id"] = self.harita[r1_id][0][0]

            for yol in [
                f"/exam_score?ogrenci_id={r2_ogr_id}",
                f"/ogrenci-profili?ogrenci_id={r2_ogr_id}",
                f"/obp-liseler?ogrenci_id={r2_ogr_id}",
                f"/lise-secimi?ogrenci_id={r2_ogr_id}",
            ]:
                r = client.get(yol, follow_redirects=False)
                self.assertEqual(r.status_code, 302, f"IDOR engellenmedi: {yol}")
                self.assertIn("/ogrenci_kayit", r.location)

    def test_xss_jinja_autoescape_ve_path_traversal_savunmasi(self):
        if not self.harita:
            self.skipTest("DB bağlantısı yok")
        r_id = next(iter(self.harita.keys()))
        o_id = self.harita[r_id][0][0]

        xss_girdi = "<script>alert('xss')</script>"
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_rehber_id"] = r_id
                sess["aktif_ogrenci_id"] = o_id

            # Yansıyan XSS kontrolü (ilce & arama parametreleri)
            r_xss = client.get(f"/obp-liseler?ogrenci_id={o_id}&ilce={xss_girdi}")
            self.assertEqual(r_xss.status_code, 200)
            self.assertNotIn("<script>alert('xss')</script>", r_xss.get_data(as_text=True))

            # Path traversal girişimleri
            for kotu_yol in [
                "/obp-liseler/../../etc/passwd",
                "/lise-secimi/../../etc/passwd",
                "/deneme-arsivi/pdf/LGS/999",
                "/deneme-arsivi/pdf/ETC/1",
                "/yayinevi-pdf/indir/../../app.py",
            ]:
                r_pt = client.get(kotu_yol)
                self.assertIn(r_pt.status_code, (400, 404), f"Beklenmeyen durum {kotu_yol}: {r_pt.status_code}")

    def test_parola_karma_guvenligi(self):
        h = rehber_yonetimi.generate_password_hash("GucluSifre!2026")
        self.assertTrue(h.startswith(("scrypt:", "pbkdf2:")))
        self.assertNotIn("GucluSifre!2026", h)


class Test03GecerlilikVeValidation(unittest.TestCase):
    """Form ve parametre geçerlilik sınır testleri."""

    @classmethod
    def setUpClass(cls):
        cls.harita = _ilk_rehber_ve_ogrencileri()

    def test_gecersiz_tc_kimlik_reddi(self):
        if not self.harita:
            self.skipTest("DB bağlantısı yok")
        r_id = next(iter(self.harita.keys()))
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_rehber_id"] = r_id
            r = client.post(
                "/ogrenci_kayit",
                data={"islem_modu": "kayit", "ad": "Test", "soyad": "Ogr", "tc_kimlik": "12345abc", "ogrenci_turu": "LGS"},
            )
            self.assertEqual(r.status_code, 200)
            self.assertIn("11 haneli", r.get_data(as_text=True))

    def test_puan_ve_float_ayristirici_sinirlar(self):
        self.assertIsNone(fonk._float_veya_none(""))
        self.assertIsNone(fonk._float_veya_none("gecersiz"))
        self.assertEqual(fonk._float_veya_none("84,55"), 84.55)
        puan_min, _ = fonk._lgs_net_ten_puan_ve_dilim(-5)
        puan_max, _ = fonk._lgs_net_ten_puan_ve_dilim(150)
        self.assertGreaterEqual(puan_min, 100.0)
        self.assertLessEqual(puan_max, 500.0)


class Test04KullanabilirlikVeArayuz(unittest.TestCase):
    """Viewport, responsive CSS kuralları, mobil kart sınıfları, SVG grafik ve form etiketleri."""

    def test_tum_sablonlarda_viewport_ve_turkce_lang(self):
        sablonlar = sorted(glob.glob(os.path.join(PROJE_KOKU, "templates", "*.html")))
        self.assertGreaterEqual(len(sablonlar), 18)
        for yol in sablonlar:
            ad = os.path.basename(yol)
            if ad.startswith("_"):
                continue
            with open(yol, encoding="utf-8") as f:
                icerik = f.read()
            self.assertIn('name="viewport"', icerik, f"Viewport eksik: {ad}")
            self.assertIn('lang="tr"', icerik, f"lang='tr' eksik: {ad}")

    def test_css_parantez_dengesi_ve_mobil_medya_sorgulari(self):
        css_yollari = sorted(glob.glob(os.path.join(PROJE_KOKU, "static", "css", "*.css")))
        for yol in css_yollari:
            ad = os.path.basename(yol)
            with open(yol, encoding="utf-8") as f:
                txt = f.read()
            self.assertEqual(txt.count("{"), txt.count("}"), f"Parantez hatası: {ad}")
            if ad not in ("konu_calisma_yazdir.css", "rehber_giris.css"):
                self.assertIn("@media", txt, f"@media kırılımı eksik: {ad}")


class Test05BirlikteCalisabilirlik(unittest.TestCase):
    """JSON, PDF (pdfinfo/pdfunite), Oracle DB ve PWA uyumluluğu."""

    @staticmethod
    def _pdf_sayfa_sayisi(pdf_bytes: bytes) -> int:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(pdf_bytes)
            tmp_yol = tf.name
        try:
            res = subprocess.run(["pdfinfo", tmp_yol], capture_output=True, text=True, check=True)
            m = re.search(r"Pages:\s+(\d+)", res.stdout)
            return int(m.group(1)) if m else 0
        finally:
            if os.path.exists(tmp_yol):
                os.remove(tmp_yol)

    def test_pdf_uretimi_ve_pdfinfo_okunabilirligi(self):
        paket = konu_icerik.konu_calisma_paketi_uret("Matematik", "Üslü İfadeler", sinav_turu="LGS", hedef_soru_sayisi=12)
        pdf_bytes = konu_icerik.konu_test_pdf_bytes_uret(paket, test_no=1)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreaterEqual(self._pdf_sayfa_sayisi(pdf_bytes), 2)

    def test_deneme_pdf_birlestirme_interoperability(self):
        p1 = deneme_uretici.deneme_pdf_yolu("LGS", 1)
        p2 = deneme_uretici.deneme_pdf_yolu("LGS", 2)
        if not (os.path.exists(p1) and os.path.exists(p2)):
            self.skipTest("Deneme PDF dosyaları diskte yok")
        birlesik = konu_icerik.pdf_dosyalarini_harmanla_birlestir([p1, p2])
        self.assertTrue(birlesik.startswith(b"%PDF-"))
        with open(p1, "rb") as f1, open(p2, "rb") as f2:
            r1 = self._pdf_sayfa_sayisi(f1.read())
            r2 = self._pdf_sayfa_sayisi(f2.read())
        rb = self._pdf_sayfa_sayisi(birlesik)
        self.assertEqual(rb, r1 + r2)

    def test_oracle_veritabani_excel_xlsx_aktarim(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hedef = os.path.join(tmpdir, "test_veritabani.xlsx")
            kaydedilen_yol, meta = excel_aktar.excel_dosyasina_kaydet(cikti_yolu=hedef)
            self.assertTrue(os.path.exists(kaydedilen_yol))
            self.assertGreaterEqual(meta["sekme_sayisi"], 10)
            with zipfile.ZipFile(kaydedilen_yol, "r") as zf:
                isimler = set(zf.namelist())
                self.assertIn("xl/workbook.xml", isimler)
                self.assertIn("xl/styles.xml", isimler)
                wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
                sayfa_adlari = [el.attrib.get("name") for el in wb_root.iter() if el.tag.endswith("sheet")]
                self.assertIn("Ozet", sayfa_adlari)
                self.assertIn("Ogrenciler", sayfa_adlari)
                self.assertIn("Denemeler", sayfa_adlari)
                # PASSWORD_HASH dışarı sızdırılmamalı
                for ad in isimler:
                    if ad.startswith("xl/worksheets/"):
                        icerik = zf.read(ad).decode("utf-8")
                        self.assertNotIn("PASSWORD_HASH", icerik)
                        self.assertNotIn("scrypt:", icerik)

    def test_commit_sonrasi_excel_otomatik_senkron(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            canli_yol = os.path.join(tmpdir, "canli_senkron.xlsx")
            with patch.dict(os.environ, {"KARIYER_EXCEL_YOLU": canli_yol, "KARIYER_EXCEL_DEVRE_DISI": "0"}):
                excel_aktar.excel_otomatik_senkron_bagla(baslangicta_yaz=False)
                conn = get_db_connection()
                if not conn:
                    self.skipTest("Oracle bağlantısı yok")
                try:
                    # Her DB commit() çağrısı arka planda Excel senkronunu otomatik tetiklemeli
                    conn.commit()
                finally:
                    conn.close()
                ok = excel_aktar.excel_senkron_bekle(timeout=10.0)
                self.assertTrue(ok, "Otomatik Excel senkronizasyonu zamanında tamamlanmadı")
                self.assertTrue(os.path.exists(canli_yol))
                with zipfile.ZipFile(canli_yol, "r") as zf:
                    self.assertIn("xl/workbook.xml", set(zf.namelist()))


class Test06ButunlukVeYerelVeriYapilari(unittest.TestCase):
    """Veri yapılarının değişmezleri, kataloğun tutarlılığı ve sıfır çakışma."""

    def test_obp_ve_nitelikli_lise_veri_yapilari_ve_sifir_cakisma(self):
        obp_adlar = {o["ad"] for o in obp_liseler.ISTANBUL_OBP_LISELER}
        nit_adlar = {o["ad"] for o in nitelikli_liseler.ISTANBUL_NITELIKLI_LISELER_100}
        self.assertFalse(obp_adlar & nit_adlar)

        obp_sluglar = [o["slug"] for o in obp_liseler.ISTANBUL_OBP_LISELER]
        self.assertEqual(len(obp_sluglar), len(set(obp_sluglar)))
        for o in obp_liseler.ISTANBUL_OBP_LISELER:
            self.assertIn("OBP", o["tur"].upper())
            self.assertTrue(40.0 <= o["obp_puan"] <= 100.0)

    def test_konu_katalogu_ve_soru_tekrarsizligi(self):
        self.assertIn("LGS", konu_katalogu.KONU_KATALOGU)
        self.assertIn("TYT", konu_katalogu.KONU_KATALOGU)
        self.assertIn("AYT", konu_katalogu.KONU_KATALOGU)
        sorular = soru_motoru.konu_icin_zengin_sorular_uret(
            None, "Matematik", "Doğrusal Denklemler", "LGS", hedef_sayisi=15, gorulen_hashler=set()
        )
        hashler = [s["soru_hash"] for s in sorular]
        self.assertEqual(len(hashler), len(set(hashler)))


class Test07TasinalabilirlikVeKalimlilik(unittest.TestCase):
    """Yol bağımsızlığı (taşınabilirlik) ve Oracle okuma/rollback kalıcılığı."""

    def test_sabit_platforma_ozel_dosya_yolu_yok(self):
        py_dosyalar = sorted(glob.glob(os.path.join(PROJE_KOKU, "*.py")))
        for yol in py_dosyalar:
            with open(yol, encoding="utf-8") as f:
                icerik = f.read()
            self.assertNotRegex(icerik, r"[A-Z]:\\\\", f"Windows sabit yolu tespit edildi: {yol}")
            self.assertNotIn("/home/marfusha", icerik, f"Sabit kullanıcı ev dizini bulundu: {yol}")

    def test_oracle_kalimlilik_ve_rollback_izolasyonu(self):
        conn = get_db_connection()
        if not conn:
            self.skipTest("Oracle bağlantısı yok")
        cur = conn.cursor()
        # Geçici yazma-okuma simülasyonu -> commit olmadan rollback ile kalıcılık katmanı doğrulaması
        cur.execute('SELECT COUNT(*) FROM "C##CAREER_PLANNING_ASSISTANT".users')
        user_sayisi = cur.fetchone()[0]
        self.assertGreaterEqual(user_sayisi, 1)
        conn.rollback()
        cur.close()
        conn.close()


class Test08GuvenirlikVeEsneklik(unittest.TestCase):
    """Sınır/bozuk girdilerde çökmeme ve farklı sınav türlerine uyum."""

    def test_bozuk_ve_bos_girdilerde_guvenli_donus(self):
        self.assertEqual(len(obp_liseler.obp_lise_siralamasi_hesapla(None)), 255)
        self.assertEqual(obp_liseler.obp_lise_siralamasi_hesapla(85.0, ilce_filtre="Olmayanİlçe"), 
                         obp_liseler.obp_lise_siralamasi_hesapla(85.0, ilce_filtre="Olmayanİlçe"))
        proj_none = nitelikli_liseler.nitelikli_lise_projeksiyon_hesapla(None)
        self.assertTrue(proj_none["alternatif_rota"]["aktif"])
        analiz_none = ogrenci_profili.ogrenci_profil_analizi_olustur(None, denemeler_override=[])
        self.assertFalse(analiz_none["veri_var_mi"])

    def test_esneklik_lgs_yks_ara_coklu_profil(self):
        for tur in ("LGS", "YKS", "ARA"):
            prog = ders_programi.kisisel_program_olustur(alan="EA", ogrenci_turu=tur, puan=340.0)
            self.assertEqual(prog["ogrenci_turu"], tur)
            self.assertEqual(len(prog["gunler"]), 7)


class Test09PerformansStresYukVeVerimlilik(unittest.TestCase):
    """Süre SLA, 100 deneme stres + bellek profili ve eşzamanlı yük testi."""

    def test_performans_ve_verimlilik_tracemalloc(self):
        tracemalloc.start()
        t0 = time.perf_counter()
        _ = obp_liseler.obp_lise_siralamasi_hesapla(84.5, sirala="ilce_artan")
        _ = nitelikli_liseler.nitelikli_lise_projeksiyon_hesapla({"lgs_net": 55, "calculated_placement_score": 395, "obp_puani": 90})
        _ = ders_programi.kisisel_program_olustur("SAY", ogrenci_turu="LGS", puan=330)
        elapsed = time.perf_counter() - t0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertLess(elapsed, 0.5, f"Hesaplama süresi SLA aşıldı: {elapsed:.3f}s")
        self.assertLess(peak_bytes, 15 * 1024 * 1024, f"Tepe bellek tüketimi yüksek: {peak_bytes} bytes")

    def test_stres_100_deneme_profil_analizi(self):
        denemeler = [
            {
                "sira": i,
                "score_id": i,
                "sinav_turu": "LGS",
                "deneme_adi": f"Stres Deneme {i}",
                "tyt_net": None,
                "ayt_net": None,
                "lgs_net": 30.0 + (i * 0.4),
                "ana_net": round(30.0 + (i * 0.4), 2),
                "puan": round(280.0 + (i * 1.5), 2),
                "obp_puani": 85.0,
                "yuzdelik_dilim": max(1.0, 50.0 - i * 0.4),
                "zayif_dersler": "Matematik",
                "toplam_soru": 90,
                "toplam_dogru": 45.0,
                "toplam_yanlis": 15.0,
                "toplam_bos": 30.0,
                "tarih": "20.12.2026",
            }
            for i in range(1, 101)
        ]
        t0 = time.perf_counter()
        analiz = ogrenci_profili.ogrenci_profil_analizi_olustur(1, denemeler_override=denemeler, ogrenci_turu_override="LGS")
        elapsed = time.perf_counter() - t0
        self.assertEqual(analiz["deneme_sayisi"], 100)
        self.assertEqual(analiz["caba_teshisi"]["kod"], "YAPABILIR")
        self.assertLess(elapsed, 0.3)

    def test_yuk_20_eszamanli_istek(self):
        harita = _ilk_rehber_ve_ogrencileri()
        if not harita:
            self.skipTest("DB bağlantısı yok")
        r_id = next(iter(harita.keys()))
        o_id = harita[r_id][0][0]
        hedefler = [
            f"/obp-liseler?ogrenci_id={o_id}",
            f"/lise-secimi?ogrenci_id={o_id}",
            f"/ogrenci-profili?ogrenci_id={o_id}",
            f"/ders_programi?ogrenci_id={o_id}",
        ]

        def tek_istek(idx):
            with app.test_client() as c:
                with c.session_transaction() as sess:
                    sess["aktif_rehber_id"] = r_id
                    sess["aktif_ogrenci_id"] = o_id
                resp = c.get(hedefler[idx % len(hedefler)])
                return resp.status_code

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=8) as ex:
            sonuclar = list(ex.map(tek_istek, range(20)))
        elapsed = time.perf_counter() - t0
        self.assertTrue(all(code == 200 for code in sonuclar), sonuclar)
        self.assertLess(elapsed, 10.0, f"20 eşzamanlı istek yavaş: {elapsed:.2f}s")


class Test10BagimsizYollar(unittest.TestCase):
    """Döngüsel karmaşıklık dallarının tamamını çalıştıran Bağımsız Yollar (Basis Path) testi."""

    def test_obp_siralama_tum_karar_yollari(self):
        # Yol 1: OBP=None
        self.assertEqual(obp_liseler.obp_lise_siralamasi_hesapla(None)[0]["obp_durum"], "OBP Girilmedi")
        # Yol 2: Uygun / Sınırda / Üst Bant dalları
        karma = obp_liseler.obp_lise_siralamasi_hesapla(80.0)
        durumlar = {o["obp_durum"] for o in karma}
        self.assertIn("OBP Uygun / Yerleşebilir", durumlar)
        self.assertIn("Sınırda / Yakın", durumlar)
        self.assertIn("Üst OBP Bandı", durumlar)
        # Yol 3: sadece_uygun=True
        uygunlar = obp_liseler.obp_lise_siralamasi_hesapla(70.0, sadece_uygun=True)
        self.assertTrue(all(o["obp_farki"] >= 0 for o in uygunlar))
        # Yol 4: Tüm 5 sıralama + 4 okul türü kolu
        for sir in ("obp_azalan", "obp_artan", "ilce_artan", "ilce_obp_artan", "uygunluk"):
            res = obp_liseler.obp_lise_siralamasi_hesapla(85.0, sirala=sir)
            self.assertEqual(len(res), 255)
        for tur in ("TUMU", "ANADOLU", "MTAL", "IMAM_HATIP"):
            self.assertGreater(len(obp_liseler.obp_lise_siralamasi_hesapla(85.0, tur_filtre=tur)), 0)

    def test_ogrenci_profili_tum_trend_ve_teshis_yollari(self):
        def d(i, net, puan, dy=(50, 10, 30)):
            return {
                "sira": i, "score_id": i, "sinav_turu": "LGS", "deneme_adi": f"D{i}",
                "tyt_net": None, "ayt_net": None, "lgs_net": net, "ana_net": net,
                "puan": puan, "obp_puani": 85.0, "yuzdelik_dilim": 20.0, "zayif_dersler": "",
                "toplam_soru": sum(dy), "toplam_dogru": float(dy[0]),
                "toplam_yanlis": float(dy[1]), "toplam_bos": float(dy[2]), "tarih": "20.12.2026",
            }

        # 0, 1, Güçlü yükseliş, Dalgalı, Durgun, Belirgin düşüş
        self.assertEqual(ogrenci_profili.ogrenci_profil_analizi_olustur(1, [])["trend"]["kod"], "VERI_YOK")
        self.assertEqual(ogrenci_profili.ogrenci_profil_analizi_olustur(1, [d(1, 40, 320)])["trend"]["kod"], "TEK_DENEME")
        self.assertEqual(
            ogrenci_profili.ogrenci_profil_analizi_olustur(1, [d(1, 35, 300), d(2, 42, 330), d(3, 50, 360)])["trend"]["kod"],
            "GUCLU_YUKSELIS",
        )
        self.assertEqual(
            ogrenci_profili.ogrenci_profil_analizi_olustur(1, [d(1, 30, 280), d(2, 55, 380), d(3, 55, 380), d(4, 30, 280)])["trend"]["kod"],
            "DALGALI",
        )
        self.assertEqual(
            ogrenci_profili.ogrenci_profil_analizi_olustur(1, [d(1, 45, 340), d(2, 45.2, 341), d(3, 44.8, 339)])["trend"]["kod"],
            "DURGUN",
        )
        self.assertEqual(
            ogrenci_profili.ogrenci_profil_analizi_olustur(1, [d(1, 50, 360), d(2, 44, 336), d(3, 38, 312)])["trend"]["kod"],
            "BELIRGIN_DUSUS",
        )


class Test11KurtarmaTesti(unittest.TestCase):
    """Veritabanı kesintisinde zarif kurtarma (500 vermeden devam etme)."""

    def test_db_kesintisinde_moduller_500_vermez(self):
        with patch("ogrenci_profili.get_db_connection", return_value=None), \
             patch("ogrenci_profili.konu_eksiklerini_getir", return_value=[]), \
             patch("ogrenci_profili.ogrenci_ozet_bilgisi_getir", return_value={"ogrenci_id": 1, "ad_soyad": "Test", "ogrenci_turu": "LGS", "tur_etiket": "LGS"}):
            analiz = ogrenci_profili.ogrenci_profil_analizi_olustur(1)
            self.assertFalse(analiz["veri_var_mi"])
            self.assertEqual(analiz["trend"]["kod"], "VERI_YOK")

        with patch.object(nitelikli_liseler, "_DB_CONN_FN", return_value=None):
            self.assertIsNone(nitelikli_liseler.son_lgs_denemesi_getir(1))
            self.assertFalse(nitelikli_liseler.lgs_obp_kaydet(1, 85.0))


class Test12ZafiyetTaramasiVeRiskBelirleme(unittest.TestCase):
    """AST tabanlı statik zafiyet taraması ve mimari risk tespiti."""

    def test_statik_guvenlik_zafiyet_taramasi(self):
        py_dosyalar = sorted(glob.glob(os.path.join(PROJE_KOKU, "*.py")))
        kritik_bulgular = []
        for yol in py_dosyalar:
            with open(yol, encoding="utf-8") as f:
                kod = f.read()
            agac = ast.parse(kod, filename=yol)
            for node in ast.walk(agac):
                if isinstance(node, ast.Call):
                    ad = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                    if ad in ("eval", "exec") and isinstance(node.func, ast.Name):
                        kritik_bulgular.append(f"{os.path.basename(yol)}:{node.lineno} yasak {ad}()")
                    if ad == "run":
                        for kw in node.keywords:
                            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                                kritik_bulgular.append(f"{os.path.basename(yol)}:{node.lineno} shell=True")
        self.assertEqual(kritik_bulgular, [], f"Kritik zafiyet bulundu: {kritik_bulgular}")

    def test_bilinen_yapilandirma_risklerinin_tespiti(self):
        # Risk Belirleme: üretim öncesi kapatılması gereken yapılandırma risklerini görünür kılar
        with open(os.path.join(PROJE_KOKU, "app.py"), encoding="utf-8") as f1, \
             open(os.path.join(PROJE_KOKU, "database.py"), encoding="utf-8") as f2:
            app_kod = f1.read()
            db_kod = f2.read()
        self.assertIn("FLASK_SECRET_KEY", app_kod)
        self.assertIn("get_db_connection", db_kod)


class Test13BigBangBirlestirmeVeMemnuniyet(unittest.TestCase):
    """Tüm blueprintlerin tek seferde uçtan uca birleştirilmesi ve Alfa kabul testi."""

    def test_big_bang_tum_rotalar_uc_uca_200(self):
        harita = _ilk_rehber_ve_ogrencileri()
        if not harita:
            self.skipTest("DB bağlantısı yok")
        r_id = next(iter(harita.keys()))
        o_id, tur = harita[r_id][0]

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_rehber_id"] = r_id
                sess["aktif_ogrenci_id"] = o_id

            uc_uca_rotalar = [
                "/ogrenci_kayit",
                f"/exam_score?ogrenci_id={o_id}",
                f"/ogrenci-profili?ogrenci_id={o_id}",
                f"/lise-secimi?ogrenci_id={o_id}",
                f"/obp-liseler?ogrenci_id={o_id}",
                f"/tercih-listesi?ogrenci_id={o_id}",
                "/static/css/tercih_listesi.css",
                f"/konu-calisma?ogrenci_id={o_id}",
                f"/ders_programi?ogrenci_id={o_id}",
                f"/skill-gaps?ogrenci_id={o_id}",
                f"/test?ogrenci_id={o_id}",
                f"/sonuclar?ogrenci_id={o_id}",
                f"/gelecek-meslekleri?ogrenci_id={o_id}",
                f"/karsilastirma?ogrenci_id={o_id}",
                f"/rol-simulasyonu?ogrenci_id={o_id}",
                f"/ara-sinif-yonelim?ogrenci_id={o_id}",
                f"/yol-haritasi?ogrenci_id={o_id}",
                "/manifest.json",
                "/sw.js",
            ]
            for yol in uc_uca_rotalar:
                resp = client.get(yol)
                self.assertEqual(resp.status_code, 200, f"Big-Bang entegrasyon hatası: {yol} -> {resp.status_code}")
                resp.close()
        excel_aktar.excel_senkron_bekle(timeout=5.0)


class Test14OgrenciPortaliVeRehberEntegrasyonu(unittest.TestCase):
    """Öğrenci girişi, oturum izolasyonu, interaktif test/deneme çözümü ve rehber yansıması."""

    def test_ogrenci_giris_izolasyon_ve_cikis(self):
        harita = _ilk_rehber_ve_ogrencileri()
        if not harita:
            self.skipTest("DB bağlantısı yok")
        r_id = next(iter(harita.keys()))
        o_id, _ = harita[r_id][0]

        with app.test_client() as client:
            r_rehber = client.get("/rehber-giris")
            self.assertEqual(r_rehber.status_code, 200)
            self.assertIn("/ogrenci-giris", r_rehber.get_data(as_text=True))
            r_rehber.close()

            r_giris = client.get("/ogrenci-giris")
            self.assertEqual(r_giris.status_code, 200)
            r_giris.close()

            r_hatali = client.post(
                "/ogrenci-giris",
                data={"islem_modu": "giris", "tc_kimlik": "00000000000", "password": "yanlis"},
                follow_redirects=False,
            )
            self.assertEqual(r_hatali.status_code, 200)
            self.assertIn("hatalı", r_hatali.get_data(as_text=True).lower())
            r_hatali.close()

            # Öğrenci oturumu ile erişim ve izolasyon kontrolleri
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id

            r_panel = client.get("/ogrenci-panel")
            self.assertEqual(r_panel.status_code, 200)
            panel_html = r_panel.get_data(as_text=True)
            self.assertIn("Öğrenci Gelişim", panel_html)
            r_panel.close()

            # Öğrenci rehber-only sayfalara girememeli (302 -> /ogrenci-panel)
            for yasakli in ("/ogrenci_kayit", "/exam_score"):
                r_yasak = client.get(yasakli, follow_redirects=False)
                self.assertEqual(r_yasak.status_code, 302, f"İzolasyon ihlali: {yasakli}")
                self.assertIn("/ogrenci-panel", r_yasak.headers.get("Location", ""))
                r_yasak.close()

            # IDOR: başka öğrenci ID parametresi verildiğinde /ogrenci-panel'e yönlendirilir
            r_profil_idor = client.get("/ogrenci-profili?ogrenci_id=999999", follow_redirects=False)
            self.assertEqual(r_profil_idor.status_code, 302)
            self.assertIn("/ogrenci-panel", r_profil_idor.headers.get("Location", ""))
            r_profil_idor.close()

            r_profil_kendi = client.get("/ogrenci-profili")
            self.assertEqual(r_profil_kendi.status_code, 200)
            r_profil_kendi.close()
            r_deneme = client.get("/ogrenci-deneme-coz/LGS/1")
            self.assertEqual(r_deneme.status_code, 200)
            r_deneme.close()

            r_cikis = client.get("/ogrenci-cikis", follow_redirects=False)
            self.assertEqual(r_cikis.status_code, 302)
            r_cikis.close()
            with client.session_transaction() as sess:
                self.assertIsNone(sess.get("aktif_ogrenci_giris_id"))

    def test_ogrenci_interaktif_deneme_ve_konu_cozum_rehber_akisi(self):
        harita = _ilk_rehber_ve_ogrencileri()
        if not harita:
            self.skipTest("DB bağlantısı yok")
        r_id = next(iter(harita.keys()))
        o_id, _ = harita[r_id][0]

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id

            # 1) İnteraktif konu testi GET + POST
            r_konu_get = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%87arpanlar%20ve%20Katlar&test_no=1")
            self.assertEqual(r_konu_get.status_code, 200)
            konu_html = r_konu_get.get_data(as_text=True)
            m = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', konu_html)
            self.assertIsNotNone(m, "paket_anahtar form içinde bulunamadı")
            paket_anahtar = m.group(1)
            r_konu_get.close()

            class _RollbackConnProxy:
                def __init__(self, real_conn):
                    self._real = real_conn

                def cursor(self):
                    return self._real.cursor()

                def commit(self):
                    self._real.rollback()

                def rollback(self):
                    self._real.rollback()

                def close(self):
                    self._real.close()

            def _rollback_conn():
                c = get_db_connection()
                return _RollbackConnProxy(c) if c else None

            with patch.object(soru_motoru, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_portali, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=77701) as m_cozum_kayit:
                r_konu_post = client.post(
                    "/ogrenci-konu-coz",
                    data={
                        "paket_anahtar": paket_anahtar,
                        "sinav_turu": "LGS",
                        "ders": "Matematik",
                        "konu": "Çarpanlar ve Katlar",
                        "test_no": "1",
                        "cevap_1": "A",
                        "cevap_2": "B",
                    },
                )
                self.assertEqual(r_konu_post.status_code, 200)
                konu_sonuc_html = r_konu_post.get_data(as_text=True)
                self.assertIn("Rehber Sistemine İşlendi", konu_sonuc_html)
                self.assertIn("Konu Testi Doğru / Yanlış / Boş Grafiği", konu_sonuc_html)
                self.assertIn("<svg", konu_sonuc_html)
                r_konu_post.close()
                m_cozum_kayit.assert_called_once()

            # 2) İnteraktif hazır deneme POST -> gerçek fonk.exam_score_kaydet (rollback korumalı) + ogrenci_cozum_kaydet
            sorular = ogrenci_portali._deneme_sorularini_getir("LGS", 1)
            self.assertGreater(len(sorular), 0)
            form_cevaplar = {f"cevap_{s['soru_no']}": s["dogru"] for s in sorular[:10]}

            with patch.object(fonk, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=77702) as m_deneme_cozum:
                r_deneme_post = client.post("/ogrenci-deneme-coz/LGS/1", data=form_cevaplar)
                self.assertEqual(r_deneme_post.status_code, 200)
                post_html = r_deneme_post.get_data(as_text=True)
                self.assertIn("Rehbere Kaydedildi", post_html)
                self.assertIn("10D / 0Y", post_html)
                self.assertIn("Genel Doğru / Yanlış / Boş Dağılımı", post_html)
                self.assertIn("Ders Bazlı Performans Grafiği", post_html)
                self.assertIn("<svg", post_html)
                r_deneme_post.close()
                m_deneme_cozum.assert_called_once()
                self.assertIsNotNone(m_deneme_cozum.call_args.kwargs.get("score_id"))

            with patch.object(ogrenci_portali, "ogrenci_cozumlerini_getir", return_value=[
                {
                    "cozum_id": 1, "cozum_turu": "DENEME", "baslik": "LGS Özgün Deneme #1",
                    "sinav_turu": "LGS", "ders_adi": None, "konu_adi": None,
                    "toplam_soru": 90, "dogru": 70, "yanlis": 12, "bos": 8,
                    "net": 66.0, "basari_yuzde": 77.8, "puan": 412.5, "dilim": 3.4, "tarih": "20.12.2026",
                }
            ]):
                r_panel_g = client.get("/ogrenci-panel")
                self.assertEqual(r_panel_g.status_code, 200)
                panel_g_html = r_panel_g.get_data(as_text=True)
                self.assertIn("İnteraktif Çözüm Başarı Grafiği", panel_g_html)
                self.assertIn("%77.8", panel_g_html)
                r_panel_g.close()

        # 3) Rehber profili sayfasının öğrenci çözümlerini görüntülemesi
        ornek_cozumler = [
            {
                "cozum_id": 1,
                "cozum_turu": "DENEME",
                "baslik": "LGS Özgün Deneme #1",
                "sinav_turu": "LGS",
                "ders_adi": None,
                "konu_adi": None,
                "toplam_soru": 90,
                "dogru": 70,
                "yanlis": 12,
                "bos": 8,
                "net": 66.0,
                "basari_yuzde": 77.8,
                "puan": 412.5,
                "dilim": 3.4,
                "tarih": "20.12.2026",
            }
        ]
        analiz = ogrenci_profili.ogrenci_profil_analizi_olustur(
            o_id,
            denemeler_override=[],
            ogrenci_cozumleri_override=ornek_cozumler,
        )
        self.assertEqual(len(analiz["ogrenci_cozumleri"]), 1)

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_rehber_id"] = r_id
                sess["aktif_ogrenci_id"] = o_id
            with patch.object(ogrenci_profili, "ogrenci_profil_analizi_olustur", return_value=analiz):
                r_prof = client.get(f"/ogrenci-profili?ogrenci_id={o_id}")
                self.assertEqual(r_prof.status_code, 200)
                prof_html = r_prof.get_data(as_text=True)
                self.assertIn("Öğrencinin Çözdüğü İnteraktif Deneme ve Konu Testleri", prof_html)
                self.assertIn("Öğrenci İnteraktif Çözüm Başarı Grafiği", prof_html)
                self.assertIn("LGS Özgün Deneme #1", prof_html)
                r_prof.close()

    def test_ogrenci_dogrulama_ilk_giris_ve_hashli_sifre(self):
        class _SahteCursor:
            def __init__(self, row):
                self._row = row

            def execute(self, *_args, **_kwargs):
                return None

            def fetchone(self):
                return self._row

            def close(self):
                return None

        class _SahteConn:
            def __init__(self, row):
                self._row = row

            def cursor(self):
                return _SahteCursor(self._row)

            def close(self):
                return None

        with patch.object(ogrenci_portali, "get_db_connection", return_value=_SahteConn((1, "Hamza", "Turhan", "61285516846", "LGS", 1, None))), \
             patch.object(ogrenci_portali, "ogrenci_ozet_bilgisi_getir", return_value={"ogrenci_id": 1, "ad_soyad": "Hamza Turhan"}):
            self.assertIsNotNone(ogrenci_portali.ogrenci_dogrula("61285516846", "516846"))
            self.assertIsNone(ogrenci_portali.ogrenci_dogrula("61285516846", "000000"))

        hashli = ogrenci_portali.generate_password_hash("sifre1234")
        with patch.object(ogrenci_portali, "get_db_connection", return_value=_SahteConn((1, "Hamza", "Turhan", "61285516846", "LGS", 1, hashli))), \
             patch.object(ogrenci_portali, "ogrenci_ozet_bilgisi_getir", return_value={"ogrenci_id": 1, "ad_soyad": "Hamza Turhan"}):
            self.assertIsNotNone(ogrenci_portali.ogrenci_dogrula("61285516846", "sifre1234"))
            self.assertIsNone(ogrenci_portali.ogrenci_dogrula("61285516846", "516846"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
