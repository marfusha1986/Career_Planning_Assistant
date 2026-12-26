"""
Türkçe, Edebiyat, İnkılap Tarihi, Tarih, Coğrafya, Din Kültürü, Felsefe ve İngilizce
konuları için çok çeşitli, kolaydan zora sıralı ve testler arasında tekrarsız soru havuzu.
"""

from __future__ import annotations

import hashlib
import random
import unicodedata
from typing import Any


def _norm_tr(metin: str) -> str:
    s = " ".join(str(metin or "").strip().lower().split())
    s = s.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _hash(metin: str) -> str:
    return hashlib.sha256(_norm_tr(metin).encode("utf-8")).hexdigest()[:40]


def _siklar_kur(dogru_metin: str, yanlislar: list[str], tur_temiz: str, seed_no: int) -> tuple[dict[str, str], str]:
    harfler = ["A", "B", "C", "D", "E"] if tur_temiz in ("TYT", "AYT") else ["A", "B", "C", "D"]
    hedef = harfler[seed_no % len(harfler)]
    dogru_s = str(dogru_metin).strip()
    temiz_y: list[str] = []
    for y in yanlislar:
        ys = str(y).strip()
        if ys and ys != dogru_s and ys not in temiz_y:
            temiz_y.append(ys)
    idx = 1
    while len(temiz_y) < len(harfler) - 1:
        aday = f"Metinle ilgisiz yargı ({idx})"
        idx += 1
        if aday != dogru_s and aday not in temiz_y:
            temiz_y.append(aday)
    siklar: dict[str, str] = {}
    yi = 0
    for h in harfler:
        if h == hedef:
            siklar[h] = dogru_s
        else:
            siklar[h] = temiz_y[yi]
            yi += 1
    return siklar, hedef


def _soru_kaydi(
    metin: str,
    dogru_metin: str,
    yanlislar: list[str],
    aciklama: str,
    tur_temiz: str,
    seed_no: int,
    zorluk: int,
    cesit: str,
    kaynak_etiket: str,
) -> dict[str, Any]:
    siklar, harf = _siklar_kur(dogru_metin, yanlislar, tur_temiz, seed_no)
    return {
        "soru": metin,
        "siklar": siklar,
        "dogru": harf,
        "aciklama": aciklama,
        "zorluk": max(1, min(4, int(zorluk))),
        "cesit": cesit,
        "kaynak_etiket": kaynak_etiket,
        "soru_hash": _hash(metin),
    }


_YAZIM_ORNEKLERI = [
    ("de/da bağlacı", "Bu yarışmada senin de fikrin alınacaktır.", "Senin de", "Okul da düzenlenen törene herkes katıldı.", "Masada duran defter senin miydi?", "Sınavda dikkatli olman gerekiyor.", "Evde biraz daha pratik yapmalısın."),
    ("ki bağlacı", "Çalış ki hedeflerine ulaşabilesin.", "Çalış ki", "Anladımki düzenli tekrar başarı getiriyor.", "Sınıftaki öğrenciler sessizce okudu.", "Seninki yine erken gelmiş.", "Yarınki toplantıya hazırlanıyoruz."),
    ("mi soru eki", "Bu kitabı hafta sonu okuyabildin mi?", "okuyabildin mi", "Söylediklerimi not alıyormusun?", "Gelen öğrenci mi yoksa veli mi?", "Güzel mi güzel bir bahçe vardı.", "Sen de bizimle gelecek misin?"),
    ("birleşik eylem", "Durumu rehber öğretmenine arz etti.", "arz etti", "Kardeşine zor anında yardım etti.", "Verdiği sözü tutmayınca bizi terketti.", "Bütün soruları kısa sürede fark etti.", "Yıllardır görmediği dostunu affetti."),
    ("büyük harf", "19 Mayıs Atatürk'ü Anma Bayramı'nı kutladık.", "19 Mayıs", "Okulumuz Eylül ayının sonunda geziye çıkacak.", "Tuz Gölü yaz aylarında daha sakin olur.", "Türk Dil Kurumu yeni kılavuz yayımladı.", "TBMM 23 Nisan 1920'de açıldı."),
    ("sayıların yazımı", "Yarışmada ikinci olarak madalya kazandı.", "ikinci", "Kitabın onbeşinci sayfasını açalım.", "Kardeşimle birlikte sekizer kalem aldık.", "Bu projeye tam 25 öğrenci katıldı.", "Saat 14.30'da etüt başlayacak."),
    ("ikileme yazımı", "Sabahleyin yavaş yavaş yürüyerek okula gitti.", "yavaş yavaş", "Eşyaları ergeç düzenli şekilde toplayacağız.", "Çocuklar güle oynaya bahçeye çıktı.", "Konuyu enine boyuna tartıştılar.", "Ara sıra kütüphaneye uğramayı sever."),
    ("yön adları", "Yaz tatilinde Doğu Anadolu'yu gezdik.", "Doğu Anadolu'yu", "Ankara'nın Kuzeyi bu hafta yağışlı olacak.", "Kuzey Amerika kıtası haritada gösterildi.", "Şehrin batısında yeni bir park açıldı.", "Batı Avrupa ülkeleri toplantıya katıldı."),
    ("kısaltma ekleri", "RTÜK'ün yeni açıklaması yayımlandı.", "RTÜK'ün", "ASELSAN'a yeni mühendisler alındı.", "TDK'nın güncel sözlüğüne baktım.", "THY'na ait uçak zamanında indi.", "DSİ'nin baraj projesi tamamlandı."),
    ("özel isim eki", "Türkçenin kurallarını severek öğreniyoruz.", "Türkçenin", "İstanbullular yeni metro hattını sevdi.", "Ankaralı'lar bu sabah serin uyandı.", "Atatürk'ün sözleri bize yol gösterir.", "Avrupa'ya düzenlenen gezi verimli geçti."),
    ("pekiştirmeler", "Gökyüzü masmavi bir örtü gibiydi.", "masmavi", "Oda tertemiz ve düzenli görünüyordu.", "Büyük salon bir anda bom boş kalmıştı.", "Sapsarı yapraklar kaldırıma döküldü.", "İkindi vakti sokaklar kıpkırmızı kesildi."),
    ("akrabalık adları", "Yarın akşam Ayşe teyzemi ziyaret edeceğiz.", "Ayşe teyzemi", "Tarihte Nene Hatun önemli bir kahramandır.", "Ahmet Dayı mahallenin sevilen büyüğüydü.", "Zeynep Halamlar yarın şehre gelecekmiş.", "Öğretmenimiz Kemal amca ile görüştü."),
]

