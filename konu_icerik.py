"""
Konu Tekrarı, Konu İle İlgili Test Üretimi ve Öğretmen PDF Çıktısı Motoru.

Deneme sınavında tespit edilen (ders_adi, konu_adi) eksiklikleri için:
1. Kısa ve net Konu Tekrarı özeti + çözümlü örnek + dikkat ipucu üretir.
2. Konuyla doğrudan ilgili çoktan seçmeli pekiştirme testi (A-D şıklı + açıklamalı cevap anahtarı) üretir.
3. Öğretmenin çıktı alıp öğrenciye verebileceği A4 PDF dosyası oluşturur.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unicodedata

from konu_bankasi import KONU_ICERIK_BANKASI, _paket, _soru
from konu_katalogu import tekrar_onerisi_getir
from soru_motoru import (
    ZORLUK_ADLARI,
    konu_icin_zengin_sorular_uret,
    ogrenci_gorulen_sorulari_getir,
    ogrenci_sorularini_kaydet,
    soru_imzasi_uret,
)

PROJE_KOKU = os.path.dirname(os.path.abspath(__file__))
KONU_PDF_KLASORU = os.path.join(PROJE_KOKU, "pdf")

TEST_SEVIYE_ADLARI = {
    1: "Test 1 — Çok Kolay (Temel Başlangıç & MEB İlk Adım)",
    2: "Test 2 — Çok Kolay (Kavram Tanıma & MEB Kazanım)",
    3: "Test 3 — Kolay (Temel Uygulama & MEB Örnek)",
    4: "Test 4 — Kolay (Kazanım Pekiştirme)",
    5: "Test 5 — Kolay-Orta Geçiş (MEB Standart)",
    6: "Test 6 — Orta (Uygulama & İşlem)",
    7: "Test 7 — Orta (Kavram Bağlantısı)",
    8: "Test 8 — Orta (MEB Kazanım Analizi)",
    9: "Test 9 — Orta (Senaryo & Grafik Okuma)",
    10: "Test 10 — Orta-İleri (MEB Örnek Soru Tarzı)",
    11: "Test 11 — İleri (Yeni Nesil Yorum I)",
    12: "Test 12 — İleri (Yeni Nesil Yorum II)",
    13: "Test 13 — İleri (MEB Çıkmış Benzeri I)",
    14: "Test 14 — İleri (Öncüllü Analiz & Sentez)",
    15: "Test 15 — İleri-Zor (MEB Seçici Tarz)",
    16: "Test 16 — Zor (MEB Geçmiş Yıl Çıkmış I)",
    17: "Test 17 — Zor (MEB Geçmiş Yıl Çıkmış II)",
    18: "Test 18 — Zor (Çoklu Kazanım Sentezi)",
    19: "Test 19 — Çok Zor (MEB/ÖSYM Üst Düzey Prova)",
    20: "Test 20 — En Zor (MEB Geçmiş Yıllar Final Provası)",
}


def _norm_tr(metin: str) -> str:
    """Türkçe karakterleri sadeleştirerek anahtar kelime eşleştirmesini kolaylaştırır."""
    s = " ".join(str(metin or "").strip().lower().split())
    donusum = str.maketrans("çğıöşüâîû", "cgiosuaiu")
    s = s.translate(donusum)
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


from konu_bankasi import KONU_ICERIK_BANKASI, _paket, _soru


def _siklar_kur(dogru_metin: str, yanlis_metinler: list[str], tur_temiz: str, sira_no: int) -> tuple[dict, str]:
    """Doğru cevabı şıklara dengeli dağıtarak 4 (LGS) veya 5 (TYT/AYT) şıklı soru sözlüğü kurar."""
    harfler = ["A", "B", "C", "D", "E"] if tur_temiz in ("TYT", "AYT") else ["A", "B", "C", "D"]
    hedef_harf = harfler[sira_no % len(harfler)]
    temiz_yanlislar = []
    for y in yanlis_metinler:
        ym = str(y).strip()
        if ym and ym != str(dogru_metin).strip() and ym not in temiz_yanlislar:
            temiz_yanlislar.append(ym)
    yedek_sayac = 1
    while len(temiz_yanlislar) < len(harfler) - 1:
        aday = f"Alternatif değer ({yedek_sayac})"
        yedek_sayac += 1
        if aday != str(dogru_metin).strip() and aday not in temiz_yanlislar:
            temiz_yanlislar.append(aday)

    siklar = {}
    y_idx = 0
    for h in harfler:
        if h == hedef_harf:
            siklar[h] = str(dogru_metin).strip()
        else:
            siklar[h] = temiz_yanlislar[y_idx]
            y_idx += 1
    return siklar, hedef_harf


def _matematik_parametrik_sorular(
    konu_norm: str, konu_temiz: str, tur_temiz: str, test_no: int = 1
) -> list[dict]:
    import math
    uretilen = []
    ofset = (max(1, int(test_no)) - 1) * 53

    if any(k in konu_norm for k in ("ebob", "ekok", "carpan", "kat")):
        for i in range(1, 55):
            idx = i + ofset
            baz = ((idx % 9) + 2) * ((test_no % 3) + 2)
            a = baz * ((idx % 3) + 2)
            b = baz * (((idx + 1) % 4) + 3)
            if a == b:
                b += baz
            if i % 3 == 0:
                eb = math.gcd(a, b)
                sik, dogru = _siklar_kur(str(eb), [str(eb + 2), str(max(1, eb - 1)), str(eb * 2), str(eb + 4)], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] {a} ve {b} sayılarının En Büyük Ortak Böleni (EBOB) kaçtır?", sik, dogru, f"EBOB({a}, {b}) = {eb} bulunur."))
            elif i % 3 == 1:
                ek = (a * b) // math.gcd(a, b)
                sik, dogru = _siklar_kur(str(ek), [str(ek // 2), str(ek + 12), str(a * b + baz), str(max(1, ek - 6))], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] {a} cm ve {b} cm uzunluğundaki çubuklar uç uca eklenerek eşit uzunlukta (EKOK) birleştirilirse toplam uzunluk en az kaç cm olur?", sik, dogru, f"EKOK({a}, {b}) = {ek} cm elde edilir."))
            else:
                eb = math.gcd(a, b)
                ek = (a * b) // eb
                sik2, d2 = _siklar_kur(str(eb + ek), [str(max(1, ek - eb)), str(a + b), str(eb * 2), str(ek + 10)], tur_temiz, idx + 1)
                uretilen.append(_soru(f"[Test {test_no}] {a} ile {b} sayılarının EBOB ve EKOK değerlerinin toplamı kaçtır?", sik2, d2, f"EBOB({a},{b})={eb} ve EKOK({a},{b})={ek}; toplam = {eb + ek}."))
        return uretilen

    if any(k in konu_norm for k in ("uslu", "ustel")):
        for i in range(1, 55):
            idx = i + ofset
            taban = (idx % 5) + 2
            m = (idx % 5) + 2 + (test_no - 1)
            n = ((idx + 2) % 4) + 1
            if i % 3 == 0:
                sonuc = m + n
                sik, dogru = _siklar_kur(f"{taban}^{sonuc}", [f"{taban}^{m * n}", f"{taban}^{abs(m - n) + 1}", f"{taban}^{sonuc + 1}", f"{taban}^{sonuc + 2}"], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] {taban}^{m} · {taban}^{n} çarpımının sonucu üslü ifade olarak aşağıdakilerden hangisidir?", sik, dogru, f"Tabanlar aynı olduğu için üsler toplanır: {taban}^({m}+{n}) = {taban}^{sonuc}."))
            elif i % 3 == 1:
                us = (m * 2) - n
                sik, dogru = _siklar_kur(f"{taban}^{us}", [f"{taban}^{us + 2}", f"{taban}^{m + n}", f"{taban}^{abs(us - 1)}", f"{taban}^{us + 3}"], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] ({taban}^{m})² / {taban}^{n} işleminin sonucu nedir?", sik, dogru, f"Üssün üssü çarpılır ({taban}^{m*2}), bölmede üs çıkarılır: {taban}^{us}."))
            else:
                kat = idx + 10
                sik, dogru = _siklar_kur(f"{kat / 10:.1f} · 10^{n + 1}", [f"{kat / 10:.1f} · 10^{n}", f"{kat / 10:.1f} · 10^{n + 2}", f"{kat} · 10^{n + 1}", f"{kat / 100:.2f} · 10^{n + 1}"], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] {kat} · 10^{n} sayısının bilimsel gösterimi aşağıdakilerden hangisidir?", sik, dogru, f"Katsayı 1 ile 10 arasına alınırken virgül 1 basamak sola kayar, 10'un kuvveti 1 artar: {kat / 10:.1f} · 10^{n + 1}."))
        return uretilen

    if any(k in konu_norm for k in ("karekok", "koklu")):
        icler = [2, 3, 5, 6, 7, 10, 11]
        for i in range(1, 55):
            idx = i + ofset
            katsayi = (idx % 7) + 2
            ic = icler[idx % len(icler)]
            sayi = (katsayi ** 2) * ic
            if i % 2 == 0:
                sik, dogru = _siklar_kur(f"{katsayi}√{ic}", [f"{ic}√{katsayi}", f"{katsayi + 1}√{ic}", f"{katsayi * 2}√{ic}", f"{katsayi}√{ic + 1}"], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] √{sayi} kareköklü ifadesinin a√b biçiminde en sade yazılışı hangisidir?", sik, dogru, f"{sayi} = {katsayi}² · {ic} olduğundan √{sayi} = {katsayi}√{ic} olur."))
            else:
                b = (idx % 5) + 1
                toplam_k = katsayi + b
                sik, dogru = _siklar_kur(f"{toplam_k}√{ic}", [f"{toplam_k}√{ic * 2}", f"{katsayi * b}√{ic}", f"{toplam_k + 1}√{ic}", f"{abs(katsayi - b) + 1}√{ic}"], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] {katsayi}√{ic} + {b}√{ic} işleminin sonucu kaçtır?", sik, dogru, f"Kök içleri eşit olduğunda katsayılar toplanır: ({katsayi}+{b})√{ic} = {toplam_k}√{ic}."))
        return uretilen

    if any(k in konu_norm for k in ("olasilik", "permutasyon", "kombinasyon")):
        for i in range(1, 55):
            idx = i + ofset
            kirmizi = (idx % 6) + 2
            mavi = ((idx + test_no) % 6) + 3
            yesil = (idx % 4) + 1
            toplam = kirmizi + mavi + yesil
            g = math.gcd(kirmizi, toplam)
            pay, payda = kirmizi // g, toplam // g
            dogru_metin = f"{pay}/{payda}"
            sik, dogru = _siklar_kur(dogru_metin, [f"{mavi}/{toplam}", f"{yesil}/{toplam}", f"{kirmizi}/{toplam + 2}", f"{max(1, pay + 1)}/{payda + 1}"], tur_temiz, idx)
            uretilen.append(_soru(f"[Test {test_no}] Bir torbada {kirmizi} kırmızı, {mavi} mavi ve {yesil} yeşil bilye vardır. Rastgele çekilen bir bilyenin kırmızı olma olasılığı kaçtır?", sik, dogru, f"İstenen durum {kirmizi}, tüm durumlar {toplam}; olasılık = {kirmizi}/{toplam} = {dogru_metin}."))
        return uretilen

    if any(k in konu_norm for k in ("turev", "integral", "limit")):
        for i in range(1, 55):
            idx = i + ofset
            a = (idx % 6) + 2
            n = (idx % 4) + 2
            x0 = ((idx + test_no) % 3) + 1
            if i % 3 == 0:
                turev_val = a * n * (x0 ** (n - 1))
                sik, dogru = _siklar_kur(str(turev_val), [str(turev_val + a), str(a * (x0 ** n)), str(max(1, turev_val - n)), str(turev_val + 4)], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] f(x) = {a}x^{n} fonksiyonunun x = {x0} noktasındaki türevi f'({x0}) kaçtır?", sik, dogru, f"f'(x) = {a*n}x^{n-1} olup x={x0} için f'({x0}) = {turev_val}."))
            elif i % 3 == 1:
                lim_val = a * x0 + n + test_no
                sik, dogru = _siklar_kur(str(lim_val), [str(lim_val + 2), str(lim_val - 1), str(a + n), str(a * x0)], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] lim(x→{x0}) ({a}x + {n + test_no}) limitinin değeri kaçtır?", sik, dogru, f"Polinom fonksiyonda doğrudan yerine yazılır: {a}({x0}) + {n + test_no} = {lim_val}."))
            else:
                kats = a * (n + 1)
                alan = a * (2 ** (n + 1))
                sik, dogru = _siklar_kur(str(alan), [str(alan + a), str(alan // 2), str(kats), str(alan + 3)], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] ∫[0→2] ({kats}x^{n}) dx belirli integralinin sonucu kaçtır?", sik, dogru, f"Ters türev {a}x^{n+1}; sınırlar [0,2] için {a}·2^{n+1} - 0 = {alan}."))
        return uretilen

    # Genel Matematik / Denklem / Fonksiyon / Oran-Orantı / Cebir parametrik soruları
    for i in range(1, 55):
        idx = i + ofset
        a = (idx % 6) + 2
        x = (idx % 8) + 2 + test_no
        b = (idx % 9) + test_no
        c = a * x + b
        if i % 2 == 0:
            sik, dogru = _siklar_kur(str(x), [str(x + 1), str(x + 2), str(max(1, x - 1)), str(x + 3)], tur_temiz, idx)
            uretilen.append(_soru(f"[Test {test_no}] '{konu_temiz}' uygulaması: {a}x + {b} = {c} eşitliğini sağlayan x değeri kaçtır?", sik, dogru, f"{a}x = {c} - {b} = {c - b} buradan x = {x} bulunur."))
        else:
            f_val = a * (x + 1) - b
            sik, dogru = _siklar_kur(str(f_val), [str(f_val + a), str(f_val - 2), str(a * x), str(f_val + 3)], tur_temiz, idx)
            uretilen.append(_soru(f"[Test {test_no}] '{konu_temiz}' pratiği: Bir kural f(n) = {a}n - {b} ile tanımlandığına göre f({x + 1}) değeri kaçtır?", sik, dogru, f"n = {x + 1} yerine konursa {a}·({x + 1}) - {b} = {f_val} olur."))
    return uretilen


def _fen_parametrik_sorular(
    ders_norm: str, konu_norm: str, konu_temiz: str, tur_temiz: str, test_no: int = 1
) -> list[dict]:
    uretilen = []
    ofset = (max(1, int(test_no)) - 1) * 53

    if "kalitim" in konu_norm or "genotip" in konu_norm:
        senaryolar = [
            ("Mm × Mm", "Baskın fenotip oranı % kaçtır?", "%75", ["%25", "%50", "%100", "%0"], "MM, Mm, Mm baskın (%75); mm çekinik (%25) oluşur."),
            ("Mm × mm", "Çekinik fenotip (mm) oluşma olasılığı % kaçtır?", "%50", ["%25", "%75", "%100", "%0"], "Çaprazlamada %50 Mm (baskın), %50 mm (çekinik) oluşur."),
            ("MM × mm", "Oluşacak tüm yavruların genotipi nasıldır?", "%100 Melez (Mm)", ["%50 MM, %50 mm", "%100 Saf çekinik", "%75 Mm, %25 mm", "%100 Saf baskın"], "MM'den M, mm'den m gelir; tamamı Mm olur."),
            ("MM × Mm", "Saf baskın (MM) genotip oranı % kaçtır?", "%50", ["%25", "%75", "%100", "%0"], "MM × Mm çaprazlamasından %50 MM, %50 Mm elde edilir."),
        ]
        for i in range(1, 55):
            idx = i + ofset
            cap, soru_ek, dogru_m, yanlislar, acik = senaryolar[(idx + test_no) % len(senaryolar)]
            n_birey = ((idx % 6) + 1) * (20 * test_no + 20)
            if i % 2 == 0:
                sik, d = _siklar_kur(dogru_m, yanlislar, tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no} • #{i}] Bezelyelerde {cap} çaprazlaması yapıldığında {soru_ek}", sik, d, acik))
            else:
                oran = 75 if "%75" in dogru_m else (50 if "%50" in dogru_m else 100)
                adet = (n_birey * oran) // 100
                sik, d = _siklar_kur(str(adet), [str(n_birey // 4), str(max(0, n_birey - adet)), str(adet + 20), str(n_birey)], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no} • #{i}] {cap} çaprazlamasından elde edilen {n_birey} bezelyeden yaklaşık kaç tanesinin '{dogru_m}' oranındaki beklenen sonucu vermesi beklenir?", sik, d, f"{n_birey} · %{oran} = {adet} birey beklenir."))
        return uretilen

    if "dna" in konu_norm or "nukleotid" in konu_norm:
        for i in range(1, 55):
            idx = i + ofset
            toplam = 400 + (idx * 20)
            adenin = 50 + (idx * 3)
            if adenin * 2 >= toplam:
                adenin = toplam // 5
            guanin = (toplam // 2) - adenin
            sik, d = _siklar_kur(str(guanin), [str(adenin), str(guanin + 20), str(toplam // 2), str(max(10, guanin - 15))], tur_temiz, idx)
            uretilen.append(_soru(f"[Test {test_no}] Toplam {toplam} nükleotidli bir DNA molekülünde {adenin} Adenin varsa kaç tane Guanin nükleotidi bulunur?", sik, d, f"A + G = {toplam}/2 = {toplam//2}; G = {toplam//2} - {adenin} = {guanin}."))
        return uretilen

    if "basinc" in konu_norm or "fizik" in ders_norm or "kuvvet" in konu_norm or "makine" in konu_norm:
        for i in range(1, 55):
            idx = i + ofset
            alan = (idx % 5) + 1
            agirlik = alan * ((idx % 7) + 4 + test_no) * 10
            basinc = agirlik // alan
            sik, d = _siklar_kur(f"{basinc} Pa", [f"{basinc * 2} Pa", f"{max(5, basinc // 2)} Pa", f"{agirlik} Pa", f"{basinc + 15} Pa"], tur_temiz, idx)
            uretilen.append(_soru(f"[Test {test_no}] Ağırlığı {agirlik} N ve taban alanı {alan} m² olan bir cismin yatay zemine yaptığı katı basıncı kaç Pascal'dır? (P = F/S)", sik, d, f"Katı basıncı P = {agirlik} / {alan} = {basinc} Pa bulunur."))
        return uretilen

    if "kimya" in ders_norm or "asit" in konu_norm or "madde" in konu_norm:
        ornekler = [
            ("pH = 2", "Kuvvetli asit", ["Baz", "Nötr tuz", "Saf su", "Alkali"], "pH < 7 asit, 0'a yaklaştıkça asitlik artar."),
            ("pH = 12", "Kuvvetli baz", ["Asit", "Nötr çözelti", "Zayıf asit", "Asidik tuz"], "pH > 7 bazdır ve 14'e yaklaştıkça bazlık artar."),
            ("pH = 7", "Nötr", ["Kuvvetli asit", "Kuvvetli baz", "Zayıf asit", "Zayıf baz"], "25°C'de pH = 7 nötr ortamı gösterir."),
        ]
        for i in range(1, 55):
            idx = i + ofset
            if i % 2 == 0:
                ph_m, d_m, y_list, acik = ornekler[idx % len(ornekler)]
                sik, d = _siklar_kur(d_m, y_list, tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no} • #{i}] Laboratuvar ölçümünde {ph_m} olarak belirlenen çözeltinin karakteri nedir?", sik, d, acik))
            else:
                g1 = 12 + idx
                g2 = 18 + (idx % 7)
                u1 = 10 + (idx % 5)
                u2 = (g1 + g2) - u1
                sik, d = _siklar_kur(f"{u2} g", [f"{u2 + 4} g", f"{max(1, u2 - 3)} g", f"{g1 + g2} g", f"{u1 + 2} g"], tur_temiz, idx)
                uretilen.append(_soru(f"[Test {test_no}] Kapalı kapta {g1} g X ile {g2} g Y maddesi artansız tepkimeye girerek {u1} g Z ve bir miktar T oluşturuyor. Oluşan T maddesi kaç gramdır?", sik, d, f"Kütlenin Korunumu: {g1}+{g2} = {u1}+T ⇒ T = {u2} g."))
        return uretilen

    return uretilen


def _elli_soruya_tamamla(
    mevcut_sorular: list[dict],
    ders_temiz: str,
    konu_temiz: str,
    tur_temiz: str,
    ozet_maddeleri: list[str],
    ipucu: str,
    tekrar_onerisi: str,
    hedef_sayisi: int = 50,
    test_no: int = 1,
) -> list[dict]:
    """
    Konu çalışma paketindeki soru sayısını benzersiz, konu ve sınav türüne uygun
    en az 50 soruya tamamlar. test_no (1..4) değiştikçe farklı sorular üretilir.
    """
    t_no = max(1, min(20, int(test_no or 1)))
    sonuc = list(mevcut_sorular or []) if t_no == 1 else []
    gorulen_metinler = {str(s.get("soru", "")).strip() for s in sonuc}

    ders_norm = _norm_tr(ders_temiz)
    konu_norm = _norm_tr(konu_temiz)

    adaylar: list[dict] = []
    if any(k in ders_norm for k in ("matematik", "geometri")) or any(
        k in konu_norm for k in ("ebob", "ekok", "uslu", "karekok", "olasilik", "denklem", "fonksiyon", "turev", "integral", "limit", "polinom", "trigonometri")
    ):
        adaylar.extend(_matematik_parametrik_sorular(konu_norm, konu_temiz, tur_temiz, test_no=t_no))
    elif any(k in ders_norm for k in ("fen", "fizik", "kimya", "biyoloji")) or any(
        k in konu_norm for k in ("kalitim", "genotip", "dna", "basinc", "asit", "madde", "makine")
    ):
        adaylar.extend(_fen_parametrik_sorular(ders_norm, konu_norm, konu_temiz, tur_temiz, test_no=t_no))

    for s in adaylar:
        if len(sonuc) >= hedef_sayisi:
            break
        m = s["soru"].strip()
        if m not in gorulen_metinler:
            gorulen_metinler.add(m)
            sonuc.append(s)

    ozet_havuzu = [m.strip() for m in (ozet_maddeleri or []) if m and m.strip()]
    if ipucu:
        ozet_havuzu.append(ipucu.strip())
    if not ozet_havuzu:
        ozet_havuzu = [
            f"'{konu_temiz}' konusunda temel kavramlar doğru tanımlanmalı ve soru kökündeki anahtar kelimelerle eşleştirilmelidir."
        ]

    test_odaklari = {i: TEST_SEVIYE_ADLARI[i].split("—")[-1].strip() for i in range(1, 21)}
    odak_adi = test_odaklari.get(t_no, f"Test {t_no}")

    soru_kaliplari = [
        ("Kavram Doğrulama", "{ders} — '{konu}' konusuyla ilgili aşağıdaki temel yargılardan hangisi doğrudur?", "Konunun temel ilkesi doğrudan doğru şıkta ifade edilmiştir."),
        ("Soru Çözüm Yaklaşımı", "'{konu}' sorusu çözerken aşağıdaki yaklaşımlardan hangisi hatayı en aza indirir?", "Adım adım kontrol ve kural doğrulaması dikkatsizlik hatalarını önler."),
        ("Hata Analizi", "Denemede '{konu}' sorusunu yanlış yapan bir öğrencinin öncelikle hangisini kontrol etmesi gerekir?", "Yanlışın bilgi eksikliğinden mi işlem/okuma hatasından mı kaynaklandığı ayrıştırılmalıdır."),
        ("Bilgi Uygulama", "'{konu}' başlığındaki temel kuralı günlük soru pratiğine uygularken hangisi geçerlidir?", "Verilenler netleştirildikten sonra konu kuralı uygulanmalıdır."),
        ("Karşılaştırma & Seçim", "{ders} testinde '{konu}' ile ilgili çıkarımlardan hangisi bilimsel/akademik açıdan doğrudur?", "Konu özetindeki temel yargı doğru çıkarımı verir."),
    ]
    yanlis_havuzu = [
        "Soru kökündeki olumsuz ifadeleri (değildir / yanlıştır) okumadan ilk göze çarpan şıkkı işaretlemek.",
        "Konu kurallarını göz ardı ederek yalnızca tahmine dayalı eleme yapmadan işaretlemek.",
        "Verilen bilgileri not etmeden ve birim/kavram kontrolü yapmadan sonuca atlamak.",
        "Yanlış yapılan sorunun çözümünü incelemeden bir sonraki denemeye geçmek.",
        "Sadece ezber cümlelere odaklanıp soru tiplerindeki bağlam farklarını dikkate almamak.",
        "Konu bütünlüğünü bozacak şekilde tek bir detaya takılıp süreyi verimsiz kullanmak.",
    ]

    sayac = 1
    while len(sonuc) < hedef_sayisi:
        karma_idx = sayac + (t_no - 1) * 17
        kalip_ad, kalip_soru, kalip_acik = soru_kaliplari[(karma_idx - 1) % len(soru_kaliplari)]
        hedef_bilgi = ozet_havuzu[(karma_idx - 1) % len(ozet_havuzu)]
        dogru_ifade = f"{hedef_bilgi}"
        if kalip_ad in ("Soru Çözüm Yaklaşımı", "Hata Analizi"):
            dogru_ifade = f"Soru kökünü ve verilenleri netleştirerek şu kuralı uygulamak: {hedef_bilgi}"

        y_bas = (karma_idx - 1) % len(yanlis_havuzu)
        secili_yanlislar = [
            yanlis_havuzu[(y_bas + k) % len(yanlis_havuzu)]
            for k in range(4)
        ]
        sik, dogru = _siklar_kur(dogru_ifade, secili_yanlislar, tur_temiz, karma_idx)
        soru_metni = f"[Test {t_no} ({odak_adi}) • Soru #{len(sonuc) + 1} • {kalip_ad}] " + kalip_soru.format(
            ders=ders_temiz, konu=konu_temiz
        )
        if soru_metni not in gorulen_metinler:
            gorulen_metinler.add(soru_metni)
            sonuc.append(_soru(soru_metni, sik, dogru, f"{kalip_acik} ({hedef_bilgi[:110]})"))
        sayac += 1

    return sonuc


# ===================== YASAL YAYINEVİ PDF ARŞİVİ & PDF BİRLEŞTİRME =====================

YAYINEVI_ARSIV_KLASORU = os.path.join(KONU_PDF_KLASORU, "_yayinevi_arsiv")
YAYINEVI_META_DOSYA = os.path.join(YAYINEVI_ARSIV_KLASORU, "meta.json")


def _yayinevi_meta_oku() -> list[dict]:
    if not os.path.exists(YAYINEVI_META_DOSYA):
        return []
    try:
        with open(YAYINEVI_META_DOSYA, "r", encoding="utf-8") as f:
            veri = json.load(f)
            return veri if isinstance(veri, list) else []
    except Exception:
        return []


def _yayinevi_meta_yaz(kayitlar: list[dict]):
    os.makedirs(YAYINEVI_ARSIV_KLASORU, exist_ok=True)
    with open(YAYINEVI_META_DOSYA, "w", encoding="utf-8") as f:
        json.dump(kayitlar, f, ensure_ascii=False, indent=2)


def yayinevi_pdf_kaydet(
    sinav_turu: str,
    yayinevi_adi: str,
    ders_adi: str,
    konu_adi: str,
    dosya_bytes: bytes,
    dosya_adi: str,
) -> dict:
    """Öğretmenin elindeki yasal yayınevi PDF'ini kaynak etiketiyle arşive kaydeder."""
    if not dosya_bytes or dosya_bytes[:4] != b"%PDF":
        raise ValueError("Lütfen geçerli bir PDF (.pdf) dosyası yükleyin.")
    tur = (sinav_turu or "LGS").strip().upper()
    yayinevi = (yayinevi_adi or "Yüklenen Kaynak").strip()[:80]
    ders = (ders_adi or "Genel").strip()[:80]
    konu = (konu_adi or "Deneme / Karma").strip()[:150]
    hedef_klasor = os.path.join(YAYINEVI_ARSIV_KLASORU, tur)
    os.makedirs(hedef_klasor, exist_ok=True)

    benzersiz = hashlib.sha256(dosya_bytes[:2048] + dosya_adi.encode("utf-8")).hexdigest()[:8]
    guvenli_ad = f"{_guvenli_dosya_parcasi(yayinevi)}_{_guvenli_dosya_parcasi(ders)}_{_guvenli_dosya_parcasi(konu)}_{benzersiz}.pdf"
    tam_yol = os.path.join(hedef_klasor, guvenli_ad)
    with open(tam_yol, "wb") as f:
        f.write(dosya_bytes)

    kayit = {
        "id": benzersiz,
        "sinav_turu": tur,
        "yayinevi": yayinevi,
        "ders_adi": ders,
        "konu_adi": konu,
        "dosya_adi": guvenli_ad,
        "goreli_yol": os.path.relpath(tam_yol, PROJE_KOKU).replace("\\", "/"),
    }
    kayitlar = [k for k in _yayinevi_meta_oku() if k.get("id") != benzersiz]
    kayitlar.insert(0, kayit)
    _yayinevi_meta_yaz(kayitlar)
    return kayit


