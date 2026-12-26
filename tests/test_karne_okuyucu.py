import io
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app import app
from database import get_db_connection
import fonk
import karne_okuyucu
from konu_icerik import _saf_python_basit_pdf
import ogrenci_portali
import ogrenci_coz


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
    conn = get_db_connection()
    return _RollbackConnProxy(conn) if conn else None


def _ilk_ogrenci_ve_rehber(tur: str | None = None):
    conn = get_db_connection()
    if not conn:
        return None
    cur = None
    try:
        cur = conn.cursor()
        if tur:
            cur.execute(
                """
                SELECT ogrenci_id, rehber_id, NVL(ogrenci_turu, 'LGS')
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE rehber_id IS NOT NULL AND UPPER(NVL(ogrenci_turu, 'LGS')) = :1
                ORDER BY ogrenci_id ASC
                FETCH FIRST 1 ROWS ONLY
                """,
                (tur.upper(),),
            )
        else:
            cur.execute(
                """
                SELECT ogrenci_id, rehber_id, NVL(ogrenci_turu, 'LGS')
                FROM "C##CAREER_PLANNING_ASSISTANT".ogrenci_user_db
                WHERE rehber_id IS NOT NULL
                ORDER BY ogrenci_id ASC
                FETCH FIRST 1 ROWS ONLY
                """
            )
        row = cur.fetchone()
        if not row:
            return None
        return {"ogrenci_id": int(row[0]), "rehber_id": int(row[1]), "ogrenci_turu": str(row[2]).upper()}
    except Exception:
        return None
    finally:
        if cur:
            cur.close()
        conn.close()


def _pdf_den_gorsel_bytes_uret(satirlar: list[str], bicim: str = "png", koyu_mod: bool = False) -> bytes:
    """Test için PDF satırlarından gerçek PNG/JPG/JPEG/WEBP ekran görüntüsü üretir."""
    pdf_bytes = _saf_python_basit_pdf(satirlar)
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_yolu = os.path.join(tmpdir, "karne.pdf")
        with open(pdf_yolu, "wb") as f:
            f.write(pdf_bytes)
        subprocess.run(
            ["pdftoppm", "-png", "-r", "180", pdf_yolu, os.path.join(tmpdir, "page")],
            check=True,
            capture_output=True,
        )
        png_yolu = os.path.join(tmpdir, "page-1.png")
        if bicim == "png" and not koyu_mod:
            with open(png_yolu, "rb") as f:
                return f.read()

        cikti_yolu = os.path.join(tmpdir, f"karne.{bicim}")
        vf = "negate" if koyu_mod else "null"
        subprocess.run(
            ["ffmpeg", "-y", "-i", png_yolu, "-vf", vf, cikti_yolu],
            check=True,
            capture_output=True,
        )
        with open(cikti_yolu, "rb") as f:
            return f.read()