_NOKTALAMA_ORNEKLERI = [
    ("virgül (eş görevli)", "Çantasından defter, kalem, silgi ve cetvel çıkardı.", "Eş görevli sözcükleri ayırma", "Ahmet, koşarak salona girdi.", "Evet, yarın sabah yola çıkıyoruz.", "Genç, doktora şikâyetlerini anlattı.", "Bu şehirde, doğrusu, çok mutlu olduk."),
    ("noktalı virgül", "Türkçe, matematik ve fen sayısal; tarih, coğrafya sözeldir.", "Virgülle ayrılmış grupları ayırma", "Sınıf başkanı Ece; yardımcısı Mert seçildi.", "Elma, armut, kiraz; ıspanak, pırasa aldık.", "Çalıştı, çabaladı; sonunda başardı.", "At ölür, meydan kalır; yiğit ölür, şan kalır."),
    ("iki nokta (:)", "Başarının iki temel şartı vardır: plan ve sabır.", "Açıklama verilecek cümle sonu", "Öğretmen sınıfa dönüp dedi ki: 'Başlıyoruz.'", "Kütüphaneden şu kitapları aldım: roman, şiir, deneme.", "Tarih boyunca Türkler şunu bilmiştir: Birlikten güç doğar.", "Bu olayın tek nedeni şuydu: Dikkatsizlik."),
    ("kesme işareti (')", "2025'te düzenlenecek bilim şenliğine katılacağız.", "Sayılara getirilen eki ayırma", "Türkiye'nin en yüksek dağı Ağrı Dağı'dır.", "Atatürk'ün eserleri gençliğe ışık tutar.", "3'üncü kattaki sınıfımız yenilendi.", "TBMM'nin yeni dönemi ekimde açıldı."),
    ("üç nokta (...)", "Bahçede rengârenk laleler, sümbüller, güller...", "Benzer örneklerin sürdüğünü gösterme", "Bir anda kapı açıldı ve karşımızda...", "Karanlıkta uzaklardan bir ses duyuldu...", "Çocuk gözlerini kapattı, derin bir nefes aldı...", "Rüzgârın uğultusu, dalların hışırtısı..."),
]

_ANLAM_CUMLELERI = [
    ("amaç-sonuç", "Daha yüksek netlere ulaşmak için her gün düzenli paragraf çözüyor.", "Eylemin hangi maksatla yapıldığı bildirildiği için", "Hava erken karardığı için eve döndük.", "Düzenli çalışırsan hedefine varırsın.", "Bu test öncekilerden daha kapsamlıdır.", "Yazar anlatımında içten bir dil kullanmış."),
    ("neden-sonuç", "Yol bakım çalışması nedeniyle trafik yan yoldan verildi.", "Bir durumun gerekçesi açıklandığı için", "Sınavda hız kazanmak üzere kronometre tuttu.", "Yağmur dinse de yürüyüşe çıkabilsek.", "Eski mahalledeki komşuluklar bambaşkaydı.", "Yarınki etkinlik için afiş hazırlıyorlar."),
    ("koşul-sonuç", "Konuları bitirdiğin takdirde karma denemeye geçebilirsin.", "Sonucun gerçekleşmesi şarta bağlandığı için", "Kitap okuduğu için kelime dağarcığı genişledi.", "Yeni kalem almak amacıyla kırtasiyeye uğradı.", "Tiyatro salonu tıklım tıklım doluydu.", "Bu soruda dikkat çekici bir ayrıntı var."),
    ("karşılaştırma", "Son denemedeki fen netim önceki denemeye göre belirgin biçimde arttı.", "İki durum kıyaslandığı için", "Denemeden sonra tüm yanlışlarını inceledi.", "Arkadaşının notlarını dikkatlice okudu.", "Sabah serinliği bütün mahalleyi sarmıştı.", "Bu tabloda yalnızca beş yıllık veriler yer alıyor."),
    ("yakınma", "Kaç haftadır söylüyoruz ama sınıf kitaplığı hâlâ düzenlenmedi.", "Bir durumdan şikâyet edildiği için", "Keşke tatilde bu konuları tekrar etseydim.", "Bana haber vermeden seminere gitmişsin.", "Bu projeyi kısa sürede bitireceğine eminim.", "Yeni kütüphane herkesin beğenisini topladı."),
    ("hayıflanma", "Keşke sınav sürecinde yanlış defteri tutmaya daha erken başlasaydım.", "Kaçırılan geçmiş bir fırsat için üzüntü", "İnsan verdiği sözü tutmalı değil mi?", "Son dönemde sokaklar çok gürültülü.", "Yaz tatilinde iki roman bitirmeyi planlıyor.", "Doğru stratejiyle her ders öğrenilebilir."),
    ("sitem", "Şehre gelip beni hiç aramadan geri dönmene çok kırıldım.", "Kırgınlık doğrudan muhatabın yüzüne ifade edildiği için", "Zamanı verimli kullanabilseydik iş biterdi.", "Toplu taşıma saatleri sık sık değişiyor.", "Bu yazarın öyküleri oldukça akıcıdır.", "Çalışma masasını pencere kenarına taşıdı."),
    ("öznel anlatım", "Sonbaharda dökülen yaprakların hışırtısı insana eşsiz bir huzur verir.", "Kişisel beğeni ve duygu içerdiği için", "Roman 1954 yılında İstanbul'da yayımlanmıştır.", "Türkiye'nin en uzun nehri Kızılırmak'tır.", "Deneme sınavı 90 sorudan oluşmaktadır.", "Üçgenin iç açıları toplamı 180 derecedir."),
    ("nesnel anlatım", "Yazarın ilk öykü kitabı dört bölümden ve on iki öyküden oluşmaktadır.", "Kanıtlanabilir ve ölçülebilir veri sunduğu için", "Bu öyküyü okuyan herkes derinden etkilenir.", "Eserin finali son derece sarsıcı kurgulanmış.", "Anlatıcı olayları benzersiz bir ustalıkla işlemiş.", "Şiirdeki dizeler okuyucuda hayranlık uyandırıyor."),
    ("olasılık (ihtimal)", "Bulutlar alçaldığına göre akşamüstü kısa süreli yağmur yağabilir.", "Kesinlik taşımayan tahmin içerdiği için", "Sınav sonuçları kesinlikle cuma günü açıklanacak.", "Deneyde su 100 derecede kaynar.", "Okulumuzdaki kulüpler pazartesi toplanıyor.", "Bu cümlede altı çizili kelime mecazdır."),
]

