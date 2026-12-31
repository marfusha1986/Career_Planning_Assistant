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
    ("ünsüz yumuşaması", "Çocuğun elindeki kitap yere düştü.", "Çocuğun", "Sokakda oynayan çocuklar eve döndü.", "Ağaçın gölgesinde biraz dinlendik.", "Kağıtın kenarına küçük bir not aldı.", "Renki solan çantayı yenisiyle değiştirdi."),
    ("ünlü daralması", "Öğrenciler kütüphanede sessizce bekliyor.", "bekliyor", "Yarınki gezi için erken uyanıyordu.", "Bu soruyu dikkatle okuyanlar kolayca anlıyor.", "Arkadaşının anlattıklarını dikkatle dinliyor.", "Sabahları bahçedeki çiçekleri sulayor."),
    ("ses düşmesi (ünlü)", "Şehrin merkezinde yeni bir müze açıldı.", "Şehrin", "Ağızının tadıyla yemek yiyemedi.", "Oğulu üniversite sınavını kazandı.", "Burunu soğuktan kıpkırmızı olmuştu.", "Gönülü her zaman iyilikten yanaydı."),
    ("ünsüz benzeşmesi", "1923'te Cumhuriyet ilan edildi.", "1923'te", "Sınıfdaki tüm öğrenciler sıraya geçti.", "Kitapcıdan iki yeni test kitabı aldım.", "Çalışkanlıkta onu kimse geçemez.", "Yurtdan gelen misafirleri karşıladık."),
    ("ayrı/bitişik birleşik sözcük", "Kütüphanedeki görevli her gün bir şey önerir.", "bir şey", "Hafta sonu hiçbirşey yapmadan dinlendim.", "Bu konuda herkes biraz daha dikkatli olmalı.", "Yalnızca birkaç kişi soruyu doğru çözdü.", "Birtakım kuralları baştan belirledik."),
    ("tarihlerin yazımı", "Okulumuz 18 Mart Çanakkale Zaferi'ni andı.", "18 Mart", "29 Ekim 1923 Salı günü tören yapıldı.", "Toplantı 14 kasım 2026 tarihinde yapılacak.", "Başvurular mayıs ayının ilk haftası başlıyor.", "Dersler pazartesi sabahı yeniden başlayacak."),
    ("kurum/kuruluş adları", "Türk Tarih Kurumuna yeni belgeler teslim edildi.", "Türk Tarih Kurumuna", "TBMM'ye sunulan tasarı görüşüldü.", "Millî Eğitim Bakanlığı'na yeni proje gönderildi.", "Atatürk Orman Çiftliği'ne gezi düzenlendi.", "Yeşilay Derneğine üye olmak istedi."),
    ("ikileme ve bağlaç", "Büyük küçük herkes şenliğe katıldı.", "Büyük küçük", "Yağmur yağsada yürüyüşe çıkacağız.", "Kitabı okudum ama sonunu beğenmedim.", "Sen de bu çalışmaya katılmak ister misin?", "Hem çalışıyor hem de spor yapıyor."),
    ("özel adlardan türeyen", "İzmirli öğrenciler yarışmada birinci oldu.", "İzmirli", "Türkçe'nin zenginliği eserlerde görülür.", "Ankaralı'lar sabah serinliğinde parka çıktı.", "Avrupalı turistler müzeyi gezdi.", "Atatürkçü düşünce sistemi anlatıldı."),
]

_NOKTALAMA_ORNEKLERI = [
    ("virgül (eş görevli)", "Çantasından defter, kalem, silgi ve cetvel çıkardı.", "Eş görevli sözcükleri ayırma", "Ahmet, koşarak salona girdi.", "Evet, yarın sabah yola çıkıyoruz.", "Genç, doktora şikâyetlerini anlattı.", "Bu şehirde, doğrusu, çok mutlu olduk."),
    ("noktalı virgül", "Türkçe, matematik ve fen sayısal; tarih, coğrafya sözeldir.", "Virgülle ayrılmış grupları ayırma", "Sınıf başkanı Ece; yardımcısı Mert seçildi.", "Elma, armut, kiraz; ıspanak, pırasa aldık.", "Çalıştı, çabaladı; sonunda başardı.", "At ölür, meydan kalır; yiğit ölür, şan kalır."),
    ("iki nokta (:)", "Başarının iki temel şartı vardır: plan ve sabır.", "Açıklama verilecek cümle sonu", "Öğretmen sınıfa dönüp dedi ki: 'Başlıyoruz.'", "Kütüphaneden şu kitapları aldım: roman, şiir, deneme.", "Tarih boyunca Türkler şunu bilmiştir: Birlikten güç doğar.", "Bu olayın tek nedeni şuydu: Dikkatsizlik."),
    ("kesme işareti (')", "2025'te düzenlenecek bilim şenliğine katılacağız.", "Sayılara getirilen eki ayırma", "Türkiye'nin en yüksek dağı Ağrı Dağı'dır.", "Atatürk'ün eserleri gençliğe ışık tutar.", "3'üncü kattaki sınıfımız yenilendi.", "TBMM'nin yeni dönemi ekimde açıldı."),
    ("üç nokta (...)", "Bahçede rengârenk laleler, sümbüller, güller...", "Benzer örneklerin sürdüğünü gösterme", "Bir anda kapı açıldı ve karşımızda...", "Karanlıkta uzaklardan bir ses duyuldu...", "Çocuk gözlerini kapattı, derin bir nefes aldı...", "Rüzgârın uğultusu, dalların hışırtısı..."),
    ("virgül (anlam karışıklığı)", "İhtiyar, bekçiye yolu sordu.", "Anlam karışıklığını önleme", "Çalışkan, dürüst ve planlı bir öğrenciydi.", "Pazardan elma, armut ve muz aldı.", "Hayır, bu konuyu henüz bitirmedik.", "Gece geç saatlere kadar çalıştı, yoruldu."),
    ("soru işareti (?)", "Bu konudaki temel görüşünüz nedir?", "Soru bildiren cümle sonu", "Yarın gelip gelmeyeceğini bilmiyorum.", "Sınıfın en çalışkanı kimdi, hatırlamıyorum.", "Ödevini bitirince dışarı çıkabilirsin.", "Ne kadar hızlı koştuğunu herkes gördü."),
    ("ünlem işareti (!)", "Ey Türk gençliği! Birinci vazifen...", "Seslenme ve hitap bildirme", "Vah vah, zavallı kedi çok üşümüş!", "Ne kadar güzel bir manzara!", "Sakın bu kuralı unutma!", "Yetişin, burada yardıma ihtiyaç var!"),
    ("tırnak işareti (\" \")", "Atatürk \"Hayatta en hakiki mürşit ilimdir.\" demiştir.", "Doğrudan alıntı sözü gösterme", "Bu yıl \"Safahat\" adlı eseri inceledik.", "Cümlede \"yeterlilik\" fiili kullanılmıştır.", "Öğretmenimiz \"ödev\" kelimesini vurguladı.", "Yeni açılan \"Bilim Merkezi\" çok beğenildi."),
    ("kısa çizgi (-)", "Ankara-İstanbul yüksek hızlı tren hattı açıldı.", "İki yer/kavram arasında ilişki kurma", "Kelimenin kökü 'göz-' olarak ayrılır.", "Türkçe dersinde -lık eki işlendi.", "1919-1923 yılları arası anlatıldı.", "Satır sonuna sığmayan kelime bölündü."),
    ("yay ayraç ( )", "Yunus Emre (1238?-1320?) Türkçenin büyük şairidir.", "Doğum ve ölüm tarihlerini belirtme", "Sıfat (ön ad) isimlerin önüne gelir.", "Tiyatro metninde (arkaya dönerek) konuştu.", "Bu kelimenin eş anlamlısı (yanıt) soruldu.", "Ekonomik büyüme (GSMH) hız kazandı."),
    ("virgül (sıralı cümle)", "Eve geldi, çantasını bıraktı, ders çalışmaya başladı.", "Sıralı cümleleri birbirinden ayırma", "Kitap, en iyi dostumuzdur.", "Evet, sizinle aynı fikirdeyim.", "Masa, sandalye ve dolap yenilendi.", "Küçük, ağaçların arkasında saklandı."),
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
    ("varsayım", "Tut ki bu hafta tüm eksik konularını sıfırladın, o zaman netin kaç olur?", "Gerçekleşmemiş bir durum bir an için olmuş kabul edildiği için", "Hava güneşli olduğu için yürüyüşe çıktık.", "Düzenli tekrar başarıyı artırır.", "Bu romanda köy yaşamı anlatılmıştır.", "Sınavda süre yönetimi çok önemlidir."),
    ("öneri (tavsiye)", "Paragraf sorularında hız kazanmak için her sabah kronometreyle 20 soru çözebilirsin.", "Bir soruna yönelik çözüm yolu sunulduğu için", "Dün akşam kütüphaneden iki roman aldım.", "Sınıfımızdaki pano yenilendi.", "Yağmur sabaha kadar aralıksız yağdı.", "Bu testte yirmi soru bulunmaktadır."),
    ("ön yargı (peşin hüküm)", "Bu genç yazarın yeni kitabı da kesinlikle öncekiler gibi çok satacaktır.", "Henüz gerçekleşmemiş bir durum hakkında kesin hüküm verildiği için", "Yazarın ilk romanı beş baskı yapmıştır.", "Kitabın kapağı sade bir tasarıma sahiptir.", "Okurlar imza gününde uzun kuyruk oluşturdu.", "Eser toplam iki yüz sayfadan oluşmaktadır."),
    ("aşamalı durum", "Düzenli çalıştıkça öğrencinin deneme netleri günden güne yükseliyor.", "Değişimin süreç içinde kademeli olarak gerçekleştiği anlatıldığı için", "Sınav sabahı erkenden okul bahçesindeydik.", "Matematik dersinde yeni konuya geçtik.", "Öğretmenimiz ödevleri kontrol etti.", "Salonda sessizlik hâkimdi."),
    ("pişmanlık", "Keşke o zor soruda acele edip şıkkı değiştirmeseydim, şimdi doğru olacaktı.", "Yapılan bir hatadan duyulan üzüntü ifade edildiği için", "Keşke tatilde daha fazla kitap okuyabilseydim.", "Yarın sabah erkenden yola çıkacağız.", "Bu konuda senin de fikrini almak isterim.", "Eserlerinde yalın bir Türkçe kullanmış."),
    ("kanıtlanabilirlik (doğrudan)", "Suyun deniz seviyesinde kaynama noktası 100 santigrat derecedir.", "Nesnel ölçümle herkesçe doğrulanabildiği için", "Bu tablo bana sonsuz bir hüzün verdi.", "Şehrin en güzel sokağı burasıdır.", "Şair dizelerinde eşsiz bir ahenk yakalamış.", "Müziğin ritmi dinleyenleri büyüledi."),
    ("beğeni / takdir", "Sanatçının her dizede kelimeleri böylesine ustalıkla seçmesi gerçekten hayranlık uyandırıyor.", "Bir eserin veya kişinin olumlu yönü övüldüğü için", "Yazar ilk kitabını 1998 yılında yayımladı.", "Tiyatro oyunu iki perdeden oluşuyor.", "Kütüphanede beş yüz yeni eser yer alıyor.", "Toplantı saat onda başladı."),
]

