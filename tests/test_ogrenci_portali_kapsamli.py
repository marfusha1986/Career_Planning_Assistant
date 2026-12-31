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

        with patch.object(ogrenci_portali, "exam_score_kaydet", return_value=12345) as m_exam, \
             patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=54321) as m_cozum, \
             patch.object(ogrenci_portali, "ogrenci_soru_takip_kaydet", return_value={"kaydedilen": 0, "arsivlenen": 0, "yanlis_bekleyen": 0}):
            sonuc = ogrenci_portali._sorulari_degerlendir_ve_kaydet(1, "LGS", "LGS Özgün Deneme #1", sorular, form)

        self.assertEqual(sonuc["dogru"], 60)
        self.assertEqual(sonuc["yanlis"], 15)
        self.assertEqual(sonuc["bos"], 15)
        self.assertEqual(sonuc["net"], 55.0)
        self.assertIsNone(sonuc["score_id"])
        m_exam.assert_not_called()
        m_cozum.assert_called_once()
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

        # Tüm çözülen dersler grafikte farklı bar rengiyle yer almalı ve ders tablosu üretilmeli
        cok_ders = [
            {"baslik": "Matematik T1", "ders_adi": "Matematik", "dogru": 16, "yanlis": 4, "bos": 0, "basari_yuzde": 80.0, "net": 14.67, "cozum_turu": "KONU", "tarih": "26.12.2026"},
            {"baslik": "Türkçe T1", "ders_adi": "Türkçe", "dogru": 18, "yanlis": 2, "bos": 0, "basari_yuzde": 90.0, "net": 17.33, "cozum_turu": "KONU", "tarih": "26.12.2026"},
            {"baslik": "Fen T1", "ders_adi": "Fen Bilimleri", "dogru": 15, "yanlis": 5, "bos": 0, "basari_yuzde": 75.0, "net": 13.33, "cozum_turu": "KONU", "tarih": "26.12.2026"},
            {"baslik": "İngilizce T1", "ders_adi": "Yabancı Dil", "dogru": 20, "yanlis": 0, "bos": 0, "basari_yuzde": 100.0, "net": 20.0, "cozum_turu": "KONU", "tarih": "26.12.2026"},
        ]
        g_ders = ogrenci_profili.interaktif_cozum_grafik_hazirla(cok_ders)
        self.assertEqual(len(g_ders["ders_barlari"]), 4)
        self.assertEqual(len({b["renk"] for b in g_ders["ders_barlari"]}), 4, "Her ders farklı bar rengi almalı!")
        self.assertEqual(len(g_ders["ders_tablosu"]), 4)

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

            # Tüm sınıflarda (LGS, ARA, YKS) 'Karne Yükle' bölümü 'Eksik Olduğun Konular' bölümünden önce yer almalı
            for ogr_id in (1, 2, 3):
                with client.session_transaction() as sess:
                    sess["aktif_ogrenci_giris_id"] = ogr_id
                rp = client.get("/ogrenci-panel")
                self.assertEqual(rp.status_code, 200)
                phtml = rp.get_data(as_text=True)
                rp.close()
                idx_karne = phtml.find('id="panel_karne_yukle_karti"')
                idx_eksik = phtml.find('id="panel_eksik_konular_karti"')
                self.assertGreater(idx_karne, 0, f"ogrenci_id={ogr_id} için panel_karne_yukle_karti bulunamadı")
                self.assertGreater(idx_eksik, idx_karne, f"ogrenci_id={ogr_id} için karne yükle bölümü eksik konulardan önce olmalı")
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = 1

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

    def test_eksik_konu_10_test_20_soru_internet_havuzu_ve_tekrarsiz(self):
        """Eksik konularda >=10 test, her biri 20 soru, kolaydan zora, %100 tekrarsız ve internet havuzu entegreli olmalı."""
        import internet_soru_havuzu
        import konu_icerik

        # 1) İnternet soru havuzu özeti, HTML ayrıştırıcı ve DB tekilleştirme kontrolü
        ozet = internet_soru_havuzu.internet_havuzu_ozeti()
        self.assertGreaterEqual(ozet["toplam_soru"], 20)
        ornek_html = """
        <p>Soru 1: Aşağıdaki cümlelerin hangisinde yazım yanlışı vardır?
        A) Yarın sinemaya gidelim mi?
        B) Sen de bizimle gelmelisin.
        C) Ev de kimse kalmadığı için dışarı çıktı.
        D) Bu kitabı iki günde bitirdim.
        Doğru Cevap: C</p>
        """
        ayrisan = internet_soru_havuzu._html_metinden_soru_ayristir(ornek_html, "https://odsgm.meb.gov.tr/test")
        self.assertEqual(len(ayrisan), 1)
        self.assertEqual(ayrisan[0]["dogru"], "C")

        # 2) Her eksik konuda en az 10 test × 20 soru = 200 tekrarsız soru + kolay->zor
        konular = [
            ("LGS", "Türkçe", "Yazım Kuralları"),
            ("LGS", "Türkçe", "Cümlede Anlam"),
            ("LGS", "Türkçe", "Sözcükte Anlam"),
            ("LGS", "Matematik", "Üslü İfadeler"),
            ("LGS", "Fen Bilimleri", "Mevsimler ve İklim"),
            ("LGS", "T.C. İnkılap Tarihi", "Atatürk'ün Hayatı ve Eserleri"),
            ("LGS", "Din Kültürü", "İbadetler (Namaz, Oruç, Hac, Zekât)"),
            ("LGS", "Yabancı Dil", "Dialogue (Karşılıklı Konuşma)"),
            ("TYT", "Matematik", "Problemler (Sayı / Yaş / İşçi)"),
            ("TYT", "Coğrafya", "Türkiye'nin Coğrafi Konumu"),
            ("TYT", "Felsefe", "Bilgi Felsefesi"),
            ("TYT", "Fizik", "Hareket ve Kuvvet"),
            ("AYT", "AYT Matematik", "Türev (Temel Kavramlar / Uygulamalar)"),
            ("AYT", "Türk Dili ve Edebiyatı", "Divan Edebiyatı (Fuzuli / Baki / Nedim)"),
            ("AYT", "AYT Kimya", "Kimyasal Denge"),
            ("AYT", "AYT Biyoloji", "Genden Proteine (DNA / Protein Sentezi)"),
        ]
        for tur, ders, konu in konular:
            tum_hashler = []
            ilk_3_zorluk = []
            son_3_zorluk = []
            for t_no in range(1, 11):
                paket = konu_icerik.konu_calisma_paketi_uret(
                    ders_adi=ders,
                    konu_adi=konu,
                    sinav_turu=tur,
                    hedef_soru_sayisi=20,
                    test_no=t_no,
                    ogrenci_id=None,
                    gecmisi_kaydet=False,
                    tekrarsiz=False,
                )
                sorular = paket["sorular"]
                self.assertEqual(len(sorular), 20, f"{tur}/{ders}/{konu} Test {t_no} soru sayısı 20 olmalı")
                zorluklar = [s["zorluk"] for s in sorular]
                self.assertEqual(zorluklar, sorted(zorluklar), f"{konu} Test {t_no} kolaydan zora sıralı değil")
                if t_no <= 3:
                    ilk_3_zorluk.extend(zorluklar)
                if t_no >= 8:
                    son_3_zorluk.extend(zorluklar)
                for s in sorular:
                    tum_hashler.append(s["soru_hash"])
            self.assertEqual(len(tum_hashler), 200)
            self.assertEqual(len(tum_hashler), len(set(tum_hashler)), f"{konu} 10 testte tekrar tespit edildi!")
            self.assertGreater(
                sum(son_3_zorluk) / len(son_3_zorluk),
                sum(ilk_3_zorluk) / len(ilk_3_zorluk),
                f"{konu} Test 8-10 zorluk ortalaması Test 1-3'ten büyük olmalı",
            )

        # 2B) Başarı yükselişi ve öğrenme kazanımı hesabı + tüm sınıflar oturum çözümü
        self.assertEqual(ogrenci_portali._konu_sinav_turu_coz("Türk Dili ve Edebiyatı", "ARA", "SDS"), "AYT")
        self.assertEqual(ogrenci_portali._konu_sinav_turu_coz("Matematik", "ARA", "SDS"), "TYT")
        self.assertEqual(ogrenci_portali._konu_sinav_turu_coz("Coğrafya", "YKS", None), "TYT")
        self.assertEqual(ogrenci_portali._konu_sinav_turu_coz("AYT Matematik", "YKS", None), "AYT")
        self.assertEqual(ogrenci_portali._konu_sinav_turu_coz("T.C. İnkılap Tarihi", "LGS", None), "LGS")
        ilerleme = ogrenci_portali._konu_test_ilerleme_bilgisi([
            {"cozum_turu": "KONU", "ders_adi": "Türkçe", "konu_adi": "Yazım Kuralları", "test_no": 2, "basari_yuzde": 80.0},
            {"cozum_turu": "KONU", "ders_adi": "Türkçe", "konu_adi": "Yazım Kuralları", "test_no": 1, "basari_yuzde": 45.0},
        ])
        bilgi = ilerleme[("türkçe", "yazım kuralları")]
        self.assertEqual(bilgi["ilk_basari"], 45.0)
        self.assertEqual(bilgi["son_basari"], 80.0)
        self.assertEqual(bilgi["yukselis_puani"], 35.0)
        self.assertTrue(bilgi["trend_noktalari"])

        # 3) HTTP arayüz kontrolü: LGS, YKS (TYT/AYT) ve ARA sınıf ekranları aynı şekilde çalışmalı
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = 1
            r = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=T%C3%BCrk%C3%A7e&konu=Yaz%C4%B1m%20Kurallar%C4%B1&test_no=1")
            self.assertEqual(r.status_code, 200)
            html = r.get_data(as_text=True)
            self.assertIn("20 Soru", html)
            self.assertIn('id="canli_konu_halka_svg"', html)
            self.assertIn("10 Test İlerleme Çubuğu", html)
            self.assertIn("Başarı Yükselişi Trend Grafiği", html)
            self.assertEqual(len([m for m in __import__("re").findall(r'name="cevap_\d+"', html)]) // 5, 20)
            for t_i in range(1, 11):
                self.assertIn(f"Test {t_i}", html)
            r.close()

            r_panel = client.get("/ogrenci-panel")
            self.assertEqual(r_panel.status_code, 200)
            panel_html = r_panel.get_data(as_text=True)
            self.assertIn("10+ Testlik Tekrarsız Telafi Serisi", panel_html)
            self.assertIn("en az 10 test", panel_html)
            self.assertIn("20 soru", panel_html)
            self.assertIn("İnternet Soru Havuzu", panel_html)
            self.assertIn('id="panel_eksik_konular_karti"', panel_html)
            self.assertIn('class="hidden-block" id="panel_eksik_konular_icerik"', panel_html)
            self.assertIn("eksik_konular_kapak.svg", panel_html)
            self.assertIn("yanlis_havuz_kapak.svg", panel_html)
            self.assertIn("10 Test İlerleme Grafiği", panel_html)
            self.assertIn("Başarı Yükselişi Trend Grafiği", panel_html)
            r_panel.close()

            # Melek Naz (YKS / TYT / AYT / Ara Sınıf öğrencisi) oturumuyla doğrulama
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = 2
            r_yks_panel = client.get("/ogrenci-panel")
            self.assertEqual(r_yks_panel.status_code, 200)
            yks_panel_html = r_yks_panel.get_data(as_text=True)
            self.assertIn('id="panel_eksik_konular_karti"', yks_panel_html)
            self.assertIn("eksik_konular_kapak.svg", yks_panel_html)
            r_yks_panel.close()

            r_ara_sds = client.get("/ogrenci-konu-coz?sinav_turu=SDS&ders=T%C3%BCrk%20Dili%20ve%20Edebiyat%C4%B1&test_no=1")
            self.assertEqual(r_ara_sds.status_code, 200)
            ara_html = r_ara_sds.get_data(as_text=True)
            self.assertIn("20 Soru", ara_html)
            self.assertIn("Test 10", ara_html)
            self.assertIn('id="canli_konu_halka_svg"', ara_html)
            self.assertEqual(len(set(__import__("re").findall(r'name="(cevap_\d+)"', ara_html))), 20)
            r_ara_sds.close()


class Test02OgrenciPortaliGuvenlikVeSizma(unittest.TestCase):
    """Kimlik doğrulama, IDOR, oturum izolasyonu, parametre kurcalama ve XSS savunması."""

    def test_oturumsuz_ogrenci_rotalari_ve_parametre_manipulasyonu(self):
        with app.test_client() as client:
            for korunan in ("/ogrenci-panel", "/ogrenci-deneme-coz/LGS/1", "/ogrenci-konu-coz"):
                r = client.get(korunan, follow_redirects=False)
                self.assertEqual(r.status_code, 302)
                loc = r.headers.get("Location", "")
                self.assertTrue(loc.endswith("/") or "/rehber-giris" in loc, loc)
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
        import ogrenci_soru_takip
        import yanlis_tekrar_pdf
        with patch.object(fonk, "get_db_connection", side_effect=_rollback_conn), \
             patch.object(ogrenci_soru_takip, "get_db_connection", side_effect=_rollback_conn), \
             patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=991):
            sonuc = ogrenci_portali._sorulari_degerlendir_ve_kaydet(
                1,
                "LGS",
                "Modül Test",
                sorular,
                form,
                kayitli_denemelere_ekle=True,
            )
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
                 patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=1), \
                 patch.object(ogrenci_portali, "ogrenci_soru_takip_kaydet", return_value={"kaydedilen": 0, "arsivlenen": 0, "yanlis_bekleyen": 0}):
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
             patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=1), \
             patch.object(ogrenci_portali, "ogrenci_soru_takip_kaydet", return_value={"kaydedilen": 0, "arsivlenen": 0, "yanlis_bekleyen": 0}):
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
            p_html = r_p.get_data(as_text=True)
            r_p.close()
            self.assertIn("profil_kronoloji_karti", p_html)
            self.assertIn("profil_kronoloji_kapak", p_html)
            self.assertIn('hidden-block" id="profil_kronoloji_icerik"', p_html)
            self.assertIn("profilKronolojiKartAcKapat(true)", p_html)
            self.assertIn("profilKronolojiKartAcKapat(false)", p_html)
            self.assertIn("profil_ders_yukselis_karti", p_html)
            self.assertIn('hidden-block" id="profil_ders_yukselis_icerik"', p_html)
            self.assertIn("profilDersYukselisKartAcKapat(true)", p_html)
            self.assertNotIn("profil_kronik_eksikler_karti", p_html)
            self.assertNotIn("Tekrarlayan Kronik Eksikler", p_html)
            self.assertIn("profil_konu_tekrari_yorumu_kutusu", p_html)
            idx_kronoloji = p_html.find('id="profil_kronoloji_karti"')
            idx_pot = p_html.find('id="profil_potansiyel_ust_sinir_bolumu"')
            self.assertGreater(idx_pot, idx_kronoloji, "Rehber profilinde potansiyel & üst sınır bölümü sayfa altında olmalı")

            # Tüm kademeler (LGS, ARA, YKS) için potansiyel & üst sınır bölümü sayfa en altında olmalı
            from flask import render_template as _rt
            import ogrenci_profili as _op
            for kademe_kontrol in ("LGS", "ARA", "YKS"):
                sahte_analiz = _op.ogrenci_profil_analizi_olustur(
                    ogrenci_id=None,
                    denemeler_override=[
                        {"sinav_turu": "SDS" if kademe_kontrol == "ARA" else kademe_kontrol, "deneme_adi": "D-1", "ana_net": 50.0, "puan": 350.0, "yuzdelik_dilim": 14.0, "toplam_dogru": 56, "toplam_yanlis": 24, "toplam_bos": 10, "zayif_dersler": "Matematik", "tarih": "01.11.2026", "sira": 1},
                        {"sinav_turu": "SDS" if kademe_kontrol == "ARA" else kademe_kontrol, "deneme_adi": "D-2", "ana_net": 58.0, "puan": 382.0, "yuzdelik_dilim": 10.0, "toplam_dogru": 63, "toplam_yanlis": 20, "toplam_bos": 7, "zayif_dersler": "Fizik" if kademe_kontrol != "LGS" else "Fen Bilimleri", "tarih": "15.11.2026", "sira": 2},
                    ],
                    ogrenci_turu_override=kademe_kontrol,
                )
                with app.test_request_context(f"/ogrenci-profili?ogrenci_id={o_id}"):
                    k_html = _rt("ogrenci_profili.html", ogrenci_id=o_id, analiz=sahte_analiz)
                k_kron = k_html.find('id="profil_kronoloji_karti"')
                k_pot = k_html.find('id="profil_potansiyel_ust_sinir_bolumu"')
                self.assertGreater(k_kron, 0, f"{kademe_kontrol} profilinde kronoloji kartı eksik")
                self.assertGreater(k_pot, k_kron, f"{kademe_kontrol} rehber profilinde potansiyel & üst sınır bölümü sayfa en altında olmalı")

    def test_lgs_anlik_yesil_kirmizi_ve_cozum_geri_bildirimi(self):
        """Tüm soru çözme kademelerinde (LGS, ARA/SDS, TYT, AYT) anlık doğru/yanlış ve yanlış kilitleme aktif olmalı."""
        for ogr_tur, sinav_tur in (
            ("LGS", "LGS"),
            ("LGS", "TYT"),
            ("ARA", "LGS"),
            ("ARA", "SDS"),
            ("YKS", "TYT"),
            ("YKS", "AYT"),
        ):
            self.assertTrue(
                ogrenci_portali._anlik_cozum_aktif_mi(ogr_tur, sinav_tur),
                f"{ogr_tur}/{sinav_tur} için anlık çözüm modu açık olmalı",
            )

        # LGS (1), ARA (2) ve YKS (3) öğrencileri için konu testi ve deneme sınavı anlık çözüm + kilit modunda açılmalı
        kademe_test_senaryolari = [
            (
                1,
                (
                    "/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%87arpanlar%20ve%20Katlar&test_no=1",
                    "/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%87arpanlar%20ve%20Katlar&test_no=1&mod=eksik",
                    "/ogrenci-deneme-coz/LGS/1",
                ),
            ),
            (
                2,
                (
                    "/ogrenci-deneme-coz/SDS/1",
                    "/ogrenci-konu-coz?sinav_turu=TYT&ders=Matematik&konu=Fonksiyonlar&test_no=1",
                ),
            ),
            (
                3,
                (
                    "/ogrenci-deneme-coz/TYT/1",
                    "/ogrenci-deneme-coz/AYT/1",
                    "/ogrenci-konu-coz?sinav_turu=TYT&ders=Matematik&konu=Fonksiyonlar&test_no=1",
                    "/ogrenci-konu-coz?sinav_turu=AYT&ders=Matematik&konu=T%C3%BCrev&test_no=1",
                ),
            ),
        ]
        for ogr_id, urls in kademe_test_senaryolari:
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_ogrenci_giris_id"] = ogr_id
                for url in urls:
                    r = client.get(url)
                    self.assertEqual(r.status_code, 200, f"{url} yüklenemedi")
                    html = r.get_data(as_text=True)
                    r.close()
                    self.assertIn('data-anlik-cozum="1"', html, f"{url} eksik data-anlik-cozum")
                    self.assertIn('data-dogru="', html, f"{url} eksik data-dogru")
                    self.assertIn('data-aciklama="', html, f"{url} eksik data-aciklama")
                    self.assertIn('anlik-sonuc-kutusu', html, f"{url} eksik anlik-sonuc-kutusu")
                    self.assertIn('canli_anlik_ozet', html, f"{url} eksik canli_anlik_ozet")
                    self.assertIn('static/js/anlik_soru_cozum.js', html, f"{url} eksik JS")

        # CSS ve JS dosyası bütünlüğü + yanlış cevap kilitleme mekanizması
        with open(os.path.join(PROJE_KOKU, "static", "css", "ogrenci_portali.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".sik-label.sik-dogru", css)
        self.assertIn(".sik-label.sik-yanlis", css)
        self.assertIn(".sik-label.sik-kilitli", css)
        self.assertEqual(css.count("{"), css.count("}"))

        with open(os.path.join(PROJE_KOKU, "static", "css", "konu_calisma.css"), encoding="utf-8") as f:
            konu_css = f.read()
        self.assertIn(".sik-secenek.sik-kilitli", konu_css)
        self.assertEqual(konu_css.count("{"), konu_css.count("}"))

        with open(os.path.join(PROJE_KOKU, "static", "js", "anlik_soru_cozum.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("Hatayı Nerede Yaptın / Çözüm:", js)
        self.assertIn("sik-dogru", js)
        self.assertIn("sik-yanlis", js)
        self.assertIn("soruyuKilitle", js)
        self.assertIn("data-kilitli-input", js)
        self.assertIn("kilitliSecimiKoru", js)
        self.assertIn("Yanlış olarak kilitlendi, değiştirilemez", js)

        # Konu Çalışma sayfasında da yanlış cevabın kilitlenip düzeltilememesi kontrolü
        with open(os.path.join(PROJE_KOKU, "templates", "konu_calisma.html"), encoding="utf-8") as f:
            konu_html = f.read()
        self.assertIn("konuSorusuDegerlendirVeKilitle", konu_html)
        self.assertIn("konuSoruSecimiKoru", konu_html)
        self.assertIn("Yanlış olarak kilitlendi, değiştirilemez", konu_html)

    def test_eksik_giderme_ve_tum_testlerde_sunucu_yanlis_cevap_kilidi(self):
        """Eksik giderme dahil tüm konu testleri ve denemelerde yanlış cevap sunucuda kilitlenip net yükseltmeyi engellemeli."""
        import fonk
        import ogrenci_soru_takip
        import yanlis_tekrar_pdf
        import soru_motoru

        real_conn = get_db_connection()
        if not real_conn:
            self.skipTest("Oracle DB bağlantısı yok")

        class _RollbackConnProxy:
            def __init__(self, c):
                self._c = c

            def cursor(self):
                return self._c.cursor()

            def commit(self):
                self._c.rollback()

            def rollback(self):
                self._c.rollback()

            def close(self):
                pass

        def _rc():
            return _RollbackConnProxy(real_conn)

        try:
            with patch.object(ogrenci_portali, "get_db_connection", side_effect=_rc), \
                 patch.object(ogrenci_soru_takip, "get_db_connection", side_effect=_rc), \
                 patch.object(soru_motoru, "get_db_connection", side_effect=_rc), \
                 patch.object(fonk, "get_db_connection", side_effect=_rc), \
                 patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=88801), \
                 patch.object(ogrenci_portali, "_konu_testi_sonucunu_rehber_konusuna_yansit"), \
                 patch.object(ogrenci_portali, "yanlis_havuzuna_ekle"):
                with app.test_client() as client:
                    with client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = 1

                    # 1) Eksik Giderme Testi (mod=eksik)
                    eksik_url = "/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=3&mod=eksik"
                    r1 = client.get(eksik_url)
                    self.assertEqual(r1.status_code, 200)
                    h1 = r1.get_data(as_text=True)
                    r1.close()
                    pk1 = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h1).group(1)
                    sorular_eksik = ogrenci_portali._KONU_TEST_ONBELLEK[pk1]["sorular"]
                    d1 = (sorular_eksik[0].get("dogru") or "A").upper()
                    y1 = next(h for h in ("A", "B", "C", "D") if h != d1)

                    # Yanlış cevap tıkla -> kilitlenmeli
                    rk1 = client.post(
                        "/api/ogrenci-soru-cevap-kilitle",
                        json={"paket_anahtar": pk1, "soru_no": 1, "secim": y1},
                    )
                    self.assertEqual(rk1.status_code, 200)
                    self.assertEqual(rk1.get_json(), {"ok": True, "kilitli_secim": y1, "zaten_kilitli": False})
                    rk1.close()

                    # Aynı soruyu doğru şıkla değiştirmeye çalış -> reddedilmeli ve ilk yanlış korunmalı
                    rk2 = client.post(
                        "/api/ogrenci-soru-cevap-kilitle",
                        json={"paket_anahtar": pk1, "soru_no": 1, "secim": d1},
                    )
                    self.assertEqual(rk2.status_code, 200)
                    self.assertEqual(rk2.get_json(), {"ok": True, "kilitli_secim": y1, "zaten_kilitli": True})
                    rk2.close()

                    # Sayfa yenilense bile (F5) aynı paket ve data-kilitli-secim geri gelmeli
                    r_reload = client.get(eksik_url)
                    self.assertEqual(r_reload.status_code, 200)
                    h_reload = r_reload.get_data(as_text=True)
                    r_reload.close()
                    self.assertIn(f'value="{pk1}"', h_reload)
                    self.assertIn(f'data-kilitli-secim="{y1}"', h_reload)

                    # Form POST'ta Soru 1 doğru şık olarak manipüle edilse bile sunucu kilitli yanlışı saymalı (19D / 1Y -> net 18.67)
                    post_eksik = {
                        "paket_anahtar": pk1,
                        "sinav_turu": "LGS",
                        "ders": "Matematik",
                        "konu": "Üslü İfadeler",
                        "test_no": "3",
                        "mod": "eksik",
                    }
                    for idx, s in enumerate(sorular_eksik, 1):
                        post_eksik[f"cevap_{idx}"] = (s.get("dogru") or "A").upper()
                    rp_eksik = client.post("/ogrenci-konu-coz", data=post_eksik)
                    self.assertEqual(rp_eksik.status_code, 200)
                    hp_eksik = rp_eksik.get_data(as_text=True)
                    rp_eksik.close()
                    self.assertIn("19D / 1Y", hp_eksik)
                    self.assertIn("18.67", hp_eksik)

                    # 2) İnteraktif Deneme (TYT / YKS kademesi)
                    with client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = 3
                    rd1 = client.get("/ogrenci-deneme-coz/TYT/1")
                    self.assertEqual(rd1.status_code, 200)
                    hd1 = rd1.get_data(as_text=True)
                    rd1.close()
                    pk_d = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', hd1).group(1)
                    sorular_d = ogrenci_portali._DENEME_SERVIS_ONBELLEK[pk_d]
                    d_den = (sorular_d[0].get("dogru") or "A").upper()
                    y_den = next(h for h in ("A", "B", "C", "D", "E") if h != d_den)
                    s_no_0 = sorular_d[0].get("soru_no") or 1

                    rkd = client.post(
                        "/api/ogrenci-soru-cevap-kilitle",
                        json={"paket_anahtar": pk_d, "soru_no": s_no_0, "secim": y_den},
                    )
                    self.assertEqual(rkd.status_code, 200)
                    self.assertFalse(rkd.get_json()["zaten_kilitli"])
                    rkd.close()

                    post_deneme = {"paket_anahtar": pk_d}
                    for idx, s in enumerate(sorular_d, 1):
                        post_deneme[f"cevap_{s.get('soru_no') or idx}"] = (s.get("dogru") or "A").upper()
                    rpd = client.post("/ogrenci-deneme-coz/TYT/1", data=post_deneme)
                    self.assertEqual(rpd.status_code, 200)
                    hpd = rpd.get_data(as_text=True)
                    rpd.close()
                    self.assertIn(f"{len(sorular_d) - 1}D / 1Y", hpd)
        finally:
            soru_motoru._OTURUM_GORULEN_HASHLER.pop(1, None)
            soru_motoru._OTURUM_GORULEN_HASHLER.pop(3, None)
            real_conn.rollback()
            real_conn.close()

    def test_tum_kademelerde_bireysel_gelisim_ust_sinir_potansiyel_ve_ders_programi(self):
        """LGS, ARA (SDS) ve YKS için bireysel ilerleme, beklenti, çaba, üst sınır puanı, potansiyel ve ders programı çalışmalı."""
        import ders_programi
        import ogrenci_profili

        ornek_denemeler = {
            "LGS": [
                {"sinav_turu": "LGS", "deneme_adi": "LGS-1", "ana_net": 52.0, "puan": 360.0, "yuzdelik_dilim": 15.0, "toplam_dogru": 58, "toplam_yanlis": 18, "toplam_bos": 14, "zayif_dersler": "Matematik", "tarih": "01.10.2026", "sira": 1},
                {"sinav_turu": "LGS", "deneme_adi": "LGS-2", "ana_net": 60.0, "puan": 392.0, "yuzdelik_dilim": 11.0, "toplam_dogru": 65, "toplam_yanlis": 15, "toplam_bos": 10, "zayif_dersler": "Fen Bilimleri", "tarih": "15.10.2026", "sira": 2},
            ],
            "ARA": [
                {"sinav_turu": "SDS", "deneme_adi": "11. Sınıf STS-1", "ana_net": 45.0, "puan": 280.0, "yuzdelik_dilim": 35.0, "toplam_dogru": 52, "toplam_yanlis": 28, "toplam_bos": 20, "zayif_dersler": "Fizik, Kimya", "tarih": "05.10.2026", "sira": 1},
                {"sinav_turu": "SDS", "deneme_adi": "11. Sınıf STS-2", "ana_net": 42.0, "puan": 270.0, "yuzdelik_dilim": 38.0, "toplam_dogru": 50, "toplam_yanlis": 32, "toplam_bos": 18, "zayif_dersler": "Fizik", "tarih": "20.10.2026", "sira": 2},
            ],
            "YKS": [
                {"sinav_turu": "TYT", "deneme_adi": "TYT-1", "ana_net": 70.0, "puan": 335.0, "yuzdelik_dilim": 18.0, "toplam_dogru": 76, "toplam_yanlis": 24, "toplam_bos": 20, "zayif_dersler": "Matematik", "tarih": "02.10.2026", "sira": 1},
                {"sinav_turu": "TYT", "deneme_adi": "TYT-2", "ana_net": 78.0, "puan": 362.0, "yuzdelik_dilim": 12.0, "toplam_dogru": 83, "toplam_yanlis": 20, "toplam_bos": 17, "zayif_dersler": "Fizik", "tarih": "18.10.2026", "sira": 2},
            ],
        }
        for kademe, den_list in ornek_denemeler.items():
            analiz = ogrenci_profili.ogrenci_profil_analizi_olustur(
                ogrenci_id=None,
                denemeler_override=den_list,
                ders_satirlari_override=[],
                konu_kayitlari_override=[],
                telafi_ozet_override={"toplam_soru": 40, "son_calisma": None, "calisilan_konu_sayisi": 2},
                ogrenci_turu_override=kademe,
            )
            self.assertTrue(analiz["veri_var_mi"])
            b = analiz["beklenti"]
            self.assertGreaterEqual(b["ust_sinir_net"], b["tam_caba_net"])
            self.assertGreaterEqual(b["ust_sinir_puan"], b["tam_caba_puan"])
            self.assertIn("duzey", analiz["potansiyel"])
            self.assertEqual(len(analiz["caba_teshisi"]["caba_senaryolari"]), 3)

            prog = ders_programi.kisisel_program_olustur(
                alan=None,
                ogrenci_turu=kademe,
                puan=den_list[-1]["puan"],
                zayif_dersler=den_list[-1]["zayif_dersler"],
                analiz=analiz,
            )
            self.assertEqual(len(prog["gunler"]), 7)
            self.assertEqual(prog["ogrenci_turu"], kademe)
            self.assertIsNotNone(prog["gelisim_plani"]["ust_sinir_puan"])

        # Yükseliş ve düşüş profili aynı kademede farklı haftalık soru hedefi ve strateji üretmeli
        p_yuksek = ogrenci_profili.ogrenci_profil_analizi_olustur(
            ogrenci_id=None,
            denemeler_override=ornek_denemeler["LGS"],
            ogrenci_turu_override="LGS",
        )
        p_dusus = ogrenci_profili.ogrenci_profil_analizi_olustur(
            ogrenci_id=None,
            denemeler_override=[
                {**ornek_denemeler["LGS"][0], "ana_net": 58.0, "puan": 380.0},
                {**ornek_denemeler["LGS"][1], "ana_net": 46.0, "puan": 335.0, "toplam_dogru": 52, "toplam_yanlis": 34},
            ],
            ogrenci_turu_override="LGS",
        )
        prog_y = ders_programi.kisisel_program_olustur(alan=None, ogrenci_turu="LGS", puan=392.0, analiz=p_yuksek)
        prog_d = ders_programi.kisisel_program_olustur(alan=None, ogrenci_turu="LGS", puan=335.0, analiz=p_dusus)
        self.assertGreater(prog_y["ozet"]["haftalik_soru"], prog_d["ozet"]["haftalik_soru"])
        self.assertNotEqual(prog_y["gelisim_plani"]["strateji_kod"], prog_d["gelisim_plani"]["strateji_kod"])

        # Tüm sınıf kademeleri (1=LGS, 2=ARA, 3=YKS) öğrenci panelinde ve /ders_programi rotasında erişilebilir olmalı
        with app.test_client() as client:
            for ogr_id in (1, 2, 3):
                with client.session_transaction() as sess:
                    sess.clear()
                    sess["aktif_ogrenci_giris_id"] = ogr_id
                rp = client.get("/ogrenci-panel")
                self.assertEqual(rp.status_code, 200)
                p_html = rp.get_data(as_text=True)
                rp.close()
                self.assertIn("panel_ders_programi_karti", p_html)
                self.assertIn(f"/ders_programi?ogrenci_id={ogr_id}", p_html)

                rd = client.get(f"/ders_programi?ogrenci_id={ogr_id}")
                self.assertEqual(rd.status_code, 200)
                d_html = rd.get_data(as_text=True)
                rd.close()
                self.assertIn("Haftalık Soru Hedefi", d_html)
                self.assertIn("1. Aşama", d_html)

    def test_hizli_ve_eksik_konu_sifir_cakisma_ve_meb_duzenli_havuz(self):
        """Hızlı konu testi, eksik konu testi ve deneme havuzu kesinlikle çakışmamalı; MEB havuzu düzenli genişlemeli."""
        import internet_soru_havuzu
        import konu_icerik

        test_konulari = [
            ("LGS", "Matematik", "Üslü İfadeler"),
            ("LGS", "Fen Bilimleri", "Mevsimler ve İklim"),
            ("LGS", "Türkçe", "Yazım Kuralları"),
            ("LGS", "T.C. İnkılap Tarihi", "Atatürk'ün Hayatı ve Eserleri"),
            ("LGS", "Yabancı Dil", "Dialogue (Karşılıklı Konuşma)"),
            ("TYT", "Coğrafya", "Türkiye'nin Coğrafi Konumu"),
            ("AYT", "AYT Matematik", "Türev (Temel Kavramlar / Uygulamalar)"),
        ]
        for tur, ders, konu in test_konulari:
            p_eksik = konu_icerik.konu_calisma_paketi_uret(
                ders_adi=ders, konu_adi=konu, sinav_turu=tur, hedef_soru_sayisi=20,
                test_no=1, ogrenci_id=None, gecmisi_kaydet=False, tekrarsiz=False, havuz_modu="eksik",
            )
            p_hizli = konu_icerik.konu_calisma_paketi_uret(
                ders_adi=ders, konu_adi=konu, sinav_turu=tur, hedef_soru_sayisi=20,
                test_no=1, ogrenci_id=None, gecmisi_kaydet=False, tekrarsiz=False, havuz_modu="hizli",
            )
            p_deneme = konu_icerik.konu_calisma_paketi_uret(
                ders_adi=ders, konu_adi=konu, sinav_turu=tur, hedef_soru_sayisi=20,
                test_no=1, ogrenci_id=None, gecmisi_kaydet=False, tekrarsiz=False, havuz_modu="deneme",
            )
            self.assertEqual(len(p_eksik["sorular"]), 20)
            self.assertEqual(len(p_hizli["sorular"]), 20)
            self.assertEqual(len(p_deneme["sorular"]), 20)

            h_e = {s["soru_hash"] for s in p_eksik["sorular"]}
            h_h = {s["soru_hash"] for s in p_hizli["sorular"]}
            h_d = {s["soru_hash"] for s in p_deneme["sorular"]}
            self.assertFalse(h_e & h_h, f"{tur}/{ders}/{konu}: Eksik ve Hızlı konu testinde ortak soru hash!")
            self.assertFalse(h_e & h_d, f"{tur}/{ders}/{konu}: Eksik ve Deneme havuzunda ortak soru hash!")
            self.assertFalse(h_h & h_d, f"{tur}/{ders}/{konu}: Hızlı ve Deneme havuzunda ortak soru hash!")

            c_e = {internet_soru_havuzu.soru_cekirdek_hash_hesapla(s["soru"]) for s in p_eksik["sorular"]}
            c_h = {internet_soru_havuzu.soru_cekirdek_hash_hesapla(s["soru"]) for s in p_hizli["sorular"]}
            self.assertFalse(c_e & c_h, f"{tur}/{ders}/{konu}: Eksik ve Hızlı çekirdek sorusu çakıştı!")

        # MEB düzenli kazanım güncelleme partileri farklı ve benzersiz sorular üretmeli
        b1 = internet_soru_havuzu._meb_duzenli_kazanim_paketi_uret(batch_no=1, adet_per_konu=1)
        b2 = internet_soru_havuzu._meb_duzenli_kazanim_paketi_uret(batch_no=2, adet_per_konu=1)
        self.assertGreater(len(b1), 80)
        b1_h = {internet_soru_havuzu.soru_hash_hesapla(x["soru"]) for x in b1}
        b2_h = {internet_soru_havuzu.soru_hash_hesapla(x["soru"]) for x in b2}
        self.assertFalse(b1_h & b2_h, "MEB ardışık partileri çakışmamalı!")

        with patch.object(internet_soru_havuzu, "get_db_connection", side_effect=_rollback_conn):
            res_senk = internet_soru_havuzu.meb_duzenli_guncelle_calistir(web_tara=False, zorla=True)
            self.assertFalse(res_senk["atlandi_mi"])
            self.assertGreater(res_senk["batch_no"], 0)
            self.assertTrue(res_senk["ozet"]["otomatik_guncelleme_aktif"])

        # Aynı öğrenci oturumunda sayfa/kartlar arası çakışma olmamalı
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = 1
            r1 = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=1&mod=eksik")
            r2 = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=1&mod=hizli")
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            h1 = r1.get_data(as_text=True)
            h2 = r2.get_data(as_text=True)
            r1.close()
            r2.close()
            self.assertIn("Eksik Konu Telafi Testi", h1)
            self.assertIn("Hızlı Konu Testi", h2)
            s_e = set(re.findall(r'<div class="soru-metni">(.*?)</div>', h1, re.S))
            s_h = set(re.findall(r'<div class="soru-metni">(.*?)</div>', h2, re.S))
            self.assertEqual(len(s_e), 20)
            self.assertEqual(len(s_h), 20)
            self.assertFalse(s_e & s_h, "HTTP cevabında Eksik ve Hızlı konu testleri aynı soruyu göstermemeli!")

    def test_kronik_eksikler_tum_derslerden_cikarilir(self):
        """Kronik eksikler sadece Matematik/Türkçe değil tüm derslerden çıkarılmalı ve dengeli listelenmeli."""
        import ogrenci_profili

        den_lgs = [
            {"sinav_turu": "LGS", "deneme_adi": "LGS-1", "ana_net": 54.0, "puan": 365.0, "yuzdelik_dilim": 14.0, "toplam_dogru": 60, "toplam_yanlis": 18, "toplam_bos": 12, "zayif_dersler": "Matematik, Fen", "tarih": "01.10.2026", "sira": 1},
            {"sinav_turu": "LGS", "deneme_adi": "LGS-2", "ana_net": 56.0, "puan": 372.0, "yuzdelik_dilim": 13.0, "toplam_dogru": 62, "toplam_yanlis": 18, "toplam_bos": 10, "zayif_dersler": "Matematik, Fen", "tarih": "15.10.2026", "sira": 2},
        ]
        # Konu tablosunda sadece Türkçe + Matematik var; ders satırlarında ise tüm 6 LGS dersi var
        konu_kayitlari_sadece_tm = [
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Türkçe", "konu_adi": "Yazım Kuralları", "dogru": 1, "yanlis": 2, "bos": 0, "eksik_durumu": "EKSIK"},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Türkçe", "konu_adi": "Yazım Kuralları", "dogru": 1, "yanlis": 2, "bos": 1, "eksik_durumu": "EKSIK"},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Matematik", "konu_adi": "Üslü İfadeler", "dogru": 1, "yanlis": 3, "bos": 0, "eksik_durumu": "EKSIK"},
        ]
        ders_satirlari_tum = [
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Türkçe", "dogru": 16, "yanlis": 4, "bos": 0, "net": 14.67},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Türkçe", "dogru": 17, "yanlis": 3, "bos": 0, "net": 16.0},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Matematik", "dogru": 10, "yanlis": 6, "bos": 4, "net": 8.0},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Matematik", "dogru": 11, "yanlis": 5, "bos": 4, "net": 9.33},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Fen Bilimleri", "dogru": 13, "yanlis": 5, "bos": 2, "net": 11.33},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Fen Bilimleri", "dogru": 14, "yanlis": 4, "bos": 2, "net": 12.67},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "T.C. İnkılap Tarihi", "dogru": 8, "yanlis": 2, "bos": 0, "net": 7.33},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "T.C. İnkılap Tarihi", "dogru": 8, "yanlis": 1, "bos": 1, "net": 7.67},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Din Kültürü", "dogru": 8, "yanlis": 2, "bos": 0, "net": 7.33},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Yabancı Dil", "dogru": 6, "yanlis": 3, "bos": 1, "net": 5.0},
        ]
        analiz = ogrenci_profili.ogrenci_profil_analizi_olustur(
            ogrenci_id=None,
            denemeler_override=den_lgs,
            ders_satirlari_override=ders_satirlari_tum,
            konu_kayitlari_override=konu_kayitlari_sadece_tm,
            ogrenci_turu_override="LGS",
        )
        kronik_dersler = {k["ders_adi"] for k in analiz["kronik_konular"]}
        for beklenen in ("Türkçe", "Matematik", "Fen Bilimleri", "T.C. İnkılap Tarihi", "Din Kültürü", "Yabancı Dil"):
            self.assertIn(beklenen, kronik_dersler, f"Kronik eksiklerde {beklenen} dersi eksik!")

        # Canlı LGS öğrencisi panelinde ve rehber profilinde tüm derslerin eksik konulara yansıdığını doğrula
        bilgi = _ilk_ogrenci_ve_rehber()
        if bilgi:
            with app.test_client() as c_ogr:
                with c_ogr.session_transaction() as sess:
                    sess["aktif_ogrenci_giris_id"] = bilgi["ogrenci_id"]
                rp = c_ogr.get("/ogrenci-panel")
                p_html = rp.get_data(as_text=True)
                rp.close()
                self.assertIn("Fen Bilimleri", p_html)
                self.assertIn("mod=eksik", p_html)
                self.assertIn("mod=hizli", p_html)

    def test_tum_kademeler_interaktif_deneme_ve_meb_sinav_havuzu(self):
        """LGS, Ara Sınıf (SDS), TYT ve AYT için güncel interaktif denemeler ve MEB sınav havuzu çalışmalı."""
        import deneme_uretici
        import meb_sinav_havuzu

        # 1) 5-6-7. sınıf kademeleri havuzda olmamalı; yalnızca LGS, SDS, TYT, AYT desteklenmeli
        self.assertEqual(set(meb_sinav_havuzu.KADEME_TANIMLARI.keys()), {"LGS", "SDS", "TYT", "AYT"})
        self.assertIsNone(meb_sinav_havuzu._meb_ders_ve_kademe_coz("(550) TÜRKÇE – 5", True))
        self.assertIsNone(meb_sinav_havuzu._meb_ders_ve_kademe_coz("(631) MATEMATİK – 6", True))
        self.assertIsNone(meb_sinav_havuzu._meb_ders_ve_kademe_coz("(732) FEN BİLİMLERİ – 7", True))
        self.assertEqual(
            meb_sinav_havuzu._meb_ders_ve_kademe_coz("(831) MATEMATİK – 8", True),
            ("LGS", "Matematik", "LGS"),
        )
        self.assertEqual(
            meb_sinav_havuzu._meb_ders_ve_kademe_coz("(131) TARİH – 1", False),
            ("SDS", "Tarih", "SDS"),
        )
        self.assertEqual(
            meb_sinav_havuzu._meb_ders_ve_kademe_coz("(425) SEÇMELİ FİZİK – 5", False),
            ("AYT", "AYT Fizik", "AYT"),
        )

        # 2) Çok sütunlu MEB cevap anahtarı çözümleyicisi doğru çalışmalı
        ornek_ak = (
            "CEVAP ANAHTARI\n"
            "  (830) TÜRKÇE – 8          (831) MATEMATİK – 8\n"
            "       1. C                      1. A\n"
            "       2. D                      2. B\n"
        )
        cozulen_ak = meb_sinav_havuzu._cevap_anahtari_coz(ornek_ak)
        self.assertEqual(cozulen_ak.get(("830", "turkce")), {1: "C", 2: "D"})
        self.assertEqual(cozulen_ak.get(("831", "matematik")), {1: "A", 2: "B"})

        # 3) Ara Sınıf (ARA/SDS) için hazır deneme ve PDF listesi üretilebilmeli
        ara_denemeler = deneme_uretici.hazir_deneme_pdflerini_listele("ARA")
        self.assertTrue(any(d["sinav_turu"] == "SDS" for d in ara_denemeler))
        self.assertTrue(any(d["sinav_turu"] == "TYT" for d in ara_denemeler))

        # 4) Rollback korumalı DB senkronu tüm 4 kademede güncel sınav sağlamalı
        with patch.object(meb_sinav_havuzu, "get_db_connection", side_effect=_rollback_conn):
            v_once = meb_sinav_havuzu.meb_havuz_versiyonu_getir()
            senk = meb_sinav_havuzu.meb_sinavlari_cek_ve_havuzu_guncelle(
                web_tara=False,
                zorla=True,
                json_guncelle=False,
            )
            self.assertGreaterEqual(senk["ozet"]["toplam_sinav"], 4)
            self.assertEqual(set(senk["ozet"]["kademe_dagilimi"].keys()), {"AYT", "LGS", "SDS", "TYT"})

        # 4b) 30 soruluk denemeler kaldırılmış olmalı; her kademe tüm dersleriyle tam soru & süreli olmalı
        tum_meb = meb_sinav_havuzu.meb_havuz_sinavlarini_listele()
        self.assertTrue(all(int(s["soru_sayisi"]) >= 80 for s in tum_meb), f"Eksik/30 soruluk sınav kaldı: {tum_meb}")
        beklenen_dagilim = {
            "LGS": (90, 155, {"Türkçe": 20, "T.C. İnkılap Tarihi": 10, "Din Kültürü": 10, "Yabancı Dil": 10, "Matematik": 20, "Fen Bilimleri": 20}),
            "SDS": (100, 135, {"Türk Dili ve Edebiyatı": 20, "Tarih": 10, "Coğrafya": 10, "Felsefe": 5, "Din Kültürü": 5, "Matematik": 20, "Fizik": 10, "Kimya": 10, "Biyoloji": 10}),
            "TYT": (120, 165, {"Türkçe": 40, "Tarih": 5, "Coğrafya": 5, "Felsefe": 5, "Din Kültürü": 5, "Matematik": 40, "Fizik": 7, "Kimya": 7, "Biyoloji": 6}),
            "AYT": (160, 180, {"Türk Dili ve Edebiyatı": 24, "Tarih": 21, "Coğrafya": 17, "Felsefe": 12, "Din Kültürü ve Ahlak Bilgisi": 6, "AYT Matematik": 30, "AYT Geometri": 10, "AYT Fizik": 14, "AYT Kimya": 13, "AYT Biyoloji": 13}),
        }
        for kad, (bek_adet, bek_sure, bek_dersler) in beklenen_dagilim.items():
            uygun = [s for s in tum_meb if s["kademe"] == kad and "Havuz Denemesi" in s["baslik"]]
            self.assertTrue(uygun, f"{kad} için tam kapsamlı MEB havuz denemesi bulunamadı!")
            secili = uygun[0]
            self.assertEqual(int(secili["soru_sayisi"]), bek_adet)
            self.assertEqual(int(secili["sure_dk"]), bek_sure)
            _, detay_sorular = meb_sinav_havuzu.meb_havuz_sinav_detay_getir(secili["sinav_id"])
            self.assertEqual(len(detay_sorular), bek_adet)
            gercek_dersler = {}
            for dq in detay_sorular:
                gercek_dersler[dq["ders_adi"]] = gercek_dersler.get(dq["ders_adi"], 0) + 1
            self.assertEqual(gercek_dersler, bek_dersler, f"{kad} ders dağılımı resmi yapıyla uyuşmuyor!")

        # 5) Kademe izolasyonu: her öğrenci yalnızca kendi kademesinin sınavlarını görmeli
        with app.test_client() as client:
            r_unauth = client.get("/api/meb-sinav-havuzu/liste", follow_redirects=False)
            self.assertIn(r_unauth.status_code, (302, 401))

            # 5a) LGS öğrencisi (id=1): yalnızca LGS görür, YKS/SDS erişimi 403 döner
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = 1
            self.assertEqual(client.get("/ogrenci-deneme-coz/LGS/1").status_code, 200)
            for yasak in ("SDS", "TYT", "AYT"):
                self.assertEqual(client.get(f"/ogrenci-deneme-coz/{yasak}/1").status_code, 403)
            r_lgs_api = client.get("/api/meb-sinav-havuzu/liste")
            j_lgs = r_lgs_api.get_json()
            self.assertTrue(j_lgs["ok"])
            self.assertTrue(j_lgs["sinavlar"])
            self.assertTrue(all(s["kademe"] == "LGS" for s in j_lgs["sinavlar"]))
            r_lgs_panel = client.get("/ogrenci-panel")
            h_lgs = r_lgs_panel.get_data(as_text=True)
            r_lgs_panel.close()
            self.assertIn("meb-buton-grup", h_lgs)
            self.assertNotIn("YKS 1. Oturum (TYT)", h_lgs)
            self.assertNotIn("9–12. Sınıf (Ara Sınıf / SDS)", h_lgs)

            # 5b) Ara Sınıf öğrencisi (id=2): SDS/TYT/AYT görür, LGS erişimi 403 döner
            with client.session_transaction() as sess:
                sess.clear()
                sess["aktif_ogrenci_giris_id"] = 2
            for izinli in ("SDS", "TYT", "AYT"):
                r_ara = client.get(f"/ogrenci-deneme-coz/{izinli}/1")
                self.assertEqual(r_ara.status_code, 200)
                r_ara.close()
            self.assertEqual(client.get("/ogrenci-deneme-coz/LGS/1").status_code, 403)
            r_ara_api = client.get("/api/meb-sinav-havuzu/liste")
            j_ara = r_ara_api.get_json()
            self.assertTrue(j_ara["ok"])
            self.assertTrue(all(s["kademe"] != "LGS" for s in j_ara["sinavlar"]))
            r_ara_panel = client.get("/ogrenci-panel")
            h_ara = r_ara_panel.get_data(as_text=True)
            r_ara_panel.close()
            self.assertIn("panel-sec-meb-deneme", h_ara)
            meb_kademe_blok = re.search(r'<select id="panel-sec-meb-kademe"[^>]*>(.*?)</select>', h_ara, re.S)
            self.assertIsNotNone(meb_kademe_blok)
            self.assertNotIn('value="LGS"', meb_kademe_blok.group(1))
            self.assertIn('value="SDS"', meb_kademe_blok.group(1))
            self.assertNotIn("ORTAOKUL_5", h_ara)

            # 5c) YKS öğrencisi (id=3): TYT/AYT görür, LGS erişimi 403 döner
            with client.session_transaction() as sess:
                sess.clear()
                sess["aktif_ogrenci_giris_id"] = 3
            for izinli in ("TYT", "AYT"):
                r_yks = client.get(f"/ogrenci-deneme-coz/{izinli}/1")
                self.assertEqual(r_yks.status_code, 200)
                r_yks.close()
            self.assertEqual(client.get("/ogrenci-deneme-coz/LGS/1").status_code, 403)
            r_yks_api = client.get("/api/meb-sinav-havuzu/liste")
            j_yks = r_yks_api.get_json()
            self.assertTrue(j_yks["ok"])
            self.assertTrue(all(s["kademe"] in ("TYT", "AYT") for s in j_yks["sinavlar"]))
            ilk_meb_id = j_yks["sinavlar"][0]["sinav_id"]
            r_meb_get = client.get(f"/ogrenci-meb-deneme-coz/{ilk_meb_id}")
            self.assertEqual(r_meb_get.status_code, 200)
            meb_html = r_meb_get.get_data(as_text=True)
            r_meb_get.close()
            self.assertIn("deneme_kalan_sure", meb_html)
            self.assertIn("Süreli Deneme Sınavı", meb_html)
            self.assertIn("ders-atlama-cubugu", meb_html)

            # Süreli deneme POST edildiğinde harcanan süre sonuç ekranında gösterilmeli (rollback korumalı)
            import ogrenci_soru_takip
            with patch.object(fonk, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_soru_takip, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=88801), \
                 patch.object(ogrenci_portali, "ogrenci_sorularini_kaydet", return_value=0), \
                 patch.object(ogrenci_portali, "yanlis_havuzuna_ekle", return_value=0):
                r_meb_post = client.post(
                    f"/ogrenci-meb-deneme-coz/{ilk_meb_id}",
                    data={"cevap_1": "A", "harcanan_sure_sn": "3125", "sure_bitti": "0"},
                )
                self.assertEqual(r_meb_post.status_code, 200)
                meb_post_html = r_meb_post.get_data(as_text=True)
                r_meb_post.close()
                self.assertIn("52 dk 5 sn", meb_post_html)

            # MEB havuzundan çekme API'si (web_tara=False ile hızlı test)
            r_cek = client.post("/api/meb-sinav-havuzu/cek", json={"web_tara": False})
            self.assertEqual(r_cek.status_code, 200)
            j_cek = r_cek.get_json()
            self.assertTrue(j_cek["ok"])
            self.assertTrue(all(s["kademe"] in ("TYT", "AYT") for s in j_cek["sinavlar"]))

    def test_soru_takip_arsiv_ve_eksik_giderme_tekrarsizlik_dongusu(self):
        """
        OGRENCI_SORU_TAKIP:
        1) Eksik giderme, özgün deneme, MEB denemesi ve hızlı konu testi aynı öğrenciye aynı soruyu tekrarlamamalı.
        2) Eksik gidermede doğru çözülenler Çözülmüşler Arşivine kalkmalı; yanlış çözülen varsa
           bir sonraki eksik giderme açılışında yalnızca yanlış çözülen sorular çıkmalı.
        3) Tümü doğru çözülüp arşivlendikten sonra tekrar açıldığında MEB havuzundan yeni sorular çekilmeli.
        """
        import ogrenci_soru_takip
        import yanlis_tekrar_pdf

        real_conn = get_db_connection()
        if not real_conn:
            self.skipTest("Oracle DB bağlantısı yok")

        class _SharedSessionRollbackProxy:
            def __init__(self, conn):
                self._c = conn

            def cursor(self):
                return self._c.cursor()

            def commit(self):
                return None

            def rollback(self):
                return None

            def close(self):
                return None

        shared_proxy = _SharedSessionRollbackProxy(real_conn)
        test_ogr_id = 1
        konu_url = "/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=1&mod=eksik"

        try:
            with patch.object(ogrenci_soru_takip, "get_db_connection", return_value=shared_proxy), \
                 patch.object(soru_motoru, "get_db_connection", return_value=shared_proxy), \
                 patch.object(yanlis_tekrar_pdf, "get_db_connection", return_value=shared_proxy), \
                 patch.object(ogrenci_portali, "ogrenci_cozum_kaydet", return_value=99101), \
                 patch.object(ogrenci_portali, "_konu_testi_sonucunu_rehber_konusuna_yansit", return_value=None):

                # 0) Tablo mevcut olmalı ve temiz oturumla başlayalım
                self.assertTrue(ogrenci_soru_takip.ogrenci_soru_takip_semasi_hazirla())
                soru_motoru._OTURUM_GORULEN_HASHLER.pop(test_ogr_id, None)
                onceki_arsiv = ogrenci_soru_takip.ogrenci_cozulmus_arsivi_getir(test_ogr_id)
                baz_arsiv = int(onceki_arsiv.get("toplam_arsivlenen") or 0)
                baz_bekleyen = int(onceki_arsiv.get("toplam_bekleyen_yanlis") or 0)

                with app.test_client() as client:
                    with client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = test_ogr_id

                    # 1) İlk Eksik Giderme GET -> 20 soru
                    r1 = client.get(konu_url)
                    self.assertEqual(r1.status_code, 200)
                    h1 = r1.get_data(as_text=True)
                    r1.close()
                    m_pk1 = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h1)
                    self.assertIsNotNone(m_pk1)
                    pk1 = m_pk1.group(1)
                    sorular_1 = list(ogrenci_portali._KONU_TEST_ONBELLEK[pk1]["sorular"])
                    self.assertEqual(len(sorular_1), 20)
                    ilk_20_hash = {s["soru_hash"] for s in sorular_1}

                    # 2) İlk 17 soru DOĞRU, son 3 soru YANLIŞ çözülsün
                    post_1 = {
                        "paket_anahtar": pk1,
                        "sinav_turu": "LGS",
                        "ders": "Matematik",
                        "konu": "Üslü İfadeler",
                        "test_no": "1",
                        "mod": "eksik",
                    }
                    beklenen_yanlis_hashler = set()
                    for idx, s in enumerate(sorular_1, 1):
                        d_harf = (s.get("dogru") or "A").upper()
                        if idx <= 17:
                            post_1[f"cevap_{idx}"] = d_harf
                        else:
                            yanlis_h = next(h for h in ("A", "B", "C", "D") if h != d_harf)
                            post_1[f"cevap_{idx}"] = yanlis_h
                            beklenen_yanlis_hashler.add(s["soru_hash"])

                    rp1 = client.post("/ogrenci-konu-coz", data=post_1)
                    self.assertEqual(rp1.status_code, 200)
                    hp1 = rp1.get_data(as_text=True)
                    rp1.close()
                    self.assertIn("Çözüldü ✓ (Arşiv)", hp1)
                    self.assertIn("17 doğru soru arşivlendi", hp1)
                    self.assertIn("soru havuzuna eklendi", hp1)

                    arsiv_1 = ogrenci_soru_takip.ogrenci_cozulmus_arsivi_getir(test_ogr_id)
                    self.assertGreaterEqual(arsiv_1["toplam_arsivlenen"], baz_arsiv + 17)
                    self.assertEqual(arsiv_1["toplam_bekleyen_yanlis"], baz_bekleyen + 3)

                    # Yapılan 3 hatanın OGRENCI_YANLIS_HAVUZU soru havuzuna da kaydedildiğini doğrula
                    cur_h = real_conn.cursor()
                    cur_h.execute(
                        'SELECT soru_hash FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_yanlis_havuzu WHERE ogrenci_id = :1',
                        (test_ogr_id,),
                    )
                    havuz_hashler = {str(r[0]).strip() for r in cur_h.fetchall() if r and r[0]}
                    cur_h.close()
                    self.assertTrue(
                        beklenen_yanlis_hashler.issubset(havuz_hashler),
                        "Çözerken yapılan hatalar soru havuzuna eklenmedi!",
                    )

                    # 3) Öğrenci aynı konuyu tekrar açtığında yanlış çözdüğü 3 soru + MEB/havuzdan yeni sorularla en az 20 soruluk test gelmeli (1/3 soruluk test olmamalı)
                    r2 = client.get(konu_url)
                    self.assertEqual(r2.status_code, 200)
                    h2 = r2.get_data(as_text=True)
                    r2.close()
                    self.assertIn("Yanlış Tekrar Modu", h2)
                    m_pk2 = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h2)
                    self.assertIsNotNone(m_pk2)
                    pk2 = m_pk2.group(1)
                    sorular_2 = list(ogrenci_portali._KONU_TEST_ONBELLEK[pk2]["sorular"])
                    self.assertGreaterEqual(len(sorular_2), 20)
                    self.assertTrue(beklenen_yanlis_hashler.issubset({s["soru_hash"] for s in sorular_2}))

                    # 4) Panelde bekleyen yanlış varken ve henüz 10/10 test tamamlanmamışken
                    # konu Eksik Olduğun Konular içinde kalmalı, Çözülenler Arşivine geçmemeli;
                    # ayrıca alt kısımda çözülmüş sorular arşivi bloku yer almamalı
                    r_pan = client.get("/ogrenci-panel")
                    h_pan = r_pan.get_data(as_text=True)
                    r_pan.close()
                    self.assertNotIn("cozulmus_sorular_arsivi", h_pan)
                    self.assertIn("ders_cozum_ozet_tablosu", h_pan)
                    eksik_blok_1 = re.search(r'id="panel_eksik_konular_icerik"(.*?)id="panel_ders_programi_karti"', h_pan, re.S)
                    self.assertIsNotNone(eksik_blok_1)
                    self.assertIn("Üslü İfadeler", eksik_blok_1.group(1))
                    self.assertIn("Yanlış/Boşları Çöz", eksik_blok_1.group(1))

                    # 4b) Bir sonraki aynı konudaki eksik giderme testi (Test 2) açıldığında,
                    # önceki 3 hata soru havuzundan çekilip yeni sorularla birlikte (20 soru) tekrar karşıya çıkmalı!
                    r_bos_get = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=2&mod=eksik")
                    h_bos_get = r_bos_get.get_data(as_text=True)
                    r_bos_get.close()
                    self.assertIn("eksik_zorunlu_cozum_uyari", h_bos_get)
                    self.assertIn("eksik_yanlis_destekli_bilgi", h_bos_get)
                    m_pk_t2 = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h_bos_get)
                    self.assertIsNotNone(m_pk_t2)
                    sorular_t2 = list(ogrenci_portali._KONU_TEST_ONBELLEK[m_pk_t2.group(1)]["sorular"])
                    self.assertEqual(len(sorular_t2), 20)
                    self.assertTrue(
                        beklenen_yanlis_hashler.issubset({s["soru_hash"] for s in sorular_t2}),
                        "Önceki testteki hatalar aynı konudaki bir sonraki eksik giderme testinde karşısına çıkmadı!",
                    )

                    # 5) 3 yanlış sorunun tamamını şimdi DOĞRU çözelim -> tüm 20 soru arşivlenmeli
                    post_2 = {
                        "paket_anahtar": pk2,
                        "sinav_turu": "LGS",
                        "ders": "Matematik",
                        "konu": "Üslü İfadeler",
                        "test_no": "1",
                        "mod": "eksik",
                    }
                    for idx, s in enumerate(sorular_2, 1):
                        post_2[f"cevap_{idx}"] = (s.get("dogru") or "A").upper()
                    rp2 = client.post("/ogrenci-konu-coz", data=post_2)
                    self.assertEqual(rp2.status_code, 200)
                    rp2.close()

                    arsiv_2 = ogrenci_soru_takip.ogrenci_cozulmus_arsivi_getir(test_ogr_id)
                    self.assertGreaterEqual(arsiv_2["toplam_arsivlenen"], baz_arsiv + 20)
                    self.assertEqual(arsiv_2["toplam_bekleyen_yanlis"], baz_bekleyen)

                    # 5b) Yalnızca 1/10 test çözülmüşken (10/10 bitmeden) konu HÂLÂ Eksik Olduğun Konular'da kalmalı!
                    r_pan_tek = client.get("/ogrenci-panel")
                    h_pan_tek = r_pan_tek.get_data(as_text=True)
                    r_pan_tek.close()
                    eksik_blok_tek = re.search(r'id="panel_eksik_konular_icerik"(.*?)id="panel_ders_programi_karti"', h_pan_tek, re.S)
                    tam_blok_tek = re.search(r'id="tamamlanan_eksik_konular_arsivi"(.*?)</section>', h_pan_tek, re.S)
                    self.assertIn("Üslü İfadeler", eksik_blok_tek.group(1))
                    if tam_blok_tek:
                        self.assertNotIn("Üslü İfadeler", tam_blok_tek.group(1))

                    # 5c) Tüm 10/10 test (bos=0, basari>=75%) tamamlandığında konu Eksik Olduğun Konular'dan
                    # kalkıp Çözülen & Tamamlanan Eksik Konular Arşivi'ne geçmeli
                    sahte_cozumler = [
                        {
                            "cozum_turu": "KONU",
                            "ders_adi": "Matematik",
                            "konu_adi": "Üslü İfadeler",
                            "test_no": t_no,
                            "basari_yuzde": 90.0,
                            "bos": 0,
                            "sinav_turu": "LGS",
                            "baslik": f"Matematik — Üslü İfadeler (Test {t_no})",
                            "dogru": 18,
                            "yanlis": 2,
                            "net": 17.33,
                            "puan": None,
                            "dilim": None,
                            "tarih": "26.12.2026 19:20",
                        }
                        for t_no in range(1, 11)
                    ]
                    with patch.object(ogrenci_portali, "ogrenci_cozumlerini_getir", return_value=sahte_cozumler), \
                         patch.object(ogrenci_portali, "ogrenci_konu_cozum_durum_zamanlari", return_value={
                             "son_arsiv_tarihleri": {},
                             "son_konu_test_tarihleri": {("matematik", "uslu ifadeler"): __import__("datetime").datetime(2099, 1, 1)},
                             "son_konu_hata_tarihleri": {},
                             "son_ders_hata_tarihleri": {},
                             "son_deneme_tarihi": None,
                         }):
                        r_pan_sonra = client.get("/ogrenci-panel")
                        h_pan_sonra = r_pan_sonra.get_data(as_text=True)
                        r_pan_sonra.close()
                        eksik_blok_2 = re.search(r'id="panel_eksik_konular_icerik"(.*?)id="panel_ders_programi_karti"', h_pan_sonra, re.S)
                        tam_blok_2 = re.search(r'id="tamamlanan_eksik_konular_arsivi"(.*?)</section>', h_pan_sonra, re.S)
                        self.assertIsNotNone(eksik_blok_2)
                        self.assertIsNotNone(tam_blok_2)
                        self.assertNotIn("Üslü İfadeler", eksik_blok_2.group(1))
                        self.assertIn("Üslü İfadeler", tam_blok_2.group(1))
                        self.assertIn("<table", tam_blok_2.group(1))

                        # 5d) Sallama (%25 başarı) veya boş (bos=5) test kaydı asla tamamlandı sayılmamalı!
                        sahte_sallama = list(sahte_cozumler[:-1]) + [
                            {
                                "cozum_turu": "KONU",
                                "ders_adi": "Matematik",
                                "konu_adi": "Üslü İfadeler",
                                "test_no": 10,
                                "basari_yuzde": 25.0,
                                "bos": 0,
                                "sinav_turu": "LGS",
                                "baslik": "Matematik — Üslü İfadeler (Test 10)",
                                "dogru": 5,
                                "yanlis": 15,
                                "net": 0.0,
                                "puan": None,
                                "dilim": None,
                                "tarih": "26.12.2026 19:20",
                            }
                        ]
                        with patch.object(ogrenci_portali, "ogrenci_cozumlerini_getir", return_value=sahte_sallama):
                            r_pan_sal = client.get("/ogrenci-panel")
                            h_pan_sal = r_pan_sal.get_data(as_text=True)
                            r_pan_sal.close()
                            eksik_blok_sal = re.search(r'id="panel_eksik_konular_icerik"(.*?)id="panel_ders_programi_karti"', h_pan_sal, re.S)
                            tam_blok_sal = re.search(r'id="tamamlanan_eksik_konular_arsivi"(.*?)</section>', h_pan_sal, re.S)
                            self.assertIn("Üslü İfadeler", eksik_blok_sal.group(1))
                            if tam_blok_sal:
                                self.assertNotIn("Üslü İfadeler", tam_blok_sal.group(1))

                    # 6) Gelecekteki denemede aynı konudan hata yapılıp Eksik Giderme tekrar açıldığında
                    # önceki 20 soru arşivde olduğu için MEB/güncel havuzdan YENİ sorular çekilmeli
                    r3 = client.get(konu_url)
                    self.assertEqual(r3.status_code, 200)
                    h3 = r3.get_data(as_text=True)
                    r3.close()
                    self.assertIn("Yeni MEB Soruları Çekildi", h3)
                    m_pk3 = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h3)
                    self.assertIsNotNone(m_pk3)
                    sorular_3 = list(ogrenci_portali._KONU_TEST_ONBELLEK[m_pk3.group(1)]["sorular"])
                    self.assertGreaterEqual(len(sorular_3), 10)
                    yeni_hashler = {s["soru_hash"] for s in sorular_3}
                    self.assertFalse(ilk_20_hash & yeni_hashler, "Arşivlenmiş sorular tekrar karşıya çıktı!")

                    # 7) Özgün deneme ve MEB denemesi de öğrencinin çözdüğü/arşivlediği soruları değiştirmeli
                    sahte_meb = [dict(sorular_1[0], ders_adi="Matematik", soru_no=1, oturum="LGS")]
                    uyarlanan = ogrenci_soru_takip.deneme_sorularini_tekrarsiz_uyarla(
                        test_ogr_id, "MEB_DENEME", "LGS", sahte_meb
                    )
                    self.assertEqual(len(uyarlanan), 1)
                    self.assertNotEqual(uyarlanan[0]["soru_hash"], sorular_1[0]["soru_hash"])
        finally:
            soru_motoru._OTURUM_GORULEN_HASHLER.pop(test_ogr_id, None)
            real_conn.rollback()
            real_conn.close()

    def test_rehber_ogretmen_veli_interaktif_ozet_ve_arsiv_tablosu(self):
        """Rehber, Öğretmen ve Veli panelleri tüm dersleri renkli barla ve kompakt özet + çözülen konu tablosuyla göstermeli."""
        from flask import render_template as _rt
        import ogrenci_profili as _op

        sahte_cozumler = [
            {"cozum_id": 1, "cozum_turu": "KONU", "baslik": "Matematik — Üslü İfadeler (Test 1)", "sinav_turu": "LGS", "ders_adi": "Matematik", "konu_adi": "Üslü İfadeler", "test_no": 1, "toplam_soru": 20, "dogru": 18, "yanlis": 2, "bos": 0, "net": 17.33, "basari_yuzde": 90.0, "puan": None, "dilim": None, "tarih": "26.12.2026"},
            {"cozum_id": 2, "cozum_turu": "KONU", "baslik": "Fen Bilimleri — Mevsimler (Test 1)", "sinav_turu": "LGS", "ders_adi": "Fen Bilimleri", "konu_adi": "Mevsimler ve İklim", "test_no": 1, "toplam_soru": 20, "dogru": 16, "yanlis": 4, "bos": 0, "net": 14.67, "basari_yuzde": 80.0, "puan": None, "dilim": None, "tarih": "26.12.2026"},
            {"cozum_id": 3, "cozum_turu": "DENEME", "baslik": "LGS Deneme 1", "sinav_turu": "LGS", "ders_adi": None, "konu_adi": None, "test_no": 1, "toplam_soru": 90, "dogru": 78, "yanlis": 9, "bos": 3, "net": 75.0, "basari_yuzde": 86.7, "puan": 442.0, "dilim": 3.5, "tarih": "26.12.2026"},
        ]
        sahte_tamamlanan = [
            {
                "konu": {"ders_adi": "Matematik", "konu_adi": "Üslü İfadeler"},
                "sinav_turu": "LGS",
                "cozulen_ilk10_sayisi": 10,
                "son_basari": 90.0,
            }
        ]
        analiz = _op.ogrenci_profil_analizi_olustur(
            ogrenci_id=None,
            denemeler_override=[
                {"sinav_turu": "LGS", "deneme_adi": "LGS Deneme 1", "ana_net": 75.0, "puan": 442.0, "yuzdelik_dilim": 3.5, "toplam_dogru": 78, "toplam_yanlis": 9, "toplam_bos": 3, "zayif_dersler": "Fen Bilimleri", "tarih": "26.12.2026", "sira": 1},
            ],
            ogrenci_turu_override="LGS",
            ogrenci_cozumleri_override=sahte_cozumler,
            tamamlanan_eksik_konular_override=sahte_tamamlanan,
        )
        bar_renkler = {b["renk"] for b in analiz["interaktif_grafik"]["ders_barlari"]}
        self.assertEqual(len(bar_renkler), 3, "Tüm ders/oturum barları farklı renkte olmalı")

        with app.test_request_context("/ogrenci-profili?ogrenci_id=1"):
            rehber_html = _rt("ogrenci_profili.html", ogrenci_id=1, analiz=analiz)
        self.assertIn("profil_ozgun_deneme_grafigi", rehber_html)
        self.assertIn("Özgün Denemeler Net Gelişim Eğrisi", rehber_html)
        self.assertIn('id="profil_ders_cozum_ozet_tablosu"', rehber_html)
        self.assertIn('id="profil_tamamlanan_eksik_konular_arsivi"', rehber_html)
        self.assertIn("Üslü İfadeler", rehber_html)
        self.assertIn("Çözüldü ✓", rehber_html)
        self.assertNotIn("cozulmus_sorular_arsivi", rehber_html)

        analiz["aktif_eksik_plani"] = [
            {
                "konu": {"ders_adi": "Matematik", "konu_adi": "Çarpanlar ve Katlar"},
                "sinav_turu": "LGS",
                "cozulen_ilk10_sayisi": 4,
                "ilerleme_yuzde": 40,
                "son_basari": 70.0,
                "ortalama_basari": 65.0,
                "arsiv_soru_sayisi": 56,
                "bekleyen_yanlis_sayisi": 24,
                "bekleyen_bos_sayisi": 0,
            },
            {
                "konu": {"ders_adi": "Fen Bilimleri", "konu_adi": "DNA ve Genetik Kod"},
                "sinav_turu": "LGS",
                "cozulen_ilk10_sayisi": 2,
                "ilerleme_yuzde": 20,
                "son_basari": 55.0,
                "ortalama_basari": 52.0,
                "arsiv_soru_sayisi": 22,
                "bekleyen_yanlis_sayisi": 18,
                "bekleyen_bos_sayisi": 0,
            },
        ]

        import ogretmen_sistemi as _os
        brans_filtre = _os.ogretmen_brans_analiz_filtrele("Matematik", analiz)
        self.assertEqual(len(brans_filtre["interaktif_cozumler"]), 1)
        self.assertEqual(brans_filtre["interaktif_cozumler"][0]["ders_adi"], "Matematik")
        self.assertEqual(len(brans_filtre["aktif_eksik_plani"]), 1)
        self.assertEqual(brans_filtre["aktif_eksik_plani"][0]["konu"]["konu_adi"], "Çarpanlar ve Katlar")
        self.assertIsNotNone(brans_filtre["konu_tekrari_yorumu"])

        fen_filtre = _os.ogretmen_brans_analiz_filtrele("Fen Bilimleri", analiz)
        self.assertEqual(len(fen_filtre["aktif_eksik_plani"]), 1)
        self.assertEqual(fen_filtre["aktif_eksik_plani"][0]["konu"]["konu_adi"], "DNA ve Genetik Kod")

        with app.test_request_context("/ogretmen-panel?ogrenci_id=1"):
            ogrt_html = _rt(
                "ogretmen_panel.html",
                ogretmen={"ogretmen_id": 1, "ad_soyad": "Zeynep Arslan", "brans": "Matematik", "sorumlu_turu_etiket": "Tümü"},
                ogrenciler=[{"ogrenci_id": 1, "ad": "Ali", "soyad": "Yılmaz", "ogrenci_turu": "LGS"}],
                secili_ogrenci={"ogrenci_id": 1, "ad": "Ali", "soyad": "Yılmaz", "ogrenci_turu": "LGS"},
                ogrenci_id=1,
                analiz=analiz,
                brans_grafikler=[],
                brans_trendler=[],
                brans_kronik_konular=[],
                brans_interaktif_grafik=brans_filtre["interaktif_grafik"],
                brans_interaktif_cozumler=brans_filtre["interaktif_cozumler"],
                brans_aktif_eksik_plani=brans_filtre["aktif_eksik_plani"],
                brans_cozulen_testler=brans_filtre["cozulen_eksik_testler"],
                brans_tamamlanan_konular=brans_filtre["tamamlanan_eksik_konular"],
                brans_konu_tekrari_yorumu=brans_filtre["konu_tekrari_yorumu"],
                odevler=[],
                mesajlar=[],
                branslar=["Matematik"],
            )
        self.assertIn('id="ogretmen_eksik_konu_tekrari_alani"', ogrt_html)
        self.assertIn('id="ogretmen_konu_tekrari_yorumu_kutusu"', ogrt_html)
        eksik_bolum = ogrt_html.split('id="ogretmen_eksik_konu_tekrari_alani"')[1].split('id="ogretmen_interaktif_cozum_karti"')[0]
        self.assertIn("Çarpanlar ve Katlar", eksik_bolum)
        self.assertIn("4/10 Test (%40)", eksik_bolum)
        self.assertIn("Üslü İfadeler", eksik_bolum)
        self.assertNotIn("DNA ve Genetik Kod", eksik_bolum)
        self.assertNotIn("Mevsimler", eksik_bolum)

        self.assertIn('id="ogretmen_interaktif_cozum_karti"', ogrt_html)
        self.assertIn('id="ogretmen_interaktif_cozum_kapak"', ogrt_html)
        self.assertIn('class="hidden-block" id="ogretmen_interaktif_cozum_alani"', ogrt_html)
        self.assertIn('id="ogretmen_ders_cozum_ozet_tablosu"', ogrt_html)
        self.assertIn('id="ogretmen_tamamlanan_eksik_konular"', ogrt_html)
        ig_bolum = ogrt_html.split('id="ogretmen_interaktif_cozum_alani"')[1].split("</section>")[0]
        self.assertIn("Matematik Branşı İnteraktif Başarı Grafiği (%)", ig_bolum)
        self.assertIn("Üslü İfadeler", ig_bolum)
        self.assertIn("Çözüldü ✓", ig_bolum)
        self.assertNotIn("Fen Bilimleri", ig_bolum)
        self.assertNotIn("LGS Deneme", ig_bolum)
        self.assertNotIn("cozulmus_sorular_arsivi", ogrt_html)

        with app.test_request_context("/veli-panel"):
            veli_html = _rt(
                "veli_panel.html",
                veli={"veli_id": 1, "ad_soyad": "Ahmet Yılmaz", "yakinlik": "Baba", "ogrenci_id": 1, "ogrenci_ad_soyad": "Ali Yılmaz"},
                ogrenci_id=1,
                analiz=analiz,
                odev_ozeti={"odevler": [], "toplam_sayisi": 0, "tamamlanan_sayisi": 0, "bekleyen_sayisi": 0, "tamamlanma_orani": 0},
            )
        self.assertIn('id="veli_gelisim_grafigi"', veli_html)
        self.assertIn('id="veli_ozgun_deneme_grafigi"', veli_html)
        self.assertGreater(veli_html.find('id="veli_ozgun_deneme_grafigi"'), veli_html.find('id="veli_gelisim_grafigi"'))
        self.assertIn('id="veli_interaktif_cozum_karti"', veli_html)
        self.assertIn('id="veli_interaktif_cozum_kapak"', veli_html)
        self.assertIn("veliInteraktifKartAcKapat(true)", veli_html)
        self.assertIn('id="veli_interaktif_cozum_alani"', veli_html)
        self.assertIn('id="veli_ders_cozum_ozet_tablosu"', veli_html)
        self.assertIn('id="veli_tamamlanan_eksik_konular"', veli_html)
        self.assertIn("Fen Bilimleri", veli_html)
        self.assertIn("Çözüldü ✓", veli_html)
        self.assertNotIn("cozulmus_sorular_arsivi", veli_html)

    def test_tum_cozulen_testler_istisnasiz_atlamadan_isaretlenir(self):
        """
        Hızlı konu testleri, eksik tamamlama testleri, özgün denemeler, MEB denemeleri ve
        rehber sistem denemelerinde çözülen her test başarı/boş durumuna bakılmaksızın
        atlama olmadan Çözüldü ✓ olarak işaretlenmeli.
        """
        sahte_cozumler = [
            # Konu testleri: 100%, 20%, 66.7% (boşlu), 50%, 100%, ve Test 14 (%40)
            {"cozum_turu": "KONU", "sinav_turu": "LGS", "ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "test_no": 1, "toplam_soru": 20, "dogru": 20, "yanlis": 0, "bos": 0, "basari_yuzde": 100.0, "baslik": "Türkçe — Sözcükte Anlam (Test 1)"},
            {"cozum_turu": "KONU", "sinav_turu": "LGS", "ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "test_no": 2, "toplam_soru": 20, "dogru": 4, "yanlis": 16, "bos": 0, "basari_yuzde": 20.0, "baslik": "Türkçe — Sözcükte Anlam (Test 2)"},
            {"cozum_turu": "KONU", "sinav_turu": "LGS", "ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "test_no": 3, "toplam_soru": 6, "dogru": 4, "yanlis": 1, "bos": 1, "basari_yuzde": 66.7, "baslik": "Türkçe — Sözcükte Anlam (Test 3)"},
            {"cozum_turu": "KONU", "sinav_turu": "LGS", "ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "test_no": None, "toplam_soru": 2, "dogru": 1, "yanlis": 1, "bos": 0, "basari_yuzde": 50.0, "baslik": "Türkçe — Sözcükte Anlam (Test 4)"},
            {"cozum_turu": "KONU", "sinav_turu": "LGS", "ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "test_no": 5, "toplam_soru": 1, "dogru": 1, "yanlis": 0, "bos": 0, "basari_yuzde": 100.0, "baslik": "Türkçe — Sözcükte Anlam (Test 5)"},
            {"cozum_turu": "KONU", "sinav_turu": "LGS", "ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "test_no": 14, "toplam_soru": 20, "dogru": 8, "yanlis": 10, "bos": 2, "basari_yuzde": 40.0, "baslik": "Türkçe — Sözcükte Anlam (Test 14)"},
            # Deneme testleri
            {"cozum_turu": "DENEME", "sinav_turu": "LGS", "baslik": "LGS Özgün Deneme #2", "test_no": 2, "toplam_soru": 90, "dogru": 54, "yanlis": 18, "bos": 18, "net": 48.0, "basari_yuzde": 60.0, "puan": 365.0, "tarih": "28.12.2026 10:00"},
            {"cozum_turu": "DENEME", "sinav_turu": "LGS", "baslik": "LGS MEB Güncel Deneme", "test_no": 77, "toplam_soru": 90, "dogru": 40, "yanlis": 20, "bos": 30, "net": 33.33, "basari_yuzde": 44.4, "puan": 310.0, "tarih": "28.12.2026 10:05"},
            {"cozum_turu": "DENEME", "sinav_turu": "LGS", "baslik": "Rehber Karma Deneme 1", "test_no": 12, "toplam_soru": 90, "dogru": 70, "yanlis": 10, "bos": 10, "net": 66.67, "basari_yuzde": 77.8, "puan": 420.0, "tarih": "28.12.2026 10:10"},
        ]

        ilerleme_harita = ogrenci_profili._konu_test_ilerleme_bilgisi(sahte_cozumler)
        bilgi = ogrenci_profili._konu_ilerleme_bul(ilerleme_harita, "TÜRKÇE", "Sözcükte Anlam")
        self.assertEqual(sorted(bilgi["cozulen_set"]), [1, 2, 3, 4, 5, 14])
        self.assertEqual(sorted(bilgi["tamamlanan_set"]), [1, 5])

        kronik, _, _ = ogrenci_profili.eksik_ve_tamamlanan_konulari_planla(
            ogrenci_id=None,
            ogrenci_turu="LGS",
            analiz=None,
            cozum_gecmisi=sahte_cozumler,
            kaynak_konular_override=[
                {"ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "oturum": "LGS", "tekrar_sayisi": 1, "toplam_yanlis": 2, "toplam_bos": 0}
            ],
        )
        self.assertEqual(len(kronik), 1)
        self.assertEqual(kronik[0]["cozulen_testler"], [1, 2, 3, 4, 5, 14])
        self.assertEqual(kronik[0]["cozulen_ilk10_sayisi"], 5)
        self.assertEqual(kronik[0]["siradaki_test_no"], 6)

        hazir = [
            {"sinav_turu": "LGS", "deneme_no": 1, "baslik": "LGS Özgün Deneme Sınavı #1", "soru_sayisi": 90, "sure_bilgi": "155 Dk"},
            {"sinav_turu": "LGS", "deneme_no": 2, "baslik": "LGS Özgün Deneme Sınavı #2", "soru_sayisi": 90, "sure_bilgi": "155 Dk"},
        ]
        meb = [
            {"sinav_id": 77, "sinav_turu": "LGS", "kademe": "LGS", "sinif_etiketi": "8. Sınıf (LGS)", "baslik": "LGS MEB Güncel Deneme", "soru_sayisi": 90, "sure_dk": 155},
            {"sinav_id": 78, "sinav_turu": "LGS", "kademe": "LGS", "sinif_etiketi": "8. Sınıf (LGS)", "baslik": "LGS MEB Diğer Deneme", "soru_sayisi": 90, "sure_dk": 155},
        ]
        sistem = [
            {"deneme_id": 12, "sinav_turu": "LGS", "deneme_adi": "Rehber Karma Deneme 1", "toplam_soru": 90},
            {"deneme_id": 13, "sinav_turu": "LGS", "deneme_adi": "Rehber Karma Deneme 2", "toplam_soru": 90},
        ]
        ozet = ogrenci_profili.deneme_cozumlerini_esle_ve_isaretle(
            cozum_gecmisi=sahte_cozumler,
            hazir_denemeler=hazir,
            meb_sinav_havuzu=meb,
            sistem_denemeleri=sistem,
        )
        self.assertEqual(ozet, {"ozgun": 1, "meb": 1, "sistem": 1, "toplam": 3})
        self.assertFalse(hazir[0]["cozuldu"])
        self.assertTrue(hazir[1]["cozuldu"])
        self.assertTrue(meb[0]["cozuldu"])
        self.assertFalse(meb[1]["cozuldu"])
        self.assertTrue(sistem[0]["cozuldu"])
        self.assertFalse(sistem[1]["cozuldu"])

        # HTTP uçlarında (panel, konu çöz, deneme çöz, MEB API) tüm çözülen testler işaretli gelmeli
        sahte_analiz = ogrenci_profili.ogrenci_profil_analizi_olustur(
            ogrenci_id=None,
            denemeler_override=[
                {"sinav_turu": "LGS", "deneme_adi": "Deneme 1", "ana_net": 50.0, "puan": 370.0, "yuzdelik_dilim": 12.0, "toplam_dogru": 55, "toplam_yanlis": 15, "toplam_bos": 20, "zayif_dersler": "Türkçe", "tarih": "28.12.2026", "sira": 1}
            ],
            ogrenci_turu_override="LGS",
            ogrenci_cozumleri_override=sahte_cozumler,
        )
        sahte_analiz["kronik_konular"] = [
            {"ders_adi": "Türkçe", "konu_adi": "Sözcükte Anlam", "oturum": "LGS", "tekrar_sayisi": 1, "toplam_yanlis": 3, "toplam_bos": 0}
        ]

        with patch.object(ogrenci_portali, "ogrenci_ozet_bilgisi_getir", return_value={"ogrenci_id": 1, "ad_soyad": "Test Öğrenci", "ogrenci_turu": "LGS"}), \
             patch.object(ogrenci_portali, "ogrenci_turunu_getir", return_value="LGS"), \
             patch.object(ogrenci_portali, "ogrenci_profil_analizi_olustur", return_value=sahte_analiz), \
             patch.object(ogrenci_portali, "ogrenci_cozumlerini_getir", return_value=sahte_cozumler), \
             patch.object(ogrenci_portali, "hazir_deneme_pdflerini_listele", return_value=list(hazir)), \
             patch.object(ogrenci_portali, "deneme_tanimlarini_getir", return_value=list(sistem)), \
             patch.object(ogrenci_portali, "meb_havuz_sinavlarini_listele", return_value=[dict(x) for x in meb]), \
             patch.object(ogrenci_portali, "ogrenci_kitapciklarini_getir", return_value=[]), \
             patch.object(ogrenci_portali, "ogrenci_cozulmus_deneme_kaynaklari_getir", return_value=[]), \
             patch.object(ogrenci_profili, "ogrenci_cozulmus_arsivi_getir", return_value={"konu_durum_haritasi": {}}), \
             patch.object(ogrenci_profili, "ogrenci_konu_cozum_durum_zamanlari", return_value={}):
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_ogrenci_giris_id"] = 1

                rp = client.get("/ogrenci-panel")
                self.assertEqual(rp.status_code, 200)
                hp = rp.get_data(as_text=True)
                rp.close()
                for t_i in (1, 2, 3, 4, 5, 14):
                    self.assertIn(f">T{t_i} ✓<", hp)
                self.assertIn("Çözülen Testler Arşivi", hp)
                self.assertIn("Çözülen Eksik Giderme Testleri Arşivi", hp)
                self.assertIn("Çözüldü ✓ • Arşivde", hp)
                self.assertIn("✓ Çözüldü • LGS Özgün Deneme Sınavı #2", hp)
                self.assertIn("LGS #2 ✓", hp)
                self.assertIn("✓ Çözüldü • [8. Sınıf (LGS)] LGS MEB Güncel Deneme", hp)
                self.assertIn("✓ Çözüldü • Rehber Karma Deneme 1", hp)

                rk = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=T%C3%BCrk%C3%A7e&konu=S%C3%B6zc%C3%BCkte%20Anlam&test_no=2&mod=eksik")
                self.assertEqual(rk.status_code, 200)
                hk = rk.get_data(as_text=True)
                rk.close()
                for t_i in (1, 2, 3, 4, 5, 14):
                    self.assertIn(f">Test {t_i} ✓<", hk)
                self.assertIn("Çözülen Testler Arşivi", hk)

                rd = client.get("/ogrenci-deneme-coz/LGS/2")
                self.assertEqual(rd.status_code, 200)
                hd = rd.get_data(as_text=True)
                rd.close()
                self.assertIn('id="onceki_deneme_cozum_bilgi"', hd)
                self.assertIn("✓ Çözüldü", hd)

                rm = client.get("/api/meb-sinav-havuzu/liste")
                self.assertEqual(rm.status_code, 200)
                jm = rm.get_json()
                rm.close()
                self.assertTrue(jm["sinavlar"][0]["cozuldu"])
                self.assertFalse(jm["sinavlar"][1]["cozuldu"])

    def test_tarih_bazli_giderme_db_isaretleme_ve_kisir_dongu_engeli(self):
        """
        1) İlk denemelerde oluşan eksikler giderildiğinde DB'de (exam_score_topics + ogrenci_konu_giderilme)
           'giderildi' (IYI / giderildi_mi=1) olarak işaretlenmeli.
        2) Gelecekteki denemelerde aynı konu tekrar hatalı değilse veya başka dersten hata geldiyse
           eski deneme kayıtları kısır döngüye sokulup tekrar eksik çıkarılmamalı.
        3) Eğer giderilme tarihinden SONRAKİ yeni bir denemede aynı konudan tekrar hata yapılırsa
           yalnızca yeni tarihli döngü (eksik_sayisi=1, 0/10 yeni seri) başlatılmalı.
        """
        import datetime as dt
        import ogrenci_soru_takip

        t1 = dt.datetime(2026, 12, 1, 10, 0)
        t2 = dt.datetime(2026, 12, 5, 10, 0)
        t_gid = dt.datetime(2026, 12, 10, 10, 0)
        t3 = dt.datetime(2026, 12, 15, 10, 0)
        t4 = dt.datetime(2026, 12, 22, 10, 0)

        # 1) Tarih bazlı analiz: Deneme 1 ve Deneme 2'de Üslü İfadeler EKSIK, ardından t_gid tarihinde giderildi
        konu_kayitlari_ilk = [
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Matematik", "konu_adi": "Üslü İfadeler", "dogru": 1, "yanlis": 2, "bos": 0, "eksik_durumu": "EKSIK", "deneme_tarihi": t2, "giderildi_mi": 0},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Matematik", "konu_adi": "Üslü İfadeler", "dogru": 0, "yanlis": 3, "bos": 0, "eksik_durumu": "EKSIK", "deneme_tarihi": t1, "giderildi_mi": 0},
        ]
        ders_satirlari_ilk = [
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Matematik", "dogru": 14, "yanlis": 4, "bos": 2, "net": 12.67, "deneme_tarihi": t1},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Matematik", "dogru": 15, "yanlis": 3, "bos": 2, "net": 14.0, "deneme_tarihi": t2},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Fen Bilimleri", "dogru": 16, "yanlis": 4, "bos": 0, "net": 14.67, "deneme_tarihi": t1},
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Fen Bilimleri", "dogru": 20, "yanlis": 0, "bos": 0, "net": 20.0, "deneme_tarihi": t2},
        ]
        kronik_1, duzelen_1 = ogrenci_profili._kronik_konulari_analiz_et(
            konu_kayitlari_ilk,
            ders_satirlari=ders_satirlari_ilk,
            ogrenci_turu="LGS",
            giderilme_tarihleri={("matematik", "uslu ifadeler"): t_gid},
        )
        # Üslü İfadeler t_gid ile giderildiği için kroniklerde olmamalı; Fen son denemede 0Y/0B olduğu için tekrar türetilmemeli
        self.assertFalse(any(x["konu_adi"] == "Üslü İfadeler" for x in kronik_1))
        self.assertTrue(any(x["konu_adi"] == "Üslü İfadeler" for x in duzelen_1))
        self.assertFalse(any(x["ders_adi"] == "Fen Bilimleri" for x in kronik_1))

        # 1b) Tek bir yarım interaktif çözüm notu (giderildi_mi=0, soru_notu='Öğrenci interaktif çözümü: ...')
        # yarım kalmış konuyu asla çözüldü kabul edip kroniklerden düşürmemeli!
        konu_kayitlari_yarim = [
            {"score_id": 2, "oturum": "LGS", "ders_adi": "Türkçe", "konu_adi": "Cümlede Anlam", "dogru": 1, "yanlis": 0, "bos": 0, "eksik_durumu": "IYI", "soru_notu": "Öğrenci interaktif çözümü: %100 başarı (1D/0Y/0B)", "deneme_tarihi": t2, "giderildi_mi": 0},
            {"score_id": 1, "oturum": "LGS", "ders_adi": "Türkçe", "konu_adi": "Cümlede Anlam", "dogru": 1, "yanlis": 2, "bos": 0, "eksik_durumu": "EKSIK", "deneme_tarihi": t1, "giderildi_mi": 0},
        ]
        kronik_yarim, _ = ogrenci_profili._kronik_konulari_analiz_et(
            konu_kayitlari_yarim,
            ogrenci_turu="LGS",
            giderilme_tarihleri={},
        )
        self.assertTrue(
            any(x["konu_adi"] == "Cümlede Anlam" for x in kronik_yarim),
            "Yarım kalan konu tek test notuyla çözüldü sayılmamalı!",
        )

        # 2) Gelecekteki Deneme 3 (t3 > t_gid): sadece başka bir konuda hata (Kareköklü İfadeler) var -> kısır döngü yok!
        konu_kayitlari_d3 = [
            {"score_id": 3, "oturum": "LGS", "ders_adi": "Matematik", "konu_adi": "Kareköklü İfadeler", "dogru": 1, "yanlis": 2, "bos": 0, "eksik_durumu": "EKSIK", "deneme_tarihi": t3, "giderildi_mi": 0},
        ] + konu_kayitlari_ilk
        kronik_d3, _ = ogrenci_profili._kronik_konulari_analiz_et(
            konu_kayitlari_d3,
            ders_satirlari=ders_satirlari_ilk + [
                {"score_id": 3, "oturum": "LGS", "ders_adi": "Matematik", "dogru": 18, "yanlis": 2, "bos": 0, "net": 17.33, "deneme_tarihi": t3},
            ],
            ogrenci_turu="LGS",
            giderilme_tarihleri={("matematik", "uslu ifadeler"): t_gid},
        )
        self.assertEqual([x["konu_adi"] for x in kronik_d3], ["Kareköklü İfadeler"])

        # 3) Deneme 4 (t4 > t_gid): Üslü İfadeler yeniden yanlış çıktıysa yalnızca yeni tarihli döngü (eksik_sayisi=1) açılmalı
        # ve eski döngüdeki (<= t_gid) 10 test yeni döngüyü tamamlanmış saymamalı!
        konu_kayitlari_d4 = [
            {"score_id": 4, "oturum": "LGS", "ders_adi": "Matematik", "konu_adi": "Üslü İfadeler", "dogru": 1, "yanlis": 1, "bos": 0, "eksik_durumu": "EKSIK", "deneme_tarihi": t4, "giderildi_mi": 0},
        ] + konu_kayitlari_d3
        kronik_d4, _ = ogrenci_profili._kronik_konulari_analiz_et(
            konu_kayitlari_d4,
            ogrenci_turu="LGS",
            giderilme_tarihleri={("matematik", "uslu ifadeler"): t_gid},
        )
        uslu_kayit = next(x for x in kronik_d4 if x["konu_adi"] == "Üslü İfadeler")
        self.assertEqual(uslu_kayit["eksik_sayisi"], 1)

        eski_cozumler = [
            {
                "cozum_turu": "KONU",
                "ders_adi": "Matematik",
                "konu_adi": "Üslü İfadeler",
                "test_no": t_no,
                "basari_yuzde": 90.0,
                "bos": 0,
                "sinav_turu": "LGS",
                "created_at": t_gid - dt.timedelta(minutes=10),
            }
            for t_no in range(1, 11)
        ]
        with patch.object(ogrenci_profili, "ogrenci_cozulmus_arsivi_getir", return_value={"konu_durum_haritasi": {}}), \
             patch.object(ogrenci_profili, "ogrenci_konu_cozum_durum_zamanlari", return_value={
                 "son_arsiv_tarihleri": {},
                 "son_giderilme_tarihleri": {("matematik", "uslu ifadeler"): t_gid},
                 "son_konu_test_tarihleri": {("matematik", "uslu ifadeler"): t_gid},
                 "son_konu_hata_tarihleri": {("matematik", "uslu ifadeler"): t4},
                 "son_ders_hata_tarihleri": {},
                 "son_deneme_tarihi": t4,
             }):
            kronik_plan, tam_plan, _ = ogrenci_profili.eksik_ve_tamamlanan_konulari_planla(
                ogrenci_id=1,
                ogrenci_turu="LGS",
                analiz={"kronik_konular": kronik_d4, "duzelen_konular": []},
                cozum_gecmisi=eski_cozumler,
            )
            self.assertTrue(any(x["konu"]["konu_adi"] == "Üslü İfadeler" for x in kronik_plan))
            uslu_plan = next(x for x in kronik_plan if x["konu"]["konu_adi"] == "Üslü İfadeler")
            self.assertEqual(uslu_plan["cozulen_ilk10_sayisi"], 0)
            self.assertEqual(uslu_plan["siradaki_test_no"], 1)
            self.assertFalse(any(x["konu"]["konu_adi"] == "Üslü İfadeler" for x in tam_plan))

        # 4) Gerçek Oracle rollback oturumunda ogrenci_konu_giderildi_isaretle + exam_score_kaydet DB entegrasyonu
        real_conn = get_db_connection()
        if not real_conn:
            return

        class _SharedRollbackProxy:
            def __init__(self, conn):
                self._c = conn

            def cursor(self):
                return self._c.cursor()

            def commit(self):
                return None

            def rollback(self):
                return None

            def close(self):
                return None

        proxy = _SharedRollbackProxy(real_conn)
        try:
            with patch.object(fonk, "get_db_connection", return_value=proxy), \
                 patch.object(ogrenci_soru_takip, "get_db_connection", return_value=proxy):
                cur = real_conn.cursor()
                fonk._exam_score_topics_tablosu_hazirla(cur)
                ogrenci_soru_takip.ogrenci_soru_takip_semasi_hazirla(cur)
                cur.close()

                sid1 = fonk.exam_score_kaydet(
                    ogrenci_id=1,
                    sinav_turu="LGS",
                    deneme_adi=f"Kısır Döngü Test 1 {int(time.time())}",
                    lgs_net=60.0,
                    ders_kayitlari=[("LGS", "Matematik", 14.0, 4.0)],
                    konu_kayitlari=[
                        {
                            "oturum": "LGS",
                            "ders_adi": "Matematik",
                            "konu_adi": "Basit Olayların Olma Olasılığı",
                            "dogru": 1.0,
                            "yanlis": 2.0,
                            "bos": 0.0,
                            "eksik_durumu": "EKSIK",
                        }
                    ],
                )
                self.assertIsNotNone(sid1)
                eksikler_once = [
                    k for k in fonk.konu_eksiklerini_getir(1, sadece_eksik=True)
                    if k["score_id"] == sid1
                ]
                self.assertEqual(len(eksikler_once), 1)

                # Eksik giderildiğinde DB'de giderildi (IYI + giderildi_mi=1) olarak işaretlenmeli
                self.assertTrue(
                    ogrenci_soru_takip.ogrenci_konu_giderildi_isaretle(
                        1, "Matematik", "Basit Olayların Olma Olasılığı", "Test Giderme"
                    )
                )
                eksikler_sonra = [
                    k for k in fonk.konu_eksiklerini_getir(1, sadece_eksik=True)
                    if k["score_id"] == sid1
                ]
                self.assertEqual(len(eksikler_sonra), 0, "Giderilen konu DB'de hala eksik görünüyor!")
                gid_map = ogrenci_soru_takip.ogrenci_konu_giderilme_tarihleri_getir(1)
                self.assertIn(("matematik", "basit olaylarin olma olasiligi"), gid_map)
        finally:
            real_conn.rollback()
            real_conn.close()

    def test_sozcukte_anlam_meb_tekrarsiz_ve_konu_uyumlu_soru_cekim(self):
        import internet_soru_havuzu
        import meb_sinav_havuzu
        import ogrenci_portali
        import ogrenci_soru_takip

        # 1) Konu sınıflandırması gerçek Sözcükte Anlam sorularını tanımalı, alakasız soruları yığmamalı
        self.assertEqual(
            meb_sinav_havuzu._konu_tahmin_et(
                "LGS",
                "Türkçe",
                "Aşağıdakilerin hangisinde altı çizili sözcüğün cümlede kazandığı anlam yay ayraç içinde yanlış verilmiştir?",
            ),
            "Sözcükte Anlam",
        )
        self.assertNotEqual(
            meb_sinav_havuzu._konu_tahmin_et(
                "LGS",
                "Türkçe",
                "20 sorudan oluşan bir denemede doğru sayısı en az kaç olmalıdır?",
            ),
            "Sözcükte Anlam",
        )

        # 2) Öğrenci #1 için Sözcükte Anlam (eksik & hızlı) eski çözülmüşleri asla tekrarlamamalı
        yasak = ogrenci_soru_takip.ogrenci_tum_yasakli_hashler_getir(1)
        for mod in ("eksik", "hizli"):
            _pkt, sorular = ogrenci_portali._testi_en_az_hedefe_tamamla(
                baslangic_sorulari=[],
                ders_adi="Türkçe",
                konu_adi="Sözcükte Anlam",
                sinav_turu="LGS",
                test_no=1,
                ogrenci_id=1,
                havuz_modu=mod,
                haric_hashler=set(yasak),
                hedef_adet=20,
            )
            self.assertEqual(len(sorular), 20, f"Sözcükte Anlam ({mod}) 20 soru üretmeli")
            gorulen_saf = set()
            for q in sorular:
                metin = q["soru"]
                sh = internet_soru_havuzu.soru_hash_hesapla(metin)
                ch = internet_soru_havuzu.soru_cekirdek_hash_hesapla(metin)
                saf = ogrenci_soru_takip.soru_saf_govde_hashi(metin)
                self.assertNotIn(sh, yasak, f"Eski soru_hash tekrarlandı ({mod}): {metin[:70]}")
                self.assertNotIn(ch, yasak, f"Eski cekirdek_hash tekrarlandı ({mod}): {metin[:70]}")
                self.assertNotIn(saf, yasak, f"Eski saf gövde tekrarlandı ({mod}): {metin[:70]}")
                self.assertNotIn(saf, gorulen_saf, f"Aynı test içinde tekrar oluştu ({mod}): {metin[:70]}")
                gorulen_saf.add(saf)
                self.assertNotIn("noktalı virgül", metin.lower())
                self.assertNotIn("birleşik sözcüklerin yazımında", metin.lower())
                self.assertNotIn("doğru bilimsel yaklaşım hangisidir", metin.lower())

    def test_rehber_tekrar_cozdur_butonu_ve_konu_geri_acma(self):
        from flask import render_template
        import ogrenci_profili
        import ogrenci_soru_takip
        from database import get_db_connection

        real_conn = get_db_connection()
        self.assertIsNotNone(real_conn)

        class _TxNoCommitProxy:
            def __init__(self, conn):
                self._conn = conn

            def cursor(self):
                return self._conn.cursor()

            def commit(self):
                pass

            def rollback(self):
                self._c.rollback()

            def close(self):
                pass

        proxy = _TxNoCommitProxy(real_conn)
        try:
            with patch("database.get_db_connection", return_value=proxy), \
                 patch("ogrenci_profili.get_db_connection", return_value=proxy), \
                 patch("ogrenci_soru_takip.get_db_connection", return_value=proxy), \
                 patch("fonk.get_db_connection", return_value=proxy), \
                 patch("ogrenci_coz.get_db_connection", return_value=proxy), \
                 patch("rehber_yonetimi.get_db_connection", return_value=proxy):
                cur = proxy.cursor()
                # Öğrenci #1 için Mevsimler ve İklim üzerinde rehber tekrar çözdürme testi
                # 1) Önce rehber oturumu olmadan (yetkisiz veya öğrenci oturumuyla) POST reddedilmeli
                with app.test_client() as client_yetkisiz:
                    r_yetkisiz = client_yetkisiz.post(
                        "/rehber-tekrar-cozdur?ogrenci_id=1",
                        json={"ders_adi": "Fen Bilimleri", "konu_adi": "Mevsimler ve İklim"},
                        headers={"Accept": "application/json"},
                    )
                    self.assertIn(r_yetkisiz.status_code, (302, 401))
                    r_yetkisiz.close()

                # 2) Önce arşivlenmiş/tamamlanmış konu üzerinde rehber profili HTML'inde buton görünmeli
                cur.execute("SELECT rehber_id FROM ogrenci_user_db WHERE ogrenci_id = 1")
                row_r = cur.fetchone()
                rehber_id = int(row_r[0]) if (row_r and row_r[0]) else (_ilk_ogrenci_ve_rehber() or {}).get("rehber_id", 1)

                analiz_once = ogrenci_profili.ogrenci_profil_analizi_olustur(1)
                with app.test_request_context("/ogrenci-profili?ogrenci_id=1"):
                    html_once = render_template("ogrenci_profili.html", ogrenci_id=1, analiz=analiz_once)
                self.assertIn("/rehber-tekrar-cozdur", html_once)
                self.assertIn("Tekrar Çözdür", html_once)

                # Eski çözülmüş soruların takip arşivinde kaldığını doğrulamak için bir örnek soru hash'i al
                yasak_once = ogrenci_soru_takip.ogrenci_tum_yasakli_hashler_getir(1, cozum_modu="EKSIK_GIDERME")

                # 3) Yetkili rehber 'Tekrar Çözdür' POST attığında konu aktif listeye geri gelmeli
                with app.test_client() as client_rehber:
                    with client_rehber.session_transaction() as sess:
                        sess["aktif_rehber_id"] = rehber_id
                        sess["aktif_ogrenci_id"] = 1
                    r_ok = client_rehber.post(
                        "/rehber-tekrar-cozdur?ogrenci_id=1",
                        data={
                            "ogrenci_id": "1",
                            "ders_adi": "Fen Bilimleri",
                            "konu_adi": "Mevsimler ve İklim",
                        },
                        follow_redirects=False,
                    )
                    self.assertEqual(r_ok.status_code, 302)
                    r_ok.close()

                analiz_sonra = ogrenci_profili.ogrenci_profil_analizi_olustur(1)
                eksik_sonra, tamam_sonra, _ = ogrenci_profili.eksik_ve_tamamlanan_konulari_planla(
                    1,
                    analiz_sonra["ogrenci_turu"],
                    analiz_sonra,
                    analiz_sonra["ogrenci_cozumleri"],
                )
                self.assertTrue(
                    any(x["konu"]["konu_adi"] == "Mevsimler ve İklim" for x in eksik_sonra),
                    "Rehberin tekrar çözdürdüğü konu aktif çözülecek listesine geri dönmedi!",
                )
                self.assertFalse(
                    any(x["konu"]["konu_adi"] == "Mevsimler ve İklim" for x in tamam_sonra),
                    "Tekrar çözdürülen konu hala tamamlananlar listesinde kaldı!",
                )
                self.assertFalse(
                    any(ct["konu_adi"] == "Mevsimler ve İklim" for ct in analiz_sonra["cozulen_eksik_testler"]),
                    "Tekrar çözdürülen test hala Çözüldü arşivinde kaldı!",
                )
                # Eski çözülen soruların arşiv/yasak koruması bozulmamalı
                yasak_sonra = ogrenci_soru_takip.ogrenci_tum_yasakli_hashler_getir(1, cozum_modu="EKSIK_GIDERME")
                self.assertTrue(yasak_once.issubset(yasak_sonra))
        finally:
            real_conn.rollback()
            real_conn.close()

    def test_ogrenci_interaktif_telafi_ve_soru_cozme_analiz_section(self):
        import ogrenci_profili

        bilgi = _ilk_ogrenci_ve_rehber()
        if not bilgi:
            self.skipTest("DB bağlantısı yok")

        # 1) Yardımcı hesaplama birimi boş ve dolu durumları doğru hesaplamalı
        bos_ozet = ogrenci_profili.ogrenci_interaktif_analiz_ozeti_hazirla([])
        self.assertFalse(bos_ozet["veri_var_mi"])
        ornek_gecmis = [
            {
                "cozum_turu": "KONU",
                "cozum_modu": "EKSIK_GIDERME",
                "ders_adi": "Türkçe",
                "konu_adi": "Sözcükte Anlam",
                "baslik": "Türkçe — Sözcükte Anlam (Test 2)",
                "toplam_soru": 20,
                "dogru": 17,
                "yanlis": 3,
                "bos": 0,
                "basari_yuzde": 85.0,
                "net": 16.0,
                "tarih": "28.12.2026",
            },
            {
                "cozum_turu": "KONU",
                "cozum_modu": "EKSIK_GIDERME",
                "ders_adi": "Türkçe",
                "konu_adi": "Sözcükte Anlam",
                "baslik": "Türkçe — Sözcükte Anlam (Test 1)",
                "toplam_soru": 20,
                "dogru": 11,
                "yanlis": 9,
                "bos": 0,
                "basari_yuzde": 55.0,
                "net": 8.0,
                "tarih": "27.12.2026",
            },
        ]
        dolu_ozet = ogrenci_profili.ogrenci_interaktif_analiz_ozeti_hazirla(
            cozum_gecmisi=ornek_gecmis,
            soru_takip_arsiv={"toplam_cozulen": 40, "toplam_arsivlenen": 28, "toplam_bekleyen_yanlis": 3},
        )
        self.assertTrue(dolu_ozet["veri_var_mi"])
        self.assertEqual(dolu_ozet["toplam_soru"], 40)
        self.assertEqual(dolu_ozet["toplam_dogru"], 28)
        self.assertEqual(dolu_ozet["egilim_renk"], "yukselis")
        self.assertGreater(dolu_ozet["basari_farki"], 0)
        self.assertIsNotNone(dolu_ozet["svg_grafik"])
        self.assertEqual(len(dolu_ozet["svg_grafik"]["barlar"]), 1)
        self.assertEqual(dolu_ozet["svg_grafik"]["barlar"][0]["ders_adi"], "Türkçe")
        self.assertEqual(dolu_ozet["ders_ilerlemeleri"][0]["basari_yuzde"], 70.0)

        # Azim & kritik yorum farkı: yüksek hacimli vs düşük hacimli/hatalı öğrenci aynı yorumu almamalı
        yuksek_azim_gecmis = [
            {
                "cozum_turu": "KONU",
                "cozum_modu": "EKSIK_GIDERME",
                "ders_adi": "Matematik",
                "konu_adi": "Üslü İfadeler",
                "baslik": f"Matematik Test {i}",
                "toplam_soru": 20,
                "dogru": 18,
                "yanlis": 2,
                "bos": 0,
                "basari_yuzde": 90.0 if i <= 4 else 95.0,
                "net": 17.3,
                "tarih": "28.12.2026",
            }
            for i in range(1, 22)
        ]
        dusuk_azim_gecmis = yuksek_azim_gecmis[:4]
        ozet_yuksek = ogrenci_profili.ogrenci_interaktif_analiz_ozeti_hazirla(
            cozum_gecmisi=yuksek_azim_gecmis,
            soru_takip_arsiv={"toplam_cozulen": 420, "toplam_arsivlenen": 378, "toplam_bekleyen_yanlis": 0},
        )
        ozet_dusuk = ogrenci_profili.ogrenci_interaktif_analiz_ozeti_hazirla(
            cozum_gecmisi=dusuk_azim_gecmis,
            soru_takip_arsiv={"toplam_cozulen": 80, "toplam_arsivlenen": 68, "toplam_bekleyen_yanlis": 8},
        )
        self.assertEqual(ozet_yuksek["egilim_etiket"], "🛡️ Güçlü Telafi İstikrarı")
        self.assertNotEqual(ozet_yuksek["egilim_ozet"], ozet_dusuk["egilim_ozet"])
        self.assertIn("yanlış/boş", ozet_dusuk["egilim_ozet"])

        # 2) Öğrenci paneli HTML'inde ders bazlı grafik görünmeli, alttaki tablo listesi olmamalı
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = int(bilgi["ogrenci_id"])
            resp = client.get("/ogrenci-panel")
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            resp.close()
        self.assertIn('id="panel_interaktif_telafi_analiz_karti"', html)
        self.assertIn('id="panel_interaktif_analiz_kapak"', html)
        self.assertIn('class="hidden-block" id="panel_interaktif_analiz_icerik"', html)
        self.assertIn("panelKartAcKapat('interaktif_analiz', true)", html)
        self.assertIn("panelKartAcKapat('interaktif_analiz', false)", html)
        self.assertIn("İnteraktif Telafi &amp; Soru Çözme İlerleme Analizin", html)
        self.assertIn("Ders Bazlı İnteraktif Çözüm Başarı Grafiği (%)", html)
        self.assertIn('id="panel_gecmis_icerik"', html)
        self.assertIn("panelGecmisBolumuToggle(this)", html)
        self.assertIn("typeof acik === 'boolean'", html)
        self.assertNotIn("typeof goster === 'boolean'", html)
        self.assertIn('id="btn_hizli_paragraf_baslat"', html)
        self.assertIn('id="panel_ozgun_deneme_grafik_karti"', html)
        self.assertGreater(html.find('id="panel_ozgun_deneme_grafik_karti"'), html.find("Kurum / Karne Denemeleri Net Gelişim Grafiğin"))
        self.assertNotIn('id="panel_cozum_gecmisi_karti"', html)
        self.assertNotIn("Derslere Göre İnteraktif Çözüm Başarı Grafiği (%)", html)
        self.assertNotIn("Ders Bazlı İnteraktif Başarı &amp; Telafi İlerlemesi", html)
        self.assertNotIn("Konu Bazlı Telafi", html)

    def test_paragraf_hizli_test_ve_otomatik_meb_cekim_tum_dersler(self):
        """
        1) Hızlı Konu Testi kataloğunda derslerden ayrı olarak Paragraf kategorisi ve
           MEB Paragraf hızlı başlatma butonu yer almalı; Paragraf testleri gerçek
           okuma-anlama soruları döndürmeli.
        2) Bir soru cevaplandığı anda DB'de cozuldu_mu=1 işaretlenip tekrar çıkmamalı.
        3) Herhangi bir derste çözülecek MEB sorusu kalmadığında sistem MEB'den
           otomatik yeni sorular çekip tamamlamalı.
        """
        import database
        import internet_soru_havuzu as ih
        import ogrenci_portali as op
        import ogrenci_soru_takip as ost
        import turkce_sozel_havuz as ts

        # 1) Paragraf kataloğu ve özgün MEB Paragraf üretimi
        kat, _ds, _ks = op._tum_konu_katalogu_hazirla()
        for kad in ("LGS", "TYT", "AYT"):
            self.assertIn("Paragraf", kat[kad])
            self.assertGreaterEqual(len(kat[kad]["Paragraf"]), 3)

        par_havuz = ts.meb_paragraf_havuz_sorulari_uret(include_tyt=True, include_ayt=True)
        self.assertGreaterEqual(len(par_havuz), 150)

        # Responsive CSS 1200px altında 2 sütunlu kartları alt alta indirmeli
        css_yol = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "static",
            "css",
            "ogrenci_portali.css",
        )
        with open(css_yol, encoding="utf-8") as css_f:
            css_txt = css_f.read()
        self.assertIn("@media (max-width: 1200px)", css_txt)
        self.assertIn("min-width: 0;", css_txt)

        real_conn = database.get_db_connection()
        self.assertIsNotNone(real_conn)

        class _TxNoCommitProxy:
            def __init__(self, c):
                self._c = c

            def cursor(self):
                return self._c.cursor()

            def commit(self):
                pass

            def rollback(self):
                self._c.rollback()

            def close(self):
                pass

        proxy = _TxNoCommitProxy(real_conn)
        try:
            with patch("database.get_db_connection", return_value=proxy), \
                 patch("internet_soru_havuzu.get_db_connection", return_value=proxy), \
                 patch("ogrenci_soru_takip.get_db_connection", return_value=proxy), \
                 patch("ogrenci_profili.get_db_connection", return_value=proxy):
                ih.havuz_versiyonu_artir()
                cur = proxy.cursor()
                # Öğrenci 1 için Paragraf hızlı konu testi getir
                with app.test_client() as client:
                    with client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = 1
                    r_par = client.get("/ogrenci-konu-coz?ders=Paragraf&sinav_turu=LGS&mod=hizli")
                    self.assertEqual(r_par.status_code, 200)
                    html_par = r_par.get_data(as_text=True)
                    r_par.close()
                    m_pk = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', html_par)
                    self.assertIsNotNone(m_pk)
                    pk = m_pk.group(1)

                    with op._ONBELLEK_LOCK:
                        pkt = op._KONU_TEST_ONBELLEK.get(pk)
                    self.assertIsNotNone(pkt)
                    self.assertEqual(len(pkt["sorular"]), 20)
                    ilk_soru = pkt["sorular"][0]
                    ilk_hash = ilk_soru.get("soru_hash") or ost.soru_imzasi_uret(ilk_soru["soru"])

                    # Anlık cevap kilitlendiği anda DB'ye cozuldu_mu=1 kaydedilmeli ve yasaklıya eklenmeli
                    r_kilit = client.post(
                        "/api/ogrenci-soru-cevap-kilitle",
                        json={"paket_anahtar": pk, "soru_no": "1", "secim": "A"},
                    )
                    self.assertEqual(r_kilit.status_code, 200)
                    self.assertTrue((r_kilit.get_json() or {}).get("ok"))
                    r_kilit.close()

                    cur.execute(
                        f"SELECT cozuldu_mu, son_cevap FROM {ost.SCHEMA}.ogrenci_soru_takip WHERE ogrenci_id = 1 AND soru_hash = :1",
                        (ilk_hash,),
                    )
                    row_coz = cur.fetchone()
                    self.assertIsNotNone(row_coz)
                    self.assertEqual(int(row_coz[0] or 0), 1)
                    self.assertEqual(str(row_coz[1] or ""), "A")
                    yasakli = ost.ogrenci_tum_yasakli_hashler_getir(1, cozum_modu="HIZLI_KONU")
                    self.assertIn(ilk_hash, yasakli)

                # Tüm mevcut Paragraf ve Matematik soruları çözülmüş kabul edildiğinde
                # mebden_eksik_ders_sorulari_tamamla her iki ders için de otomatik yeni soru çekmeli
                ih._OTOMATIK_CEKIM_SON_TS = 0.0
                tum_db_h = set()
                cur.execute(f"SELECT soru_hash, cekirdek_hash, soru_metni FROM {ost.SCHEMA}.internet_soru_havuzu")
                for sh_r, ch_r, sm_r in cur.fetchall():
                    if sh_r:
                        tum_db_h.add(str(sh_r))
                    if ch_r:
                        tum_db_h.add(str(ch_r))
                    m_txt = sm_r.read() if hasattr(sm_r, "read") else str(sm_r or "")
                    if m_txt:
                        tum_db_h.add(ost.soru_saf_govde_hashi(m_txt))

                son_par = ih.mebden_eksik_ders_sorulari_tamamla(
                    sinav_turu="LGS",
                    ders_adi="Paragraf",
                    konu_adi="Paragraf (Ana Düşünce / Yardımcı Düşünce)",
                    haric_hashler=tum_db_h,
                    hedef_adet=20,
                    havuz_modu="hizli",
                    web_tara=False,
                )
                self.assertTrue(son_par["cekim_yapildi"])
                self.assertGreaterEqual(son_par["eklenen"], 20)
                self.assertGreaterEqual(son_par["kalan_cozulmemis"], 20)

                son_mat = ih.mebden_eksik_ders_sorulari_tamamla(
                    sinav_turu="LGS",
                    ders_adi="Matematik",
                    konu_adi="Üslü İfadeler",
                    haric_hashler=tum_db_h,
                    hedef_adet=20,
                    havuz_modu="hizli",
                    web_tara=False,
                )
                self.assertTrue(son_mat["cekim_yapildi"])
                self.assertGreaterEqual(son_mat["eklenen"], 20)
                self.assertGreaterEqual(son_mat["kalan_cozulmemis"], 20)
        finally:
            try:
                real_conn.rollback()
            except Exception:
                pass
            real_conn.close()
            ih.havuz_versiyonu_artir()

    def test_eksik_tamamlama_aninda_cozulmusler_ve_rehber_yanlis_havuzu_tekrar_testi(self):
        """
        1) Öğrenci eksik tamamlama testini (tekrar=1 dahil) çözdüğünde test ve çözülen sorular
           anında Çözülmüşler listesine düşmeli, zaman damgası CURRENT_TIMESTAMP ile uyumlu olmalı.
        2) Rehber tarafında (/ogrenci-profili, /exam_score, /yanlis-tekrar) yanlış çözülen
           soruların havuzu ile tekrar test oluşturma düğmesi bulunmalı ve öğrenciye tekrar testi
           oluşturup gönderebilmeli; öğrenci çözdüğünde havuz soruları çözüldü işaretlenmeli.
        """
        import database
        import ogrenci_portali as op
        import ogrenci_profili as opr
        import ogrenci_soru_takip as ost
        import yanlis_tekrar_pdf as ytp

        real_conn = database.get_db_connection()
        if not real_conn:
            self.skipTest("Oracle DB bağlantısı yok")

        class _TxNoCommitProxy:
            def __init__(self, c):
                self._c = c

            def cursor(self):
                return self._c.cursor()

            def commit(self):
                pass

            def rollback(self):
                self._c.rollback()

            def close(self):
                pass

        proxy = _TxNoCommitProxy(real_conn)
        try:
            with patch("database.get_db_connection", return_value=proxy), \
                 patch("ogrenci_portali.get_db_connection", return_value=proxy), \
                 patch("ogrenci_profili.get_db_connection", return_value=proxy), \
                 patch("ogrenci_soru_takip.get_db_connection", return_value=proxy), \
                 patch("yanlis_tekrar_pdf.get_db_connection", return_value=proxy), \
                 patch("fonk.get_db_connection", return_value=proxy), \
                 patch("ogrenci_coz.get_db_connection", return_value=proxy), \
                 patch("rehber_yonetimi.get_db_connection", return_value=proxy):
                cur = proxy.cursor()
                cur.execute('SELECT rehber_id FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db WHERE ogrenci_id = 1')
                r_row = cur.fetchone()
                rehber_id = int(r_row[0]) if (r_row and r_row[0]) else 1

                # 1) Öğrenci tekrar=1 parametresiyle Eksik Tamamlama Test 3'ü çözsün (16D, 4Y)
                with app.test_client() as client:
                    with client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = 1

                    r_get = client.get("/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=3&mod=eksik&tekrar=1")
                    self.assertEqual(r_get.status_code, 200)
                    h_get = r_get.get_data(as_text=True)
                    r_get.close()
                    m_pk = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h_get)
                    self.assertIsNotNone(m_pk)
                    pk = m_pk.group(1)
                    sorular = list(op._KONU_TEST_ONBELLEK[pk]["sorular"])
                    self.assertEqual(len(sorular), 20)

                    post_data = {
                        "paket_anahtar": pk,
                        "sinav_turu": "LGS",
                        "ders": "Matematik",
                        "konu": "Üslü İfadeler",
                        "test_no": "3",
                        "mod": "eksik",
                        "tekrar": "1",
                    }
                    yanlis_hashler = set()
                    for idx, s in enumerate(sorular, 1):
                        d_h = (s.get("dogru") or "A").upper()
                        if idx <= 16:
                            post_data[f"cevap_{idx}"] = d_h
                        else:
                            y_h = next(h for h in ("A", "B", "C", "D") if h != d_h)
                            post_data[f"cevap_{idx}"] = y_h
                            yanlis_hashler.add(s.get("soru_hash") or ost.soru_imzasi_uret(s.get("soru", "")))

                    r_post = client.post("/ogrenci-konu-coz", data=post_data)
                    self.assertEqual(r_post.status_code, 200)
                    h_post = r_post.get_data(as_text=True)
                    r_post.close()
                    self.assertIn("Test 3 Çözüldü ✓", h_post)
                    self.assertIn("Çözüldü ✓ (Arşiv)", h_post)

                    # Öğrenci panelinde İnteraktif Telafi & Soru Çözme İlerleme Analizi içinde anında çözülmüş testler görünmeli
                    r_pan = client.get("/ogrenci-panel")
                    self.assertEqual(r_pan.status_code, 200)
                    h_pan = r_pan.get_data(as_text=True)
                    r_pan.close()
                    self.assertNotIn('id="panel_cozulen_eksik_listesi_karti"', h_pan)
                    self.assertIn('id="tamamlanan_eksik_konular_arsivi_testler_icerik"', h_pan)
                    self.assertIn('id="panel_gecmis_icerik" style="display:block;', h_pan)
                    self.assertIn(">T3 ✓<", h_pan)
                    self.assertIn("Test 3", h_pan)
                    self.assertIn("Çözüldü ✓ • Arşivde", h_pan)
                    self.assertIn("Yanlış &amp; Boşları Çöz (4)", h_pan)
                    self.assertNotIn("cozulmus_sorular_arsivi", h_pan)

                    # Çözülen testi tekrar açtığında test ve önceki çözüm durumları çözüldü olarak görünmeli
                    r_reopen = client.get(
                        "/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=3&mod=eksik"
                    )
                    self.assertEqual(r_reopen.status_code, 200)
                    h_reopen = r_reopen.get_data(as_text=True)
                    r_reopen.close()
                    self.assertIn('id="onceki_konu_cozum_bilgi"', h_reopen)
                    self.assertIn("Bu Test Çözüldü ✓", h_reopen)
                    self.assertIn("Önceki Yanlış", h_reopen)
                    self.assertIn('id="btn_test_yanlis_bos_coz"', h_reopen)
                    self.assertIn("T3 Yanlış &amp; Boşları Çöz (4)", h_reopen)
                    self.assertIn("sadece_yanlis=1", h_reopen)

                    # "Yanlış & Boşları Çöz" butonuna basınca sadece yanlış/boş 4 soru gelmeli (20'ye tamamlanmamalı)
                    r_sy = client.get(
                        "/ogrenci-konu-coz?sinav_turu=LGS&ders=Matematik&konu=%C3%9Csl%C3%BC%20%C4%B0fadeler&test_no=3&mod=eksik&tekrar=1&sadece_yanlis=1"
                    )
                    self.assertEqual(r_sy.status_code, 200)
                    h_sy = r_sy.get_data(as_text=True)
                    r_sy.close()
                    self.assertIn('id="eksik_sadece_yanlis_bilgi"', h_sy)
                    self.assertIn("Sadece Yanlış &amp; Boş Sorular (4 Soru)", h_sy)
                    m_pk_sy = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h_sy)
                    self.assertIsNotNone(m_pk_sy)
                    sorular_sy = list(op._KONU_TEST_ONBELLEK[m_pk_sy.group(1)]["sorular"])
                    self.assertEqual(len(sorular_sy), 4)
                    self.assertEqual(
                        {s.get("soru_hash") or ost.soru_imzasi_uret(s.get("soru", "")) for s in sorular_sy},
                        yanlis_hashler,
                    )

                # 2) Rehber tarafında düğme görünürlüğü ve yanlış havuzundan tekrar test oluşturma
                with app.test_client() as r_client:
                    # Yetkisiz (rehber oturumu yok) reddedilmeli
                    r_unauth = r_client.post(
                        "/api/yanlis-havuzu-tekrar-test-olustur?ogrenci_id=1",
                        json={"hedef_soru": 4},
                    )
                    self.assertIn(r_unauth.status_code, (302, 401))
                    r_unauth.close()

                    with r_client.session_transaction() as sess:
                        sess["aktif_rehber_id"] = rehber_id
                        sess["aktif_ogrenci_id"] = 1

                    for path in ("/ogrenci-profili?ogrenci_id=1", "/exam_score?ogrenci_id=1", "/yanlis-tekrar?ogrenci_id=1"):
                        rg = r_client.get(path)
                        self.assertEqual(rg.status_code, 200, path)
                        hg = rg.get_data(as_text=True)
                        rg.close()
                        self.assertIn("Yanlış Havuzu ile", hg, path)
                        self.assertIn("Tekrar Test Oluştur", hg, path)
                        self.assertIn("Öğrenciye Gönder", hg, path)
                        if path.startswith("/ogrenci-profili"):
                            self.assertNotIn('<input type="hidden" name="hemen_gonder" value="0"', hg)

                    # Rehber "Tekrar Çözdür" ile konuyu geri açtığında da öğrenci panelinde görünmeli
                    r_tk = r_client.post(
                        "/rehber-tekrar-cozdur",
                        json={"ogrenci_id": 1, "ders_adi": "Matematik", "konu_adi": "Üslü İfadeler", "test_no": 3},
                    )
                    self.assertEqual(r_tk.status_code, 200)
                    self.assertTrue(r_tk.get_json()["ok"])
                    r_tk.close()

                    # Önce hemen_gonder=False ile oluştur -> HAZIRLANDI (öğrenciye henüz düşmez)
                    rp_taslak = r_client.post(
                        "/api/yanlis-havuzu-tekrar-test-olustur?ogrenci_id=1",
                        json={"ders_filtre": "Matematik", "hedef_soru": 10, "hemen_gonder": False},
                    )
                    self.assertEqual(rp_taslak.status_code, 200)
                    j_taslak = rp_taslak.get_json()
                    rp_taslak.close()
                    self.assertTrue(j_taslak["ok"])
                    self.assertEqual(j_taslak["durum"], "HAZIRLANDI")
                    self.assertGreaterEqual(j_taslak["havuzdan_gelen"], 4)
                    kitapcik_id = int(j_taslak["kitapcik_id"])

                # Öğrenciye henüz gönderilmediği için öğrenci panelinde görünmemeli
                with app.test_client() as s_pre:
                    with s_pre.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = 1
                    r_pre = s_pre.get("/ogrenci-panel")
                    h_pre = r_pre.get_data(as_text=True)
                    r_pre.close()
                    self.assertNotIn(f"/ogrenci-kitapcik-coz/{kitapcik_id}", h_pre)

                # Rehber "Öğrenciye Gönder" butonuna bastığında öğrenci portalına düşmeli
                with app.test_client() as r_client2:
                    with r_client2.session_transaction() as sess:
                        sess["aktif_rehber_id"] = rehber_id
                        sess["aktif_ogrenci_id"] = 1
                    r_send = r_client2.post(
                        f"/api/kitapcik-ogrenciye-gonder/{kitapcik_id}?ogrenci_id=1",
                        json={"ogrenci_id": 1},
                        headers={"Accept": "application/json"},
                    )
                    self.assertEqual(r_send.status_code, 200)
                    j_send = r_send.get_json()
                    r_send.close()
                    self.assertTrue(j_send["ok"])
                    self.assertEqual(j_send["durum"], "GONDERILDI")

                # 3) Öğrenci panelinde gönderilen tekrar testi görünmeli ve çözebilmeli
                with app.test_client() as s_client:
                    with s_client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = 1

                    r_pan2 = s_client.get("/ogrenci-panel")
                    h_pan2 = r_pan2.get_data(as_text=True)
                    r_pan2.close()
                    self.assertIn('id="rehber_tekrar_test_bildirimi"', h_pan2)
                    self.assertIn(f"/ogrenci-kitapcik-coz/{kitapcik_id}", h_pan2)
                    self.assertIn("Rehber Tekrar Görevi", h_pan2)
                    self.assertIn("Üslü İfadeler (Test 3)", h_pan2)

                    r_kc_get = s_client.get(f"/ogrenci-kitapcik-coz/{kitapcik_id}")
                    self.assertEqual(r_kc_get.status_code, 200)
                    h_kc = r_kc_get.get_data(as_text=True)
                    r_kc_get.close()
                    m_kpk = re.search(r'name="paket_anahtar"\s+value="([^"]+)"', h_kc)
                    self.assertIsNotNone(m_kpk)
                    kpk = m_kpk.group(1)

                    kt_detay = ytp.kitapcik_detay_getir(kitapcik_id)
                    self.assertIsNotNone(kt_detay)
                    kc_post = {"paket_anahtar": kpk}
                    for idx, s in enumerate(kt_detay["sorular"], 1):
                        kc_post[f"cevap_{idx}"] = (s.get("dogru") or "A").upper()

                    r_kc_post = s_client.post(f"/ogrenci-kitapcik-coz/{kitapcik_id}", data=kc_post)
                    self.assertEqual(r_kc_post.status_code, 200)
                    r_kc_post.close()

                    kt_sonra = ytp.kitapcik_detay_getir(kitapcik_id)
                    self.assertEqual(kt_sonra["durum"], "COZULDU")
        finally:
            try:
                real_conn.rollback()
            except Exception:
                pass
            real_conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