class TestKarneOkuyucuBirimVeOCR(unittest.TestCase):
    """Gerçek PDF, PNG, JPG, JPEG, WEBP ve koyu-tema ekran görüntüleri üzerinde OCR doğrulama testleri."""

    LGS_SATIRLAR = [
        "OZDEBIR TURKIYE GENELI LGS DENEME - 4",
        "Ogrenci: Zeynep Kaya | Sinav Yili: 2026",
        "LGS Puani: 448.60 | Yuzdelik Dilim: %2.85",
        "Ders Adi            Soru  Dogru  Yanlis  Bos   Net    Basari",
        "Turkce               20    18      1      1   17.67   %88.35",
        "Matematik            20    15      3      2   14.00   %70.00",
        "Fen Bilimleri        20    17      2      1   16.33   %81.65",
        "T.C. Inkilap Tar.    10     9      1      0    8.67   %86.70",
        "Din Kulturu          10     9      0      1    9.00   %90.00",
        "Yabanci Dil          10     8      1      1    7.67   %76.70",
        "Konu Analizi",
        "Matematik | Uslu Ifadeler | 2Y 1B",
        "Fen Bilimleri | Kalitim | 2Y",
    ]

    def test_dijital_pdf_lgs_karne_cozumleme(self):
        pdf_bytes = _saf_python_basit_pdf(self.LGS_SATIRLAR)
        sonuc = karne_okuyucu.karne_cozumle(dosya_bytes=pdf_bytes, dosya_adi="ozdebir_lgs4.pdf")
        self.assertEqual(sonuc["okuma_yontemi"], "PDF Metin")
        self.assertEqual(sonuc["sinav_turu"], "LGS")
        self.assertIn("OZDEBIR", sonuc["deneme_adi"].upper())
        self.assertAlmostEqual(sonuc["puan"], 448.60, places=1)
        self.assertAlmostEqual(sonuc["yuzdelik_dilim"], 2.85, places=1)

        dersler = sonuc["ders_prefix_dy"]
        self.assertEqual(dersler["lgs_turkce"]["d"], 18.0)
        self.assertEqual(dersler["lgs_turkce"]["y"], 1.0)
        self.assertEqual(dersler["lgs_turkce"]["b"], 1.0)
        self.assertEqual(dersler["lgs_mat"]["d"], 15.0)
        self.assertEqual(dersler["lgs_mat"]["y"], 3.0)
        self.assertEqual(dersler["lgs_fen"]["d"], 17.0)
        self.assertEqual(dersler["lgs_inkilap"]["d"], 9.0)
        self.assertEqual(dersler["lgs_din"]["d"], 9.0)
        self.assertEqual(dersler["lgs_yabanci"]["d"], 8.0)
        self.assertAlmostEqual(sonuc["lgs_net"], 73.34, places=1)
        self.assertGreaterEqual(len(sonuc["konu_sonuclari"]), 2)

    def test_png_jpg_webp_ekran_goruntusu_ocr_cozumleme(self):
        for bicim in ("png", "jpg", "webp"):
            img_bytes = _pdf_den_gorsel_bytes_uret(self.LGS_SATIRLAR, bicim=bicim)
            sonuc = karne_okuyucu.karne_cozumle(dosya_bytes=img_bytes, dosya_adi=f"karne_ss.{bicim}")
            self.assertEqual(sonuc["okuma_yontemi"], "OCR (Görsel)")
            self.assertEqual(sonuc["sinav_turu"], "LGS")
            dersler = sonuc["ders_prefix_dy"]
            self.assertEqual(dersler["lgs_turkce"]["d"], 18.0, f"{bicim} Turkce D")
            self.assertEqual(dersler["lgs_mat"]["d"], 15.0, f"{bicim} Mat D")
            self.assertEqual(dersler["lgs_fen"]["d"], 17.0, f"{bicim} Fen D")
            self.assertEqual(dersler["lgs_din"]["d"], 9.0, f"{bicim} Din D")
            self.assertEqual(dersler["lgs_yabanci"]["d"], 8.0, f"{bicim} Yabanci Dil D")
            self.assertAlmostEqual(sonuc["puan"], 448.60, places=1)
            self.assertAlmostEqual(sonuc["yuzdelik_dilim"], 2.85, places=1)

    def test_koyu_mod_ekran_goruntusu_ocr(self):
        dark_png = _pdf_den_gorsel_bytes_uret(self.LGS_SATIRLAR, bicim="png", koyu_mod=True)
        sonuc = karne_okuyucu.karne_cozumle(dosya_bytes=dark_png, dosya_adi="koyu_mod_ss.png")
        self.assertEqual(sonuc["sinav_turu"], "LGS")
        self.assertGreaterEqual(len(sonuc["ders_prefix_dy"]), 4)
        self.assertEqual(sonuc["ders_prefix_dy"]["lgs_mat"]["d"], 15.0)

    def test_taranmis_gorsel_pdf_ocr_fallback(self):
        """Metin katmanı olmayan (sadece görüntü içeren) taranmış PDF'te pdftoppm + OCR devralmalı."""
        jpg_bytes = _pdf_den_gorsel_bytes_uret(self.LGS_SATIRLAR, bicim="jpg")
        # Saf Python ile yalnızca JPEG görüntüsü içeren (metinsiz) PDF oluştur
        # 1653x2339 (pdftoppm 180 DPI A4 boyutu yaklaşık 1240x1754; gerçek JPEG SOF0'dan oku)
        w, h = 1240, 1754
        idx = 2
        while idx < len(jpg_bytes) - 9:
            if jpg_bytes[idx] == 0xFF and jpg_bytes[idx + 1] in (0xC0, 0xC2):
                h = int.from_bytes(jpg_bytes[idx + 5 : idx + 7], "big")
                w = int.from_bytes(jpg_bytes[idx + 7 : idx + 9], "big")
                break
            if jpg_bytes[idx] == 0xFF and jpg_bytes[idx + 1] not in (0xD8, 0xD9, 0x00):
                seg_len = int.from_bytes(jpg_bytes[idx + 2 : idx + 4], "big")
                idx += 2 + seg_len
            else:
                idx += 1

        content = f"q 595 0 0 842 0 0 cm /Im0 Do Q\n".encode("ascii")
        objs = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >> endobj\n",
            (
                f"4 0 obj << /Type /XObject /Subtype /Image /Width {w} /Height {h} "
                f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpg_bytes)} >>\nstream\n"
            ).encode("ascii") + jpg_bytes + b"\nendstream endobj\n",
            f"5 0 obj << /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"endstream endobj\n",
        ]
        pdf_buf = bytearray(b"%PDF-1.4\n")
        offsets = []
        for obj in objs:
            offsets.append(len(pdf_buf))
            pdf_buf.extend(obj)
        xref_pos = len(pdf_buf)
        pdf_buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
        for off in offsets:
            pdf_buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        pdf_buf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))

        sonuc = karne_okuyucu.karne_cozumle(dosya_bytes=bytes(pdf_buf), dosya_adi="taranmis_karne.pdf")
        self.assertEqual(sonuc["okuma_yontemi"], "OCR (Taranmış PDF)")
        self.assertEqual(sonuc["sinav_turu"], "LGS")
        self.assertEqual(sonuc["ders_prefix_dy"]["lgs_turkce"]["d"], 18.0)
        self.assertEqual(sonuc["ders_prefix_dy"]["lgs_mat"]["d"], 15.0)

    def test_tyt_toplu_sosyal_fen_dagitimi(self):
        metin = """
        LIMIT YAYINLARI TYT - 5 (2026)
        TYT Puani: 378.15 | Yuzdelik Dilim: %12.40
        Turkce           40   30   6   4   28.50
        Sosyal Bilimler  20   16   4   0   15.00
        Temel Matematik  40   24   4  12   23.00
        Fen Bilimleri    20   14   2   4   13.50
        """
        sonuc = karne_okuyucu.karne_cozumle(ham_metin=metin)
        self.assertEqual(sonuc["sinav_turu"], "TYT")
        self.assertEqual(sonuc["ders_prefix_dy"]["tyt_turkce"]["d"], 30.0)
        self.assertEqual(sonuc["ders_prefix_dy"]["tyt_mat"]["d"], 24.0)
        self.assertIn("tyt_tarih", sonuc["ders_prefix_dy"])
        self.assertIn("tyt_fizik", sonuc["ders_prefix_dy"])
        self.assertAlmostEqual(sonuc["tyt_net"], 80.0, places=1)

    def test_tireli_ve_sifirli_hucreler_isleyen_zeka_benzeri_lgs_karne(self):
        """
        İşleyen Zeka / K12Net karnelerinde Yanlış veya Boş=0 olduğunda '-' ya da boş bırakılan
        sütunlar, iki satırlı T.C. İnkılap başlığı ve TOPLAM satırı doğru çözülmeli.
        """
        metin = """
        Sinav Adi: ISLEYEN ZEKA GI LGS-1 (2026)
        LGS Puani: 392.40 | Yuzdelik Dilim: %11.20
        Dersler               Soru   Dogru   Yanlis   Bos     Net
        Turkce                 20     16       3       1     15.00
        Matematik              20     20       -       -     20.00
        Fen Bilimleri          20     14       6       -     12.00
        T.C. Ink. Tar. ve
        Ataturkculuk           10     10                     10.00
        Din Kulturu            10      9       -       1      9.00
        Yabanci Dil            10      8               2      8.00
        TOPLAM                 90     77       9       4     74.00
        """
        sonuc = karne_okuyucu.karne_cozumle(ham_metin=metin)
        self.assertEqual(sonuc["sinav_turu"], "LGS")
        d = sonuc["ders_prefix_dy"]
        self.assertEqual((d["lgs_turkce"]["d"], d["lgs_turkce"]["y"], d["lgs_turkce"]["b"]), (16.0, 3.0, 1.0))
        self.assertEqual((d["lgs_mat"]["d"], d["lgs_mat"]["y"], d["lgs_mat"]["b"]), (20.0, 0.0, 0.0))
        self.assertEqual((d["lgs_fen"]["d"], d["lgs_fen"]["y"], d["lgs_fen"]["b"]), (14.0, 6.0, 0.0))
        self.assertEqual((d["lgs_inkilap"]["d"], d["lgs_inkilap"]["y"], d["lgs_inkilap"]["b"]), (10.0, 0.0, 0.0))
        self.assertEqual((d["lgs_din"]["d"], d["lgs_din"]["y"], d["lgs_din"]["b"]), (9.0, 0.0, 1.0))
        self.assertEqual((d["lgs_yabanci"]["d"], d["lgs_yabanci"]["y"], d["lgs_yabanci"]["b"]), (8.0, 0.0, 2.0))
        self.assertAlmostEqual(sonuc["lgs_net"], 74.0, places=2)
        self.assertEqual(sonuc["toplam_soru"], 90)
        self.assertFalse(any("TOPLAM net" in u for u in sonuc["uyarilar"]))

    def test_yan_yana_sutun_ve_toplam_uyumsuzluk_uyarisi(self):
        metin = """
        ISLEYEN ZEKA HAZIRBULUNUSLUK-1
        Turkce 20 11 7 2 8.67        T.C. Ink. Tar. 10 8 1 1 7.67
        Matematik 20 3 3 14 2.00     Din Kulturu 10 7 2 1 6.33
        Fen Bilimleri 20 7 7 6 4.67  Yabanci Dil 10 3 2 5 2.33
        TOPLAM 90 39 22 29 31.67
        """
        sonuc = karne_okuyucu.karne_cozumle(ham_metin=metin)
        d = sonuc["ders_prefix_dy"]
        self.assertEqual(len(d), 6)
        self.assertEqual(d["lgs_inkilap"]["d"], 8.0)
        self.assertEqual(d["lgs_din"]["d"], 7.0)
        self.assertEqual(d["lgs_yabanci"]["d"], 3.0)
        self.assertAlmostEqual(sonuc["lgs_net"], 31.67, places=2)

    def test_sutun_konumu_ve_tamamen_bos_sifir_ders_cozumleme(self):
        """Başlık karakter hizalaması ve 0D/0Y/20B (tümü boş) ders satırı doğru çözülmeli."""
        satirlar_raw = [
            "Sınav Adı AV PREMİUM TG LGS-2",
            "LGS Puanı: 286.37",
            "Ders Adı             Soru   Doğru   Yanlış   Boş     Net",
            "Türkçe                20      7       13      -     2,67",
            "Matematik             20                      20    0,00",
            "Fen Bilimleri         20     11        9      -     8,00",
            "T.C. İnkılap Tarihi   10      8        1      1     7,67",
            "Din Kültürü           10      8        1      1     7,67",
            "Yabancı Dil           10      7        3      -     6,00",
        ]
        satirlar = [{"text": ln.strip(), "raw_text": ln, "words": []} for ln in satirlar_raw]
        sonuc, _ = karne_okuyucu._satirlardan_karne_sonucuna_donustur(
            satirlar=satirlar,
            metin="\n".join(satirlar_raw),
            okuma_yontemi="PDF Metin",
        )
        d = sonuc["ders_prefix_dy"]
        self.assertEqual((d["lgs_mat"]["d"], d["lgs_mat"]["y"], d["lgs_mat"]["b"]), (0.0, 0.0, 20.0))
        self.assertEqual((d["lgs_turkce"]["d"], d["lgs_turkce"]["y"], d["lgs_turkce"]["b"]), (7.0, 13.0, 0.0))
        self.assertAlmostEqual(sonuc["lgs_net"], 32.01, places=2)

        # Kalite puanı: PDF karnedeki puanla (320.52) aşırı çelişen OCR (73.0 net -> ~422 puan) kazanamamalı
        kotu_ocr = {"sinav_turu": "LGS", "total_net": 73.0, "ders_prefix_dy": d, "_puan_karneden": None}
        pdf_sonuc = {"sinav_turu": "LGS", "total_net": 40.0, "ders_prefix_dy": d, "_puan_karneden": 320.52}
        self.assertGreater(
            karne_okuyucu._karne_kalite_puani(pdf_sonuc, None, 320.52),
            karne_okuyucu._karne_kalite_puani(kotu_ocr, None, 320.52),
        )

    def test_hazirbulunusluk_8_sinif_sosyal_bilgiler_ve_oturum_cozumleme(self):
        """8. Sınıf Hazırbulunuşluk karnesinde Sosyal Bilgiler/1. Oturum/Sözel Bölüm Tarih olarak doğru okunmalı."""
        metin = """
        8. SINIF HAZIRBULUNUŞLUK SINAVI (TARAMA DEĞERLENDİRME)
        1. Oturum (Sözel)
        Ders Adı          Soru  Doğru  Yanlış  Boş   Net
        Türkçe             20    15     4       1    13,67
        Sosyal Bilgiler    10     7     2
        Din Kültürü        10     8     1       1     7,67
        Yabancı Dil        10     6     3       1     5,00
        Sözel Bölüm        50    36    10       4    32,67
        2. Oturum (Sayısal)
        Matematik          20    11     3       6    10,00
        Fen Bilimleri      20    14     4       2    12,67
        """
        sonuc = karne_okuyucu.karne_cozumle(ham_metin=metin)
        self.assertEqual(sonuc["sinav_turu"], "LGS")
        d = sonuc["ders_prefix_dy"]
        self.assertEqual(len(d), 6)
        self.assertEqual((d["lgs_inkilap"]["d"], d["lgs_inkilap"]["y"], d["lgs_inkilap"]["b"]), (7.0, 2.0, 1.0))
        self.assertAlmostEqual(d["lgs_inkilap"]["net"], 6.33, places=2)
        self.assertEqual(d["lgs_mat"]["d"], 11.0)
        self.assertEqual(d["lgs_fen"]["d"], 14.0)

        metin_bilimler = """
        8 . Sınıf Hazırbulunuşluk Değerlendirme
        Türkçe 20 12 3 5 11,00
        Sosyal Bilimler 10 9 1 0 8,67
        Din Kültürü 10 8 2 0 7,33
        Yabancı Dil 10 7 3 0 6,00
        Matematik 20 10 5 5 8,33
        Fen Bilimleri 20 12 4 4 10,67
        """
        sonuc2 = karne_okuyucu.karne_cozumle(ham_metin=metin_bilimler)
        self.assertEqual(sonuc2["sinav_turu"], "LGS")
        self.assertEqual(sonuc2["ders_prefix_dy"]["lgs_inkilap"]["d"], 9.0)
        self.assertAlmostEqual(sonuc2["ders_prefix_dy"]["lgs_inkilap"]["net"], 8.67, places=2)

    def test_ara_sinif_sds_otomatik_algilama_ve_tarih_10_soru(self):
        """9/10/11. sınıf (Ara Sınıf / SDS) karneleri Türk Dili ve Edebiyatı içerse bile AYT değil SDS olarak otomatik algılanmalı."""
        ara_metin = """
        10. SINIF KURUMSAL DENEME SINAVI - 2 (2026)
        Ders Adı                Soru  Doğru  Yanlış  Boş   Net
        Türk Dili ve Edebiyatı   20    16     2       2   15,50
        Matematik                20    14     4       2   13,00
        Fizik                    10     7     1       2    6,75
        Kimya                    10     8     2       0    7,50
        Biyoloji                 10     6     2       2    5,50
        Tarih                    10     8     1       1    7,75
        Coğrafya                 10     7     2       1    6,50
        Din Kültürü              10     9     1       0    8,75
        Yabancı Dil              10     8     2       0    7,50
        """
        sonuc = karne_okuyucu.karne_cozumle(ham_metin=ara_metin, tercih_edilen_tur="AUTO")
        self.assertEqual(sonuc["sinav_turu"], "SDS")
        d = sonuc["ders_prefix_dy"]
        self.assertEqual(d["sds_edebiyat"]["d"], 16.0)
        self.assertEqual(d["sds_tarih"]["d"], 8.0)
        self.assertEqual(d["sds_fizik"]["d"], 7.0)
        self.assertEqual(d["sds_yabanci"]["d"], 8.0)

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = 2  # Melek Naz (ARA kademe)
            r = client.post(
                "/api/karne-oku",
                data={"sinav_turu": "AUTO", "karne_metni": ara_metin},
            )
            self.assertEqual(r.status_code, 200)
            payload = r.get_json()
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["sinav_turu"], "SDS")
            self.assertIn("sds_edebiyat", payload["ders_prefix_dy"])
            r.close()

        # Maarif Modeli karışık TYT + Ara Sınıf formatı (Sosyal Bilimler + Fen Bilimleri + İngilizce)
        maarif_metin = """
        10. SINIF MAARİF MODELİ KARIŞIK TYT DENEME SINAVI
        Türkçe                  40    28    6    6    26,50
        Matematik               40    24    4   12    23,00
        Sosyal Bilimler         20    16    4    0    15,00
        Fen Bilimleri           20    14    2    4    13,50
        Yabancı Dil             10     8    2    0     7,50
        """
        sonuc_m = karne_okuyucu.karne_cozumle(ham_metin=maarif_metin, tercih_edilen_tur="AUTO", ogrenci_kademe_ipucu="ARA")
        self.assertEqual(sonuc_m["sinav_turu"], "SDS")
        dm = sonuc_m["ders_prefix_dy"]
        self.assertIn("sds_edebiyat", dm)
        self.assertIn("sds_mat", dm)
        self.assertIn("sds_fizik", dm)
        self.assertIn("sds_tarih", dm)
        self.assertIn("sds_yabanci", dm)

    def test_11_sinif_ozdebir_tek_tablo_ve_iki_oturum_gis(self):
        """11. Sınıf Özdebir (tek tablo SDS ve iki oturumlu GİS) + Fizik >7 soru doğru okunmalı."""
        # 1) Tek tablo 11. Sınıf Özdebir (Boş sütunu yok, Fizik 14 soru, Tarih - 1, Geometri, Felsefe altları)
        ozdebir_sds = """
        ÖZDEBİR YAYINLARI 11. SINIF GELİŞİM İZLEME SINAVI (GİS-2)
        Ders Adı               S.S.   Doğru   Yanlış   Net     Okul Ort.
        Türk Dili ve Ed.        24     18       4     17,00     11,40
        Tarih - 1               10      7       2      6,50      4,20
        Coğrafya - 1             6      5       1      4,75      3,10
        Psikoloji                4      3       1      2,75      1,80
        Sosyoloji                4      4       0      4,00      2,10
        Mantık                   4      2       0      2,00      1,40
        Din Kültürü              5      4       1      3,75      3,20
        Matematik (11. Sınıf)   30     20       4     19,00     12,10
        Geometri                10      6       2      5,50      3,40
        F1ZİK                   14     10       2      9,50      5,80
        KİMYA                   13      9       2      8,50      5,10
        BİYOLOJİ                13      8       3      7,25      4,60
        GENEL TOPLAM           137     96      22     90,50     58,80
        """
        s1 = karne_okuyucu.karne_cozumle(ham_metin=ozdebir_sds, tercih_edilen_tur="AUTO", ogrenci_kademe_ipucu="ARA")
        self.assertEqual(s1["sinav_turu"], "SDS")
        d1 = s1["ders_prefix_dy"]
        self.assertEqual(d1["sds_fizik"]["d"], 10.0)
        self.assertEqual(d1["sds_fizik"]["y"], 2.0)
        self.assertEqual(d1["sds_fizik"]["b"], 2.0)
        self.assertAlmostEqual(d1["sds_fizik"]["net"], 9.5, places=2)
        self.assertEqual(d1["sds_tarih"]["d"], 7.0)
        self.assertEqual(d1["sds_mat"]["d"], 26.0)  # 20 Mat + 6 Geo
        self.assertEqual(d1["sds_felsefe"]["d"], 9.0)  # 3 Psi + 4 Sos + 2 Man
        self.assertAlmostEqual(s1["total_net"], 90.5, places=2)
        self.assertFalse(any("TOPLAM net" in u for u in s1["uyarilar"]))

        # 2) İki bölümlü 11. Sınıf Özdebir (1. Oturum TYT + TYT TOPLAM + 2. Oturum AYT + GENEL TOPLAM)
        ozdebir_gis = """
        ÖZDEBİR YAYINLARI 11. SINIF YKS DENEME - 3
        SAY Puanı: 384,60
        1. Oturum (TYT)
        Ders Adı          S.S.   Doğru   Yanlış   Boş    Net
        Türkçe             40      30      4       6    29,00
        Matematik          40      24      4      12    23,00
        Fizik               7       5      1       1     4,75
        Kimya               7       6      1       0     5,75
        Biyoloji            6       4      2       0     3,50
        TYT TOPLAM        100      69     12      19    66,00

        2. Oturum (AYT / 11. Sınıf)
        Ders Adı          S.S.   Doğru   Yanlış   Boş    Net
        Matematik          40      28      4       8    27,00
        Fizik              14      11      1       2    10,75
        Kimya              13      10      1       2     9,75
        Biyoloji           13       9      2       2     8,50
        GENEL TOPLAM      180     127     20      33   122,00
        """
        s2 = karne_okuyucu.karne_cozumle(ham_metin=ozdebir_gis, tercih_edilen_tur="AUTO", ogrenci_kademe_ipucu="ARA")
        self.assertEqual(s2["sinav_turu"], "YKS")
        d2 = s2["ders_prefix_dy"]
        self.assertEqual(d2["tyt_fizik"]["d"], 5.0)
        self.assertEqual(d2["ayt_fizik"]["d"], 11.0)
        self.assertEqual(d2["ayt_mat"]["d"], 28.0)
        self.assertAlmostEqual(s2["puan"], 384.6, places=1)
        self.assertAlmostEqual(s2["total_net"], 122.0, places=2)
        self.assertFalse(any("TOPLAM net" in u for u in s2["uyarilar"]))

        # 3) SDS seçiliyken net sütunu olmayan ve 3Y=1D alternatif satırlar
        sds_alternatif = """
        11. SINIF KURUMSAL SDS - 1
        Ders Adı        S.S.   Doğru   Yanlış   Boş   Net
        Fizik            15      12      3       0    11,00
        Kimya            15      10      2       3
        Tarih            10       8      0       2     8,00
        """
        s3 = karne_okuyucu.karne_cozumle(ham_metin=sds_alternatif, tercih_edilen_tur="SDS")
        self.assertEqual(s3["sinav_turu"], "SDS")
        d3 = s3["ders_prefix_dy"]
        self.assertEqual(d3["sds_fizik"]["d"], 12.0)
        self.assertEqual(d3["sds_fizik"]["y"], 3.0)
        self.assertEqual(d3["sds_kimya"]["d"], 10.0)
        self.assertEqual(d3["sds_kimya"]["b"], 3.0)
        self.assertEqual(d3["sds_tarih"]["d"], 8.0)

    def test_fizik_kimya_dogru_bos_hucre_sifir_ve_eksi_net(self):
        """Doğru hücresi tamamen boş (0 bile yazılmamış) Fizik/Kimya satırlarında Yanlış Doğruya kaymamalı."""
        # 1) Sütun hizalı PDF metni (Doğru boş bırakılmış, -0,75 net ve netsiz satır dahil)
        satirlar = [
            {"text": "ÖZDEBİR 11. SINIF SDS", "raw_text": "ÖZDEBİR 11. SINIF SDS", "words": []},
            {"text": "Ders Adı       Soru   Doğru   Yanlış   Boş     Net", "raw_text": "Ders Adı       Soru   Doğru   Yanlış   Boş     Net", "words": []},
            {"text": "Fizik            14                3    11   -0,75", "raw_text": "Fizik            14                3    11   -0,75", "words": []},
            {"text": "Kimya            13                4     9", "raw_text": "Kimya            13                4     9", "words": []},
            {"text": "Biyoloji         13       9        2     2    8,50", "raw_text": "Biyoloji         13       9        2     2    8,50", "words": []},
        ]
        sonuc, _ = karne_okuyucu._satirlardan_karne_sonucuna_donustur(
            satirlar=satirlar,
            metin="\n".join(s["text"] for s in satirlar),
            okuma_yontemi="PDF Metin",
            ogrenci_kademe_ipucu="ARA",
        )
        d = sonuc["ders_prefix_dy"]
        self.assertEqual(d["sds_fizik"]["d"], 0.0)
        self.assertEqual(d["sds_fizik"]["y"], 3.0)
        self.assertEqual(d["sds_fizik"]["b"], 11.0)
        self.assertAlmostEqual(d["sds_fizik"]["net"], -0.75, places=2)
        self.assertEqual(d["sds_kimya"]["d"], 0.0)
        self.assertEqual(d["sds_kimya"]["y"], 4.0)
        self.assertEqual(d["sds_kimya"]["b"], 9.0)
        self.assertEqual(d["sds_biyoloji"]["d"], 9.0)

        # 2) Ham metin (sütunsuz / boşluklu '- 0,50' eksi net)
        ham = """
        11. SINIF ÖZDEBİR SDS
        Matematik 20 12 4 4 11,00
        Fizik 7 2 5 - 0,50
        Kimya 7 1 6 -0,25
        """
        s_ham = karne_okuyucu.karne_cozumle(ham_metin=ham, tercih_edilen_tur="SDS")
        dh = s_ham["ders_prefix_dy"]
        self.assertEqual(dh["sds_fizik"]["d"], 0.0)
        self.assertEqual(dh["sds_fizik"]["y"], 2.0)
        self.assertEqual(dh["sds_fizik"]["b"], 5.0)
        self.assertAlmostEqual(dh["sds_fizik"]["net"], -0.5, places=2)
        self.assertEqual(dh["sds_kimya"]["d"], 0.0)
        self.assertEqual(dh["sds_kimya"]["y"], 1.0)
        self.assertEqual(dh["sds_kimya"]["b"], 6.0)

        # 3) TSV görsel OCR kelimeleri (Doğru sütunu boş, Yanlış kendi piksel konumunda, Net '-','0,75' ayrık)
        tsv_satirlar = [
            {"text": "11. SINIF SDS", "words": []},
            {
                "text": "Ders Soru Doğru Yanlış Boş Net",
                "words": [
                    {"text": "Ders", "left": 20, "right": 80, "cy": 100, "height": 18},
                    {"text": "Soru", "left": 200, "right": 240, "cy": 100, "height": 18},
                    {"text": "Doğru", "left": 280, "right": 330, "cy": 100, "height": 18},
                    {"text": "Yanlış", "left": 370, "right": 420, "cy": 100, "height": 18},
                    {"text": "Boş", "left": 460, "right": 495, "cy": 100, "height": 18},
                    {"text": "Net", "left": 540, "right": 575, "cy": 100, "height": 18},
                ],
            },
            {
                "text": "Fizik 7 3 4 - 0,75",
                "words": [
                    {"text": "Fizik", "left": 20, "right": 70, "cy": 140, "height": 18},
                    {"text": "7", "left": 212, "right": 225, "cy": 140, "height": 18},
                    {"text": "3", "left": 388, "right": 400, "cy": 140, "height": 18},
                    {"text": "4", "left": 470, "right": 482, "cy": 140, "height": 18},
                    {"text": "-", "left": 538, "right": 544, "cy": 140, "height": 18},
                    {"text": "0,75", "left": 548, "right": 582, "cy": 140, "height": 18},
                ],
            },
        ]
        s_tsv, _ = karne_okuyucu._satirlardan_karne_sonucuna_donustur(
            satirlar=tsv_satirlar,
            metin="11. SINIF SDS\nFizik 7 3 4 - 0,75",
            okuma_yontemi="OCR (Görsel)",
            tercih_edilen_tur="SDS",
        )
        self.assertEqual(s_tsv["ders_prefix_dy"]["sds_fizik"]["d"], 0.0)
        self.assertEqual(s_tsv["ders_prefix_dy"]["sds_fizik"]["y"], 3.0)
        self.assertEqual(s_tsv["ders_prefix_dy"]["sds_fizik"]["b"], 4.0)
        self.assertAlmostEqual(s_tsv["ders_prefix_dy"]["sds_fizik"]["net"], -0.75, places=2)

    def test_ozdebir_maarif_model_tyt_sinav_turu_korunur(self):
        """'Özdebir Maarif Model TYT' karnesi Ara Sınıf öğrencisinde bile SDS değil TYT olarak okunmalı."""
        maarif_tyt = """
        ÖZDEBİR YAYINLARI 11. SINIF MAARİF MODELİ TYT DENEMESİ
        Ders Adı          Soru   Doğru   Yanlış   Boş    Net
        Türkçe             40      30      4       6    29,00
        Tarih               5       4      1       0     3,75
        Coğrafya            5       3      1       1     2,75
        Felsefe             5       4      0       1     4,00
        Din Kültürü         5       5      0       0     5,00
        Temel Matematik    40      25      3      12    24,25
        Fizik               7              2       5    -0,50
        Kimya               7              1       6    -0,25
        Biyoloji            6       4      1       1     3,75
        """
        sonuc = karne_okuyucu.karne_cozumle(
            ham_metin=maarif_tyt,
            tercih_edilen_tur="AUTO",
            ogrenci_kademe_ipucu="ARA",
        )
        self.assertEqual(sonuc["sinav_turu"], "TYT")
        d = sonuc["ders_prefix_dy"]
        self.assertEqual(d["tyt_turkce"]["d"], 30.0)
        self.assertEqual(d["tyt_mat"]["d"], 25.0)
        self.assertEqual(d["tyt_fizik"]["d"], 0.0)
        self.assertEqual(d["tyt_fizik"]["y"], 2.0)
        self.assertEqual(d["tyt_fizik"]["b"], 5.0)
        self.assertEqual(d["tyt_kimya"]["d"], 0.0)
        self.assertEqual(d["tyt_kimya"]["y"], 1.0)
        self.assertEqual(d["tyt_kimya"]["b"], 6.0)

    def test_sts_sinavi_11_sinifta_sds_lgsde_lgs_olarak_okunur(self):
        """11. sınıf / Ara Sınıf STS sınavları SDS olarak, 8. sınıf ULTİ STS LGS sınavları LGS olarak okunmalı."""
        sts_11 = """
        ÖZDEBİR 11. SINIF STS - 1 (TYT)
        Ders Adı        Soru   Doğru   Yanlış   Boş    Net
        Türkçe           30      20      4       6    19,00
        Matematik        30      18      4       8    17,00
        Fizik            10               3       7    -0,75
        Kimya            10       6       2       2     5,50
        Biyoloji         10       7       1       2     6,75
        Tarih            10       8       2       0     7,50
        """
        s11 = karne_okuyucu.karne_cozumle(ham_metin=sts_11, tercih_edilen_tur="AUTO", ogrenci_kademe_ipucu="ARA")
        self.assertEqual(s11["sinav_turu"], "SDS")
        self.assertEqual(s11["ders_prefix_dy"]["sds_edebiyat"]["d"], 20.0)
        self.assertEqual(s11["ders_prefix_dy"]["sds_fizik"]["d"], 0.0)
        self.assertEqual(s11["ders_prefix_dy"]["sds_fizik"]["y"], 3.0)
        self.assertEqual(s11["ders_prefix_dy"]["sds_fizik"]["b"], 7.0)

        sts_lgs = """
        ULTİ STS LGS-1 DENEME SINAVI
        Türkçe               20   15   3   2   14,00
        T.C. İnkılap Tarihi  10    8   1   1    7,67
        Din Kültürü          10    9   0   1    9,00
        Yabancı Dil          10    7   2   1    6,33
        Matematik            20   12   4   4   10,67
        Fen Bilimleri        20   14   3   3   13,00
        """
        slgs = karne_okuyucu.karne_cozumle(ham_metin=sts_lgs, tercih_edilen_tur="AUTO")
        self.assertEqual(slgs["sinav_turu"], "LGS")

    def test_11_sinif_ulti_ayt_sts_gercek_karne(self):
        """Gerçek '11.SINIF ULTİ AYT STS-1' formatında AYT-EDEBİYAT-SOSYAL, boş hücreli Din/Felsefe ve Fizik/Kimya doğru okunmalı."""
        ulti_text = """
                                                                KAPLAN ESENLER KURS
                                                    Ad Soyad               MELEK NAZ TURHAN                                          Numara                       7114

                                                    Sınav Adı              11.SINIF ULTİ(11 SINIF ULTİ AYT STS-1)                    Kitapçık                      B

                                                    Sınav Tarihi           30.11.2026                                                Sınıf                   11-SAY-A


                                                                                 DERS ANALİZİ
                                     DERS                                                            SORU           DOĞRU         YANLIŞ          BOŞ     NET            ORT
                                  AYT-EDEBİYAT-SOSYAL                                                   30            25             3              2     24,25        20,41
                                     TARİH                                                              10               9           1                    8,75           8,07
                                     COĞRAFYA                                                           10               9                          1     9,00           6,73
                                     FELSEFE                                                            5                5                                5,00           4,20
                                     DİN KÜLTÜRÜ                                                        5                5                                5,00           4,11
                                  AYT-SOSYAL BİLİMLER -2
                                  AYT-MATEMATİK                                                         30              22           4              4    21,00          14,30
                                     FİZİK                                                              10                           3              7    -0,75           2,10
                                     KİMYA                                                              10                           2              8    -0,50           3,40
                                     BİYOLOJİ                                                           10               6           2              2     5,50           4,80
        """
        sonuc = karne_okuyucu.karne_cozumle(
            ham_metin=ulti_text,
            tercih_edilen_tur="AUTO",
            ogrenci_kademe_ipucu="ARA",
        )
        self.assertEqual(sonuc["sinav_turu"], "SDS")
        d = sonuc["ders_prefix_dy"]
        self.assertEqual(d["sds_edebiyat"]["d"], 25.0)
        self.assertEqual(d["sds_edebiyat"]["y"], 3.0)
        self.assertEqual(d["sds_edebiyat"]["b"], 2.0)
        self.assertEqual(d["sds_tarih"]["d"], 9.0)
        self.assertEqual(d["sds_tarih"]["y"], 1.0)
        self.assertEqual(d["sds_tarih"]["b"], 0.0)
        self.assertEqual(d["sds_cografya"]["d"], 9.0)
        self.assertEqual(d["sds_cografya"]["y"], 0.0)
        self.assertEqual(d["sds_cografya"]["b"], 1.0)
        self.assertEqual(d["sds_felsefe"]["d"], 5.0)
        self.assertEqual(d["sds_felsefe"]["y"], 0.0)
        self.assertEqual(d["sds_felsefe"]["b"], 0.0)
        self.assertEqual(d["sds_din"]["d"], 5.0)
        self.assertEqual(d["sds_din"]["y"], 0.0)
        self.assertEqual(d["sds_din"]["b"], 0.0)
        self.assertEqual(d["sds_mat"]["d"], 22.0)
        self.assertEqual(d["sds_fizik"]["d"], 0.0)
        self.assertEqual(d["sds_fizik"]["y"], 3.0)
        self.assertEqual(d["sds_fizik"]["b"], 7.0)
        self.assertEqual(d["sds_kimya"]["d"], 0.0)
        self.assertEqual(d["sds_kimya"]["y"], 2.0)
        self.assertEqual(d["sds_kimya"]["b"], 8.0)
        self.assertEqual(d["sds_biyoloji"]["d"], 6.0)

    def test_yks_tyt_ayt_virgullu_ve_yuzde_ocr_duzeltme(self):
        yks_metin = """
        3D TURKIYE GENELI YKS DENEME - 2 (2026)
        TYT Puan: 412,45   Yuzdelik Dilim: 964.20
        1. Oturum (TYT)
        Turkce           40   33   4   3   32,00
        Matematik        40   28   4   8   27,00
        Tarih             5    4   1   0    3,75
        Cografya          5    3   1   1    2,75
        Felsefe           5    4   0   1    4,00
        Din Kulturu       5    5   0   0    5,00
        Fizik             7    5   1   1    4,75
        Kimya             7    6   1   0    5,75
        Biyoloji          6    4   2   0    3,50
        2. Oturum (AYT)
        AYT Matematik    40   30   4   6   29,00
        AYT Fizik        14   10   2   2    9,50
        AYT Kimya        13   11   1   1   10,75
        AYT Biyoloji     13    9   2   2    8,50
        """
        sonuc = karne_okuyucu.karne_cozumle(ham_metin=yks_metin)
        self.assertEqual(sonuc["sinav_turu"], "YKS")
        self.assertEqual(sonuc["ayt_alan"], "SAY")
        self.assertAlmostEqual(sonuc["puan"], 412.45, places=2)
        self.assertAlmostEqual(sonuc["yuzdelik_dilim"], 4.20, places=2)
        self.assertEqual(sonuc["ders_prefix_dy"]["tyt_turkce"]["d"], 33.0)
        self.assertEqual(sonuc["ders_prefix_dy"]["tyt_mat"]["d"], 28.0)
        self.assertEqual(sonuc["ders_prefix_dy"]["ayt_mat"]["d"], 30.0)
        self.assertEqual(sonuc["ders_prefix_dy"]["ayt_fizik"]["d"], 10.0)
        self.assertAlmostEqual(sonuc["tyt_net"], 88.5, places=1)
        self.assertAlmostEqual(sonuc["ayt_net"], 57.75, places=2)

    def test_gecersiz_ve_bos_karne_reddi(self):
        with self.assertRaises(ValueError):
            karne_okuyucu.karne_cozumle(dosya_bytes=b"", dosya_adi="bos.png")
        with self.assertRaises(ValueError):
            karne_okuyucu.karne_cozumle(dosya_bytes=b"not-an-image-exe", dosya_adi="virus.exe")