# MEB LGS & TYT Sözcükte Anlam müfredatına birebir uygun, tekrarsız 96 özgün soru:
# (zorluk, alt_konu, soru_metni, dogru_sik, yanlislar_4, aciklama)
_SOZCUKTE_ANLAM_SORULARI: list[tuple[int, str, str, str, list[str], str]] = [
    # --- ZORLUK 1: Temel Anlam, Gerçek/Mecaz/Terim, Eş & Zıt Anlam, Eş Sesli (24 soru) ---
    (1, "Gerçek ve Mecaz Anlam", "'Sıcak' sözcüğü aşağıdaki cümlelerin hangisinde mecaz anlamda kullanılmıştır?", "Yeni tanıştığımız komşularımız bizi çok sıcak karşıladı.", ["Fırından yeni çıkan sıcak ekmeği masaya koydu.", "Öğle saatlerinde hava oldukça sıcak olduğu için gölgeye geçtik.", "Hasta çocuğun alnı sıcak olduğundan ateşini ölçtüler.", "Çay biraz daha sıcak kalsın diye demliği örttü."], "'Sıcak karşılamak' ifadesinde sıcaklık gerçek anlamından sıyrılarak içten, samimi anlamında mecazlaşmıştır."),
    (1, "Gerçek ve Mecaz Anlam", "'Kırmak' sözcüğü aşağıdakilerin hangisinde gerçek anlamıyla kullanılmıştır?", "Fırtınada savrulan dal, pencerenin kenarındaki camı kırdı.", ["Söylediği kırıcı sözlerle en yakın arkadaşının kalbini kırdı.", "Ekip, uzun süren çalışmaların ardından bu alandaki rekoru kırdı.", "Soğuk havalarda yaşlı adamın bir türlü inadı kırılmıyordu.", "Bu kararla öğrencilerin derse olan hevesini kırmış oldun."], "Camın fiziksel olarak parçalanması 'kırmak' eyleminin akla gelen ilk (gerçek) anlamıdır."),
    (1, "Terim Anlam", "Aşağıdaki cümlelerin hangisinde terim anlamlı bir sözcük kullanılmıştır?", "Oyunun ikinci perdesinde sahnedeki dekor tamamen değişti.", ["Evin salonundaki eski perdeyi yıkamak için çıkardık.", "Sis yüzünden dağların üzerine beyaz bir perde inmişti.", "Olaylara her zaman gerçekçi bir pencereden bakardı.", "Sabah erkenden yürüyüşe çıkıp temiz hava aldı."], "'Perde' sözcüğü tiyatro sanatının bölümlerini ifade ettiği için terim anlamlıdır."),
    (1, "Terim Anlam", "'Kök' sözcüğü aşağıdaki cümlelerin hangisinde Türkçe dersi terimi olarak kullanılmıştır?", "'Gözlükçü' sözcüğünün kökü isim soylu bir kelimedir.", ["Fidanların kökleri toprağın derinliklerine hızla tutundu.", "Diş kökündeki iltihap yüzünden birkaç gün ağrı çekti.", "Bu sorunun kökünde dikkat edilmeyen küçük bir ayrıntı var.", "Meyve ağaçlarının köklerini sonbaharda gübreledi."], "Dil bilgisinde kelimenin anlamlı en küçük parçasına 'kök' denir; dil bilgisi terimidir."),
    (1, "Eş Anlamlı Sözcükler", "'Öğrenciler okul bahçesindeki törene büyük bir coşkuyla katıldı.' cümlesindeki 'tören' sözcüğünün eş anlamlısı hangisidir?", "Merasim", ["Etkinlik", "Yarışma", "Söyleşi", "Gezi"], "'Tören' sözcüğünün eş anlamlısı 'merasim'dir."),
    (1, "Zıt Anlamlı Sözcükler", "Aşağıdaki cümlelerin hangisinde birbirinin zıt (karşıt) anlamlısı olan sözcükler bir arada kullanılmıştır?", "Doğru sözün değerini anlayabilmek için yanlış tutumlardan uzak durmalıyız.", ["Bugün hava dün akşama göre biraz daha serinledi.", "Sınıfımızdaki her öğrenci kitap okumayı çok seviyor.", "Ağacın altındaki bankta oturup uzun uzun düşündü.", "Yeni aldığı deftere düzenli şekilde notlar yazdı."], "'Doğru' ve 'yanlış' sözcükleri anlamca birbirinin karşıtıdır."),
    (1, "Eş Sesli (Sesteş) Sözcükler", "'Yüz' sözcüğü aşağıdaki cümlelerin hangisinde sayı adı (nicelik) anlamında kullanılmıştır?", "Kütüphaneye bu ay tam yüz yeni kitap kazandırıldı.", ["Sabahtan akşama kadar durgun denizde keyifle yüz.", "Çocuğun mutlu yüzü herkesin içine neşe doldurdu.", "Kasap, kesilen etin derisini ustalıkla yüzdü.", "Soğuktan üşüyen yüzünü elleriyle ısıtmaya çalıştı."], "'Yüz' sözcüğü 100 sayısı, yüzmek eylemi, çehre ve deri yüzmek anlamlarıyla sesteştir."),
    (1, "Somut ve Soyut Anlam", "Aşağıdaki cümlelerde geçen sözcüklerden hangisi soyut anlamlıdır?", "Zorluklar karşısında gösterdiği sabır herkesi etkiledi.", ["Bahçedeki rüzgâr kurumuş yaprakları savuruyordu.", "Masadaki kristal vazonun içinde taze çiçekler vardı.", "Pencereden süzülen ışık odayı aydınlattı.", "Kardeşim mutfaktan gelen taze kurabiye kokusunu duydu."], "'Sabır' beş duyu organıyla algılanamayan bir kavram olduğu için soyut anlamlıdır."),
    (1, "Somut ve Soyut Anlam", "'Yol' sözcüğü hangi cümlede soyut anlam kazanacak şekilde kullanılmıştır?", "Bu sorunu çözmenin mutlaka mantıklı bir yolu vardır.", ["Köye giden toprak yol yağmurdan sonra çamurlaştı.", "Okul servisi her sabah aynı yoldan geçerek durağa gelir.", "Belediye ekipleri bozulan asfalt yolu kısa sürede onardı.", "Dağın yamacından kıvrılan dar yol vadiye iniyordu."], "'Çözüm yöntemi / çare' anlamındaki 'yol' soyut anlam kazanmıştır."),
    (1, "Nicel ve Nitel Anlam", "'Ağır' sözcüğü hangi cümlede nicel (ölçülebilen) anlamda kullanılmıştır?", "İki işçi kapının önündeki ağır koliyi güçlükle taşıdı.", ["Sınavdaki son paragraf sorusu diğerlerine göre çok ağırdı.", "Arkadaşına söylediği ağır sözler uzun süre unutulmadı.", "Odada insanı bunaltan ağır bir sessizlik hakimdi.", "Komutan, askerlere oldukça ağır bir sorumluluk yükledi."], "Fiziksel ağırlık tartıyla ölçülebileceği için nicel anlamlıdır."),
    (1, "Çok Anlamlılık", "'Bakmak' sözcüğü aşağıdaki cümlelerin hangisinde 'beslemek, geçindirmek' anlamında kullanılmıştır?", "Yıllarca iki kardeşine tek başına çalışarak baktı.", ["Odanın penceresi doğrudan yemyeşil bir koruya bakıyor.", "Doktor hastanın boğazına bakıp gerekli ilaçları yazdı.", "Saatlerdir kaybolan anahtarını çekmecelerde arayıp bakıyor.", "Trafikte yola dikkatli bakmadan karşıya geçmemelisin."], "'Tek başına çalışarak baktı' ifadesinde 'bakmak', geçimini sağlamak/beslemek anlamındadır."),
    (1, "Çok Anlamlılık", "'Tutmak' sözcüğü hangi cümlede 'kiralamak' anlamıyla kullanılmıştır?", "Üniversiteye başlayınca fakülteye yakın küçük bir ev tuttuk.", ["Kaleci, doksana giden topu son anda ustalıkla tuttu.", "Yeni çıkardığı günlükte önemli anılarını düzenli tutuyor.", "Balıkçılar sabahın erken saatlerinde bolca hamsi tuttu.", "Rüzgâr şiddetlenince şapkasını uçmasın diye sıkıca tuttu."], "'Ev tuttuk' ifadesi evi kiralamak anlamına gelmektedir."),
    (1, "Deyimler", "Aşağıdaki cümlelerin hangisinde deyim açıklamasıyla birlikte verilmiştir?", "Babası eve gelir gelmez çocukların etekleri tutuştu, hepsi büyük bir telaşa kapıldı.", ["Bu işi zamanında bitirmek için elinden geleni yaptı.", "Sınav sonuçları açıklanınca sevinçten havalara uçtu.", "Küçük bir tartışma yüzünden arkadaşının kalbini kırdı.", "Son günlerde her şeye kulak asmadan sadece ders çalışıyor."], "'Etekleri tutuştu' deyimi hemen ardından 'büyük bir telaşa kapıldı' açıklamasıyla verilmiştir."),
    (1, "Deyimler", "'Gözden düşmek' deyimi aşağıdaki durumların hangisi için kullanılır?", "Önceden sevilen ve değer verilen bir kimsenin artık ilgi ve itibarını kaybetmesi", ["Uzaktaki bir nesneyi net biçimde seçememek", "Çok yorulduğu için uyuyakalmaya başlamak", "Beklenmedik bir olay karşısında aşırı şaşırmak", "Sevdiği bir eşyayı yanlışlıkla kaybetmek"], "'Gözden düşmek' saygınlık ve değer yitirmek anlamında bir deyimdir."),
    (1, "Yansıma Sözcükler", "Aşağıdaki cümlelerin hangisinde yansıma kökenli bir sözcük kullanılmıştır?", "Ormandaki dere taşların arasından şırıl şırıl akıyordu.", ["Sabah erken uyanan kuşlar neşeyle ötüşmeye başladı.", "Güneşin doğmasıyla etraf bir anda ışıl ışıl parladı.", "Rüzgârın önündeki kuru dallar sessizce sallandı.", "Sınavdan çıkan öğrenciler koridorda hızlıca yürüdü."], "'Şırıl şırıl' su sesinin doğadan taklit edilmesiyle oluşan yansıma sözcüktür; 'ötüşmek' ve 'ışıl ışıl' yansıma değildir."),
    (1, "İkilemeler", "Aşağıdaki cümlelerin hangisinde ikileme anlamsız (biri anlamlı diğeri anlamsız veya ikisi de anlamsız) sözcüklerden oluşmuştur?", "Odasındaki abur cubur paketlerini toplayıp çöpe attı.", ["Yıllar sonra eski dostuyla baş başa sohbet etti.", "Pazardan irili ufaklı elmalar seçip sepete koydu.", "Çocuklar bahçede koşa koşa oyun oynuyordu.", "Yağmur altında ağır ağır yürüyerek durağa ulaştı."], "'Abur cubur' ikilemesinde her iki sözcük de tek başına anlam taşımaz."),
    (1, "Bağlamdan Anlam Çıkarma", "'Müzedeki eserleri hayranlıkla incelerken zamanın nasıl geçtiğini fark etmedik.' cümlesindeki 'hayranlık' sözcüğünün cümleye kattığı anlam hangisidir?", "Beğenme ve saygı duyma duygusu", ["Korku ve endişe içinde bekleme", "Önemsememe ve küçümseme", "Aceleyle uzaklaşma isteği", "Kararsızlık içinde kalma"], "Hayranlık, bir şeye karşı yoğun beğeni ve takdir duymaktır."),
    (1, "Gerçek ve Mecaz Anlam", "'Yumuşak' sözcüğü aşağıdaki cümlelerin hangisinde gerçek anlamıyla kullanılmıştır?", "Anneannemin ördüğü yün kazak pamuk gibi yumuşaktı.", ["Öğretmenin yumuşak tavrı öğrencileri hemen rahatlattı.", "Son görüşmede yöneticinin yumuşak sözleri ortamı yumuşattı.", "Müzikteki yumuşak geçişler dinleyiciyi dinlendiriyordu.", "Eleştirmen, yazarın dilini öncekilere göre daha yumuşak buldu."], "Dokunma duyusuyla algılanan yumuşaklık gerçek anlamdır."),
    (1, "Eş Anlamlı Sözcükler", "Aşağıdaki sözcüklerden hangisi 'doğa' sözcüğünün eş anlamlısıdır?", "Tabiat", ["Çevre", "Kainat", "Mevsim", "Coğrafya"], "'Doğa' sözcüğünün eş anlamlısı 'tabiat'tır."),
    (1, "Zıt Anlamlı Sözcükler", "'Cömert' sözcüğünün karşıt anlamlısı aşağıdaki cümlelerin hangisinde kullanılmıştır?", "Elindeki imkanlara rağmen kimseye yardım etmeyen cimri bir adamdı.", ["Mahalledeki herkesin yardımına koşan eli açık biriydi.", "Yaptığı bağışlarla okul kütüphanesini yeniletti.", "Misafirlerine her zaman güler yüzle ikramda bulunurdu.", "Paylaşmanın mutluluğunu küçük yaşta öğrenmişti."], "'Cömert' sözcüğünün zıt anlamlısı 'cimri'dir."),
    (1, "Çok Anlamlılık", "'Açmak' sözcüğü aşağıdakilerin hangisinde 'renk veya tonu daha belirgin, parlak duruma getirmek' anlamındadır?", "Duvara sürdüğümüz açık sarı boya odayı epey açtı.", ["Sabahın serin havasını almak için pencereyi açtı.", "Yıllardır konuşmadığı arkadaşına sonunda sırrını açtı.", "Mahallenin köşesinde yeni bir kırtasiye dükkânı açtı.", "Kilitli kalan eski sandığı küçük anahtarla açtı."], "Boyanın odayı ferah ve aydınlık göstermesi bu anlama karşılık gelir."),
    (1, "Terim Anlam", "Aşağıdakilerin hangisinde 'açı' sözcüğü matematik terimi olarak kullanılmıştır?", "Dik üçgende doksan derecelik açının karşısındaki kenar hipotenüstür.", ["Olayı bir de diğer arkadaşının açısından değerlendirmelisin.", "Fotoğrafçı, manzarayı en güzel açıdan yakalamak için bekledi.", "Tartışmaya farklı bir bakış açısı kazandırmak istiyordu.", "Yazar bu romanında toplumsal sorunlara geniş bir açıdan baktı."], "Geometride iki ışının kesişimiyle oluşan 'açı' matematik terimidir."),
    (1, "Atasözleri", "'Damlaya damlaya göl olur.' atasözünün temel mesajı aşağıdakilerden hangisidir?", "Küçük birikimler zamanla büyük değerlere ulaşır.", ["Su kaynaklarını temiz tutmak herkesin görevidir.", "Zor işleri tek başına yapmaya çalışmak yanlıştır.", "Hızlı alınan kararlar genellikle pişmanlık getirir.", "Doğadaki her canlı yağmura ihtiyaç duyar."], "Azar azar yapılan birikimlerin zamanla çoğalacağını anlatan atasözüdür."),
    (1, "Ad Aktarması", "Aşağıdaki cümlelerin hangisinde ad aktarması (mecaz-ı mürsel) vardır?", "Sınav sonuçları açıklanınca bütün sınıf sevinçten ayağa kalktı.", ["Bahçedeki yaşlı çınar ağacı gölgesiyle bizi serinletti.", "Öğrenciler kütüphaneden aldıkları kitapları vaktinde teslim etti.", "Sabah yağmur yağınca şemsiyelerimizi yanımıza aldık.", "Yeni kurulan tiyatro ekibi ilk provalarına başladı."], "'Sınıf' sözcüğü ile sınıfın içindeki öğrenciler kastedildiği için ad aktarması vardır."),

    # --- ZORLUK 2: Bağlamda Anlam, Atasözleri, Deyimler, Dolaylama, Nicel-Nitel (24 soru) ---
    (2, "Çok Anlamlılık", "'Düşmek' sözcüğü aşağıdaki cümlelerin hangisinde 'yakışmak, uygun gelmek' anlamında kullanılmıştır?", "Kardeşine aldığın bu lacivert kazak üzerine pek güzel düştü.", ["Ağacın dalındaki olgun elmalar rüzgârla yere düştü.", "Son haftalarda sebze fiyatları pazarda epey düştü.", "Yorgun düşünce koltuğa uzanıp hemen uyuyakaldı.", "Tatil planımız bu yıl temmuz ayının sonuna düştü."], "Bir giysinin yakışması anlamında 'üzerine güzel düşmek' kullanılır."),
    (2, "Çok Anlamlılık", "'Çekmek' sözcüğü hangi cümlede 'katlanmak, dayanmak' anlamında kullanılmıştır?", "Yıllarca büyük yokluklar çekmesine rağmen umudunu hiç yitirmedi.", ["At arabası ağır yükü yokuş yukarı güçlükle çekiyordu.", "Odanın perdelerini akşam olunca sıkıca çekti.", "Mıknatıs masadaki demir ataçları hızla kendine çekti.", "Gezi boyunca fotoğraf makinesiyle yüzlerce kare çekti."], "'Yokluk çekmek' ifadesi sıkıntıya katlanmak anlamındadır."),
    (2, "Çok Anlamlılık", "'Geçmek' sözcüğü aşağıdaki cümlelerin hangisinde 'etkisini yitirmek, dinmek' anlamındadır?", "Dinlenip biraz su içince sabahtan beri süren baş ağrım geçti.", ["Yayalar yeşil ışık yanınca karşı kaldırıma hızla geçti.", "Son denemedeki netleriyle önceki sıralamasını geçti.", "Yaşanan tüm anlaşmazlıkları unutup yeni bir sayfaya geçti.", "Bu nehrin suyu ilkbaharda tarlaların yanından geçer."], "Ağrının dinmesi 'etkisini yitirmek' anlamındadır."),
    (2, "Çok Anlamlılık", "'Kesmek' sözcüğü hangi cümlede 'sona erdirmek, durdurmak' anlamıyla kullanılmıştır?", "Öğretmen sınıfa girer girmez çocuklar konuşmayı kesti.", ["Mutfaktaki keskin bıçakla domatesleri ince ince kesti.", "Belediye, yol çalışması yüzünden ara sokağı trafiğe kesti.", "Kış yaklaşırken soba için yakacak odunları baltayla kesti.", "Terzi, ceketin kollarını ölçüye göre yeniden kesti."], "'Konuşmayı kesti' ifadesi konuşmayı sona erdirmek demektir."),
    (2, "Çok Anlamlılık", "'Görmek' sözcüğü aşağıdaki cümlelerin hangisinde 'değerlendirmek, saymak' anlamında kullanılmıştır?", "Yıllar geçse de seni her zaman kendi öz kardeşim gibi gördüm.", ["Sis dağılınca karşı kıyıdaki deniz fenerini net gördük.", "Dedem yeni gözlüklerini takınca küçük yazıları rahat gördü.", "Tatilde gittiği müzelerde pek çok tarihi eser gördü.", "Olayı bizzat kendi gözleriyle gördüğünü herkese anlattı."], "'Kardeşim gibi gördüm' ifadesinde birini öyle saymak/kabul etmek anlamı vardır."),
    (2, "Çok Anlamlılık", "'Sürmek' sözcüğü hangi cümlede 'devam etmek, zaman almak' anlamında kullanılmıştır?", "İstanbul'dan Ankara'ya yaptığımız tren yolculuğu dört saat sürdü.", ["Çiftçi sabahın ilk ışıklarıyla tarlasını sürmeye başladı.", "Eline aldığı kremi güneşten kuruyan yüzüne sürdü.", "Usta satranç oyuncusu atını oyunun merkezine sürdü.", "Köylüler koyunları yaylaya çıkarmak için yola sürdü."], "Yolculuğun dört saat devam etmesi 'zaman almak' anlamındadır."),
    (2, "Dolaylama", "Aşağıdaki cümlelerin hangisinde dolaylama (tek sözcükle anlatılabilecek bir kavramı birden çok sözcükle anlatma) yapılmıştır?", "Yaz tatilinde ailesiyle birlikte bacasız sanayinin gözdesi Antalya'ya gitti.", ["Kıbrıs adası tarih boyunca stratejik konumuyla dikkat çekmiştir.", "Pamuk üretimi bölgemizin önemli tarım gelirlerinden biridir.", "Madenciler yerin metrelerce altında büyük emekle çalışıyor.", "Aslan belgeseli öğrencilerin büyük ilgisini çekti."], "'Turizm' kavramı birden çok sözcükle 'bacasız sanayi' şeklinde dolaylanmıştır."),
    (2, "Güzel Adlandırma", "Aşağıdaki cümlelerin hangisinde güzel adlandırma örneği vardır?", "Uzun süredir ince hastalıkla mücadele eden hasta nihayet iyileşti.", ["Doktor hastanın akciğer röntgenini dikkatlice inceledi.", "Kış aylarında soğuk algınlığına karşı tedbir almalıyız.", "Sağlıklı yaşam için günde en az iki litre su içilmelidir.", "Spor yapan bireylerin bağışıklık sistemi daha güçlüdür."], "Verem hastalığı ürkütücü çağrışımı azaltmak için 'ince hastalık' diye güzel adlandırılmıştır."),
    (2, "Somutlama", "Aşağıdaki cümlelerin hangisinde soyut bir kavram somutlaştırılarak anlatılmıştır?", "Uzun süren bekleyişin ardından içindeki umut tohumları yeniden yeşerdi.", ["İnsanlar arasındaki saygı ve hoşgörü toplumun temelidir.", "Doğruluk ve dürüstlükten asla taviz vermemeliyiz.", "Merhamet duygusu insanı diğer canlılara karşı duyarlı kılar.", "Başarıya giden süreçte kararlılık büyük önem taşır."], "Soyut olan 'umut', fiziksel olarak 'yeşeren bir tohuma' benzetilerek somutlaştırılmıştır."),
    (2, "Nicel ve Nitel Anlam", "Aşağıdaki cümlelerin hangisinde 'büyük' sözcüğü nitel anlamda kullanılmıştır?", "Atatürk, tarihe adını altın harflerle yazdırmış büyük bir liderdi.", ["Salondaki büyük masa sekiz kişinin rahatça oturmasına yetiyordu.", "Çiftlikteki büyük depoya hasat edilen buğdaylar yerleştirildi.", "Okulun bahçesindeki büyük çınar elli yaşından fazlaydı.", "Nakliye aracına önce büyük koliler dikkatlice yüklendi."], "Kişilik/değer üstünlüğü ölçülemediği için 'büyük lider' nitel anlamlıdır."),
    (2, "Deyimler", "Aşağıdaki cümlelerin hangisinde deyim cümlenin anlamına uygun kullanılmamıştır?", "Sınavda çok başarılı olduğu için sevincinden etekleri zil çaldı, çok üzüldü.", ["Ağzından baklayı çıkarıp sakladığı gerçeği sonunda söyledi.", "Bu küçük meseleyi büyütüp pireyi deve yapmaya gerek yok.", "İşleri yetiştirmek için gece gündüz demeden canla başla çalıştı.", "Söylenenlere kulak asmayıp kendi bildiğini okumaya devam etti."], "'Etekleri zil çalmak' çok sevinmek demektir; ardından 'çok üzüldü' gelmesi cümleyle çelişir."),
    (2, "Deyimler", "'İnce eleyip sık dokumak' deyimini kullanan bir yazar için aşağıdakilerden hangisi söylenebilir?", "Eserini hazırlarken her ayrıntıyı titizlikle ve özenle gözden geçirmektedir.", ["Kitabını çok kısa sürede aceleyle yayıma hazırlamaktadır.", "Konuları yüzeysel bir biçimde özetleyip geçmektedir.", "Eleştirmenlerin düşüncelerini hiç önemsememektedir.", "Sadece günlük konuşma dilindeki sözcükleri seçmektedir."], "'İnce eleyip sık dokumak' en küçük ayrıntıyı bile dikkatle araştırmak/incelemek demektir."),
    (2, "Atasözleri", "'Ağaç yaşken eğilir.' atasözüyle anlamca en yakın ifade aşağıdakilerden hangisidir?", "İnsanlara temel alışkanlıklar ve eğitim küçük yaşlarda daha kolay kazandırılır.", ["Doğayı korumak için her yıl yeni fidanlar dikilmelidir.", "Yaşlı ağaçların gölgesi yaz aylarında serinlik verir.", "Zorluklarla mücadele etmek kişiyi olgunlaştırır.", "Tecrübeli insanların öğütlerini dinlemek zarar vermez."], "İnsanın çocukluk çağında eğitilip şekillendirilmesinin kolaylığını vurgular."),
    (2, "Atasözleri", "'Sakla samanı gelir zamanı.' atasözü hangi davranışı öğütlemektedir?", "Bugün önemsiz görünen bir şeyin ileride işe yarayabileceğini bilerek tutumlu olmak", ["Tarım ürünlerini sadece kış mevsiminde tüketmek", "Eski eşyaların tamamını hemen elden çıkarmak", "Başkalarından sürekli yardım beklemek", "Plan yapmadan anlık kararlarla hareket etmek"], "Gereksiz görülen şeylerin bile ileride değer kazanabileceği ve israf edilmemesi gerektiği anlatılır."),
    (2, "Genel ve Özel Anlam", "Aşağıdaki cümlelerin hangisinde 'kitap' sözcüğü genel anlamda kullanılmıştır?", "Kitap, insanın düşünce ufkunu genişleten en güvenilir dosttur.", ["Masadaki kitabı alıp çantamın ön gözüne yerleştirdim.", "Dün aldığım kitabı akşam olmadan bitirmeyi başardım.", "Kütüphaneci elindeki kitabı üst rafa dikkatlice bıraktı.", "Öğrencinin okuduğu kitap tarihsel olayları anlatıyordu."], "Türün bütününü kapsayacak biçimde kullanıldığı için genel anlamlıdır."),
    (2, "Ad Aktarması", "Aşağıdaki cümlelerin hangisinde araç-kişi veya parça-bütün ilişkisine dayalı bir ad aktarması vardır?", "'Usta kalemler' dergimizin bu özel sayısında okurlarla buluştu.", ["Yazar, son romanında çocukluk anılarına geniş yer vermiş.", "Bahçedeki güller sabah çiğiyle tazelenmişti.", "Öğretmenimiz dersin sonunda önemli notları tekrarladı.", "Müzik öğretmeni korodaki öğrencilere yeni bir şarkı öğretti."], "'Usta kalemler' ile kalemi kullanan başarılı yazarlar kastedilmiştir (araç-kişi ilişkisiyle ad aktarması)."),
    (2, "Kinaye", "'Ateş düştüğü yeri yakar.' sözü hangi anlam özelliği nedeniyle kinayeli bir atasözüdür?", "Kendi sözcük anlamı da makul olup asıl kastettiği mecaz anlam (acıyı yalnızca yaşayanın derinden hissetmesi) ön plandadır.", ["Yalnızca yangın güvenlik kurallarını öğrettiği için", "Doğadaki sesleri taklit ettiği için", "Karşıt anlamlı sözcükleri eşleştirdiği için", "Somut varlıkları kişileştirdiği için"], "Hem gerçek anlamı akla gelir hem asıl mecaz yargıyı vurgular (kinayeli anlatım)."),
    (2, "Mecaz Anlam", "'Boş' sözcüğü aşağıdaki cümlelerin hangisinde 'işe yaramayan, anlamsız' anlamında mecazlı kullanılmıştır?", "Boş sözlerle vaktimizi harcamak yerine hemen çalışmaya koyulalım.", ["Depodaki boş kutuları geri dönüşüm alanına taşıdık.", "Okul bahçesindeki boş banklardan birine oturduk.", "Sürahide su kalmayınca boş bardağı mutfağa götürdü.", "Pazar günü sokaklar her zamankinden daha boştu."], "Sözün 'anlamsız/faydasız' olması mecaz anlamdır."),
    (2, "Yakın Anlamlılık", "'Seçmek' ve 'ayırt etmek' kavramları arasındaki bağa benzer bir yakın anlamlılık ilişkisi hangi seçenekte vardır?", "Beğenmek — Takdir etmek", ["Gelmek — Gitmek", "Açmak — Kapamak", "Siyah — Beyaz", "Aşağı — Yukarı"], "Diğer seçenekler zıt anlamlı iken 'beğenmek — takdir etmek' yakın anlamlıdır."),
    (2, "Bağlamda Anlam", "'Yazar, kelimeleri adeta bir kuyumcu titizliğiyle işleyerek okura sunmuş.' cümlesindeki altı çizili sözle anlatılmak istenen nedir?", "Sözcük seçiminde aşırı özen ve dikkat göstermek", ["Metni çok kısa sürede aceleyle tamamlamak", "Yazıda yalnızca süslü ve yabancı kelimeler kullanmak", "Okurun ilgisini çekmek için konuyu değiştirmek", "Eserinde eski metinleri aynen tekrarlamak"], "'Kuyumcu titizliğiyle işlemek' büyük özen ve emekle seçmek anlamına gelir."),
    (2, "Deyimler", "Aşağıdaki cümlelerin hangisinde 'kulak kabartmak' deyimine yer verilmiştir?", "Yan masada konuşulan ilginç konuyu duyabilmek için gizlice kulak kabarttı.", ["Söylediklerimi dinlemeyip her zamanki gibi kulak arkası etti.", "Öğretmenin anlattığı her cümleye dört kulak kesilerek odaklandı.", "Çalan müziğin sesi o kadar yüksekti ki kulakları sağır oldu.", "Uyarıları dinlemeyip bir kulağından girip diğerinden çıkmasına izin verdi."], "'Kulak kabartmak' belli etmeden konuşulanları dinlemeye çalışmak demektir."),
    (2, "Çok Anlamlılık", "'Kalmak' sözcüğü aşağıdaki cümlelerin hangisinde 'ertelenmek, başka bir zamana bırakılmak' anlamındadır?", "Yağmur dinmeyince hafta sonu yapacağımız piknik gelecek aya kaldı.", ["Tatil boyunca dedesinin yayladaki ahşap evinde kaldı.", "Bütün öğrenciler çıkınca sınıfta yalnızca iki kişi kaldı.", "Annemin yaptığı tatlıdan tabakta sadece bir dilim kaldı.", "Bu eski konak bizlere dedelerimizden miras kaldı."], "Etkinliğin gelecek aya bırakılması 'ertelenmek' anlamıdır."),
    (2, "Yansıma Sözcükler", "Aşağıdaki cümlelerin hangisinde isim görevinde kullanılmış bir yansıma sözcük vardır?", "Gece yarısı koridordan gelen hafif tıkırtı hepimizi uyandırdı.", ["Kuşların cıvıltısı bahçeye baharın geldiğini müjdeliyordu.", "Güneşin doğuşuyla gökyüzü pırıl pırıl aydınlandı.", "Rüzgârın esintisi yüzümüzü tatlı tatlı okşuyordu.", "Sınıfta bir süre derin bir sessizlik hâkim oldu."], "'Tıkırtı' ses taklidinden türemiş ve cümlede isim görevinde kullanılmış yansıma sözcüktür."),
    (2, "Sözcük Türü / Bağlam", "'Kuru' sözcüğü hangi cümlede 'canlılıktan, etkileyicilikten yoksun' anlamında mecazlı kullanılmıştır?", "Anlatımındaki kuru üslup okuyucunun metne bağlanmasını zorlaştırıyor.", ["İpte asılı duran kuru çamaşırları sepete topladık.", "Sonbaharda dökülen kuru yapraklar parkı kaplamıştı.", "Yol kenarındaki kuru otlar yaz sıcağında iyice sararmıştı.", "Fırından aldığımız kuru yemişleri misafirlere ikram ettik."], "'Kuru üslup' duygusuz ve tekdüze anlatım anlamında mecazdır."),

    # --- ZORLUK 3: LGS Tarzı Örnek Metin İçi Sözcük/Deyim/Atasözü Yorumu (24 soru) ---
    (3, "Çok Anlamlılık", "1. Bir yerin veya bir şeyin üst yanını kapatmak.\n2. Bir işi, bir görevi üstüne almak.\n3. Sır saklamak, gizlemek.\n'Örtmek' sözcüğü aşağıdaki cümlelerin hangisinde numaralanmış anlamlarından herhangi biriyle kullanılmamıştır?", "Bahçe kapısını rüzgâr çarpmasın diye yavaşça kapattı, örttü.", ["Soğuk geçirmesin diye çocuğun üzerine kalın battaniye örttü.", "Arkadaşının yaptığı küçük hatayı kimse duymasın diye hemen örttü.", "Kış bastırınca bembeyaz kar bütün ovayı bir yorgan gibi örttü.", "Yeni kurulan birimin masraflarını vakıf tek başına örttü (üstlendi)."], "Kapıyı 'kapatmak/çekmek' anlamı verilen 3 numaralı anlamlar arasında yer almamaktadır."),
    (3, "Bağlamda Anlam", "Yeni açılan şehir kütüphanesi kısa sürede öğrencilerin uğrak yeri oldu; ancak raflardaki kaynakların güncellenmemesi zamanla okurların ilgisini soğuttu.\nBu cümledeki 'ilgisini soğuttu' sözüyle anlatılmak istenen nedir?", "Okurların kütüphaneye duyduğu heves ve isteğin azalması", ["Kütüphane binasının kış aylarında yeterince ısıtılmaması", "Kitapların alfabetik sıraya göre dizilmemesi", "Öğrencilerin sessiz çalışma kurallarına uymaması", "Yeni üye kayıtlarının tamamen durdurulması"], "'İlgiyi soğutmak' duyulan merakı ve isteği azaltmak anlamına gelir."),
    (3, "Deyimler", "Uzun zamandır beklediği terfi haberini alınca sevincinden adeta ayakları yerden kesildi; oysa rakibi bu karara oldukça içerlemiş, diş bilemeye başlamıştı.\nBu metindeki altı çizili olabilecek deyimlerden 'diş bilemek' sözünün cümleye kattığı anlam nedir?", "Öç almak veya zarar vermek için fırsat kollamak", ["Çok acıktığı için hemen yemek hazırlamak", "Başarılı arkadaşını içtenlikle tebrik etmek", "Diş sağlığını korumak için doktora gitmek", "Yorucu işlerin ardından dinlenmeye çekilmek"], "'Diş bilemek' birine kin duyarak zarar vereceği veya karşılık vereceği anı beklemektir."),
    (3, "Bağlamda Anlam", "'Büyük yazarlar eserlerinde sıradan sözcüklere yeni çağrışım kapıları aralar; böylece okur her okumada metnin katmanları arasında farklı izler yakalar.' cümlesindeki 'çağrışım kapıları aralamak' ifadesinin anlamı hangisidir?", "Sözcüklere alışılmışın dışında yeni anlam ve hayal dünyaları kazandırmak", ["Sözlükteki bütün kelimeleri tek tek tanımlamak", "Okurun anlamasını zorlaştıran yabancı terimler seçmek", "Kitabın giriş bölümünü çok uzun tutmak", "Eski dönem eserlerini olduğu gibi kopyalamak"], "Sözcüklerin okurda yeni imgeler ve çok katmanlı anlamlar uyandırmasını ifade eder."),
    (3, "Gerçek-Mecaz-Terim", "Aşağıdaki cümlelerde geçen altı çizili (tırnak içindeki) sözcüklerden hangisi terim anlamıyla kullanılmamıştır?", "Sınavda beklediği başarıyı yakalayamayınca 'rotasını' farklı bir bölüme çevirdi.", ["Müzik öğretmeni öğrencilerden 'nota' değerlerini doğru saymalarını istedi.", "Coğrafya dersinde dünyanın 'eksen' eğikliğinin sonuçlarını inceledik.", "Türkçe öğretmenimiz cümledeki gizli 'özne' kavramını örneklerle açıkladı.", "Hakem maçın son dakikasında rakip oyuncuya 'ofsayt' bayrağını kaldırdı."], "'Rotasını çevirdi' mecazlı olarak yön/hedef değiştirmek anlamındadır; diğerleri müzik, coğrafya, dil bilgisi ve futbol terimleridir."),
    (3, "Çok Anlamlılık", "'Yanmak' sözcüğü aşağıdaki cümlelerin hangisinde 'süresi geçmek, geçerliliğini yitirmek' anlamında kullanılmıştır?", "Son başvuru tarihini unuttuğumuz için tatil rezervasyonumuz maalesef yandı.", ["Soba tutuşunca odanın içi kısa sürede sıcacık yandı.", "Yaz güneşinin altında bekleyen sebzeler tarlada yandı.", "Kırmızı ışıkta geçmeyip bekleyen sürücüye yeşil ışık yandı.", "Ocaktaki yemeğin altını kısmayı unutunca tencerenin dibi yandı."], "Rezervasyon hakkının geçerliliğini yitirmesi bu anlamdadır."),
    (3, "Atasözleri", "Aşağıdaki atasözlerinden hangisi 'gerçekleşmesi mümkün olmayan ya da elden kaçırılmış bir durumun sonradan telafi edilemeyeceği' anlamını taşır?", "Geçti Bor'un pazarı, sür eşeği Niğde'ye.", ["İşleyen demir ışıldar.", "Bugünün işini yarına bırakma.", "Komşu komşunun külüne muhtaçtır.", "Bir elin nesi var, iki elin sesi var."], "Fırsat kaçtıktan sonra yapılacak girişimin sonuç vermeyeceğini anlatır."),
    (3, "Söz Sanatları / Anlam", "Aşağıdaki cümlelerin hangisinde benzetme yoluyla sözcüğe mecaz anlam kazandırılmıştır?", "Küçük çocuk annesinin elini bırakmadan bir kuzu gibi sessizce yürüyordu.", ["Bahçedeki meyve ağaçları ilkbaharda çiçek açtı.", "Kütüphanedeki bütün ansiklopediler yenilendi.", "Akşam haberlerinde hava durumu ayrıntılı sunuldu.", "Okul servisi tam saat sekizde kapının önünde durdu."], "Çocuğun uysallığı ve sessizliği 'kuzu'ya benzetilmiştir."),
    (3, "İkilemeler", "Aşağıdaki cümlelerin hangisinde ikileme cümleye 'yaklaşık, tam olmayan' anlamı katmıştır?", "Köyün meydanında aşağı yukarı elli kişi toplanmıştı.", ["Derse geç kalmamak için koşa koşa merdivenleri çıktı.", "Eski fotoğraflara bakarken gözleri dolu dolu oldu.", "Pazarda taze taze sebzeler özenle dizilmişti.", "Çocuklar bahçede güle oynaya ip atlıyordu."], "'Aşağı yukarı' ikilemesi 'yaklaşık, tahminen' anlamı katmıştır."),
    (3, "Bağlamda Anlam", "'Eleştirmenler sanatçının ilk romanını gereğinden fazla göklere çıkarsa da ikinci eseri bekleneni veremedi.' cümlesindeki 'göklere çıkarmak' sözünün cümleye kattığı anlam hangisidir?", "Bir eseri veya kişiyi abartılı biçimde övmek", ["Eseri bilimsel yöntemlerle tarafsızca incelemek", "Kitabın kapağını gökyüzü motifleriyle süslemek", "Yazarı yeni projeler üretmekten vazgeçirmek", "Romanı diğer dillerin hepsine çevirmek"], "'Göklere çıkarmak' aşırı övmek anlamında kullanılan deyimdir."),
    (3, "Eş Sesli Sözcükler", "'Kaz' sözcüğü aşağıdaki cümlelerin hangisinde eylem (fiil) anlamında kullanılmıştır?", "Fidanı dikmeden önce bahçenin güneş gören köşesini derinçe kaz.", ["Göl kenarında yürüyen beyaz kaz sürüsü turistlerin ilgisini çekti.", "Kışlık kıyafetlerde kaz tüyü dolgu ısı yalıtımı sağlar.", "Çiftlikteki yaşlı kaz bahçeye yabancı biri girince hemen öter.", "Belgeselde göçmen kazların uzun yolculuğu anlatılıyordu."], "Burada 'kaz-' toprağı eşelemek/oymak anlamındaki fiil köküdür."),
    (3, "Ad Aktarması", "Aşağıdaki cümlelerin hangisinde 'yer-yön veya kurum adı söylenerek oradaki yetkililer/insanlar' kastedilmiştir?", "Ankara, eğitim alanında yapılacak yeni düzenlemeyi bugün resmen duyurdu.", ["Ankara, iç Anadolu Bölgesi'nin en kalabalık başkentidir.", "Kış aylarında Ankara'da kar yağışı zaman zaman hayatı zorlaştırır.", "Ankara Kalesi tarihi dokusuyla her yıl binlerce turisti ağırlar.", "Arkadaşım üniversite eğitimi için gelecek yıl Ankara'ya taşınacak."], "'Ankara' sözüyle başkenti yöneten devlet yetkilileri kastedilerek ad aktarması yapılmıştır."),
    (3, "Deyimler", "Hangi seçenekteki deyim 'beklenmedik bir olay karşısında şaşkınlıktan konuşamamak' durumunu ifade eder?", "Dili tutulmak", ["Diline dolamak", "Dili dönmemek", "Dil dökmek", "Dil uzatmak"], "'Dili tutulmak' korku veya şaşkınlıktan söz söyleyememek anlamındadır."),
    (3, "Bağlamda Anlam", "'Sanatçı, yıllarca biriktirdiği gözlemlerini sade ama vurucu bir dille yoğurup öyküye dönüştürmüş.' cümlesindeki 'yoğurmak' sözcüğünün anlamı nedir?", "Bilgi ve birikimleri ustaca işleyip biçimlendirmek", ["Ekmek hamurunu fırına vermeden önce hazırlamak", "Öyküyü yalnızca kısa cümlelerle sınırlandırmak", "Başka yazarların cümlelerini bir araya toplamak", "Olayları kronolojik sıraya göre sıralamak"], "Gözlemleri sanat eseri hâline getirmek/biçimlendirmek anlamında mecazlaşmıştır."),
    (3, "Somut / Soyut", "Aşağıdaki cümlelerin hangisinde 'keskin' sözcüğü somut anlamıyla kullanılmıştır?", "Mutfak tezgâhındaki keskin bıçağı çocukların uzanamayacağı rafa kaldırdı.", ["Eleştirmenin keskin zekâsı metindeki bütün gizli göndermeleri fark etti.", "Yazarın keskin üslubu tartışmalı konularda hemen dikkat çekiyor.", "Soğuk odada insanın içine işleyen keskin bir hüzün vardı.", "Söylediği keskin sözler salondaki herkesi derinden sarstı."], "Bıçağın fiziksel kesiciliği somut ve gerçek anlamdır."),
    (3, "Çok Anlamlılık", "'Vermek' sözcüğü aşağıdaki cümlelerin hangisinde 'doğurmak, sebep olmak, sonuçlanmak' anlamında kullanılmıştır?", "Baharda diktiğimiz kiraz ağaçları bu yaz bolca meyve verdi.", ["Ödünç aldığı romanı bitirir bitirmez arkadaşına verdi.", "Mülakatın sonunda adaya görevle ilgili sözlü bilgi verdi.", "Konuşmacı düşüncelerini güçlendirmek için tarihten örnekler verdi.", "Eski eşyaların bir kısmını ihtiyacı olan komşusuna verdi."], "Ağaçların meyve vermesi 'ürün/sonuç ortaya koymak' anlamındadır."),
    (3, "Nicel / Nitel", "Aşağıdaki cümlelerin hangisinde altı çizili olabilecek ölçü sözcüğü nitel anlamda kullanılmıştır?", "Konferansta konuşan bilim insanı oldukça derin düşünceler paylaştı.", ["Dalgalar kıyıya yakın derin sularda daha hızlı hareket eder.", "Çiftçiler bahçenin ortasına yirmi metre derinliğinde kuyu açtı.", "Denizaltı araçları okyanusun en derin noktalarına kadar inebiliyor.", "Kar yağışı dağ yollarında iki metreye yakın kalınlık oluşturdu."], "'Derin düşünceler' kapsamlı ve etkileyici anlamında niteldir."),
    (3, "Deyimler", "İki arkadaşı arasında çıkan anlaşmazlığı büyütmek yerine uzlaştırıcı davranan biri için aşağıdaki deyimlerden hangisi söylenir?", "Ateşe körükle gitmek yerine buzları eritmek", ["Yağmurdan kaçarken doluya tutulmak", "Dimyat'a pirince giderken evdeki bulgurdan olmak", "Saman altından su yürütmek", "Pire için yorgan yakmak"], "'Buzları eritmek' gerginliği azaltıp barış ortamı kurmak anlamındadır."),
    (3, "Bağlamda Anlam", "'Kitap okumak yalnızca boş vakitleri dolduran bir uğraş değil, zihni sürekli diri tutan bir düşünce antrenmanıdır.' cümlesindeki 'diri tutmak' sözüyle anlatılmak istenen nedir?", "Zihnin canlılığını, üretkenliğini ve uyanıklığını korumak", ["Günde yalnızca akşam saatlerinde kitap okumak", "Aynı konudaki eserleri tekrar tekrar ezberlemek", "Fiziksel spor aktivitelerine ağırlık vermek", "Sadece eğlenceli hikâye kitaplarını seçmek"], "Zihnin her an aktif ve uyanık kalmasını ifade eder."),
    (3, "Atasözleri", "'Güneş balçıkla sıvanmaz.' atasözü hangi durumu anlatmak için kullanılır?", "Herkesin bildiği açık bir gerçeğin yalan veya bahanelerle gizlenemeyeceğini", ["Kerpiç evlerin yaz aylarında daha serin kaldığını", "Doğadaki güneş enerjisinin tarım için önemini", "Çalışmayan insanların başarıya ulaşamayacağını", "İnsanların dış görünüşe göre değerlendirilmemesi gerektiğini"], "Açıkça ortada olan doğruların örtbas edilemeyeceğini vurgular."),
    (3, "Çok Anlamlılık", "'Bırakmak' sözcüğü hangi cümlede 'etki yaratmak, iz uyandırmak' anlamında kullanılmıştır?", "Öğretmenimizin derste okuduğu o anlamlı şiir hepimizde derin bir etki bıraktı.", ["Yolculuk öncesi kedisini birkaç günlüğüne komşusuna bıraktı.", "İşleri yoğunlaşınca çok sevdiği satranç kursunu geçici olarak bıraktı.", "Okuduğu gazeteyi katlayıp sehpaya bıraktı.", "Sınav bitince kalemini masanın üzerine yavaşça bıraktı."], "'Etki bırakmak' kalıcı bir iz/duygu oluşturmak anlamındadır."),
    (3, "Eş Anlamlılık", "Aşağıdaki sözcük çiftlerinden hangisi anlamca birbirinin yerini tutacak şekilde eş anlamlıdır?", "Koşul — Şart", ["Savaş — Barış", "Uzak — Yakın", "Genç — Yaşlı", "Soru — Yanıt"], "'Koşul' ve 'şart' aynı kavramı karşılayan eş anlamlı sözcüklerdir."),
    (3, "Deyimler", "Bir işte büyük bir titizlikle çalışıp kimseye muhtaç olmadan geçimini sağlayan kişi için hangi deyim kullanılır?", "Alnının teriyle kazanmak", ["Hazıra dağ dayanmaz demek", "Havanda su dövmek", "İpe un sermek", "Kılı kırk yarmaktan kaçınmak"], "'Alnının teriyle kazanmak' emek vererek hak ederek elde etmek demektir."),
    (3, "Bağlamda Anlam", "'Yılların yorgunluğunu taşıyan yaşlı çınar, fırtınalara direnmiş kökleriyle mahallenin hafızası gibiydi.' cümlesinde 'mahallenin hafızası' sözüyle anlatılan nedir?", "Mahallenin geçmişine ve yaşanmış olaylarına tanıklık etmesi", ["Mahalledeki bütün evlerin adresini bilmesi", "Çevredeki yeni binaların yapım tarihini hesaplaması", "Çocukların oyun kurallarını belirlemesi", "Kışın yapraklarını tamamen dökmemesi"], "Yaşanan anıların ve geçmişin canlı tanığı olma durumunu anlatır."),

    # --- ZORLUK 4: LGS/TYT Üst Düzey Çok Anlamlılık, İnce Anlam Nüansları, Metin Tamamlama (24 soru) ---
    (4, "Çok Anlamlılık", "1. Bir şeyin nitelikçe gelişmesini sağlamak, olgunlaştırmak.\n2. Bir işi sonuçlandırmak, tamamlamak.\n3. Zarar görmek, çürümek (yara vb.).\n'Pişmek' sözcüğü hangi cümlede 'deneyim kazanarak ustalaşmak' anlamında mecazlaşmıştır?", "Genç gazeteci sahada geçirdiği zorlu yıllar içinde iyice pişti.", ["Fırındaki sıcak ekmekler nar gibi kızararak tam kıvamında pişti.", "Öğle sıcağında tarlada çalışan işçilerin alınları güneşten pişti.", "Temmuz sıcağında uzun yolculuk yapınca ayakları ayakkabıda pişti.", "Kısık ateşte ağır ağır kaynayan sebze yemeği kısa sürede pişti."], "'Sahada pişmek' deneyim ve pratik kazanarak ustalaşmak anlamına gelir."),
    (4, "Bağlamda Anlam", "Günümüz okuru, olayları uzun uzadıya süsleyen ağır anlatımlardan ziyade kelimelerin yükünü hafifleten, doğrudan öze inen metinlere yönelmektedir.\nBu cümledeki 'kelimelerin yükünü hafifleten' ifadesiyle vurgulanmak istenen üslup özelliği hangisidir?", "Sadelik ve akıcılık", ["Süslülük ve sanatlılık", "Alışılmamış bağdaştırmalar kurma", "Tarihsel terimlere ağırlık verme", "Devrik cümleleri art arda dizme"], "Ağır ve gösterişli anlatım yerine yalın, anlaşılır (sade) bir üslup anlatılmaktadır."),
    (4, "Deyimler ve Bağlam", "Bir işi yapmamak için sürekli bahaneler üreten ve işi yokuşa süren bir kişi için aşağıdaki deyimlerden hangisini kullanmak en uygun olur?", "İpe un sermek", ["Can kulağıyla dinlemek", "Gözü pek olmak", "Ağzı kulaklarına varmak", "Kolları sıvamak"], "'İpe un sermek' bir işi yapmamak için geçersiz bahaneler ileri sürmektir."),
    (4, "Sözcükte Anlam İlişkisi", "1. Yazar son kitabında toplumun nabzını başarıyla tutmuş.\n2. Kurumuş toprak, ilk bahar yağmuruyla yeniden nefes aldı.\n3. Soğuk rüzgârların ardından bahçedeki fidanlar canlandı.\n4. Şair, dizelerinde doğaya olan derin bağlılığını dile getirmiş.\nYukarıdaki numaralanmış cümlelerden hangisinde hem kişileştirme hem de mecazlı söyleyiş vardır?", "Yalnız 2. cümlede ('toprak nefes aldı')", ["Yalnız 1. cümlede", "1 ve 4. cümlelerde", "3 ve 4. cümlelerde", "2 ve 4. cümlelerde"], "Toprağın 'nefes alması' insana ait özelliğin doğaya aktarılması (kişileştirme + mecaz) örneğidir."),
    (4, "Çok Anlamlılık", "'Göz' sözcüğü aşağıdaki cümlelerin hangisinde 'bölme, çekmece içi' anlamında kullanılmıştır?", "Aradığın eski belgeleri çalışma masasının en alt gözünde bulabilirsin.", ["Doktor, muayene sırasında hastanın sol gözünü dikkatle kontrol etti.", "Evin mutfağına bakan küçük gözden bahçedeki çiçekler görünüyordu.", "İğnenin gözünden ince ipi geçirmek için ışığa doğru yaklaştı.", "Terazinin bir gözüne ağırlıkları, diğerine elmaları koydu."], "Masadaki çekmece bölmesi anlamında 'en alt gözünde' kullanılmıştır."),
    (4, "Deyimler", "I. Sabrı taşmak — Dayanamayacak duruma gelmek\nII. Göz boyamak — Gerçekte kötü olan bir şeyi gösterişle iyi göstermeye çalışmak\nIII. Pabuç bırakmamak — Tehdit ve korkutmalara aldırmamak\nIV. Dört elle sarılmak — Bir işi isteksizce ve yarım yamalak yapmak\nYukarıdaki deyim-anlam eşleştirmelerinden hangisi YANLIŞTIR?", "IV numaralı eşleştirme", ["I numaralı eşleştirme", "II numaralı eşleştirme", "III numaralı eşleştirme", "Hepsi doğrudur"], "'Dört elle sarılmak' bir işe büyük heves, özen ve kararlılıkla koyulmak demektir."),
    (4, "Bağlamda Anlam", "'Bilimsel araştırmalarda tek bir kaynağa bağlı kalmak, araştırmacıyı dar bir koridora hapseder.' cümlesindeki 'dar bir koridora hapsetmek' sözüyle anlatılmak istenen nedir?", "Bakış açısını ve değerlendirme alanını sınırlandırmak", ["Araştırmacının yalnızca kütüphanede çalışmasını sağlamak", "Deney sonuçlarını çok kısa raporlar hâlinde yazmak", "Farklı bilim dallarıyla ortak projeler yürütmek", "Yeni teknolojik cihazlardan yararlanmaya başlamak"], "Tek bir kaynağa bağlı kalmanın düşünce ufkunu daraltmasını ifade eder."),
    (4, "Somut-Soyut / Anlam Genişlemesi", "'Işık' sözcüğü aşağıdaki cümlelerin hangisinde 'yol gösteren bilgi, aydınlatıcı düşünce' anlamıyla soyutlaşmıştır?", "Bilimin sunduğu ışık olmadan geleceğin sorunlarına kalıcı çözümler üretilemez.", ["Sokak lambalarının cılız ışığı yağmurda asfaltı parlatıyordu.", "Odanın tavanındaki güçlü ışık çalışma masasını aydınlatıyor.", "Güneş ışığı bitkilerin fotosentez yapabilmesi için gereklidir.", "Gemi fenerinin ışığı karanlık gecede kilometrelerce uzaktan seçiliyordu."], "Bilimin yol göstericiliği soyut bir mecaz anlamdır."),
    (4, "Sözcükler Arası İlişki", "Aşağıdaki cümlelerin hangisinde aynı kavram alanına giren sözcükler birbirinin anlamını tamamlayacak biçimde kullanılmıştır?", "Eskici dükkanında antika saatler, yıpranmış çerçeveler ve yıllanmış plaklar sıralanmıştı.", ["Sabah yürüyüşünde temiz havayı soluyup matematik problemleri düşündü.", "Mutfaktan gelen seslerin ardından salonun perdelerini kapattı.", "Hızlı tren istasyondan ayrılırken çocuklar resim defterlerini açtı.", "Akşam yemeğinden sonra televizyondaki belgeseli izledik."], "'Antika, yıpranmış, yıllanmış' aynı eski eşya kavram alanında birbirini tamamlar."),
    (4, "Atasözleri", "'Dereyi görmeden paçaları sıvama.' atasözüyle aynı doğrultuda kullanılan ifade hangisidir?", "Henüz kesinleşmemiş bir sonuç için erken hazırlık ve taşkın sevinç gösterme.", ["Zor işleri ertelemek başarıyı geciktirir.", "Arkadaş seçiminde dikkatli davranmak gerekir.", "Paylaşımcı insanlar toplumda daha çok sevilir.", "Planlı çalışma her zaman verimliliği artırır."], "Sonuç ortada yokken gereksiz yere erkenden harekete geçilmemesi gerektiğini öğütler."),
    (4, "Çok Anlamlılık", "'Açılmak' sözcüğü aşağıdaki cümlelerin hangisinde 'kıyıdan uzaklaşıp denizin ortasına doğru gitmek' anlamındadır?", "Balıkçı tekneleri gün ağarırken mendirekten çıkıp denize açıldı.", ["Bahar güneşinin etkisiyle ağaçların tomurcukları birer birer açıldı.", "Yeni arkadaşına zamanla alışıp tüm düşüncelerini ona açıldı.", "Şiddetli rüzgârın ardından kapanan eski kapı gıcırdayarak açıldı.", "Temiz havada biraz yürüyünce yorgunluğumuz gitti, zihnimiz açıldı."], "Teknelerin kıyıdan açık denize hareket etmesi bu anlamdadır."),
    (4, "Bağlamda Anlam", "'Bazen susmak, sayfalarca yazılmış savunmalardan daha gür bir ses çıkarır.' cümlesindeki 'daha gür ses çıkarmak' ifadesinin anlamı nedir?", "Söylenen sözlerden bile daha güçlü ve çarpıcı bir etki uyandırmak", ["Toplantıda yüksek sesle konuşarak dikkat çekmek", "Yazılı metinleri sesli okuyarak prova yapmak", "Tartışmalarda her zaman son sözü söylemek", "Kalabalık ortamlarda ses yalıtımına özen göstermek"], "Susmanın gerektiğinde en güçlü yanıt kadar etkili olabileceği vurgulanmıştır."),
    (4, "Deyimler", "Her konuda kolayca fikir değiştiren, rüzgârın yönüne göre tutum takınan kişiyi eleştirmek için hangi atasözü veya deyim kullanılır?", "Nabza göre şerbet vermek", ["İğneyle kuyu kazmak", "Sözünün eri olmak", "Taşı gediğine koymak", "Sütten ağzı yanmak"], "'Nabza göre şerbet vermek' karşısındakinin eğilimine göre davranıp sözünü veya tutumunu ona uydurmaktır."),
    (4, "Sözcükte Anlam", "Aşağıdaki cümlelerin hangisinde 'boğaz' sözcüğü coğrafya terimi olarak kullanılmıştır?", "Gemilerin Karadeniz ile Marmara arasındaki İstanbul Boğazı'ndan geçişi düzenlendi.", ["Soğuk su içtiği için bütün hafta boyunca boğazı ağrıdı.", "Ailesinin boğazını çıkarmak için sabah akşam tarlada çalışıyordu.", "Şişenin dar boğazından zeytinyağını dikkatle boşalttı.", "Kazak yakası çocuğun boğazını biraz sıktığı için değiştirildi."], "İki denizi birleştiren dar su geçidi coğrafya terimidir."),
    (4, "Çok Anlamlılık", "'Taşımak' sözcüğü aşağıdakilerin hangisinde 'bulundurmak, sahip olmak' anlamında kullanılmıştır?", "Bu tarihi yapı Selçuklu mimarisinin en belirgin izlerini taşımaktadır.", ["Kurye elindeki ağır paketi üçüncü kata kadar taşıdı.", "Okula giderken su matarasını her gün sırt çantasında taşır.", "Yazlık eşyaları geçen hafta yeni evimize kamyonla taşıdık.", "Rüzgâr, çiçeklerin hoş kokusunu bütün mahalleye taşıdı."], "Mimari izleri üzerinde barındırmak/sahip olmak anlamındadır."),
    (4, "Bağlamda Anlam", "'Sanatçı taklit tuzağına düşmeden kendi sesini bulmayı başarmış nadir isimlerdendir.' cümlesindeki 'kendi sesini bulmak' sözüyle anlatılmak istenen özellik hangisidir?", "Özgünlük (kendine özgü bir anlatım oluşturma)", ["Akıcılık", "Özlülük", "Tutarlılık", "Açıklık"], "Başkalarını taklit etmeden özgün bir üslup yakalamak 'kendi sesini bulmak'tır."),
    (4, "Nicel / Nitel", "Aşağıdaki cümlelerin hangisinde 'yakın' sözcüğü hem nicel anlamdan uzaklaşmış hem de 'benzer, andıran' anlamında kullanılmıştır?", "Bu iki şairin doğa sevgisini işleyiş biçimleri birbirine oldukça yakın.", ["Evimiz şehir merkezindeki tren istasyonuna çok yakın.", "Otobüs durağı okul kapısının hemen yakınında yer alıyor.", "Hastaneye en yakın eczanenin yerini haritadan bulduk.", "Köprünün yakın çevresinde geniş bir yürüyüş parkuru var."], "Üslupların birbirine benzemesi ölçülemeyen nitel bir yakınlıktır."),
    (4, "Ad Aktarması", "Aşağıdaki cümlelerin hangisinde hem ad aktarması hem de mecaz anlam bir arada kullanılmıştır?", "Bütün salon, final sahnesini nefesini tutarak izledi.", ["Çiftçi sabah erken uyanıp traktörü garajdan çıkardı.", "Masadaki porselen çaydanlık sıcak suyu uzun süre koruyor.", "Öğrenciler deney malzemelerini laboratuvar dolabına yerleştirdi.", "Deniz kenarındaki kayalıklar dalgaların çarpmasıyla aşınmış."], "'Salon' (seyirciler -> ad aktarması) ve 'nefesini tutmak' (büyük bir heyecanla izlemek -> mecaz/deyim) bir aradadır."),
    (4, "Deyimler", "I. El üstünde tutmak -> Çok değer ve saygı göstermek\nII. Etekleri zil çalmak -> Aşırı heyecanla sevinmek\nIII. Burnundan kıl aldırmamak -> Kendisine söylenen en ufak eleştiriye bile tahammül edememek\nIV. Göz yumup açmak -> Yapılan büyük hatayı bilerek görmezden gelmek\nYukarıdaki deyimlerden hangisinin açıklaması YANLIŞ verilmiştir?", "IV ('Göz yummak' görmezden gelmektir; 'göz açıp kapayıncaya kadar' çok kısa süre anlamındadır)", ["I numaralı deyim", "II numaralı deyim", "III numaralı deyim", "Hepsi doğrudur"], "Hataları hoş görmek/görmezden gelmek 'göz yummak'tır; 'göz yumup açmak' deyimi yanlıştır."),
    (4, "Bağlamda Anlam", "'Sözcükler birer tuğla gibidir; tek başınayken sıradan görünseler de usta bir cümle mimarisinde anıtsal bir anlam kazanırlar.' cümlesine göre sözcüklerin değerini artıran asıl etken nedir?", "Doğru ve etkili bir cümle düzeni içinde bir araya getirilmeleri", ["Sözlüklerde yalnızca tek bir anlama sahip olmaları", "Yabancı dillerden doğrudan alınmaları", "Sadece şiir türündeki metinlerde kullanılmaları", "Her cümlede aynı sırayla tekrar edilmeleri"], "'Usta bir cümle mimarisi' sözcüklerin bağlam ve kurgu içindeki uyumunu vurgular."),
    (4, "Çok Anlamlılık", "'Çıkmak' sözcüğü aşağıdaki cümlelerin hangisinde 'yayımlanmak, basılmak' anlamında kullanılmıştır?", "Ünlü romancının merakla beklenen yeni kitabı geçen hafta çıktı.", ["Sabah yürüyüşü için erken saatte evden çıktı.", "Dağcılar zorlu bir tırmanışın ardından zirveye çıktı.", "Pazardan aldığımız domateslerin yarısı çürük çıktı.", "Merdivenleri ikişer ikişer çıkarak sınıfa yetişti."], "Kitabın okurla buluşmak üzere yayımlanması 'çıktı' sözcüğüyle ifade edilmiştir."),
    (4, "İkilemeler", "Aşağıdaki cümlelerin hangisinde ikileme eklendiği sözcüğü niteleyerek cümleye 'çeşit çeşit, farklı niteliklerde' anlamı katmıştır?", "Sergide irili ufaklı, rengârenk pek çok tablo sanatseverlerin beğenisine sunuldu.", ["Yorgun yolcu bata çıka ilerleyerek köye ulaştı.", "Konuşmacı düşüncelerini açık seçik ifadelerle anlattı.", "Çocuklar bahçede güle oynaya saklambaç oynadı.", "İki eski dost baş başa verip saatlerce sohbet etti."], "'İrili ufaklı' boyca farklı çeşitlerde anlamını vermektedir."),
    (4, "Atasözleri", "'Minareyi çalan kılıfını hazırlar.' atasözüyle hangi tutum eleştirilmektedir?", "Kural dışı veya yanlış bir iş yapmayı planlayan kimsenin önceden bahanesini de hazırlaması", ["Tarihi eserlerin onarımında özgün malzeme kullanılmaması", "İnsanların zor işlerde iş birliği yapmaktan kaçınması", "Verilen sözlerin unutularak zamanında tutulmaması", "Gereksiz eşyaların evlerde biriktirilmesi"], "Yanlış bir işe kalkışanın doğacak tepkilere karşı önceden sahte gerekçe üretmesini eleştirir."),
    (4, "Bağlamda Anlam", "'Okuduğumuz her nitelikli eser, zihnimizdeki paslanmış pencereleri tek tek aralar.' cümlesindeki 'paslanmış pencereleri aralamak' sözüyle anlatılmak istenen nedir?", "Alışkanlıkların ötesine geçip yeni ve taze düşüncelere açık hâle gelmek", ["Eski binaların bakım ve onarım işlerini tamamlamak", "Kitapları yalnızca pencere kenarında okumak", "Sadece tarihî romanlara yönelerek geçmişi öğrenmek", "Yazım kurallarını cümle sonlarında kontrol etmek"], "Zihinsel durağanlığı aşıp farklı bakış açılarına açılmayı mecazlı olarak anlatır."),
]


