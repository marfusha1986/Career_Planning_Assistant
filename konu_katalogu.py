"""
Ders bazlı konu katalogları (MEB/ÖSYM kazanım adlarına yakın, deneme analizi girişi için).

Yapı: KONU_KATALOGU[oturum][ders_adi] -> [konu_adı, ...]
Deneme girişinde her dersin altında bu konular D/Y olarak girilebilir; eksiklik
tespiti ve PDF çıktısı bu katalog üzerinden çalışır.
"""

KONU_KATALOGU = {
    "LGS": {
        "Türkçe": [
            "Sözcükte Anlam", "Cümlede Anlam", "Paragraf (Ana Düşünce / Yardımcı Düşünce)",
            "Paragraf (Yapı / Akış)", "Paragraf (Anlatım Biçimi / Söz Sanatları)",
            "Cümle Ögeleri", "Sözcük Türleri (İsim, Zamir, Sıfat, Zarflar)", "Edat-Bağlaç-Ünlem",
            "Fiilimsi (Mastar, Ortaç, Ulaç)", "Cümlenin Türleri", "Anlatım Bozukluğu", "Yazım Kuralları", "Noktalama İşaretleri",
        ],
        "Matematik": [
            "Çarpanlar ve Katlar / EBOB-EKOK", "Üslü İfadeler", "Kareköklü İfadeler",
            "Veri Analizi (Merkezi Eğilim ve Yayılım)", "Basit Olayların Olma Olasılığı",
            "Cebirsel İfadeler ve Özdeşlikler", "Doğrusal Denklemler", "Eşitsizlikler",
            "Üçgenler ve Eşlik - Benzerlik", "Dönüşüm Geometrisi", "Geometrik Cisimler (Hacim / Alan)",
            "Eğim ve Doğrunun Grafiği", "Eşitlik ve Denklem Problemleri", "Sayı Problemleri",
        ],
        "Fen Bilimleri": [
            "Mevsimler ve İklim", "DNA ve Genetik Şifre", "Genotip ve Fenotip (Kalıtım)",
            "Mutasyon, Modifikasyon ve Adaptasyon", "Basınç ve Kaldırma Kuvveti",
            "Madde ve Endüstri", "Fiziksel ve Kimyasal Değişimler", "Basit Makineler",
            "Doğadaki Enerji Dönüşümleri", "Elektrik Yükleri ve Elektrik Enerjisi",
            "Sıvıların Kaldırma Kuvveti Uygulamaları", "Işık ve Ses (Yansıma / Kırılma)", "Gökyüzü ve Uzay",
        ],
        "T.C. İnkılap Tarihi": [
            "Atatürk'ün Hayatı ve Eserleri", "Millî Mücadele Başlangıcı (Kongreler)",
            "Kurtuluş Savaşı Cepheleri", "Atatürk İlkeleri", "Cumhuriyet Dönemi Islahatları",
            "Atatürk Dönemi İç ve Dış Politika", "Atatürk Kültür ve Medeniyet", "Demokratikleşme Çalışmaları",
        ],
        "Din Kültürü": [
            "İslamiyet'in Doğuşu ve İnanç Esasları", "İbadetler (Namaz, Oruç, Hac, Zekât)",
            "Ahlak ve Değerler", "Peygamberlerin Hayatı", "İslam Düşüncesi ve Bilim", "Kur'an ve Yorumu",
        ],
        "Yabancı Dil": [
            "Kelime Bilgisi (Vocabulary)", "Grammar (Zamanlar / Yapılar)",
            "Reading (Okuma Parçaları)", "Dialogue (Karşılıklı Konuşma)", "Sentence Completion (Cümle Tamamlama)",
            "Translation (Çeviri)", "Vocabulary in Context (Bağlamsal Kelime)",
        ],
    },
    "TYT": {
        "Türkçe": [
            "Paragraf (Ana Düşünce)", "Paragraf (Yardımcı Düşünce / Akış)", "Cümlede Anlam",
            "Paragraf (Anlatım Biçimi / Söz Sanatları)", "Sözcükte Anlam", "Cümle Ögeleri",
            "Sözcük Türleri", "Fiilimsi ve Fiiller", "Cümlenin Türleri", "Anlatım Bozukluğu",
            "Yazım Kuralları", "Noktalama",
        ],
        "Matematik": [
            "Temel Kavramlar ve Sayılar", "Rasyonel / Ondalık Sayılar", "Basit Eşitsizlikler",
            "Mutlak Değer", "Üslü ve Köklü Sayılar", "Çarpanlara Ayırma / Özdeşlikler",
            "Oran-Orantı", "Kümeler", "Fonksiyonlar", "Permütasyon-Kombinasyon / Olasılık",
            "Problemler (Sayı / Yaş / İşçi)", "Problemler (Yüzde-Kâr-Zarar / Karışım)",
            "Problemler (Hareket / Grafik)", "Karma Problemler",
        ],
        "Tarih": [
            "İslamiyet Öncesi Türk Tarihi", "Türk-İslam Devletleri", "Osmanlı Kuruluş ve Yükselme",
            "Osmanlı Dağılma (Islahatlar)", "Millî Mücadele Dönemi", "Atatürk Dönemi (İlkeler / İnkılaplar)",
            "Çağdaş Türk ve Dünya Tarihi",
        ],
        "Coğrafya": [
            "Türkiye'nin Coğrafi Konumu", "İklim ve Bitki Örtüsü", "Yer Şekilleri ve Harita Bilgisi",
            "Beşeri Coğrafya (Nüfus / Yerleşme)", "Türkiye'nin Ekonomik Faaliyetleri",
            "Bölgeler ve Doğal Kaynaklar", "Doğal Afetler", "İklim Tipleri ve Kuraklık",
        ],
        "Felsefe": [
            "Felsefeye Giriş", "Bilgi Felsefesi", "Varlık Felsefesi", "Ahlak Felsefesi",
            "Sanat Felsefesi", "Din Felsefesi", "Siyaset Felsefesi", "Bilim Felsefesi", "Felsefi Akımlar",
        ],
        "Din Kültürü": [
            "İnanç", "İbadet", "Ahlak ve Değerler", "Hz. Muhammed'in Hayatı", "Kur'an'a Göre Hz. Muhammed",
            "İslam Düşüncesi ve Bilim", "Melekler, Kader ve Ahiret", "İslam Medeniyeti",
        ],
        "Fizik": [
            "Madde ve Özellikleri", "Hareket ve Kuvvet", "İş, Güç ve Enerji", "Isı ve Sıcaklık",
            "Elektrik ve Manyetizma", "Basınç ve Kaldırma Kuvveti", "Optik (Işık ve Gölge / Aynalar / Mercekler)",
            "Dalga Olayları (Ses / Deprem)", "Modern Fizik ve Astrofizik",
        ],
        "Kimya": [
            "Kimya Bilimi ve Laboratuvar", "Atom ve Periyodik Sistem", "Kimyasal Türler Arası Etkileşimler",
            "Maddenin Hâlleri", "Doğa ve Kimya", "Karışımların Ayrılması", "Asitler-Bazlar-Tuzlar",
            "Kimyasal Tepkimeler", "Kimya Her Yerde",
        ],
        "Biyoloji": [
            "Canlıların Ortak Özellikleri ve İnorganik-Organik Bileşikler", "Hücre ve Organeller",
            "Madde Geçişi (Zar İletimi)", "Sınıflandırma ve Âlemler", "Hücre Bölünmeleri (Mitoz / Mayoz)",
            "Kalıtım", "Ekosistem Ekolojisi ve Madde Döngüleri", "Güncel Çevre Sorunları", "Sinir Sistemi ve Duyular",
        ],
    },
    "AYT": {
        "AYT Matematik": [
            "Türev (Temel Kavramlar / Uygulamalar)", "İntegral (Alan Hesapları)", "Limit ve Süreklilik",
            "Trigonometri", "Logaritma", "Diziler", "Fonksiyonlar (Bileşke / Ters)", "Polinomlar",
            "İkinci Dereceden Denklemler ve Eşitsizlikler", "Parabol ve Analitik Geometri", "Çember ve Daire",
            "Katı Cisimler", "Vektörler", "Olasılık ve İstatistik",
        ],
        "AYT Geometri": [
            "Üçgenler (Açı / Kenar Bağıntıları)", "Üçgenler (Alan / Benzerlik)", "Çokgenler ve Dörtgenler",
            "Çember ve Analitik Geometri", "Katı Cisimler (Prizma / Piramit / Küre)", "Dönüşüm Geometrisi",
        ],
        "AYT Fizik": [
            "Mekanik (Kuvvet ve Newton Yasaları)", "Mekanik (İş-Güç-Enerji / İtme-Momentum)",
            "Elektrik ve Manyetizma (Alanlar / Kuvvetler)", "Elektrik ve Manyetizma (Devreler)",
            "Manyetizma ve İndüksiyon", "Çembersel Hareket ve Kütle Çekimi", "Basit Harmonik Hareket",
            "Dalga Mekaniği (Girişim / Kırınım / Doppler)", "Atom Fiziği ve Modern Fizik", "Modern Fizik (Özel Görelilik / Fotoelektrik)",
        ],
        "AYT Kimya": [
            "Organik Kimya (Karbon Kimyasına Giriş)", "Organik Bileşikler (Alkol-Eter / Karbonil / Karboksil)",
            "Organik Bileşikler (Ester / Yağlar / Karbonhidratlar)", "Enerji Dönüşümleri (Entalpi)",
            "Tepkime Hızı", "Kimyasal Denge", "Asit-Baz Dengesi", "Çözünürlük Dengesi (Kçç)",
            "Elektrokimya", "Kimya ve Enerji",
        ],
        "AYT Biyoloji": [
            "Sindirim Sistemi", "Dolaşım ve Bağışıklık Sistemi", "Solunum Sistemi",
            "Üriner Sistem ve Denge", "Sinir Sistemi ve Endokrin Sistem", "Hormonlar",
            "Üreme Sistemi ve Gelişim", "Komünite ve Popülasyon Ekolojisi", "Genden Proteine (DNA / Protein Sentezi)",
            "Canlılık ve Enerji (Fotosentez / Kemosentez / Solunum)", "Bitki Biyolojisi", "Canlılar ve Çevre",
        ],
        "Türk Dili ve Edebiyatı": [
            "Anlam ve Anlatım (Söz Sanatları / Anlatım Biçimleri)", "Dönemler ve Edebiyat Tarihi",
            "Halk Edebiyatı (Halk Hikâyesi / Karacaoğlan / Köroğlu)", "Halk Edebiyatı (Nasreddin Hoca / Fıkra / Masal)",
            "Divan Edebiyatı (Kaynakları / İlk Temsilcileri)", "Divan Edebiyatı (Fuzuli / Baki / Nedim)",
            "Batı Edebiyatı Etkisindeki Eserler (Tanzimat / Servet-i Fünun / Fecr-i Ati)",
            "Milli Edebiyat (Yedi Meşaleciler / Cumhuriyet Dönemi Şiiri)", "Cumhuriyet Dönemi Roman ve Hikâye",
            "İslamiyet Öncesi ve Sonrası Türk Edebiyatı", "Garip / İkinci Yeni / Edebi Akımlar",
        ],
        "Tarih": [
            "Kültür ve Medeniyetler", "İlk Çağ Uygarlıkları (Mezopotamya / Mısır / Anadolu)",
            "İlk Çağ Uygarlıkları (Yunan / Roma)", "Türk-İslam Devletleri Tarihi (İlk ve Orta Çağ)",
            "Beylikten Devlete Osmanlı (Kuruluş / Yükselme)", "Osmanlı Dağılma Dönemi ve Islahatlar",
            "Atatürk İlkeleri ve Cumhuriyet", "Çağdaş Türk ve Dünya Tarihi (Soğuk Savaş / Küreselleşme)",
        ],
        "Coğrafya": [
            "Ekosistem ve Madde Döngüleri", "Türkiye'nin Coğrafi Konumu ve Önemi", "İklim Bilgisi (Elemanlar / Tipler)",
            "Yer Şekillerinin Oluşumu (İç ve Dış Kuvvetler)", "Beşeri Coğrafya (Nüfus / Göç / Yerleşme)",
            "Siyasi Coğrafya (Ülkeler / Sınırlar)", "Ekonomik Coğrafya (Tarım / Hayvancılık / Sanayi)",
            "Geçmişten Geleceğe Şehirleşme ve Türkiye'de Nüfus", "Doğa-İnsan Etkileşimi (Bölgeler)",
        ],
        "Felsefe": [
            "Felsefeye Giriş (Kavramlar / Alanlar)", "Bilgi Felsefesi (Doğruluk / Bilgi Türleri)",
            "Varlık Felsefesi (Zihin-Beden / Özgürlük)", "Ahlak Felsefesi (Etik Kuramlar)",
            "Sanat ve Güzellik Felsefesi", "Din Felsefesi", "Siyaset Felsefesi (Adalet / Devlet)",
            "Bilim Felsefesi (Yanlışlanabilirlik / Paradigmalar)", "Mantık (Önerme ve Çıkarım)",
        ],
        "Din Kültürü ve Ahlak Bilgisi": [
            "İnanç ve İbadetler", "İslam Düşüncesi ve Tasavvuf", "Ahlak ve Değerler",
            "Hz. Muhammed'in Hayatı ve Öğretileri", "Kur'an ve Yorumu (Tefsir / Hadis)",
            "İslam Medeniyeti ve Bilim", "Dinler Tarihi (Yahudilik / Hristiyanlık)", "İslam'da Mezhepler",
        ],
    },
}

