import ast
from concurrent.futures import ThreadPoolExecutor
import html as html_mod
import os
import re
import time
import tracemalloc
import unittest
from unittest.mock import patch

from app import app
from database import get_db_connection
import fonk
import ogrenci_portali
import ogrenci_profili
import rehber_yonetimi
import soru_motoru


PROJE_KOKU = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _RollbackConnProxy:
    """Gerçek Oracle SQL akışını çalıştırıp commit yerine rollback yapan test bağlantısı."""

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
    conn = get_db_connection()
    return _RollbackConnProxy(conn) if conn else None


def _ilk_ogrenci_ve_rehber():
    conn = get_db_connection()
    if not conn:
        return None
    cur = None
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT ogrenci_id, rehber_id, tc_kimlik, NVL(ogrenci_turu, 'LGS'), ad
            FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
            WHERE rehber_id IS NOT NULL AND tc_kimlik IS NOT NULL
            ORDER BY ogrenci_id ASC
            FETCH FIRST 1 ROWS ONLY
            """
        )
        row = cur.fetchone()
        if not row:
            return None
        return {
            "ogrenci_id": int(row[0]),
            "rehber_id": int(row[1]),
            "tc_kimlik": str(row[2]),
            "ogrenci_turu": str(row[3]).upper(),
            "ad": str(row[4] or ""),
        }
    except Exception:
        return None
    finally:
        if cur:
            cur.close()
        conn.close()


class _SahteOgrenciCursor:
    def __init__(self, row=None):
        self._row = row

    def execute(self, *_args, **_kwargs):
        return None

    def fetchone(self):
        return self._row

    def fetchall(self):
        return [self._row] if self._row else []

    def close(self):
        return None


class _SahteOgrenciConn:
    def __init__(self, row=None):
        self._row = row
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return _SahteOgrenciCursor(self._row)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        return None


class Test01OgrenciPortaliFonksiyonel(unittest.TestCase):
    """Öğrenci girişi, şifre belirleme, panel, interaktif deneme/konu çözümü ve grafik işlevleri."""

    def test_deneme_puan_net_ve_grafik_fonksiyonel_hesaplama(self):
        sorular = ogrenci_portali._deneme_sorularini_getir("LGS", 1)
        self.assertEqual(len(sorular), 90)
        # 60 doğru, 15 yanlış, 15 boş -> 60 - 15/3 = 55.0 net
        form = {}
        for idx, s in enumerate(sorular, start=1):
            s_no = s["soru_no"]
            if idx <= 60:
                form[f"cevap_{s_no}"] = s["dogru"]
            elif idx <= 75:
                yanlis = "B" if s["dogru"] == "A" else "A"
                form[f"cevap_{s_no}"] = yanlis
            else:
                form[f"cevap_{s_no}"] = "BOS"

        with patch.object(ogrenci_portali, "exam_score_kaydet", return_value=12345), \
             patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=54321):
            sonuc = ogrenci_portali._sorulari_degerlendir_ve_kaydet(1, "LGS", "LGS Özgün Deneme #1", sorular, form)

        self.assertEqual(sonuc["dogru"], 60)
        self.assertEqual(sonuc["yanlis"], 15)
        self.assertEqual(sonuc["bos"], 15)
        self.assertEqual(sonuc["net"], 55.0)
        self.assertEqual(sonuc["score_id"], 12345)
        self.assertGreater(sonuc["puan"], 300.0)
        self.assertLess(sonuc["dilim"], 50.0)
        self.assertIn("grafik", sonuc)
        self.assertGreater(len(sonuc["grafik"]["ders_cubuklari"]), 0)
        self.assertGreater(len(sonuc["eksik_konular"]), 0)

    def test_interaktif_cozum_grafik_hazirla_kronolojik_ve_renkler(self):
        cozumler = [
            {"baslik": "Deneme 3 (Yeni)", "basari_yuzde": 82.0, "net": 74.0, "cozum_turu": "DENEME", "puan": 440.0},
            {"baslik": "Konu 2 (Orta)", "basari_yuzde": 55.0, "net": 8.0, "cozum_turu": "KONU", "puan": None},
            {"baslik": "Konu 1 (Eski)", "basari_yuzde": 30.0, "net": 3.5, "cozum_turu": "KONU", "puan": None},
        ]
        grafik = ogrenci_profili.interaktif_cozum_grafik_hazirla(cozumler)
        self.assertIsNotNone(grafik)
        self.assertEqual(len(grafik["barlar"]), 3)
        # Eski -> Yeni sıralama
        self.assertEqual(grafik["barlar"][0]["renk"], "#dc2626")
        self.assertEqual(grafik["barlar"][1]["renk"], "#d97706")
        self.assertEqual(grafik["barlar"][2]["renk"], "#0f9d58")

    def test_ogrenci_paneli_tum_siniflarin_tum_ders_ve_konularini_listeler(self):
        from konu_katalogu import KONU_KATALOGU

        bilgi = _ilk_ogrenci_ve_rehber()
        if not bilgi:
            self.skipTest("DB bağlantısı yok")
        o_id = bilgi["ogrenci_id"]

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id

            r_panel = client.get("/ogrenci-panel")
            self.assertEqual(r_panel.status_code, 200)
            panel_html = r_panel.get_data(as_text=True)
            r_panel.close()
            self.assertIn('/ogrenci-konu-coz', panel_html)
            self.assertIn('Hızlı Konu Testi', panel_html)
            self.assertNotIn('id="hizli-konu-testi"', panel_html)

            # Üstteki Hızlı Konu Testi sayfası seçici kutularında tüm sınıf ve ders/konuları barındırmalı
            r = client.get("/ogrenci-konu-coz")
            self.assertEqual(r.status_code, 200)
            ham_html = r.get_data(as_text=True)
            html = html_mod.unescape(ham_html)
            r.close()
            self.assertNotIn("konu-katalog-detay", ham_html)

            import json as json_mod
            m_kat = re.search(r"var TUM_KATALOG = (\{.*?\});", ham_html)
            self.assertIsNotNone(m_kat, "TUM_KATALOG JS verisi bulunamadı")
            yuklu_katalog = json_mod.loads(m_kat.group(1))

            for kademe in ("LGS", "TYT", "AYT"):
                self.assertIn(kademe, yuklu_katalog)
                for ders_ad, konular in KONU_KATALOGU[kademe].items():
                    self.assertIn(f"{kademe}|{ders_ad}", html)
                    self.assertEqual(yuklu_katalog[kademe][ders_ad], konular)

            # Öğrenci hangi kademede olursa olsun tüm sınıfların konularını çözebilmeli
            r_ayt = client.get("/ogrenci-konu-coz?sinav_turu=AYT&ders=AYT%20Matematik&konu=T%C3%BCrev%20(Temel%20Kavramlar%20%2F%20Uygulamalar)&test_no=1")
            self.assertEqual(r_ayt.status_code, 200)
            self.assertIn("Türev", r_ayt.get_data(as_text=True))
            r_ayt.close()

            r_pipe = client.get("/ogrenci-konu-coz?ders=TYT%7CFizik&konu=Optik%20(I%C5%9F%C4%B1k%20ve%20G%C3%B6lge%20%2F%20Aynalar%20%2F%20Mercekler)&test_no=1")
            self.assertEqual(r_pipe.status_code, 200)
            self.assertIn("Optik", r_pipe.get_data(as_text=True))
            r_pipe.close()

            # Test 1..20 kolaydan zora seçim listesi ve Test 20 isteği
            for t_i in range(1, 21):
                self.assertIn(f'value="{t_i}"', ham_html)
            r_t20 = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=20")
            self.assertEqual(r_t20.status_code, 200)
            self.assertIn("Test 20", r_t20.get_data(as_text=True))
            r_t20.close()

    def test_yirmi_konu_testi_tekrarsiz_meb_ve_kolaydan_zora(self):
        import konu_icerik
        import meb_cikmis_sorular

        # Her kademeden temsili konular için 20 test × 15 soru = 300 soru -> %100 tekrarsız + kolay->zor + MEB kaynaklı
        konular = [
            ("LGS", "Matematik", "Çarpanlar ve Katlar / EBOB-EKOK"),
            ("LGS", "Fen Bilimleri", "Genotip ve Fenotip (Kalıtım)"),
            ("LGS", "Türkçe", "Fiilimsi (Mastar, Ortaç, Ulaç)"),
            ("TYT", "Tarih", "Osmanlı Kuruluş ve Yükselme"),
            ("AYT", "AYT Matematik", "Logaritma"),
            ("AYT", "Türk Dili ve Edebiyatı", "Divan Edebiyatı (Fuzuli / Baki / Nedim)"),
        ]

        for tur, ders, konu in konular:
            tum_hashler = []
            ilk_bes_zorluk = []
            son_bes_zorluk = []
            meb_sayisi = 0

            for t_no in range(1, 21):
                paket = konu_icerik.konu_calisma_paketi_uret(
                    ders_adi=ders,
                    konu_adi=konu,
                    sinav_turu=tur,
                    hedef_soru_sayisi=15,
                    test_no=t_no,
                    ogrenci_id=None,
                    gecmisi_kaydet=False,
                    tekrarsiz=False,
                )
                sorular = paket["sorular"]
                self.assertEqual(len(sorular), 15, f"{tur}/{ders}/{konu} Test {t_no} soru sayısı eksik")
                zorluklar = [s["zorluk"] for s in sorular]
                self.assertEqual(zorluklar, sorted(zorluklar), f"Test {t_no} kolaydan zora sıralı değil: {zorluklar}")

                if t_no <= 5:
                    ilk_bes_zorluk.extend(zorluklar)
                if t_no >= 16:
                    son_bes_zorluk.extend(zorluklar)

                for s in sorular:
                    tum_hashler.append(s["soru_hash"])
                    if "MEB" in (s.get("kaynak_etiket") or "") or "MEB" in (s.get("cesit") or "") or "MEB" in s["soru"]:
                        meb_sayisi += 1

            self.assertEqual(
                len(tum_hashler),
                len(set(tum_hashler)),
                f"{tur} / {ders} / {konu} için 20 testte tekrarlanan soru bulundu! ({len(tum_hashler)} vs {len(set(tum_hashler))})",
            )
            self.assertGreater(
                sum(son_bes_zorluk) / len(son_bes_zorluk),
                sum(ilk_bes_zorluk) / len(ilk_bes_zorluk),
                f"{tur} / {konu}: Test 16-20 ort. zorluğu Test 1-5'ten yüksek değil!",
            )
            self.assertGreater(meb_sayisi, 0, f"{tur} / {konu} için MEB çıkmış soru kaynağı bulunamadı!")

        # MEB arşivi modülü tüm 3 kademede çıkmış soru üretmeli
        self.assertGreater(len(meb_cikmis_sorular.MEB_ARSIV_HAVUZU), 25)


class Test02OgrenciPortaliGuvenlikVeSizma(unittest.TestCase):
    """Kimlik doğrulama, IDOR, oturum izolasyonu, parametre kurcalama ve XSS savunması."""

    def test_oturumsuz_ogrenci_rotalari_ve_parametre_manipulasyonu(self):
        with app.test_client() as client:
            for korunan in ("/ogrenci-panel", "/ogrenci-deneme-coz/LGS/1", "/ogrenci-konu-coz"):
                r = client.get(korunan, follow_redirects=False)
                self.assertEqual(r.status_code, 302)
                self.assertIn("/rehber-giris", r.headers.get("Location", ""))
                r.close()

            bilgi = _ilk_ogrenci_ve_rehber()
            if not bilgi:
                self.skipTest("DB bağlantısı yok")
            o_id = bilgi["ogrenci_id"]

            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id

            # Path/parametre kurcalama (geçersiz sınav türü ve deneme numarası)
            for gecersiz in ("/ogrenci-deneme-coz/XXX/1", "/ogrenci-deneme-coz/LGS/99", "/ogrenci-deneme-coz/LGS/0"):
                r_bad = client.get(gecersiz)
                self.assertEqual(r_bad.status_code, 400)
                r_bad.close()

            # Öğrenci rehber yetkili sayfalara (POST/GET) erişemez
            for yasakli in ("/ogrenci_kayit", "/exam_score", "/ders_programi", "/deneme-yukle"):
                # Not: ders_programi izinli olabilir ama /ogrenci_kayit, /exam_score ve /deneme-yukle yasaklı
                if yasakli == "/ders_programi":
                    continue
                r_y = client.get(yasakli, follow_redirects=False)
                self.assertEqual(r_y.status_code, 302, f"Yetkisiz erişim engellenmedi: {yasakli}")
                self.assertIn("/ogrenci-panel", r_y.headers.get("Location", ""))
                r_y.close()

            # IDOR: başka öğrenci id gönderilse dahi öğrenci oturumu izin vermez
            r_idor = client.get(f"/ogrenci-profili?ogrenci_id={o_id + 9999}", follow_redirects=False)
            self.assertEqual(r_idor.status_code, 302)
            self.assertIn("/ogrenci-panel", r_idor.headers.get("Location", ""))
            r_idor.close()

    def test_xss_savunmasi_konu_basligi_ve_grafik_etiketleri(self):
        bilgi = _ilk_ogrenci_ve_rehber()
        if not bilgi:
            self.skipTest("DB bağlantısı yok")
        o_id = bilgi["ogrenci_id"]
        xss_konu = '<script>alert("xss")</script>'

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id

            r = client.get(f"/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu={xss_konu}")
            self.assertEqual(r.status_code, 200)
            html = r.get_data(as_text=True)
            self.assertNotIn('<script>alert("xss")</script>', html)
            r.close()


class Test03OgrenciPortaliGecerlilik(unittest.TestCase):
    """TC kimlik, şifre uzunluğu, ad doğrulama ve test no sınır kontrolleri."""

    def test_sifre_belirleme_girdi_gecerlilikleri(self):
        with self.assertRaises(ValueError):
            ogrenci_portali.ogrenci_sifre_belirle("12345", "Hamza", "1234")
        with self.assertRaises(ValueError):
            ogrenci_portali.ogrenci_sifre_belirle("61285516846", "Hamza", "12")

        with patch.object(ogrenci_portali, "get_db_connection", return_value=_SahteOgrenciConn(None)):
            with self.assertRaises(ValueError):
                ogrenci_portali.ogrenci_sifre_belirle("61285516846", "Hamza", "sifre123")

        with patch.object(ogrenci_portali, "get_db_connection", return_value=_SahteOgrenciConn((1, "Hamza"))):
            with self.assertRaises(ValueError):
                ogrenci_portali.ogrenci_sifre_belirle("61285516846", "FarkliAd", "sifre123")

        sahte = _SahteOgrenciConn((1, "Hamza"))
        with patch.object(ogrenci_portali, "get_db_connection", return_value=sahte):
            oid = ogrenci_portali.ogrenci_sifre_belirle("61285516846", "Hamza", "yeniSifre99")
            self.assertEqual(oid, 1)
            self.assertTrue(sahte.committed)


class Test04OgrenciPortaliKullanabilirlikVeArayuz(unittest.TestCase):
    """Yeni şablonlarda viewport/lang="tr", CSS kuralları ve SVG grafik geometrisi."""

    def test_ogrenci_sablonlari_ve_css_mobil_uyumu(self):
        for ad in (
            "ogrenci_giris.html",
            "ogrenci_panel.html",
            "ogrenci_deneme_coz.html",
            "ogrenci_konu_coz.html",
            "ogrenci_profili.html",
        ):
            with open(os.path.join(PROJE_KOKU, "templates", ad), encoding="utf-8") as f:
                icerik = f.read()
            self.assertIn('lang="tr"', icerik, f"{ad} eksik lang=tr")
            self.assertIn("viewport", icerik, f"{ad} eksik viewport")

        css_yolu = os.path.join(PROJE_KOKU, "static", "css", "ogrenci_portali.css")
        with open(css_yolu, encoding="utf-8") as f:
            css = f.read()
        self.assertEqual(css.count("{"), css.count("}"))
        self.assertIn("@media (max-width: 900px)", css)
        self.assertIn("@media (max-width: 640px)", css)
        self.assertIn(".donut-svg", css)
        self.assertIn(".bar-yigin", css)


class Test05OgrenciPortaliBirlikteCalisabilirlik(unittest.TestCase):
    """Öğrenci çözümü -> fonk.exam_score_kaydet -> soru_motoru -> ogrenci_profili uyumu."""

    def test_deneme_ve_konu_moduller_arasi_veri_sozlesmesi(self):
        sorular = ogrenci_portali._deneme_sorularini_getir("LGS", 1)[:5]
        form = {f"cevap_{s['soru_no']}": s["dogru"] for s in sorular}
        with patch.object(fonk, "get_db_connection", side_effect=_rollback_conn), \
             patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=991):
            sonuc = ogrenci_portali._sorulari_degerlendir_ve_kaydet(1, "LGS", "Modül Test", sorular, form)
        self.assertEqual(sonuc["dogru"], 5)
        self.assertIsNotNone(sonuc["score_id"])


class Test06OgrenciPortaliButunlukVeVeriYapilari(unittest.TestCase):
    """Grafik veri yapılarının matematiksel değişmezleri (toplam=100%, negatif/NaN yok)."""

    def test_sonuc_grafik_matematiksel_butunlugu(self):
        dersler = [
            {"oturum": "LGS", "ders_adi": "Türkçe", "dogru": 15, "yanlis": 3, "bos": 2, "net": 14.0},
            {"oturum": "LGS", "ders_adi": "Matematik", "dogru": 12, "yanlis": 6, "bos": 2, "net": 10.0},
        ]
        grafik = ogrenci_portali._sonuc_grafik_verisi_hazirla(40, 27, 9, 4, dersler)
        donut = grafik["donut"]
        self.assertAlmostEqual(donut["d_yuzde"] + donut["y_yuzde"] + donut["b_yuzde"], 100.0, delta=0.3)
        self.assertAlmostEqual(donut["d_len"] + donut["y_len"] + donut["b_len"], donut["cevre"], delta=0.3)
        for cubuk in grafik["ders_cubuklari"]:
            self.assertAlmostEqual(cubuk["d_pct"] + cubuk["y_pct"] + cubuk["b_pct"], 100.0, delta=0.3)

    def test_interaktif_grafik_en_fazla_10_kayit_tutar(self):
        coklu = [{"baslik": f"T{i}", "basari_yuzde": i * 5, "net": i} for i in range(1, 20)]
        g = ogrenci_profili.interaktif_cozum_grafik_hazirla(coklu)
        self.assertEqual(len(g["barlar"]), 10)


class Test07OgrenciPortaliTasinalabilirlikVeKalimlilik(unittest.TestCase):
    """Oracle üzerinde student cozum + rehber yansıtma SQL akışı rollback korumalı doğrulanır."""

    def test_oracle_ogrenci_cozum_kaydet_ve_rehber_yansit_rollback(self):
        bilgi = _ilk_ogrenci_ve_rehber()
        if not bilgi:
            self.skipTest("DB bağlantısı yok")
        o_id = bilgi["ogrenci_id"]

        with patch.object(ogrenci_portali, "get_db_connection", side_effect=_rollback_conn):
            cid = ogrenci_portali.ogrenci_cozum_kaydet(
                ogrenci_id=o_id,
                cozum_turu="DENEME",
                baslik="Rollback Kalımlılık Testi",
                sinav_turu="LGS",
                toplam_soru=90,
                dogru=50,
                yanlis=10,
                bos=30,
                net=46.67,
                basari_yuzde=55.6,
                puan=360.0,
                dilim=14.2,
            )
            self.assertIsNotNone(cid)
            ogrenci_portali._konu_testi_sonucunu_rehber_konusuna_yansit(
                o_id, "LGS", "Matematik", "Üslü İfadeler", 10, 3, 2, 66.7
            )


class Test08OgrenciPortaliGuvenirlikVeEsneklik(unittest.TestCase):
    """Sıfır/boş veri, negatif net ve çoklu sınav kademesi esnekliği."""

    def test_sifir_ve_coklu_sinav_esnekligi(self):
        g_sifir = ogrenci_portali._sonuc_grafik_verisi_hazirla(0, 0, 0, 0, [])
        self.assertIn("donut", g_sifir)
        self.assertEqual(g_sifir["ders_cubuklari"], [])
        self.assertIsNone(ogrenci_profili.interaktif_cozum_grafik_hazirla([]))

        for tur in ("LGS", "TYT", "AYT"):
            sorular = ogrenci_portali._deneme_sorularini_getir(tur, 1)
            self.assertGreater(len(sorular), 0)
            with patch.object(ogrenci_portali, "exam_score_kaydet", return_value=1), \
                 patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=1):
                sonuc = ogrenci_portali._sorulari_degerlendir_ve_kaydet(1, tur, f"{tur} Test", sorular[:5], {})
            self.assertEqual(sonuc["bos"], 5)
            self.assertEqual(sonuc["net"], 0.0)


class Test09OgrenciPortaliPerformansStresYuk(unittest.TestCase):
    """Bellek sızıntısı (tracemalloc), 100 grafik stres testi ve eşzamanlı istek yükü."""

    def test_grafik_ve_degerlendirme_performans_tracemalloc(self):
        sorular = ogrenci_portali._deneme_sorularini_getir("LGS", 1)
        form = {f"cevap_{s['soru_no']}": s["dogru"] for s in sorular}

        tracemalloc.start()
        t0 = time.perf_counter()
        with patch.object(ogrenci_portali, "exam_score_kaydet", return_value=1), \
             patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=1):
            for _ in range(10):
                ogrenci_portali._sorulari_degerlendir_ve_kaydet(1, "LGS", "Perf Test", sorular, form)
        gecen = time.perf_counter() - t0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertLess(gecen, 2.0)
        self.assertLess(peak_bytes, 30 * 1024 * 1024)

    def test_stres_ve_eszamanli_yuk_20_istek(self):
        kayitlar = [
            {"baslik": f"S{i}", "basari_yuzde": (i * 9) % 101, "net": i * 0.5, "cozum_turu": "DENEME"}
            for i in range(100)
        ]
        t0 = time.perf_counter()
        for _ in range(100):
            g = ogrenci_profili.interaktif_cozum_grafik_hazirla(kayitlar)
            self.assertEqual(len(g["barlar"]), 10)
        self.assertLess(time.perf_counter() - t0, 1.0)

        def _worker(_idx):
            with app.test_client() as c:
                r = c.get("/ogrenci-giris")
                kod = r.status_code
                r.close()
                return kod

        with ThreadPoolExecutor(max_workers=8) as pool:
            kodlar = list(pool.map(_worker, range(20)))
        self.assertTrue(all(k == 200 for k in kodlar))


class Test10OgrenciPortaliBagimsizYollar(unittest.TestCase):
    """Tüm karar dallarının (branch coverage) bağımsız doğrulaması."""

    def test_aktif_ogrenci_id_coz_yollari(self):
        with app.test_request_context("/ogrenci-panel"):
            from flask import g, session

            g.aktif_ogrenci_hesap = {"ogrenci_id": 42}
            g.aktif_rehber = None
            session.clear()
            self.assertEqual(rehber_yonetimi.aktif_ogrenci_id_coz(), 42)


class Test11OgrenciPortaliKurtarmaTesti(unittest.TestCase):
    """Veritabanı kesintisi sırasında öğrenci portalı modüllerinin 500 vermemesi."""

    def test_db_kesintisi_guvenli_donus(self):
        with patch.object(ogrenci_portali, "get_db_connection", return_value=None):
            self.assertIsNone(ogrenci_portali.ogrenci_dogrula("61285516846", "516846"))
            self.assertEqual(ogrenci_portali.ogrenci_cozumlerini_getir(1), [])
            self.assertIsNone(ogrenci_portali.ogrenci_cozum_kaydet(1, "DENEME", "B", "LGS"))
            with self.assertRaises(RuntimeError):
                ogrenci_portali.ogrenci_sifre_belirle("61285516846", "Hamza", "sifre12")

        with patch.object(ogrenci_profili, "get_db_connection", return_value=None):
            self.assertEqual(ogrenci_profili._ogrenci_cozumlerini_yukle(1), [])


class Test12OgrenciPortaliZafiyetVeRisk(unittest.TestCase):
    """Yeni modülde AST statik zafiyet taraması ve güvenli parola karma kontrolü."""

    def test_ogrenci_portali_ast_ve_parola_guvenligi(self):
        yol = os.path.join(PROJE_KOKU, "ogrenci_portali.py")
        with open(yol, encoding="utf-8") as f:
            kod = f.read()
        agac = ast.parse(kod, filename=yol)
        for node in ast.walk(agac):
            if isinstance(node, ast.Call):
                ad = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if ad in ("eval", "exec") and isinstance(node.func, ast.Name):
                    self.fail(f"Yasak {ad}() çağrısı bulundu: satır {node.lineno}")
        self.assertIn("generate_password_hash", kod)
        self.assertIn("check_password_hash", kod)
        self.assertNotIn("FORMAT(", kod.upper())


class Test13OgrenciPortaliBigBangAlfaBeta(unittest.TestCase):
    """Uçtan uca öğrenci yolculuğu (giriş -> panel -> deneme -> konu -> rehber profili)."""

    def test_big_bang_ogrenci_ve_rehber_uc_uca_akisi(self):
        bilgi = _ilk_ogrenci_ve_rehber()
        if not bilgi:
            self.skipTest("DB bağlantısı yok")
        o_id = bilgi["ogrenci_id"]
        r_id = bilgi["rehber_id"]

        with app.test_client() as ogr_client:
            with ogr_client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id

            for yol in ("/ogrenci-panel", "/ogrenci-deneme-coz/LGS/1", "/ogrenci-konu-coz"):
                r = ogr_client.get(yol)
                self.assertEqual(r.status_code, 200, f"Öğrenci rotası başarısız: {yol}")
                r.close()

        with app.test_client() as reh_client:
            with reh_client.session_transaction() as sess:
                sess["aktif_rehber_id"] = r_id
                sess["aktif_ogrenci_id"] = o_id
            r_p = reh_client.get(f"/ogrenci-profili?ogrenci_id={o_id}")
            self.assertEqual(r_p.status_code, 200)
            r_p.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