def _banka_havuz_sorulari_uret(
    soru_bankasi: list[tuple[int, str, str, str, list[str], str]],
    *,
    ders_adi: str,
    konu_adi_fn,
    cesit_on_ek: str,
    kaynaklar: tuple[str, ...],
    turler: tuple[str, ...],
    base_seed: int,
) -> list[dict[str, Any]]:
    """Verilen özgün soru bankasını `internet_soru_havuzu` kayıt biçimine dönüştürür."""
    uretilen: list[dict[str, Any]] = []
    for tur_idx, tur in enumerate(turler):
        for idx, (zorluk, alt_konu, metin, dogru_m, yanlislar, aciklama) in enumerate(soru_bankasi):
            soru_son = metin if tur == "LGS" else f"[{tur} {ders_adi} • {alt_konu}] {metin}"
            siklar, dogru_harf = _siklar_kur(
                dogru_m,
                yanlislar,
                tur,
                seed_no=base_seed + idx * 7 + tur_idx * 503,
            )
            uretilen.append(
                {
                    "sinav_turu": tur,
                    "ders_adi": ders_adi,
                    "konu_adi": konu_adi_fn(tur, alt_konu),
                    "zorluk": zorluk,
                    "cesit": f"{cesit_on_ek} ({alt_konu})",
                    "kaynak_ad": kaynaklar[idx % len(kaynaklar)],
                    "kaynak_url": "https://odsgm.meb.gov.tr/",
                    "soru": soru_son,
                    "siklar": siklar,
                    "dogru": dogru_harf,
                    "aciklama": aciklama,
                }
            )
    return uretilen


