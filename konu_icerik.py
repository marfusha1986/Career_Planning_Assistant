"""
Konu Tekrarı, Konu İle İlgili Test Üretimi ve Öğretmen PDF Çıktısı Motoru.

Deneme sınavında tespit edilen (ders_adi, konu_adi) eksiklikleri için:
1. Kısa ve net Konu Tekrarı özeti + çözümlü örnek + dikkat ipucu üretir.
2. Konuyla doğrudan ilgili çoktan seçmeli pekiştirme testi (A-D şıklı + açıklamalı cevap anahtarı) üretir.
3. Öğretmenin çıktı alıp öğrenciye verebileceği A4 PDF dosyası oluşturur.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unicodedata

from konu_katalogu import tekrar_onerisi_getir

PROJE_KOKU = os.path.dirname(os.path.abspath(__file__))
KONU_PDF_KLASORU = os.path.join(PROJE_KOKU, "pdf")

TEST_SEVIYE_ADLARI = {
    1: "Test 1 — Temel Kavramlar ve Kazanım",
    2: "Test 2 — Uygulama ve Pekiştirme",
    3: "Test 3 — Yorum ve Analiz",
    4: "Test 4 — Sınav Provası",
}


def _norm_tr(metin: str) -> str:
    """Türkçe karakterleri sadeleştirerek anahtar kelime eşleştirmesini kolaylaştırır."""
    s = " ".join(str(metin or "").strip().lower().split())
    donusum = str.maketrans("çğıöşüâîû", "cgiosuaiu")
    s = s.translate(donusum)
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _soru(metin, siklar, dogru, aciklama):
    return {
        "soru": metin,
        "siklar": siklar,  # {"A": "...", "B": "...", "C": "...", "D": "..."}
        "dogru": dogru,
        "aciklama": aciklama,
    }


def _paket(
    baslik,
    ozet_maddeleri,
    ornek_soru,
    ornek_cozum,
    ipucu,
    sorular,
):
    return {
        "baslik": baslik,
        "ozet_maddeleri": ozet_maddeleri,
        "ornek_soru": ornek_soru,
        "ornek_cozum": ornek_cozum,
        "ipucu": ipucu,
        "sorular": sorular,
    }


# Anahtar kelime -> içerik paketi eşlemesi (öncelik sırasına göre taranır)
KONU_ICERIK_BANKASI = [
    # ===================== LGS FEN BİLİMLERİ =====================
    (
        ["genotip", "fenotip", "kalitim", "caprazlama", "alel", "baskin", "cekinik", "homozigot", "heterozigot", "mendel"],
        _paket(
            baslik="Kalıtım: Genotip, Fenotip ve Çaprazlama",
            ozet_maddeleri=[
                "Genotip: Canlının sahip olduğu genlerin (alel çiftlerinin) genetik yapısıdır (ör. AA, Aa, aa).",
                "Fenotip: Genotip ve çevre etkisiyle ortaya çıkan dış görünüş veya gözlemlenebilir özelliktir (ör. uzun boy, sarı tohum).",
                "Baskın (Dominant) Gen: Büyük harfle gösterilir (A). Hem homozigot (AA) hem heterozigot (Aa) durumda etkisini fenotipte gösterir.",
                "Çekinik (Resesif) Gen: Küçük harfle gösterilir (a). Fenotipte etkisini yalnızca homozigot (aa) durumda gösterebilir.",
                "Homozigot (Saf Döl): Aleller aynıdır (AA veya aa). Heterozigot (Melez Döl): Aleller farklıdır (Aa).",
                "İki melez (Aa × Aa) çaprazlandığında genotip oranı %25 AA, %50 Aa, %25 aa; fenotip oranı %75 baskın, %25 çekinik olur.",
            ],
            ornek_soru="Melez (heterozigot) mor çiçekli iki bezelye (Mm × Mm) çaprazlandığında beyaz çiçekli (mm) bezelye oluşma olasılığı yüzde kaçtır?",
            ornek_cozum="Mm × Mm çaprazlaması sonucu olası genotipler: MM, Mm, Mm, mm'dir. Çekinik özellik olan beyaz çiçek sadece 'mm' genotipinde ortaya çıkar (1/4 = %25).",
            ipucu="Sorularda 'melez/heterozigot' ifadesini gördüğünde Aa, 'saf döl baskın' için AA, 'çekinik fenotipli' birey için kesinlikle aa yazarak başla.",
            sorular=[
                _soru(
                    "Bezelyelerde uzun boyluluk (U) kısa boyluluğa (u) baskındır. Heterozigot uzun boylu iki bezelyenin çaprazlanması sonucu oluşacak yavru bezelyelerin genotip dağılımı aşağıdakilerden hangisidir?",
                    {
                        "A": "%100 Uu",
                        "B": "%50 UU, %50 uu",
                        "C": "%25 UU, %50 Uu, %25 uu",
                        "D": "%75 Uu, %25 uu",
                    },
                    "C",
                    "Uu × Uu çaprazlamasından 1 UU, 2 Uu ve 1 uu oluşur. Bu da %25 UU, %50 Uu, %25 uu demektir.",
                ),
                _soru(
                    "Aşağıdaki genotiplerden hangisine sahip bir bireyin fenotipinde çekinik özellik gözlenir?",
                    {
                        "A": "AA",
                        "B": "Aa",
                        "C": "Bb",
                        "D": "aa",
                    },
                    "D",
                    "Çekinik özellik yalnızca iki çekinik alelin bir araya geldiği homozigot çekinik (aa) genotipte fenotipe yansır.",
                ),
                _soru(
                    "Saf döl sarı tohumlu (SS) bir bezelye ile yeşil tohumlu (ss) bir bezelye çaprazlanıyor. Oluşacak F1 dölü ile ilgili aşağıdakilerden hangisi doğrudur?",
                    {
                        "A": "Tamamı heterozigot (Ss) ve sarı tohumlu olur.",
                        "B": "Yarısı sarı, yarısı yeşil tohumlu olur.",
                        "C": "Tamamı saf döl sarı (SS) olur.",
                        "D": "%25 oranında yeşil tohumlu bezelye oluşur.",
                    },
                    "A",
                    "SS × ss çaprazlamasında her yavru birinden S, diğerinden s alır; tamamı Ss (heterozigot) genotipli ve baskın özellik gereği sarı tohumlu olur.",
                ),
                _soru(
                    "Bir ailede doğacak ilk çocuğun kız, ikinci çocuğun erkek olma olasılıkları sırasıyla hangi seçenekte doğru verilmiştir?",
                    {
                        "A": "%25 ve %75",
                        "B": "%50 ve %50",
                        "C": "%50 ve %25",
                        "D": "%100 ve %50",
                    },
                    "B",
                    "Her doğum birbirinden bağımsızdır. Anneden X, babadan X veya Y gelme ihtimali eşit olduğundan her çocukta olasılık %50'dir.",
                ),
                _soru(
                    "Genotip ve fenotip kavramlarıyla ilgili aşağıdaki ifadelerden hangisi yanlıştır?",
                    {
                        "A": "Farklı genotiplere (AA ve Aa) sahip bireyler aynı fenotipte olabilir.",
                        "B": "Aynı genotipe sahip iki canlının çevre etkisiyle fenotipleri farklılaşabilir.",
                        "C": "Heterozigot bireyde çekinik alel bulunduğu için fenotipte çekinik özellik görülür.",
                        "D": "Genotip, bireyin anne ve babasından aldığı alel genlerin toplam yapısını ifade eder.",
                    },
                    "C",
                    "Heterozigot (Aa) bireyde baskın alel (A) çekinik alelin (a) etkisini örter; dolayısıyla fenotipte baskın özellik görülür.",
                ),
            ],
        ),
    ),
    (
        ["dna", "genetik sifre", "nukleotid", "kromozom", "organik baz", "eslenme"],
        _paket(
            baslik="DNA ve Genetik Kod",
            ozet_maddeleri=[
                "Büyüklük sırası (Büyükten küçüğe — KeDiGeN): Kromozom > DNA > Gen > Nükleotid.",
                "Nükleotid = Fosfat (P) + Deoksiriboz Şekeri (D) + Organik Baz (A, T, G veya S/C).",
                "Bir DNA molekülünde toplam nükleotid sayısı = toplam fosfat sayısı = toplam deoksiriboz şekeri sayısıdır.",
                "Karşılıklı zincir eşleşmesi: Adenin (A) ↔ Timin (T) ile 2'li, Guanin (G) ↔ Sitozin (S) ile 3'lü zayıf hidrojen bağı yapar (A=T, G=S).",
                "DNA'nın kendini eşlemesi hücre bölünmesi öncesinde gerçekleşir ve birbiriyle aynı iki DNA molekülü oluşur.",
            ],
            ornek_soru="Toplam 1200 nükleotidden oluşan bir DNA molekülünde 250 Adenin varsa kaç tane Guanin nükleotidi bulunur?",
            ornek_cozum="A = T olduğundan T = 250, A + T = 500'dür. Kalan 1200 - 500 = 700 nükleotid G + S'dir. G = S olduğu için Guanin = 700 / 2 = 350 olur.",
            ipucu="DNA'da toplam baz sayısı = toplam şeker = toplam fosfat eşitliğini unutma; verilen A veya G sayısından doğrudan diğerlerini çıkarabilirsin.",
            sorular=[
                _soru(
                    "Kalıtsal yapıların büyükten küçüğe doğru sıralanışı aşağıdakilerden hangisidir?",
                    {
                        "A": "Gen > Kromozom > DNA > Nükleotid",
                        "B": "Kromozom > DNA > Gen > Nükleotid",
                        "C": "DNA > Kromozom > Nükleotid > Gen",
                        "D": "Kromozom > Gen > DNA > Nükleotid",
                    },
                    "B",
                    "KeDiGeN kodlamasıyla: Kromozom > DNA > Gen > Nükleotid.",
                ),
                _soru(
                    "Bir DNA parçasında 400 şeker molekülü ve 80 Timin bazı bulunmaktadır. Bu DNA parçasındaki Sitozin bazı sayısı kaçtır?",
                    {
                        "A": "80",
                        "B": "120",
                        "C": "160",
                        "D": "240",
                    },
                    "B",
                    "Şeker sayısı toplam nükleotid sayısına (400) eşittir. T = 80 ise A = 80'dir (A+T = 160). G+S = 400 - 160 = 240; S = 240/2 = 120.",
                ),
                _soru(
                    "Canlıların birbirinden farklı kalıtsal özelliklere sahip olmasının temel nedeni aşağıdakilerden hangisidir?",
                    {
                        "A": "Nükleotidlerdeki fosfat ve şeker çeşitlerinin farklı olması",
                        "B": "Organik baz çeşitlerinin canlı türüne göre değişmesi",
                        "C": "DNA'daki nükleotidlerin sayı ve dizilişlerinin farklı olması",
                        "D": "DNA'nın sadece çift sarmal yapıda bulunması",
                    },
                    "C",
                    "Tüm canlılarda aynı 4 baz (A, T, G, S), şeker ve fosfat bulunur; farklılığı yaratan nükleotidlerin sayı ve dizilişidir.",
                ),
                _soru(
                    "DNA'nın kendini eşlemesi sırasında gerçekleşen olaylar için aşağıdakilerden hangisi yanlıştır?",
                    {
                        "A": "İki zincir arasındaki zayıf hidrojen bağları fermuar gibi açılır.",
                        "B": "Sitoplazmadaki serbest nükleotidler çekirdeğe girer.",
                        "C": "Oluşan iki yeni DNA'nın baz dizilimleri birbirinden farklıdır.",
                        "D": "Her yeni DNA'da bir eski ve bir yeni zincir bulunur.",
                    },
                    "C",
                    "Sağlıklı eşlenme sonucunda ana DNA ile birebir aynı genetik dizilime sahip iki yeni DNA oluşur.",
                ),
            ],
        ),
    ),
    (
        ["mutasyon", "modifikasyon", "adaptasyon", "dogal secilim", "biyoteknoloji"],
        _paket(
            baslik="Mutasyon, Modifikasyon ve Adaptasyon",
            ozet_maddeleri=[
                "Mutasyon: DNA veya kromozom yapısındaki kalıcı değişimlerdir. Üreme hücrelerinde görülürse kalıtsaldır; vücut hücrelerindeyse kalıtsal değildir.",
                "Modifikasyon: Çevre etkisiyle (sıcaklık, ışık, beslenme) genlerin işleyişinde meydana gelen kalıtsal olmayan değişimlerdir (ör. çuha çiçeği, bronzlaşma).",
                "Adaptasyon: Canlıların yaşadıkları ortama uyum sağlayarak yaşama ve üreme şansını artıran kalıtsal özellikleridir (ör. kutup ayısının beyaz kürkü).",
                "Doğal Seçilim: Ortama uyum sağlayan canlıların hayatta kalıp uyum sağlayamayanların elenmesi sürecidir.",
            ],
            ornek_soru="Sirke sineklerinin 16°C'de düz, 25°C'de kıvrık kanatlı gelişmesi ve kıvrık kanatlıların 16°C'de tekrar düz kanatlı yavru vermesi hangi kavrama örnektir?",
            ornek_cozum="Sıcaklık değişimiyle genlerin yapısı değil sadece işleyişi değiştiği ve etki kalkınca eski hâline döndüğü için Modifikasyon örneğidir.",
            ipucu="Genin YAPISI değişiyorsa Mutasyon; genin İŞLEYİŞİ değişiyor ve kalıtsal değilse Modifikasyon; yaşama şansını artırıp nesle aktarılıyorsa Adaptasyondur.",
            sorular=[
                _soru(
                    "Aşağıdaki örneklerden hangisi modifikasyon olarak değerlendirilir?",
                    {
                        "A": "Van kedisinin gözlerinin farklı renkte olması",
                        "B": "Spor yapan bir insanın kaslarının gelişmesi",
                        "C": "Kaktüsün yapraklarının diken şeklinde olması",
                        "D": "Orak hücreli anemi hastalığının görülmesi",
                    },
                    "B",
                    "Sporla kas gelişimi çevre/yaşam tarzı kaynaklı gen işleyişi değişimidir ve kalıtsal değildir (modifikasyon).",
                ),
                _soru(
                    "Adaptasyonlarla ilgili aşağıdakilerden hangisi doğrudur?",
                    {
                        "A": "Çevre şartları değiştiğinde hemen yok olurlar.",
                        "B": "Kalıtsal değildir, sonraki nesillere aktarılmaz.",
                        "C": "Aynı ortamda yaşayan farklı türlerde benzer adaptasyonlar görülebilir.",
                        "D": "Yalnızca hayvanlarda görülür, bitkilerde görülmez.",
                    },
                    "C",
                    "Çölde yaşayan tilki ve devenin ya da kutuplardaki ayı ve tilkinin benzer adaptasyonlar geliştirmesi buna örnektir.",
                ),
                _soru(
                    "Mutasyon ile ilgili aşağıdakilerden hangisi yanlıştır?",
                    {
                        "A": "X ışınları ve bazı kimyasallar mutasyona yol açabilir.",
                        "B": "Vücut hücrelerindeki mutasyonlar yavrulara aktarılır.",
                        "C": "Genlerin nükleotid diziliminde değişim meydana gelir.",
                        "D": "Zararlı olabileceği gibi yararlı mutasyonlar da olabilir.",
                    },
                    "B",
                    "Yalnızca üreme hücrelerinde (veya üreme ana hücrelerinde) oluşan mutasyonlar kalıtsaldır.",
                ),
            ],
        ),
    ),
    (
        ["mevsim", "iklim", "eksen egikligi", "hava olaylari", "21 haziran", "21 aralik"],
        _paket(
            baslik="Mevsimler ve İklim",
            ozet_maddeleri=[
                "Mevsimlerin oluşumunun temel nedeni: Dünya'nın dönme ekseninin 23°27' eğik olması ve Güneş etrafında dolanmasıdır.",
                "21 Haziran (Yaz Gündönümü): Kuzey Yarım Küre'de yaz başlangıcı, en uzun gündüz; Güneş ışınları Yengeç Dönencesi'ne dik düşer.",
                "21 Aralık (Kış Gündönümü): Kuzey Yarım Küre'de kış başlangıcı, en uzun gece; Güneş ışınları Oğlak Dönencesi'ne dik düşer.",
                "21 Mart ve 23 Eylül (Ekinoks): Gece-gündüz süreleri dünyanın her yerinde eşittir (12 saat); Güneş ışınları Ekvator'a dik düşer.",
                "İklim geniş alanda uzun yıllar boyunca gözlenen ortalama hava şartlarıdır (klimatoloji). Hava olayları dar alanda kısa sürelidir (meteoroloji).",
            ],
            ornek_soru="21 Aralık tarihinde Türkiye'de (Kuzey Yarım Küre) yaşanan mevsim ve gece-gündüz durumu nedir?",
            ornek_cozum="21 Aralık'ta Güneş ışınları Güney Yarım Küre'deki Oğlak Dönencesi'ne dik gelir; Türkiye'de kış mevsimi başlar ve yılın en uzun gecesi yaşanır.",
            ipucu="Güneş ışınlarının dik/dik açıya yakın geldiği yarım kürede birim yüzeye düşen enerji artar, gölge boyu kısalır ve yaz yaşanır.",
            sorular=[
                _soru(
                    "Mevsimlerin oluşmasında aşağıdakilerden hangisi etkilidir?",
                    {
                        "A": "Dünya'nın Güneş'e olan uzaklığının yıl içinde değişmesi",
                        "B": "Dünya'nın eksen eğikliği ve Güneş etrafındaki dolanma hareketi",
                        "C": "Ay'ın Dünya etrafındaki dolanma hareketi",
                        "D": "Dünya'nın kendi ekseni etrafında dönmesi",
                    },
                    "B",
                    "Mevsimler eksen eğikliği (23°27') ve yıllık dolanma hareketi nedeniyle Güneş ışınlarının düşme açısının değişmesiyle oluşur.",
                ),
                _soru(
                    "21 Haziran'da Güney Yarım Küre'de bulunan bir şehir için aşağıdakilerden hangisi doğrudur?",
                    {
                        "A": "Yaz mevsimi başlar.",
                        "B": "En uzun gündüz yaşanır.",
                        "C": "Kış mevsimi başlar ve en uzun gece yaşanır.",
                        "D": "Gece ve gündüz süresi eşittir.",
                    },
                    "C",
                    "21 Haziran'da Kuzey Yarım Küre'de yaz ve en uzun gündüz yaşanırken Güney Yarım Küre'de kış ve en uzun gece yaşanır.",
                ),
                _soru(
                    "Aşağıdaki ifadelerden hangisi 'iklim' kavramına aittir?",
                    {
                        "A": "Yarın öğleden sonra Ankara'da sağanak yağış bekleniyor.",
                        "B": "Sabah saatlerinde sis nedeniyle görüş mesafesi düştü.",
                        "C": "Akdeniz Bölgesi'nde yazlar sıcak ve kurak, kışlar ılık ve yağışlı geçer.",
                        "D": "Bu hafta sonu rüzgâr kuzeyden sert esecek.",
                    },
                    "C",
                    "Uzun yıllar boyunca gözlemlenen genel ortalama durumlar iklimi ifade eder.",
                ),
            ],
        ),
    ),
    (
        ["basinc", "kaldirma kuvveti", "pascal", "torricelli"],
        _paket(
            baslik="Basınç (Katı, Sıvı, Gaz) ve Pascal Prensibi",
            ozet_maddeleri=[
                "Katı Basıncı: P = G / S (Ağırlık ile doğru, temas yüzey alanı ile ters orantılıdır). Katılar kuvveti aynen iletir.",
                "Sıvı Basıncı: P = h · d · g (Derinlik h ve sıvının yoğunluğu d ile doğru orantılıdır; kabın şekline bağlı değildir).",
                "Pascal Prensibi: Sıvılar üzerlerine uygulanan basıncı her yöne ve aynı büyüklükte iletir (hidrolik fren, berber koltuğu).",
                "Açık Hava Basıncı (Gaz Basıncı): Deniz seviyesinden yukarılara çıkıldıkça açık hava basıncı azalır (Torricelli deneyi: 76 cmHg).",
            ],
            ornek_soru="Ağırlığı 60 N olan bir cismin taban alanı 3 m² olan yüzeyden 1 m² olan yüzeye çevrilirse yere yaptığı basınç nasıl değişir?",
            ornek_cozum="İlk basınç P1 = 60 / 3 = 20 Pa. İkinci basınç P2 = 60 / 1 = 60 Pa. Yüzey alanı 3 kat küçüldüğü için basınç 3 kat artar.",
            ipucu="Sıvı basıncında kabın genişliği değil sadece sıvının açık yüzeyine olan dik derinliği (h) ve yoğunluğu (d) önemlidir!",
            sorular=[
                _soru(
                    "Katı bir cismin ağırlığı sabit tutularak yere temas eden yüzey alanı yarıya indirilirse, zemine uyguladığı basınç nasıl değişir?",
                    {
                        "A": "Yarıya iner",
                        "B": "Değişmez",
                        "C": "2 katına çıkar",
                        "D": "4 katına çıkar",
                    },
                    "C",
                    "P = G/S formülüne göre yüzey alanı S yarıya düşerse basınç 2 katına çıkar.",
                ),
                _soru(
                    "Şekilleri farklı fakat içlerindeki su yüksekliği aynı olan iki kabın tabanlarına etki eden sıvı basınçları nasıl karşılaştırılır?",
                    {
                        "A": "Geniş olan kabın tabanındaki basınç daha büyüktür.",
                        "B": "Dar olan kabın tabanındaki basınç daha büyüktür.",
                        "C": "İki kabın tabanındaki sıvı basınçları eşittir.",
                        "D": "Sıvı hacmi fazla olan kapta basınç büyüktür.",
                    },
                    "C",
                    "Sıvı basıncı (h·d·g) kabın şekline ve sıvı miktarına değil, derinliğe ve yoğunluğa bağlıdır.",
                ),
                _soru(
                    "Açık hava basıncıyla ilgili olarak deniz seviyesinden bir dağın zirvesine doğru çıkıldıkça Torricelli düzeneğindeki cıva yüksekliği nasıl değişir?",
                    {
                        "A": "Artar",
                        "B": "Azalır",
                        "C": "Değişmez",
                        "D": "Önce artar sonra azalır",
                    },
                    "B",
                    "Yukarılara çıkıldıkça atmosfer kalınlığı ve gaz yoğunluğu azaldığı için açık hava basıncı ve cıva yüksekliği azalır.",
                ),
            ],
        ),
    ),
    (
        ["madde ve endustri", "periyodik", "asit", "baz", "fiziksel ve kimyasal", "kimyasal tepkime"],
        _paket(
            baslik="Madde ve Endüstri: Periyodik Sistem, Tepkimeler ve Asit-Baz",
            ozet_maddeleri=[
                "Periyodik Sistem: Yatay sıralara 'periyot' (7 adet), dikey sütunlara 'grup' (18 adet) denir. Elementler artan atom numarasına göre sıralanır.",
                "Metaller parlak ve iletkendir; Ametaller mat ve kırılgandır; Yarı metaller her iki özelliği de kısmen taşır.",
                "Fiziksel Değişim: Maddenin sadece dış görünümü ve hâli değişir (erime, kesilme). Kimyasal Değişim: İç yapısı değişir, yeni madde oluşur (yanma, paslanma, mayalanma).",
                "Kimyasal Tepkimelerde toplam kütle, atom sayısı ve atom cinsi korunur; molekül sayısı değişebilir.",
                "pH Ölçeği: 0–7 arası Asit (H+ iyonu, mavi turnusolu kırmızıya çevirir), 7 Nötr, 7–14 arası Baz (OH- iyonu, kırmızı turnusolu maviye çevirir).",
            ],
            ornek_soru="pH değeri 3 olan X sıvısı ile pH değeri 11 olan Y sıvısı karıştırıldığında gerçekleşen olay ve pH değişimi hakkında ne söylenebilir?",
            ornek_cozum="X asit (pH<7), Y baz (pH>7) olduğundan aralarında nötralleşme tepkimesi gerçekleşir; tuz ve su oluşur.",
            ipucu="Kimyasal tepkime sorularında girenlerin toplam kütlesi = ürünlerin toplam kütlesi eşitliğini (Kütlenin Korunumu) mutlaka kontrol et.",
            sorular=[
                _soru(
                    "Aşağıdaki olaylardan hangisi kimyasal değişime örnektir?",
                    {
                        "A": "Buzun eriyerek suya dönüşmesi",
                        "B": "Şekerin suda çözünmesi",
                        "C": "Ekmeğin küflenmesi",
                        "D": "Camın kırılması",
                    },
                    "C",
                    "Küflenme maddenin iç yapısının değiştiği ve yeni maddelerin oluştuğu bir kimyasal değişimdir.",
                ),
                _soru(
                    "Mavi turnusol kâğıdını kırmızıya çeviren ve tatları ekşi olan maddelerle ilgili aşağıdakilerden hangisi doğrudur?",
                    {
                        "A": "pH değerleri 7'den büyüktür.",
                        "B": "Sulu çözeltilerine H+ iyonu verirler (Asit).",
                        "C": "Ele kayganlık hissi verirler.",
                        "D": "Bazik özellik gösterirler.",
                    },
                    "B",
                    "Turnusolu kırmızıya çeviren ve ekşi olan maddeler asittir; sulu çözeltilere H+ iyonu verir ve pH < 7'dir.",
                ),
                _soru(
                    "Kapalı bir kapta gerçekleşen A + B → C tepkimesinde 16 g A ve 32 g B tamamen harcanıyor. Oluşan C maddesinin kütlesi kaç gramdır?",
                    {
                        "A": "16 g",
                        "B": "32 g",
                        "C": "48 g",
                        "D": "64 g",
                    },
                    "C",
                    "Kütlenin korunumu yasasına göre girenlerin toplam kütlesi (16 + 32 = 48 g) ürünlerin toplam kütlesine eşittir.",
                ),
            ],
        ),
    ),
    (
        ["basit makineler", "makara", "kaldirac", "egik duzlem", "disli"],
        _paket(
            baslik="Basit Makineler",
            ozet_maddeleri=[
                "Basit makineler işten veya enerjiden kazanç sağlamaz! Sadece kuvvetten ya da yoldan kazanç sağlar veya kuvvetin yönünü değiştirir.",
                "Kuvvetten kazanç varsa aynı oranda yoldan kayıp vardır (F · kuvvet kolu = P · yük kolu).",
                "Sabit Makara: Kuvvetten kazanç yoktur (F = P), yalnızca kuvvetin yönünü değiştirir.",
                "Hareketli Makara: Kuvvetten 2 kat kazanç sağlar (F = P/2), yoldan 2 kat kayıp vardır.",
                "Eğik Düzlem: Her zaman kuvvetten kazanç sağlar; eğim azaldıkça (yol uzadıkça) kuvvet kazancı artar.",
            ],
            ornek_soru="Ağırlığı önemsiz bir hareketli makara ile 100 N'luk yükü dengede tutmak için uygulanması gereken kuvvet kaç N'dur?",
            ornek_cozum="Hareketli makarada yük iki ipe bölündüğünden F = 100 / 2 = 50 N olur.",
            ipucu="'İşten kazanç sağlar' ifadesi her zaman YANLIŞTIR! Çeldiricilerde ilk olarak bunu ele.",
            sorular=[
                _soru(
                    "Aşağıdaki ifadelerden hangisi tüm basit makineler için ortaktır?",
                    {
                        "A": "Hepsi kuvvetten kazanç sağlar.",
                        "B": "Hepsi işten kazanç sağlar.",
                        "C": "İş yapma kolaylığı sağlarlar ancak enerjiden kazanç sağlamazlar.",
                        "D": "Hepsi kuvvetin yönünü değiştirir.",
                    },
                    "C",
                    "Hiçbir basit makine işten ve enerjiden kazanç sağlamaz; hepsi iş yapma kolaylığı sağlar.",
                ),
                _soru(
                    "Kuvvet kolunun yük kolundan uzun olduğu bir kaldıraç için aşağıdakilerden hangisi doğrudur?",
                    {
                        "A": "Kuvvetten kazanç, yoldan kayıp vardır.",
                        "B": "Yoldan kazanç, kuvvetten kayıp vardır.",
                        "C": "Ne kuvvetten ne yoldan kazanç vardır.",
                        "D": "Uygulanan kuvvet yükten büyüktür.",
                    },
                    "A",
                    "Kuvvet kolu > yük kolu ise daha küçük kuvvetle büyük yük dengelenir; kuvvetten kazanç, yoldan kayıp oluşur.",
                ),
                _soru(
                    "Sabit makara kullanılarak 60 N ağırlığındaki bir yük 2 metre yukarı çekiliyor. İpin ucu kaç metre çekilmiştir ve uygulanan kuvvet kaç N'dur?",
                    {
                        "A": "2 m — 30 N",
                        "B": "4 m — 30 N",
                        "C": "2 m — 60 N",
                        "D": "4 m — 60 N",
                    },
                    "C",
                    "Sabit makarada kuvvet ve yol kazancı yoktur: F = 60 N ve ip 2 m çekilir.",
                ),
            ],
        ),
    ),
    (
        ["enerji donusumleri", "fotosentez", "solunum", "besin zinciri", "madde donguleri"],
        _paket(
            baslik="Enerji Dönüşümleri, Fotosentez ve Solunum",
            ozet_maddeleri=[
                "Besin Zinciri: Üreticiler (bitkiler) → 1. Tüketiciler (otçullar) → 2. Tüketiciler → Ayrıştırıcılar. Yukarı çıkıldıkça aktarılan enerji azalır (%10 kuralı), biyolojik birikim artar.",
                "Fotosentez: Karbondioksit + Su —(Işık & Klorofil)→ Besin (Glikoz) + Oksijen. Yalnızca ışık varlığında üreticilerde gerçekleşir.",
                "Oksijenli Solunum: Besin + Oksijen → Karbondioksit + Su + ATP (Enerji). Gece gündüz tüm canlı hücrelerde kesintisiz gerçekleşir.",
                "Fotosentez hızını etkileyen faktörler: Işık şiddeti, ışığın rengi (kırmızı ve mor en yüksek, yeşil en düşük), CO2 miktarı, sıcaklık.",
            ],
            ornek_soru="Yeşil bir bitkinin fotosentez hızı hangi renkteki ışık altında en yavaştır?",
            ornek_cozum="Bitkiler yeşil ışığın büyük kısmını yansıttığı için fotosentez hızı en düşük yeşil ışıkta, en yüksek mor ve kırmızı ışıkta gerçekleşir.",
            ipucu="Sorularda 'gece karanlık ortam' deniyorsa fotosentez DURUR ama solunum DEVAM EDER!",
            sorular=[
                _soru(
                    "Fotosentez olayı sırasında aşağıdakilerden hangisi üretilir?",
                    {
                        "A": "Karbondioksit ve Su",
                        "B": "Besin ve Oksijen",
                        "C": "Karbondioksit ve ATP",
                        "D": "Azot ve Su",
                    },
                    "B",
                    "Fotosentezde ışık enerjisiyle CO2 ve su kullanılarak besin (glikoz) ve oksijen üretilir.",
                ),
                _soru(
                    "Bir besin zincirinde üreticiden son tüketiciye doğru gidildikçe aşağıdakilerden hangisi artar?",
                    {
                        "A": "Aktarılan enerji miktarı",
                        "B": "Birey sayısı",
                        "C": "Dokulardaki zehirli madde (biyolojik) birikimi",
                        "D": "Biyokütle",
                    },
                    "C",
                    "Besin piramidinin üst basamaklarına çıkıldıkça aktarılan enerji azalırken zehirli madde birikimi artar.",
                ),
                _soru(
                    "Oksijenli solunum ile ilgili aşağıdakilerden hangisi yanlıştır?",
                    {
                        "A": "Canlıların enerji (ATP) ihtiyacını karşılar.",
                        "B": "Bitkilerde sadece gece gerçekleşir.",
                        "C": "Ortama karbondioksit ve su verir.",
                        "D": "Işık olmasa da devam eder.",
                    },
                    "B",
                    "Solunum canlılığın devamı için gece-gündüz kesintisiz olarak gerçekleşir.",
                ),
            ],
        ),
    ),
    (
        ["elektrik", "manyetizma", "elektroskop", "topraklama"],
        _paket(
            baslik="Elektrik Yükleri, Elektriklenme ve Topraklama",
            ozet_maddeleri=[
                "Aynı cins yükler (+/+ veya -/-) birbirini iter; zıt cins yükler (+/-) birbirini çeker. Yüklü cisim nötr cismi çeker.",
                "Sürtünme ile elektriklenme: Cam çubuk ipek kumaşa sürtülürse cam (+), ipek (-) yüklenir. Ebonit çubuk yün kumaşa sürtülürse ebonit (-), yün (+) yüklenir.",
                "Dokunma ile elektriklenmede cisimler toplam yükü paylaşır ve son durumda aynı cins yükle yüklenirler.",
                "Topraklama: Yüklü bir cismin iletken telle toprağa bağlanarak nötr hâle getirilmesidir (fazla (-) yükler toprağa akar ya da topraktan (-) yük gelir).",
            ],
            ornek_soru="Pozitif (+) yüklü bir K küresi, nötr bir L küresine dokundurulup ayrılırsa son yük işaretleri ne olur?",
            ornek_cozum="Dokunma ile elektriklenmede toplam yük paylaşılır. K (+) olduğu için her iki küre de son durumda (+) yüklü olur.",
            ipucu="Hareket eden yükler her zaman NEGATİF (-) yüklerdir (elektronlar); pozitif (+) yükler (protonlar) atom çekirdeğinde sabit kalır!",
            sorular=[
                _soru(
                    "Yün kumaşa sürtülen ebonit (plastik) çubuğun yük durumu aşağıdakilerden hangisi olur?",
                    {
                        "A": "Ebonit çubuk pozitif (+), yün kumaş negatif (-) yüklenir.",
                        "B": "Ebonit çubuk negatif (-), yün kumaş pozitif (+) yüklenir.",
                        "C": "İkisi de nötr kalır.",
                        "D": "İkisi de pozitif (+) yüklenir.",
                    },
                    "B",
                    "Ebonit yüne sürtüldüğünde elektron alır ve (-) yüklenir; yün ise (+) yüklenir.",
                ),
                _soru(
                    "Negatif (-) yüklü bir elektroskobun yaprakları açıktır. Topuza daha fazla (-) yük dokundurulursa yapraklar nasıl hareket eder?",
                    {
                        "A": "Tamamen kapanır.",
                        "B": "Biraz kapanır.",
                        "C": "Biraz daha açılır.",
                        "D": "Önce kapanır sonra açılır.",
                    },
                    "C",
                    "Aynı cins fazla yük geldiğinde elektroskoptaki net (-) yük artacağından yapraklar daha fazla iterek biraz daha açılır.",
                ),
                _soru(
                    "Topraklama ile ilgili aşağıdakilerden hangisi doğrudur?",
                    {
                        "A": "Pozitif yüklü cisim topraklandığında cisimdeki (+) yükler toprağa akar.",
                        "B": "Topraklama sonrası cisim nötr hâle gelir.",
                        "C": "Negatif yüklü cisim topraklandığında topraktan cisme (-) yük geçer.",
                        "D": "Yalnızca yalıtkan cisimlerde uygulanır.",
                    },
                    "B",
                    "Topraklama fazla yükü dengeleyerek iletken cismi nötr hâle getirir; hareket edenler yalnızca (-) yüklerdir.",
                ),
            ],
        ),
    ),
    # ===================== LGS MATEMATİK =====================
    (
        ["carpanlar ve katlar", "ebob", "ekok", "asal"],
        _paket(
            baslik="Çarpanlar ve Katlar • EBOB - EKOK",
            ozet_maddeleri=[
                "EBOB (En Büyük Ortak Bölen): Bütünü eş parçalara ayırma, eşit aralıklarla ağaç/direk dikme, bidon/çuval doldurma sorularında kullanılır.",
                "EKOK (En Küçük Ortak Kat): Küçük parçalardan büyük şekil yapma, aynı anda çalan ziller, nöbet/sefer buluşma sorularında kullanılır.",
                "İki sayının çarpımı, EBOB ile EKOK'unun çarpımına eşittir: A · B = EBOB(A, B) · EKOK(A, B).",
                "Aralarında asal iki sayının 1'den başka ortak böleni yoktur; EBOB'ları 1, EKOK'ları çarpımlarına eşittir.",
            ],
            ornek_soru="Boyutları 24 cm ve 36 cm olan dikdörtgen kartonlardan en az kaç tanesi yan yana getirilerek bir kare elde edilir?",
            ornek_cozum="Küçük parçalardan büyük kare yapıldığı için EKOK(24, 36) = 72 cm karenin kenarıdır. Gereken karton: (72/24) × (72/36) = 3 × 2 = 6 adet.",
            ipucu="Büyükten küçüğe gidiyorsan EBOB, küçükten büyüğe gidiyorsan EKOK kullan!",
            sorular=[
                _soru(
                    "48 litre zeytinyağı ile 60 litre ayçiçek yağı birbirine karıştırılmadan eşit hacimli en büyük şişelere doldurulacaktır. En az kaç şişe gerekir?",
                    {
                        "A": "6",
                        "B": "9",
                        "C": "12",
                        "D": "15",
                    },
                    "B",
                    "EBOB(48, 60) = 12 litrelik şişeler kullanılır. 48/12 + 60/12 = 4 + 5 = 9 şişe gerekir.",
                ),
                _soru(
                    "İki zil sırasıyla 15 dakika ve 20 dakikada bir çalmaktadır. İlk kez saat 09.00'da birlikte çaldıklarına göre ikinci kez saat kaçta birlikte çalarlar?",
                    {
                        "A": "09.35",
                        "B": "10.00",
                        "C": "10.20",
                        "D": "11.00",
                    },
                    "B",
                    "EKOK(15, 20) = 60 dakika = 1 saat. 09.00 + 1 saat = 10.00.",
                ),
                _soru(
                    "Aralarında asal iki sayının EKOK'u 72'dir. Sayılardan biri 8 olduğuna göre diğeri kaçtır?",
                    {
                        "A": "6",
                        "B": "9",
                        "C": "12",
                        "D": "18",
                    },
                    "B",
                    "Aralarında asal sayıların EKOK'u çarpımlarıdır: 8 × x = 72 ⇒ x = 9.",
                ),
                _soru(
                    "240 sayısının asal çarpanlarına ayrılmış biçimi aşağıdakilerden hangisidir?",
                    {
                        "A": "2³ · 3 · 5",
                        "B": "2⁴ · 3 · 5",
                        "C": "2⁴ · 3² · 5",
                        "D": "2² · 3² · 5",
                    },
                    "B",
                    "240 = 16 · 15 = 2⁴ · 3 · 5.",
                ),
            ],
        ),
    ),
    (
        ["uslu ifadeler", "bilimsel gosterim", "uslu sayilar"],
        _paket(
            baslik="Üslü İfadeler ve Bilimsel Gösterim",
            ozet_maddeleri=[
                "Tabanlar aynıysa çarparken üsler toplanır (aˣ · aʸ = aˣ⁺ʸ), bölerken üsler çıkarılır (aˣ / aʸ = aˣ⁻ʸ).",
                "Üssün üssü alınırken üsler çarpılır: (aˣ)ʸ = aˣ·ʸ.",
                "Negatif üs sayıyı ters çevirir: a⁻ⁿ = 1 / aⁿ (işareti değiştirmez!).",
                "Bilimsel Gösterim: a · 10ⁿ biçiminde yazılır ve 1 ≤ |a| < 10 olmalıdır.",
            ],
            ornek_soru="8⁴ · 4⁻² işleminin 2 tabanındaki eşiti nedir?",
            ornek_cozum="8⁴ = (2³)⁴ = 2¹², 4⁻² = (2²)⁻² = 2⁻⁴. Çarpım = 2¹²⁺⁽⁻⁴⁾ = 2⁸ olur.",
            ipucu="Üslü sorularda farklı tabanları (4, 8, 16, 9, 27, 25, 125) hemen en küçük asal tabana (2, 3, 5) çevir!",
            sorular=[
                _soru(
                    "16³ / 8² işleminin sonucu aşağıdakilerden hangisidir?",
                    {
                        "A": "2⁴",
                        "B": "2⁶",
                        "C": "2⁸",
                        "D": "2¹⁰",
                    },
                    "B",
                    "16³ = (2⁴)³ = 2¹², 8² = (2³)² = 2⁶. 2¹² / 2⁶ = 2⁶.",
                ),
                _soru(
                    "0,00045 sayısının bilimsel gösterimi aşağıdakilerden hangisidir?",
                    {
                        "A": "45 · 10⁻⁵",
                        "B": "4,5 · 10⁻⁴",
                        "C": "4,5 · 10⁻⁵",
                        "D": "0,45 · 10⁻³",
                    },
                    "B",
                    "Virgülü 4 basamak sağa kaydırarak 1 ≤ a < 10 aralığına getiririz: 4,5 · 10⁻⁴.",
                ),
                _soru(
                    "(-2)⁴ + (-3)² - 5⁰ işleminin sonucu kaçtır?",
                    {
                        "A": "24",
                        "B": "25",
                        "C": "26",
                        "D": "-8",
                    },
                    "A",
                    "(-2)⁴ = 16, (-3)² = 9, 5⁰ = 1. İşlem: 16 + 9 - 1 = 24.",
                ),
                _soru(
                    "25⁴ · 4⁴ çarpımı kaç basamaklı bir sayıdır?",
                    {
                        "A": "8",
                        "B": "9",
                        "C": "10",
                        "D": "12",
                    },
                    "B",
                    "25⁴ · 4⁴ = (25 · 4)⁴ = 100⁴ = (10²)⁴ = 10⁸. 1'in yanında 8 sıfır olduğu için 9 basamaklıdır.",
                ),
            ],
        ),
    ),
    (
        ["karekok", "koklu"],
        _paket(
            baslik="Kareköklü İfadeler",
            ozet_maddeleri=[
                "Tam kare sayılar (1, 4, 9, 16, 25, 36, 49, 64, 81, 100, 121, 144...) kök dışına tam sayı olarak çıkar.",
                "a√b biçiminde yazma: İçerideki sayıyı en büyük tam kare çarpanı ile ayır (ör. √72 = √(36·2) = 6√2).",
                "Toplama/Çıkarma yalnızca kök içleri eşitse katsayılar arasında yapılır.",
                "Çarpma/Bölme: Katsayı kendi arasında, kök içi kendi arasında çarpılır veya bölünür.",
            ],
            ornek_soru="√75 + √48 - √12 işleminin sonucu nedir?",
            ornek_cozum="√75 = 5√3, √48 = 4√3, √12 = 2√3. Toplam: (5 + 4 - 2)√3 = 7√3.",
            ipucu="Yaklaşık değer sorularında sayıyı iki ardışık tam kare sayı arasına sıkıştır (ör. √20, √16=4 ile √25=5 arasında ve 4'e daha yakındır).",
            sorular=[
                _soru(
                    "√50 + √18 işleminin sonucu aşağıdakilerden hangisidir?",
                    {
                        "A": "√68",
                        "B": "8√2",
                        "C": "6√2",
                        "D": "15√2",
                    },
                    "B",
                    "√50 = 5√2, √18 = 3√2. Toplamları 8√2 olur.",
                ),
                _soru(
                    "√95 sayısı hangi iki ardışık tam sayı arasındadır ve hangisine daha yakındır?",
                    {
                        "A": "9 ile 10 arasında, 10'a yakın",
                        "B": "9 ile 10 arasında, 9'a yakın",
                        "C": "8 ile 9 arasında, 9'a yakın",
                        "D": "10 ile 11 arasında, 10'a yakın",
                    },
                    "A",
                    "√81 = 9 < √95 < √100 = 10. 95 sayısı 100'e (5 fark) 81'den (14 fark) daha yakındır.",
                ),
                _soru(
                    "Alanı 72 cm² olan bir karenin çevresi kaç cm'dir?",
                    {
                        "A": "6√2",
                        "B": "12√2",
                        "C": "24√2",
                        "D": "36",
                    },
                    "C",
                    "Bir kenar √72 = 6√2 cm'dir. Çevre = 4 × 6√2 = 24√2 cm.",
                ),
            ],
        ),
    ),
    (
        ["olasilik"],
        _paket(
            baslik="Basit Olayların Olma Olasılığı",
            ozet_maddeleri=[
                "Bir olayın olma olasılığı = (İstenen olası durum sayısı) / (Tüm olası durumların sayısı).",
                "İmkânsız olayın olasılığı 0, kesin olayın olasılığı 1'dir. Her olayın olasılığı 0 ≤ P(A) ≤ 1 aralığındadır.",
                "Bir olayın olma olasılığı ile olmama olasılığının toplamı daima 1'dir: P(A) + P(A') = 1.",
            ],
            ornek_soru="1'den 20'ye kadar numaralandırılmış kartlardan rastgele seçilen bir kartın asal sayı olma olasılığı nedir?",
            ornek_cozum="Tüm durumlar 20 tanedir. Asallar: 2, 3, 5, 7, 11, 13, 17, 19 (8 adet). Olasılık = 8/20 = 2/5.",
            ipucu="1'in asal sayı OLMADIĞINI ve 2'nin tek çift asal olduğunu mutlaka hatırla!",
            sorular=[
                _soru(
                    "Bir torbada 4 kırmızı, 5 mavi ve 6 sarı top vardır. Rastgele çekilen bir topun mavi olma olasılığı kaçtır?",
                    {
                        "A": "1/5",
                        "B": "1/3",
                        "C": "2/5",
                        "D": "4/15",
                    },
                    "B",
                    "Toplam top = 4 + 5 + 6 = 15. Mavi = 5/15 = 1/3.",
                ),
                _soru(
                    "Hilesiz bir zar atıldığında üst yüzüne 4'ten büyük bir sayı gelme olasılığı kaçtır?",
                    {
                        "A": "1/6",
                        "B": "1/3",
                        "C": "1/2",
                        "D": "2/3",
                    },
                    "B",
                    "4'ten büyük sayılar {5, 6} yani 2 adettir. 2/6 = 1/3.",
                ),
                _soru(
                    "Bir sınıfta 12 kız ve 18 erkek öğrenci vardır. Rastgele seçilen bir öğrencinin erkek olmama olasılığı kaçtır?",
                    {
                        "A": "2/5",
                        "B": "3/5",
                        "C": "1/3",
                        "D": "2/3",
                    },
                    "A",
                    "Erkek olmama = kız olma = 12 / (12 + 18) = 12/30 = 2/5.",
                ),
            ],
        ),
    ),
    (
        ["cebirsel", "ozdeslik"],
        _paket(
            baslik="Cebirsel İfadeler ve Özdeşlikler",
            ozet_maddeleri=[
                "Tam Kare Özdeşlikler: (a + b)² = a² + 2ab + b²  ve  (a - b)² = a² - 2ab + b².",
                "İki Kare Farkı Özdeşliği: a² - b² = (a - b)(a + b).",
                "Ortak çarpan parantezine alma ve terim sayısı/katsayılar toplamı/sabit terim bulma kurallarını dikkatli uygula.",
            ],
            ornek_soru="x - y = 6 ve x · y = 5 ise x² + y² değeri kaçtır?",
            ornek_cozum="(x - y)² = x² - 2xy + y² ⇒ 36 = x² + y² - 10 ⇒ x² + y² = 46.",
            ipucu="(a+b)² ifadesini açarken ortadaki 2ab terimini sakın unutma!",
            sorular=[
                _soru(
                    "(2x - 3)² özdeşliğinin açılımı aşağıdakilerden hangisidir?",
                    {
                        "A": "4x² - 9",
                        "B": "4x² - 6x + 9",
                        "C": "4x² - 12x + 9",
                        "D": "2x² - 12x + 9",
                    },
                    "C",
                    "(2x)² - 2·(2x)·3 + 3² = 4x² - 12x + 9.",
                ),
                _soru(
                    "9x² - 16y² cebirsel ifadesinin çarpanlarına ayrılmış hâli hangisidir?",
                    {
                        "A": "(3x - 4y)²",
                        "B": "(3x - 4y)(3x + 4y)",
                        "C": "(9x - 16y)(x + y)",
                        "D": "3x(3x - 16y)",
                    },
                    "B",
                    "İki kare farkı: (3x)² - (4y)² = (3x - 4y)(3x + 4y).",
                ),
                _soru(
                    "102² - 98² işleminin sonucu kaçtır?",
                    {
                        "A": "400",
                        "B": "800",
                        "C": "200",
                        "D": "16",
                    },
                    "B",
                    "(102 - 98)(102 + 98) = 4 · 200 = 800.",
                ),
            ],
        ),
    ),
    (
        ["dogrusal denklem", "egim", "esitsizlik", "veri analizi", "ucgen", "donusum", "geometrik cisim", "problem"],
        _paket(
            baslik="Doğrusal Denklemler, Eğim ve Problem Çözme",
            ozet_maddeleri=[
                "Eğim (m) = Dikey Uzunluk / Yatay Uzunluk. Doğrunun denklemi y = mx + n biçimindeyse x'in katsayısı m eğimi verir.",
                "Sağa yatık doğruların eğimi pozitif (+), sola yatık doğruların eğimi negatif (-) olur.",
                "Eşitsizliklerde her iki taraf negatif bir sayıyla çarpılır veya bölünürse eşitsizlik yön değiştirir.",
                "Veri Analizinde daire grafiğinin tamamı 360°'dir; oran-orantı kurarak veriyi açıya veya sayıya çevir.",
            ],
            ornek_soru="2x + 3y - 6 = 0 doğrusunun eğimi kaçtır?",
            ornek_cozum="y'yi yalnız bırakalım: 3y = -2x + 6 ⇒ y = (-2/3)x + 2. Eğim x'in katsayısı olan -2/3'tür.",
            ipucu="ax + by + c = 0 şeklindeki doğrularda eğim bulmadan önce mutlaka y'yi tek başına bırak.",
            sorular=[
                _soru(
                    "y = 4x - 7 doğrusunun eğimi kaçtır?",
                    {"A": "-7", "B": "4", "C": "4/7", "D": "-4"},
                    "B",
                    "y = mx + n biçiminde x'in katsayısı olan 4 eğimdir.",
                ),
                _soru(
                    "-3x + 5 ≤ 17 eşitsizliğinin çözüm kümesi aşağıdakilerden hangisidir?",
                    {"A": "x ≤ -4", "B": "x ≥ -4", "C": "x ≥ 4", "D": "x ≤ 4"},
                    "B",
                    "-3x ≤ 12; her iki taraf -3'e bölünürse yön değişir: x ≥ -4.",
                ),
                _soru(
                    "Bir daire grafiğinde 72°'lik merkez açı 18 öğrenciyi gösteriyorsa sınıf mevcudu kaçtır?",
                    {"A": "72", "B": "80", "C": "90", "D": "108"},
                    "C",
                    "360° / 72° = 5 kat; 18 × 5 = 90 öğrenci.",
                ),
            ],
        ),
    ),
    # ===================== LGS TÜRKÇE =====================
    (
        ["fiilimsi", "mastar", "ortac", "ulac", "isim-fiil", "sifat-fiil", "zarf-fiil"],
        _paket(
            baslik="Fiilimsiler (Eylemsiler): İsim-Fiil, Sıfat-Fiil, Zarf-Fiil",
            ozet_maddeleri=[
                "Fiilimsiler fiil kök veya gövdelerinden türer, kip ve kişi eki almaz, cümlede isim, sıfat veya zarf görevinde kullanılır.",
                "İsim-Fiil (Mastar): -ma / -ış / -mak ('mayışmak'). Kalıcı isim olursa fiilimsi sayılmaz (ör. dondurma, dolma).",
                "Sıfat-Fiil (Ortaç): -an, -ası, -mez, -ar, -dik, -ecek, -miş ('Anası mezar dikecekmiş'). Adlaşmış sıfat-fiil olabilir.",
                "Zarf-Fiil (Ulaç / Bağ-Fiil): -ken, -alı, -asiye, -ince, -ip, -arak, -dıkça, -meden, -meksizin, -r...-maz, -e...-e.",
            ],
            ornek_soru="'Koşarak yanımıza gelen çocuk gülümsemeye başladı.' cümlesinde kaç fiilimsi vardır ve türleri nelerdir?",
            ornek_cozum="koş-arak (zarf-fiil), gel-en (sıfat-fiil), gülümse-me-ye (isim-fiil) olmak üzere toplam 3 fiilimsi vardır.",
            ipucu="'-mez, -ar, -dik, -ecek, -miş' ekleri cümlenin sonunda yüklemde zaman bildiriyorsa çekimli fiildir, ismi niteliyorsa sıfat-fiildir!",
            sorular=[
                _soru(
                    "Aşağıdaki cümlelerin hangisinde isim-fiil (mastar) kullanılmıştır?",
                    {
                        "A": "Akşamki yemekte dolma ve sarma vardı.",
                        "B": "Kitap okumak insanın ufkunu genişletir.",
                        "C": "Kırılan camları hemen topladık.",
                        "D": "Eve girince ellerini yıkadı.",
                    },
                    "B",
                    "'okumak' sözcüğü -mak ekini almış isim-fiildir. Dolma ve sarma kalıcı isimdir.",
                ),
                _soru(
                    "'Güler yüzlü çalışanlarımızla her zaman yanınızdayız.' cümlesindeki 'güler' sözcüğü hangi fiilimsi türüne örnektir?",
                    {
                        "A": "İsim-fiil",
                        "B": "Sıfat-fiil",
                        "C": "Zarf-fiil",
                        "D": "Çekimli fiil",
                    },
                    "B",
                    "'güler yüz' tamlamasında -er sıfat-fiil eki ismi nitelediği için sıfat-fiildir.",
                ),
                _soru(
                    "Aşağıdaki cümlelerin hangisinde zarf-fiil cümleye 'zaman' anlamı katmıştır?",
                    {
                        "A": "Soruları dikkatlice okuyarak çözdü.",
                        "B": "Yağmur dinince dışarı çıktık.",
                        "C": "Durmaksızın çalışmaya devam etti.",
                        "D": "Gülerek yanımızdan ayrıldı.",
                    },
                    "B",
                    "'dinince' zarf-fiili 'Ne zaman?' sorusuna yanıt vererek zaman anlamı katmıştır.",
                ),
            ],
        ),
    ),
    (
        ["paragraf", "ana dusunce", "yardimci dusunce", "anlatim", "soz sanatlari", "sozcukte anlam", "cumlede anlam"],
        _paket(
            baslik="Paragraf ve Anlam Bilgisi (Ana Düşünce & Yardımcı Düşünce)",
            ozet_maddeleri=[
                "Ana Düşünce: Yazarın okuyucuya iletmek istediği temel mesajdır. Genellikle giriş veya sonuç cümlesinde yoğunlaşır.",
                "Yardımcı Düşünce ('Değinilmemiştir / Çıkarılamaz'): Önce şıklardaki anahtar kelimeleri çiz, ardından metinle eşleştirerek ele.",
                "Paragraf Yapısı: Giriş cümlesi kendinden önceki bir ifadeye bağlanmaz ('Bu yüzden, ancak, çünkü' ile başlamaz).",
                "Anlatım Biçimleri: Açıklama (bilgi verme), Tartışma (kanıtlayıp çürütme), Öyküleme (olay-hareket), Betimleme (gözlem-tasvir).",
            ],
            ornek_soru="Paragraf sorularında 'değinilmemiştir' köküyle biten sorularda en hızlı ve hatasız çözüm yolu nedir?",
            ornek_cozum="Metni okumadan önce 4 şıktaki temel anahtar kavramları belirlemek, sonra metni okurken geçen şıkları doğrudan elemektir.",
            ipucu="Paragrafta kendi yorumunu değil, YALNIZCA metinde yazanı esas al!",
            sorular=[
                _soru(
                    "Aşağıdaki cümlelerden hangisi bir paragrafın giriş cümlesi olmaya uygundur?",
                    {
                        "A": "Bu nedenle düzenli uyku başarının temelidir.",
                        "B": "Oysa yazar bu eserinde farklı bir teknik kullanmıştır.",
                        "C": "İletişim, insanların birbirini anlamasını sağlayan en temel araçtır.",
                        "D": "Kısacası teknolojiyi doğru kullanmak gerekir.",
                    },
                    "C",
                    "Bağlayıcı ifade ('Bu nedenle, oysa, kısacası') içermeyen genel yargılı cümle giriş cümlesi olabilir.",
                ),
                _soru(
                    "'Sabahın ilk ışıklarıyla gümüş rengi gölün kıyısındaki ahşap iskelede sessizce oturuyordu.' cümlesinde ağırlıklı anlatım biçimi hangisidir?",
                    {
                        "A": "Tartışma",
                        "B": "Açıklama",
                        "C": "Betimleme",
                        "D": "Tanımlama",
                    },
                    "C",
                    "Gözlem yoluyla varlıkların niteliklerini (gümüş rengi göl, ahşap iskele) zihinde resmettiği için betimlemedir.",
                ),
                _soru(
                    "'Ağaç yaşken eğilir.' atasözüyle verilmek istenen temel mesaj nedir?",
                    {
                        "A": "Yaşlı ağaçlar kolayca şekil alır.",
                        "B": "Eğitim ve alışkanlıklar küçük yaşta daha kolay kazandırılır.",
                        "C": "Doğa olaylarına karşı hazırlıklı olunmalıdır.",
                        "D": "Her insan büyüyünce fikrini değiştirir.",
                    },
                    "B",
                    "İnsanların küçük yaşta eğitilmesinin daha kalıcı ve kolay olduğunu anlatır.",
                ),
            ],
        ),
    ),
    (
        ["cumle ogeleri", "cumlenin turleri", "anlatim bozuklugu", "yazim", "noktalama", "sozcuk turleri"],
        _paket(
            baslik="Dil Bilgisi: Cümle Ögeleri, Yazım ve Noktalama",
            ozet_maddeleri=[
                "Cümle Ögeleri bulunurken 'YÖN' sırasını izle: Önce Yüklem, sonra Özne, ardından Nesne ve Tümleçler.",
                "Tamlamalar ve deyimler öge bulurken kesinlikle bölünmez!",
                "Yazım Kuralları: Bağlaç olan 'de/da' ayrı yazılır (cümleden çıkarınca anlam bozulmaz); ek olan '-de/-da' bitişiktir.",
                "Bağlaç 'ki' ayrı, sıfat/zamir yapan '-ki' bitişik yazılır ('sombaHÇeMİ' kalıplaşmış istisnalar: sanki, oysaki, mademki, belki, halbuki, çünkü, meğerki, illaki).",
                "Noktalama: Sıralı cümleleri ayırmada virgül (,), içinde zaten virgül olan sıralı cümlelerde noktalı virgül (;) kullanılır.",
            ],
            ornek_soru="'Sınavda başarılı olmak için planlı çalışmalısın.' cümlesinin öge dizilişi nasıldır?",
            ornek_cozum="Yüklem: çalışmalısın; Özne: (sen); Zarf Tümleci (niçin?): Sınavda başarılı olmak için; Zarf Tümleci (nasıl?): planlı.",
            ipucu="De/da ve ki yazımında kelimeye '-ler' eki getirerek test edebilirsin; anlamlıysa bitişik, anlamsızsa ayrı yazılır (ki için).",
            sorular=[
                _soru(
                    "Aşağıdaki cümlelerin hangisinde 'de/da'nın yazımıyla ilgili bir yanlışlık vardır?",
                    {
                        "A": "Sen de bizimle kütüphaneye gelmelisin.",
                        "B": "Kitabımı okulda unutmuşum.",
                        "C": "Bu konuda senin fikrinde çok önemli.",
                        "D": "Yaz tatilinde İzmir'e gideceğiz.",
                    },
                    "C",
                    "'fikrin de' ifadesindeki 'de' bağlaçtır ve ayrı yazılmalıdır.",
                ),
                _soru(
                    "'Bahçedeki yaşlı çınar ağacı rüzgârda sallanıyordu.' cümlesinin öznesi aşağıdakilerden hangisidir?",
                    {
                        "A": "çınar ağacı",
                        "B": "yaşlı çınar ağacı",
                        "C": "Bahçedeki yaşlı çınar ağacı",
                        "D": "rüzgârda",
                    },
                    "C",
                    "Sıfat tamlaması bölünemez; 'Sallanan ne?' sorusunun yanıtı 'Bahçedeki yaşlı çınar ağacı'dır.",
                ),
                _soru(
                    "Aşağıdaki cümlelerin hangisinde noktalama yanlışı yapılmıştır?",
                    {
                        "A": "Pazardan elma, armut, muz aldım.",
                        "B": "Öğretmenimiz: 'Yarın deneme sınavı var.' dedi.",
                        "C": "Eve gelince ödevlerini yaptı, ardından uyudu.",
                        "D": "Başarılı olmak için çok çalışmalısın!",
                    },
                    "D",
                    "Ünlem gerektiren bir seslenme veya güçlü duygu yoksa cümle sonuna nokta konmalıdır.",
                ),
            ],
        ),
    ),
    # ===================== LGS T.C. İNKILAP TARİHİ =====================
    (
        ["inkilap", "ataturk", "milli mucadele", "kongre", "cephe", "kurtulus", "cumhuriyet", "islahat"],
        _paket(
            baslik="T.C. İnkılap Tarihi ve Atatürkçülük",
            ozet_maddeleri=[
                "Amasya Genelgesi: Millî Mücadele'nin amacı, gerekçesi ve yöntemi belirlenmiştir ('Milletin bağımsızlığını yine milletin azim ve kararı kurtaracaktır').",
                "Erzurum Kongresi: İlk kez millî sınırlardan bahsedilmiş, manda ve himaye ilk kez reddedilmiştir.",
                "Sivas Kongresi: Tüm cemiyetler 'Anadolu ve Rumeli Müdafaa-i Hukuk Cemiyeti' çatısında birleştirilmiş, tam bağımsızlık kararları ulusallaşmıştır.",
                "Kurtuluş Savaşı Cepheleri: Doğu (Kazım Karabekir - Gümrü Ant.), Güney (Kuvây-ı Millîye - Ankara Ant.), Batı (Düzenli Ordu - Sakarya ve Büyük Taarruz).",
                "Atatürk İlkeleri: Cumhuriyetçilik, Milliyetçilik, Halkçılık, Devletçilik, Laiklik, İnkılapçılık.",
            ],
            ornek_soru="Tüm yararlı cemiyetlerin tek çatı altında birleştirildiği kongre hangisidir?",
            ornek_cozum="Sivas Kongresi'nde bölgesel cemiyetler 'Anadolu ve Rumeli Müdafaa-i Hukuk Cemiyeti' adı altında birleştirilmiştir.",
            ipucu="Halkçılık ilkesi 'eşitlik ve sosyal devlet', Laiklik 'din-devlet işlerinin ayrılması ve akıl/bilim', Cumhuriyetçilik 'millî egemenlik/seçim' anahtar kelimeleriyle sorulur.",
            sorular=[
                _soru(
                    "'Vatan bir bütündür, bölünemez.' kararı ilk kez nerede alınmıştır?",
                    {
                        "A": "Havza Genelgesi",
                        "B": "Erzurum Kongresi",
                        "C": "Sivas Kongresi",
                        "D": "TBMM'nin Açılışı",
                    },
                    "B",
                    "Erzurum Kongresi toplanış bakımından bölgesel, aldığı kararlar bakımından ulusal bir kongredir ve ilk kez millî sınırlardan bahsedilmiştir.",
                ),
                _soru(
                    "TBMM'nin uluslararası alanda kazandığı ilk askerî ve siyasi başarı hangi antlaşmadır?",
                    {
                        "A": "Lozan Antlaşması",
                        "B": "Gümrü Antlaşması",
                        "C": "Moskova Antlaşması",
                        "D": "Mudanya Ateşkesi",
                    },
                    "B",
                    "Doğu Cephesi'ndeki zafer sonrası imzalanan Gümrü Antlaşması TBMM'nin ilk siyasi başarısıdır.",
                ),
                _soru(
                    "Soyadı Kanunu'nun çıkarılması ve ayrıcalık bildiren unvanların kaldırılması doğrudan hangi Atatürk ilkesiyle ilgilidir?",
                    {
                        "A": "Devletçilik",
                        "B": "Halkçılık",
                        "C": "Laiklik",
                        "D": "Milliyetçilik",
                    },
                    "B",
                    "Toplumsal eşitliği sağladığı için doğrudan Halkçılık ilkesiyle ilgilidir.",
                ),
            ],
        ),
    ),
    # ===================== LGS DİN KÜLTÜRÜ =====================
    (
        ["din kulturu", "kader", "kaza", "zekat", "sadaka", "ibadet", "ahlak", "peygamber", "kuran", "islamiyet"],
        _paket(
            baslik="Din Kültürü ve Ahlak Bilgisi",
            ozet_maddeleri=[
                "Kader: Allah'ın her şeyi bir ölçü ve düzen içinde planlamasıdır. Kaza: Planlanan olayların zamanı geldiğinde gerçekleşmesidir.",
                "Evrensel Yasalar: Fiziksel (madde/enerji), Biyolojik (canlılar), Toplumsal (insan ilişkileri/adalet) yasalar.",
                "Zekât: Nisap miktarı mala sahip zengin Müslümanların yılda bir kez mallarının belirli oranını (altın/para 1/40) ihtiyaç sahiplerine vermesidir.",
                "Sadaka-i Cariye: İnsan öldükten sonra da sevabı devam eden kalıcı hayırlardır (okul, çeşme, faydalı ilim).",
            ],
            ornek_soru="Aşağıdakilerden hangisi sadaka-i cariye kapsamındadır?",
            ornek_cozum="Mahalleye yaptırılan okul veya su çeşmesi insanlara uzun yıllar fayda sağladığı için sadaka-i cariyedir.",
            ipucu="Zekât farz ve belli orana/nisap şartına bağlıyken, sadaka her zaman ve her miktarda yapılabilen gönüllü bir yardımdır.",
            sorular=[
                _soru(
                    "Nisap miktarı mala sahip olan bir kişinin zekât verirken altından ve nakit parasından ayırması gereken oran kaçta kaçtır?",
                    {"A": "1/10", "B": "1/20", "C": "1/40", "D": "1/5"},
                    "C",
                    "Altın, gümüş, nakit para ve ticaret mallarının zekât oranı 1/40 (%2,5) olarak belirlenmiştir.",
                ),
                _soru(
                    "Suyun 100°C'de kaynaması ve yer çekimi kanunu aşağıdaki evrensel yasalardan hangisine örnektir?",
                    {
                        "A": "Toplumsal yasalar",
                        "B": "Biyolojik yasalar",
                        "C": "Fiziksel yasalar",
                        "D": "Tarihî yasalar",
                    },
                    "C",
                    "Madde ve enerjinin yapısını, hareketini inceleyen yasalar fiziksel yasalardır.",
                ),
                _soru(
                    "Aşağıdakilerden hangisi 'tevekkül' kavramını doğru açıklar?",
                    {
                        "A": "Hiç çalışmadan her şeyi Allah'tan beklemek",
                        "B": "Elinden gelen tüm tedbirleri aldıktan sonra sonucu Allah'a bırakmak",
                        "C": "Sadece dua etmek ve çaba göstermemek",
                        "D": "Başarısızlığı kadere yüklemek",
                    },
                    "B",
                    "Tevekkül, gerekli çalışmayı ve tedbiri eksiksiz yaptıktan sonra Allah'a güvenip dayanmaktır.",
                ),
            ],
        ),
    ),
    # ===================== LGS YABANCI DİL (İNGİLİZCE) =====================
    (
        ["yabanci dil", "vocabulary", "grammar", "reading", "dialogue", "sentence", "translation"],
        _paket(
            baslik="İngilizce (Vocabulary, Dialogue & Reading)",
            ozet_maddeleri=[
                "Friendship (Unit 1): 'What about / Why don't we / Let's' kalıpları öneri; 'I'd love to, sure' kabul; 'I'm sorry, I can't' reddetme bildirir.",
                "Teen Life & Cooking: Sıklık zarfları (always, usually, often, sometimes, never) ve yemek tarifi sıralama bağlaçları (First, Next, Then, Finally).",
                "Dialogue sorularında boşluktan önceki ve sonraki cümledeki soru kelimesine (Why, When, What time, How often) dikkat et.",
            ],
            ornek_soru="A: Would you like to join my birthday party on Sunday?  B: _____, I have to study for my science exam.",
            ornek_cozum="Sonraki cümlede mazeret ('fen sınavına çalışmalıyım') verildiği için reddetme ifadesi ('I'd love to, but I can't' / 'I'm sorry') gelmelidir.",
            ipucu="Diyalog tamamlamada boşluğun bir sonraki cümlesindeki 'because / but' veya mazeret cümlesi doğru şıkkı ele verir.",
            sorular=[
                _soru(
                    "Tom: 'Would you like to go to the cinema tonight?' — Amy: '_____, I have a lot of homework to do.'",
                    {
                        "A": "Sure, that sounds awesome",
                        "B": "I'd love to, but I can't",
                        "C": "Yes, I will be there",
                        "D": "Of course, why not",
                    },
                    "B",
                    "Amy ödev mazereti belirttiği için nazikçe reddeden 'I'd love to, but I can't' seçeneği doğrudur.",
                ),
                _soru(
                    "In a recipe, which linker is used for the LAST step?",
                    {
                        "A": "First",
                        "B": "Second",
                        "C": "Finally",
                        "D": "Next",
                    },
                    "C",
                    "'Finally' son adımı belirtmek için kullanılır.",
                ),
                _soru(
                    "Jack always tells the truth and keeps my secrets. He is a very _____ friend.",
                    {
                        "A": "selfish",
                        "B": "stubborn",
                        "C": "reliable / honest",
                        "D": "jealous",
                    },
                    "C",
                    "Doğru söyleyen ve sır tutan arkadaş güvenilir (reliable) ve dürüsttür (honest).",
                ),
            ],
        ),
    ),
    # ===================== TYT & AYT (YKS / ARA SINIF) =====================
    (
        ["temel kavramlar ve sayilar", "mutlak deger", "rasyonel", "basit esitsizlik", "bolme bolunebilme"],
        _paket(
            baslik="TYT Matematik: Temel Kavramlar, Mutlak Değer ve Eşitsizlikler",
            ozet_maddeleri=[
                "Tek–Çift Sayılar: T ± T = Ç, T ± Ç = T, T · T = T, herhangi bir tam sayının Çift ile çarpımı Çift'tir.",
                "Mutlak Değer |x|: Sıfıra olan uzaklıktır; daima |x| ≥ 0'dır. |x| < a ise -a < x < a; |x| > a ise x > a veya x < -a'dır.",
                "Sayı değerleri seçerken pozitif/negatif, tam sayı/gerçek sayı (reel) ayrımına mutlaka dikkat et!",
            ],
            ornek_soru="|2x - 4| ≤ 6 eşitsizliğini sağlayan kaç farklı x tam sayısı vardır?",
            ornek_cozum="-6 ≤ 2x - 4 ≤ 6 ⇒ -2 ≤ 2x ≤ 10 ⇒ -1 ≤ x ≤ 5. Tam sayılar: {-1, 0, 1, 2, 3, 4, 5} yani 7 adettir.",
            ipucu="Sorunun başında 'gerçek sayı' mı yoksa 'tam sayı' mı dediğinin altını mutlaka çiz; eşitsizlik sorularında değer vererek değil aralık genişleterek çöz!",
            sorular=[
                _soru(
                    "a ve b birer tam sayı olmak üzere 3a + 4b = 29 olduğuna göre a ile ilgili aşağıdakilerden hangisi kesinlikle doğrudur?",
                    {"A": "Çifttir", "B": "Tektir", "C": "Pozitiftir", "D": "Negatiftir", "E": "3'ün katıdır"},
                    "B",
                    "4b daima çifttir. Toplam (29) tek olduğu için 3a tek olmalıdır; dolayısıyla a kesinlikle tektir.",
                ),
                _soru(
                    "|x - 3| = 5 denkleminin kökleri toplamı kaçtır?",
                    {"A": "0", "B": "3", "C": "5", "D": "6", "E": "10"},
                    "D",
                    "x - 3 = 5 ⇒ x = 8 ve x - 3 = -5 ⇒ x = -2. Toplam: 8 + (-2) = 6.",
                ),
                _soru(
                    "x ve y gerçek sayılar olmak üzere -2 < x < 5 ve 1 < y < 4 ise x - y ifadesinin alabileceği en büyük tam sayı değeri kaçtır?",
                    {"A": "2", "B": "3", "C": "4", "D": "5", "E": "6"},
                    "B",
                    "-4 < -y < -1 ile -2 < x < 5 toplanırsa -6 < x - y < 4 elde edilir; en büyük tam sayı 3'tür.",
                ),
            ],
        ),
    ),
    (
        ["problemler", "oran-oranti", "oran oranti", "sayi / yas", "yuzde-kar-zarar", "hareket / grafik"],
        _paket(
            baslik="TYT Matematik: Oran-Orantı ve Problemler",
            ozet_maddeleri=[
                "Doğru Orantı: y/x = k (bölüm sabit); Ters Orantı: x · y = k (çarpım sabit).",
                "Yüzde / Kâr-Zarar: Maliyeti 100x almak kesirlerle uğraşmayı önler. %20 kâr ⇒ 120x; %25 indirim ⇒ 90x.",
                "Hareket Problemleri: Yol = Hız × Zaman (X = V · t). Aynı yönlü hareketlerde hızlar çıkarılır (V1 - V2), zıt yönlüde toplanır (V1 + V2).",
                "Yaş Problemleri: İki kişinin yaşları farkı yıllar geçse de SABİTTİR!",
            ],
            ornek_soru="Bir ürün %20 kâr ile satılırken satış fiyatı üzerinden %10 indirim yapılıyor. Son durumdaki kâr oranı yüzde kaçtır?",
            ornek_cozum="Maliyet = 100 TL olsun. %20 kârla satış = 120 TL. 120'nin %10 indirimi = 12 TL ⇒ yeni satış = 108 TL. Kâr = %8.",
            ipucu="Yaş ve yüzde sorularında bilinmeyen olarak 'x' yerine '100x' veya paydaların EKOK'unu kullanmak hız kazandırır.",
            sorular=[
                _soru(
                    "Ali'nin yaşı Can'ın yaşının 3 katıdır. 6 yıl sonra Ali'nin yaşı Can'ın yaşının 2 katı olacağına göre Can bugün kaç yaşındadır?",
                    {"A": "4", "B": "6", "C": "8", "D": "10", "E": "12"},
                    "B",
                    "Can = x, Ali = 3x olsun. 3x + 6 = 2(x + 6) ⇒ 3x + 6 = 2x + 12 ⇒ x = 6.",
                ),
                _soru(
                    "Saatteki hızları 70 km ve 50 km olan iki araç A ve B şehirlerinden aynı anda birbirine doğru hareket edip 4 saat sonra karşılaşıyor. A ile B arası kaç km'dir?",
                    {"A": "240", "B": "360", "C": "420", "D": "480", "E": "520"},
                    "D",
                    "Zıt yönlü hareket: Yol = (70 + 50) × 4 = 120 × 4 = 480 km.",
                ),
                _soru(
                    "Bir sınıftaki öğrencilerin %40'ı erkektir. Sınıfta 18 kız öğrenci olduğuna göre sınıf mevcudu kaçtır?",
                    {"A": "24", "B": "28", "C": "30", "D": "32", "E": "36"},
                    "C",
                    "%60'ı kızdır. 0,60 · M = 18 ⇒ M = 30.",
                ),
            ],
        ),
    ),
    (
        ["kumeler", "fonksiyonlar", "bileske", "ters fonksiyon"],
        _paket(
            baslik="TYT / AYT Matematik: Kümeler ve Fonksiyonlar",
            ozet_maddeleri=[
                "Birleşim Formülü: s(A ∪ B) = s(A) + s(B) - s(A ∩ B).",
                "Fonksiyon olma şartı: Tanım kümesindeki HER eleman değer kümesinde YALNIZCA BİR elemanla eşleşmelidir.",
                "Bileşke Fonksiyon: (f ∘ g)(x) = f(g(x)). Ters Fonksiyon: y = f(x) eşitliğinde x yalnız bırakılır; doğrusalda f(x) = ax+b ⇒ f⁻¹(x) = (x-b)/a.",
                "Grafikte tanım kümesi x ekseninden, görüntü kümesi y ekseninden okunur.",
            ],
            ornek_soru="f(x) = 2x - 3 ve g(x) = x + 4 ise (f ∘ g)(2) değeri kaçtır?",
            ornek_cozum="Önce g(2) = 2 + 4 = 6 bulunur. Ardından f(6) = 2(6) - 3 = 9 elde edilir.",
            ipucu="f⁻¹(a) = b ifadesi f(b) = a demektir! Çoğu soruda f⁻¹'i bulmaya gerek kalmadan f(b) = a yazmak çok daha hızlıdır.",
            sorular=[
                _soru(
                    "f(2x - 1) = 4x + 5 olduğuna göre f(5) kaçtır?",
                    {"A": "13", "B": "15", "C": "17", "D": "19", "E": "21"},
                    "C",
                    "2x - 1 = 5 ⇒ x = 3. Yerine yazılırsa f(5) = 4(3) + 5 = 17.",
                ),
                _soru(
                    "f(x) = (3x - 2) / 5 fonksiyonunun tersi f⁻¹(x) aşağıdakilerden hangisidir?",
                    {"A": "(5x + 2) / 3", "B": "(5x - 2) / 3", "C": "(3x + 2) / 5", "D": "(5x + 3) / 2", "E": "(2x + 5) / 3"},
                    "A",
                    "y = (3x - 2)/5 ⇒ 5y + 2 = 3x ⇒ f⁻¹(x) = (5x + 2) / 3.",
                ),
                _soru(
                    "32 kişilik bir sınıfta futbol oynayanlar 18, basketbol oynayanlar 15, her iki oyunu da oynayanlar 6 kişidir. İki oyunu da oynamayan kaç kişi vardır?",
                    {"A": "3", "B": "4", "C": "5", "D": "6", "E": "7"},
                    "C",
                    "s(F ∪ B) = 18 + 15 - 6 = 27. Dışarıda kalan = 32 - 27 = 5.",
                ),
            ],
        ),
    ),
    (
        ["permutasyon", "kombinasyon", "binom"],
        _paket(
            baslik="TYT / AYT Matematik: Permütasyon, Kombinasyon ve Olasılık",
            ozet_maddeleri=[
                "Permütasyon P(n, r) = n! / (n - r)!: Sıralama ve diziliş önemlidir (ör. yan yana oturma, şifre oluşturma).",
                "Kombinasyon C(n, r) = n! / (r! · (n - r)!): Seçim yapılır, sıralama önemsizdir (ör. komite/ekip seçme).",
                "Tekrarlı Permütasyon: Özdeş nesneler varsa toplam faktöriyel özdeşlerin faktöriyeline bölünür.",
            ],
            ornek_soru="6 kişilik bir gruptan 3 kişilik bir ekip kaç farklı şekilde seçilebilir?",
            ornek_cozum="Sıralama önemsiz olduğu için C(6, 3) = (6 · 5 · 4) / (3 · 2 · 1) = 20 farklı şekilde seçilir.",
            ipucu="Soruda 'seçilecek' geçiyorsa Kombinasyon, 'sıralanacak / yan yana dizilecek' geçiyorsa Permütasyon kullan!",
            sorular=[
                _soru(
                    "5 farklı kitap bir rafa yan yana kaç farklı şekilde dizilebilir?",
                    {"A": "20", "B": "60", "C": "100", "D": "120", "E": "240"},
                    "D",
                    "5! = 5 · 4 · 3 · 2 · 1 = 120.",
                ),
                _soru(
                    "4 kız ve 3 erkek arasından 2 kız ve 1 erkekten oluşan 3 kişilik bir grup kaç farklı biçimde seçilebilir?",
                    {"A": "12", "B": "18", "C": "24", "D": "30", "E": "36"},
                    "B",
                    "C(4, 2) · C(3, 1) = 6 · 3 = 18.",
                ),
                _soru(
                    "'KARAR' kelimesinin harflerinin yerleri değiştirilerek anlamlı veya anlamsız 5 harfli kaç farklı kelime yazılabilir?",
                    {"A": "20", "B": "30", "C": "40", "D": "60", "E": "120"},
                    "B",
                    "5! / (2! · 2!) = 120 / 4 = 30 (iki A ve iki R tekrar ediyor).",
                ),
            ],
        ),
    ),
    (
        ["turev", "limit", "integral", "sureklilik"],
        _paket(
            baslik="AYT Matematik: Limit, Türev ve İntegral",
            ozet_maddeleri=[
                "Limit & Süreklilik: Bir noktada limitin olması için sağdan limit = soldan limit olmalıdır. Süreklilik için ayrıca f(a) değeri limite eşit olmalıdır.",
                "Türev: Fonksiyonun o noktadaki anlık değişim hızı ve teğetinin eğimidir. (xⁿ)' = n · xⁿ⁻¹; f'(x) = 0 noktaları ekstremum adaylarıdır.",
                "Çarpım/Bölüm Türevi: (f·g)' = f'g + fg'; (f/g)' = (f'g - fg') / g².",
                "İntegral: Türevin ters işlemidir; belirsiz integralde +C sabitini unutma. Belirli integral ∫ₐᵇ f(x)dx eğri altındaki işaretli alanı verir.",
            ],
            ornek_soru="f(x) = x³ - 3x² + 2 fonksiyonunun yerel ekstremum noktalarının apsisleri toplamı kaçtır?",
            ornek_cozum="f'(x) = 3x² - 6x = 0 ⇒ 3x(x - 2) = 0 ⇒ x = 0 ve x = 2. Toplamları = 0 + 2 = 2.",
            ipucu="0/0 belirsizliğinde çarpanlara ayırma veya L'Hôpital (pay ve paydanın ayrı ayrı türevi) en pratik çözümdür.",
            sorular=[
                _soru(
                    "f(x) = 2x³ - 5x + 7 fonksiyonu için f'(1) değeri kaçtır?",
                    {"A": "-1", "B": "0", "C": "1", "D": "3", "E": "6"},
                    "C",
                    "f'(x) = 6x² - 5 ⇒ f'(1) = 6(1)² - 5 = 1.",
                ),
                _soru(
                    "lim(x → 2) (x² - 4) / (x - 2) limitinin değeri kaçtır?",
                    {"A": "0", "B": "2", "C": "4", "D": "6", "E": "Tanımsız"},
                    "C",
                    "x² - 4 = (x - 2)(x + 2) sadeleşir ⇒ x + 2 değerinde x = 2 yazılınca 4 bulunur.",
                ),
                _soru(
                    "∫₀² (3x² + 2x) dx belirli integralinin değeri kaçtır?",
                    {"A": "8", "B": "10", "C": "12", "D": "14", "E": "16"},
                    "C",
                    "İlkel fonksiyon = x³ + x². Üst sınır (2): 8 + 4 = 12; alt sınır (0): 0. Sonuç = 12.",
                ),
            ],
        ),
    ),
    (
        ["trigonometri", "logaritma", "diziler", "polinom", "parabol", "ikinci dereceden"],
        _paket(
            baslik="AYT Matematik: Trigonometri, Logaritma, Diziler ve Polinom-Parabol",
            ozet_maddeleri=[
                "Trigonometri: sin²x + cos²x = 1; tanx = sinx/cosx; sin(2x) = 2sinx·cosx; cos(2x) = cos²x - sin²x.",
                "Logaritma: logₐ(x·y) = logₐx + logₐy; logₐ(x/y) = logₐx - logₐy; logₐ(bⁿ) = n·logₐb. Tanım şartı: taban > 0, taban ≠ 1, içi > 0.",
                "İkinci Dereceden Denklemler (ax²+bx+c=0): Kökler toplamı x₁+x₂ = -b/a, çarpımı x₁·x₂ = c/a; Diskriminant Δ = b² - 4ac.",
                "Polinomlarda (x - a) ile bölümünden kalan P(a)'dır.",
            ],
            ornek_soru="log₂(x - 1) = 3 denklemini sağlayan x değeri kaçtır?",
            ornek_cozum="Üstel forma çevirirsek x - 1 = 2³ = 8 ⇒ x = 9 (tanım kümesi x > 1 şartını sağlar).",
            ipucu="Parabolün tepe noktası T(r, k) için r = -b / (2a) simetri eksenidir; en büyük/en küçük değer k = f(r)'dir.",
            sorular=[
                _soru(
                    "log₃(27) + log₂(16) - log₅(1) işleminin sonucu kaçtır?",
                    {"A": "5", "B": "6", "C": "7", "D": "8", "E": "9"},
                    "C",
                    "log₃(3³) = 3, log₂(2⁴) = 4, log₅(1) = 0. Toplam = 3 + 4 - 0 = 7.",
                ),
                _soru(
                    "x² - 7x + 10 = 0 denkleminin kökleri x₁ ve x₂ ise x₁ + x₂ + x₁·x₂ değeri kaçtır?",
                    {"A": "3", "B": "10", "C": "15", "D": "17", "E": "20"},
                    "D",
                    "x₁ + x₂ = 7 ve x₁·x₂ = 10 ⇒ Toplam = 7 + 10 = 17.",
                ),
                _soru(
                    "P(x) = x³ - 2x + 5 polinomunun (x - 2) ile bölümünden kalan kaçtır?",
                    {"A": "5", "B": "7", "C": "9", "D": "11", "E": "13"},
                    "C",
                    "P(2) = 2³ - 2(2) + 5 = 8 - 4 + 5 = 9.",
                ),
            ],
        ),
    ),
    (
        ["ayt geometri", "geometri", "cember ve daire", "analitik geometri", "kati cisimler", "cokgenler"],
        _paket(
            baslik="TYT / AYT Geometri: Üçgenler, Çember ve Analitik Geometri",
            ozet_maddeleri=[
                "Üçgende Açı ve Dik Üçgen: İç açılar toplamı 180°, özel dik üçgenler: 3-4-5, 5-12-13, 8-15-17, 7-24-25.",
                "Benzerlik (Thales): Alanlar oranı = (Benzerlik oranı)².",
                "Analitik Geometri: İki nokta arası uzaklık √((x₂-x₁)² + (y₂-y₁)²); paralel doğruların eğimleri eşit, dik doğruların eğimleri çarpımı -1'dir.",
                "Çemberde merkez açı gördüğü yaya eşit, çevre açı gördüğü yayın yarısına eşittir.",
            ],
            ornek_soru="Dik koordinat düzleminde A(1, 2) ve B(4, 6) noktaları arasındaki uzaklık kaç birimdir?",
            ornek_cozum="d = √((4-1)² + (6-2)²) = √(3² + 4²) = √25 = 5 birim (3-4-5 üçgeni).",
            ipucu="Dik doğrular sorulduğunda m₁ · m₂ = -1 bağıntısını hemen yaz!",
            sorular=[
                _soru(
                    "Bir dik üçgende dik kenarlar 5 cm ve 12 cm ise hipotenüs uzunluğu kaç cm'dir?",
                    {"A": "13", "B": "14", "C": "15", "D": "16", "E": "17"},
                    "A",
                    "5-12-13 özel dik üçgeninden hipotenüs 13 cm'dir.",
                ),
                _soru(
                    "y = 2x + 3 doğrusuna dik olan doğrunun eğimi kaçtır?",
                    {"A": "2", "B": "-2", "C": "1/2", "D": "-1/2", "E": "-3"},
                    "D",
                    "m₁ = 2 ve m₁ · m₂ = -1 olduğundan m₂ = -1/2.",
                ),
                _soru(
                    "Yarıçapı 6 cm olan dairenin alanı kaç π cm²'dir?",
                    {"A": "12", "B": "18", "C": "24", "D": "36", "E": "48"},
                    "D",
                    "Alan = π·r² = π·6² = 36π cm².",
                ),
            ],
        ),
    ),
    (
        ["hareket ve kuvvet", "mekanik", "newton", "itme-momentum", "is, guc ve enerji", "cambersel", "basit harmonik"],
        _paket(
            baslik="TYT / AYT Fizik: Mekanik (Kuvvet, Hareket, Enerji ve Momentum)",
            ozet_maddeleri=[
                "Newton'un II. Yasası: F_net = m · a. İvme daima net kuvvet yönündedir.",
                "İş–Enerji Teoremi: Net kuvvetin yaptığı iş = Kinetik enerjideki değişim (W = F·Δx = ΔE_k). Sürtünmesiz ortamda mekanik enerji korunur.",
                "İtme ve Momentum: I = F·Δt = ΔP = m·Δv. Dış kuvvet sıfırsa toplam momentum korunur.",
                "Çembersel Harekette merkezcil ivme a = v²/r ve merkezcil kuvvet F = m·v²/r merkeze doğrudur.",
            ],
            ornek_soru="Sürtünmesiz yatay düzlemde duran 4 kg kütleli cisme 20 N net kuvvet 3 saniye boyunca uygulanıyor. Cismin son hızı kaç m/s olur?",
            ornek_cozum="a = F/m = 20/4 = 5 m/s². v = a·t = 5 · 3 = 15 m/s.",
            ipucu="Sabit hızla giden bir cisimde net kuvvet KESİNLİKLE SIFIRDIR (F_net = 0).",
            sorular=[
                _soru(
                    "Kütlesi 2 kg olan bir cismin hızı 10 m/s'dir. Cismin kinetik enerjisi kaç Joule'dür?",
                    {"A": "20", "B": "50", "C": "100", "D": "200", "E": "400"},
                    "C",
                    "E_k = (1/2)·m·v² = (1/2)·2·10² = 100 J.",
                ),
                _soru(
                    "Yatay yolda 6 m/s sabit hızla hareket eden 5 kg kütleli cisme etki eden net kuvvet kaç Newton'dur?",
                    {"A": "0", "B": "5", "C": "6", "D": "11", "E": "30"},
                    "A",
                    "Hız sabit olduğuna göre ivme a = 0'dır; F_net = m·a = 0 N.",
                ),
                _soru(
                    "Yerden 5 m yükseklikte bulunan 3 kg kütleli cismin yere göre potansiyel enerjisi kaç Joule'dür? (g = 10 m/s²)",
                    {"A": "15", "B": "50", "C": "100", "D": "150", "E": "300"},
                    "D",
                    "E_p = m·g·h = 3 · 10 · 5 = 150 J.",
                ),
            ],
        ),
    ),
    (
        ["optik", "ayna", "mercek", "isi ve sicaklik", "dalga", "modern fizik", "fotoelektrik"],
        _paket(
            baslik="TYT / AYT Fizik: Optik, Isı-Sıcaklık ve Dalgalar / Modern Fizik",
            ozet_maddeleri=[
                "Isı ve Sıcaklık: Q = m · c · ΔT (hâl değişiminde sıcaklık sabit kalır: Q = m · L).",
                "Optik: Düzlem aynada görüntü daima sanal, düz ve cisimle eşit boydadır. Odak uzaklığı f = R/2'dir.",
                "Dalgalar: v = λ · f (Dalga hızı yalnızca ortama, frekans ise yalnızca kaynağa bağlıdır!).",
                "Fotoelektrik Olay (AYT): E_foton = E_bağlanma + E_kinetik. Eşik frekansından büyük frekanslı ışık elektron koparır.",
            ],
            ornek_soru="Frekansı 4 s⁻¹ ve dalga boyu 5 cm olan bir dalganın yayılma hızı kaç cm/s'dir?",
            ornek_cozum="v = λ · f = 5 · 4 = 20 cm/s.",
            ipucu="Dalga derin ortamdan sığ ortama geçerse hız ve dalga boyu azalır, FREKANS DEĞİŞMEZ!",
            sorular=[
                _soru(
                    "Bir dalganın ortam değiştirmesine rağmen değişmeyen büyüklüğü aşağıdakilerden hangisidir?",
                    {"A": "Hızı", "B": "Dalga boyu", "C": "Frekansı", "D": "Genliği", "E": "Doğrultusu"},
                    "C",
                    "Frekans yalnızca kaynağa bağlıdır; ortam değişse de sabit kalır.",
                ),
                _soru(
                    "100 g suyun sıcaklığını 20°C'den 45°C'ye çıkarmak için verilmesi gereken ısı kaç kaloridir? (c_su = 1 cal/g°C)",
                    {"A": "1500", "B": "2000", "C": "2500", "D": "4500", "E": "6500"},
                    "C",
                    "Q = m·c·ΔT = 100 · 1 · (45 - 20) = 2500 cal.",
                ),
                _soru(
                    "Düzlem aynaya 30° gelme açısıyla gelen bir ışının yansıma açısı kaç derecedir?",
                    {"A": "15°", "B": "30°", "C": "45°", "D": "60°", "E": "90°"},
                    "B",
                    "Yansıma kanununa göre gelme açısı daima yansıma açısına eşittir (30°).",
                ),
            ],
        ),
    ),
    (
        ["organik kimya", "organik bilesikler", "kimyasal denge", "tepkime hizi", "entalpi", "elektrokimya", "cozunurluk dengesi", "atom ve periyodik", "kimyasal turler"],
        _paket(
            baslik="TYT / AYT Kimya: Atom, Kimyasal Denge, Entalpi ve Organik Kimya",
            ozet_maddeleri=[
                "Periyodik Eğilimler: Aynı periyotta soldan sağa atom yarıçapı küçülür, iyonlaşma enerjisi ve elektronegatiflik genellikle artar.",
                "Entalpi (ΔH): ΔH < 0 Ekzotermik (ısı açığa çıkar), ΔH > 0 Endotermik (ısı alır). ΔH = ΣΔH_ürün - ΣΔH_giren.",
                "Kimyasal Denge (Le Chatelier): Dengeye dışarıdan etki yapıldığında sistem etkiyi azaltacak yöne kayar; K_c yalnızca SICAKLIKLA değişir.",
                "Organik Kimya: Karbon 4 bağ yapar. Alkan (CₙH₂ₙ₊₂), Alken (CₙH₂ₙ), Alkin (CₙH₂ₙ₋₂).",
            ],
            ornek_soru="N₂(g) + 3H₂(g) ⇌ 2NH₃(g) + Isı denge tepkimesinde sıcaklık artırılırsa denge ne yöne kayar ve K_c nasıl değişir?",
            ornek_cozum="Ekzotermik tepkimede sıcaklık artışı dengeyi ısıtılmayan yöne yani girenler (sol) tarafına kaydırır; ürün azaldığı için K_c küçülür.",
            ipucu="Denge sabiti K_c sadece SICAKLIK değişiminde değişir; basınç, hacim veya derişim değişimleri K_c'yi değiştirmez!",
            sorular=[
                _soru(
                    "Bir kimyasal denge tepkimesinde denge sabitinin (K_c) sayısal değerini değiştiren tek faktör aşağıdakilerden hangisidir?",
                    {"A": "Katalizör eklenmesi", "B": "Basıncın artırılması", "C": "Sıcaklığın değiştirilmesi", "D": "Kabın hacminin küçültülmesi", "E": "Ortama giren eklenmesi"},
                    "C",
                    "Denge sabiti K_c yalnızca sıcaklığa bağlıdır.",
                ),
                _soru(
                    "4 karbonlu bir alkan molekülünün kapalı formülü aşağıdakilerden hangisidir?",
                    {"A": "C₄H₆", "B": "C₄H₈", "C": "C₄H₁₀", "D": "C₄H₁₂", "E": "C₃H₈"},
                    "C",
                    "Alkanların genel formülü CₙH₂ₙ₊₂'dir; n = 4 için C₄H₁₀ (Bütan).",
                ),
                _soru(
                    "pH = 2 olan kuvvetli bir monoprotik asit çözeltisinin [H⁺] iyon derişimi kaç mol/L'dir?",
                    {"A": "10⁻²", "B": "10⁻¹²", "C": "2", "D": "10⁻¹", "E": "10⁻⁷"},
                    "A",
                    "pH = -log[H⁺] = 2 ⇒ [H⁺] = 10⁻² M.",
                ),
            ],
        ),
    ),
    (
        ["hucre ve organeller", "madde gecisi", "hucre bolunmeleri", "mitoz", "mayoz", "sindirim", "dolasim", "sinir sistemi", "endokrin", "genden proteine", "protein sentezi", "bitki biyolojisi"],
        _paket(
            baslik="TYT / AYT Biyoloji: Hücre, Bölünmeler, Sistemler ve Genden Proteine",
            ozet_maddeleri=[
                "Madde Geçişleri: Pasif taşıma (difüzyon, osmoz) ATP harcamaz; Aktif taşıma, endositoz ve ekzositozda ATP harcanır.",
                "Mitoz vs Mayoz: Mitoz 2n → 2n (kalıtsal çeşitlilik yok, 2 hücre); Mayoz 2n → n (crossing-over ile çeşitlilik, 4 hücre).",
                "Genden Proteine (Santral Dogma): DNA →(Transkripsiyon)→ mRNA →(Translasyon)→ Protein.",
                "İnsan Sistemleri: İnsülin kan şekerini düşürür, glukagon artırır; böbreğin süzme birimi nefrondur.",
            ],
            ornek_soru="2n = 46 kromozomlu bir hücre arka arkaya 2 mitoz ve ardından 1 mayoz geçirirse oluşan hücrelerin kromozom sayısı kaç olur?",
            ornek_cozum="Mitoz kromozom sayısını değiştirmez (46 kalır). Mayoz kromozom sayısını yarıya indirir: 46 / 2 = 23.",
            ipucu="Prokaryot canlılarda (bakteri) zarlı organel ve çekirdek YOKTUR; yalnızca ribozom bulunur!",
            sorular=[
                _soru(
                    "Hem prokaryot hem de ökaryot tüm hücrelerde ortak olarak bulunan organel aşağıdakilerden hangisidir?",
                    {"A": "Mitokondri", "B": "Golgi aygıtı", "C": "Ribozom", "D": "Lizozom", "E": "Endoplazmik retikulum"},
                    "C",
                    "Ribozom zarsız bir organeldir ve protein sentezi için tüm canlı hücrelerde ortak bulunur.",
                ),
                _soru(
                    "DNA'daki genetik şifrenin mRNA molekülüne aktarılması olayına ne ad verilir?",
                    {"A": "Replikasyon", "B": "Transkripsiyon", "C": "Translasyon", "D": "Mutasyon", "E": "Hidroliz"},
                    "B",
                    "DNA'dan mRNA sentezine transkripsiyon (yazılma), mRNA'dan protein sentezine translasyon denir.",
                ),
                _soru(
                    "Aşağıdaki taşıma olaylarından hangisi ATP harcanmadan gerçekleşir?",
                    {"A": "Aktif taşıma", "B": "Endositoz", "C": "Ekzositoz", "D": "Osmoz", "E": "Fagositoz"},
                    "D",
                    "Osmoz suyun yarı geçirgen zardan pasif difüzyonudur; ATP harcanmaz.",
                ),
            ],
        ),
    ),
    (
        ["edebiyat", "divan", "halk edebiyati", "tanzimat", "servet-i funun", "cumhuriyet donemi", "garip", "ikinci yeni"],
        _paket(
            baslik="AYT Türk Dili ve Edebiyatı: Dönemler, Akımlar ve Sanatçılar",
            ozet_maddeleri=[
                "Halk Edebiyatı: Hece ölçüsü, dörtlük nazım birimi, sade Türkçe; Karacaoğlan (koşma-güzelleme), Köroğlu (koçaklama).",
                "Divan Edebiyatı: Aruz ölçüsü, beyit birimi, Arapça-Farsça tamlamalar, gazel-kaside; Fuzuli, Baki, Nedim, Şeyh Galip.",
                "Tanzimat (1860): İlk roman, ilk tiyatro, ilk makale; Şinasi, Namık Kemal, Ziya Paşa, Ahmet Mithat Efendi.",
                "Millî Edebiyat (1911): 'Yeni Lisan' makalesiyle sade Türkçe ve hece ölçüsü (Ömer Seyfettin, Ziya Gökalp, Halide Edib).",
            ],
            ornek_soru="Türk edebiyatında ilk yerli roman (Taaşşuk-ı Talat ve Fitnat) ile ilk edebî roman (İntibah) hangi yazarlara aittir?",
            ornek_cozum="İlk yerli roman Şemsettin Sami'ye, ilk edebî roman Namık Kemal'e aittir; her ikisi de Tanzimat Dönemi sanatçısıdır.",
            ipucu="Garip Akımı (Orhan Veli, Melih Cevdet, Oktay Rifat) ölçü, uyak ve söz sanatlarını reddedip günlük konuşma dilini benimsemiştir.",
            sorular=[
                _soru(
                    "Divan edebiyatında 'güzellik, aşk ve şarap' temalarını işleyen, genellikle 5–15 beyitten oluşan nazım biçimi hangisidir?",
                    {"A": "Kaside", "B": "Gazel", "C": "Mesnevi", "D": "Rubai", "E": "Koşma"},
                    "B",
                    "Gazel genellikle 5–15 beyitlik aşk/güzellik konulu divan nazım biçimidir.",
                ),
                _soru(
                    "Millî Edebiyat akımının dil anlayışını ortaya koyan 'Yeni Lisan' makalesi aşağıdaki yazarlardan hangisine aittir?",
                    {"A": "Namık Kemal", "B": "Tevfik Fikret", "C": "Ömer Seyfettin", "D": "Yahya Kemal", "E": "Orhan Veli"},
                    "C",
                    "1911'de Genç Kalemler dergisinde yayımlanan 'Yeni Lisan' makalesini Ömer Seyfettin yazmıştır.",
                ),
                _soru(
                    "Aşağıdakilerden hangisi Garip (I. Yeni) akımının temsilcilerinden biridir?",
                    {"A": "Orhan Veli Kanık", "B": "Fuzuli", "C": "Cemal Süreya", "D": "Ahmet Haşim", "E": "Mehmet Akif Ersoy"},
                    "A",
                    "Garip akımı Orhan Veli Kanık, Oktay Rifat ve Melih Cevdet Anday tarafından başlatılmıştır.",
                ),
            ],
        ),
    ),
    (
        ["osmanli", "turk-islam", "ilk cag", "islamiyet oncesi", "cagdas turk", "kultur ve medeniyetler"],
        _paket(
            baslik="TYT / AYT Tarih: İlk Çağ, Türk-İslam ve Osmanlı Tarihi",
            ozet_maddeleri=[
                "İslamiyet Öncesi Türk Devletleri: Kut anlayışı (yönetme yetkisinin Tanrı tarafından verilmesi), Kurultay (danışma meclisi), İkili teşkilat.",
                "Türk-İslam Devletleri: Karahanlılar (ilk Müslüman Türk devleti Orta Asya), Büyük Selçuklu (1071 Malazgirt ile Anadolu'nun kapıları açıldı).",
                "Osmanlı Devleti: Tımar sistemi (hem tarım hem asker yetiştirme), Devşirme ve Yeniçeri ocağı, Millet sistemi.",
                "Osmanlı Dağılma Dönemi: Tanzimat (1839), Islahat (1856), I. Meşrutiyet (1876 - Kanun-i Esasi).",
            ],
            ornek_soru="Osmanlı Devleti'nde dirlik (tımar) sisteminin bozulmasının temel sonuçları nelerdir?",
            ornek_cozum="Tarımsal üretim düşmüş, taşrada güvenlik bozulmuş (Celali isyanları) ve eyalet ordusu (tımarlı sipahiler) zayıflamıştır.",
            ipucu="Tanzimat Fermanı tüm Osmanlı tebaasını kapsarken, Islahat Fermanı özellikle gayrimüslimlere yönelik yeni haklar getirmiştir.",
            sorular=[
                _soru(
                    "Anadolu'nun kapılarının Türklere açıldığı 1071 Malazgirt Savaşı hangi devlet ile Bizans arasında yapılmıştır?",
                    {"A": "Karahanlılar", "B": "Gazneliler", "C": "Büyük Selçuklu Devleti", "D": "Osmanlı Devleti", "E": "Memlükler"},
                    "C",
                    "1071 Malazgirt Savaşı Büyük Selçuklu Sultanı Alparslan komutasındaki orduyla Bizans arasında yapılmıştır.",
                ),
                _soru(
                    "Osmanlı Devleti'nde ilk anayasal düzene hangi gelişme ile geçilmiştir?",
                    {"A": "Sened-i İttifak", "B": "Tanzimat Fermanı", "C": "Islahat Fermanı", "D": "I. Meşrutiyet (Kanun-i Esasi)", "E": "Lale Devri"},
                    "D",
                    "1876 yılında Kanun-i Esasi'nin ilanıyla I. Meşrutiyet dönemine ve anayasal düzene geçilmiştir.",
                ),
                _soru(
                    "İlk Türk devletlerinde devlet işlerinin görüşülüp karara bağlandığı meclise ne ad verilirdi?",
                    {"A": "Divan-ı Hümayun", "B": "Kurultay (Toy)", "C": "Meclis-i Mebusan", "D": "Pankuş", "E": "Senato"},
                    "B",
                    "İlk Türk devletlerinde siyasi, ekonomik ve askerî kararların görüşüldüğü meclis Kurultay'dır.",
                ),
            ],
        ),
    ),
    (
        ["cografya", "yer sekilleri", "harita", "beseri", "nufus", "ekonomik faaliyetler", "dogal afetler"],
        _paket(
            baslik="TYT / AYT Coğrafya: Konum, İklim, Yer Şekilleri ve Beşeri Coğrafya",
            ozet_maddeleri=[
                "Matematik (Mutlak) Konum: Türkiye 36°–42° Kuzey paralelleri, 26°–45° Doğu meridyenleri arasındadır (Orta Kuşak, 4 mevsim belirgin).",
                "Özel (Göreceli) Konum: Üç tarafının denizlerle çevrili olması, ortalama yükseltinin batıdan doğuya artması, Boğazlara sahip olması.",
                "İzohips (Eş Yükselti) Eğrileri: Eğrilerin sıklaştığı yerde eğim fazladır; V şeklindeki kıvrımlar akarsu vadisini gösterir.",
                "Nüfus Piramitleri: Tabanı geniş olan piramit yüksek doğum oranına (gelişmekte olan), tabanı daralan piramit yaşlı nüfus artışına işaret eder.",
            ],
            ornek_soru="Türkiye'de batıdan doğuya doğru gidildikçe sıcaklık ortalamalarının düşmesinin temel nedeni nedir?",
            ornek_cozum="Enlem aynı kalsa bile doğuya doğru ortalama yükseltinin artması (özel konum) sıcaklığı düşürür.",
            ipucu="Kuzeye gidildikçe sıcaklığın azalması ENLEM (mutlak konum), yükseltiyle azalması ÖZEL KONUM sonucudur!",
            sorular=[
                _soru(
                    "Türkiye'de dört mevsimin belirgin olarak yaşanması aşağıdakilerden hangisinin sonucudur?",
                    {"A": "Ortalama yükseltinin fazla olması", "B": "Orta kuşakta yer alması (Matematik konum)", "C": "Üç tarafının denizlerle çevrili olması", "D": "Dağların kıyıya paralel uzanması", "E": "Genç oluşumlu bir ülke olması"},
                    "B",
                    "Orta kuşakta (36°–42° K) yer almak mutlak/matematik konum sonucudur ve dört mevsimin belirgin yaşanmasını sağlar.",
                ),
                _soru(
                    "Bir izohips haritasında eğrilerin birbirine çok yaklaştığı alan için aşağıdakilerden hangisi söylenir?",
                    {"A": "Eğim azdır, ova vardır.", "B": "Eğim fazladır, dik yamaçtır.", "C": "Yükselti sıfırdır.", "D": "Mutlaka çukur vardır.", "E": "Akarsu kurumuştur."},
                    "B",
                    "İzohipsler sıklaştıkça eğim artar; seyrekleştikçe eğim azalır.",
                ),
                _soru(
                    "Karadeniz Bölgesi'nde dağların kıyıya paralel uzanmasının temel sonucu hangisidir?",
                    {"A": "Kıyıda falezlerin oluşması ve nemli havanın iç kesimlere geçememesi", "B": "Kıyı ile iç kesim arasında ulaşımın çok kolay olması", "C": "Delta ovalarının her kıyıda geniş yer kaplaması", "D": "Yazların kurak geçmesi", "E": "Buzul göllerinin kıyıda oluşması"},
                    "A",
                    "Dağların kıyıya paralel uzanması kıyı-iç kesim ulaşımını zorlaştırır ve yağışı kıyı yamacına hapseder.",
                ),
            ],
        ),
    ),
    (
        ["felsefe", "bilgi felsefesi", "varlik felsefesi", "ahlak felsefesi", "mantik", "felsefi akimlar"],
        _paket(
            baslik="TYT / AYT Felsefe ve Mantık",
            ozet_maddeleri=[
                "Bilgi Felsefesi (Epistemoloji): Rasyonalizm (akılcılık - Platon, Descartes), Empirizm (deneycilik - Locke, Hume), Kritisizm (Kant: akıl + deney).",
                "Varlık Felsefesi (Ontoloji): İdealizm (varlık düşüncedir), Materyalizm (varlık maddedir), Dualizm (ruh + madde).",
                "Ahlak Felsefesi (Etik): Ödev ahlakı (Kant - koşulsuz iyi niyet), Faydacılık (Utilitarizm - Bentham, Mill).",
                "Mantık: Geçerli akıl yürütme biçimleri; p ⇒ q önermesinin karşıt tersi ¬q ⇒ ¬p ile daima denktir.",
            ],
            ornek_soru="'Doğru bilginin kaynağı akıldır; duyular bizi yanıltabilir.' görüşünü savunan felsefi akım hangisidir?",
            ornek_cozum="Bilginin doğuştan akılda bulunduğunu ve temel kaynağının akıl olduğunu savunan akım Rasyonalizm (Akılcılık)'dir.",
            ipucu="Kant'ın Kritisizm'i hem rasyonalizmi hem empirizmi birleştirir: 'Görüsüz kavramlar boş, kavramsız görüler kördür.'",
            sorular=[
                _soru(
                    "İnsan zihninin doğuştan boş bir levha (tabula rasa) olduğunu ve tüm bilgilerin sonradan deneyimle kazanıldığını savunan akım hangisidir?",
                    {"A": "Rasyonalizm", "B": "Empirizm", "C": "İdealizm", "D": "Nihilizm", "E": "Dogmatizm"},
                    "B",
                    "John Locke tarafından sistemleştirilen Empirizm (Deneycilik), bilginin kaynağının duyu ve deneyim olduğunu savunur.",
                ),
                _soru(
                    "Kant'ın ahlak anlayışında eylemin sonucundan ziyade niyeti ve sorumluluğu esas alan kavram hangisidir?",
                    {"A": "Haz", "B": "Ödev", "C": "Fayda", "D": "Çıkar", "E": "Tesadüf"},
                    "B",
                    "Kant'ın ödev ahlakına göre eylem çıkar gözetmeden, yalnızca ödev bilinciyle yapılmalıdır.",
                ),
                _soru(
                    "Mantıkta 'p ⇒ q' koşullu önermesinin doğruluk değeri aşağıdakilerden hangisiyle daima denktir?",
                    {"A": "q ⇒ p", "B": "¬p ⇒ ¬q", "C": "¬q ⇒ ¬p", "D": "p ∧ q", "E": "p ⇔ q"},
                    "C",
                    "Bir koşullu önerme karşıt tersine daima denktir: (p ⇒ q) ≡ (¬q ⇒ ¬p).",
                ),
            ],
        ),
    ),
]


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
    t_no = max(1, min(4, int(test_no or 1)))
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

    test_odaklari = {
        1: "Temel Kavram",
        2: "Uygulama",
        3: "Yorum & Analiz",
        4: "Sınav Provası",
    }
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


def konu_calisma_paketi_uret(
    ders_adi: str,
    konu_adi: str,
    sinav_turu: str = "LGS",
    hedef_soru_sayisi: int = 50,
    test_no: int = 1,
) -> dict:
    """
    Verilen (ders_adi, konu_adi, test_no) için konu tekrarı, örnek çözüm, dikkat ipucu
    ve en az 50 soruluk çoktan seçmeli pekiştirme testi döndürür.
    """
    ders_temiz = (ders_adi or "Genel Ders").strip()
    konu_temiz = (konu_adi or "Temel Kavramlar").strip()
    tur_temiz = (sinav_turu or "LGS").strip().upper()
    if tur_temiz in ("YKS", "ARA"):
        tur_temiz = "AYT" if ders_temiz.upper().startswith("AYT") else "TYT"
    konu_norm = _norm_tr(konu_temiz)
    arama_metni = _norm_tr(f"{ders_temiz} {konu_temiz}")
    t_no = max(1, min(4, int(test_no or 1)))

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

    if secilen is not None:
        sorular_tam = _elli_soruya_tamamla(
            mevcut_sorular=list(secilen["sorular"]),
            ders_temiz=ders_temiz,
            konu_temiz=konu_temiz,
            tur_temiz=tur_temiz,
            ozet_maddeleri=list(secilen["ozet_maddeleri"]),
            ipucu=secilen["ipucu"],
            tekrar_onerisi=tekrar_onerisi,
            hedef_sayisi=hedef_soru_sayisi,
            test_no=t_no,
        )
        return {
            "ders_adi": ders_temiz,
            "konu_adi": konu_temiz,
            "sinav_turu": tur_temiz,
            "test_no": t_no,
            "test_baslik": TEST_SEVIYE_ADLARI.get(t_no, f"Test {t_no}"),
            "baslik": secilen["baslik"],
            "ozet_maddeleri": list(secilen["ozet_maddeleri"]),
            "ornek_soru": secilen["ornek_soru"],
            "ornek_cozum": secilen["ornek_cozum"],
            "ipucu": secilen["ipucu"],
            "tekrar_onerisi": tekrar_onerisi,
            "sorular": sorular_tam,
        }

    # Özel / katalog dışı konu girildiğinde güvenli konu tekrarı + en az 50 soruluk test
    sik_1 = {
        "A": "Konu özetine bakmadan doğrudan zor soru çözmek",
        "B": "Temel kavramları tekrar edip yanlış yapılan sorunun çözüm mantığını not almak",
        "C": "Yanlış soruları hiç incelemeden geçmek",
        "D": "Sadece ezber yapıp soru çözmemek",
    }
    sik_2 = {
        "A": "Kolaydan zora kademeli 15–20 soru çözüp yanlışlarını kontrol etmek",
        "B": "Ayda bir kez yalnızca konu başlıklarına göz atmak",
        "C": "Süre tutmadan rastgele tek soru çözmek",
        "D": "Çözemediği soruları öğretmene sormadan silmek",
    }
    sik_3 = {
        "A": "Soruda 5 dakika takılı kalıp diğer derslere zaman bırakmamak",
        "B": "Verilenleri ve soru kökünü yeniden okuyup işaretleyerek turlama tekniği uygulamak",
        "C": "Rastgele bir şıkkı işaretleyip kontrol etmemek",
        "D": "Sınavın geri kalanını bırakmak",
    }
    if tur_temiz in ("TYT", "AYT"):
        sik_1["E"] = "Konuyla ilgisiz kaynakları biriktirmek"
        sik_2["E"] = "Sadece cevap anahtarına bakıp soruyu hiç çözmemek"
        sik_3["E"] = "Sorunun yalnızca son kelimesine bakıp tahmin yürütmek"

    ozet_maddeleri = [
        f"'{konu_temiz}' konusunun temel tanımlarını, anahtar kavramlarını ve formül/kurallarını tek sayfada özetle.",
        "Denemede yanlış yaptığın soruları tekrar okuyup hangi bilgi eksikliği veya dikkat hatası yüzünden kaçırdığını işaretle.",
        f"Çalışma Planı: {tekrar_onerisi}",
    ]
    ipucu = f"'{konu_temiz}' başlığında önce 5 temel kazanım sorusu çözüp tam doğruluk sağla, sonra ÖSYM/yeni nesil sorulara geç."
    temel_sorular = [
        _soru(
            f"{ders_temiz} — '{konu_temiz}' konusunda deneme yanlışlarını azaltmak için en etkili ilk çalışma adımı hangisidir?",
            sik_1,
            "B",
            "Konu tekrarını yapıp yanlış sorunun çözüm yolunu hata defterine işlemek aynı hatayı tekrarlamayı önler.",
        ),
        _soru(
            f"'{konu_temiz}' konusunu pekiştirmek isteyen bir öğrenci aşağıdaki planlardan hangisini uygulamalıdır?",
            sik_2,
            "A",
            "Kademeli soru çözümü ve anında dönüt alma kalıcı öğrenmeyi sağlar.",
        ),
        _soru(
            f"Sınav sırasında '{konu_temiz}' sorusunda takılan bir öğrencinin uygulaması gereken en doğru strateji nedir?",
            sik_3,
            "B",
            "Turlama tekniği hem zaman kaybını önler hem ikinci bakışta doğru çözümü görmeyi kolaylaştırır.",
        ),
    ]
    sorular_tam = _elli_soruya_tamamla(
        mevcut_sorular=temel_sorular,
        ders_temiz=ders_temiz,
        konu_temiz=konu_temiz,
        tur_temiz=tur_temiz,
        ozet_maddeleri=ozet_maddeleri,
        ipucu=ipucu,
        tekrar_onerisi=tekrar_onerisi,
        hedef_sayisi=hedef_soru_sayisi,
        test_no=t_no,
    )

    return {
        "ders_adi": ders_temiz,
        "konu_adi": konu_temiz,
        "sinav_turu": tur_temiz,
        "test_no": t_no,
        "test_baslik": TEST_SEVIYE_ADLARI.get(t_no, f"Test {t_no}"),
        "baslik": f"{ders_temiz} — {konu_temiz}",
        "ozet_maddeleri": ozet_maddeleri,
        "ornek_soru": f"{ders_temiz} dersinde '{konu_temiz}' konusuyla ilgili bir soru çözerken izlenmesi gereken en doğru ilk adım nedir?",
        "ornek_cozum": "Soru kökündeki anahtar kavramları ve verilen bilgileri alt alta yazmak, ardından bilinen kuralla istenen sonuca adım adım ulaşmaktır.",
        "ipucu": ipucu,
        "tekrar_onerisi": tekrar_onerisi,
        "sorular": sorular_tam,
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
        "₈": "8",
        "₊": "+",
        "₋": "-",
        "ₐ": "a",
        "ₙ": "n",
        "·": "*",
        "×": "x",
        "Δ": "Delta",
        "Σ": "Sigma",
        "λ": "lambda",
        "π": "pi",
        "→": "->",
        "↔": "<->",
        "⇌": "<=>",
        "⇒": "=>",
        "⇔": "<=>",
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
    satirlar = textwrap.wrap(temiz, width=genislik, break_long_words=True, break_on_hyphens=False) or [""]
    return [_pdf_metin_temizle(sat) for sat in satirlar]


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

    # ---- SAYFA 1: KAPAK SERIDI + ODAK KUTULARI ----
    yeni_sayfa(baslik_seridi=False)

    # Koyu ust banner
    kutu_ciz(36, 812, 523, 56, (ana_r, ana_g, ana_b))
    aktif.append(f"{vrg_r:.3f} {vrg_g:.3f} {vrg_b:.3f} rg 36 756 523 4 re f")
    aktif.append(f"1 1 1 rg BT /F2 13 Tf 50 790 Td ({ust_bilgi[:66]}) Tj ET")
    aktif.append(f"0.93 0.95 1.0 rg BT /F2 9.2 Tf 50 770 Td ({alt_bilgi[:86]}) Tj ET")
    y = 744.0

    # 1. ODAK NOKTASI & SINAV IPUCU (Sari/Amber dikkat kutusu)
    ipucu_satirlari = _pdf_metin_sar(paket.get("ipucu", ""), genislik=84)[:4]
    ipucu_h = 24 + len(ipucu_satirlari) * 12.5
    kutu_ciz(36, y, 523, ipucu_h, (1.0, 0.973, 0.878), (0.988, 0.827, 0.302), (0.961, 0.620, 0.043))
    aktif.append(f"0.573 0.251 0.055 rg BT /F2 9.5 Tf 48 {y - 14:.1f} Td (ODAK NOKTASI & SINAV IPUCU) Tj ET")
    iy = y - 28
    for sat in ipucu_satirlari:
        aktif.append(f"0.471 0.208 0.059 rg BT /F1 8.8 Tf 48 {iy:.1f} Td ({sat}) Tj ET")
        iy -= 12.5
    y -= (ipucu_h + 8)

    # 2. KONU TEKRARI OZETI (Acik gri/indigo kutu)
    ozet_satirlari = []
    for m in paket.get("ozet_maddeleri", [])[:5]:
        sar = _pdf_metin_sar(f"* {m}", genislik=84)
        ozet_satirlari.extend(sar)
    ozet_satirlari = ozet_satirlari[:12]
    ozet_h = 24 + len(ozet_satirlari) * 12.0
    kutu_ciz(36, y, 523, ozet_h, (0.973, 0.980, 0.988), (0.886, 0.910, 0.941), (ana_r, ana_g, ana_b))
    aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 9.5 Tf 48 {y - 14:.1f} Td (KONU TEKRARI OZETI) Tj ET")
    oy = y - 28
    for sat in ozet_satirlari:
        aktif.append(f"0.15 0.20 0.28 rg BT /F1 8.6 Tf 48 {oy:.1f} Td ({sat}) Tj ET")
        oy -= 12.0
    y -= (ozet_h + 8)

    # 3. COZUMLU ORNEK (Zumrut yesili kutu)
    orn_sat = _pdf_metin_sar(f"Soru: {paket.get('ornek_soru', '')}", genislik=84)[:3]
    coz_sat = _pdf_metin_sar(f"Cozum: {paket.get('ornek_cozum', '')}", genislik=84)[:3]
    orn_toplam = orn_sat + coz_sat
    orn_h = 24 + len(orn_toplam) * 12.0
    kutu_ciz(36, y, 523, orn_h, (0.925, 0.992, 0.961), (0.655, 0.953, 0.816), (0.063, 0.725, 0.506))
    aktif.append(f"0.024 0.373 0.275 rg BT /F2 9.5 Tf 48 {y - 14:.1f} Td (COZUMLU ORNEK) Tj ET")
    ey = y - 28
    for sat in orn_toplam:
        aktif.append(f"0.024 0.306 0.231 rg BT /F1 8.6 Tf 48 {ey:.1f} Td ({sat}) Tj ET")
        ey -= 12.0
    y -= (orn_h + 12)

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

        # Soru numarasi rozeti
        kutu_ciz(44, y - 5, 42, 13, (ack_r, ack_g, ack_b))
        aktif.append(f"{ana_r:.3f} {ana_g:.3f} {ana_b:.3f} rg BT /F2 8 Tf 48 {y - 14.5:.1f} Td (SORU {idx}) Tj ET")

        # Soru metni
        qy = y - 14.5
        for qi, qsat in enumerate(q_satirlari):
            qx = 92.0 if qi == 0 else 46.0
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
    t_no = max(1, min(4, int(test_no or 1)))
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
    t_no = max(1, min(10, int(test_no or 1)))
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
    t_no = max(1, min(10, int(test_no or 1)))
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
    """Konunun pdf/ klasöründe hazır bulunan 1..4 testlerinin özet listesini döndürür."""
    testler = []
    for t_no in (1, 2, 3, 4):
        kayit = konu_pdf_bul(sinav_turu, ders_adi, konu_adi, test_no=t_no)
        testler.append(
            {
                "test_no": t_no,
                "etiket": f"Test {t_no}",
                "hazir": kayit is not None,
                "dosya_adi": kayit["dosya_adi"] if kayit else f"test_{t_no}.pdf",
            }
        )
    return testler


def konu_pdf_listele() -> list[dict]:
    sonuc = []
    if not os.path.isdir(KONU_PDF_KLASORU):
        return sonuc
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
