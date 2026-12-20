from flask import Blueprint, render_template, request, redirect, url_for, flash
from rehber_yonetimi import aktif_ogrenci_id_coz

obp_lise_bp = Blueprint("obp_lise_bp", __name__)

_TR_SLUG_CEVIRI = str.maketrans({
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
    "ı": "i", "İ": "i",
    "ö": "o", "Ö": "o",
    "ş": "s", "Ş": "s",
    "ü": "u", "Ü": "u",
})


def _slug_uret(ilce, ad):
    ham = f"{ilce}-{ad}".translate(_TR_SLUG_CEVIRI).lower()
    parcalar = []
    onceki_tire = False
    for ch in ham:
        if ch.isalnum():
            parcalar.append(ch)
            onceki_tire = False
        elif not onceki_tire:
            parcalar.append("-")
            onceki_tire = True
    return "".join(parcalar).strip("-")


_TUR_SABLONLARI = {
    "ANADOLU": {
        "tur": "OBP Anadolu Lisesi",
        "alan_turu": "Sayısal / Eşit Ağırlık / Sözel / Dil",
        "ogrenci_sayisi": 640,
        "agirlikli_brans": "Türkçe, Matematik, Fen Bilimleri, Sosyal Bilimler, Yabancı Dil",
        "gun_akisi": "Sabah temel akademik ders blokları; öğleden sonra soru çözüm etütleri, TYT temel hazırlık ve kulüp çalışmaları.",
        "kulup_proje": "Okuma-münazara kulüpleri, TÜBİTAK 4006 bilim fuarı projeleri ve YKS temel hazırlık atölyeleri.",
        "kimler_icin_uygun": "LGS sonrası OBP yerel yerleştirme ile akademik lise devamlılığı ve üniversite hazırlığı hedefleyen öğrenciler.",
    },
    "MTAL": {
        "tur": "OBP Mesleki ve Teknik Anadolu Lisesi",
        "alan_turu": "Anadolu Meslek Programı (AMP) • Uygulamalı Alanlar",
        "ogrenci_sayisi": 720,
        "agirlikli_brans": "Bilişim, Elektrik-Elektronik, Makine, Muhasebe, Sağlık / Turizm Atölyeleri & Temel Kültür Dersleri",
        "gun_akisi": "Sabah kültür dersleri; öğleden sonra atölye/laboratuvar uygulamaları ve üst sınıflarda işletmede beceri eğitimi.",
        "kulup_proje": "Mesleki beceri yarışmaları, tekno-girişim atölyeleri ve mezuniyette işyeri açma belgesi / DGS-TYT geçiş hazırlığı.",
        "kimler_icin_uygun": "OBP ile yerleşip erken dönemde mesleki beceri, staj deneyimi ve uygulama odaklı teknik eğitim almak isteyen öğrenciler.",
    },
    "CPAL": {
        "tur": "OBP Çok Programlı Anadolu Lisesi",
        "alan_turu": "Anadolu Lisesi & Mesleki Teknik Programlar",
        "ogrenci_sayisi": 540,
        "agirlikli_brans": "Temel Akademik Dersler ve Bölgesel Uygulamalı Meslek Alanları",
        "gun_akisi": "Sabah ortak akademik müfredat; öğleden sonra seçilen programa göre etüt veya atölye çalışmaları.",
        "kulup_proje": "Yerel proje yarışmaları, kariyer yönlendirme seminerleri ve YKS/mesleki gelişim destek programları.",
        "kimler_icin_uygun": "İkamet bölgesindeki okulda hem Anadolu hem uygulamalı alan seçeneklerini değerlendirmek isteyen OBP adayları.",
    },
    "IMAM_HATIP": {
        "tur": "OBP Anadolu İmam Hatip Lisesi",
        "alan_turu": "Anadolu İmam Hatip Programı (Sayısal / Eşit Ağırlık / Sözel)",
        "ogrenci_sayisi": 520,
        "agirlikli_brans": "Türkçe, Matematik, Sosyal Bilimler, Temel İslami İlimler ve Yabancı Dil",
        "gun_akisi": "Sabah temel YKS kültür dersleri; öğleden sonra mesleki/dil dersleri, değerler eğitimi ve soru çözüm etütleri.",
        "kulup_proje": "Hitabet, Arapça/İngilizce dil kulüpleri, kültür-sanat ve sosyal sorumluluk projeleri.",
        "kimler_icin_uygun": "OBP ile yerleşip hem akademik YKS hazırlığını hem dil ve değerler odaklı lise eğitimini birlikte yürütmek isteyen öğrenciler.",
    },
}