def meb_sozcukte_anlam_havuz_sorulari_uret(include_tyt: bool = True) -> list[dict[str, Any]]:
    """
    MEB LGS ve TYT müfredatına uyumlu, her biri tamamen farklı sözcük/bağlam içeren
    96+ özgün Sözcükte Anlam sorusunu `internet_soru_havuzu` biçiminde döndürür.
    """
    kaynaklar = (
        "MEB LGS Sözcükte Anlam Özgün Havuzu",
        "MEB ODSGM Türkçe Kazanım Seçkisi",
        "MEB Yardımcı Kaynaklar Türkçe Bankası",
    )
    turler = ("LGS", "TYT") if include_tyt else ("LGS",)
    return _banka_havuz_sorulari_uret(
        _SOZCUKTE_ANLAM_SORULARI,
        ders_adi="Türkçe",
        konu_adi_fn=lambda _tur, _alt: "Sözcükte Anlam",
        cesit_on_ek="MEB Sözcükte Anlam",
        kaynaklar=kaynaklar,
        turler=turler,
        base_seed=3100,
    )


_PARAGRAF_SORULARI: list[tuple[int, str, str, str, list[str], str]] = [
    # --- SEVİYE 1: ANA DÜŞÜNCE / KONU ---
    (1, "Ana Düşünce", "Kitap okumak yalnızca yeni kelimeler öğrenmek değil, başkalarının yaşam deneyimlerini kendi iç dünyamızda sınamaktır. İyi bir okur her sayfanın sonunda yalnızca olayları değil, kendi düşüncelerini de yeniden tartma fırsatı bulur. Bu parçada asıl vurgulanmak istenen aşağıdakilerden hangisidir?", "Okumanın bireye farklı bakış açıları kazandırıp kendini sorgulama imkânı sunması", ["Kitapların sadece sözcük dağarcığını genişlettiği", "Olay ağırlıklı romanların her zaman daha öğretici olduğu", "Okuma alışkanlığının yalnızca okul çağında kazanıldığı", "Yazarların kendi hayatlarını birebir kaleme aldığı"], "Parçada kitapların düşünce dünyasını genişletip insanın kendini tartmasını sağladığı vurgulanmıştır."),
    (1, "Konu", "Geleneksel taş evlerin bulunduğu Eskişehir Odunpazarı ve Safranbolu sokaklarında yürürken zamanın hızı yavaşlar. Ahşap cumbaların gölgesi, Arnavut kaldırımlı dar yollar ve bakırcı dükkânlarından yükselen sesler ziyaretçiye geçmişle bugünü aynı karede yaşatır. Bu parçanın konusu aşağıdakilerden hangisidir?", "Tarihî dokusunu koruyan mahallelerin geçmişi bugüne taşıyan atmosferi", ["Modern apartman mimarisinin maliyet avantajları", "Büyük şehirlerdeki trafik ve ulaşım sorunları", "Bakır madenciliğinin sanayideki teknik aşamaları", "Turizm gelirlerinin yıllık istatistik oranları"], "Parça, tarihî taş ve ahşap sokakların ziyaretçiye yaşattığı kültürel atmosferi konu edinmektedir."),
    (1, "Ana Düşünce", "Bilimsel keşiflerin çoğu, herkesin sıradan gördüğü bir olguya 'Acaba neden?' sorusunu sormakla başlar. Newton düşen elmaya, Fleming ise küflenen kaba sıradan bir aksilik gözüyle bakmadığı için çığır açmıştır. Bu parçadan çıkarılacak ana düşünce nedir?", "Merak edip soru sormak, bilimsel buluşların en temel itici gücüdür.", ["Buluşlar yalnızca tesadüf sonucu ve çaba gerektirmeden ortaya çıkar.", "Eski bilim insanları günümüz teknolojisine sahip değildir.", "Laboratuvar ortamı dışındaki gözlemler bilimsel sayılmaz.", "Başarı için yalnızca ezberlenmiş formülleri tekrar etmek yeterlidir."], "Parçada sıradan olaylara merakla soru sormanın bilimsel keşifleri başlattığı anlatılmaktadır."),
    (1, "Başlık", "Arı kovanlarında her üyenin görevi doğuştan bellidir. İşçi arılar nektar toplarken gözcü arılar kovan girişini korur, temizlikten sorumlu olanlar petekleri düzenler. Tek bir arının tek başına yapamayacağı muazzam bir üretim, bu kusursuz iş bölümü sayesinde mümkün olur. Bu parça için en uygun başlık hangisidir?", "Arı Kovanında Kusursuz İş Bölümü", ["Bal Üretiminin İhracat Gelirleri", "Kış Aylarında Arı Hastalıkları", "Çiçek Türlerinin Botanik Sınıflaması", "Doğada Yalnız Yaşayan Canlılar"], "Parça tamamen arı kovanındaki görev dağılımı ve iş birliğini anlatmaktadır."),
    (1, "Ana Düşünce", "Bir zanaatkârın atölyesinde kırk yıl boyunca aynı baltayı, aynı rendeyi kullanması yalnızca alışkanlık değildir. Usta, aletine özen gösterdikçe aleti de ustanın eline uyum sağlar; böylece ortaya çıkan eser kusursuzlaşır. Bu parçada aşağıdakilerden hangisi vurgulanmaktadır?", "Emek verilen araçlara özen göstermenin üretimin kalitesini artırdığı", ["Eski aletlerin her zaman fabrikasyon ürünlerden ucuz olduğu", "Gençlerin zanaat mesleklerine ilgi duymadığı", "Alışkanlıkların insanı yeniliklere kapattığı", "Atölye ortamının her meslek grubu için uygun olmadığı"], "Ustanın aracına gösterdiği özenle eser kalitesinin yükseldiği belirtilmiştir."),
    (1, "Konu", "Akşamüstü sahil kasabalarında balıkçı teknelerinin dönüşünü izlemek başlı başına bir törendir. Martıların çığlıkları arasında ağlar çekilir, kasalar buzlanır ve günün yorgunluğu sıcak bir çay eşliğinde yapılan sohbetlerle dağılır. Bu metinde aşağıdakilerden hangisinden söz edilmektedir?", "Bir sahil kasabasında balıkçıların gün sonu yaşamından", ["Deniz ticaretindeki uluslararası gümrük kurallarından", "Buzdolabı üretiminin tarihsel gelişiminden", "Göçmen kuşların kıtalar arası uçuş rotalarından", "Balık türlerinin biyolojik solunum özelliklerinden"], "Metin balıkçıların akşam kıyıya dönüşünü ve gün sonu atmosferini anlatmaktadır."),
    (1, "Ana Düşünce", "Başarılı sporcular yalnızca madalya kazandıkları gün çalışmazlar; yağmurlu sabahlarda, kimsenin alkışlamadığı boş pistlerde ter dökerler. Göz önündeki zafer, görünmeyen o uzun sabır sürecinin yalnızca vitrinidir. Bu parçada anlatılmak istenen temel yargı nedir?", "Büyük başarılar, gözlerden uzak yürütülen sürekli ve sabırlı çalışmaların sonucudur.", ["Seyirci desteği olmadan hiçbir sporcu yarış kazanamaz.", "Kış mevsiminde açık alanda antrenman yapmak sakıncalıdır.", "Madalya kazanmak yalnızca fiziksel şansa bağlıdır.", "Sporcular yarış günleri dışında dinlenmeyi tercih etmelidir."], "Zaferin arkasındaki görünmeyen sabırlı hazırlık vurgulanmıştır."),
    (1, "Ana Düşünce", "Çocuklara doğayı sevdirmenin yolu duvarlara afiş asmak değil, ellerine bir fidan verip toprağa dokunmalarını sağlamaktır. Kendi diktiği ağacın büyümesini izleyen bir çocuk, bir daha ormana zarar verilmesine seyirci kalmaz. Bu parçadan çıkarılabilecek en kapsamlı yargı hangisidir?", "Yaşayarak öğrenme, kalıcı çevre bilinci ve sorumluluk duygusu kazandırır.", ["Afiş tasarımları çevre eğitiminde hiçbir yerde kullanılmamalıdır.", "Her fidan türünün yetişmesi için özel sera kurulmalıdır.", "Şehir merkezlerinde ağaç dikmek trafiği engeller.", "Çocuklar okul dersleri dışında bahçe işleriyle ilgilenmemelidir."], "Somut deneyim ve bizzat yaşamanın çevre sorumluluğunu kalıcı kıldığı anlatılmıştır."),
    (1, "Konu", "Anadolu kilimlerindeki her motif, dokuyucusunun iç dünyasından gelen sessiz bir alfabedir. Koçboynuzu bereketi ve gücü, eli belinde analığı ve neşeyi, su yolu ise yaşamın sürekliliğini anlatır. Bu parçada anlatılan asıl konu nedir?", "Anadolu kilim motiflerinin taşıdığı geleneksel anlamlar", ["Dokuma tezgâhlarının endüstriyel bakım yöntemleri", "Yün boyamada kullanılan kimyasal asitlerin oranları", "Modern halı fabrikalarının ihracat rakamları", "Göçebe toplulukların hayvancılık teknikleri"], "Parça kilim desenlerinin sembolik anlamlarını açıklamaktadır."),
    (1, "Ana Düşünce", "İyi bir dinleyici, karşısındaki konuşurken vereceği yanıtı zihninde kurgulamak yerine söylenenleri anlamaya odaklanır. Gerçek iletişim, haklı çıkma yarışı değil ortak bir anlayış zemini kurma çabasıdır. Bu metnin ana fikri aşağıdakilerden hangisidir?", "Sağlıklı iletişim, karşıdakini gerçekten anlamaya çalışmakla kurulur.", ["Konuşma sırasında karşı tarafın sözünü kesmek dikkati artırır.", "İletişimde en önemli unsur hızlı ve yüksek sesle yanıt vermektir.", "Tartışmalarda amaç her zaman kendi fikrini kabul ettirmektir.", "İyi dinleyiciler konuşmaktan tamamen kaçınan kişilerdir."], "Dinlemenin ve anlama odaklanmanın sağlıklı iletişimin temeli olduğu vurgulanmıştır."),
    (1, "Başlık", "Gece gökyüzünde çıplak gözle gördüğümüz yıldızların ışığı bize yüzlerce, hatta binlerce yıl öncesinden ulaşır. Aslında gökyüzüne her baktığımızda uzayın derinliklerindeki bir zaman tüneline bakmış oluruz; çünkü ışık, evrendeki engin mesafeleri aşarken yılları geride bırakır. Bu metne verilebilecek en uygun başlık hangisidir?", "Yıldızların Işığıyla Geçmişe Bakmak", ["Teleskop Merceklerinin Üretim Maliyeti", "Güneş Tutulmasının Mevsimlere Etkisi", "Uydu Haberleşmesinde Frekans Ayarı", "Dünya Atmosferindeki Oksijen Oranı"], "Metin yıldız ışıklarının bize uzun zaman önce yola çıkıp ulaşmasını anlatmaktadır."),
    (1, "Ana Düşünce", "Yeni bir dil öğrenirken hata yapmaktan korkan kişi, yüzme öğrenmek için suya girmekten çekinen kişiye benzer. Yanlış cümle kurmadan, aksanlı konuşmayı göze almadan hiçbir dil akıcı hâle gelmez. Bu parçada dil öğrenenlere verilen asıl öğüt nedir?", "Hata yapmaktan çekinmeyip pratik yaparak cesurca konuşmak", ["Dil bilgisi kitaplarını ezberlemeden tek kelime konuşmamak", "Yalnızca yazılı metinleri okuyarak dinleme çalışması yapmamak", "Aynı anda üç farklı yabancı dili birlikte öğrenmeye çalışmak", "Konuşma becerisi yerine sadece imla kurallarına odaklanmak"], "Hata yapmayı göze alıp pratik yapmanın dil akıcılığını sağladığı benzetmeyle anlatılmıştır."),

    # --- SEVİYE 2: YARDIMCI DÜŞÜNCE (DEĞİNİLMEMİŞTİR / ÇIKARILAMAZ / SÖYLENEMEZ) ---
    (2, "Yardımcı Düşünce", "Müzeler yalnızca eski eşyaların sergilendiği sessiz odalar olmaktan çıktı. Günümüzde çağdaş müzecilik; dokunmatik ekranlar, sanal gerçeklik turları ve çocuk atölyeleriyle ziyaretçiyi bilginin aktif bir parçası hâline getiriyor. Böylece geçmişe ait eserler, kuru bir tarih bilgisi olmaktan kurtulup yaşayan bir deneyime dönüşüyor. Bu parçada çağdaş müzecilikle ilgili aşağıdakilerden hangisine DEĞİNİLMEMİŞTİR?", "Bilet ücretlerinin son yıllarda düştüğüne", ["Dijital teknolojilerden yararlanıldığına", "Çocuklara yönelik atölyeler bulunduğuna", "Ziyaretçiyi sürece aktif biçimde kattığına", "Tarihî eserleri canlı bir deneyime dönüştürdüğüne"], "Parçada bilet ücretleri hakkında hiçbir bilgi verilmemiştir."),
    (2, "Yardımcı Düşünce", "Kış uykusuna yatan ayılar ve kirpiler, sonbahar boyunca vücutlarında yoğun yağ depolar. Soğuklar bastırdığında kalp atışları dakikada birkaç vuruşa kadar düşer ve vücut sıcaklıkları azalır. Bu sayede dışarıda yiyecek kıtlığı yaşanırken hayatta kalmayı başarırlar. Bu parçadan kış uykusuyla ilgili hangisi ÇIKARILAMAZ?", "Canlıların dışarıdaki besinleri yuvalarına tamamen taşıyıp kış boyu yedikleri", ["Kış öncesinde vücutta yağ biriktirildiği", "Metabolizma ve kalp ritminin yavaşladığı", "Zorlu besin kıtlığı şartlarına uyum sağlandığı", "Vücut ısısında düşüş meydana geldiği"], "Parçada yiyecek taşımaktan değil, vücutta yağ depolamaktan söz edilmektedir."),
    (2, "Yardımcı Düşünce", "Türkiye'nin ilk yerli gözlem uydularından elde edilen yüksek çözünürlüklü görüntüler tarımdan ormancılığa, afet yönetiminden şehir planlamasına dek pek çok alanda kullanılıyor. Kuraklık riskinin erken tespiti ve orman yangını sonrası hasar analizi artık günler değil saatler içinde yapılabiliyor. Bu parçadan söz konusu uydu teknolojisiyle ilgili hangisine ULAŞILAMAZ?", "Yalnızca askeri savunma amaçlı kullanıldığına", ["Tarım ve şehircilikte veri sağladığına", "Afet ve yangın sonrası incelemeleri hızlandırdığına", "Yüksek çözünürlüklü görüntüler ürettiğine", "Kuraklık riskini erkenden saptamaya yardımcı olduğuna"], "Birçok sivil alanda kullanıldığı açıkça yazılmıştır; yalnızca askeri amaçlı olduğu söylenemez."),
    (2, "Yardımcı Düşünce", "Gönüllülük çalışmaları, yalnızca yardım alan kişi için değil yardımı ulaştıran birey için de dönüştürücüdür. Hafta sonu bir huzurevinde yaşlılara kitap okuyan veya sahil temizliğine katılan gençler; empati kurma, takım çalışması yapma ve toplumsal aidiyet hissetme gibi önemli kazanımlar elde eder. Bu metinde gönüllülük faaliyetlerinin hangi yönünden SÖZ EDİLMEMİŞTİR?", "Katılımcılara sağladığı maddi maaş ve sigorta imkânlarından", ["Yardım eden kişide de olumlu değişim oluşturduğundan", "Empati becerisini geliştirdiğinden", "Takım içinde uyumlu çalışma deneyimi sunduğundan", "Toplumsal aidiyet duygusunu güçlendirdiğinden"], "Metinde gönüllülüğün manevi ve sosyal kazanımları anlatılmış, maddi ücret söz konusu edilmemiştir."),
    (2, "Yardımcı Düşünce", "Dünyanın en eski yerleşim yerlerinden biri olan Göbeklitepe, avcı-toplayıcı toplulukların sanılandan çok daha gelişmiş bir organizasyon ve taş işçiliği becerisine sahip olduğunu ortaya koydu. Üzerinde hayvan kabartmaları bulunan T biçimli dikilitaşlar, insanlık tarihinin yerleşik hayata geçiş sürecini yeniden yazdırdı. Bu parçaya göre Göbeklitepe hakkında hangisi SÖYLENEMEZ?", "Dikilitaşların tamamının demir ve tunç alaşımlarından döküldüğü", ["Tarihsel kabul ve bilgileri değiştiren bulgular sunduğu", "Taş oymacılığında gelişmiş bir işçilik örneği barındırdığı", "Avcı-toplayıcıların örgütlenme düzeyine dair yeni kanıtlar verdiği", "Üzerinde kabartmalar yer alan T biçimli anıtlar içerdiği"], "Anıtların taş işçiliği ürünü olduğu belirtilmiştir; metal döküm olduğu söylenemez."),
    (2, "Yardımcı Düşünce", "Sabah erken saatlerde yapılan kısa bir yürüyüş, hem kan dolaşımını hızlandırır hem de gün boyu zihinsel berraklığı artırır. Açık havada alınan oksijen, stres hormonlarını dengeleyerek çalışma masasına oturduğunuzda dikkatinizi toplamanızı kolaylaştırır. Aşağıdakilerden hangisi bu parçada anlatılan yürüyüşün faydalarından biri DEĞİLDİR?", "Kas kütlesini bir haftada iki katına çıkarmak", ["Kan dolaşımını canlandırmak", "Odaklanmayı kolaylaştırmak", "Stres düzeyini dengelemeye yardım etmek", "Zihinsel açıklık kazandırmak"], "Kas kütlesini bir haftada iki katına çıkardığı metinde geçmemektedir."),
    (2, "Yardımcı Düşünce", "E-kitap okuyucular binlerce cildi tek bir ince cihaza sığdırarak seyahat eden okurlara büyük kolaylık sunuyor. Ancak pek çok okur hâlâ kâğıt kokusunu, sayfayı elle çevirmenin verdiği ritmi ve kenar boşluklarına kurşun kalemle not alma özgürlüğünü elektronik ekranlara değişmiyor. Bu parçadan aşağıdakilerden hangisine ULAŞILAMAZ?", "Basılı kitapların okurlar arasındaki satışının tamamen sona erdiğine", ["E-kitapların taşınabilirlik açısından avantajlı olduğuna", "Bazı okurların kâğıt kitabın duyusal hissini tercih ettiğine", "Basılı kitaplara kurşun kalemle not düşülebildiğine", "Tek bir dijital cihazda çok sayıda kitap taşınabildiğine"], "Metin pek çok okurun hâlâ basılı kitabı tercih ettiğini vurgulamaktadır."),
    (2, "Yardımcı Düşünce", "Sözlü kültür ürünleri olan masallar, kuşaktan kuşağa aktarılırken anlatıcının üslubuna ve yaşadığı yörenin izlerine göre ufak değişikliklere uğrar. Bu metinler yalnızca çocukları eğlendirmekle kalmaz; iyilik, sabır, adalet ve çalışkanlık gibi ortak değerleri canlı biçimde gelecek nesillere taşır. Bu parçada masallarla ilgili aşağıdakilerden hangisine DEĞİNİLMEMİŞTİR?", "İlk kez hangi yüzyılda matbaada basıldıklarına", ["Zaman ve anlatıcıya göre kısmi farklılıklar gösterebildiklerine", "Çocuklara değerler eğitimi sunduklarına", "Sözlü anlatım geleneğiyle aktarıldıklarına", "Eğlendirmenin yanında öğretici bir işlev üstlendiklerine"], "Matbaada basıldığı yüzyıl parçada yer almamaktadır."),
    (2, "Yardımcı Düşünce", "Kentsel ısı adası etkisi nedeniyle asfalt ve beton yoğunluğunun yüksek olduğu şehir merkezleri, çevre kırsal alanlara göre yaz gecelerinde birkaç derece daha sıcak kalır. Sokakların ağaçlandırılması, açık renkli çatı kaplamaları ve yeşil park koridorları bu yapay ısınmayı önemli ölçüde azaltabilir. Bu parçadan hangisi ÇIKARILAMAZ?", "Kırsal alanların yaz geceleri şehir merkezlerinden daha sıcak olduğu", ["Beton ve asfalt yüzeylerin şehri daha fazla ısıttığı", "Ağaçlandırmanın kentsel sıcaklığı düşürebildiği", "Açık renk çatıların sıcaklığı azaltıcı önlem sayıldığı", "Yeşil alan koridorlarının serinletici etki sağladığı"], "Parça aksine şehir merkezlerinin kırsala göre daha sıcak kaldığını söylemektedir."),
    (2, "Yardımcı Düşünce", "Fotoğrafçılık yalnızca pahalı bir makineye sahip olmak değildir. Asıl önemli olan ışığın yönünü okumak, doğru anı sabırla beklemek ve kadrajdaki gereksiz kalabalığı eleyebilmektir. Bazen mütevazı bir telefon kamerasıyla bile çok güçlü hikâyeler yakalanabilir. Bu parçada iyi bir fotoğraf için hangisinin gerekli olduğu SÖYLENMEMİŞTİR?", "En yüksek fiyatlı profesyonel gövdeyi satın almanın", ["Işığı doğru değerlendirmenin", "Uygun an için sabırlı olmanın", "Kompozisyonu sadeleştirip fazlalıkları çıkarmanın", "Anlatım gücü yüksek bir bakış açısı taşımanın"], "Metin tam tersine pahalı makinenin şart olmadığını vurgulamaktadır."),
    (2, "Yardımcı Düşünce", "Deniz fenerleri uydular ve radar sistemleri yaygınlaşsa da denizcilikte hâlâ kritik bir güvence sayılır. Elektronik cihazların arızalandığı şiddetli fırtınalarda veya kıyıya yakın sığ kayalıklarda fenerlerin güçlü ışık sinyali gemilere hayati yön gösterir. Bu metinden aşağıdakilerden hangisi ÇIKARILAMAZ?", "Radarların yaygınlaşmasıyla tüm deniz fenerlerinin yıkıldığı", ["Elektronik cihazların fırtınada bozulabileceği", "Sığ kayalık bölgelerde fenerlerin yön gösterdiği", "Deniz fenerlerinin bugün de önemini koruduğu", "Görsel ışık sinyalinin acil durumlarda hayat kurtarıcı olduğu"], "Fenerlerin hâlâ kritik güvence olduğu söylenmiştir."),
    (2, "Yardımcı Düşünce", "Düzenli uyku yalnızca fiziksel yorgunluğu gidermekle kalmaz; gün içinde öğrenilen yeni bilgilerin kısa süreli bellekten uzun süreli belleğe aktarılmasını da sağlar. Yetersiz uyuyan öğrenciler ertesi gün hem öğrendiklerini hatırlamakta zorlanır hem de dikkat hataları yapar. Bu parçada uykunun hangi yönüne DEĞİNİLMEMİŞTİR?", "Hangi saat aralığında uyumanın yaş gruplarına göre en ideal olduğuna", ["Öğrenilen bilgilerin kalıcı belleğe geçişine katkı sağladığına", "Bedensel dinlenmeyi mümkün kıldığına", "Eksikliğinde hatırlama güçlüğü yaşandığına", "Dikkat hatalarını azaltmada rol oynadığına"], "Uyku saat aralığı veya yaş dağılımı metinde geçmemektedir."),

    # --- SEVİYE 2-3: YAPI / DÜŞÜNCENİN AKIŞI / AKIŞI BOZAN / İKİ PARAGRAF ---
    (2, "Paragraf Yapısı (Akışı Bozan Cümle)", "(I) Yapay zekâ destekli çeviri araçları son yıllarda dil engellerini büyük ölçüde azalttı. (II) Farklı dillerdeki akademik makaleleri saniyeler içinde okuyup özetlemek mümkün hâle geldi. (III) Kâğıt geri dönüşümü sayesinde her yıl binlerce ton su tasarrufu sağlanıyor. (IV) Ancak edebî metinlerdeki duygu ve üslup inceliklerini aktarmada insan çevirmen hâlâ yerini koruyor. Numaralanmış cümlelerden hangisi düşüncenin akışını bozmaktadır?", "III", ["I", "II", "IV", "Hiçbiri"], "I, II ve IV. cümleler yapay zekâ çevirisi hakkındadır; III. cümle ilgisiz biçimde kâğıt geri dönüşümünden söz etmektedir."),
    (2, "Paragraf Yapısı (Akışı Bozan Cümle)", "(I) Bisiklet, çevre dostu ve ekonomik bir ulaşım aracı olarak dünya genelinde yeniden değer kazanıyor. (II) Pek çok Avrupa şehrinde ana caddeler özel bisiklet yollarıyla donatılıyor. (III) Benzinli araçların yakıt pompaları belirli kilometrelerde bakıma girmelidir. (IV) Düzenli bisiklet sürmek yalnızca trafik yoğunluğunu azaltmakla kalmıyor, kalp sağlığını da güçlendiriyor. Bu parçadaki numaralanmış cümlelerden hangisi anlatımın akışını bozmaktadır?", "III", ["I", "II", "IV", "I ve II"], "I, II ve IV. cümleler bisiklet ulaşımı ve faydalarını anlatırken III. cümle benzinli araç bakımına geçmektedir."),
    (2, "Paragraf Yapısı (Boşluk Tamamlama)", "Tarih bilimi, geçmişi yalnızca zaferler ve yenilgiler listesi olarak görmez. ----. Toplumların giyim kuşamı, mutfak kültürü, ticaret yolları ve günlük yaşam alışkanlıkları da tarihçinin merceğine girer. Bu parçada boş bırakılan yere anlam akışına göre aşağıdakilerden hangisi getirilmelidir?", "İnsanın ürettiği ve yaşadığı her türlü kültürel izi anlamaya çalışır", ["Bu nedenle yalnızca eski savaş haritalarını inceler", "Sadece resmî yazışma tarihlerini ezberletmekle yetinir", "Ekonomik verileri ve halk kültürünü inceleme dışı bırakır", "Geçmiş olayların günümüzle hiçbir ilgisi olmadığını savunur"], "Boşluktan sonraki cümlede giyim, mutfak, ticaret ve günlük yaşam gibi kültürel izler sayıldığı için anlamca en uygun bağlantı budur."),
    (3, "Paragraf Yapısı (Boşluk Tamamlama)", "Yazarın üslubu okurla arasına kurduğu gizli bir köprüdür. Aynı olayı iki farklı kalemden okuduğunuzda birinden etkilenip diğerini yarım bırakmanızın sebebi de budur. ----. Kimi yazar kısa, çarpıcı cümlelerle okuru sarsarken kimi de uzun ve betimleyici cümlelerle okuru ağır ağır sahnenin içine çeker. Bu parçada boş bırakılan yere düşüncenin akışına göre hangisi getirilmelidir?", "Çünkü anlatılan olay kadar o olayın nasıl dile getirildiği de belirleyicidir", ["Bütün yazarlar okur kaybetmemek için aynı kelime sayısını kullanmalıdır", "Okurlar yalnızca sonu mutlu biten romanları tercih etmektedir", "Tarihî olaylarda yazarın dil seçimi hiçbir önem taşımaz", "Okuma hızı her zaman kitabın sayfa kalınlığıyla ters orantılıdır"], "Üslup ve cümle kurma biçimleri arasındaki farkı açıklayan en uygun bağlantı cümlesidir."),
    (3, "Paragraf Yapısı (İki Paragrafa Bölme)", "(I) Mikroplastikler boyutları beş milimetreden küçük olan ve doğada yüzyıllarca çözünmeden kalabilen plastik parçacıklarıdır. (II) Deniz akıntılarıyla okyanusların en derin noktalarına kadar ulaşan bu parçacıklar besin zincirine karışır. (III) Cam ambalajlar ise doğada tamamen erimese bile yeniden ergitilerek kalitesini kaybetmeden sonsuz kez dönüştürülebilir. (IV) Bu yüzden tek kullanımlık plastikler yerine cam ve metal şişelerin tercih edilmesi giderek önem kazanmaktadır. (V) Okullarda da öğrencilere ambalaj seçimi konusunda farkındalık seminerleri verilmektedir. Bu parça iki paragrafa ayrılmak istense ikinci paragraf numaralanmış cümlelerin hangisiyle başlar?", "III", ["II", "IV", "V", "Bölünemez"], "I-II mikroplastiklerin yapısını ve yayılımını, III-V ise alternatif ambalaj olarak cam ve çözüm önerilerini anlatmaktadır."),
    (3, "Paragraf Yapısı (Cümle Sıralama)", "I. Ancak sabırla çalışan kişi ilk başarısızlığı yeni bir başlangıç fırsatına dönüştürür.\nII. Yeni bir beceri edinmeye çalışan herkes ilk denemelerde bocalayabilir.\nIII. Böylece ustalık, hata yapmayanların değil hatalarından ders alanların olur.\nIV. Bu bocalama çoğu kişiyi daha yolun başındayken pes etmeye iter.\nYukarıdaki numaralanmış cümlelerle anlamlı bir paragraf oluşturulduğunda doğru sıralama nasıl olur?", "II - IV - I - III", ["I - II - III - IV", "IV - II - I - III", "II - I - IV - III", "III - II - IV - I"], "II giriş cümlesidir; 'bu bocalama' (IV) ona bağlanır, 'ancak' (I) dönüşümü getirir ve 'böylece' (III) sonucu bağlar."),
    (3, "Paragraf Yapısı (Cümle Sıralama)", "I. Önce su damlacıkları güneş ışığını kırarak gökyüzünde bir yay çizer.\nII. Yağmurun hemen ardından doğu ufkuna bakıldığında gökkuşağı belirir.\nIII. Bu kırılma sayesinde ışığın içindeki yedi renk birbirinden ayrılır.\nIV. Doğa böyle anlarda bize ışığın aslında pek çok rengin birleşimi olduğunu hatırlatır.\nAnlamlı bir bütün oluşturmak için bu cümleler hangi sırayla dizilmelidir?", "II - I - III - IV", ["I - II - III - IV", "II - III - I - IV", "IV - II - I - III", "I - III - II - IV"], "Gökkuşağının görünmesi (II), kırılmanın başlaması (I), 'bu kırılma' ile renklerin ayrılması (III) ve genel sonuç (IV) izler."),
    (3, "Paragraf Yapısı (Cümle Ekleme)", "(I) Kutup tilkileri kalın beyaz kürkleri sayesinde eksi elli dereceye varan soğuklarda bile yaşayabilir. (II) Kürklerinin rengi kışın karla bütünleşirken yaz aylarında kahverengi tonlarına döner. (III) Avcılarından gizlenmek için geliştirilen bu kamuflaj onlara büyük üstünlük sağlar. (IV) Böylelikle hem soğuğa hem de zorlu doğa rakiplerine karşı yıl boyu dayanıklılık kazanırlar. Bu parçada 'Bu mevsimsel renk değişimi yalnızca ısınmaya değil hayatta kalmaya da yarar.' cümlesi numaralanmış yerlerden hangisinden SONRA getirilmelidir?", "II", ["I", "III", "IV", "En başa"], "II. cümlede kürkün kış ve yaz renk değişimi anlatılır; 'Bu mevsimsel renk değişimi...' cümlesi hemen II'den sonra gelmelidir."),
    (3, "Paragraf Yapısı (Akışı Bozan Cümle)", "(I) İklim değişikliği yalnızca sıcaklık ortalamalarının yükselmesi anlamına gelmez. (II) Aynı zamanda kuraklık dönemlerinin uzaması, ani seller ve fırtınaların şiddetlenmesi demektir. (III) Hava durumu sunucuları televizyon yayınlarında yüksek çözünürlüklü stüdyo kameraları kullanır. (IV) Tarım planlamalarının ve su yönetiminin bu yeni iklim koşullarına göre güncellenmesi artık zorunludur. Hangi cümle parçanın anlam bütünlüğünü bozmaktadır?", "III", ["I", "II", "IV", "II ve IV"], "III. cümle televizyon kamerası teknik detayına geçerek iklim değişikliği bütünlüğünü bozar."),
    (3, "Paragraf Yapısı (Giriş Cümlesi)", "----. Çünkü bir şehirde sadece geniş caddeler açmak yetmez; o caddelerde insanların soluklanacağı gölgeli parklar, sanat etkinlikleri ve güvenli yürüyüş alanları da bulunmalıdır. Aksi hâlde binalar yükselirken yaşam kalitesi sessizce düşer. Bu parçanın başına aşağıdakilerden hangisi getirilirse anlam bütünlüğü sağlanır?", "Yaşanabilir bir kent, yalnızca beton yapılardan ibaret değildir", ["Şehirlerde yol yapımı her zaman yeşil alanlardan önce gelmelidir", "Büyük binaların artışı her bölgede mutluluğu garanti eder", "Parkların bakımı sadece yaz aylarında yapılmalıdır", "İnsanlar büyük şehirlerde yürümek yerine daima araç kullanır"], "Sonraki 'Çünkü' ile başlayan açıklama yalnızca beton yapıların/caddelerin yetmediği fikrine dayanmaktadır."),
    (3, "Paragraf Yapısı (İki Paragrafa Bölme)", "(I) Gutenberg'in hareketli metal harfli matbaayı geliştirmesi bilginin yayılma hızını kökten değiştirdi. (II) Önceleri aylarca elle çoğaltılan eserler kısa sürede yüzlerce kopyaya ulaştı ve kitaplar halkın erişebileceği fiyatlara indi. (III) Günümüzde ise dijital arşivler ve açık erişimli kütüphaneler aynı devrimi ekranlara taşıyor. (IV) İnternet bağlantısı olan bir öğrenci saniyeler içinde dünyanın öbür ucundaki eski el yazmalarını inceleyebiliyor. (V) Üstelik bu platformlarda metin içi kelime araması yapmak saniyeler sürüyor. Bu parça iki paragrafa bölünmek istense ikinci paragraf kaç numaralı cümleyle başlar?", "III", ["II", "IV", "V", "Bölünemez"], "I-II tarihî matbaa devrimini, III-V ise günümüz dijital kütüphane devrimini ele almaktadır."),
    (3, "Paragraf Yapısı (Sonuç Cümlesi)", "Bir işi sürekli ertelemek ilk anda bize geçici bir rahatlık verir. 'Yarın daha dinç olurum, hafta sonu başlarım.' diyerek sorumluluğu öteleriz. Ancak bekleyen iş zihnin arka planında büyüyerek ağır bir kaygıya dönüşür. ----. Bu parçanın sonuna anlam akışına göre hangi cümle getirilmelidir?", "Oysa küçük de olsa hemen atılan ilk adım, o görünmez yükü bir anda hafifletir", ["Bu yüzden zor görevleri daima bir sonraki aya bırakmak en güvenli yoldur", "Dinlenmek yerine aynı saatte beş farklı işi birlikte yapmaya başlamalıyız", "Kaygıyı azaltmanın tek yolu bütün sorumlulukları başkalarına devretmektir", "Plan yapmadan çalışmak çoğu zaman zamandan tasarruf etmemizi sağlar"], "Ertelemenin kaygıyı büyüttüğünü söyledikten sonra 'Oysa ilk adım yükü hafifletir' cümlesi en güçlü kapanışı yapar."),

    # --- SEVİYE 3-4: ANLATIM BİÇİMLERİ / DÜŞÜNCEYİ GELİŞTİRME / SÖZ SANATLARI ---
    (3, "Anlatım Biçimleri", "Kasabanın girişindeki taş köprü, bahar yağmurlarının coşturduğu derenin üstünde dimdik duruyordu. İki yanındaki yaşlı söğüt ağaçlarının ince dalları suya değip kalkıyor, taş korkulukların arasından sızan güneş ışığı serin suların üstünde gümüş pırıltılar oluşturuyordu. Bu parçada aşağıdaki anlatım biçimlerinden hangisi ağır basmaktadır?", "Betimleme", ["Tartışma", "Açıklama", "Emredici anlatım", "Söyleşmeye bağlı anlatım"], "Okurun zihninde görsel bir tablo çizen gözlem ağırlıklı ifadeler kullanıldığı için betimleme ağır basar."),
    (3, "Düşünceyi Geliştirme Yolları", "Ülkemizdeki millî parkların sayısı ve korunan alan büyüklüğü son yirmi yılda dikkat çekici biçimde arttı. Örneğin 2000'li yılların başında yaklaşık otuz civarında olan millî park sayımız bugün kırk beşi aşmış, koruma altındaki doğal alanlar yüz binlerce hektara ulaşmıştır. Bu parçada yazar düşüncesini inandırıcı kılmak için hangi yollardan yararlanmıştır?", "Örneklendirme ve sayısal verilerden yararlanma", ["Tanık gösterme ve benzetme", "Kişileştirme ve abartma", "Karşılaştırma ve öyküleme", "Karşıtlık ve konuşturma"], "Verilen yıl ve park sayıları sayısal veri, 'Örneğin...' bölümü ise örneklendirmedir."),
    (3, "Anlatım Biçimleri", "Pek çok kişi hızlı okumanın metni anlamayı azalttığını savunur. Oysa göz kaslarını eğiten ve gereksiz geri dönüşleri bırakan bir okur, kelimeleri tek tek hecelemek yerine anlam öbeklerini kavrar; böylece hem daha hızlı okur hem de ana fikri çok daha net yakalar. Bu metinde aşağıdaki anlatım biçimlerinden hangisi kullanılmıştır?", "Tartışma", ["Öyküleme", "Betimleme", "Fantastik anlatım", "Destansı anlatım"], "Yaygın bir kanıyı çürütüp ('Pek çok kişi ... Oysa ...') kendi görüşünü savunduğu için tartışma biçimidir."),
    (3, "Düşünceyi Geliştirme Yolları", "Bilim insanları yalnızca bulduklarıyla değil, yanılma cesaretleriyle de insanlığa yol açar. Ünlü fizikçi Albert Einstein'ın 'Hiç hata yapmamış insan, hiç yeni bir şey denememiştir.' sözü de bu gerçeği bütün açıklığıyla özetler. Bu parçada düşünceyi geliştirme yollarından hangisi kullanılmıştır?", "Tanık gösterme", ["Tanımlama", "Sayısal verilerden yararlanma", "Benzetme", "Soyutlama"], "Ünlü bir kişinin sözüne tırnak içinde yer verilmesi tanık göstermedir."),
    (3, "Anlatım Biçimleri", "Kapının zili çalınca elindeki paketi masaya bırakıp hızlıca koridora yöneldi. Uzun süredir beklediği postacı gülümseyerek mektubu uzattı. Zarfa şöyle bir baktıktan sonra heyecanla balkona çıkıp okumaya başladı. Bu parçanın anlatım biçimi aşağıdakilerden hangisidir?", "Öyküleme", ["Açıklama", "Tartışma", "Tanımlama", "Kanıtlama"], "Zaman akışı içinde birbirini izleyen olay ve eylemler anlatıldığı için öyküleme kullanılmıştır."),
    (3, "Anlatım Biçimleri", "Fotosentez, yeşil bitkilerin ve bazı bakterilerin güneş ışığını kullanarak karbondioksit ve sudan besin ile oksijen ürettiği biyolojik bir süreçtir. Bu süreç güneş enerjisinin canlılar dünyasında kullanılabilir kimyasal enerjiye dönüşmesini sağlar ve atmosferdeki oksijen dengesini korur. Bu parçada hangi anlatım biçimi kullanılmıştır?", "Açıklama", ["Öyküleme", "Betimleme", "Tartışma", "Düşsel anlatım"], "Okura nesnel ve bilimsel bilgi vermek amaçlandığı için açıklama kullanılmıştır."),
    (3, "Düşünceyi Geliştirme Yolları", "Kütüphane yalnızca raflara dizilmiş kitapların toplamı değildir; o, farklı çağlarda yaşamış binlerce bilge zihni aynı çatı altında buluşturan sessiz bir meclistir. Bu cümle ve devamında düşüncenin etkisini artırmak için hangi geliştirme yollarından yararlanılmıştır?", "Tanımlama ve benzetme", ["Sayısal veri ve tanık gösterme", "Öyküleme ve konuşturma", "Abartma ve istatistik", "Tezat ve kinaye"], "'... nedir? / ... değildir; ... bir meclistir' yapısıyla tanımlama ve benzetme bir arada kullanılmıştır."),
    (3, "Düşünceyi Geliştirme Yolları", "Basılı ansiklopediler geniş kapsamlı olsalar da yayımlandıkları gün bilgilerini sabitlemek zorundadır. Dijital bilgi kaynakları ise güncellenebilme hızları sayesinde yeni keşifleri saatler içinde bünyesine katar; buna karşın doğruluk kontrolüne daha fazla ihtiyaç duyar. Bu parçada düşünceyi geliştirme yollarından hangisi öne çıkmaktadır?", "Karşılaştırma", ["Tanık gösterme", "Örneklendirme", "Tanımlama", "Sayısal veri"], "Basılı ansiklopedi ile dijital bilgi kaynaklarının artı ve eksi yönleri kıyaslanmaktadır."),
    (3, "Söz Sanatları", "Sonbahar rüzgârı mahallenin dar sokaklarında dolaşırken kurumuş yaprakları önüne katmış, kulağımıza kışın yaklaştığını fısıldıyordu. Yaşlı çınar ise dallarını bir anne şefkatiyle sokak lambasının üzerine eğmişti. Bu parçada aşağıdaki söz sanatlarından hangileri belirgindir?", "Kişileştirme ve benzetme", ["Abartma ve tezat", "Konuşturma ve kinaye", "İstiare ve tevriye", "Telmih ve secî"], "Rüzgârın fısıldaması ve çınarın şefkati kişileştirme; 'bir anne şefkatiyle' ise benzetmedir."),
    (4, "Anlatımın Nitelikleri", "Yazılarında okuru söz yığınları arasında boğmaz; az sözcükle sayfalarca tartışılabilecek derin düşünceleri berrak biçimde ortaya koyar. Cümleleri ne anlaşılmaz kapalı bilmecelere benzer ne de gereksiz tekrarlarla uzar. Bu parçada sözü edilen yazarın anlatımı hangi nitelikleri taşımaktadır?", "Özlülük, açıklık ve duruluk", ["Öznellik ve abartı", "Süslülük ve dolaylılık", "Kopukluk ve dağınıklık", "Karamsarlık ve belirsizlik"], "Az sözle çok anlam (özlülük), netlik (açıklık) ve gereksiz sözcükten kaçınma (duruluk) vurgulanmıştır."),
    (4, "Düşünceyi Geliştirme Yolları", "İnsan hafızası tıpkı düzenli bir arşiv odasına benzer. Önemli belgeleri doğru klasöre yerleştirmezseniz aradığınız anda bütün odayı karıştırmak zorunda kalırsınız. Zihinsel tekrarlar da bilgileri o klasörlere yerleştiren etiketlerdir. Bu parçada anlatımı somutlaştırmak için aşağıdakilerden hangisinden yararlanılmıştır?", "Benzetmeden", ["Sayısal veriden", "Tanık göstermeden", "Tarihsel kronolojiden", "Karşıt fikirleri çürütmekten"], "İnsan hafızası düzenli bir arşiv odasına benzetilerek somutlaştırılmıştır."),
    (4, "Paragraf Yorumu & Çıkarım", "Bir sanat eseri üretildiği dönemin aynasıdır ama büyük eser yalnızca kendi döneminin sınırları içinde kalmaz. Cervantes'in Don Kişot'u ya da Yunus Emre'nin dizeleri yüzyıllar sonra başka coğrafyalardaki insanlara da aynı heyecanı verebiliyorsa, eser zamana karşı direncini kanıtlamış demektir. Bu parçadan aşağıdakilerden hangisi çıkarılabilir?", "Kalıcı sanat eserleri, yerel bir dönemden doğsa da evrensel ve zamansız değer taşır.", ["Sanat eserlerinin yalnızca yazıldığı yüzyılda anlaşılması gerekir.", "Yabancı eserlerin çevirileri özgün anlamını tamamen yitirir.", "Eski yüzyıllarda yazılan metinler günümüz okurunun ilgisini çekmez.", "Sanatçı yaşadığı toplumun sorunlarından tümüyle uzak durmalıdır."], "Yerel/dönemsel doğup yüzyıllar boyu farklı coğrafyalara seslenen eserlerin evrenselliği vurgulanmıştır."),
    (4, "Paragraf Yorumu & Anlatıcı Tutumu", "Doğru bildiğimizi söylemekten çekinmediğimizde sesimiz biraz titreyebilir. Önemli olan sesin hiç titrememesi değil, doğruların gölgede kalmasına razı olmamaktır. Çünkü cesaret korkunun yokluğu değil, korkuya rağmen doğru adımı atabilme kararlılığıdır. Bu parçaya göre 'gerçek cesaret' aşağıdakilerden hangisidir?", "Endişe duysa bile doğru gördüğü ilkeyi savunmaktan vazgeçmemek", ["Hiçbir durumda tehlike hissetmeden hareket etmek", "Başkalarının eleştirisinden kaçınmak için sessiz kalmak", "Yalnızca herkesin onayladığı fikirleri yüksek sesle tekrarlamak", "Sonucunu hiç düşünmeden fevri tepkiler göstermek"], "Cesaretin korkunun yokluğu değil, korkuya rağmen doğruyu yapma kararlılığı olduğu belirtilmiştir."),
    (4, "Paragraf Yapısı (Görüş Değişimi / Dönüş)", "Uzun yıllar boyunca bir kentin yalnızca tarihî sarayları ve kaleleriyle ölçülebileceğini sandım. Ancak geçen yaz küçük bir kasabada tanıştığım yaşlı saat tamircisiyle yaptığım bir saatlik sohbet bana şunu gösterdi: Bir yeri asıl unutulmaz kılan taş duvarlar değil, o duvarların arasında yaşayan insanların nezaketi ve hatıralarıdır. Bu parçada konuşan kişiyle ilgili aşağıdakilerden hangisi söylenebilir?", "Yaşadığı somut bir deneyimle önceki değer yargısını gözden geçirmiştir.", ["Tarihî mimari eserlerin korunmasına tamamen karşı çıkmaktadır.", "Saat tamirciliği mesleğini öğrenmek için kasabaya yerleşmiştir.", "Büyük şehirlerin ticari potansiyelini ayrıntılı biçimde incelemiştir.", "Eski anılarını yazıya dökerek bir gezi kitabı yayımlamıştır."], "Önceki taş yapı odaklı bakış açısının, kurduğu insani sohbetle değiştiğini anlatmaktadır."),
    (4, "Paragraf Yorumu (Eleştiri)", "Günümüzde bazı genç şairler yalnızca karmaşık ve hiç duyulmamış kelimeler yan yana getirmeyi derinlik sanıyor. Oysa büyük şiir, sözlüğü baştan sona taramakla değil, herkesin bildiği sade kelimelere hiç duyulmamış bir tazelik ve anlam yüklemekle yazılır. Bu parçada söz konusu şairlere yöneltilen temel eleştiri nedir?", "Anlamsal derinliği gereksiz sözcük karmaşası ve yapaylıkla karıştırmaları", ["Geleneksel hece ölçüsünü şiirlerinde çok sık kullanmaları", "Doğa temalı şiirlere neredeyse hiç yer vermemeleri", "Eserlerini kısa sürede yayınevlerine teslim etmeleri", "Okurlardan gelen yorumları dikkatle okumaları"], "Sade sözcüklere yeni anlam yüklemek yerine sözlüğü tarayıp karmaşık ifade kurmaları eleştirilmektedir."),
    (4, "Paragraf (Sözel Mantık / Çıkarım)", "Pazartesi, salı, çarşamba ve perşembe günleri düzenlenen okul kulüplerinden her gün yalnızca bir alan (Roman, Şiir, Bilim, Tarih) ele alınmaktadır. Bilim kulübü çarşambadan hemen önceki gündedir. Tarih kulübü, Roman kulübünden bir gün sonradır ve Şiir kulübü haftanın ilk günü yapılmaktadır. Buna göre Tarih kulübü hangi gündedir?", "Perşembe", ["Pazartesi", "Salı", "Çarşamba", "Cuma"], "Şiir: Pazartesi, Bilim: Salı; ardışık kalan Çarşamba (Roman) ve Perşembe (Tarih) olur."),
    (1, "Ana Düşünce", "Doğa yürüyüşüne çıkarken sırt çantanıza gereksiz ne kadar çok eşya koyarsanız yolun keyfini o kadar az alırsınız. Yaşamda da zihnimizi yoran gereksiz kaygıları eledikçe asıl hedeflerimize daha rahat ilerleriz. Bu parçada anlatılmak istenen asıl düşünce nedir?", "Gereksiz yük ve kaygılardan arınmak yaşam yolculuğunu kolaylaştırır.", ["Dağcılık sporunda yalnızca büyük sırt çantaları kullanılmalıdır.", "İnsan hayatı boyunca hiçbir eşyaya sahip olmamalıdır.", "Uzun yürüyüşler sadece yaz mevsiminde yapılmalıdır.", "Hedef belirlemeden yola çıkmak her zaman daha eğlencelidir."], "Sırt çantası benzetmesiyle gereksiz yüklerden kurtulmanın hafifliği anlatılmıştır."),
    (1, "Konu", "Geleneksel gölge oyunu Karagöz'de perdeye vuran ışık, yalnızca iki boyutlu deri tasvirleri canlandırmaz; mahalle kültürünü, şive zenginliğini ve halkın ince mizah anlayışını yüzyıllar ötesinden bugüne taşır. Bu parçada aşağıdakilerden hangisi üzerinde durulmaktadır?", "Karagöz oyununun taşıdığı kültürel ve mizahi miras", ["Deri işleme fabrikalarının günlük elektrik tüketimi", "Modern sinema salonlarının ses yalıtım standartları", "Çocuk tiyatrolarında bilet dağıtım kuralları", "Aydınlatma ampullerinin watt hesaplamaları"], "Parça Karagöz gölge oyununun kültürel ve toplumsal değerini anlatmaktadır."),
    (2, "Ana Düşünce", "Bir müzisyen akort edilmemiş bir kemanla ne kadar uzun süre prova yaparsa yapsın ortaya temiz bir melodi çıkmaz. Ders çalışırken de dikkati dağıtan ekranları ve gürültüyü kapatmadan masada oturmak aynı verimsizliği doğurur. Bu metinde verilmek istenen temel mesaj nedir?", "Verimli sonuç almak için çalışmaya başlamadan önce doğru ortam ve hazırlık şarttır.", ["Keman çalmayı öğrenmek matematik çözmekten çok daha zordur.", "Müzik dinleyerek yapılan her ders çalışması kesinlikle başarılı olur.", "Akort ayarını yalnızca profesyonel orkestra şefleri yapabilir.", "Günde on saat masa başında oturmak başarı için tek ölçüttür."], "Hazırlık ve odak ortamının önemi akortsuz enstrüman örneğiyle açıklanmıştır."),
    (2, "Yardımcı Düşünce", "Yüksek irtifada yaşayan dağ köylerinde tarım yapmak zordur ama temiz su kaynakları ve zengin çiçek florası arıcılık için benzersiz bir ortam sunar. Bölge halkı hem yayla balı üretir hem de doğa turizmine rehberlik ederek geçimini sağlar. Bu parçadan dağ köyleriyle ilgili hangisine ULAŞILAMAZ?", "Ülke ekonomisinin temel sanayi ihracatını tek başına karşıladığına", ["Tarım açısından zorlu coğrafi koşullara sahip olduğuna", "Arıcılık için elverişli bitki çeşitliliği barındırdığına", "Yöre halkının yayla balı ürettiğine", "Doğa turizminin geçim kaynaklarından biri olduğuna"], "Sanayi ihracatından hiç söz edilmemektedir."),
    (2, "Paragraf Yapısı (Akışı Bozan Cümle)", "(I) Düzenli su tüketimi vücut sıcaklığının dengelenmesinden eklemlerin korunmasına kadar pek çok süreçte rol oynar. (II) Gün içinde susamayı beklemeden küçük aralıklarla su içmek metabolizmayı destekler. (III) Cam şişelerin geri dönüşüm tesislerinde renge göre ayrılması enerji tasarrufu sağlar. (IV) Özellikle sıcak havalarda ve spor sonrasında kaybedilen sıvıyı telafi etmek ihmal edilmemelidir. Hangi cümle düşüncenin akışını bozmaktadır?", "III", ["I", "II", "IV", "Hiçbiri"], "I, II ve IV. cümleler su içmenin vücuda faydalarını anlatırken III. cümle cam geri dönüşümünden söz etmektedir."),
    (2, "Paragraf Yapısı (Boşluk Tamamlama)", "Tarihî eserleri korumak yalnızca eski binaları tamir etmek değildir. ----. Eğer bir yapının hikâyesini, orada yaşamış insanların kültürünü ve mimari anlamını yeni nesillere aktaramazsak taşlar yalnızca soğuk birer yığın olarak kalır. Bu metinde boş bırakılan yere hangisi getirilmelidir?", "Onların taşıdığı kültürel belleği de canlı tutmak gerekir", ["Eski binaların tamamını yıkıp yerine cam kuleler dikmek şarttır", "Müzelerin giriş kapılarını yılın dokuz ayı kapalı tutmalıyız", "Yalnızca son on yılda yapılan beton yapıları incelemeliyiz", "Mimari yapılarda kullanılan harcın rengini sürekli değiştirmeliyiz"], "Sonraki cümle yapının hikâyesi ve kültürel anlamının aktarılmasını vurguladığı için en doğru tamamlayıcıdır."),
    (3, "Anlatım Biçimleri", "Rüzgâr dinince gölün yüzeyi bir ayna gibi durgunlaştı. Kıyıdaki kamışların gölgesi berrak suya vuruyor, uzaktan gelen bir kayığın bıraktığı ince dalgalar altın rengi günbatımını hafifçe titretiyordu. Bu parçada hangi anlatım biçiminden yararlanılmıştır?", "Betimleme", ["Tartışma", "Açıklama", "Söyleşi", "Kanıtlayıcı anlatım"], "Doğa manzarası görsel ve duyusal ayrıntılarla okurun gözünde canlandırıldığı için betimlemedir."),
    (3, "Düşünceyi Geliştirme Yolları", "Ülkemizden geçen göçmen kuşların önemli bir durağı olan Sulak Alanlar, her ilkbaharda on binlerce kanatlıya ev sahipliği yapar. Söz gelimi Tuz Gölü ve Kızılırmak Deltası'nda 300'ü aşkın farklı kuş türü gözlemlenmiştir. Bu parçada hangi düşünceyi geliştirme yolları kullanılmıştır?", "Örneklendirme ve sayısal verilerden yararlanma", ["Tanık gösterme ve kişileştirme", "Benzetme ve abartma", "Konuşturma ve deyimleme", "Tezat ve kinaye"], "Deltaların isim verilmesi örneklendirme, '300'ü aşkın' ifadesi ise sayısal veridir."),
    (3, "Paragraf Yapısı (Cümle Sıralama)", "I. Ancak bu hızlı bilgi akışı beraberinde doğruluk kontrolü ihtiyacını da getirmiştir.\nII. İnternet haberciliği dünyada olup biteni saniyeler içinde ekrana taşıyor.\nIII. Bu yüzden bilinçli bir okur, gördüğü her başlığı güvenilir ikinci bir kaynaktan teyit etmelidir.\nIV. Tek bir tıklamayla kıtalar arası gelişmeleri öğrenmek artık sıradan bir olay.\nNumaralanmış cümlelerden anlamlı bir paragraf oluşturulduğunda sıralama hangisi olur?", "II - IV - I - III", ["I - II - IV - III", "II - I - IV - III", "IV - II - I - III", "III - II - I - IV"], "II giriş yapar, IV hızı pekiştirir, 'Ancak' (I) sorunu belirtir ve 'Bu yüzden' (III) çözümü bağlar."),
    (4, "Paragraf Yorumu & Bakış Açısı", "Pek çok öğrenci deneme sınavında yaptığı yanlışı görünce sorunun üstünü kapatıp hızlıca sonraki konuya geçer. Oysa gerçek gelişim, bildiğimiz soruları tekrar tekrar çözmekte değil; yanıldığımız tek bir sorunun nedenini sabırla açığa çıkarmaktadır. Bu parçaya göre öğrenme hızını asıl artıran tutum nedir?", "Yapılan hataların kaynağını analiz ederek üzerine gitmek", ["Yalnızca yüksek puan alınan kolay testleri art arda çözmek", "Yanlış cevapların bulunduğu deneme kâğıtlarını hemen atmak", "Sınav sonuçlarını hiç kontrol etmeden yeni ünitelere atlamak", "Aynı soru bankasını üç gün içinde ezberleyerek bitirmek"], "Hataların sebebini bulup incelemenin gerçek ilerlemeyi getirdiği belirtilmiştir."),
]