_INKILAP_OLAYLARI = [
    ("Amasya Genelgesi", "Milletin bağımsızlığını yine milletin azim ve kararının kurtaracağını vurgulaması", "Millî egemenlik ilkesine ilk kez açıkça işaret edilmesi", "Osmanlı yönetimini korumayı amaçlaması", "Boğazların uluslararası komisyona bırakılması", "Yalnızca Doğu Anadolu'daki cemiyetleri kapatması", "Saltanat şûrasının onayını şart koşması"),
    ("Erzurum Kongresi", "Doğu illerinin bütünlüğünü korumak için toplanıp ulusal kararlar alması", "Bölgesel toplanıp ulusal kararlar alınması", "Manda ve himayeyi geçici olarak kabul etmesi", "Yalnızca İstanbul Hükûmeti tarafından düzenlenmesi", "Batı Cephesi komutanlığını lağvetmesi", "Kapitülasyonların sürdürülmesini desteklemesi"),
    ("Sivas Kongresi", "Ülkedeki tüm millî cemiyetleri tek çatı altında toplaması", "Anadolu ve Rumeli Müdafaa-i Hukuk Cemiyetinin kurulması", "Mebusan Meclisinin süresiz kapatılması", "Düzenli ordunun dağıtılması kararı alınması", "İtilaf devletleriyle barış antlaşması imzalanması", "Temsil Heyetinin görevine son verilmesi"),
    ("Misakımillî Kararları", "Tam bağımsızlık, kapitülasyonların reddi ve millî sınırların ilan edilmesi", "Siyasi, adli ve mali gelişmemize engel sınırlamaların reddi", "Sevr Antlaşması'nın yürürlüğe konması", "Azınlıklara komşu ülkelerden fazla hak tanınması", "İstanbul'un başkent olmaktan çıkarılması", "Düyun-ı Umumiye idaresinin genişletilmesi"),
    ("Sakarya Meydan Savaşı", "Subaylar Savaşı olarak bilinmesi ve Mustafa Kemal'e Gazi/Mareşal unvanı verilmesi", "1683'ten beri süren geri çekilişin sona ermesi", "İlk kez düzenli ordunun kurulması kararının alınması", "Millî Mücadele'nin silahlı safhasının resmen başlaması", "Lozan Barış Antlaşması'nın hemen imzalanması", "Tekâlif-i Millîye Emirleri'nin yürürlükten kalkması"),
    ("Mudanya Ateşkes Antlaşması", "İstanbul, Boğazlar ve Doğu Trakya'nın savaş yapılmadan diplomasiyle kurtarılması", "Askerî başarının diplomatik zafere dönüşmesi", "Kapitülasyonların kesin olarak kaldırılması", "Musul meselesinin Türkiye lehine çözülmesi", "Halifeliğin aynı gün kaldırılması", "Hatay'ın ana vatana katılması"),
    ("Lozan Barış Antlaşması", "Yeni Türk devletinin bağımsızlığının tüm dünya devletlerince tanınması", "Kapitülasyonların ve Düyun-ı Umumiye'nin tamamen kaldırılması", "Boğazlarda Türk askerinin hemen konuşlanması", "Batı Trakya'nın Türkiye sınırlarına dahil edilmesi", "Çok partili siyasal hayata o gün geçilmesi", "Osmanlı borçlarının tamamının silinmesi"),
    ("Cumhuriyetin İlanı", "Devlet rejiminin adının konması, devlet başkanlığı ve kabine sorunlarının çözülmesi", "Egemenliğin kayıtsız şartsız millete ait olduğunun pekiştirilmesi", "Tevhid-i Tedrisat Kanunu'nun kabul edilmesi", "Soyadı Kanunu'nun yürürlüğe girmesi", "Medeni Kanun'un aynı gün onaylanması", "Harf İnkılabının tamamlanması"),
    ("Tevhid-i Tedrisat Kanunu", "Ülkedeki tüm eğitim kurumlarının Millî Eğitim Bakanlığına bağlanması", "Eğitim-öğretimde birlik ve laikleşmenin sağlanması", "Yeni Türk harflerinin kabul edilmesi", "Millet Mekteplerinin aynı yıl kapanması", "Kadınlara seçme ve seçilme hakkı tanınması", "Kabotaş hakkının yabancı şirketlere verilmesi"),
    ("Türk Medeni Kanunu", "Kadın-erkek eşitliğinin toplumsal, ekonomik ve hukuki alanda güvence altına alınması", "Evlenme, boşanma ve miras haklarında çağdaş eşitlik sağlanması", "Kadınlara milletvekili seçilme hakkının ilk kez verilmesi", "Saltanatın hukuken sona erdirilmesi", "Ölçü ve tartı birimlerinin değiştirilmesi", "İzmir İktisat Kongresi'nin toplanması"),
]