# İstanbul'un 39 ilçesindeki OBP (sınavsız yerel yerleştirme) ile alan liseler:
# Her kayıt: (ilce, ad, tur_kodu, obp_puan[, ozel_brans])
_ISTANBUL_OBP_HAM_KATALOG = [
    # 1. Adalar (4)
    ("Adalar", "Heybeliada Anadolu Lisesi", "ANADOLU", 76.20),
    ("Adalar", "Hüseyin Rahmi Gürpınar Mesleki ve Teknik Anadolu Lisesi", "MTAL", 64.50),
    ("Adalar", "Adalar Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 61.40),
    ("Adalar", "Büyükada Çok Programlı Anadolu Lisesi (OBP)", "CPAL", 58.30),

    # 2. Arnavutköy (6)
    ("Arnavutköy", "Arnavutköy Anadolu Lisesi", "ANADOLU", 81.40),
    ("Arnavutköy", "Taşoluk Anadolu Lisesi", "ANADOLU", 79.80),
    ("Arnavutköy", "Hadımköy Anadolu Lisesi", "ANADOLU", 77.20),
    ("Arnavutköy", "Durusu Hüseyin Ökten Anadolu Lisesi", "ANADOLU", 68.50),
    ("Arnavutköy", "Bolluca Mesleki ve Teknik Anadolu Lisesi", "MTAL", 74.10),
    ("Arnavutköy", "Arnavutköy Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 63.40),

    # 3. Ataşehir (7)
    ("Ataşehir", "Aşık Veysel Anadolu Lisesi", "ANADOLU", 90.40),
    ("Ataşehir", "Ataşehir Rotary Anadolu Lisesi", "ANADOLU", 88.60),
    ("Ataşehir", "Harezmi Anadolu Lisesi", "ANADOLU", 84.80),
    ("Ataşehir", "Ataşehir Dilek Sabancı Mesleki ve Teknik Anadolu Lisesi", "MTAL", 83.20),
    ("Ataşehir", "Ataşehir Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 76.10),
    ("Ataşehir", "Dr. Nureddin Erk-Perihan Erk Mesleki ve Teknik Anadolu Lisesi", "MTAL", 73.40),
    ("Ataşehir", "Esatpaşa Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 55.70),

    # 4. Avcılar (6)
    ("Avcılar", "Mehmet Baydar Anadolu Lisesi", "ANADOLU", 90.80),
    ("Avcılar", "Sabancı 50. Yıl Anadolu Lisesi", "ANADOLU", 84.50),
    ("Avcılar", "Avcılar Gümüşpala Anadolu Lisesi (OBP)", "ANADOLU", 81.90),
    ("Avcılar", "Haydar Akın Mesleki ve Teknik Anadolu Lisesi", "MTAL", 79.10),
    ("Avcılar", "Avcılar Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 68.40),
    ("Avcılar", "İHKİB Avcılar Mesleki ve Teknik Anadolu Lisesi", "MTAL", 65.20),

    # 5. Bağcılar (8)
    ("Bağcılar", "Bağcılar İbni Sina Anadolu Lisesi", "ANADOLU", 88.40),
    ("Bağcılar", "Dr. Kemal Naci Ekşi Anadolu Lisesi", "ANADOLU", 86.10),
    ("Bağcılar", "Ateştuğla Anadolu Lisesi", "ANADOLU", 83.50),
    ("Bağcılar", "Bağcılar Aydın Doğan Mesleki ve Teknik Anadolu Lisesi", "MTAL", 76.80),
    ("Bağcılar", "Ümmü Mihcen Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 76.00),
    ("Bağcılar", "Bağcılar Fatih Kız Mesleki ve Teknik Anadolu Lisesi", "MTAL", 71.60),
    ("Bağcılar", "Hayreddin Karaman Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 65.00),
    ("Bağcılar", "Şehit Ramazan Sarıkaya Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 48.00),

    # 6. Bahçelievler (10)
    ("Bahçelievler", "Füsun Yönder Anadolu Lisesi", "ANADOLU", 90.23),
    ("Bahçelievler", "Halil Bekmezci Anadolu Lisesi", "ANADOLU", 90.09),
    ("Bahçelievler", "Bahçelievler Cumhuriyet Anadolu Lisesi", "ANADOLU", 90.03),
    ("Bahçelievler", "Piri Reis Anadolu Lisesi", "ANADOLU", 87.34),
    ("Bahçelievler", "Şehit Cengiz Sarıbaş Anadolu Lisesi", "ANADOLU", 86.66),
    ("Bahçelievler", "Mehmet Akif Ersoy Anadolu Lisesi", "ANADOLU", 83.03),
    ("Bahçelievler", "Kemal Hasoğlu Anadolu Lisesi", "ANADOLU", 81.35),
    ("Bahçelievler", "Bahçelievler Aydın Doğan Ticaret Mesleki ve Teknik Anadolu Lisesi", "MTAL", 80.65),
    ("Bahçelievler", "Kemal Hasoğlu Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 65.74),
    ("Bahçelievler", "Bahçelievler Şehit Osman Yıldız Mesleki ve Teknik Anadolu Lisesi", "MTAL", 60.20),

    # 7. Bakırköy (7)
    ("Bakırköy", "Gürlek-Nakipoğlu Anadolu Lisesi", "ANADOLU", 91.35),
    ("Bakırköy", "Bakırköy Sabri Çalışkan Anadolu Lisesi", "ANADOLU", 85.63),
    ("Bakırköy", "Yeşilköy 50. Yıl Anadolu Lisesi", "ANADOLU", 85.48),
    ("Bakırköy", "Kartaltepe Çok Programlı Anadolu Lisesi", "CPAL", 73.33),
    ("Bakırköy", "Bakırköy Nüket Ercan Mesleki ve Teknik Anadolu Lisesi", "MTAL", 71.97),
    ("Bakırköy", "Bakırköy Kız Mesleki ve Teknik Anadolu Lisesi", "MTAL", 68.40),
    ("Bakırköy", "Bakırköy Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 62.50),

    # 8. Başakşehir (7)
    ("Başakşehir", "Bahçeşehir Atatürk Anadolu Lisesi", "ANADOLU", 93.23),
    ("Başakşehir", "TOKİ Kayaşehir Anadolu Lisesi", "ANADOLU", 89.53),
    ("Başakşehir", "Başakşehir Anadolu Lisesi", "ANADOLU", 85.31),
    ("Başakşehir", "Necip Fazıl Kısakürek Anadolu Lisesi", "ANADOLU", 82.88),
    ("Başakşehir", "İBB Yavuz Sultan Selim Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 73.40),
    ("Başakşehir", "Bahçeşehir Borsa İstanbul Mesleki ve Teknik Anadolu Lisesi", "MTAL", 67.55),
    ("Başakşehir", "TOKİ Kayaşehir Mesleki ve Teknik Anadolu Lisesi", "MTAL", 62.14),

    # 9. Bayrampaşa (6)
    ("Bayrampaşa", "Sağmalcılar Anadolu Lisesi", "ANADOLU", 93.96),
    ("Bayrampaşa", "Tuna Anadolu Lisesi", "ANADOLU", 86.01),
    ("Bayrampaşa", "Terazidere Prof. İbrahim ve Feti Pirlepeli Çok Programlı Anadolu Lisesi", "CPAL", 76.20),
    ("Bayrampaşa", "Bayrampaşa Saraybosna Mesleki ve Teknik Anadolu Lisesi", "MTAL", 72.40),
    ("Bayrampaşa", "Rıfat Canayakın Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 68.90),
    ("Bayrampaşa", "Sabit Büyükbayrak Kız Mesleki ve Teknik Anadolu Lisesi", "MTAL", 64.80),

    # 10. Beşiktaş (6)
    ("Beşiktaş", "Yenilevent Anadolu Lisesi", "ANADOLU", 94.09),
    ("Beşiktaş", "Etiler Anadolu Lisesi", "ANADOLU", 84.52),
    ("Beşiktaş", "Erhan Gedikbaşı Anadolu Lisesi", "ANADOLU", 84.24),
    ("Beşiktaş", "Levent Mesleki ve Teknik Anadolu Lisesi", "MTAL", 68.76),
    ("Beşiktaş", "Rüştü Akın Mesleki ve Teknik Anadolu Lisesi", "MTAL", 63.52),
    ("Beşiktaş", "Bingül Erdem Anadolu Lisesi", "ANADOLU", 57.79),

    # 11. Beykoz (6)
    ("Beykoz", "Beykoz Fevzi Çakmak Anadolu Lisesi", "ANADOLU", 93.10),
    ("Beykoz", "Akbaba Anadolu Lisesi", "ANADOLU", 83.40),
    ("Beykoz", "Celal Aras Anadolu Lisesi", "ANADOLU", 81.20),
    ("Beykoz", "Beykoz Barbaros Hayrettin Paşa Mesleki ve Teknik Anadolu Lisesi", "MTAL", 74.30),
    ("Beykoz", "Şehit Murat Akdemir Mesleki ve Teknik Anadolu Lisesi", "MTAL", 69.50),
    ("Beykoz", "Boğaziçi Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 69.10),

    # 12. Beylikdüzü (6)
    ("Beylikdüzü", "Beylikdüzü Cahit Zarifoğlu Anadolu Lisesi", "ANADOLU", 95.32),
    ("Beylikdüzü", "Abidin Nesimi Fatinoğlu Anadolu Lisesi", "ANADOLU", 90.40),
    ("Beylikdüzü", "Beşir Balcıoğlu Anadolu Lisesi", "ANADOLU", 87.60),
    ("Beylikdüzü", "Gürpınar 75. Yıl Mesleki ve Teknik Anadolu Lisesi", "MTAL", 75.20),
    ("Beylikdüzü", "Beylikdüzü Azem Yükseloğlu Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 68.90),
    ("Beylikdüzü", "Büyükşehir Mesleki ve Teknik Anadolu Lisesi", "MTAL", 63.80),

    # 13. Beyoğlu (6)
    ("Beyoğlu", "Dilnihat Özyeğin Anadolu Lisesi", "ANADOLU", 91.50),
    ("Beyoğlu", "Beyoğlu Tersane-i Amire Anadolu Lisesi", "ANADOLU", 90.11),
    ("Beyoğlu", "Fındıklı Mesleki ve Teknik Anadolu Lisesi", "MTAL", 77.30),
    ("Beyoğlu", "Galata Mesleki ve Teknik Anadolu Lisesi", "MTAL", 70.72),
    ("Beyoğlu", "Kabataş Mesleki ve Teknik Anadolu Lisesi", "MTAL", 66.85),
    ("Beyoğlu", "Katip Mustafa Çelebi Mesleki ve Teknik Anadolu Lisesi", "MTAL", 61.84),

    # 14. Büyükçekmece (6)
    ("Büyükçekmece", "Şehit Batuhan Ergin Anadolu Lisesi", "ANADOLU", 93.70),
    ("Büyükçekmece", "Büyükçekmece Recep Güngör Anadolu Lisesi", "ANADOLU", 90.90),
    ("Büyükçekmece", "Emlak Konut Mimar Sinan Anadolu Lisesi", "ANADOLU", 89.04),
    ("Büyükçekmece", "Nezihe Hasan Kılıç Anadolu Lisesi", "ANADOLU", 88.70),
    ("Büyükçekmece", "Ayşe Erkan Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 76.20),
    ("Büyükçekmece", "Büyükçekmece Mesleki ve Teknik Anadolu Lisesi", "MTAL", 69.80),

    # 15. Çatalca (5)
    ("Çatalca", "Çatalca Atatürk Anadolu Lisesi", "ANADOLU", 87.85),
    ("Çatalca", "Şehit Mümin Demiralp Çok Programlı Anadolu Lisesi", "CPAL", 84.37),
    ("Çatalca", "Şehit İlhan Sonkaya Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 79.52),
    ("Çatalca", "Şehit Özcan Çiftçi Çok Programlı Anadolu Lisesi", "CPAL", 75.57),
    ("Çatalca", "Çatalca Arif Nihat Asya Mesleki ve Teknik Anadolu Lisesi", "MTAL", 61.50),

    # 16. Çekmeköy (6)
    ("Çekmeköy", "Emlak Konut Çınarköy Anadolu Lisesi", "ANADOLU", 96.09),
    ("Çekmeköy", "Güç Kardeşler Anadolu Lisesi", "ANADOLU", 94.93),
    ("Çekmeköy", "Nesrin Uçmaklıoğlu Mesleki ve Teknik Anadolu Lisesi", "MTAL", 78.40),
    ("Çekmeköy", "Çekmeköy TOKİ Çok Programlı Anadolu Lisesi", "CPAL", 73.20),
    ("Çekmeköy", "Fatma Talip Kahraman Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 69.40),
    ("Çekmeköy", "TEV Ezel Gülen Kıray Mesleki ve Teknik Anadolu Lisesi", "MTAL", 62.58),

    # 17. Esenler (10)
    ("Esenler", "Esenler Menderes Anadolu Lisesi", "ANADOLU", 92.53),
    ("Esenler", "Atışalanı Anadolu Lisesi", "ANADOLU", 89.05),
    ("Esenler", "Esenler Hüsnü M. Özyeğin Anadolu Lisesi", "ANADOLU", 87.42),
    ("Esenler", "Esenler Atışalanı Atatürk Anadolu Lisesi (OBP)", "ANADOLU", 84.14),
    ("Esenler", "Esenler Güzide Özdilek Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 83.54),
    ("Esenler", "Amiral Vehbi Ziya Dümer Anadolu Lisesi", "ANADOLU", 79.31),
    ("Esenler", "İbrahim Turhan Mesleki ve Teknik Anadolu Lisesi", "MTAL", 72.07),
    ("Esenler", "Esenler Mesleki ve Teknik Anadolu Lisesi", "MTAL", 66.44),
    ("Esenler", "Turgut Reis Kız Mesleki ve Teknik Anadolu Lisesi", "MTAL", 61.90),
    ("Esenler", "Esenler Tuna Mesleki ve Teknik Anadolu Lisesi", "MTAL", 58.60),

    # 18. Esenyurt (6)
    ("Esenyurt", "Abdulkadir Aksu Anadolu Lisesi", "ANADOLU", 92.40),
    ("Esenyurt", "Esenyurt Borsa İstanbul Anadolu Lisesi", "ANADOLU", 84.20),
    ("Esenyurt", "Ali Kul Mesleki ve Teknik Anadolu Lisesi", "MTAL", 74.50),
    ("Esenyurt", "Esenyurt İhsan Nakipoğlu Mesleki ve Teknik Anadolu Lisesi", "MTAL", 68.30),
    ("Esenyurt", "Esenyurt Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 63.10),
    ("Esenyurt", "Katip Çelebi Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 54.80),

    # 19. Eyüpsultan (7)
    ("Eyüpsultan", "Oğuz Canpolat Anadolu Lisesi", "ANADOLU", 96.10),
    ("Eyüpsultan", "Rami Atatürk Anadolu Lisesi", "ANADOLU", 94.20),
    ("Eyüpsultan", "Alibeyköy Mesleki ve Teknik Anadolu Lisesi", "MTAL", 76.40),
    ("Eyüpsultan", "Eyüpsultan Vatan Anadolu Lisesi", "ANADOLU", 87.50),
    ("Eyüpsultan", "Göktürk Ali Rıza Özderici Anadolu Lisesi", "ANADOLU", 79.80),
    ("Eyüpsultan", "Eyüpsultan Borsa İstanbul Mesleki ve Teknik Anadolu Lisesi", "MTAL", 70.30),
    ("Eyüpsultan", "Otakçılar Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 65.40),

    # 20. Fatih (7)
    ("Fatih", "Ahmet Rasim Anadolu Lisesi", "ANADOLU", 89.70),
    ("Fatih", "Davutpaşa Anadolu Lisesi", "ANADOLU", 87.40),
    ("Fatih", "Fatih Gelenbevi Anadolu Lisesi", "ANADOLU", 85.20),
    ("Fatih", "Yedikule Anadolu Lisesi", "ANADOLU", 81.90),
    ("Fatih", "Cibali Şehit İlhan Varank Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 76.80),
    ("Fatih", "Ali Nar Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 71.50),
    ("Fatih", "Selçuk Kız Mesleki ve Teknik Anadolu Lisesi", "MTAL", 64.90),

    # 21. Gaziosmanpaşa (6)
    ("Gaziosmanpaşa", "Behçet Canbaz Anadolu Lisesi", "ANADOLU", 90.30),
    ("Gaziosmanpaşa", "Vefa Poyraz Anadolu Lisesi", "ANADOLU", 86.10),
    ("Gaziosmanpaşa", "Fahreddin Paşa Anadolu Lisesi", "ANADOLU", 78.60),
    ("Gaziosmanpaşa", "Plevne Anadolu Lisesi", "ANADOLU", 77.90),
    ("Gaziosmanpaşa", "Gaziosmanpaşa Mesleki ve Teknik Anadolu Lisesi", "MTAL", 68.40),
    ("Gaziosmanpaşa", "Mevlana Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 61.70),

    # 22. Güngören (6)
    ("Güngören", "Halil İnalcık Anadolu Lisesi", "ANADOLU", 95.21),
    ("Güngören", "Güngören Anadolu Lisesi", "ANADOLU", 91.08),
    ("Güngören", "Güngören Erdem Bayazıt Anadolu Lisesi", "ANADOLU", 85.82),
    ("Güngören", "Erhan Dedeoğlu Anadolu Lisesi", "ANADOLU", 83.17),
    ("Güngören", "İbn-i Sina Mesleki ve Teknik Anadolu Lisesi", "MTAL", 80.21),
    ("Güngören", "Güngören Gençosman Borsa İstanbul Mesleki ve Teknik Anadolu Lisesi", "MTAL", 73.35),

    # 23. Kadıköy (6)
    ("Kadıköy", "Kazım İşmen Anadolu Lisesi", "ANADOLU", 97.34),
    ("Kadıköy", "Melahat Akkutlu Anadolu Lisesi", "ANADOLU", 96.40),
    ("Kadıköy", "Mustafa Saffet Anadolu Lisesi", "ANADOLU", 95.89),
    ("Kadıköy", "İstanbul Kadıköy Lisesi", "ANADOLU", 88.86),
    ("Kadıköy", "Kadıköy Göztepe Mesleki ve Teknik Anadolu Lisesi", "MTAL", 79.60),
    ("Kadıköy", "Gözcübaba Nusret Sunuk Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 71.20),

    # 24. Kağıthane (6)
    ("Kağıthane", "Cengizhan Anadolu Lisesi", "ANADOLU", 94.39),
    ("Kağıthane", "Dr. Sadık Ahmet Anadolu Lisesi", "ANADOLU", 91.30),
    ("Kağıthane", "Sadabad Anadolu Lisesi", "ANADOLU", 83.50),
    ("Kağıthane", "Kağıthane Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 72.27),
    ("Kağıthane", "Kağıthane İTO Ticaret Mesleki ve Teknik Anadolu Lisesi", "MTAL", 68.83),
    ("Kağıthane", "Ahmet Buhan Anadolu Lisesi", "ANADOLU", 66.40),

    # 25. Kartal (8)
    ("Kartal", "Fatin Rüştü Zorlu Anadolu Lisesi", "ANADOLU", 96.10),
    ("Kartal", "Hasan Ferruh Özgen Anadolu Lisesi", "ANADOLU", 95.20),
    ("Kartal", "Yakacık Yüksel İlhan Alanyalı Çok Programlı Anadolu Lisesi", "CPAL", 94.10),
    ("Kartal", "Semiha Şakir Anadolu Lisesi", "ANADOLU", 93.70),
    ("Kartal", "Yıldız Ahmet Arayıcı Anadolu Lisesi", "ANADOLU", 92.10),
    ("Kartal", "Türk Kızılayı Kartal Anadolu Lisesi", "ANADOLU", 90.40),
    ("Kartal", "Kartal Borsa İstanbul Mesleki ve Teknik Anadolu Lisesi", "MTAL", 80.27),
    ("Kartal", "Cevizli Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 71.80),

    # 26. Küçükçekmece (6)
    ("Küçükçekmece", "Orhan Cemal Fersoy Anadolu Lisesi", "ANADOLU", 88.90),
    ("Küçükçekmece", "Abdurrahman Şerif Beygu Anadolu Lisesi", "ANADOLU", 84.30),
    ("Küçükçekmece", "Küçükçekmece Borsa İstanbul Mesleki ve Teknik Anadolu Lisesi", "MTAL", 75.40),
    ("Küçükçekmece", "Küçükçekmece Atatürk Mesleki ve Teknik Anadolu Lisesi", "MTAL", 72.10),
    ("Küçükçekmece", "Marmara Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 64.06),
    ("Küçükçekmece", "Yavuz Selim Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 57.40),

    # 27. Maltepe (8)
    ("Maltepe", "Küçükyalı Rezan Has Anadolu Lisesi", "ANADOLU", 96.50),
    ("Maltepe", "E.C.A Elginkan Anadolu Lisesi", "ANADOLU", 94.36),
    ("Maltepe", "Atilla Uras Anadolu Lisesi", "ANADOLU", 93.15),
    ("Maltepe", "Halit Armay Anadolu Lisesi", "ANADOLU", 88.88),
    ("Maltepe", "Yaşar Şadiye Cimilli Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 88.22),
    ("Maltepe", "Handan Hayrettin Yelkikanat Mesleki ve Teknik Anadolu Lisesi", "MTAL", 85.47),
    ("Maltepe", "Küçükyalı Mesleki ve Teknik Anadolu Lisesi", "MTAL", 71.50),
    ("Maltepe", "Maltepe Ali Nar Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 66.30),

    # 28. Pendik (7)
    ("Pendik", "Prof. Dr. Hulusi Behçet Anadolu Lisesi", "ANADOLU", 96.79),
    ("Pendik", "Kurtköy Anadolu Lisesi", "ANADOLU", 93.68),
    ("Pendik", "Alparslan Anadolu Lisesi", "ANADOLU", 91.67),
    ("Pendik", "Tarık Buğra Anadolu Lisesi", "ANADOLU", 91.18),
    ("Pendik", "Nuri Demirağ Mesleki ve Teknik Anadolu Lisesi", "MTAL", 88.99),
    ("Pendik", "Kaynarca Şevket Sabancı Anadolu Lisesi", "ANADOLU", 88.74),
    ("Pendik", "Yavuz Sultan Selim Anadolu Lisesi", "ANADOLU", 84.98),

    # 29. Sancaktepe (6)
    ("Sancaktepe", "Sancaktepe Nurettin Topçu Anadolu Lisesi", "ANADOLU", 88.39),
    ("Sancaktepe", "Sancaktepe Hüma Hatun Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 85.10),
    ("Sancaktepe", "Sancaktepe Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 81.04),
    ("Sancaktepe", "Borsa İstanbul Muhsin Yazıcıoğlu Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 72.40),
    ("Sancaktepe", "Sancaktepe Samandıra Mesleki ve Teknik Anadolu Lisesi", "MTAL", 68.50),
    ("Sancaktepe", "Şehit Abdullah Tayyip Olçok Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 54.00),

    # 30. Sarıyer (6)
    ("Sarıyer", "Rotary 100. Yıl Anadolu Lisesi", "ANADOLU", 95.72),
    ("Sarıyer", "Mustafa Kemal Anadolu Lisesi", "ANADOLU", 93.96),
    ("Sarıyer", "İstinye Anadolu Lisesi", "ANADOLU", 83.30),
    ("Sarıyer", "Ayazağa Anadolu Lisesi", "ANADOLU", 80.96),
    ("Sarıyer", "Tarabya Cevat Koçak Anadolu Lisesi", "ANADOLU", 76.14),
    ("Sarıyer", "Sarıyer Hüseyin Kalkavan Mesleki ve Teknik Anadolu Lisesi", "MTAL", 75.80),

    # 31. Silivri (6)
    ("Silivri", "TOKİ Cumhuriyet Anadolu Lisesi", "ANADOLU", 92.50),
    ("Silivri", "Silivri Atatürk Anadolu Lisesi", "ANADOLU", 88.40),
    ("Silivri", "Şehit Emre Sarıtaş Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 84.00),
    ("Silivri", "Şerife Baldöktü Mesleki ve Teknik Anadolu Lisesi", "MTAL", 71.20),
    ("Silivri", "Silivri Selimpaşa Anadolu İmam Hatip Lisesi (OBP)", "IMAM_HATIP", 65.40),
    ("Silivri", "Silivri Yusuf Sarıbekir Mesleki ve Teknik Anadolu Lisesi", "MTAL", 56.80),

    # 32. Sultanbeyli (6)
    ("Sultanbeyli", "Türk Telekom Şehit Murat Naiboğlu Anadolu Lisesi", "ANADOLU", 92.80),
    ("Sultanbeyli", "Nilüfer Hatun Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 90.09),
    ("Sultanbeyli", "Sultanbeyli Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 86.76),
    ("Sultanbeyli", "Sultanbeyli İbrahim Hakkı Anadolu Lisesi", "ANADOLU", 83.59),
    ("Sultanbeyli", "Sultanbeyli Hüsnü M. Özyeğin Anadolu Lisesi", "ANADOLU", 82.85),
    ("Sultanbeyli", "Sultanbeyli Sabiha Gökçen Mesleki ve Teknik Anadolu Lisesi", "MTAL", 81.83),

    # 33. Sultangazi (7)
    ("Sultangazi", "Habibler Anadolu Lisesi", "ANADOLU", 91.68),
    ("Sultangazi", "Şair Abay Konanbay Anadolu Lisesi", "ANADOLU", 90.79),
    ("Sultangazi", "Hacı Ayşe Ateş Anadolu Lisesi", "ANADOLU", 88.94),
    ("Sultangazi", "Fuat Sezgin Anadolu Lisesi", "ANADOLU", 88.29),
    ("Sultangazi", "Bahattin Yıldız Anadolu Lisesi", "ANADOLU", 85.76),
    ("Sultangazi", "Hasan Celal Güzel Anadolu Lisesi", "ANADOLU", 81.59),
    ("Sultangazi", "Mimar Sinan Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 75.60),

    # 34. Şile (5)
    ("Şile", "Şile Anadolu Lisesi", "ANADOLU", 94.02),
    ("Şile", "Şile Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 70.81),
    ("Şile", "Ağva Çok Programlı Anadolu Lisesi", "CPAL", 52.83),
    ("Şile", "Şile Borsa İstanbul Turizm Mesleki ve Teknik Anadolu Lisesi", "MTAL", 50.75),
    ("Şile", "Şile Borsa İstanbul 50. Yıl Çok Programlı Anadolu Lisesi", "CPAL", 44.96),

    # 35. Şişli (8)
    ("Şişli", "Mehmet Pisak Anadolu Lisesi", "ANADOLU", 93.91),
    ("Şişli", "Mecidiyeköy Anadolu Lisesi", "ANADOLU", 88.80),
    ("Şişli", "Kurtuluş Anadolu Lisesi", "ANADOLU", 87.03),
    ("Şişli", "Hamidiye Etfal Mesleki ve Teknik Anadolu Lisesi", "MTAL", 85.16),
    ("Şişli", "Hacı Mehmet Özdemir Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 82.50),
    ("Şişli", "Halil Rıfat Paşa Mesleki ve Teknik Anadolu Lisesi", "MTAL", 79.95),
    ("Şişli", "TÜROB 50. Yıl Şişli Mesleki ve Teknik Anadolu Lisesi", "MTAL", 77.46),
    ("Şişli", "Şişli Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 73.35),

    # 36. Tuzla (6)
    ("Tuzla", "Kaptan Recep Paylan Anadolu Lisesi", "ANADOLU", 95.06),
    ("Tuzla", "Tuğrul Bey Anadolu Lisesi", "ANADOLU", 93.92),
    ("Tuzla", "Tuzla Orhanlı Çok Programlı Anadolu Lisesi (OBP)", "CPAL", 86.20),
    ("Tuzla", "Ahmet Yesevi Anadolu Lisesi", "ANADOLU", 89.05),
    ("Tuzla", "Piri Reis Denizcilik Mesleki ve Teknik Anadolu Lisesi", "MTAL", 84.29),
    ("Tuzla", "TOKİ Yahya Kemal Mesleki ve Teknik Anadolu Lisesi", "MTAL", 81.14),

    # 37. Ümraniye (7)
    ("Ümraniye", "Erkut Soyak Anadolu Lisesi", "ANADOLU", 95.60),
    ("Ümraniye", "Şehit Erol İnce Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 93.97),
    ("Ümraniye", "Asiye Ağaoğlu Anadolu Lisesi", "ANADOLU", 89.99),
    ("Ümraniye", "Eczacı Neşem Özlen Güray Anadolu Lisesi", "ANADOLU", 89.86),
    ("Ümraniye", "Ümraniye Merkez Anadolu Lisesi", "ANADOLU", 89.66),
    ("Ümraniye", "Atakent Şehit Selçuk Paker Anadolu Lisesi", "ANADOLU", 84.27),
    ("Ümraniye", "Ümraniye 75. Yıl Cumhuriyet Ticaret Mesleki ve Teknik Anadolu Lisesi", "MTAL", 74.20),

    # 38. Üsküdar (7)
    ("Üsküdar", "Bülent Akarcalı Anadolu Lisesi", "ANADOLU", 96.44),
    ("Üsküdar", "Çağrıbey Anadolu Lisesi", "ANADOLU", 95.35),
    ("Üsküdar", "Nursen Fuat Özdayı Anadolu Lisesi", "ANADOLU", 93.88),
    ("Üsküdar", "Necmeddin Okyay Anadolu Lisesi", "ANADOLU", 92.66),
    ("Üsküdar", "Burhan Felek Anadolu Lisesi", "ANADOLU", 91.20),
    ("Üsküdar", "Ayşe Hümeyra Ökten Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 85.98),
    ("Üsküdar", "Üsküdar Zeynep Kamil Mesleki ve Teknik Anadolu Lisesi", "MTAL", 85.34),

    # 39. Zeytinburnu (6)
    ("Zeytinburnu", "Kırımlı İsmail Rüştü Olcay Anadolu Lisesi", "ANADOLU", 94.50),
    ("Zeytinburnu", "Zühtü Kurtulmuş Anadolu Lisesi", "ANADOLU", 92.40),
    ("Zeytinburnu", "Kazlıçeşme Abay Kız Anadolu İmam Hatip Lisesi", "IMAM_HATIP", 86.20),
    ("Zeytinburnu", "Haluk Ündeğer Anadolu Lisesi", "ANADOLU", 85.80),
    ("Zeytinburnu", "İhsan Mermerci Anadolu Lisesi", "ANADOLU", 83.50),
    ("Zeytinburnu", "Zeytinburnu Borsa İstanbul Kız Mesleki ve Teknik Anadolu Lisesi", "MTAL", 71.40),
]


def _katalog_olustur():
    kayitlar = []
    gorulen_sluglar = set()
    for idx, (ilce, ad, tur_kodu, obp_puan) in enumerate(_ISTANBUL_OBP_HAM_KATALOG, start=1):
        sablon = _TUR_SABLONLARI[tur_kodu]
        slug = _slug_uret(ilce, ad)
        if slug in gorulen_sluglar:
            slug = f"{slug}-{idx}"
        gorulen_sluglar.add(slug)
        kayitlar.append(
            {
                "id": idx,
                "slug": slug,
                "ad": ad,
                "il": "İstanbul",
                "ilce": ilce,
                "tur": sablon["tur"],
                "tur_kodu": tur_kodu,
                "alan_turu": sablon["alan_turu"],
                "obp_puan": round(float(obp_puan), 2),
                "ogrenci_sayisi": sablon["ogrenci_sayisi"],
                "agirlikli_brans": sablon["agirlikli_brans"],
                "gun_akisi": sablon["gun_akisi"],
                "kulup_proje": sablon["kulup_proje"],
                "kimler_icin_uygun": sablon["kimler_icin_uygun"],
            }
        )
    return kayitlar


ISTANBUL_OBP_LISELER = _katalog_olustur()

_SON_LGS_DENEME_FN = None
_FLOAT_PARSER_FN = None


def init_obp_liseler(son_lgs_denemesi_getir_fn, float_parser_fn=None):
    global _SON_LGS_DENEME_FN, _FLOAT_PARSER_FN
    _SON_LGS_DENEME_FN = son_lgs_denemesi_getir_fn
    _FLOAT_PARSER_FN = float_parser_fn or _varsayilan_float


def _varsayilan_float(val):
    if val is None or str(val).strip() == "":
        return None
    try:
        return float(str(val).replace(",", "."))
    except (ValueError, TypeError):
        return None


_TR_SIRALAMA_TABLOSU = {
    ch: idx
    for idx, ch in enumerate("0123456789abcçdefgğhıijklmnoöprsştuüvyzqwx")
}


def _tr_siralama_anahtari(metin):
    s = str(metin or "").strip().replace("I", "ı").replace("İ", "i").lower()
    return tuple(_TR_SIRALAMA_TABLOSU.get(ch, 100 + ord(ch)) for ch in s)


def _tr_lower(metin):
    return str(metin or "").strip().replace("I", "ı").replace("İ", "i").lower()


def obp_ilceleri_getir():
    """Sadece OBP ile alan liselerin bulunduğu ilçeleri ve okul sayılarını Türkçe alfabetik döner."""
    sayac = {}
    for o in ISTANBUL_OBP_LISELER:
        if "OBP" in str(o.get("tur", "")).upper() and o.get("ilce"):
            ilce = o["ilce"].strip()
            sayac[ilce] = sayac.get(ilce, 0) + 1
    return sorted(sayac.keys(), key=_tr_siralama_anahtari)


def obp_ilce_sayilari_getir():
    """Her ilçe için toplam OBP lisesi sayısını döner."""
    sayac = {}
    for o in ISTANBUL_OBP_LISELER:
        if "OBP" in str(o.get("tur", "")).upper() and o.get("ilce"):
            ilce = o["ilce"].strip()
            sayac[ilce] = sayac.get(ilce, 0) + 1
    return sayac


def obp_lise_siralamasi_hesapla(
    obp_puani,
    ilce_filtre=None,
    sirala="obp_azalan",
    sadece_uygun=False,
    tur_filtre=None,
):
    # Listede yalnızca OBP (sınavsız yerel yerleştirme) ile öğrenci alan liseler yer alır
    kaynak = [
        o for o in ISTANBUL_OBP_LISELER
        if "OBP" in str(o.get("tur", "")).upper()
    ]
    if ilce_filtre and ilce_filtre.strip():
        hedef_ilce = _tr_lower(ilce_filtre)
        tam_eslesen = [o for o in kaynak if _tr_lower(o["ilce"]) == hedef_ilce]
        kaynak = tam_eslesen if tam_eslesen else [
            o for o in kaynak if hedef_ilce in _tr_lower(o["ilce"])
        ]

    tur_kod = (tur_filtre or "TUMU").strip().upper()
    if tur_kod == "ANADOLU":
        kaynak = [o for o in kaynak if o.get("tur_kodu") == "ANADOLU"]
    elif tur_kod == "MTAL":
        kaynak = [o for o in kaynak if o.get("tur_kodu") in {"MTAL", "CPAL"}]
    elif tur_kod == "IMAM_HATIP":
        kaynak = [o for o in kaynak if o.get("tur_kodu") == "IMAM_HATIP"]

    sonuc = []
    for okul in kaynak:
        item = dict(okul)
        if obp_puani is not None:
            fark = round(float(obp_puani) - okul["obp_puan"], 2)
            item["obp_farki"] = fark
            item["yerlesebilir_mi"] = fark >= 0
            if fark >= 0:
                item["obp_durum"] = "OBP Uygun / Yerleşebilir"
                item["obp_notu"] = f"OBP puanın bu okulun bandının +{fark} puan üzerinde."
            elif fark >= -5.0:
                item["obp_durum"] = "Sınırda / Yakın"
                item["obp_notu"] = f"Bu okulun OBP bandına {abs(fark)} puan mesafede; dönem sonu notlarıyla yakalanabilir."
            else:
                item["obp_durum"] = "Üst OBP Bandı"
                item["obp_notu"] = f"Bu okul için OBP puanının {abs(fark)} puan daha yüksek olması gerekir."
        else:
            item["obp_farki"] = None
            item["yerlesebilir_mi"] = None
            item["obp_durum"] = "OBP Girilmedi"
            item["obp_notu"] = "OBP puanını girdiğinde bu okul için fark ve uygunluk durumu hesaplanır."
        sonuc.append(item)

    if sadece_uygun and obp_puani is not None:
        sonuc = [x for x in sonuc if x["obp_farki"] is not None and x["obp_farki"] >= 0]

    sirala_kod = (sirala or "obp_azalan").strip().lower()
    if sirala_kod == "obp_artan":
        sonuc.sort(key=lambda x: (x["obp_puan"], _tr_siralama_anahtari(x["ilce"]), _tr_siralama_anahtari(x["ad"])))
    elif sirala_kod == "ilce_artan":
        sonuc.sort(key=lambda x: (_tr_siralama_anahtari(x["ilce"]), -x["obp_puan"], _tr_siralama_anahtari(x["ad"])))
    elif sirala_kod == "ilce_obp_artan":
        sonuc.sort(key=lambda x: (_tr_siralama_anahtari(x["ilce"]), x["obp_puan"], _tr_siralama_anahtari(x["ad"])))
    elif sirala_kod == "uygunluk" and obp_puani is not None:
        sonuc.sort(
            key=lambda x: (
                0 if x["obp_farki"] >= 0 else 1,
                -x["obp_puan"] if x["obp_farki"] >= 0 else abs(x["obp_farki"]),
                _tr_siralama_anahtari(x["ilce"]),
            )
        )
    else:
        sonuc.sort(key=lambda x: (-x["obp_puan"], _tr_siralama_anahtari(x["ilce"]), _tr_siralama_anahtari(x["ad"])))

    return sonuc


def obp_lise_bul_by_slug(slug):
    for okul in ISTANBUL_OBP_LISELER:
        if okul["slug"] == slug:
            return dict(okul)
    return None


def _deneme_degeri_al(deneme, key, idx):
    if isinstance(deneme, dict):
        return deneme.get(key)
    if isinstance(deneme, (list, tuple)) and len(deneme) > idx:
        return deneme[idx]
    return None


def _lgs_net_ten_obp_tahmini(lgs_net):
    if lgs_net is None:
        return None
    try:
        net_val = float(lgs_net)
    except (ValueError, TypeError):
        return None
    # LGS toplam 90 soru üzerinden nete göre 50.0 - 100.0 bandında yaklaşık OBP tahmini
    oran = max(0.0, min(1.0, net_val / 90.0))
    return round(50.0 + (oran * 50.0), 2)


def _obp_ve_lgs_net_coz(son_deneme, parser, form_data=None):
    obp_override = parser(form_data.get("obp_puani")) if form_data else None
    raw_obp = (
        _deneme_degeri_al(son_deneme, "obp_puani", 3)
        if isinstance(son_deneme, dict)
        else None
    )
    obp_kayitli = parser(raw_obp)

    # _denemeleri_getir tuple yapısı: (sinav_turu, deneme_adi, tyt_net, ayt_net, calc_score, lgs_net, yuzdelik_dilim, zayif_dersler, total_net)
    raw_lgs_net = (
        _deneme_degeri_al(son_deneme, "lgs_net", 5)
        if isinstance(son_deneme, dict)
        else _deneme_degeri_al(son_deneme, "lgs_net", 5)
    )
    lgs_net = parser(raw_lgs_net)

    if obp_override is not None:
        return obp_override, lgs_net, False
    if obp_kayitli is not None:
        return obp_kayitli, lgs_net, False

    tahmini_obp = _lgs_net_ten_obp_tahmini(lgs_net)
    return tahmini_obp, lgs_net, tahmini_obp is not None


@obp_lise_bp.route("/obp-liseler", methods=["GET", "POST"])
def obp_liseler_sayfasi():
    parser = _FLOAT_PARSER_FN or _varsayilan_float
    ogrenci_id = aktif_ogrenci_id_coz()
    if not ogrenci_id:
        flash("İşlem yapmak için önce kendi listenizden bir öğrenci ekleyin veya seçin.", "info")
        return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))

    ilce_filtre = (request.values.get("ilce") or "").strip()
    tur_filtre = (request.values.get("tur") or "TUMU").strip().upper()
    sirala = (request.values.get("sirala") or "obp_azalan").strip()
    sadece_uygun = (request.values.get("sadece_uygun") or "").strip() in {"1", "true", "on", "evet"}

    form_kaynak = request.form if request.method == "POST" else None
    obp_override = parser(form_kaynak.get("obp_puani")) if form_kaynak else parser(request.args.get("obp_puani"))
    if request.method == "POST" and obp_override is not None:
        try:
            from nitelikli_liseler import lgs_obp_kaydet
            lgs_obp_kaydet(ogrenci_id, obp_override)
        except Exception:
            pass

    son_deneme = _SON_LGS_DENEME_FN(ogrenci_id) if _SON_LGS_DENEME_FN else None
    obp_puani, lgs_net, obp_tahmini_mi = _obp_ve_lgs_net_coz(
        son_deneme,
        parser,
        form_data={"obp_puani": obp_override} if obp_override is not None else form_kaynak,
    )
    lgs_puan = parser(_deneme_degeri_al(son_deneme, "calculated_placement_score", 4))

    sirali_liseler = obp_lise_siralamasi_hesapla(
        obp_puani,
        ilce_filtre=ilce_filtre,
        sirala=sirala,
        sadece_uygun=sadece_uygun,
        tur_filtre=tur_filtre,
    )
    tum_ilceler = obp_ilceleri_getir()
    ilce_sayilari = obp_ilce_sayilari_getir()
    uygun_okul_sayisi = sum(1 for o in sirali_liseler if o.get("yerlesebilir_mi"))

    return render_template(
        "obp_liseler.html",
        ogrenci_id=ogrenci_id,
        son_deneme=son_deneme,
        lgs_net=lgs_net,
        lgs_puan=lgs_puan,
        obp_puani=obp_puani,
        obp_tahmini_mi=obp_tahmini_mi,
        ilce_filtre=ilce_filtre,
        tur_filtre=tur_filtre,
        sirala=sirala,
        sadece_uygun=sadece_uygun,
        tum_ilceler=tum_ilceler,
        ilce_sayilari=ilce_sayilari,
        uygun_okul_sayisi=uygun_okul_sayisi,
        toplam_okul=len(sirali_liseler),
        liseler=sirali_liseler,
    )


@obp_lise_bp.route("/obp-liseler/<slug>")
def obp_lise_detay_sayfasi(slug):
    parser = _FLOAT_PARSER_FN or _varsayilan_float
    ogrenci_id = aktif_ogrenci_id_coz()
    if not ogrenci_id:
        flash("İşlem yapmak için önce kendi listenizden bir öğrenci ekleyin veya seçin.", "info")
        return redirect(url_for("main_routes.ogrenci_kayit_sayfasi"))
    okul = obp_lise_bul_by_slug(slug)
    if not okul:
        return "OBP lisesi bulunamadı", 404

    son_deneme = _SON_LGS_DENEME_FN(ogrenci_id) if _SON_LGS_DENEME_FN else None
    obp_puani, lgs_net, obp_tahmini_mi = _obp_ve_lgs_net_coz(son_deneme, parser)
    sirali = obp_lise_siralamasi_hesapla(obp_puani)
    okul_detay = next((o for o in sirali if o["slug"] == slug), okul)
    okul_detay.setdefault("durum_etiketi", okul_detay.get("obp_durum", "OBP Lisesi"))
    okul_detay.setdefault("projeksiyon_notu", okul_detay.get("obp_notu", ""))

    return render_template(
        "lise_detay.html",
        ogrenci_id=ogrenci_id,
        lise=okul_detay,
        lgs_net=lgs_net,
        obp_puani=obp_puani,
        obp_tahmini_mi=obp_tahmini_mi,
        projeksiyon={"alternatif_rota": {"aktif": True}},
        obp_modu=True,
    )