class TestKarneYuklemeEntegrasyonVeGuvenlik(unittest.TestCase):
    """API güvenliği, öğrenci/rehber karne yükleme ve bireysel öğrenci kaydı testleri."""

    def test_oturumsuz_karne_rotalari_reddedilir(self):
        with app.test_client() as client:
            r1 = client.post("/api/karne-oku", follow_redirects=False)
            self.assertIn(r1.status_code, (302, 401))
            r2 = client.post("/ogrenci-karne-yukle", follow_redirects=False)
            self.assertIn(r2.status_code, (302, 401))

    def test_rehber_ve_ogrenci_karne_api_ve_kayit_akisi_rollback(self):
        bilgi = _ilk_ogrenci_ve_rehber("LGS")
        if not bilgi:
            self.skipTest("LGS test öğrencisi bulunamadı")
        o_id = bilgi["ogrenci_id"]
        r_id = bilgi["rehber_id"]

        png_bytes = _pdf_den_gorsel_bytes_uret(TestKarneOkuyucuBirimVeOCR.LGS_SATIRLAR, bicim="png")

        # 1) Rehber oturumu ile /api/karne-oku + /exam_score POST (rollback korumalı)
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_rehber_id"] = r_id
                sess["aktif_ogrenci_id"] = o_id

            r_get = client.get(f"/exam_score?ogrenci_id={o_id}")
            self.assertEqual(r_get.status_code, 200)
            self.assertIn("karne_ss_yukle_karti", r_get.get_data(as_text=True))
            r_get.close()

            r_oku = client.post(
                "/api/karne-oku",
                data={
                    "karne_dosyasi": (io.BytesIO(png_bytes), "dis_deneme_ss.png"),
                    "sinav_turu": "LGS",
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(r_oku.status_code, 200)
            j = r_oku.get_json()
            self.assertTrue(j["ok"])
            self.assertEqual(j["sinav_turu"], "LGS")
            self.assertEqual(j["ders_prefix_dy"]["lgs_turkce"]["d"], 18.0)

            with patch.object(fonk, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_coz, "get_db_connection", side_effect=_rollback_conn):
                r_post = client.post(
                    f"/exam_score?ogrenci_id={o_id}",
                    data={
                        "ogrenci_id": str(o_id),
                        "ogrenci_ad_soyad": "Test Öğrenci",
                        "sinav_turu": "LGS",
                        "deneme_adi": j["deneme_adi"],
                        "exam_year": str(j["exam_year"]),
                        "lgs_turkce_d": "18", "lgs_turkce_y": "1", "lgs_turkce_b": "1",
                        "lgs_mat_d": "15", "lgs_mat_y": "3", "lgs_mat_b": "2",
                        "lgs_fen_d": "17", "lgs_fen_y": "2", "lgs_fen_b": "1",
                        "lgs_inkilap_d": "9", "lgs_inkilap_y": "1", "lgs_inkilap_b": "0",
                        "lgs_din_d": "9", "lgs_din_y": "0", "lgs_din_b": "1",
                        "lgs_yabanci_d": "8", "lgs_yabanci_y": "1", "lgs_yabanci_b": "1",
                        "lgs_puani": str(j["puan"]),
                        "yuzdelik_dilim": str(j["yuzdelik_dilim"]),
                        "optik_dosya_adi": "Karne: dis_deneme_ss.png",
                    },
                )
                self.assertEqual(r_post.status_code, 200)
                self.assertIn("başarıyla kaydedildi", r_post.get_data(as_text=True))
                r_post.close()

        # 2) Öğrenci oturumu ile /api/karne-oku + /ogrenci-karne-yukle POST (rollback korumalı)
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id

            r_panel = client.get("/ogrenci-panel")
            self.assertEqual(r_panel.status_code, 200)
            self.assertIn("panel_karne_yukle_karti", r_panel.get_data(as_text=True))
            r_panel.close()

            r_oku_ogr = client.post(
                "/api/karne-oku",
                data={"karne_dosyasi": (io.BytesIO(png_bytes), "ogrenci_ss.png")},
                content_type="multipart/form-data",
            )
            self.assertEqual(r_oku_ogr.status_code, 200)
            self.assertTrue(r_oku_ogr.get_json()["ok"])

            with patch.object(fonk, "get_db_connection", side_effect=_rollback_conn), \
                 patch.object(ogrenci_coz, "get_db_connection", side_effect=_rollback_conn):
                r_kaydet = client.post(
                    "/ogrenci-karne-yukle",
                    data={
                        "deneme_adi": "İnternet Karne LGS-4",
                        "sinav_turu": "LGS",
                        "exam_year": "2026",
                        "lgs_turkce_d": "18", "lgs_turkce_y": "1", "lgs_turkce_b": "1",
                        "lgs_mat_d": "15", "lgs_mat_y": "3", "lgs_mat_b": "2",
                        "lgs_puani": "448.60",
                        "yuzdelik_dilim": "2.85",
                        "karne_dosya_adi": "Karne: ogrenci_ss.png",
                    },
                    follow_redirects=False,
                )
                self.assertEqual(r_kaydet.status_code, 302)
                self.assertIn("/ogrenci-panel", r_kaydet.location)

    def test_bireysel_ogrenci_kayit_ve_tab_sayfasi(self):
        with app.test_client() as client:
            r = client.get("/ogrenci-giris?tab=kayit")
            self.assertEqual(r.status_code, 200)
            self.assertIn("Yeni Öğrenci Kaydı", r.get_data(as_text=True))
            r.close()

        with patch.object(ogrenci_portali, "get_db_connection", side_effect=_rollback_conn):
            oid = ogrenci_portali.ogrenci_kayit_ol(
                ad="Deniz",
                soyad="Yıldız",
                tc_kimlik="99887766554",
                ogrenci_turu="LGS",
                yeni_sifre="sifre1234",
            )
            self.assertIsInstance(oid, int)
            self.assertGreater(oid, 0)

    def test_ogrenci_paneli_kayitli_denemeler_kart_arkasinda(self):
        bilgi = _ilk_ogrenci_ve_rehber("LGS")
        if not bilgi:
            self.skipTest("LGS test öğrencisi bulunamadı")
        o_id = bilgi["ogrenci_id"]
        sahte_analiz = {
            "veri_var_mi": True,
            "deneme_sayisi": 1,
            "denemeler": [
                {
                    "deneme_adi": "Örnek Karne LGS",
                    "sinav_turu": "LGS",
                    "tarih": "25.12.2026",
                    "ana_net": 72.0,
                    "puan": 445.0,
                    "yuzdelik_dilim": 3.1,
                    "zayif_dersler": "Matematik",
                }
            ],
            "yol_ozeti": {"net_farki": 0.0, "ilk_net": 72.0},
            "trend": {"etiket": "İlk Ölçüm", "aciklama": "İlk deneme"},
            "beklenti": {"tam_caba_puan": 460.0},
            "caba_teshisi": {"baslik": "Dengeli"},
            "grafik": None,
            "ders_tekil_grafikler": [],
            "kronik_konular": [],
        }
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id
            with patch.object(ogrenci_portali, "ogrenci_profil_analizi_olustur", return_value=sahte_analiz):
                r = client.get("/ogrenci-panel")
                self.assertEqual(r.status_code, 200)
                html = r.get_data(as_text=True)
                r.close()
                self.assertIn('id="panel_kayitli_denemeler_karti"', html)
                self.assertIn('id="panel_kayitli_denemeler_kapak"', html)
                self.assertIn('class="hidden-block" id="panel_kayitli_denemeler_icerik"', html)
                self.assertIn("panelKartAcKapat('kayitli_denemeler', true)", html)


class TestMukerrerDenemeOnlemeVeTemizleme(unittest.TestCase):
    """Aynı denemenin iki kez kaydedilmesini önleme ve mükerrer kayıt temizleme testleri."""

    def test_mukerrer_deneme_kaydi_engellenir_ve_temizlenir(self):
        import deneme_tekrar_onleyici

        # 1) Normalize fonksiyonu Türkçe/noktalama farklarını yakalamalı
        self.assertEqual(
            deneme_tekrar_onleyici.deneme_adi_normalize("  Özdebir LGS-2 (Kitapçık A) "),
            deneme_tekrar_onleyici.deneme_adi_normalize("ozdebir lgs 2 kitapcik a"),
        )

        # 2) Gerçek DB ile aynı denemenin ikinci kez kaydı DuplicateDenemeError fırlatmalı (rollback korumalı)
        bilgi = _ilk_ogrenci_ve_rehber("LGS")
        if not bilgi:
            self.skipTest("LGS test öğrencisi bulunamadı")
        o_id = bilgi["ogrenci_id"]

        real_conn = get_db_connection()
        if not real_conn:
            self.skipTest("DB bağlantısı yok")

        class _NoCommitProxy:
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

        proxy = _NoCommitProxy(real_conn)
        try:
            dersler = [
                ("LGS", "Türkçe", 18.0, 1.0),
                ("LGS", "Matematik", 15.0, 3.0),
            ]
            with patch.object(fonk, "get_db_connection", return_value=proxy), \
                 patch.object(ogrenci_coz, "get_db_connection", return_value=proxy):
                sid1 = fonk.exam_score_kaydet(
                    ogrenci_id=o_id,
                    sinav_turu="LGS",
                    deneme_adi="Tekil Test Deneme XYZ-99",
                    ders_kayitlari=dersler,
                )
                self.assertGreater(sid1, 0)

                # Aynı isimle tekrar kaydetme engellenmeli
                with self.assertRaises(deneme_tekrar_onleyici.DuplicateDenemeError):
                    fonk.exam_score_kaydet(
                        ogrenci_id=o_id,
                        sinav_turu="LGS",
                        deneme_adi="  tekil test deneme xyz 99 ",
                        ders_kayitlari=dersler,
                    )

                # Farklı başlıkla birebir aynı ders D/Y ve net de engellenmeli (önceki rollback sonrası tekrar ekle)
                sid2 = fonk.exam_score_kaydet(
                    ogrenci_id=o_id,
                    sinav_turu="LGS",
                    deneme_adi="Tekil Test Deneme XYZ-100",
                    ders_kayitlari=dersler,
                )
                self.assertGreater(sid2, 0)
                with self.assertRaises(deneme_tekrar_onleyici.DuplicateDenemeError):
                    fonk.exam_score_kaydet(
                        ogrenci_id=o_id,
                        sinav_turu="LGS",
                        deneme_adi="Bambaşka Başlık Ama Aynı Karne",
                        ders_kayitlari=dersler,
                    )
        finally:
            real_conn.rollback()
            real_conn.close()

    def test_api_mukerrer_temizle_yetki_ve_kuru_calistirma(self):
        import deneme_tekrar_onleyici

        with app.test_client() as client:
            r_unauth = client.post("/api/mukerrer-deneme-temizle", follow_redirects=False)
            self.assertIn(r_unauth.status_code, (302, 401))

        bilgi = _ilk_ogrenci_ve_rehber("LGS")
        if not bilgi:
            self.skipTest("LGS test öğrencisi bulunamadı")
        o_id = bilgi["ogrenci_id"]

        rapor = deneme_tekrar_onleyici.mukerrer_denemeleri_temizle(ogrenci_id=o_id, kuru_calistirma=True)
        self.assertEqual(rapor["silinen_sayisi"], 0)

        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["aktif_ogrenci_giris_id"] = o_id
            r_api = client.post("/api/mukerrer-deneme-temizle")
            self.assertEqual(r_api.status_code, 200)
            j = r_api.get_json()
            self.assertTrue(j["ok"])
            self.assertEqual(j["silinen_sayisi"], 0)


