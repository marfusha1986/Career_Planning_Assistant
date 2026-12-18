"""
Tüm sınıflar (LGS, TYT, AYT) ve tüm derslerin her konusu için
50'şer soruluk en az 4 farklı test PDF'i üretir ve `pdf/` klasörüne kaydeder.

Kullanım:
    ./my_virt_env/bin/python pdf_uretici.py
"""

import time
from konu_icerik import (
    KONU_PDF_KLASORU,
    konu_calisma_paketi_uret,
    konu_pdf_arsivi_hazirla,
    konu_pdf_kaydet,
    konu_test_pdf_bytes_uret,
)
from konu_katalogu import KONU_KATALOGU


def tum_konu_pdflerini_uret(test_sayisi: int = 4, soru_sayisi: int = 50):
    baslangic = time.time()
    konu_pdf_arsivi_hazirla()

    toplam_uret = 0
    for sinav_turu, dersler in KONU_KATALOGU.items():
        for ders_adi, konular in dersler.items():
            for konu_adi in konular:
                for test_no in range(1, test_sayisi + 1):
                    paket = konu_calisma_paketi_uret(
                        ders_adi=ders_adi,
                        konu_adi=konu_adi,
                        sinav_turu=sinav_turu,
                        hedef_soru_sayisi=soru_sayisi,
                        test_no=test_no,
                    )
                    pdf_bytes = konu_test_pdf_bytes_uret(
                        paket, test_no=test_no, cevap_anahtari=True
                    )
                    konu_pdf_kaydet(
                        sinav_turu=sinav_turu,
                        ders_adi=ders_adi,
                        konu_adi=konu_adi,
                        dosya_bytes=pdf_bytes,
                        dosya_adi=f"test_{test_no}.pdf",
                        baslik=f"{ders_adi} — {konu_adi} (Test {test_no})",
                        test_no=test_no,
                    )
                    toplam_uret += 1

    sure = round(time.time() - baslangic, 2)
    print(
        f"✅ Toplam {toplam_uret} PDF ({test_sayisi} farklı test × {soru_sayisi} soru/test) "
        f"'{KONU_PDF_KLASORU}' klasörüne {sure} saniyede kaydedildi."
    )
    return toplam_uret


if __name__ == "__main__":
    tum_konu_pdflerini_uret()