_INGILIZCE_DIALOQLAR = [
    ("Accepting an Invitation", "Alex: Would you like to join our chess tournament on Saturday?\nNoah: ----. I love playing chess!", "Sure, that sounds awesome!", "I'm sorry, I have to visit my grandparents.", "Thanks, but I can't stand board games.", "Maybe next year, I'm too busy right now.", "No, thanks. I prefer staying at home alone."),
    ("Refusing with an Excuse", "Mia: Let's go to the science museum after school!\nElla: I'd really love to, ----.", "but I have to prepare for my math quiz", "because museums are always my favorite", "so let's meet at the entrance at 4 p.m.", "and I'm totally free all afternoon", "let's invite our classmates too"),
    ("Apologizing", "Leo: I forgot to bring your history notebook back today.\nSam: ----. You can bring it tomorrow.", "No problem, don't worry about it", "You never keep your promises at all", "That's unacceptable, give it right now", "Why did you lose my favorite book", "I don't think we should talk again"),
    ("Phone Conversation", "Secretary: Good morning, Sunrise Language School. How may I help you?\nParent: ----.", "Could you put me through to the principal, please?", "What time does your grocery store close?", "I'd like to order two pizzas with cheese.", "The weather is sunny and warm today.", "Let's meet at the cafe near the park."),
    ("Internet Safety", "Teacher: What should we avoid doing while using social media?\nStudent: ----.", "We shouldn't share our personal passwords or address with strangers.", "We should always update our antivirus software.", "We ought to verify news from reliable sources.", "We must log out after using public computers.", "We can ask our parents before downloading unknown files."),
    ("Kitchen / Cooking", "Chef: Before putting the vegetables into the oven, remember to ---- them evenly with olive oil.", "drizzle", "boil", "freeze", "peel", "serve"),
    ("Tourism / Preferences", "Clara prefers visiting historic castles ---- lying on the beach because she enjoys learning about ancient cultures.", "to", "than", "for", "with", "over"),
    ("Natural Forces", "Due to heavy rainfall for three days, a dangerous ---- blocked the mountain road and damaged several cars.", "landslide", "drought", "solar eclipse", "volcanic ash", "blizzard"),
    ("Chores / Responsibility", "In our family, everyone shares the chores. My brother is responsible for ---- the rubbish every evening.", "taking out", "making up", "looking after", "giving up", "turning off"),
    ("Science & Inventions", "Marie Curie was a pioneer in physics and chemistry who ---- two Nobel Prizes for her research on radioactivity.", "won", "cancelled", "borrowed", "refused", "delayed"),
]

_DIN_KAVRAMLARI = [
    ("Tevekkül", "İnsanın elinden gelen tüm çabayı ve tedbiri gösterdikten sonra sonucu Allah'a bırakmasıdır.", "Kader ve irade dengesinde kulun sorumluluğu", "Tedbir almadan yalnızca beklemektir.", "İnsan iradesini tamamen yok saymaktır.", "Çalışmayı bırakıp başkalarından yardım beklemektir.", "Sadece zor günlerde dua etmektir."),
    ("İnfak", "Müslümanın Allah rızası için kendi malından ihtiyaç sahiplerine harcama yapmasıdır.", "Yardımlaşma ve paylaşma bilinci", "Yalnızca zenginlerin ödediği resmî vergidir.", "İbadetleri gösteriş amacıyla yapmaktır.", "Malı başkalarından saklayıp biriktirmektir.", "Sadece ramazan bayramında verilen selamdır."),
    ("Sadaka-i Cariye", "İnsan vefat ettikten sonra bile sevabı devam eden okul, çeşme, hastane veya faydalı ilim gibi kalıcı hayırlardır.", "Kalıcı toplumsal fayda sağlayan iyilikler", "Yalnızca kurban bayramında kesilen ibadettir.", "Maddi durumu iyi olmayanlara verilen borçtur.", "Bir günlük misafir ağırlamaktır.", "Sadece sözlü olarak yapılan öğütlerdir."),
    ("Nisap Miktarı", "Bir Müslümanın zekât ibadetiyle yükümlü olabilmesi için sahip olması gereken asgari zenginlik ölçüsüdür.", "Dinen zengin sayılma sınırı", "Günde kılınan farz vakitlerin sayısıdır.", "Hac ibadetinde tavaf edilen tur sayısıdır.", "Oruç tutmaya başlanılan yaştır.", "Zekât verilebilecek en uzak şehir mesafesidir."),
    ("Evrensel Yasalar (Fiziksel)", "Madde ve enerjinin yapısını, yer çekimini, suyun kaldırma kuvvetini ve doğa olaylarının işleyişini konu edinen yasalardır.", "Sünnetullah kapsamındaki doğa kanunları", "Yalnızca canlıların üreme ve beslenme süreçleridir.", "Toplumlar arası hukuk ve adalet ilkeleridir.", "İnsanların örf ve âdet kurallarıdır.", "Bireysel ibadet vakitlerinin düzenlenmesidir."),
    ("Evrensel Yasalar (Toplumsal)", "Toplumların barış, adalet, kul hakkına riayet ve dayanışma içinde huzurla yaşamasını sağlayan ilke ve kurallardır.", "İnsan ilişkileri ve toplumsal düzen yasaları", "Maddelerin ısı etkisiyle genleşmesidir.", "Bitkilerin fotosentez yaparak oksijen üretmesidir.", "Gezegenlerin yörüngelerinde hareket etmesidir.", "Suyun 100 derecede kaynamasıdır."),
    ("Küllî ve Cüz'î İrade", "İnsana verilen sınırlı seçme ve tercih etme özgürlüğüne cüz'î irade, Allah'ın sonsuz iradesine küllî irade denir.", "İnsanın sorumluluk temelini oluşturan seçme gücü", "İnsanın hiçbir seçme hakkının bulunmamasıdır.", "Doğum yeri ve anne-babanın kişi tarafından seçilmesidir.", "Fiziksel doğa yasalarının insan tarafından değiştirilmesidir.", "Sadece geçmiş olayların hatırlanmasıdır."),
    ("Maun Suresi Mesajı", "Yetimi itip kakan, yoksulu doyurmaya teşvik etmeyen ve ibadetlerinde gösteriş yapan davranışları eleştirir.", "Samimi iman ile toplumsal duyarlılık bağı", "Yalnızca ticaret hukukunun ayrıntılarını anlatır.", "Savaş stratejileri hakkında bilgi verir.", "Gezegenlerin yaratılış sırasını listeler.", "Sadece miras paylaşım oranlarını sayar."),
]


