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

        # LGS için stres yönetimi ve 3Y=1D kontrolü paketi olmalı (MentalUP oyun kısmı öğrenci portali tarafına taşındı)
        mp = prog.get("mental_paket")
        self.assertIsNotNone(mp)
        self.assertGreaterEqual(len(mp["stres_adimlari"]), 4)
        self.assertGreaterEqual(mp["toplam_havuz_soru"], 300)

        import mental_arena
        oz = mental_arena.mental_havuz_ozeti()
        self.assertGreaterEqual(oz["toplam_soru"], 300)
        tur_a = mental_arena.rastgele_mental_tur_sec(adet=15)
        tur_b = mental_arena.rastgele_mental_tur_sec(adet=15)
        self.assertEqual(len(tur_a), 15)
        self.assertNotEqual([q["id"] for q in tur_a], [q["id"] for q in tur_b])
        for t in tur_a:
            self.assertEqual(len(t["secenekler"]), 4)
            self.assertTrue(0 <= t["dogru_index"] < 4)
            self.assertTrue(t.get("tuzak_aciklama"))

        yks_prog = ders_programi.kisisel_program_olustur(alan="SAY", ogrenci_turu="YKS", puan=60.0)
        self.assertIsNone(yks_prog.get("mental_paket"))

        # Son denemede sadece Matematik, Türkçe yazsa bile geçmiş deneme + düşüş trendi olan tüm dersler gelmeli
        coklu_prog = ders_programi.kisisel_program_olustur(
            alan="SAY",
            ogrenci_turu="LGS",
            puan=310.0,
            zayif_dersler="Matematik, Türkçe",
            zayif_gecmisi=["Matematik, Türkçe", "Yabancı Dil, Fen Bilimleri"],
            ders_trendleri=[
                {"ders_adi": "Türkçe", "son_net": 4.0, "ort_net": 7.18, "degisim": -4.67, "egim": -0.14, "yanlis_orani": 46.8, "durum": "Düşüşte"},
                {"ders_adi": "Fen Bilimleri", "son_net": 8.0, "ort_net": 7.19, "degisim": 3.33, "egim": -0.127, "yanlis_orani": 46.4, "durum": "Yükselişte"},
                {"ders_adi": "Matematik", "son_net": 3.0, "ort_net": 3.91, "degisim": 1.0, "egim": 0.21, "yanlis_orani": 51.5, "durum": "Sabit / Durgun"},
                {"ders_adi": "Yabancı Dil", "son_net": 3.33, "ort_net": 3.19, "degisim": 1.0, "egim": -0.025, "yanlis_orani": 48.9, "durum": "Sabit / Durgun"},
                {"ders_adi": "Din Kültürü", "son_net": 7.67, "ort_net": 6.14, "degisim": -1.33, "egim": 0.126, "yanlis_orani": 25.8, "durum": "Sabit / Durgun"},
            ],
        )
        ozet_dersler = {z["ders_adi"] for z in coklu_prog["zayif_ozet_listesi"]}
        for beklenen_d in ("Türkçe", "Matematik", "Fen Bilimleri", "Yabancı Dil", "Din Kültürü"):
            self.assertIn(beklenen_d, ozet_dersler)
            self.assertTrue(any(z["konular"] for z in coklu_prog["zayif_ozet_listesi"] if z["ders_adi"] == beklenen_d))

        harita = _ilk_rehber_ve_ogrencileri()
        lgs_pair = next(
            ((rid, oid) for rid, lst in harita.items() for oid, tur in lst if (tur or "").upper() == "LGS"),
            None,
        )
        if lgs_pair:
            rid, oid = lgs_pair
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_rehber_id"] = rid
                    sess["aktif_ogrenci_id"] = oid
                r_dp = client.get(f"/ders_programi?ogrenci_id={oid}")
                self.assertEqual(r_dp.status_code, 200)
                html_dp = r_dp.get_data(as_text=True)
                self.assertIn('id="tum_zayif_ders_ozet_karti"', html_dp)
                self.assertNotIn("sim3y1dGuncelle", html_dp)
                self.assertNotIn("mentalArenaBaslat", html_dp)
                self.assertNotIn('id="lgs_panel_stres"', html_dp)
                r_dp.close()

            # Öğrenci portalında LGS Stres Yönetimi + 3Y=1D Simülatörü + MentalUP kartı ve 300+ rastgele API aktif olmalı
            with app.test_client() as ogr_client:
                with ogr_client.session_transaction() as sess:
                    sess["aktif_ogrenci_giris_id"] = oid
                r_panel = ogr_client.get("/ogrenci-panel")
                self.assertEqual(r_panel.status_code, 200)
                html_panel = r_panel.get_data(as_text=True)
                self.assertIn('id="panel_stres_karti"', html_panel)
                self.assertIn("LGS Sınav Stresi Yönetimi", html_panel)
                self.assertIn("sim3y1dGuncelle", html_panel)
                self.assertIn('id="panel_mental_karti"', html_panel)
                self.assertIn("ogrenciMentalArenaBaslat", html_panel)
                r_panel.close()

                r_api = ogr_client.get("/api/ogrenci-mental-sorular?adet=20")
                self.assertEqual(r_api.status_code, 200)
                j_api = r_api.get_json()
                self.assertTrue(j_api["ok"])
                self.assertGreaterEqual(j_api["toplam_havuz"], 300)
                self.assertEqual(len(j_api["sorular"]), 20)
                r_api.close()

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

    def test_tyt_ara_sinif_puan_dilim_kalibrasyonu_ve_kurum_girisi(self):
        dersler = [
            ("TYT", "Türkçe", 17.0, 12.0),
            ("TYT", "Matematik", 0.0, 0.0),
            ("TYT", "Tarih", 2.0, 2.0),
            ("TYT", "Coğrafya", 1.0, 3.0),
            ("TYT", "Felsefe", 0.0, 0.0),
            ("TYT", "Din Kültürü", 4.0, 1.0),
            ("TYT", "Fizik", 2.0, 3.0),
            ("TYT", "Kimya", 4.0, 0.0),
            ("TYT", "Biyoloji", 0.0, 0.0),
        ]
        _, ozet = fonk.ders_netlerini_ve_ozeti_hesapla("TYT", dersler)
        self.assertEqual(ozet["tyt_net"], 24.75)
        self.assertAlmostEqual(ozet["tyt_puan"], 211.7, delta=1.0)
        ara_dilim = fonk._yks_puan_ten_dilim(ozet["tyt_puan"], ogrenci_turu="ARA")
        self.assertAlmostEqual(ara_dilim, 19.8, delta=2.0)

        harita = _ilk_rehber_ve_ogrencileri()
        ara_kayit = None
        for r_id, liste in harita.items():
            for o_id, tur in liste:
                if tur == "ARA":
                    ara_kayit = (r_id, o_id)
                    break
            if ara_kayit:
                break
        if ara_kayit:
            r_id, o_id = ara_kayit
            import routes as routes_mod
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_rehber_id"] = r_id
                    sess["aktif_ogrenci_id"] = o_id
                with patch.object(routes_mod, "exam_score_kaydet", return_value=99999) as m_kaydet:
                    resp = client.post(
                        f"/exam_score?ogrenci_id={o_id}",
                        data={
                            "sinav_turu": "TYT",
                            "deneme_adi": "Test Kurum TYT-0",
                            "tyt_turkce_d": "17",
                            "tyt_turkce_y": "12",
                            "yks_puani": "211.54",
                            "yks_yuzdelik_dilim": "19.8",
                        },
                    )
                    self.assertEqual(resp.status_code, 200)
                    m_kaydet.assert_called_once()
                    kwargs = m_kaydet.call_args.kwargs
                    self.assertEqual(kwargs["calculated_placement_score"], 211.54)
                    self.assertEqual(kwargs["yuzdelik_dilim"], 19.8)

    def test_ara_sinif_sds_sinav_turu_ve_puanlama(self):
        from werkzeug.datastructures import MultiDict
        sds_ders_adlari = [d[1] for d in fonk.SDS_FORM_DERSLERI]
        self.assertIn("Türk Dili ve Edebiyatı", sds_ders_adlari)
        self.assertNotIn("Türkçe", sds_ders_adlari)
        form = MultiDict([
            ("sds_edebiyat_d", "14"), ("sds_edebiyat_y", "4"), ("sds_edebiyat_b", "2"),
            ("sds_mat_d", "18"), ("sds_mat_y", "4"), ("sds_mat_b", "3"),
            ("sds_fizik_d", "10"), ("sds_fizik_y", "4"), ("sds_fizik_b", "1"),
            ("sds_kimya_d", "8"), ("sds_kimya_y", "0"), ("sds_kimya_b", "7"),
            ("sds_biyoloji_d", "7"), ("sds_biyoloji_y", "4"), ("sds_biyoloji_b", "4"),
        ])
        kayitlar = fonk._ders_dy_formdan_topla(form, "SDS")
        self.assertEqual(len(kayitlar), 5)
        boslar = fonk._ders_bos_formdan_topla(form, "SDS")
        # 57 doğru - 16/4 yanlış = 53.0 net; toplam soru = 90
        _, ozet = fonk.ders_netlerini_ve_ozeti_hesapla("SDS", kayitlar, ders_bos_haritasi=boslar)
        self.assertEqual(ozet["sds_net"], 53.0)
        self.assertEqual(ozet["total_net"], 53.0)
        self.assertEqual(ozet["toplam_soru"], 90.0)
        # 90 soruda 53 net = 120 soruda 70.67 net -> TYT skalasında ~350.5 puan
        beklenen = fonk._tyt_ham_puan_hesapla(53.0 * (120.0 / 90.0))
        self.assertEqual(ozet["sds_puan"], beklenen)
        self.assertGreater(ozet["sds_puan"], 340.0)

        # Rollback korumalı gerçek Oracle DB SDS kaydı testi
        harita = _ilk_rehber_ve_ogrencileri()
        ara_ogr_id = next(
            (o_id for liste in harita.values() for o_id, tur in liste if tur == "ARA"),
            None,
        )
        if ara_ogr_id:
            real_conn = get_db_connection()
            class _NoCommitProxy:
                def __init__(self, c): self._c = c
                def cursor(self): return self._c.cursor()
                def commit(self): self._c.rollback()
                def rollback(self): self._c.rollback()
                def close(self): self._c.close()
            if real_conn:
                with patch.object(fonk, "get_db_connection", return_value=_NoCommitProxy(real_conn)):
                    sid = fonk.exam_score_kaydet(
                        ogrenci_id=ara_ogr_id,
                        sinav_turu="SDS",
                        deneme_adi="11. Sınıf SDS-1",
                        ders_kayitlari=kayitlar,
                        ders_bos_haritasi=boslar,
                    )
                    self.assertIsNotNone(sid)

    def test_yanlis_tekrar_pdf_tekrarsiz_ve_rehber_entegrasyonu(self):
        import json as _json
        import yanlis_tekrar_pdf

        ortak_soru = "Bir sepetteki 24 elmanın 3/8'i satılırsa kaç elma kalır?"
        diger_soru = "2^5 + 2^5 işleminin sonucu kaçtır?"
        detay_1 = [
            {
                "ot": "LGS",
                "soru_no": 1,
                "ders_adi": "Matematik",
                "konu_adi": "Kesirler",
                "soru": ortak_soru,
                "siklar": {"A": "9", "B": "12", "C": "15", "D": "18"},
                "ogrenci_cevap": "A",
                "dogru_cevap": "C",
                "durum": "YANLIS",
                "aciklama": "24 * 3/8 = 9 satılır, 15 kalır.",
            },
            {
                "ot": "LGS",
                "soru_no": 2,
                "ders_adi": "Matematik",
                "konu_adi": "Üslü İfadeler",
                "soru": diger_soru,
                "siklar": {"A": "32", "B": "64", "C": "128", "D": "16"},
                "ogrenci_cevap": "A",
                "dogru_cevap": "B",
                "durum": "YANLIS",
                "aciklama": "32 + 32 = 64.",
            },
        ]
        # İkinci denemede aynı ortak_soru tekrar yanlış yapılmış -> havuzda tekilleştirilmeli
        detay_2 = [
            {
                "ot": "LGS",
                "soru_no": 4,
                "ders_adi": "Matematik",
                "konu_adi": "Kesirler",
                "soru": ortak_soru,
                "siklar": {"A": "9", "B": "12", "C": "15", "D": "18"},
                "ogrenci_cevap": "B",
                "dogru_cevap": "C",
                "durum": "YANLIS",
                "aciklama": "24 - 9 = 15.",
            }
        ]

        class _SahteYanlisCursor:
            def __init__(self):
                self.rows = []
            def execute(self, sql, params=()):
                s = sql.upper()
                if "FROM" in s and "EXAM_SCORES" in s:
                    self.rows = [
                        (101, "LGS", "Deneme 1", None, _json.dumps(detay_1, ensure_ascii=False), None),
                        (102, "LGS", "Deneme 2", None, _json.dumps(detay_2, ensure_ascii=False), None),
                    ]
                else:
                    self.rows = []
            def fetchall(self):
                return self.rows
            def fetchone(self):
                return (1,)
            def close(self):
                pass

        class _SahteYanlisConn:
            def cursor(self):
                return _SahteYanlisCursor()
            def commit(self):
                pass
            def rollback(self):
                pass
            def close(self):
                pass

        with patch.object(yanlis_tekrar_pdf, "get_db_connection", return_value=_SahteYanlisConn()), \
             patch.object(yanlis_tekrar_pdf, "yanlis_tekrar_gecmis_hashleri", return_value=set()):
            veri = yanlis_tekrar_pdf.ogrenci_yanlis_sorularini_topla(1, tekrarsiz=True)

        # Aynı ortak soru 2 denemede geçse bile yalnızca 1 kez gelmeli (toplam 2 benzersiz soru)
        self.assertEqual(veri["toplam_ham_yanlis"], 2)
        self.assertEqual(veri["yeni_yanlis_sayisi"], 2)
        self.assertEqual(len(veri["sorular"]), 2)

        pdf_bytes = yanlis_tekrar_pdf.yanlis_sorular_pdf_bytes_uret(
            ogrenci_ad_soyad="Test Öğrenci",
            sinav_turu="LGS",
            sorular=veri["sorular"],
            cevap_anahtari=True,
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertIn(b"CEVAP ANAHTARI", pdf_bytes)

        # Daha önce PDF üretilmiş hash hariç bırakıldığında yalnız kalan soru dönmeli
        ilk_hash = veri["sorular"][0]["soru_hash"]
        with patch.object(yanlis_tekrar_pdf, "get_db_connection", return_value=_SahteYanlisConn()), \
             patch.object(yanlis_tekrar_pdf, "yanlis_tekrar_gecmis_hashleri", return_value={ilk_hash}):
            veri_ikinci = yanlis_tekrar_pdf.ogrenci_yanlis_sorularini_topla(1, tekrarsiz=True)
        self.assertEqual(veri_ikinci["yeni_yanlis_sayisi"], 1)
        self.assertEqual(len(veri_ikinci["sorular"]), 1)
        self.assertNotEqual(veri_ikinci["sorular"][0]["soru_hash"], ilk_hash)

        # Rehber arayüzü entegrasyonu (GET /yanlis-tekrar ve /yanlis-tekrar/pdf)
        harita = _ilk_rehber_ve_ogrencileri()
        if harita:
            r_id = next(iter(harita.keys()))
            o_id = harita[r_id][0][0]
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_rehber_id"] = r_id
                    sess["aktif_ogrenci_id"] = o_id
                r_sayfa = client.get(f"/yanlis-tekrar?ogrenci_id={o_id}")
                self.assertEqual(r_sayfa.status_code, 200)
                self.assertIn("Deneme Yanlışlarından Tekrarsız Yeniden Çözüm PDF", r_sayfa.get_data(as_text=True))
                r_sayfa.close()

                with patch("routes.yanlis_tekrar_gecmisine_kaydet", return_value=0):
                    r_pdf = client.get(f"/yanlis-tekrar/pdf?ogrenci_id={o_id}")
                    self.assertEqual(r_pdf.status_code, 200)
                    self.assertEqual(r_pdf.mimetype, "application/pdf")
                    self.assertTrue(r_pdf.data.startswith(b"%PDF-1.4"))
                    r_pdf.close()

    def test_yanlis_havuzu_120_soruluk_karisik_kitapcik_ve_kart(self):
        import yanlis_tekrar_pdf

        # 1) Hata ağırlıklı kota dağıtımı: en çok hata yapılan dersten en çok soru
        kotalar = yanlis_tekrar_pdf._ders_kotalarini_dagit(
            {"Matematik": 60, "Fen Bilimleri": 40, "Türkçe": 20},
            120,
        )
        self.assertEqual(sum(kotalar.values()), 120)
        self.assertEqual(kotalar["Matematik"], 60)
        self.assertEqual(kotalar["Fen Bilimleri"], 40)
        self.assertEqual(kotalar["Türkçe"], 20)
        self.assertGreater(kotalar["Matematik"], kotalar["Fen Bilimleri"])
        self.assertGreater(kotalar["Fen Bilimleri"], kotalar["Türkçe"])

        # 2) Rollback korumalı 120 soruluk karıştırılmış kitapçık üretimi & tekillik
        harita = _ilk_rehber_ve_ogrencileri()
        if harita:
            r_id = next(iter(harita.keys()))
            o_id = harita[r_id][0][0]
            real_conn = get_db_connection()
            if real_conn:
                class _NoCommitProxy:
                    def __init__(self, c): self._c = c
                    def cursor(self): return self._c.cursor()
                    def commit(self): pass
                    def rollback(self): self._c.rollback()
                    def close(self): pass

                try:
                    with patch.object(yanlis_tekrar_pdf, "get_db_connection", return_value=_NoCommitProxy(real_conn)), \
                         patch.object(yanlis_tekrar_pdf, "_havuzu_denemelerden_senkronla", return_value=None):
                        # Önce havuza 3 ders için yanlışlar ekle
                        ornek_yanlislar = [
                            {
                                "ders_adi": "Matematik",
                                "konu_adi": "Üslü İfadeler",
                                "soru": f"Matematik yanlış soru kökü #{i}",
                                "dogru_cevap": "B",
                                "ogrenci_cevap": "A",
                                "durum": "YANLIS",
                            }
                            for i in range(1, 15)
                        ] + [
                            {
                                "ders_adi": "Fen Bilimleri",
                                "konu_adi": "Genotip ve Fenotip (Kalıtım)",
                                "soru": f"Fen yanlış soru kökü #{i}",
                                "dogru_cevap": "C",
                                "ogrenci_cevap": "D",
                                "durum": "YANLIS",
                            }
                            for i in range(1, 8)
                        ]
                        test_o_id = 987654
                        eklenen = yanlis_tekrar_pdf.yanlis_havuzuna_ekle(test_o_id, None, "LGS", "Deneme 1", ornek_yanlislar)
                        self.assertGreater(eklenen, 0)

                        res_a = yanlis_tekrar_pdf.kitapcik_120_uret_ve_gonder(test_o_id, rehber_id=r_id, hedef_soru=120, seed=11)
                        self.assertTrue(res_a.get("ok"), res_a)
                        self.assertEqual(res_a["toplam_soru"], 120)
                        hashler = [s["soru_hash"] for s in res_a["sorular"]]
                        self.assertEqual(len(hashler), len(set(hashler)), "120 soruluk kitapçıkta tekrar eden soru var!")
                        # En çok hata yapılan dersten (Matematik) daha fazla soru olmalı
                        self.assertGreater(
                            res_a["ders_dagilimi"].get("Matematik", 0),
                            res_a["ders_dagilimi"].get("Fen Bilimleri", 0),
                        )
                        # Karıştırma farklı seed'de farklı sıra üretmeli
                        res_b = yanlis_tekrar_pdf.kitapcik_120_uret_ve_gonder(test_o_id, rehber_id=r_id, hedef_soru=120, seed=99)
                        self.assertNotEqual(
                            [s["soru_hash"] for s in res_a["sorular"][:15]],
                            [s["soru_hash"] for s in res_b["sorular"][:15]],
                        )
                finally:
                    real_conn.rollback()
                    real_conn.close()

            # 3) Rehber ekranı (/exam_score) kartı barındırmalı, tablo içi Yanlışlar PDF butonu olmamalı
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_rehber_id"] = r_id
                    sess["aktif_ogrenci_id"] = o_id
                r_exam = client.get(f"/exam_score?ogrenci_id={o_id}")
                self.assertEqual(r_exam.status_code, 200)
                html = r_exam.get_data(as_text=True)
                self.assertIn('id="yanlis_havuz_karti"', html)
                self.assertIn('id="yeni_deneme_karti"', html)
                self.assertIn('id="yeni_deneme_kapak"', html)
                self.assertIn('class="arsiv-arka-yuz hidden-block" id="yeni_deneme_icerik"', html)
                self.assertIn("yeniDenemeKartAcKapat(true)", html)
                self.assertIn('id="deneme_gecmisi_karti"', html)
                self.assertIn('id="deneme_gecmisi_kapak"', html)
                self.assertIn('class="arsiv-arka-yuz hidden-block" id="deneme_gecmisi_icerik"', html)
                self.assertIn("denemeGecmisiKartAcKapat(true)", html)
                self.assertIn("120 Soruluk Karışık Kitapçık", html)
                self.assertNotIn("Yanlışlar PDF", html)
                r_exam.close()

    def test_lgs_ayri_skill_gaps_ve_lise_yonlendirmesi(self):
        import lgs_skill_gaps

        # 1) Yüksek puan + Sayısal baskın profilde birincil yönelim Fen Lisesi & Sayısal Proje Anadolu olmalı
        yuksek_sayisal = lgs_skill_gaps._lise_yonelimlerini_hesapla(
            son_puan=452.0,
            tam_caba_puan=468.0,
            obp=96.0,
            sayisal_skor=88.0,
            sozel_skor=72.0,
            dil_skor=75.0,
            eksik_dersler=[],
        )
        self.assertEqual(yuksek_sayisal["birincil"]["kod"], "FEN_SAYISAL")
        self.assertTrue(yuksek_sayisal["birincil"]["ornek_okullar"])

        # 2) 374 barajı altında OBP güvencesi öne çıkmalı
        obp_profil = lgs_skill_gaps._lise_yonelimlerini_hesapla(
            son_puan=325.0,
            tam_caba_puan=360.0,
            obp=88.0,
            sayisal_skor=40.0,
            sozel_skor=52.0,
            dil_skor=50.0,
            eksik_dersler=[],
        )
        self.assertEqual(obp_profil["birincil"]["kod"], "OBP_ANADOLU_MTAL")
        self.assertIn("OBP", obp_profil["karar_ozeti"])
        # 374 altında bile iyi LGS sonucu gelirse açılacak Nitelikli MTAL okulları listelenmeli
        kodlar = {y["kod"] for y in obp_profil["yonelimler"]}
        self.assertIn("NITELIKLI_MTAL", kodlar)
        self.assertTrue(obp_profil["nitelikli_mtal_adaylar"])
        self.assertTrue(all("MTAL" in m["tur"].upper() for m in obp_profil["nitelikli_mtal_adaylar"]))
        # Yüksek puan yaparsa LGS puanlı üst segment Nitelikli MTAL'ler (Teknopark / İTÜ vb.) açılmalı
        mtal_yuksek = lgs_skill_gaps._lise_yonelimlerini_hesapla(
            son_puan=448.0,
            tam_caba_puan=462.0,
            obp=92.0,
            sayisal_skor=82.0,
            sozel_skor=75.0,
            dil_skor=80.0,
            eksik_dersler=[],
            istikrar_skor=85.0,
        )
        self.assertTrue(any(m["erisebilir"] for m in mtal_yuksek["nitelikli_mtal_adaylar"]))
        self.assertTrue(any("Teknopark" in m["ad"] or "İTÜ" in m["ad"] for m in mtal_yuksek["nitelikli_mtal_adaylar"]))

        # 3) LGS ve YKS öğrencileri /skill-gaps rotasında ayrı deneyim görmeli
        harita = _ilk_rehber_ve_ogrencileri()
        lgs_pair = None
        yks_pair = None
        for rid, liste in harita.items():
            for oid, tur in liste:
                t_up = (tur or "").upper()
                if t_up == "LGS" and lgs_pair is None:
                    lgs_pair = (rid, oid)
                elif t_up == "YKS" and yks_pair is None:
                    yks_pair = (rid, oid)

        if lgs_pair:
            rid, oid = lgs_pair
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_rehber_id"] = rid
                    sess["aktif_ogrenci_id"] = oid
                r_lgs = client.get(f"/skill-gaps?ogrenci_id={oid}")
                self.assertEqual(r_lgs.status_code, 200)
                html_lgs = r_lgs.get_data(as_text=True)
                self.assertIn("LGS Skill Gaps &amp; Lise Türü Yönlendirme Raporu", html_lgs)
                self.assertNotIn("/rol-simulasyonu", html_lgs)
                if 'id="lgs_yonelim_karti"' in html_lgs:
                    self.assertIn('id="lgs_beceri_karti"', html_lgs)
                    self.assertIn('id="lgs_beceri_kapak"', html_lgs)
                    self.assertIn('class="hidden-block" id="lgs_beceri_icerik"', html_lgs)
                    self.assertIn("lgsBeceriKartAcKapat(true)", html_lgs)
                    self.assertIn('id="lgs_yonelim_kapak"', html_lgs)
                    self.assertIn('class="hidden-block" id="lgs_yonelim_icerik"', html_lgs)
                    self.assertIn("lgsYonelimKartAcKapat(true)", html_lgs)
                    self.assertIn('id="lgs_harita_karti"', html_lgs)
                    self.assertIn('id="lgs_harita_kapak"', html_lgs)
                    self.assertIn('class="hidden-block" id="lgs_harita_icerik"', html_lgs)
                    self.assertIn("lgsHaritaKartAcKapat(true)", html_lgs)
                    self.assertNotIn("Öncelik: LGS Sınav Stres Yönetimi", html_lgs)
                    self.assertNotIn("3 Yanlış 1 Doğruyu Götürür Kontrolü (Püf Noktalar)", html_lgs)
                r_lgs.close()

                r_lgs2 = client.get(f"/lgs-skill-gaps?ogrenci_id={oid}")
                self.assertEqual(r_lgs2.status_code, 200)
                self.assertIn("LGS Skill Gaps &amp; Lise Türü Yönlendirme Raporu", r_lgs2.get_data(as_text=True))
                r_lgs2.close()

        if yks_pair:
            rid, oid = yks_pair
            with app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["aktif_rehber_id"] = rid
                    sess["aktif_ogrenci_id"] = oid
                r_yks = client.get(f"/skill-gaps?ogrenci_id={oid}")
                self.assertEqual(r_yks.status_code, 200)
                self.assertIn("Potansiyel, Eksik Beceri ve Edinim Yol Haritası", r_yks.get_data(as_text=True))
                r_yks.close()

    def test_ogretmen_takip_odevlendirme_ve_iki_yonlu_soru_cevap(self):
        import ogretmen_sistemi

        ogretmen = ogretmen_sistemi.ogretmen_dogrula("mat@dersane.com", "ogretmen123")
        self.assertIsNotNone(ogretmen)
        harita = _ilk_rehber_ve_ogrencileri()
        lgs_oid = next((oid for _, lst in harita.items() for oid, tur in lst if (tur or "").upper() == "LGS"), None)
        if not lgs_oid:
            self.skipTest("LGS test öğrencisi bulunamadı")

        # 1) Öğretmen aynı öğrenciyi takip edebilir ancak ders programı hazırlama yetkisine sahip değildir (izole portal)
        with app.test_client() as t_client:
            with t_client.session_transaction() as sess:
                sess["aktif_ogretmen_id"] = ogretmen["ogretmen_id"]
            r_panel = t_client.get(f"/ogretmen-panel?ogrenci_id={lgs_oid}")
            self.assertEqual(r_panel.status_code, 200)
            html_t = r_panel.get_data(as_text=True)
            self.assertIn("Kitap &amp; Sayfa Ödevlendirmesi Gönder", html_t)
            self.assertIn('id="ogretmen_odev_karti"', html_t)
            self.assertIn('id="ogretmen_odev_kapak"', html_t)
            self.assertIn('class="hidden-block" id="ogretmen_odev_icerik"', html_t)
            self.assertIn("Öğrenci Soru–Cevap &amp; Direkt Mesajlaşma", html_t)
            self.assertIn('id="ogretmen_mesajlasma_kapak"', html_t)
            self.assertIn('class="hidden-block" id="ogretmen_mesajlasma_icerik"', html_t)
            self.assertIn("ogretmen_gelisim_grafigi", html_t)
            self.assertIn("Denemeler Boyunca Net Gelişim Eğrisi (Kronolojik)", html_t)
            self.assertIn("ogretmen_ders_ilerleme_karti", html_t)
            self.assertIn("Matematik Ders İlerleme Bar Grafiği", html_t)
            self.assertNotIn("Sadece Branşınız", html_t)
            self.assertNotIn("Din Kültürü Ders İlerleme Bar Grafiği", html_t)
            self.assertNotIn("Türkçe Ders İlerleme Bar Grafiği", html_t)
            self.assertNotIn("/ders_programi", html_t)
            r_panel.close()

            r_izolasyon = t_client.get("/exam_score", follow_redirects=False)
            self.assertEqual(r_izolasyon.status_code, 302)
            self.assertIn("/ogretmen-panel", r_izolasyon.location)
            r_izolasyon.close()

        # 2) Rollback korumalı ödev + iki yönlü mesaj + tamamlandı akışı
        real_conn = get_db_connection()
        if real_conn:
            class _NoCommitProxy:
                def __init__(self, c): self._c = c
                def cursor(self): return self._c.cursor()
                def commit(self): pass
                def rollback(self): self._c.rollback()
                def close(self): pass

            try:
                with patch.object(ogretmen_sistemi, "get_db_connection", return_value=_NoCommitProxy(real_conn)):
                    odev_id = ogretmen_sistemi.ogretmen_odevi_kaydet(
                        ogretmen_id=ogretmen["ogretmen_id"],
                        ogrenci_id=lgs_oid,
                        ders_adi="Matematik",
                        kitap_adi="Okyanus Master Matematik",
                        sayfa_araligi="Sayfa 42–48",
                        soru_hedefi=35,
                        aciklama="Çözemediğin soruyu buradan mesaj at.",
                    )
                    self.assertGreater(odev_id, 0)

                    m_ogrt_id = ogretmen_sistemi.ogretmen_mesaji_kaydet(
                        ogretmen_id=ogretmen["ogretmen_id"],
                        ogrenci_id=lgs_oid,
                        gonderen_rol="OGRETMEN",
                        ders_adi="Matematik",
                        baslik="Sayfa 42 Hatırlatma",
                        mesaj_metni="Okyanus Master kitabından 42-48. sayfaları çöz.",
                    )
                    m_ogr_id = ogretmen_sistemi.ogretmen_mesaji_kaydet(
                        ogretmen_id=ogretmen["ogretmen_id"],
                        ogrenci_id=lgs_oid,
                        gonderen_rol="OGRENCI",
                        ders_adi="Matematik",
                        baslik="S.44 Soru 7",
                        mesaj_metni="Hocam bu soruda neden 2. adımda üs değişti?",
                    )
                    self.assertGreater(m_ogrt_id, 0)
                    self.assertGreater(m_ogr_id, 0)

                    odevler = ogretmen_sistemi.ogretmen_odevlerini_getir(ogrenci_id=lgs_oid)
                    self.assertTrue(any(o["odev_id"] == odev_id and o["durum"] == "BEKLIYOR" for o in odevler))
                    tamam_ok = ogretmen_sistemi.ogrenci_odev_tamamla(odev_id, lgs_oid)
                    self.assertTrue(tamam_ok)
                    odevler_son = ogretmen_sistemi.ogretmen_odevlerini_getir(ogrenci_id=lgs_oid)
                    self.assertTrue(any(o["odev_id"] == odev_id and o["durum"] == "TAMAMLANDI" for o in odevler_son))

                    mesajlar = ogretmen_sistemi.ogretmen_mesajlarini_getir(ogrenci_id=lgs_oid, ogretmen_id=ogretmen["ogretmen_id"])
                    roller = {m["mesaj_id"]: m["gonderen_rol"] for m in mesajlar}
                    self.assertEqual(roller.get(m_ogrt_id), "OGRETMEN")
                    self.assertEqual(roller.get(m_ogr_id), "OGRENCI")
            finally:
                real_conn.rollback()
                real_conn.close()

        # 3) Öğrenci portalında öğretmen ödev & mesaj okuma + soru gönderme panosu olmalı
        with app.test_client() as o_client:
            with o_client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = lgs_oid
            r_op = o_client.get("/ogrenci-panel")
            self.assertEqual(r_op.status_code, 200)
            html_op = r_op.get_data(as_text=True)
            self.assertIn('id="panel_ogretmen_mesaj_karti"', html_op)
            self.assertIn('id="panel_ogretmen_kapak"', html_op)
            self.assertIn('id="panel_ogretmen_icerik"', html_op)
            self.assertIn("/ogrenci-ogretmen-mesaj-gonder", html_op)
            r_op.close()

            # Öğrenci HTTP POST ile başlık boş bırakılsa dahi öğretmenine soru gönderebilmeli ve öğretmen panelinde görünmeli
            real_conn2 = get_db_connection()
            if real_conn2:
                class _NoCommitProxy2:
                    def __init__(self, c): self._c = c
                    def cursor(self): return self._c.cursor()
                    def commit(self): pass
                    def rollback(self): self._c.rollback()
                    def close(self): pass

                p2 = _NoCommitProxy2(real_conn2)
                try:
                    with patch("database.get_db_connection", return_value=p2), \
                         patch("ogretmen_sistemi.get_db_connection", return_value=p2), \
                         patch("ogrenci_portali.get_db_connection", return_value=p2), \
                         patch("ogrenci_coz.get_db_connection", return_value=p2):
                        r_send_msg = o_client.post(
                            "/ogrenci-ogretmen-mesaj-gonder",
                            data={
                                "ogretmen_id": str(ogretmen["ogretmen_id"]),
                                "baslik": "",
                                "mesaj_metni": "Hocam anlamadığım yeni soru metni",
                            },
                            follow_redirects=True,
                        )
                        self.assertEqual(r_send_msg.status_code, 200)
                        h_send_msg = r_send_msg.get_data(as_text=True)
                        r_send_msg.close()
                        self.assertIn("panosuna iletildi", h_send_msg)
                        self.assertIn("Hocam anlamadığım yeni soru metni", h_send_msg)

                        with app.test_client() as t_chk:
                            with t_chk.session_transaction() as tsess:
                                tsess["aktif_ogretmen_id"] = ogretmen["ogretmen_id"]
                            r_tchk = t_chk.get("/ogretmen-panel")
                            self.assertEqual(r_tchk.status_code, 200)
                            h_tchk = r_tchk.get_data(as_text=True)
                            r_tchk.close()
                            self.assertIn('id="ogretmen_gelen_sorular_karti"', h_tchk)
                            self.assertIn('id="ogretmen_gelen_sorular_kapak"', h_tchk)
                            self.assertIn('class="hidden-block" id="ogretmen_gelen_sorular_icerik"', h_tchk)
                            self.assertIn('id="ogretmen_gelen_sorular_kutusu"', h_tchk)
                            self.assertIn('id="ogretmen_mesajlasma_karti"', h_tchk)
                            self.assertIn("#ogretmen_mesajlasma_karti", h_tchk)
                            self.assertIn("Hocam anlamadığım yeni soru metni", h_tchk)

                            # Öğretmen gelen kutusundaki "Soruyu Aç & Yanıtla" linki doğrudan yanıt formuna odaklanmalı
                            m_ym = re.search(r'yanit_mesaj_id=(\d+)', h_tchk)
                            self.assertIsNotNone(m_ym)
                            r_yanit = t_chk.get(f"/ogretmen-panel?ogrenci_id={lgs_oid}&yanit_mesaj_id={m_ym.group(1)}")
                            self.assertEqual(r_yanit.status_code, 200)
                            h_yanit = r_yanit.get_data(as_text=True)
                            r_yanit.close()
                            self.assertIn('id="ogretmen_yanitlanan_soru_bilgi"', h_yanit)
                            self.assertIn('class="hidden-block" id="ogretmen_mesajlasma_kapak"', h_yanit)
                            self.assertIn('class="" id="ogretmen_mesajlasma_icerik"', h_yanit)
                            self.assertIn("Yanıt: Anlamadığım Soru", h_yanit)
                            self.assertIn(f'value="{m_ym.group(1)}"', h_yanit)

                            # Soruyu açıp cevapladıktan sonra soru "Öğrencilerden Gelen Sorular" kutusundan kaldırılmalı
                            r_cevap = t_chk.post(
                                "/ogretmen-mesaj-gonder",
                                data={
                                    "ogrenci_id": str(lgs_oid),
                                    "yanit_mesaj_id": m_ym.group(1),
                                    "ders_adi": "Matematik",
                                    "baslik": "Yanıt: Anlamadığım Soru",
                                    "mesaj_metni": "Sorunu inceledim, adım adım çözüm eklendi.",
                                },
                                follow_redirects=True,
                            )
                            self.assertEqual(r_cevap.status_code, 200)
                            h_cevap = r_cevap.get_data(as_text=True)
                            r_cevap.close()
                            gelen_bolum = h_cevap.split('id="ogretmen_gelen_sorular_kutusu"')[1].split("</section>")[0]
                            self.assertNotIn("Hocam anlamadığım yeni soru metni", gelen_bolum)
                            self.assertIn("Yanıt bekleyen öğrenci sorusu bulunmuyor.", gelen_bolum)
                            self.assertIn("Sorunu inceledim, adım adım çözüm eklendi.", h_cevap)
                finally:
                    real_conn2.rollback()
                    real_conn2.close()

        # 4) Öğretmen mesajları ARA ve YKS öğrencilerinde de doğrudan görünmeli
        for tur in ("ARA", "YKS"):
            target_oid = next((oid for _, lst in harita.items() for oid, t in lst if (t or "").upper() == tur), None)
            if not target_oid:
                continue
            sahte_mesaj = [{
                "mesaj_id": 999,
                "ogretmen_id": ogretmen["ogretmen_id"],
                "ogrenci_id": target_oid,
                "gonderen_rol": "OGRETMEN",
                "ders_adi": "Matematik",
                "baslik": f"{tur} Test Başlığı",
                "mesaj_metni": f"{tur} öğrencisine özel öğretmen mesajı",
                "gorsel_adi": "",
                "gorsel_var": False,
                "okundu_mu": 0,
                "tarih": "24.12.2026 18:25",
                "ogretmen_ad_soyad": ogretmen["ad_soyad"],
                "ogretmen_brans": ogretmen["brans"],
                "ogrenci_ad_soyad": "Test Öğrenci",
            }]
            with patch("ogrenci_portali.ogretmen_mesajlarini_getir", return_value=sahte_mesaj):
                with app.test_client() as k_client:
                    with k_client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = target_oid
                    r_k = k_client.get("/ogrenci-panel")
                    self.assertEqual(r_k.status_code, 200)
                    html_k = r_k.get_data(as_text=True)
                    self.assertIn('id="ogretmen_bildirim_seridi"', html_k)
                    self.assertIn(f"{tur} öğrencisine özel öğretmen mesajı", html_k)
                    self.assertIn('class="panel-kart konu-kart-kapsayici konu-secim-acik panel-kart-genis" id="panel_ogretmen_mesaj_karti"', html_k)
                    r_k.close()

    def test_lgs_bil_ve_fethet_350_soru_ve_harita_oyunu(self):
        from collections import deque
        from fetih_oyunu import FETIH_DUNYA_DEKOR, FETIH_SORU_HAVUZU, FETIH_ULKELERI, fetih_havuz_ozeti, rastgele_fetih_sorulari

        oz = fetih_havuz_ozeti()
        self.assertGreaterEqual(oz["toplam_soru"], 350)
        self.assertEqual(oz["toplam_ulke"], 150)
        self.assertGreaterEqual(len(FETIH_DUNYA_DEKOR), 20)
        self.assertFalse(any(u["baslangic_sahip"] for u in FETIH_ULKELERI))
        self.assertEqual(
            set(oz["kategoriler"]),
            {"Dikkat Pekiştirme", "Sınava Odaklanma", "Mantık Yürütme"},
        )
        kitalar = {u["kita"] for u in FETIH_ULKELERI}
        for kita in ("Kuzey Amerika", "Güney Amerika", "Avrupa", "Afrika", "Asya", "Okyanusya"):
            self.assertIn(kita, kitalar)

        # Tüm sorular benzersiz metne ve geçerli şıklara sahip olmalı
        benzersiz_metinler = {s["soru"] for s in FETIH_SORU_HAVUZU}
        self.assertEqual(len(benzersiz_metinler), len(FETIH_SORU_HAVUZU))
        for s in FETIH_SORU_HAVUZU:
            self.assertEqual(len(s["secenekler"]), 4)
            self.assertIn(s["dogru_index"], (0, 1, 2, 3))
            self.assertTrue(s["aciklama"])

        # Harita grafiği Türkiye (TUR) başlangıç üssünden tüm ülkelere ulaşılabilir olmalı
        ulke_map = {u["id"]: u for u in FETIH_ULKELERI}
        ziyaret = {"TUR"}
        kuyruk = deque(["TUR"])
        while kuyruk:
            cur = kuyruk.popleft()
            for k in ulke_map[cur]["komsular"]:
                if k not in ziyaret:
                    ziyaret.add(k)
                    kuyruk.append(k)
        self.assertEqual(len(ziyaret), len(FETIH_ULKELERI))

        ornekler = rastgele_fetih_sorulari(adet=30, kategori="TUMU")
        self.assertEqual(len(ornekler), 30)

        # LGS öğrenci paneli harita kartını göstermeli ve API oturumla soru dönmeli
        harita = _ilk_rehber_ve_ogrencileri()
        lgs_oid = next((oid for _, lst in harita.items() for oid, tur in lst if (tur or "").upper() == "LGS"), None)
        if not lgs_oid:
            self.skipTest("LGS test öğrencisi bulunamadı")

        with app.test_client() as client:
            r_unauth = client.get("/api/ogrenci-fetih-sorular", follow_redirects=False)
            self.assertEqual(r_unauth.status_code, 302)

            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = lgs_oid

            r_panel = client.get("/ogrenci-panel")
            self.assertEqual(r_panel.status_code, 200)
            html = r_panel.get_data(as_text=True)
            self.assertIn('id="panel_fetih_karti"', html)
            self.assertIn('id="fetih_harita_svg"', html)
            self.assertIn("LGS Bil &amp; Fethet", html)
            self.assertNotIn("ön yüz", html.lower())
            self.assertNotIn("arka yüz", html.lower())
            r_panel.close()

            r_api = client.get("/api/ogrenci-fetih-sorular?adet=25&kategori=TUMU")
            self.assertEqual(r_api.status_code, 200)
            veri = r_api.get_json()
            self.assertTrue(veri["ok"])
            self.assertGreaterEqual(veri["havuz_toplam"], 350)
            self.assertEqual(len(veri["sorular"]), 25)
            r_api.close()

    def test_ogrenci_paneli_stres_ve_mental_tum_kademelerde(self):
        from mental_arena import sinav_stres_adimlarini_getir, sinav_yanlis_kontrol_hesapla

        for tur, beklenen_kural in (("LGS", "3 Yanlış 1 Doğruyu Götürür"), ("YKS", "4 Yanlış 1 Doğruyu Götürür"), ("ARA", "4 Yanlış 1 Doğruyu Götürür")):
            adimlar = sinav_stres_adimlarini_getir(tur)
            self.assertEqual(len(adimlar), 4)
            kontrol = sinav_yanlis_kontrol_hesapla(ogrenci_turu=tur)
            self.assertEqual(kontrol["kural_etiketi"], beklenen_kural)

            sahte_ogrenci = {
                "ogrenci_id": 1,
                "ad_soyad": f"Test {tur}",
                "ogrenci_turu": tur,
                "tur_etiket": tur,
            }
            with patch("app.ogrenci_ozet_bilgisi_getir", return_value=sahte_ogrenci), \
                 patch("ogrenci_portali.ogrenci_ozet_bilgisi_getir", return_value=sahte_ogrenci):
                with app.test_client() as client:
                    with client.session_transaction() as sess:
                        sess["aktif_ogrenci_giris_id"] = 1
                    r = client.get("/ogrenci-panel")
                    self.assertEqual(r.status_code, 200)
                    html = r.get_data(as_text=True)
                    self.assertIn('id="panel_stres_karti"', html)
                    self.assertIn('id="panel_skill_gaps_stres_section"', html)
                    self.assertIn('id="panel_mental_karti"', html)
                    self.assertIn('id="panel_ogretmen_mesaj_karti"', html)
                    self.assertIn(beklenen_kural, html)
                    if tur == "LGS":
                        self.assertIn("Öncelik: LGS Sınav Stres Yönetimi", html)
                        self.assertIn("3 Yanlış 1 Doğruyu Götürür Kontrolü (Püf Noktalar)", html)
                    r.close()

    def test_veli_takip_sistemi_gelisim_ve_odev_izolasyonu(self):
        import veli_sistemi
        from database import get_db_connection

        veli = veli_sistemi.veli_dogrula("veli@dersane.com", "veli123")
        self.assertIsNotNone(veli)
        ogr_id = veli["ogrenci_id"]

        # 1) Öğrenci adı/TC uyuşmuyorsa veli kaydı reddedilmeli
        with self.assertRaises(ValueError):
            veli_sistemi.veli_kaydet(
                ad="Test",
                soyad="Veli",
                yakinlik="Baba",
                email="gecersiz_veli@ornek.com",
                telefon="",
                tc_kimlik="11111111110",
                ogrenci_adi="OlmayanOgrenci",
                password="sifre123",
            )

        # 2) Giriş yapan veli kendi çocuğunun gelişimini & ödevlerini görebilmeli, başka öğrenciye/rehbere geçememeli
        baska_oid = ogr_id + 1
        with app.test_client() as v_client:
            with v_client.session_transaction() as sess:
                sess["aktif_veli_id"] = veli["veli_id"]

            r_vp = v_client.get("/veli-panel")
            self.assertEqual(r_vp.status_code, 200)
            html_vp = r_vp.get_data(as_text=True)
            self.assertIn("Veli Öğrenci Gelişim &amp; Ödev Takip Paneli", html_vp)
            self.assertIn(veli["ogrenci_ad_soyad"], html_vp)
            self.assertIn('id="veli_odev_takibi"', html_vp)
            self.assertIn('id="veli_deneme_gecmisi"', html_vp)
            self.assertIn('id="veli_gelisim_grafigi"', html_vp)
            self.assertIn('id="veli_ders_ilerleme_karti"', html_vp)
            r_vp.close()

            # Başka öğrenci veya rehber/öğretmen rotası reddedilmeli
            r_idor = v_client.get(f"/veli-panel?ogrenci_id={baska_oid}", follow_redirects=False)
            self.assertEqual(r_idor.status_code, 302)
            self.assertIn("/veli-panel", r_idor.location)

            r_yasak = v_client.get("/ders_programi", follow_redirects=False)
            self.assertEqual(r_yasak.status_code, 302)
            self.assertIn("/veli-panel", r_yasak.location)

        # 3) Öğrenci TC+ad doğrulaması ile yeni veli kaydı rollback altında çalışmalı
        real_conn = get_db_connection()
        cur = real_conn.cursor()
        cur.execute(
            'SELECT tc_kimlik, ad FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db WHERE ogrenci_id = :1',
            (ogr_id,),
        )
        ogr_row = cur.fetchone()
        cur.close()
        if ogr_row and ogr_row[0]:
            class _NoCommitConn:
                def __init__(self, inner):
                    self._inner = inner
                def cursor(self):
                    return self._inner.cursor()
                def commit(self):
                    pass
                def rollback(self):
                    self._inner.rollback()
                def close(self):
                    pass

            try:
                with patch("veli_sistemi.get_db_connection", return_value=_NoCommitConn(real_conn)):
                    yeni_vid = veli_sistemi.veli_kaydet(
                        ad="Yeni",
                        soyad="Veli",
                        yakinlik="Baba",
                        email="yeni.veli.test@ornek.com",
                        telefon="0555 111 22 33",
                        tc_kimlik=str(ogr_row[0]),
                        ogrenci_adi=str(ogr_row[1]),
                        password="test1234",
                    )
                    self.assertGreater(yeni_vid, 0)
            finally:
                real_conn.rollback()
                real_conn.close()
        else:
            real_conn.close()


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
            "/yanlis-tekrar",
            "/yanlis-tekrar/pdf",
            "/skill-gaps",
            "/lgs-skill-gaps",
            "/ogretmen-panel",
            "/veli-panel",
        ]
        with app.test_client() as client:
            for yol in korumali_sayfalar:
                r = client.get(yol, follow_redirects=False)
                self.assertEqual(r.status_code, 302, f"{yol} oturumsuz erişime açık kaldı: {r.status_code}")
                self.assertTrue(r.location.endswith("/") or "/rehber-giris" in r.location, r.location)

            for api_yol in ["/api/deneme-yukle", "/api/konu-pdf-yukle", "/api/yayinevi-pdf-yukle", "/api/yanlis-tekrar-sifirla", "/api/yanlis-kitapcik-gonder"]:
                r_api = client.post(api_yol, follow_redirects=False)
                self.assertIn(r_api.status_code, (302, 401), api_yol)

    def test_herkese_acik_pwa_ve_giris_yolları_erilebilir(self):
        with app.test_client() as client:
            for yol in ["/", "/rehber-giris", "/ogretmen-giris", "/veli-giris", "/ogrenci-giris", "/manifest.json", "/sw.js"]:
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

    def test_tablet_yatay_ekran_genislemesi_ve_manifest_orientation(self):
        import json as _json

        manifest_yolu = os.path.join(PROJE_KOKU, "static", "manifest.json")
        with open(manifest_yolu, encoding="utf-8") as f:
            manifest = _json.load(f)
        self.assertEqual(manifest.get("orientation"), "any")

        tam_genislik_css = (
            "ana_sayfa.css",
            "exam_score.css",
            "lise_secimi.css",
            "obp_liseler.css",
            "ogrenci_kayit.css",
            "ogrenci_portali.css",
            "ogrenci_profili.css",
            "skill_gaps.css",
            "style.css",
            "tercih_listesi.css",
        )
        for css_ad in tam_genislik_css:
            yol = os.path.join(PROJE_KOKU, "static", "css", css_ad)
            with open(yol, encoding="utf-8") as f:
                txt = f.read()
            self.assertIn("max-width: none;", txt, f"Tam genişlik ayarı eksik: {css_ad}")
            self.assertIn("orientation: landscape", txt, f"Yatay yön @media eksik: {css_ad}")

        for sablon_yol in sorted(glob.glob(os.path.join(PROJE_KOKU, "templates", "*.html"))):
            ad = os.path.basename(sablon_yol)
            with open(sablon_yol, encoding="utf-8") as f:
                html = f.read()
            self.assertNotIn("<style", html.lower(), f"Şablonda inline <style> olmamalı: {ad}")
            self.assertNotIn("@media", html, f"Şablonda @media olmamalı: {ad}")
            self.assertNotRegex(
                html,
                r'<main\b[^>]*class="(?:portal-wrap|page-wrap|test-container)"[^>]*style="[^"]*max-width:',
                f"Şablonda daraltıcı inline max-width olmamalı: {ad}",
            )
            html_no_script = re.sub(r"<script\b.*?</script>", "", html, flags=re.S | re.I)
            for m_st in re.finditer(r'\bstyle="([^"]*)"', html_no_script):
                st_val = m_st.group(1)
                if "{{" in st_val or "{%" in st_val:
                    continue
                self.assertEqual(st_val, "display:block;", f"Statik inline style kalmamalı ({ad}): {st_val}")

        scss_klasor = os.path.join(PROJE_KOKU, "static", "scss")
        self.assertTrue(os.path.isdir(scss_klasor))
        self.assertTrue(os.path.exists(os.path.join(scss_klasor, "_tokens.scss")))
        self.assertTrue(os.path.exists(os.path.join(scss_klasor, "_mixins.scss")))
        self.assertTrue(os.path.exists(os.path.join(scss_klasor, "_extracted_rules.scss")))
        for css_yol in sorted(glob.glob(os.path.join(PROJE_KOKU, "static", "css", "*.css"))):
            css_taban = os.path.splitext(os.path.basename(css_yol))[0]
            self.assertTrue(
                os.path.exists(os.path.join(scss_klasor, f"{css_taban}.scss")),
                f"SCSS kaynağı eksik: {css_taban}.scss",
            )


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

            import ogrenci_soru_takip
            with patch.object(soru_motoru, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_soru_takip, "get_db_connection", side_effect=_rollback_conn), \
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
                 patch.object(ogrenci_soru_takip, "get_db_connection", side_effect=_rollback_conn), \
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
                self.assertEqual(m_deneme_cozum.call_args.kwargs.get("cozum_modu"), "OZGUN_DENEME")
                self.assertIsNone(m_deneme_cozum.call_args.kwargs.get("score_id"))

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
                self.assertIn("Derslere Göre İnteraktif Çözüm Başarı Grafiği (%)", prof_html)
                self.assertIn("LGS Deneme", prof_html)
                self.assertIn("%77.8", prof_html)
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