# Konu eksik raporunda her ders için üretilecek tekrar önerisi PDF çıktısına başlık olarak düşer.
TEKRAR_ONERILERI = {
    "Türkçe": "Paragraf çözümü + dil bilgisi kısa notları çıkar; günlük 30 soru blok hâlinde çöz.",
    "Matematik": "Konu anlatımını tekrar et, önce temel sonra orta düzey 20 soru çöz; yanlışlarını deftere yaz.",
    "Fen Bilimleri": "Deney/kavram ağırlıklı konu tekrarı + kavram haritası çıkar; 15 soru çöz.",
    "T.C. İnkılap Tarihi": "Kronoloji şeması çıkar, olay-neden-sonuç ilişkisi kur; 15 soru çöz.",
    "Din Kültürü": "Kavram ezberi + kısa özet tekrar; 10 soru çöz.",
    "Yabancı Dil": "Kelime tekrarı + okuma parçası pratiği; günlük 20 soru.",
    "Tarih": "Kronoloji ve neden-sonuç tablosu çıkar; 15 soru çöz.",
    "Coğrafya": "Harita üzerinden konumlandırma pratiği + kavram tekrarı; 15 soru çöz.",
    "Felsefe": "Kavram sözlüğü çıkar, filozof-görüş eşleştirmesi yap; 10 soru çöz.",
    "Fizik": "Formül kartları çıkar; her formül için 3 uygulama sorusu çöz.",
    "Kimya": "Tepkime/olay mantığını kavramak için konu özeti + 15 soru.",
    "Biyoloji": "Sistem/diagram çizimi ile tekrar et; 15 soru çöz.",
    "AYT Matematik": "Türev/integral gibi ana eksik konuda konu anlatımı + 20 soru; hata defteri tut.",
    "AYT Geometri": "Şekil çizerek çözüm pratiği; 15 soru.",
    "AYT Fizik": "Konu anlatımı + yöntem kartları; 15 karma soru.",
    "AYT Kimya": "Organik kimya için akış şemaları çıkar; 15 soru.",
    "AYT Biyoloji": "Sistem diyagramları + hormon/enzim tabloları; 15 soru.",
    "Türk Dili ve Edebiyatı": "Dönem-eser-yazar kartları çıkar; paragraf ve dönem sorusu karışık 20 soru.",
    "Tarih-1": "Medeniyetler tablosu + kronoloji; 15 soru.",
    "Coğrafya-1": "İklim/yer şekilleri harita pratiği; 15 soru.",
    "Felsefe Grubu": "Akım-filozof-görüş eşleştirmesi; 10 soru.",
    "Din Kültürü ve Ahlak Bilgisi": "Kavram kartları; 10 soru.",
}


def konulari_getir(oturum, ders_adi):
    """(oturum, ders_adi) için konu listesini döndürür; bilinmiyorsa boş liste."""
    ot = (oturum or "").strip().upper()
    d_norm = " ".join(str(ders_adi or "").strip().lower().split())
    for ders_key, konular in (KONU_KATALOGU.get(ot) or {}).items():
        if ders_key.strip().lower() == d_norm:
            return list(konular)
    return []


def tekrar_onerisi_getir(ders_adi):
    d_norm = " ".join(str(ders_adi or "").strip().lower().split())
    for ders_key, oneri in TEKRAR_ONERILERI.items():
        if ders_key.strip().lower() == d_norm:
            return oneri
    return "Konu anlatımını tekrar et, temel düzeyden başlayarak 15 soru çöz; yanlışlarını not al."