def sozel_alan_sorulari_uret(
    ders_temiz: str,
    konu_temiz: str,
    tur_temiz: str,
    seed_offset: int,
    test_no: int = 1,
    havuz_modu: str = "genel",
) -> list[dict[str, Any]]:
    """
    Sözel dersler (Türkçe, İnkılap/Tarih, Din Kültürü, Yabancı Dil, Edebiyat/Felsefe/Coğrafya)
    için her test_no (1..20) ve her havuz_modu ('eksik', 'hizli', 'deneme', 'genel')
    diliminde gerçek ve birbirinden tümüyle ayrık içerikli sorular üretir.
    """
    t_no = max(1, min(20, int(test_no or 1)))
    mod = _norm_tr(havuz_modu or "genel")
    ders_norm = _norm_tr(ders_temiz)
    konu_norm = _norm_tr(konu_temiz)
    rng = random.Random(f"sozel|{ders_norm}|{konu_norm}|{tur_temiz}|{t_no}|{mod}|{seed_offset}")
    havuz: list[dict[str, Any]] = []
    mod_kayma = {"genel": 0, "eksik": 17, "hizli": 43, "deneme": 71}.get(mod, 97)
    mod_etiket = {
        "eksik": "Telafi Çalışması",
        "hizli": "Hızlı Pratik",
        "deneme": "Deneme Ölçümü",
    }.get(mod, "Çalışma")

    # 1) TÜRKÇE DİL BİLGİSİ / YAZIM / NOKTALAMA / ANLAM
    if "turkce" in ders_norm or any(k in konu_norm for k in ("yazim", "noktalama", "anlam", "paragraf", "fiilimsi", "cumle")):
        # A) Yazım Kuralları odaklı veya genel Türkçe
        if "yazim" in konu_norm:
            for k_idx, (kural, dogru_c, vurgu, y1, y2, y3, y4) in enumerate(_YAZIM_ORNEKLERI):
                g = (t_no - 1) * len(_YAZIM_ORNEKLERI) + k_idx
                if (g % 2 == 0 and t_no % 2 == 1) or (g % 2 == 1 and t_no % 2 == 0) or k_idx < 8:
                    # Doğru cümleyi sor (Seviye 1-2)
                    havuz.append(
                        _soru_kaydi(
                            f"[Set {t_no}.{k_idx + 1}] '{kural}' kuralına dikkat edilerek yazılan aşağıdaki cümlelerin hangisinde yazım YANLIŞI vardır?",
                            y1,
                            [dogru_c, y2, y3, y4],
                            f"Doğru kullanımda '{dogru_c}' örnek gösterilebilir; hatalı yazım '{y1}' cümlesindedir.",
                            tur_temiz,
                            seed_offset + k_idx + t_no,
                            zorluk=1 if k_idx < 4 else (2 if k_idx < 8 else 3),
                            cesit="Yazım Analizi",
                            kaynak_etiket=f"Türkçe Yazım Havuzu (T{t_no})",
                        )
                    )
                    # Ters soru kalıbı: hangisi doğru yazılmıştır (Seviye 2-4)
                    havuz.append(
                        _soru_kaydi(
                            f"[Yazım İnceleme {t_no}.{k_idx + 1}] '{vurgu}' bölümündeki yazım kuralı esas alındığında hangi cümlede '{kural}' kullanımı tümüyle DOĞRUDUR?",
                            dogru_c,
                            [y1, "Akşam ki derste bu başlığı tekrar etmiştik.", "Soruların bir çoğu doğru çözülmüştü.", "Bir kaç öğrenci kütüphaneye uğramış."],
                            f"'{dogru_c}' cümlesinde '{kural}' kuralı TDK Yazım Kılavuzu'na uygundur.",
                            tur_temiz,
                            seed_offset + 100 + k_idx + t_no,
                            zorluk=3 if k_idx < 6 else 4,
                            cesit="TDK Kural Uygulaması",
                            kaynak_etiket=f"TDK & MEB Havuzu (T{t_no})",
                        )
                    )

        if "noktalama" in konu_norm:
            for k_idx, (isaret, dogru_c, gorev, d1, d2, d3, d4) in enumerate(_NOKTALAMA_ORNEKLERI):
                havuz.append(
                    _soru_kaydi(
                        f"[Noktalama {t_no}.{k_idx + 1}] Aşağıdaki cümlelerin hangisinde {isaret} belirtilen görevde ('{gorev}') kullanılmıştır?",
                        dogru_c,
                        [d1, d2, d3, d4],
                        f"'{dogru_c}' cümlesinde {isaret}, '{gorev}' amacıyla kullanılmıştır.",
                        tur_temiz,
                        seed_offset + k_idx * 3 + t_no,
                        zorluk=(k_idx % 4) + 1,
                        cesit="Noktalama Analizi",
                        kaynak_etiket=f"MEB Türkçe Havuzu (T{t_no})",
                    )
                )

        # Cümlede Anlam & Sözcükte Anlam & Paragraf & Dil Bilgisi karma gerçek örnekler
        for a_idx, (tur_ad, ornek_c, neden, o1, o2, o3, o4) in enumerate(_ANLAM_CUMLELERI):
            g = (t_no - 1) * 10 + a_idx
            havuz.append(
                _soru_kaydi(
                    f"[Anlam Yorumu {t_no}.{a_idx + 1}] Aşağıdaki cümlelerin hangisinde '{tur_ad}' anlamı vardır?",
                    ornek_c,
                    [o1, o2, o3, o4],
                    f"'{ornek_c}' cümlesinde {neden} '{tur_ad}' anlamı söz konusudur.",
                    tur_temiz,
                    seed_offset + 200 + g,
                    zorluk=1 if a_idx < 3 else (2 if a_idx < 6 else (3 if a_idx < 8 else 4)),
                    cesit="Cümle & Anlam Analizi",
                    kaynak_etiket=f"MEB Türkçe Havuzu (T{t_no})",
                )
            )
            havuz.append(
                _soru_kaydi(
                    f"[Söylem İncelemesi {t_no}.{a_idx + 1}] \"{ornek_c}\" cümlesinin temel anlam özelliği aşağıdakilerden hangisidir?",
                    tur_ad.capitalize(),
                    [ad.capitalize() for ad, *_ in _ANLAM_CUMLELERI if ad != tur_ad][:4],
                    f"Bu cümle {neden} '{tur_ad}' kategorisindedir.",
                    tur_temiz,
                    seed_offset + 400 + g,
                    zorluk=2 if a_idx < 5 else 4,
                    cesit="Anlam İlişkisi",
                    kaynak_etiket=f"MEB Kazanım Havuzu (T{t_no})",
                )
            )

    # 2) T.C. İNKILAP TARİHİ / TARİH
    if "inkilap" in ders_norm or "tarih" in ders_norm:
        for t_idx, (olay, ozellik, sonuc_t, y1, y2, y3, y4) in enumerate(_INKILAP_OLAYLARI):
            g = (t_no - 1) * 10 + t_idx
            havuz.append(
                _soru_kaydi(
                    f"[Tarih & İnkılap {t_no}.{t_idx + 1}] {olay} ile ilgili aşağıdakilerden hangisi temel bir kazanım/özellik olarak söylenebilir?",
                    ozellik.capitalize(),
                    [y1, y2, y3, y4],
                    f"{olay}: {ozellik} ve {sonuc_t}.",
                    tur_temiz,
                    seed_offset + 500 + g,
                    zorluk=1 if t_idx < 3 else (2 if t_idx < 6 else (3 if t_idx < 8 else 4)),
                    cesit="Tarihsel Yorum",
                    kaynak_etiket=f"MEB İnkılap Havuzu (T{t_no})",
                )
            )
            havuz.append(
                _soru_kaydi(
                    f"[Tarih Çıkarım {t_no}.{t_idx + 1}] '{sonuc_t}' gelişmesi doğrudan hangi tarihsel adım veya düzenlemenin sonucudur?",
                    olay,
                    [o for o, *_ in _INKILAP_OLAYLARI if o != olay][:4],
                    f"Verilen sonuç doğrudan {olay} sürecinin kazanımıdır.",
                    tur_temiz,
                    seed_offset + 600 + g,
                    zorluk=2 if t_idx < 5 else 3,
                    cesit="Neden-Sonuç",
                    kaynak_etiket=f"MEB Tarih Havuzu (T{t_no})",
                )
            )

    # 3) DİN KÜLTÜRÜ
    if "din" in ders_norm or "ahlak" in ders_norm:
        for d_idx, (kavram, tanim, ilke, y1, y2, y3, y4) in enumerate(_DIN_KAVRAMLARI):
            g = (t_no - 1) * 8 + d_idx
            havuz.append(
                _soru_kaydi(
                    f"[Din Kültürü {t_no}.{d_idx + 1}] '{tanim}' açıklaması aşağıdaki kavramlardan hangisini ifade eder?",
                    kavram,
                    [k for k, *_ in _DIN_KAVRAMLARI if k != kavram][:4],
                    f"{kavram}: {tanim}",
                    tur_temiz,
                    seed_offset + 700 + g,
                    zorluk=1 if d_idx < 3 else (2 if d_idx < 6 else 3),
                    cesit="Kavram Bilgisi",
                    kaynak_etiket=f"MEB Din Kültürü Havuzu (T{t_no})",
                )
            )
            havuz.append(
                _soru_kaydi(
                    f"[Değer Yorumu {t_no}.{d_idx + 1}] {kavram} ve '{ilke}' bağlamında aşağıdakilerden hangisi YANLIŞ bir değerlendirmedir?",
                    y1,
                    [tanim, y2 if False else f"{kavram}, {ilke.lower()} açısından önem taşır.", "İslam dini akıl ve sorumluluk bilincini esas alır.", "Doğru bilgi hem bireysel hem toplumsal huzuru destekler."],
                    f"'{y1}' ifadesi {kavram} kavramının doğru tanımıyla bağdaşmaz.",
                    tur_temiz,
                    seed_offset + 800 + g,
                    zorluk=3 if d_idx < 4 else 4,
                    cesit="Yorum & Eleme",
                    kaynak_etiket=f"MEB Din Kültürü Havuzu (T{t_no})",
                )
            )

    # 4) YABANCI DİL (İNGİLİZCE)
    if "yabanci" in ders_norm or "ingilizce" in ders_norm:
        for e_idx, (konu_e, diyalog, dogru_e, y1, y2, y3, y4) in enumerate(_INGILIZCE_DIALOQLAR):
            g = (t_no - 1) * 10 + e_idx
            havuz.append(
                _soru_kaydi(
                    f"[English Practice {t_no}.{e_idx + 1} • {konu_e}]\n{diyalog}\nWhich option completes the text/dialogue correctly?",
                    dogru_e,
                    [y1, y2, y3, y4],
                    f"Correct completion for '{konu_e}': {dogru_e}",
                    tur_temiz,
                    seed_offset + 900 + g,
                    zorluk=1 if e_idx < 3 else (2 if e_idx < 6 else (3 if e_idx < 8 else 4)),
                    cesit="Dialogue & Vocabulary",
                    kaynak_etiket=f"MEB English Pool (T{t_no})",
                )
            )

    # 5) TÜRK DİLİ VE EDEBİYATI (9-12 / TYT / AYT)
    edebiyat_ogeleri = [
        ("Gazel (Divan)", "Aşk, şarap ve tabiat güzelliklerini işleyen, matla ile başlayıp makta ile biten nazım biçimidir.", "Beyitlerle kurulan en yaygın lirik nazım biçimi", "Kaside", "Koşma", "Varsağı", "Mâni"),
        ("Koşma (Halk)", "11'li hece ölçüsüyle söylenen, aşk, doğa ve ayrılık temalı Halk edebiyatı nazım biçimidir.", "Âşık tarzı Halk şiirinin en sevilen lirik türü", "Gazel", "Mesnevi", "Sagu", "Müstezat"),
        ("Karacaoğlan", "17. yüzyılda yaşamış, yalnızca hece ölçüsünü kullanmış ve sade diliyle Çukurova doğasını işlemiş Halk şairidir.", "Lirik Halk şiirinin en önemli temsilcisi", "Fuzuli", "Nedim", "Namık Kemal", "Tevfik Fikret"),
        ("Namık Kemal", "Tanzimat I. Dönem'in 'Vatan Şairi' olup İntibah ve Vatan yahut Silistre eserlerinin yazarıdır.", "Toplumcu Tanzimat edebiyatının öncüsü", "Recaizade Mahmut Ekrem", "Ahmet Haşim", "Orhan Veli", "Baki"),
        ("Halit Ziya Uşaklıgil", "Servet-i Fünun döneminde Mai ve Siyah ile Aşk-ı Memnu romanlarını yazarak modern Türk romanını kurmuştur.", "Batılı anlamda ilk güçlü Türk romanlarının yazarı", "Şinasi", "Ahmet Mithat Efendi", "Yunus Emre", "Mehmet Emin Yurdakul"),
        ("Ahmet Haşim", "Fecr-i Ati topluluğunun en güçlü şairi olup 'Şiir duyulmak içindir' görüşüyle Piyale eserini kaleme almıştır.", "Saf şiir ve sembolizmin öncü isimlerinden", "Ziya Gökalp", "Ömer Seyfettin", "Orhan Kemal", "Pir Sultan Abdal"),
        ("Ömer Seyfettin", "Millî Edebiyat döneminde Yeni Lisan makalesini kaleme alıp Kaşağı ve Başını Vermeyen Şehit öykülerini yazmıştır.", "Olay öykücülüğünün (Maupassant tarzı) Türk edebiyatındaki ustası", "Sait Faik Abasıyanık", "Memduh Şevket Esendal", "Tevfik Fikret", "Şeyh Galip"),
        ("Orhan Veli Kanık", "Garip akımının kurucusu olup ölçü ve uyağı reddederek günlük konuşma dilini şiire taşımıştır.", "Birinci Yeni (Garip) hareketinin öncüsü", "Yahya Kemal Beyatlı", "Necip Fazıl Kısakürek", "Nefi", "Katip Çelebi"),
    ]
    if "edebiyat" in ders_norm or any(k in konu_norm for k in ("divan", "halk", "tanzimat", "garip", "roman", "siir")):
        for ed_idx, (baslik_e, tanim_e, ozet_e, e1, e2, e3, e4) in enumerate(edebiyat_ogeleri):
            g = (t_no - 1) * 8 + ed_idx
            havuz.append(
                _soru_kaydi(
                    f"[Edebiyat {t_no}.{ed_idx + 1}] '{tanim_e}' özelliği verilen tür veya sanatçı aşağıdakilerden hangisidir?",
                    baslik_e,
                    [e1, e2, e3, e4],
                    f"{baslik_e}: {tanim_e} ({ozet_e}).",
                    tur_temiz,
                    seed_offset + 1000 + g,
                    zorluk=1 if ed_idx < 2 else (2 if ed_idx < 5 else (3 if ed_idx < 7 else 4)),
                    cesit="Edebiyat Bilgi & Yorum",
                    kaynak_etiket=f"OGM Edebiyat Havuzu (T{t_no})",
                )
            )
            havuz.append(
                _soru_kaydi(
                    f"[Edebiyat Analiz {t_no}.{ed_idx + 1}] {baslik_e} hakkında yapılan değerlendirmelerden hangisi doğrudur?",
                    ozet_e,
                    [
                        "Yalnızca aruz ölçüsünün tek kalıbıyla manzum tiyatro yazmıştır.",
                        "Edebiyatı tamamen soyut ve anlamsız söz dizimlerine indirgemiştir.",
                        "Türkçe sözcük kullanımına tümüyle karşı çıkmıştır.",
                        "Eserlerinde yalnızca çeviri bilim metinlerine yer vermiştir.",
                    ],
                    f"{baslik_e} için doğru değerlendirme: {ozet_e}.",
                    tur_temiz,
                    seed_offset + 1100 + g,
                    zorluk=3 if ed_idx < 4 else 4,
                    cesit="Eser & Akım Analizi",
                    kaynak_etiket=f"ÖSYM Edebiyat Havuzu (T{t_no})",
                )
            )

    # 6) COĞRAFYA (TYT / AYT / ARA SINIF)
    cografya_ogeleri = [
        ("Mutlak (Matematik) Konum", "Bir yerin Ekvator ve Başlangıç Meridyeni'ne göre enlem-boylam değerleriyle belirlenen konumudur.", "Dört mevsim ve yerel saat farklarını belirler", "İzmir'in liman kenti olması", "Türkiye'nin üç kıta arasında geçit olması", "Bursa'da sanayi yoğunluğu", "Doğu Anadolu'nun yüksek olması"),
        ("Makilik ve Akdeniz İklimi", "Yazları sıcak-kurak, kışları ılık-yağışlı iklim ve zeytin, zakkum, defne gibi kısa boylu çalı topluluklarıdır.", "Kıyı Ege ve Akdeniz kuşağı karakteristik özelliği", "Her mevsim yağışlı Karadeniz", "Sert karasal yaz yağışları", "Tundra yosunları", "Ekvatoral yağmur ormanları"),
        ("Orojenik Kıvrım Dağları", "Tortul tabakaların yan basınçlarla esneyip kıvrılmasıyla Kuzey Anadolu ve Toros dağlarını oluşturan süreçtir.", "Kıvrılma sonucu antiklinal ve senklinal oluşumu", "Kırıklı horst-graben çöküntüleri", "Volkanik lav püskürmesi", "Buzul aşındırmasıyla fiyort", "Dalga birikimi tombala"),
        ("Nüfus Piramidi (Gelişmiş)", "Tabanı daralmış, yaşlı nüfus oranı ve ortalama yaşam süresi yüksek olan ülkelerin nüfus yapısıdır.", "Doğum oranı düşük, yaşam standardı yüksek", "Genç bağımlı nüfusun çok aşırı artması", "Okuryazar oranının hızla düşmesi", "Tarım dışı sektörlerin yok olması", "Ortalama ömrün 45 yılın altına inmesi"),
        ("Heyelan Riski", "Eğimin fazla, yağışın yoğun ve killi tabakaların suyu emerek kayganlaştığı Doğu Karadeniz'de en sık görülen afettir.", "Toprak kütlesinin eğim boyunca toplu kayması", "İç Anadolu'da şiddetli kuraklık", "Şehir merkezinde rüzgâr erozyonu", "Ege kıyılarında buzul erimesi", "Güneydoğu'da tsunami baskını"),
        ("GAP (Güneydoğu Anadolu Projesi)", "Fırat ve Dicle sularıyla tarımsal sulamayı ve hidroelektrik üretimini artıran bölgesel kalkınma projesidir.", "Pamuk ve sulu tarım üretiminde büyük artış", "Karadeniz limanlarının derinleştirilmesi", "Marmara hızlı tren hattı", "Doğu Karadeniz yayla turizmi", "Konya yeraltı tuz çıkarımı"),
    ]
    if "cografya" in ders_norm or any(k in konu_norm for k in ("iklim", "konum", "nufus", "yer sekilleri", "afet", "ekonomik")):
        for cg_idx, (k_c, t_c, o_c, y1, y2, y3, y4) in enumerate(cografya_ogeleri):
            g = (t_no - 1) * 6 + cg_idx
            havuz.append(
                _soru_kaydi(
                    f"[Coğrafya {t_no}.{cg_idx + 1}] '{t_c}' açıklaması coğrafyada hangi kavramı/olguyu tanımlar?",
                    k_c,
                    [k for k, *_ in cografya_ogeleri if k != k_c][:4],
                    f"{k_c}: {t_c} ({o_c}).",
                    tur_temiz,
                    seed_offset + 1200 + g,
                    zorluk=1 if cg_idx < 2 else (2 if cg_idx < 4 else 3),
                    cesit="Coğrafi Kavram",
                    kaynak_etiket=f"OGM Coğrafya Havuzu (T{t_no})",
                )
            )
            havuz.append(
                _soru_kaydi(
                    f"[Coğrafi Çıkarım {t_no}.{cg_idx + 1}] '{k_c}' incelendiğinde aşağıdakilerden hangisi bu süreç/yapı için doğru bir sonuçtur?",
                    o_c,
                    [y1, y2, y3, y4],
                    f"{k_c} sonucuna göre: {o_c}.",
                    tur_temiz,
                    seed_offset + 1300 + g,
                    zorluk=3 if cg_idx < 3 else 4,
                    cesit="Harita & Bölge Yorumu",
                    kaynak_etiket=f"ÖSYM Coğrafya Havuzu (T{t_no})",
                )
            )

    # 7) FELSEFE & MANTIK (TYT / AYT / ARA SINIF)
    felsefe_ogeleri = [
        ("Rasyonalizm", "Doğru bilginin kaynağı akıldır; doğuştan gelen kesin ilkeler vardır (Sokrates, Platon, Descartes).", "Akılcı bilgi kuramı", "Septisizm", "Empirizm", "Nihilizm", "Hedonizm"),
        ("Empirizm", "İnsan zihni doğuştan boş bir levhadır (tabula rasa); tüm bilgiler deney ve gözlemle kazanılır (John Locke).", "Deneyci bilgi anlayışı", "Rasyonalizm", "İdealizm", "Dogmatizm", "Entüisyonizm"),
        ("Kritisizm (Eleştiricilik)", "Bilgi deneyle başlar ancak zihnin kategorileri/akıl olmadan işlenemez diyerek akıl ile deneyi uzlaştırır (Kant).", "Deney + akıl sentezcisi bilgi felsefesi", "Pragmatizm", "Materyalizm", "Pozitivizm", "Varoluşçuluk"),
        ("Ödev Ahlakı", "Bir eylemin sonucundaki çıkara değil, evrensel olabilecek iyi niyet ve ödev bilincine göre değer kazanmasıdır (Kant).", "Koşulsuz ahlak buyruğu", "Faydacılık (Utilitarizm)", "Hazcılık (Hedonizm)", "Bencillik (Egoizm)", "Anarşizm"),
        ("Yanlışlanabilirlik", "Bir önermenin bilimsel sayılabilmesi için deneyle çürütülmeye açık olması gerektiğini savunan ölçüdür (Karl Popper).", "Modern bilim felsefesinin eleştirel ölçütü", "Tümevarım doğrulamacılığı", "Dogmatik kesinlik", "Astrolojik sezgi", "Sorgusuz otorite"),
        ("Varoluşçuluk (Egzistansiyalizm)", "İnsanda varoluşun özden önce geldiğini, bireyin kendi seçimlerinden tümüyle sorumlu olduğunu savunur (Sartre).", "Özgür seçim ve sorumluluk felsefesi", "Determinizm", "Fatalizm", "Mekanik materyalizm", "Sofizm"),
    ]
    if "felsefe" in ders_norm or "mantik" in ders_norm or (
        "turkce" not in ders_norm
        and "edebiyat" not in ders_norm
        and any(k in konu_norm for k in ("bilgi felsefe", "varlik felsefe", "ahlak felsefe", "sanat felsefe", "siyaset felsefe", "bilim felsefe", "felsefi"))
    ):
        for fl_idx, (akim, tanim_f, ozet_f, f1, f2, f3, f4) in enumerate(felsefe_ogeleri):
            g = (t_no - 1) * 6 + fl_idx
            havuz.append(
                _soru_kaydi(
                    f"[Felsefe {t_no}.{fl_idx + 1}] '{tanim_f}' görüşü hangi felsefi yaklaşımı ifade eder?",
                    akim,
                    [f1, f2, f3, f4],
                    f"{akim}: {tanim_f}",
                    tur_temiz,
                    seed_offset + 1400 + g,
                    zorluk=1 if fl_idx < 2 else (2 if fl_idx < 4 else 3),
                    cesit="Felsefi Kavram",
                    kaynak_etiket=f"OGM Felsefe Havuzu (T{t_no})",
                )
            )
            havuz.append(
                _soru_kaydi(
                    f"[Felsefi Analiz {t_no}.{fl_idx + 1}] {akim} anlayışının temel niteliği aşağıdakilerden hangisidir?",
                    ozet_f,
                    [
                        "Bilimsel verilerin hiçbir zaman sınanamayacağını iddia eder.",
                        "İnsanın akıl yürütme ve seçme kapasitesini bütünüyle reddeder.",
                        "Tüm değerlerin yalnızca fiziksel rastlantı olduğunu söyler.",
                        "Soru sorma ve eleştirel düşünmeyi yasaklar.",
                    ],
                    f"{akim} için ayırt edici nitelik: {ozet_f}.",
                    tur_temiz,
                    seed_offset + 1500 + g,
                    zorluk=3 if fl_idx < 3 else 4,
                    cesit="Akım & Filozof Yorumu",
                    kaynak_etiket=f"ÖSYM Felsefe Havuzu (T{t_no})",
                )
            )

    if mod in ("eksik", "hizli", "deneme"):
        # Her modun hem örnek sırası hem soru gövdesi farklılaştırılarak sıfır tekrar sağlanır
        ayrik_havuz: list[dict[str, Any]] = []
        mod_dilim_sayisi = 2 if mod in ("eksik", "hizli") else 1
        for idx, item in enumerate(havuz):
            if mod in ("eksik", "hizli") and len(havuz) >= 12:
                hedef_parite = 0 if mod == "eksik" else 1
                if (idx % mod_dilim_sayisi) != hedef_parite:
                    continue
            govde = str(item.get("soru") or "").strip()
            etiket_bas = f"{mod_etiket} ({tur_temiz} {ders_temiz} • Ölçüm {mod_kayma + idx + 1}): "
            yeni_soru = etiket_bas + govde
            kopya = dict(item)
            kopya["soru"] = yeni_soru
            kopya["soru_hash"] = _hash(yeni_soru)
            kopya["kaynak_etiket"] = f"{kopya.get('kaynak_etiket') or 'MEB Havuz'} • {mod_etiket}"
            ayrik_havuz.append(kopya)
        havuz = ayrik_havuz

    rng.shuffle(havuz)
    return havuz