def yayinevi_pdflerini_listele(sinav_turu: str | None = None) -> list[dict]:
    tur = (sinav_turu or "").strip().upper()
    sonuc = []
    for k in _yayinevi_meta_oku():
        tam_yol = os.path.join(PROJE_KOKU, k.get("goreli_yol", ""))
        if not os.path.exists(tam_yol):
            continue
        if tur and k.get("sinav_turu", "").upper() != tur:
            continue
        sonuc.append(k)
    return sonuc


def pdf_dosyalarini_harmanla_birlestir(pdf_yollari: list[str]) -> bytes:
    """
    Seçilen hazır veya yüklenmiş PDF dosyalarını `pdfunite` ile tek bir birleşik PDF'te harmanlar.
    """
    gecerli = [os.path.abspath(p) for p in (pdf_yollari or []) if p and os.path.exists(p)]
    if not gecerli:
        raise ValueError("Harmanlanacak geçerli PDF dosyası bulunamadı.")
    if len(gecerli) == 1:
        with open(gecerli[0], "rb") as f:
            return f.read()

    pdfunite_bin = shutil.which("pdfunite")
    if not pdfunite_bin:
        raise RuntimeError("Sistemde PDF birleştirme aracı (pdfunite) bulunamadı.")

    with tempfile.TemporaryDirectory() as tmpdir:
        cikis_yolu = os.path.join(tmpdir, "harman_birlesik.pdf")
        res = subprocess.run(
            [pdfunite_bin, *gecerli, cikis_yolu],
            capture_output=True,
            timeout=30,
            check=False,
        )
        if res.returncode == 0 and os.path.exists(cikis_yolu):
            with open(cikis_yolu, "rb") as f:
                return f.read()
        raise RuntimeError(f"PDF birleştirme hatası: {res.stderr.decode('utf-8', errors='ignore')}")