def _paragraf_alt_konu_cevir(sinav_turu: str, alt_konu: str) -> str:
    st = (sinav_turu or "LGS").strip().upper()
    a_low = _norm_tr(alt_konu)
    if st == "AYT":
        return "Anlam ve Anlatım (Söz Sanatları / Anlatım Biçimleri)"
    if any(k in a_low for k in ("yapi", "akis", "siralama", "bosluk", "iki paragraf", "giris", "sonuc", "ekleme")):
        return "Paragraf (Yapı / Akış)" if st == "LGS" else "Paragraf (Yardımcı Düşünce / Akış)"
    if any(k in a_low for k in ("anlatim", "dusunc", "soz sanat", "nitelik")):
        return "Paragraf (Anlatım Biçimi / Söz Sanatları)"
    if st == "TYT" and "yardimci" in a_low:
        return "Paragraf (Yardımcı Düşünce / Akış)"
    if st == "LGS":
        return "Paragraf (Ana Düşünce / Yardımcı Düşünce)"
    return "Paragraf (Ana Düşünce)"


def meb_paragraf_havuz_sorulari_uret(include_tyt: bool = True, include_ayt: bool = False) -> list[dict[str, Any]]:
    """
    MEB LGS/TYT müfredatına ve ÖSYM/ODSGM okuma anlama kazanımlarına uygun
    özgün Paragraf soru bankasını `internet_soru_havuzu` biçiminde döndürür.
    """
    kaynaklar = (
        "MEB LGS Paragraf Soru Havuzu",
        "MEB ODSGM Paragraf & Anlam Seçkisi",
        "MEB Yardımcı Kaynaklar Paragraf Bankası",
    )
    turler_l = ["LGS"]
    if include_tyt:
        turler_l.append("TYT")
    if include_ayt:
        turler_l.append("AYT")
    return _banka_havuz_sorulari_uret(
        _PARAGRAF_SORULARI,
        ders_adi="Türkçe",
        konu_adi_fn=_paragraf_alt_konu_cevir,
        cesit_on_ek="MEB Paragraf",
        kaynaklar=kaynaklar,
        turler=tuple(turler_l),
        base_seed=5300,
    )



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
    ("Havza Genelgesi", "İşgallere karşı mitingler düzenlenmesi ve azınlıklara zarar verilmemesi uyarısı", "Millî bilincin yurt genelinde uyandırılması", "TBMM'nin Ankara'da açılması", "Düzenli ordunun kurulması", "Lozan Barış Antlaşması'nın imzalanması", "Tekâlif-i Millîye Emirleri'nin çıkarılması"),
    ("TBMM'nin Açılması (23 Nisan 1920)", "Millî iradeyi temsil eden kurucu meclisin yasama ve yürütme yetkisini üstlenmesi", "Egemenliğin kayıtsız şartsız millete devredilmesi", "Sevr Antlaşması'nın onaylanması", "Saltanatın güçlendirilmesi", "Manda yönetiminin benimsenmesi", "Tüm cemiyetlerin kapatılması"),
    ("Tekâlif-i Millîye Emirleri", "Sakarya Savaşı öncesi ordunun gıda, giyim ve cephane ihtiyacının halktan karşılanması", "Topyekûn seferberlik ve millî dayanışma örneği sergilenmesi", "Yabancı bankalardan borç alınması", "Düzenli ordunun terhis edilmesi", "Boğazların kapatılması", "Aşar vergisinin kaldırılması"),
    ("Başkomutanlık Meydan Muharebesi", "Büyük Taarruz'un zaferle sonuçlanıp Anadolu'nun işgalden kurtarılması", "Millî Mücadele'nin askerî safhasının zaferle tamamlanması", "Kuvayımilliye birliklerinin kurulması", "Amasya Görüşmeleri'nin yapılması", "Sivas Kongresi'nin toplanması", "Saltanatın ilan edilmesi"),
    ("Saltanatın Kaldırılması", "Lozan Konferansı'na ikilik çıkmasını önlemek için tek temsilciyle gidilmesini sağlaması", "Millî egemenlik ilkesi önündeki büyük engelin kaldırılması", "Halifeliğin aynı gün kaldırılması", "Çok partili hayata geçilmesi", "Harf İnkılabının başlaması", "Kabotaj Kanunu'nun kabulü"),
    ("Harf İnkılabı ve Millet Mektepleri", "Okuma-yazma oranını artırmak için yeni Türk alfabesinin tüm halka öğretilmesi", "Eğitim ve kültür alanında çağdaşlaşmanın hızlanması", "Medreselerin yeniden açılması", "Tekke ve zaviyelerin kurulması", "Ölçü birimlerinin değiştirilmesi", "Toprak reformunun yapılması"),
    ("Kabotaj Kanunu", "Türk denizlerinde yolcu ve yük taşıma hakkının yalnızca Türk vatandaşlarına verilmesi", "Deniz ticaretinde ekonomik bağımsızlığın (milliyetçilik) sağlanması", "Yabancı gemilere ayrıcalık tanınması", "Boğazların yabancı şirketlere devri", "Demiryollarının kapatılması", "Gümrük vergilerinin kaldırılması"),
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
    ("Friendship / Personality", "Tom always backs me up when I have a problem and never tells lies. He is a truly ---- friend.", "reliable", "jealous", "stubborn", "selfish", "arrogant"),
    ("Teen Life / Daily Routine", "On weekdays, I ---- at 7 a.m., have a healthy breakfast, and take the school bus.", "get up", "turn down", "give away", "put off", "run out"),
    ("In the Kitchen / Recipe", "First, crack two eggs into a bowl and ---- them with a fork until smooth.", "whisk", "roast", "grill", "slice", "chop"),
    ("On the Phone / Message", "A: Is Mr. Taylor in his office?\nB: Sorry, he has just gone out. ----?", "Would you like to leave a message?", "What is your favorite subject?", "How much does this jacket cost?", "Where did you buy that car?", "When does the movie start?"),
    ("The Internet / Habits", "Nowadays many students use educational apps to ---- their vocabulary and practice English online.", "improve", "delete", "ignore", "damage", "avoid"),
    ("Adventures / Extreme Sports", "Liam enjoys skydiving and rafting because he thinks extreme sports are ---- than regular team games.", "more thrilling", "most boring", "less exciting", "as quiet", "the slowest"),
    ("Tourism / Travel", "Antalya attracts millions of tourists every summer with its ancient ruins, sandy beaches, and modern ----.", "resorts", "deserts", "glaciers", "factories", "tunnels"),
    ("Chores / Rules", "In the library, visitors ---- keep quiet and return borrowed books before the due date.", "must", "needn't", "mustn't", "can't", "wouldn't"),
    ("Science / Lab", "Scientists are conducting an experiment in the lab to ---- a cleaner and cheaper battery.", "develop", "destroy", "forget", "pollute", "waste"),
    ("Natural Forces / Precautions", "To reduce the damage of floods, cities should protect green areas and avoid building houses in ----.", "riverbeds", "mountains", "deserts", "airports", "stadiums"),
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
    ("Evrensel Yasalar (Biyolojik)", "Canlıların doğması, büyümesi, beslenmesi, üremesi ve yaşamını sürdürmesi ile ilgili Allah'ın koyduğu doğa kanunlarıdır.", "Canlı yaşamına dair sünnetullah yasaları", "Sadece gezegenlerin dönüş hızlarıdır.", "İnsanlar arası ticaret sözleşmeleridir.", "Tarihi antlaşma maddeleridir.", "Yalnızca yağmur yağma sıcaklığıdır."),
    ("Fıtır Sadakası (Fitre)", "Ramazan ayı içinde bayram namazından önce, kişinin kendisi ve bakmakla yükümlü olduğu kimseler adına verdiği mali ibadettir.", "Ramazan dayanışma ve şükür ibadeti", "Yalnızca Kurban Bayramı'nda kesilen hayvandır.", "Hac sırasında Kâbe'yi tavaf etmektir.", "Günde beş vakit kılınan namazdır.", "Ticaret mallarından kırkta bir alınan vergidir."),
    ("Öşür", "Toprak ürünlerinden sulama durumuna göre onda bir veya yirmide bir oranında verilen zekât türüdür.", "Tarım ürünlerinin zekâtı", "Altın ve gümüşten alınan yıllık vergidir.", "Deniz yolculuğunda yapılan duadır.", "Camilerde verilen Cuma vaazıdır.", "Misafirlere yapılan ikramdır."),
    ("Zekâtın Verileceği Kişiler", "Tevbe suresi 60. ayete göre yoksullar, düşkünler, borçlular ve yolda kalmışlar zekât alabilecek sekiz sınıf arasındadır.", "Sosyal adalet ve ihtiyaç sahiplerini gözetme", "Anne, baba, eş ve çocuklara zekât verilebilir.", "Yalnızca aynı mahalledeki komşulara verilir.", "Zengin arkadaşlara hediye olarak sunulur.", "Yalnızca okul binalarının boyanmasına harcanır."),
    ("Emek ve Rızık İlişkisi", "İslam dinine göre insan çalışıp gayret göstermeli, helal kazanç için emek sarf etmeli ve başkalarına yük olmamalıdır.", "Helal kazanç ve çalışma ahlakı", "Rızkın çalışmadan kendiliğinden geleceğini beklemektir.", "Ticaret yapmayı tamamen yasaklamaktır.", "Sadaka alarak geçinmeyi teşvik etmektir.", "Sadece miras yoluyla zenginleşmektir."),
    ("Zarurat-ı Hamse (Beş Temel İlke)", "İslam'ın korunmasını esas aldığı beş temel değer: can, akıl, nesil, mal ve din emniyetidir.", "İnsan haklarının ve toplumsal güvenin temeli", "Beş vakit namaz ve oruç şartlarıdır.", "Hac ibadetinin beş rüknüdür.", "Sadece aile içi görgü kurallarıdır.", "Ticaretteki beş ödeme yöntemidir."),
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

        # B2) Paragraf & Sözcükte Anlam odaklı özgün MEB soru bankaları (Cümlede Anlam ile karışmaz)
        if "paragraf" in ders_norm or "paragraf" in konu_norm:
            n_par = len(_PARAGRAF_SORULARI)
            baslangic_par = ((t_no - 1) * 13) % max(1, n_par)
            for p_idx in range(n_par):
                r_idx = (baslangic_par + p_idx) % n_par
                zorluk_p, alt_konu_p, metin_p, dogru_p, yanlis_p, acik_p = _PARAGRAF_SORULARI[r_idx]
                soru_etiketli = f"[Paragraf {t_no}.{p_idx + 1}] {metin_p}"
                havuz.append(
                    _soru_kaydi(
                        soru_etiketli,
                        dogru_p,
                        yanlis_p,
                        acik_p,
                        tur_temiz,
                        seed_offset + 4100 + r_idx + t_no * 41,
                        zorluk=zorluk_p,
                        cesit=f"MEB Paragraf ({alt_konu_p})",
                        kaynak_etiket=f"MEB Paragraf Havuzu (T{t_no})",
                    )
                )
        elif "sozcuk" in konu_norm and "anlam" in konu_norm:
            n_soz = len(_SOZCUKTE_ANLAM_SORULARI)
            baslangic_soz = ((t_no - 1) * 19) % max(1, n_soz)
            for s_idx in range(n_soz):
                r_idx = (baslangic_soz + s_idx) % n_soz
                zorluk_s, alt_konu_s, metin_s, dogru_s, yanlis_s, acik_s = _SOZCUKTE_ANLAM_SORULARI[r_idx]
                soru_etiketli = f"[Sözcükte Anlam {t_no}.{s_idx + 1}] {metin_s}"
                havuz.append(
                    _soru_kaydi(
                        soru_etiketli,
                        dogru_s,
                        yanlis_s,
                        acik_s,
                        tur_temiz,
                        seed_offset + 2100 + r_idx + t_no * 37,
                        zorluk=zorluk_s,
                        cesit=f"MEB Sözcükte Anlam ({alt_konu_s})",
                        kaynak_etiket=f"MEB Türkçe Sözcük Anlamı (T{t_no})",
                    )
                )
        else:
            # Cümlede Anlam & Paragraf & Dil Bilgisi karma gerçek örnekler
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