def konu_calisma_paketi_uret(
    ders_adi: str,
    konu_adi: str,
    sinav_turu: str = "LGS",
    hedef_soru_sayisi: int = 50,
    test_no: int = 1,
    ogrenci_id: int | None = None,
    dogru: float = 0.0,
    yanlis: float = 1.0,
    bos: float = 0.0,
    gecmisi_kaydet: bool = False,
    tekrarsiz: bool = True,
    havuz_modu: str = "genel",
    ek_haric_hashler: set[str] | None = None,
) -> dict:
    """
    Verilen (ders_adi, konu_adi, test_no) için konu tekrarı, şema, çözümlü örnek,
    sınav ipucu ve öğrencinin eksiğine göre kolaydan zora sıralı tekrarsız test döndürür.
    """
    ders_temiz = (ders_adi or "Genel Ders").strip()
    konu_temiz = (konu_adi or "Temel Kavramlar").strip()
    tur_temiz = (sinav_turu or "LGS").strip().upper()
    if tur_temiz in ("YKS", "ARA"):
        tur_temiz = "AYT" if ders_temiz.upper().startswith("AYT") else "TYT"
    konu_norm = _norm_tr(konu_temiz)
    arama_metni = _norm_tr(f"{ders_temiz} {konu_temiz}")
    t_no = max(1, min(20, int(test_no or 1)))

    secilen = None
    en_iyi_skor = 0.0
    for anahtarlar, paket in KONU_ICERIK_BANKASI:
        skor = 0.0
        for k in anahtarlar:
            if k in konu_norm:
                skor += 2.0
                if konu_norm.startswith(k):
                    skor += 1.0
            elif k in arama_metni:
                skor += 1.0
        if skor > 0:
            sik_sayisi = len(paket["sorular"][0]["siklar"]) if paket.get("sorular") else 4
            if tur_temiz in ("TYT", "AYT") and sik_sayisi == 5:
                skor += 0.25
            elif tur_temiz == "LGS" and sik_sayisi == 4:
                skor += 0.25
        if skor > en_iyi_skor:
            en_iyi_skor = skor
            secilen = paket

    tekrar_onerisi = tekrar_onerisi_getir(ders_temiz)
    gorulen_hashler = (
        ogrenci_gorulen_sorulari_getir(ogrenci_id)
        if (ogrenci_id and tekrarsiz)
        else set()
    )

    if secilen is not None:
        sorular_tam = konu_icin_zengin_sorular_uret(
            secilen_paket=secilen,
            ders_temiz=ders_temiz,
            konu_temiz=konu_temiz,
            tur_temiz=tur_temiz,
            hedef_sayisi=hedef_soru_sayisi,
            test_no=t_no,
            gorulen_hashler=gorulen_hashler,
            dogru=dogru,
            yanlis=yanlis,
            bos=bos,
            havuz_modu=havuz_modu,
            ek_haric_hashler=ek_haric_hashler,
        )
        if gecmisi_kaydet and ogrenci_id:
            ogrenci_sorularini_kaydet(
                ogrenci_id=ogrenci_id,
                sinav_turu=tur_temiz,
                ders_adi=ders_temiz,
                konu_adi=konu_temiz,
                sorular=sorular_tam,
                kaynak_etiket=f"Test {t_no}",
            )
        return {
            "ders_adi": ders_temiz,
            "konu_adi": konu_temiz,
            "sinav_turu": tur_temiz,
            "test_no": t_no,
            "test_baslik": TEST_SEVIYE_ADLARI.get(t_no, f"Test {t_no}"),
            "baslik": secilen["baslik"],
            "ozet_maddeleri": list(secilen["ozet_maddeleri"]),
            "sema": dict(secilen.get("sema") or {}),
            "ornek_soru": secilen["ornek_soru"],
            "ornek_adimlari": list(secilen.get("ornek_adimlari") or []),
            "ornek_cozum": secilen["ornek_cozum"],
            "ipucu": secilen["ipucu"],
            "puf_noktalar": list(secilen.get("puf_noktalar") or []),
            "hizli_cozum_taktikleri": list(secilen.get("hizli_cozum_taktikleri") or []),
            "sinav_tuzagi": secilen.get("sinav_tuzagi") or "",
            "tekrar_onerisi": tekrar_onerisi,
            "sorular": sorular_tam,
        }

    # Özel / katalog dışı konu girildiğinde güvenli konu tekrarı + çok katmanlı tekrarsız test
    ozet_maddeleri = [
        f"Temel Çerçeve: '{konu_temiz}' başlığının ana tanımlarını, temel kurallarını ve ilişkili kavramlarını tek sayfada şemalaştır.",
        "Kavram Ayrımı: Birbirine benzeyen terimleri (tanım, şart ve istisna durumlarıyla) karşılaştırmalı olarak yan yana yaz.",
        "Hata Analizi: Denemede yanlış veya boş bıraktığın soruları yeniden inceleyip bilgi eksiği mi okuma hatası mı olduğunu işaretle.",
        "Kazanım → Yeni Nesil Geçişi: Önce doğrudan kural uygulatan 5–10 temel soruda tam doğruluk sağla, ardından yorum ve paragraf/şekil sorularına geç.",
        f"Çalışma Planı: {tekrar_onerisi}",
    ]
    sema = {
        "baslik": f"{konu_temiz} — Konu Pekiştirme ve Çözüm Akış Şeması",
        "tip": "akis",
        "adimlar": [
            {"adim": "1. Kavram", "baslik": "Temel Tanım & Kural", "detay": "Anahtar kelimeleri ve formülü netleştir"},
            {"adim": "2. Ayrım", "baslik": "İstisna & Şartları Kontrol Et", "detay": "Olumlu/olumsuz soru köküne odaklan"},
            {"adim": "3. Uygulama", "baslik": "Adım Adım Çözüm Kur", "detay": "Verilenleri alt alta yazıp kuralı uygula"},
            {"adim": "4. Sağlama", "baslik": "Hata Defteri & Tekrar", "detay": "Yanlış nedenini 1 cümleyle not al"},
        ],
    }
    ipucu = f"'{konu_temiz}' başlığında önce soru kökünü ve verilen şartları işaretle; şık elemeyle doğruluğu test et."
    puf_noktalar = [
        "Soru kökündeki 'kesinlikle, yalnızca, değildir, ulaşılamaz' ifadelerini daire içine alarak okumaya başla.",
        "Uzun sorularda verilen verileri madde madde kenara yaz; zihinden işlem yaparken birim veya işaret kaçırma.",
        "Bir kavram sorusunda iki şık arasında kalırsan, konunun temel tanımına dönüp istisna şartını kontrol et.",
        "Yanlış yaptığın sorunun çözümünü sadece okuma; kalemi eline alıp sıfırdan kendin tekrar çöz.",
    ]
    hizli_cozum_taktikleri = [
        "Şık Eleme Kısayolu: Sorunun kuralına aykırı tek bir örnek bularak hemen 2–3 çeldirici şıkkı ele.",
        "Uç Değer Testi: Sayısal veya mantıksal sorularda kolay ve sınır değerleri (0, 1, en küçük/en büyük) deneyerek kuralı doğrula.",
        "Turlama Tekniği: 60–75 saniyede çözüme yaklaşamadığın soruya işaret koyup geç; ikinci turda taze gözle çok daha hızlı çözersin.",
    ]
    sinav_tuzagi = f"'{konu_temiz}' sorularında en sık hata, soru kökündeki olumsuz ifadeyi veya özel koşulu gözden kaçırmaktan kaynaklanır."
    ornek_adimlari = [
        "1. Verilenleri ve İsteneni Ayır: Soruda verilen sayısal/sözel bilgileri ve soru kökünün tam olarak ne istediğini çiz.",
        "2. Temel Kuralı Hatırla: Konunun ana formülünü veya kuralını soru üzerine kısaca yaz.",
        "3. Adım Adım Uygula ve Ele: Bulduğun ara sonucu şıklarla karşılaştırıp çeldiricileri ele.",
        "4. Son Kontrol: Bulduğun sonucun soru kökündeki birim/koşul ile uyumlu olduğunu doğrula.",
    ]
    fallback_paket = {
        "ozet_maddeleri": ozet_maddeleri,
        "puf_noktalar": puf_noktalar,
        "hizli_cozum_taktikleri": hizli_cozum_taktikleri,
        "sinav_tuzagi": sinav_tuzagi,
        "sema": sema,
        "sorular": [],
    }
    sorular_tam = konu_icin_zengin_sorular_uret(
        secilen_paket=fallback_paket,
        ders_temiz=ders_temiz,
        konu_temiz=konu_temiz,
        tur_temiz=tur_temiz,
        hedef_sayisi=hedef_soru_sayisi,
        test_no=t_no,
        gorulen_hashler=gorulen_hashler,
        dogru=dogru,
        yanlis=yanlis,
        bos=bos,
        havuz_modu=havuz_modu,
        ek_haric_hashler=ek_haric_hashler,
    )
    if gecmisi_kaydet and ogrenci_id:
        ogrenci_sorularini_kaydet(
            ogrenci_id=ogrenci_id,
            sinav_turu=tur_temiz,
            ders_adi=ders_temiz,
            konu_adi=konu_temiz,
            sorular=sorular_tam,
            kaynak_etiket=f"Test {t_no}",
        )

    return {
        "ders_adi": ders_temiz,
        "konu_adi": konu_temiz,
        "sinav_turu": tur_temiz,
        "test_no": t_no,
        "test_baslik": TEST_SEVIYE_ADLARI.get(t_no, f"Test {t_no}"),
        "baslik": f"{ders_temiz} — {konu_temiz}",
        "ozet_maddeleri": ozet_maddeleri,
        "sema": sema,
        "ornek_soru": f"{ders_temiz} dersinde '{konu_temiz}' konusuyla ilgili bir soru çözerken izlenmesi gereken en doğru çözüm adımları nelerdir?",
        "ornek_adimlari": ornek_adimlari,
        "ornek_cozum": "Soru kökündeki anahtar kavramları ve verilen bilgileri alt alta yazmak, ardından bilinen kuralla adım adım sonuca ulaşıp sağlama yapmaktır.",
        "ipucu": ipucu,
        "puf_noktalar": puf_noktalar,
        "hizli_cozum_taktikleri": hizli_cozum_taktikleri,
        "sinav_tuzagi": sinav_tuzagi,
        "tekrar_onerisi": tekrar_onerisi,
        "sorular": sorular_tam,
    }


def harmanlanmis_pdf_paketi_uret(
    konu_kalemleri: list[dict],
    test_nolar: list[int] | None = None,
    toplam_soru: int = 50,
    ogrenci_id: int | None = None,
    tekrarsiz: bool = True,
    gecmisi_kaydet: bool = True,
) -> dict:
    """
    Birden fazla testten (örn. Test 1 + Test 4) ve/veya öğrencinin birden fazla eksik
    konusundan soruları harmanlayarak tekrarsız, kolaydan zora sıralı YENİ bir çalışma paketi üretir.
    """
    if not konu_kalemleri:
        konu_kalemleri = [{"ders_adi": "Matematik", "konu_adi": "Üslü İfadeler", "sinav_turu": "LGS"}]
    secili_testler = sorted({max(1, min(4, int(t))) for t in (test_nolar or [1, 4])}) or [1, 4]
    hedef_n = max(10, min(100, int(toplam_soru or 50)))

    gorulen = ogrenci_gorulen_sorulari_getir(ogrenci_id) if (ogrenci_id and tekrarsiz) else set()
    toplanan_havuz: list[dict] = []
    gorulen_bu_paket: set[str] = set()
    ilk_paket = None

    kalem_basi = max(15, (hedef_n // max(1, len(konu_kalemleri) * len(secili_testler))) + 12)
    for kalem in konu_kalemleri:
        d_ad = kalem.get("ders_adi", "Genel Ders")
        k_ad = kalem.get("konu_adi", "Temel Kavramlar")
        s_tur = kalem.get("sinav_turu", "LGS")
        for t_no in secili_testler:
            pkt = konu_calisma_paketi_uret(
                ders_adi=d_ad,
                konu_adi=k_ad,
                sinav_turu=s_tur,
                hedef_soru_sayisi=kalem_basi,
                test_no=t_no,
                ogrenci_id=ogrenci_id,
                dogru=kalem.get("dogru", 0),
                yanlis=kalem.get("yanlis", 1),
                bos=kalem.get("bos", 0),
                gecmisi_kaydet=False,
                tekrarsiz=tekrarsiz,
            )
            if ilk_paket is None:
                ilk_paket = pkt
            for s in pkt.get("sorular", []):
                h = s.get("soru_hash") or soru_imzasi_uret(s["soru"])
                if h in gorulen_bu_paket:
                    continue
                if tekrarsiz and h in gorulen:
                    continue
                gorulen_bu_paket.add(h)
                kopya = dict(s)
                kopya["kaynak_test"] = f"Test {t_no}"
                kopya["kaynak_konu"] = k_ad
                toplanan_havuz.append(kopya)

    if len(toplanan_havuz) < hedef_n:
        for kalem in konu_kalemleri:
            ek = konu_calisma_paketi_uret(
                ders_adi=kalem.get("ders_adi", "Genel Ders"),
                konu_adi=kalem.get("konu_adi", "Temel Kavramlar"),
                sinav_turu=kalem.get("sinav_turu", "LGS"),
                hedef_soru_sayisi=hedef_n,
                test_no=5 + (len(gorulen) % 4),
                ogrenci_id=ogrenci_id,
                dogru=kalem.get("dogru", 0),
                yanlis=kalem.get("yanlis", 1),
                bos=kalem.get("bos", 0),
                gecmisi_kaydet=False,
                tekrarsiz=tekrarsiz,
            )
            for s in ek.get("sorular", []):
                h = s.get("soru_hash") or soru_imzasi_uret(s["soru"])
                if h not in gorulen_bu_paket and (not tekrarsiz or h not in gorulen):
                    gorulen_bu_paket.add(h)
                    kopya = dict(s)
                    kopya["kaynak_test"] = "Ek Harman"
                    kopya["kaynak_konu"] = kalem.get("konu_adi", "")
                    toplanan_havuz.append(kopya)

    kovalar = {1: [], 2: [], 3: [], 4: []}
    for s in toplanan_havuz:
        kovalar[max(1, min(4, int(s.get("zorluk") or 2)))].append(s)

    secilen_sorular: list[dict] = []
    hedef_oran = {1: 0.22, 2: 0.26, 3: 0.32, 4: 0.20}
    for z in (1, 2, 3, 4):
        adet = max(1, int(hedef_n * hedef_oran[z]))
        secilen_sorular.extend(kovalar[z][:adet])
    secili_h = {s.get("soru_hash") or soru_imzasi_uret(s["soru"]) for s in secilen_sorular}
    for z in (1, 2, 3, 4):
        for s in kovalar[z]:
            if len(secilen_sorular) >= hedef_n:
                break
            h = s.get("soru_hash") or soru_imzasi_uret(s["soru"])
            if h not in secili_h:
                secilen_sorular.append(s)
                secili_h.add(h)
    secilen_sorular = secilen_sorular[:hedef_n]
    secilen_sorular.sort(key=lambda x: int(x.get("zorluk") or 2))

    konu_basliklari = ", ".join(k.get("konu_adi", "") for k in konu_kalemleri[:3])
    if len(konu_kalemleri) > 3:
        konu_basliklari += f" (+{len(konu_kalemleri) - 3} konu)"
    test_etiketi = " + ".join(f"Test {t}" for t in secili_testler)

    if gecmisi_kaydet and ogrenci_id and secilen_sorular:
        ogrenci_sorularini_kaydet(
            ogrenci_id=ogrenci_id,
            sinav_turu=(ilk_paket or {}).get("sinav_turu", "LGS"),
            ders_adi=(ilk_paket or {}).get("ders_adi", "Karma"),
            konu_adi=konu_basliklari[:180],
            sorular=secilen_sorular,
            kaynak_etiket=f"Harman ({test_etiketi})",
        )

    base = ilk_paket or {}
    return {
        "ders_adi": base.get("ders_adi", "Karma") if len({k.get("ders_adi") for k in konu_kalemleri}) == 1 else "Karma Eksik Giderme",
        "konu_adi": f"{konu_basliklari} [Harman: {test_etiketi}]",
        "sinav_turu": base.get("sinav_turu", "LGS"),
        "test_no": secili_testler[0],
        "test_baslik": f"Harmanlanmış Özel PDF ({test_etiketi} • Kolaydan Zora)",
        "baslik": f"Harmanlanmış Çalışma Paketi ({test_etiketi})",
        "ozet_maddeleri": list(base.get("ozet_maddeleri") or []),
        "sema": dict(base.get("sema") or {}),
        "ornek_soru": base.get("ornek_soru", ""),
        "ornek_adimlari": list(base.get("ornek_adimlari") or []),
        "ornek_cozum": base.get("ornek_cozum", ""),
        "ipucu": base.get("ipucu", ""),
        "puf_noktalar": list(base.get("puf_noktalar") or []),
        "hizli_cozum_taktikleri": list(base.get("hizli_cozum_taktikleri") or []),
        "sinav_tuzagi": base.get("sinav_tuzagi", ""),
        "tekrar_onerisi": base.get("tekrar_onerisi", ""),
        "sorular": secilen_sorular,
    }


def _pdf_ascii_hazirla(metin: str) -> str:
    """Saf Python PDF'inde WinAnsi/Helvetica uyumlu ASCII metin donusumu (parantez kacisi haric)."""
    s = str(metin or "")
    coklu = {
        "√": "kok",
        "°": " derece",
        "±": "+/-",
        "¹": "^1",
        "²": "^2",
        "³": "^3",
        "⁰": "^0",
        "⁴": "^4",
        "⁵": "^5",
        "⁶": "^6",
        "⁷": "^7",
        "⁸": "^8",
        "⁺": "+",
        "⁻": "-",
        "⁽": "(",
        "⁾": ")",
        "ⁿ": "^n",
        "ˣ": "^x",
        "ʸ": "^y",
        "ᵇ": "^b",
        "₀": "0",
        "₁": "1",
        "₂": "2",
        "₃": "3",
        "₄": "4",
        "₅": "5",
        "₆": "6",
        "₇": "7",
        "₈": "8",
        "₉": "9",
        "₊": "+",
        "₋": "-",
        "ₐ": "a",
        "ₙ": "n",
        "ₚ": "p",
        "ₖ": "k",
        "ᵣ": "r",
        "ₘ": "m",
        "·": "*",
        "×": "x",
        "Δ": "Delta",
        "Σ": "Sigma",
        "Φ": "Fi",
        "λ": "lambda",
        "ω": "omega",
        "μ": "mu",
        "π": "pi",
        "→": "->",
        "↔": "<->",
        "⇌": "<=>",
        "⇒": "=>",
        "⇔": "<=>",
        "⊥": " dik ",
        "≈": "~=",
        "∝": " orantili ",
        "↑": "(artar)",
        "↓": "(azalir)",
        "∘": " o ",
        "¬": "degil ",
        "∧": " ve ",
        "∩": " kesisim ",
        "∪": " birlesim ",
        "∫": "integral ",
        "≠": "!=",
        "≡": "=",
        "≤": "<=",
        "≥": ">=",
        "⚠": "",
        "\ufe0f": "",
        "—": "-",
        "–": "-",
        "•": "*",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "…": "...",
        "ô": "o",
    }
    for k, v in coklu.items():
        s = s.replace(k, v)
    donusum = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")
    return s.translate(donusum).encode("ascii", "replace").decode("ascii")


def _pdf_metin_temizle(metin: str) -> str:
    """PDF literal string (...) icinde guvenli kacis uygular."""
    s = _pdf_ascii_hazirla(metin)
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf_metin_sar(metin: str, genislik: int = 84) -> list[str]:
    temiz = _pdf_ascii_hazirla(metin)
    if not temiz.strip():
        return [""]
    satirlar: list[str] = []
    for paragraf in temiz.split("\n"):
        if not paragraf.strip():
            continue
        sarilmis = textwrap.wrap(paragraf, width=genislik, break_long_words=True, break_on_hyphens=False) or [""]
        satirlar.extend(_pdf_metin_temizle(sat) for sat in sarilmis)
    return satirlar or [""]


def _pdf_belgesi_derle(sayfa_komutlari: list[list[str]]) -> bytes:
    """Sayfa PDF stream komut listelerinden tam gecerli A4 PDF bytes uretir."""
    if not sayfa_komutlari:
        sayfa_komutlari = [["BT /F2 12 Tf 45 780 Td (Konu Calisma Kagidi) Tj ET"]]

    objeler = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
    ]
    sayfa_idler = []
    sonraki_id = 5
    icerik_objeleri = []

    for komutlar in sayfa_komutlari:
        sayfa_id = sonraki_id
        icerik_id = sonraki_id + 1
        sonraki_id += 2
        sayfa_idler.append(sayfa_id)

        akis = "\n".join(komutlar).encode("latin-1", errors="replace")
        icerik_objeleri.append(
            f"{sayfa_id} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {icerik_id} 0 R >> endobj\n".encode("ascii")
        )
        icerik_objeleri.append(
            f"{icerik_id} 0 obj << /Length {len(akis)} >> stream\n".encode("ascii")
            + akis
            + b"\nendstream\nendobj\n"
        )

    kids = " ".join(f"{pid} 0 R" for pid in sayfa_idler)
    objeler.append(f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {len(sayfa_idler)} >> endobj\n")
    objeler.append("3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    objeler.append("4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n")

    parcalar = [b"%PDF-1.4\n"]
    ofsetler = [0]
    for o in objeler:
        ofsetler.append(sum(len(p) for p in parcalar))
        parcalar.append(o.encode("ascii"))
    for o in icerik_objeleri:
        ofsetler.append(sum(len(p) for p in parcalar))
        parcalar.append(o)

    xref_pos = sum(len(p) for p in parcalar)
    toplam = len(ofsetler)
    xref = [f"xref\n0 {toplam}\n0000000000 65535 f \n".encode("ascii")]
    for off in ofsetler[1:]:
        xref.append(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = (
        f"trailer << /Size {toplam} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")
    return b"".join(parcalar + xref + [trailer])


def _saf_python_basit_pdf(satirlar: list[str]) -> bytes:
    """Genel metin listesini temiz baslikli cok sayfali A4 PDF'e donusturur."""
    sarilmis: list[str] = []
    for satir in (satirlar or []):
        s = str(satir or "")
        if not s.strip():
            sarilmis.append("")
        else:
            sarilmis.extend(_pdf_metin_sar(s, genislik=88))

    gruplar = [sarilmis[i : i + 45] for i in range(0, max(1, len(sarilmis)), 45)]
    sayfalar = []
    toplam_s = len(gruplar)
    for s_no, grup in enumerate(gruplar, 1):
        k = [
            "0.19 0.18 0.51 rg 36 812 523 3 re f",
            "0.19 0.18 0.51 rg BT /F2 8.5 Tf 36 820 Td (Kariyer & Sinav Planlama Platformu) Tj ET",
        ]
        y = 788.0
        for satir in grup:
            k.append(f"0.06 0.09 0.16 rg BT /F1 9.5 Tf 42 {y:.1f} Td ({satir}) Tj ET")
            y -= 15.8
        k.append("0.88 0.91 0.94 RG 0.7 w 36 38 m 559 38 l S")
        k.append(f"0.39 0.45 0.55 rg BT /F1 8 Tf 505 24 Td (Sayfa {s_no} / {toplam_s}) Tj ET")
        sayfalar.append(k)
    return _pdf_belgesi_derle(sayfalar)


def konu_test_pdf_bytes_uret(
    paket: dict, test_no: int = 1, cevap_anahtari: bool = True
) -> bytes:
    """
    Dikkat cekici, renkli odak kutularina, soru kartlarina, isaretleme baloncuklarina
    ve 5 sutunlu hizli cevap anahtari tablosuna sahip A4 PDF calisma kagidi uretir.
    """
    tur = (paket.get("sinav_turu") or "LGS").upper()
    paletler = {
        "LGS": {
            "ana": (0.192, 0.180, 0.506),      # Deep Indigo #312E81
            "vurgu": (0.851, 0.467, 0.024),    # Amber #D97706
            "acik": (0.933, 0.949, 1.000),     # #EEF2FF
        },
        "TYT": {
            "ana": (0.118, 0.227, 0.541),      # Royal Blue #1E3A8A
            "vurgu": (0.020, 0.588, 0.412),    # Emerald #059669
            "acik": (0.937, 0.965, 1.000),     # #EFF6FF
        },
        "AYT": {
            "ana": (0.298, 0.114, 0.584),      # Deep Violet #4C1D95
            "vurgu": (0.051, 0.580, 0.533),    # Teal #0D9488
            "acik": (0.961, 0.953, 1.000),     # #F5F3FF
        },
    }
    p = paletler.get(tur, paletler["LGS"])
    ana_r, ana_g, ana_b = p["ana"]
    vrg_r, vrg_g, vrg_b = p["vurgu"]
    ack_r, ack_g, ack_b = p["acik"]

    sorular = paket.get("sorular", [])
    test_baslik = paket.get("test_baslik") or f"Test {test_no}"
    ust_bilgi = _pdf_metin_temizle(f"{tur} | {paket.get('ders_adi', '')} - {paket.get('konu_adi', '')}")
    alt_bilgi = _pdf_metin_temizle(f"{test_baslik}  *  {len(sorular)} SORU  *  ODAK CALISMA KAGIDI")

    sayfalar: list[list[str]] = []
    aktif: list[str] = []
    y = 790.0
    ALT_SINIR = 58.0

    def yeni_sayfa(baslik_seridi: bool = True):
        nonlocal aktif, y
        if aktif:
            sayfalar.append(aktif)
        aktif = []
        if baslik_seridi:
            aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg 36 812 523 3 re f")
            aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 8.5 Tf 36 820 Td ({ust_bilgi[:82]}) Tj ET")
            aktif.append(f"{vrg_r:.3f} {vrg_g:.3f} {vrg_b:.3f} rg BT /F2 8.5 Tf 460 820 Td (TEST {test_no} - {len(sorular)} SORU) Tj ET")
            y = 794.0
        else:
            y = 806.0

    def kutu_ciz(x: float, ust_y: float, w: float, h: float, fill_rgb, border_rgb=None, sol_serit_rgb=None):
        alt_y = ust_y - h
        fr, fg, fb = fill_rgb
        aktif.append(f"{fr:.3f} {fg:.3f} {fb:.3f} rg {x:.1f} {alt_y:.1f} {w:.1f} {h:.1f} re f")
        if border_rgb:
            br, bg, bb = border_rgb
            aktif.append(f"{br:.3f} {bg:.3f} {bb:.3f} RG 0.75 w {x:.1f} {alt_y:.1f} {w:.1f} {h:.1f} re S")
        if sol_serit_rgb:
            sr, sg, sb = sol_serit_rgb
            aktif.append(f"{sr:.3f} {sg:.3f} {sb:.3f} rg {x:.1f} {alt_y:.1f} 4.0 {h:.1f} re f")

    def bolum_kutusu_ciz(
        baslik: str,
        satir_kayitlari: list[tuple[str, bool]],
        fill_rgb,
        border_rgb,
        serit_rgb,
        baslik_rgb,
        metin_rgb,
        satir_h: float = 11.8,
    ):
        nonlocal y
        if not satir_kayitlari:
            return
        idx = 0
        ilk_parca = True
        while idx < len(satir_kayitlari):
            if y - 54.0 < ALT_SINIR:
                yeni_sayfa(baslik_seridi=True)
            kapasite = max(2, int((y - ALT_SINIR - 28.0) // satir_h))
            parca = satir_kayitlari[idx : idx + kapasite]
            idx += len(parca)
            kutu_h = 24.0 + len(parca) * satir_h + 4.0
            kutu_ciz(36, y, 523, kutu_h, fill_rgb, border_rgb, serit_rgb)
            gosterim_baslik = baslik if ilk_parca else f"{baslik} (Devam)"
            aktif.append(
                f"{baslik_rgb[0]:.3f} {baslik_rgb[1]:.3f} {baslik_rgb[2]:.3f} rg "
                f"BT /F2 9.4 Tf 48 {y - 14:.1f} Td ({_pdf_metin_temizle(gosterim_baslik)}) Tj ET"
            )
            cy = y - 28.0
            for sat, kalin in parca:
                fnt = "/F2" if kalin else "/F1"
                aktif.append(
                    f"{metin_rgb[0]:.3f} {metin_rgb[1]:.3f} {metin_rgb[2]:.3f} rg "
                    f"BT {fnt} 8.4 Tf 48 {cy:.1f} Td ({sat}) Tj ET"
                )
                cy -= satir_h
            y -= (kutu_h + 8.0)
            ilk_parca = False

    def sema_satirlari_uret(sema: dict) -> list[tuple[str, bool]]:
        if not sema:
            return []
        satirlar: list[tuple[str, bool]] = []
        tip = sema.get("tip", "")
        if tip == "akis":
            for i, ad in enumerate(sema.get("adimlar", []), 1):
                for j, s in enumerate(_pdf_metin_sar(f"[{ad.get('adim', i)}] {ad.get('baslik', '')}  ->  {ad.get('detay', '')}", genislik=84)):
                    satirlar.append((s, j == 0))
        elif tip == "hiyerarsi":
            kok = sema.get("kok", "")
            if kok:
                for s in _pdf_metin_sar(f"MERKEZ: {kok}", genislik=84):
                    satirlar.append((s, True))
            for dal in sema.get("dallar", []):
                etiket = f" ({dal.get('etiket')})" if dal.get("etiket") else ""
                for s in _pdf_metin_sar(f"  + {dal.get('baslik', '')}{etiket}:", genislik=84):
                    satirlar.append((s, True))
                for m in dal.get("maddeler", []):
                    for s in _pdf_metin_sar(f"      - {m}", genislik=82):
                        satirlar.append((s, False))
        elif tip == "karsilastirma":
            sutunlar = sema.get("sutunlar", [])
            if sutunlar:
                for s in _pdf_metin_sar(" | ".join(str(c) for c in sutunlar), genislik=84):
                    satirlar.append((s, True))
            for row in sema.get("satirlar", []):
                metin = " | ".join(str(c) for c in row)
                for j, s in enumerate(_pdf_metin_sar(f"* {metin}", genislik=84)):
                    satirlar.append((s, j == 0))
        elif tip == "formul":
            for kart in sema.get("kartlar", []):
                for j, s in enumerate(_pdf_metin_sar(f"[{kart.get('baslik', '')}] {kart.get('formul', '')}", genislik=84)):
                    satirlar.append((s, j == 0))
                if kart.get("aciklama"):
                    for s in _pdf_metin_sar(f"    -> {kart.get('aciklama', '')}", genislik=82):
                        satirlar.append((s, False))
        return satirlar

    # ---- SAYFA 1+: KAPAK SERIDI + GENISLETILMIS OZET, SEMA, COZUMLU ORNEK, SINAV IPUCU ----
    yeni_sayfa(baslik_seridi=False)

    # Koyu ust banner
    kutu_ciz(36, 812, 523, 56, (ana_r, ana_g, ana_b))
    aktif.append(f"{vrg_r:.3f} {vrg_g:.3f} {vrg_b:.3f} rg 36 756 523 4 re f")
    aktif.append(f"1 1 1 rg BT /F2 13 Tf 50 790 Td ({ust_bilgi[:66]}) Tj ET")
    aktif.append(f"0.93 0.95 1.0 rg BT /F2 9.2 Tf 50 770 Td ({alt_bilgi[:86]}) Tj ET")
    y = 744.0

    # 1. KONU TEKRARI OZETI (Genisletilmis)
    ozet_kayitlari: list[tuple[str, bool]] = []
    for m in paket.get("ozet_maddeleri", []):
        for j, sat in enumerate(_pdf_metin_sar(f"* {m}", genislik=84)):
            ozet_kayitlari.append((sat, j == 0))
    bolum_kutusu_ciz(
        "KONU TEKRARI OZETI (GENISLETILMIS)",
        ozet_kayitlari,
        (0.973, 0.980, 0.988),
        (0.820, 0.855, 0.910),
        (ana_r, ana_g, ana_b),
        (ana_r, ana_g, ana_b),
        (0.12, 0.16, 0.24),
    )

    # 2. KONUSUNA GORE SEMA
    sema = paket.get("sema") or {}
    sema_kayitlari = sema_satirlari_uret(sema)
    if sema_kayitlari:
        sema_baslik = f"KONU SEMASI: {sema.get('baslik', 'Kavram & Surec Semasi')}"
        bolum_kutusu_ciz(
            sema_baslik,
            sema_kayitlari,
            (0.937, 0.965, 1.000),
            (0.749, 0.859, 0.996),
            (0.145, 0.388, 0.922),
            (0.118, 0.251, 0.686),
            (0.094, 0.173, 0.365),
        )

    # 3. COZUMLU ORNEK (Adim Adim Net Anlatim)
    orn_kayitlari: list[tuple[str, bool]] = []
    for j, sat in enumerate(_pdf_metin_sar(f"Soru: {paket.get('ornek_soru', '')}", genislik=84)):
        orn_kayitlari.append((sat, j == 0))
    adimlar = paket.get("ornek_adimlari") or []
    if adimlar:
        for adim in adimlar:
            for j, sat in enumerate(_pdf_metin_sar(f"  {adim}", genislik=84)):
                orn_kayitlari.append((sat, j == 0))
    else:
        for j, sat in enumerate(_pdf_metin_sar(f"Cozum: {paket.get('ornek_cozum', '')}", genislik=84)):
            orn_kayitlari.append((sat, j == 0))
    bolum_kutusu_ciz(
        "COZUMLU ORNEK (ADIM ADIM ANLATIM)",
        orn_kayitlari,
        (0.925, 0.992, 0.961),
        (0.655, 0.953, 0.816),
        (0.063, 0.725, 0.506),
        (0.024, 0.373, 0.275),
        (0.024, 0.275, 0.205),
    )

    # 4. SINAV IPUCU (Ozetten daha genis: Puf Noktalar + Hizli Cozum Turetme + Tuzak)
    ipucu_kayitlari: list[tuple[str, bool]] = []
    puf_list = paket.get("puf_noktalar") or []
    hizli_list = paket.get("hizli_cozum_taktikleri") or []
    tuzak = paket.get("sinav_tuzagi") or ""
    if puf_list:
        ipucu_kayitlari.append((_pdf_metin_temizle("PUF NOKTALAR & KRITIK AYRIMLAR:"), True))
        for p_madde in puf_list:
            for sat in _pdf_metin_sar(f"  * {p_madde}", genislik=84):
                ipucu_kayitlari.append((sat, False))
    if hizli_list:
        ipucu_kayitlari.append((_pdf_metin_temizle("HIZLI COZUM TURETME NOKTALARI:"), True))
        for h_madde in hizli_list:
            for sat in _pdf_metin_sar(f"  > {h_madde}", genislik=84):
                ipucu_kayitlari.append((sat, False))
    if tuzak:
        for j, sat in enumerate(_pdf_metin_sar(f"SINAV TUZAGI: {tuzak}", genislik=84)):
            ipucu_kayitlari.append((sat, j == 0))
    if not ipucu_kayitlari and paket.get("ipucu"):
        for sat in _pdf_metin_sar(paket.get("ipucu", ""), genislik=84):
            ipucu_kayitlari.append((sat, False))

    bolum_kutusu_ciz(
        "SINAV IPUCU: PUF NOKTALAR & HIZLI COZUM TURETME",
        ipucu_kayitlari,
        (1.000, 0.973, 0.878),
        (0.988, 0.827, 0.302),
        (0.961, 0.620, 0.043),
        (0.573, 0.251, 0.055),
        (0.420, 0.190, 0.050),
    )

    # TEST BOLUMU BASLIGI
    if y < 120:
        yeni_sayfa(baslik_seridi=True)
    kutu_ciz(36, y, 523, 22, (ack_r, ack_g, ack_b), None, (vrg_r, vrg_g, vrg_b))
    aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 10 Tf 48 {y - 15:.1f} Td (PEKISTIRME TESTI - {len(sorular)} SORU | SIKLARI ISARETLEYEREK COZUN) Tj ET")
    y -= 30

    # ---- SORU KARTLARI (1..50) ----
    for idx, s in enumerate(sorular, 1):
        q_satirlari = _pdf_metin_sar(s["soru"], genislik=78)
        sik_ciftleri = list(s["siklar"].items())
        # Kisa siklari 2 sutun, uzun siklari alt alta yerlestir
        maks_sik_uz = max((len(_pdf_metin_temizle(m)) for _, m in sik_ciftleri), default=0)
        iki_sutun = maks_sik_uz <= 30

        sik_bloklari: list[tuple[str, float]] = []
        if iki_sutun:
            for j in range(0, len(sik_ciftleri), 2):
                h1, m1 = sik_ciftleri[j]
                t1 = _pdf_metin_temizle(f"[ ] {h1}) {m1}")
                if j + 1 < len(sik_ciftleri):
                    h2, m2 = sik_ciftleri[j + 1]
                    t2 = _pdf_metin_temizle(f"[ ] {h2}) {m2}")
                    sik_bloklari.append((t1, 48.0))
                    sik_bloklari.append((t2, 302.0))
                else:
                    sik_bloklari.append((t1, 48.0))
            sik_satir_sayisi = (len(sik_ciftleri) + 1) // 2
        else:
            for h, m in sik_ciftleri:
                for parca_i, parca in enumerate(_pdf_metin_sar(f"[ ] {h}) {m}", genislik=78)):
                    onek = "" if parca_i == 0 else "      "
                    sik_bloklari.append((onek + parca, 48.0))
            sik_satir_sayisi = len(sik_bloklari)

        kart_h = 18 + (len(q_satirlari) * 12.2) + (sik_satir_sayisi * 12.0) + 8
        if y - kart_h < ALT_SINIR:
            yeni_sayfa(baslik_seridi=True)

        # Kart arka plani (tek/cift hafif kontrast)
        bg = (0.980, 0.985, 0.996) if idx % 2 == 1 else (1.0, 1.0, 1.0)
        serit = (ana_r, ana_g, ana_b) if idx % 2 == 1 else (vrg_r, vrg_g, vrg_b)
        kutu_ciz(36, y, 523, kart_h, bg, (0.886, 0.910, 0.941), serit)

        # Soru numarasi + zorluk seviyesi rozeti
        z_kod = int(s.get("zorluk") or 2)
        z_kisa = {1: "KOLAY", 2: "ORTA", 3: "Y.NESIL", 4: "ZOR"}.get(z_kod, "ORTA")
        rozet_metni = _pdf_metin_temizle(f"S{idx} | {z_kisa}")
        kutu_ciz(44, y - 5, 62, 13, (ack_r, ack_g, ack_b))
        aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 7.4 Tf 47 {y - 14.5:.1f} Td ({rozet_metni}) Tj ET")

        # Soru metni
        qy = y - 14.5
        for qi, qsat in enumerate(q_satirlari):
            qx = 112.0 if qi == 0 else 46.0
            aktif.append(f"0.059 0.090 0.165 rg BT /F2 8.8 Tf {qx:.1f} {qy:.1f} Td ({qsat}) Tj ET")
            qy -= 12.2

        # Siklar
        sy = qy - 2
        if iki_sutun:
            for k_idx in range(0, len(sik_bloklari), 2):
                txt1, x1 = sik_bloklari[k_idx]
                aktif.append(f"0.20 0.25 0.33 rg BT /F1 8.5 Tf {x1:.1f} {sy:.1f} Td ({txt1}) Tj ET")
                if k_idx + 1 < len(sik_bloklari):
                    txt2, x2 = sik_bloklari[k_idx + 1]
                    aktif.append(f"0.20 0.25 0.33 rg BT /F1 8.5 Tf {x2:.1f} {sy:.1f} Td ({txt2}) Tj ET")
                sy -= 12.0
        else:
            for txt, x_pos in sik_bloklari:
                aktif.append(f"0.20 0.25 0.33 rg BT /F1 8.5 Tf {x_pos:.1f} {sy:.1f} Td ({txt}) Tj ET")
                sy -= 12.0

        y -= (kart_h + 6)

    # ---- CEVAP ANAHTARI SAYFASI ----
    if cevap_anahtari and sorular:
        yeni_sayfa(baslik_seridi=True)
        kutu_ciz(36, y, 523, 28, (ana_r, ana_g, ana_b))
        aktif.append(f"1 1 1 rg BT /F2 11 Tf 48 {y - 18:.1f} Td (CEVAP ANAHTARI & KISA COZUM REHBERI - TEST {test_no}) Tj ET")
        y -= 36

        # Hizli 5 sutunlu cevap anahtari tablosu (10 satir x 5 sutun = 50 soru)
        satir_sayisi = (len(sorular) + 4) // 5
        grid_h = 16 + satir_sayisi * 13.5
        kutu_ciz(36, y, 523, grid_h, (ack_r, ack_g, ack_b), (0.78, 0.82, 0.99), (vrg_r, vrg_g, vrg_b))
        gy = y - 14
        for r in range(satir_sayisi):
            for c in range(5):
                s_idx = r + c * satir_sayisi
                if s_idx < len(sorular):
                    gx = 50 + c * 102
                    aktif.append(
                        f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 8.5 Tf {gx:.1f} {gy:.1f} Td "
                        f"(S{s_idx + 1}: {sorular[s_idx]['dogru']}) Tj ET"
                    )
            gy -= 13.5
        y -= (grid_h + 12)

        # Kisa cozum aciklamalari
        for idx, s in enumerate(sorular, 1):
            acik_satirlari = _pdf_metin_sar(f"S{idx} [{s['dogru']}]: {s['aciklama']}", genislik=86)
            blok_h = len(acik_satirlari) * 11.5 + 4
            if y - blok_h < ALT_SINIR:
                yeni_sayfa(baslik_seridi=True)
            for ai, asat in enumerate(acik_satirlari):
                font = "/F2" if ai == 0 else "/F1"
                aktif.append(f"0.12 0.16 0.23 rg BT {font} 8.2 Tf 42 {y:.1f} Td ({asat}) Tj ET")
                y -= 11.5
            y -= 2.5

    if aktif:
        sayfalar.append(aktif)

    # Tum sayfalara sayfa numarasi ve odak alt bilgi seridi ekle
    toplam_sayfa = len(sayfalar)
    for s_no, k in enumerate(sayfalar, 1):
        k.append(f"{vrg_r:.3f} {vrg_g:.3f} {vrg_b:.3f} RG 0.8 w 36 38 m 559 38 l S")
        k.append(
            "0.39 0.45 0.55 rg BT /F1 7.8 Tf 36 24 Td "
            "(Odak Kurali: Her 10 soruda kisa nefes al, yanlislarini isaretle ve cozum rehberinden kontrol et.) Tj ET"
        )
        k.append(
            f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 8.2 Tf 504 24 Td (Sayfa {s_no} / {toplam_sayfa}) Tj ET"
        )

    return _pdf_belgesi_derle(sayfalar)


def html_den_pdf_bytes_uret(html_icerik: str, duz_satirlar: list[str] | None = None) -> bytes:
    """
    Verilen HTML sayfasından öğretmen çıktısı için A4 PDF bytes üretir.
    Önce LibreOffice / Chromium headless araçlarını dener; yoksa saf Python fallback kullanır.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        html_yolu = os.path.join(tmpdir, "calisma_kagidi.html")
        pdf_yolu = os.path.join(tmpdir, "calisma_kagidi.pdf")
        with open(html_yolu, "w", encoding="utf-8") as f:
            f.write(html_icerik)

        libreoffice_bin = shutil.which("libreoffice") or shutil.which("soffice")
        if libreoffice_bin:
            try:
                res = subprocess.run(
                    [libreoffice_bin, "--headless", "--convert-to", "pdf", "--outdir", tmpdir, html_yolu],
                    capture_output=True,
                    timeout=25,
                    check=False,
                )
                if res.returncode == 0 and os.path.exists(pdf_yolu):
                    with open(pdf_yolu, "rb") as pf:
                        return pf.read()
            except Exception as e:
                print(f"⚠️ LibreOffice PDF dönüşüm hatası: {e}")

        chrome_bin = shutil.which("chromium") or shutil.which("google-chrome")
        if chrome_bin:
            try:
                res = subprocess.run(
                    [
                        chrome_bin,
                        "--headless",
                        "--disable-gpu",
                        "--no-sandbox",
                        f"--print-to-pdf={pdf_yolu}",
                        f"file://{html_yolu}",
                    ],
                    capture_output=True,
                    timeout=25,
                    check=False,
                )
                if res.returncode == 0 and os.path.exists(pdf_yolu):
                    with open(pdf_yolu, "rb") as pf:
                        return pf.read()
            except Exception as e:
                print(f"⚠️ Chromium PDF dönüşüm hatası: {e}")

    return _saf_python_basit_pdf(duz_satirlar or ["Konu Calisma ve Test Ciktisi"])


def _guvenli_dosya_parcasi(metin: str) -> str:
    temiz = _norm_tr(metin)
    temiz = re.sub(r"[^a-z0-9]+", "_", temiz).strip("_")
    return temiz[:50] or "konu"


def konu_pdf_hedef_yolu(
    sinav_turu: str,
    ders_adi: str,
    konu_adi: str,
    test_no: int = 1,
) -> str:
    tur = (sinav_turu or "LGS").strip().upper()
    if tur in ("YKS", "ARA"):
        tur = "AYT" if (ders_adi or "").strip().upper().startswith("AYT") else "TYT"
    t_no = max(1, min(20, int(test_no or 1)))
    klasor = os.path.join(
        KONU_PDF_KLASORU,
        tur,
        _guvenli_dosya_parcasi(ders_adi),
        _guvenli_dosya_parcasi(konu_adi),
    )
    return os.path.join(klasor, f"test_{t_no}.pdf")


def konu_pdf_cache_yolu(
    sinav_turu: str,
    ders_adi: str,
    konu_adi: str,
    cevap_anahtari: bool = True,
    test_no: int = 1,
) -> str:
    os.makedirs(os.path.join(KONU_PDF_KLASORU, "_cache"), exist_ok=True)
    anahtar = f"{(sinav_turu or 'LGS').upper()}|{_norm_tr(ders_adi)}|{_norm_tr(konu_adi)}|{int(test_no or 1)}|{int(bool(cevap_anahtari))}"
    ozet = hashlib.sha256(anahtar.encode("utf-8")).hexdigest()[:16]
    ad = f"{_guvenli_dosya_parcasi(ders_adi)}_{_guvenli_dosya_parcasi(konu_adi)}_t{int(test_no or 1)}_{ozet}.pdf"
    return os.path.join(KONU_PDF_KLASORU, "_cache", ad)


def konu_pdf_arsivi_hazirla():
    os.makedirs(KONU_PDF_KLASORU, exist_ok=True)


def konu_pdf_kaydet(
    sinav_turu: str,
    ders_adi: str,
    konu_adi: str,
    dosya_bytes: bytes,
    dosya_adi: str,
    rehber_id: int | None = None,
    baslik: str | None = None,
    test_no: int = 1,
) -> dict:
    if not dosya_bytes or dosya_bytes[:4] != b"%PDF":
        raise ValueError("Lütfen geçerli bir PDF (.pdf) dosyası yükleyin.")
    tur = (sinav_turu or "LGS").strip().upper()
    if tur in ("YKS", "ARA"):
        tur = "AYT" if ders_adi.strip().upper().startswith("AYT") else "TYT"
    ders = (ders_adi or "").strip()[:80]
    konu = (konu_adi or "").strip()[:150]
    t_no = max(1, min(20, int(test_no or 1)))
    if not ders or not konu:
        raise ValueError("Ders ve konu adı zorunludur.")

    tam_yol = konu_pdf_hedef_yolu(tur, ders, konu, test_no=t_no)
    os.makedirs(os.path.dirname(tam_yol), exist_ok=True)
    with open(tam_yol, "wb") as f:
        f.write(dosya_bytes)
    return {
        "sinav_turu": tur,
        "ders_adi": ders,
        "konu_adi": konu,
        "test_no": t_no,
        "dosya_adi": (dosya_adi or f"test_{t_no}.pdf")[:255],
        "dosya_yolu": tam_yol,
    }


def konu_pdf_bul(
    sinav_turu: str, ders_adi: str, konu_adi: str, test_no: int = 1
) -> dict | None:
    tur = (sinav_turu or "LGS").strip().upper()
    if tur in ("YKS", "ARA"):
        tur = "AYT" if (ders_adi or "").strip().upper().startswith("AYT") else "TYT"
    d_norm = _norm_tr(ders_adi)[:80]
    k_norm = _norm_tr(konu_adi)[:150]
    t_no = max(1, min(20, int(test_no or 1)))
    if not d_norm or not k_norm:
        return None

    hedef = konu_pdf_hedef_yolu(tur, ders_adi, konu_adi, test_no=t_no)
    if os.path.exists(hedef):
        return {
            "sinav_turu": tur,
            "ders_adi": ders_adi,
            "konu_adi": konu_adi,
            "test_no": t_no,
            "baslik": f"{ders_adi} - {konu_adi} (Test {t_no})",
            "dosya_adi": f"{_guvenli_dosya_parcasi(ders_adi)}_{_guvenli_dosya_parcasi(konu_adi)}_test_{t_no}.pdf",
            "dosya_yolu": hedef,
        }
    return None


def konu_hazir_testleri_getir(sinav_turu: str, ders_adi: str, konu_adi: str) -> list[dict]:
    """Konunun pdf/ klasöründe hazır bulunan 1..20 testlerinin özet listesini döndürür."""
    testler = []
    for t_no in range(1, 21):
        kayit = konu_pdf_bul(sinav_turu, ders_adi, konu_adi, test_no=t_no)
        testler.append(
            {
                "test_no": t_no,
                "etiket": TEST_SEVIYE_ADLARI.get(t_no, f"Test {t_no}"),
                "hazir": kayit is not None,
                "dosya_adi": kayit["dosya_adi"] if kayit else f"test_{t_no}.pdf",
            }
        )
    return testler


def konu_pdf_listele() -> list[dict]:
    sonuc = []
    if not os.path.isdir(KONU_PDF_KLASORU):
        return sonuc


# ===================== YASAL YAYINEVİ PDF ARŞİVİ & PDF BİRLEŞTİRME =====================

YAYINEVI_ARSIV_KLASORU = os.path.join(KONU_PDF_KLASORU, "_yayinevi_arsiv")
YAYINEVI_META_DOSYA = os.path.join(YAYINEVI_ARSIV_KLASORU, "meta.json")


def _yayinevi_meta_oku() -> list[dict]:
    if not os.path.exists(YAYINEVI_META_DOSYA):
        return []
    try:
        with open(YAYINEVI_META_DOSYA, "r", encoding="utf-8") as f:
            veri = json.load(f)
            return veri if isinstance(veri, list) else []
    except Exception:
        return []


def _yayinevi_meta_yaz(kayitlar: list[dict]):
    os.makedirs(YAYINEVI_ARSIV_KLASORU, exist_ok=True)
    with open(YAYINEVI_META_DOSYA, "w", encoding="utf-8") as f:
        json.dump(kayitlar, f, ensure_ascii=False, indent=2)


def yayinevi_pdf_kaydet(
    sinav_turu: str,
    yayinevi_adi: str,
    ders_adi: str,
    konu_adi: str,
    dosya_bytes: bytes,
    dosya_adi: str,
) -> dict:
    """Öğretmenin elindeki yasal yayınevi PDF'ini kaynak etiketiyle arşive kaydeder."""
    if not dosya_bytes or dosya_bytes[:4] != b"%PDF":
        raise ValueError("Lütfen geçerli bir PDF (.pdf) dosyası yükleyin.")
    tur = (sinav_turu or "LGS").strip().upper()
    yayinevi = (yayinevi_adi or "Yüklenen Kaynak").strip()[:80]
    ders = (ders_adi or "Genel").strip()[:80]
    konu = (konu_adi or "Deneme / Karma").strip()[:150]
    hedef_klasor = os.path.join(YAYINEVI_ARSIV_KLASORU, tur)
    os.makedirs(hedef_klasor, exist_ok=True)

    benzersiz = hashlib.sha256(dosya_bytes[:2048] + dosya_adi.encode("utf-8")).hexdigest()[:8]
    guvenli_ad = f"{_guvenli_dosya_parcasi(yayinevi)}_{_guvenli_dosya_parcasi(ders)}_{_guvenli_dosya_parcasi(konu)}_{benzersiz}.pdf"
    tam_yol = os.path.join(hedef_klasor, guvenli_ad)
    with open(tam_yol, "wb") as f:
        f.write(dosya_bytes)

    kayit = {
        "id": benzersiz,
        "sinav_turu": tur,
        "yayinevi": yayinevi,
        "ders_adi": ders,
        "konu_adi": konu,
        "dosya_adi": guvenli_ad,
        "goreli_yol": os.path.relpath(tam_yol, PROJE_KOKU).replace("\\", "/"),
    }
    kayitlar = [k for k in _yayinevi_meta_oku() if k.get("id") != benzersiz]
    kayitlar.insert(0, kayit)
    _yayinevi_meta_yaz(kayitlar)
    return kayit


def yayinevi_pdflerini_listele(sinav_turu: str | None = None) -> list[dict]:
    tur = (sinav_turu or "").strip().upper()
    sonuc = []
    for k in _yayinevi_meta_oku():
        tam_yol = os.path.join(PROJE_KOKU, k.get("goreli_yol", ""))
        if not os.path.exists(tam_yol):
            continue
        if tur and k.get("sinav_turu", "").upper() != tur:
            continue
        sonuc.append(k)
    return sonuc


def pdf_dosyalarini_harmanla_birlestir(pdf_yollari: list[str]) -> bytes:
    """
    Seçilen hazır veya yüklenmiş PDF dosyalarını `pdfunite` ile tek bir birleşik PDF'te harmanlar.
    """
    gecerli = [os.path.abspath(p) for p in (pdf_yollari or []) if p and os.path.exists(p)]
    if not gecerli:
        raise ValueError("Harmanlanacak geçerli PDF dosyası bulunamadı.")
    if len(gecerli) == 1:
        with open(gecerli[0], "rb") as f:
            return f.read()

    pdfunite_bin = shutil.which("pdfunite")
    if not pdfunite_bin:
        raise RuntimeError("Sistemde PDF birleştirme aracı (pdfunite) bulunamadı.")

    with tempfile.TemporaryDirectory() as tmpdir:
        cikis_yolu = os.path.join(tmpdir, "harman_birlesik.pdf")
        res = subprocess.run(
            [pdfunite_bin, *gecerli, cikis_yolu],
            capture_output=True,
            timeout=30,
            check=False,
        )
        if res.returncode == 0 and os.path.exists(cikis_yolu):
            with open(cikis_yolu, "rb") as f:
                return f.read()
        raise RuntimeError(f"PDF birleştirme hatası: {res.stderr.decode('utf-8', errors='ignore')}")
    for kok, _, dosyalar in os.walk(KONU_PDF_KLASORU):
        if "_cache" in kok:
            continue
        for ad in sorted(dosyalar):
            if ad.endswith(".pdf"):
                yol = os.path.join(kok, ad)
                sonuc.append(
                    {
                        "dosya_adi": ad,
                        "goreli_yol": os.path.relpath(yol, PROJE_KOKU).replace("\\", "/"),
                        "mevcut": True,
                    }
                )
    return sonuc


# ===================== YASAL YAYINEVİ PDF ARŞİVİ & PDF BİRLEŞTİRME =====================

YAYINEVI_ARSIV_KLASORU = os.path.join(KONU_PDF_KLASORU, "_yayinevi_arsiv")
YAYINEVI_META_DOSYA = os.path.join(YAYINEVI_ARSIV_KLASORU, "meta.json")


def _yayinevi_meta_oku() -> list[dict]:
    if not os.path.exists(YAYINEVI_META_DOSYA):
        return []
    try:
        with open(YAYINEVI_META_DOSYA, "r", encoding="utf-8") as f:
            veri = json.load(f)
            return veri if isinstance(veri, list) else []
    except Exception:
        return []


def _yayinevi_meta_yaz(kayitlar: list[dict]):
    os.makedirs(YAYINEVI_ARSIV_KLASORU, exist_ok=True)
    with open(YAYINEVI_META_DOSYA, "w", encoding="utf-8") as f:
        json.dump(kayitlar, f, ensure_ascii=False, indent=2)


def yayinevi_pdf_kaydet(
    sinav_turu: str,
    yayinevi_adi: str,
    ders_adi: str,
    konu_adi: str,
    dosya_bytes: bytes,
    dosya_adi: str,
) -> dict:
    """Öğretmenin elindeki yasal yayınevi PDF'ini kaynak etiketiyle arşive kaydeder."""
    if not dosya_bytes or dosya_bytes[:4] != b"%PDF":
        raise ValueError("Lütfen geçerli bir PDF (.pdf) dosyası yükleyin.")
    tur = (sinav_turu or "LGS").strip().upper()
    yayinevi = (yayinevi_adi or "Yüklenen Kaynak").strip()[:80]
    ders = (ders_adi or "Genel").strip()[:80]
    konu = (konu_adi or "Deneme / Karma").strip()[:150]
    hedef_klasor = os.path.join(YAYINEVI_ARSIV_KLASORU, tur)
    os.makedirs(hedef_klasor, exist_ok=True)

    benzersiz = hashlib.sha256(dosya_bytes[:2048] + dosya_adi.encode("utf-8")).hexdigest()[:8]
    guvenli_ad = f"{_guvenli_dosya_parcasi(yayinevi)}_{_guvenli_dosya_parcasi(ders)}_{_guvenli_dosya_parcasi(konu)}_{benzersiz}.pdf"
    tam_yol = os.path.join(hedef_klasor, guvenli_ad)
    with open(tam_yol, "wb") as f:
        f.write(dosya_bytes)

    kayit = {
        "id": benzersiz,
        "sinav_turu": tur,
        "yayinevi": yayinevi,
        "ders_adi": ders,
        "konu_adi": konu,
        "dosya_adi": guvenli_ad,
        "goreli_yol": os.path.relpath(tam_yol, PROJE_KOKU).replace("\\", "/"),
    }
    kayitlar = [k for k in _yayinevi_meta_oku() if k.get("id") != benzersiz]
    kayitlar.insert(0, kayit)
    _yayinevi_meta_yaz(kayitlar)
    return kayit


def yayinevi_pdflerini_listele(sinav_turu: str | None = None) -> list[dict]:
    tur = (sinav_turu or "").strip().upper()
    sonuc = []
    for k in _yayinevi_meta_oku():
        tam_yol = os.path.join(PROJE_KOKU, k.get("goreli_yol", ""))
        if not os.path.exists(tam_yol):
            continue
        if tur and k.get("sinav_turu", "").upper() != tur:
            continue
        sonuc.append(k)
    return sonuc


def pdf_dosyalarini_harmanla_birlestir(pdf_yollari: list[str]) -> bytes:
    """
    Seçilen hazır veya yüklenmiş PDF dosyalarını `pdfunite` ile tek bir birleşik PDF'te harmanlar.
    """
    gecerli = [os.path.abspath(p) for p in (pdf_yollari or []) if p and os.path.exists(p)]
    if not gecerli:
        raise ValueError("Harmanlanacak geçerli PDF dosyası bulunamadı.")
    if len(gecerli) == 1:
        with open(gecerli[0], "rb") as f:
            return f.read()

    pdfunite_bin = shutil.which("pdfunite")
    if not pdfunite_bin:
        raise RuntimeError("Sistemde PDF birleştirme aracı (pdfunite) bulunamadı.")

    with tempfile.TemporaryDirectory() as tmpdir:
        cikis_yolu = os.path.join(tmpdir, "harman_birlesik.pdf")
        res = subprocess.run(
            [pdfunite_bin, *gecerli, cikis_yolu],
            capture_output=True,
            timeout=30,
            check=False,
        )
        if res.returncode == 0 and os.path.exists(cikis_yolu):
            with open(cikis_yolu, "rb") as f:
                return f.read()
        raise RuntimeError(f"PDF birleştirme hatası: {res.stderr.decode('utf-8', errors='ignore')}")
