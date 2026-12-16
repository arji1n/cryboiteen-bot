# CRYBOITEEN

CRYBOITEEN, bir Discord topluluğunu tek başına çekip çevirebilen bir bottur. Yeni gelenleri karşılar, üyeleri tanıştırır,
etkinlik ve ortak iş düzenler, demo toplar, destek taleplerini yürütür ve moderasyona yardım eder.

- **İki dil:** Türkçe ve İngilizce. Sunucunun bir dili vardır, her üye kendi dilini ayrıca seçebilir.
- **Düğmeler ve formlar:** Çoğu iş düğme, menü ve formla yapılır. Bot yeniden başlasa da eski mesajlardaki düğmeler çalışır.
- **Hazır paneller:** Üyeler demo göndermek, ilan açmak, öneri yazmak ya da destek istemek için komut yazmak zorunda kalmaz,
  kanaldaki düğmeye basar.
- **Parça parça açılır:** Kullanmadığın özelliği `/config modules` ile kapatırsın. Kayıtlar silinmez.
- **146 komut:** Hepsini ezberlemen gerekmez, `/help` konu konu açıklar.

## İçindekiler

1. [Hızlı başlangıç](#hızlı-başlangıç)
2. [Karşılama ve ayrılık](#karşılama-ve-ayrılık)
3. [Yeni gelenlerle tanışma](#yeni-gelenlerle-tanışma)
4. [Profil, tanıtım ve üye bulma](#profil-tanıtım-ve-üye-bulma)
5. [Rol panelleri](#rol-panelleri)
6. [Ortak işler](#ortak-işler)
7. [Etkinlikler](#etkinlikler)
8. [Müzik](#müzik)
9. [Seviye, rozet ve günlük sorular](#seviye-rozet-ve-günlük-sorular)
10. [Anket, çekiliş ve diğer araçlar](#anket-çekiliş-ve-diğer-araçlar)
11. [Destek talepleri](#destek-talepleri)
12. [Moderasyon](#moderasyon)
13. [İstatistikler ve bekleyen işler](#istatistikler-ve-bekleyen-işler)
14. [Kişisel ayarlar ve gizlilik](#kişisel-ayarlar-ve-gizlilik)
15. [Yönetim ve yetkiler](#yönetim-ve-yetkiler)
16. [Paneller ve görünüm](#paneller-ve-görünüm)
17. [Kurulum ve diğer belgeler](#kurulum-ve-diğer-belgeler)

## Hızlı başlangıç

Bot sunucuna eklendikten sonra:

1. `/setup` yaz. Dil, saat dilimi, kanallar ve yetkili roller adım adım sorulur.
2. `/config overview` ile eksik bir şey kalıp kalmadığına bak.
3. Üyelerine `/help` komutunu göster.

Komut tablolarında **kalın** yazılan seçenekler zorunludur, diğerleri boş bırakılabilir.

## Karşılama ve ayrılık

- Katılanları karşılama kanalında kullanıcı adı, hesap yaşı ve üye sayısıyla duyurur.
- Ayrılanları da duyurur. Ayrı bir ayrılık kanalı seçmezsen karşılama kanalına yazar. Discord ayrıntı vermediği için kendi
  çıkan, atılan ve yasaklanan üyeler için aynı mesaj kullanılır.
- İki mesajı da kendin yazabilirsin. Metinde `{user}`, `{name}`, `{username}`, `{server}`, `{count}` ve `{joined}`
  kullanılabilir.
- Bu mesajın altındaki düğmeleri yalnızca gelen üye kullanabilir. Panellerdeki düğmeler herkese açıktır.
- İstersen yeni üyeye özelden de yazar ve otomatik rol verir.
- İstersen "Doğrula ve gir" düğmesi koyar. Çok yeni hesapları bekletmek için en az hesap yaşı seçebilirsin.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/welcome preview` | | Karşılama ve ayrılık mesajlarını önizler |
| `/welcome panel` | **panel_type**, **channel** | Karşılama, doğrulama ya da tanıtım düğmesini bir kanala koyar |

Ayarlar: `/config welcome` ve `/config roles`

## Yeni gelenlerle tanışma

Bu özellik **kapalı gelir**, `/onboarding setup` ile açılır. Açıkken:

1. Katılan her üyeye `welcome-kullanıcıadı` adında özel bir kanal açılır. Kanalı yalnızca o üye, yetkililer ve bot görür.
2. Bot beş kısa soru sorar: nasıl seslenelim, ilgi alanların, uğraşın, burada ne aradığın, eklemek istediklerin. Ad dışındaki
   soruları geçebilir, geri dönebilir, dili değiştirebilir ya da yardım isteyebilir.
3. Bitirince cevaplar profiline eklenir, seçtiğin rol (kurulumda `Member`) verilir ve kanal bir dakika sonra silinir.
   Tanışma kanalı ayarlıysa cevaplarını orada da paylaşabilir.

Bilmen gerekenler:

- Yarıda kalan cevaplar bot yeniden başlasa da kaybolmaz. Hareketsiz kanal 48 saat sonra kapanır, cevaplar 14 gün saklanır.
  İki süre de değiştirilebilir.
- Üye yarıda ayrılırsa kanalı silinir. Süre dolmadan dönerse kaldığı yerden devam eder.
- Soruları ve seçenek listelerini `/config onboarding` ile değiştirebilirsin, en fazla 8 soru olabilir.
- Bot, var olan kanallarının izinlerine dokunmaz. Kanalları `@everyone` rolüne kapatmadan **önce eski üyelerine rolü ver**,
  yoksa onlar da göremez.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/onboarding setup` | | Eksik kanal, kategori ve rolü oluşturur, özelliği açar |
| `/onboarding pending` | | Tanışması süren üyeleri gösterir |
| `/onboarding admit` | **member** | Üyeyi soruları bitirmeden içeri alır |
| `/onboarding restart` | **member** | Üyenin tanışmasını baştan başlatır |

## Profil, tanıtım ve üye bulma

Her üyenin sunucuya özel bir profili olur: görünen ad, hakkında, ilgi alanları, hobiler, üretim alanları, yetenekler ve burada
ne aradığı. Profil herkese açık, yalnızca bağlantılara açık ya da gizli olabilir. Başlangıçta herkese açıktır.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/profile view` | member | Kendi profilini ya da başkasınınkini gösterir |
| `/profile edit` | section | Profilini düzenler |
| `/profile privacy` | visibility, show_stats, collaboration | Profilini kimin göreceğini ve ortak iş tercihini belirler |
| `/profile reset` | | Profilini siler |
| `/introduce` | | Kendini tanıtır ya da tanıtımını düzenler |
| `/introduction view` | **member** | Bir üyenin tanıtımını gösterir |
| `/introduction archive` | | Bütün tanıtımları gösterir |
| `/introduction remove` | member | Tanıtımını kaldırır. Yetkililer başkasınınkini de kaldırabilir |
| `/directory search` | text, kind, collaboration | İlgi alanı, yetenek ya da üretim alanına göre üye arar |
| `/directory shared` | | Seninle ortak noktası en çok olan üyeleri gösterir |
| `/connect request` | **member** | Bağlantı isteği gönderir |
| `/connect requests` | | Bekleyen istekleri yanıtlar |
| `/connect list` | | Bağlantılarını listeler |
| `/connect remove` | **user** | Bağlantıyı kaldırır |
| `/block add` | **user** | Birini engeller. Seni dizinde bulamaz ve sana istek gönderemez, ona haber verilmez |
| `/block remove` | **user** | Engeli kaldırır |
| `/block list` | | Engellediklerini listeler |

Tanıtım sorularını `/config introductions` ile değiştirebilir, yayından önce ekip onayı isteyebilirsin.

## Rol panelleri

Üyelerin düğmelerle kendi rollerini seçtiği mesajlardır. Üye "Rollerini seç"e basınca yalnızca kendisinin gördüğü rol
düğmeleri açılır: bir kez basmak rolü verir, yeniden basmak geri alır. Panelde istenen sayıda, sınırlı sayıda ya da tek rol
seçtirebilirsin. Yönetim yetkisi içeren roller panele eklenemez.
Panelleri yalnızca yöneticiler düzenler.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/rolepanel create` | **category**, **title**, description, max_choices | Panel oluşturur |
| `/rolepanel add` | **panel**, **role**, label, emoji | Panele rol ekler |
| `/rolepanel remove` | **panel**, **role** | Panelden rol çıkarır |
| `/rolepanel post` | **panel**, **channel** | Paneli bir kanala gönderir |
| `/rolepanel delete` | **panel** | Paneli siler, üyelerin rolleri kalır |
| `/rolepanel list` | | Panelleri listeler |

## Ortak işler

Üyeler "vokal arıyorum", "kapak tasarımcısı lazım" gibi ilanlar açar, diğerleri başvurur. İlan sahibine ve başvurana özelden
haber gider. İlanlar 30 gün açık kalır ve bir üyenin aynı anda en fazla 3 açık ilanı olabilir. İkisi de ayarlanabilir.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/collab create` | **category**, mode, location | İlan açar |
| `/collab browse` | category, mode, skill, text | Açık ilanları gösterir |
| `/collab view` | **listing** | Bir ilanı açar |
| `/collab apply` | **listing** | İlana başvurur |
| `/collab withdraw` | **listing** | Bekleyen başvurunu geri çeker |
| `/collab manage` | **listing** | İlanını düzenler, uzatır, başvuruları yanıtlar |
| `/collab close` | **listing** | İlanını kapatır |

Ayarlar: `/config collaborations`

## Etkinlikler

Etkinlik mesajında **Geliyorum**, **Belki** ve **Gelemem** düğmeleri olur. Kontenjan koyabilir; her gün, her hafta, iki haftada
bir ya da her ay tekrarlatabilirsin. Katılanlara 1 gün ve 1 saat önce özelden hatırlatma gider. Saat ya da yer değişirse ve
etkinlik iptal olursa da haber verilir.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/event create` | **title**, **start**, duration, description, place, location, capacity, recurrence, timezone | Etkinlik oluşturur |
| `/event edit` | **event**, title, start, duration, description, place, location, capacity | Etkinliği düzenler |
| `/event cancel` | **event**, stop_series | Etkinliği ya da bütün seriyi iptal eder |
| `/event list` | scope | Yaklaşan ya da geçmiş etkinlikleri listeler |
| `/event view` | **event** | Ayrıntıları ve katılanları gösterir |

Başlangıçta yalnızca etkinlik ekibi etkinlik açabilir. `/config events` ile üyelere de izin verebilirsin.

## Müzik

Üyeler bağlantı ya da ses dosyası (mp3, wav, flac, ogg, m4a, aac, opus) gönderir. Demo gizli bir kanalda ekibin önüne düşer.
Ekip not yazıp onaylar ya da reddeder, sanatçıya özelden haber gider. Onaylanan bir demo, **yalnızca sanatçı izin verdiyse**
vitrinde paylaşılabilir.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/demo submit` | **allow_showcase**, file | Ekibe demo gönderir |
| `/demo browse` | text, tag | Yayınlanan demoları gösterir |
| `/demo status` | | Gönderdiğin demoların durumunu gösterir |
| `/demo withdraw` | **demo** | Demonu geri çeker |
| `/demo archive` | status | Müzik ekibi: bütün demoları gösterir |
| `/demo showcase` | **demo**, kind, text | Müzik ekibi: bir demoyu öne çıkarır |
| `/feedback request` | **demo** | Demonu yorumlara açar |
| `/feedback close` | **demo** | Demonu yorumlara kapatır |
| `/feedback give` | **demo**, anonymous | Bir demoya yorum yapar |
| `/feedback read` | **demo** | Demona gelen yorumları gösterir |
| `/feedback history` | | Yaptığın yorumları gösterir |

`/config music` ile her cuma akşamı bir demonun kendiliğinden öne çıkmasını ve isimsiz yorumu açabilirsin. İkisi de kapalı
gelir.

## Seviye, rozet ve günlük sorular

**Seviye:** Sohbet ettikçe XP kazanılır. Başlangıç ayarları mesaj başına 15 XP, iki XP arası 60 saniye, günde en fazla 600 XP ve
en az 8 karakterlik mesajdır. Tekrarlanan mesajlar XP vermez.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/level view` | member | Seviyeyi gösterir |
| `/level leaderboard` | | Sıralamayı gösterir |
| `/level rewards` | | Seviye ödüllerini gösterir |
| `/level give` | **member**, **amount** | Yetkililer: üyeye XP verir, eksi sayı yazılırsa geri alır. Günlük XP sınırına takılmaz |
| `/level reward` | **level**, role | Yöneticiler: bir seviyeye rol ödülü koyar ya da kaldırır |

**Rozetler:** Altı rozet hazır gelir, koşulları değiştirilebilir. Kendi rozetlerini de ekleyebilirsin.

| Rozet | Nasıl kazanılır? |
| --- | --- |
| Eski Toprak | 180 gündür sunucuda olmak |
| Etkinlik Müdavimi | 5 etkinliğe katılmak |
| Ortak Avcısı | Ekip kurulan 1 ilan açmak |
| Üreten | 1 demosu onaylanmak |
| Yardımsever | 3 yorumu işe yaramak |
| Katkıcı | 1 önerisi kabul edilmek |

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/badge view` | member | Rozetleri gösterir |
| `/badge list` | | Sunucudaki bütün rozetleri gösterir |
| `/badge create` | **name**, **description**, metric, threshold, role | Yöneticiler: rozet oluşturur |
| `/badge edit` | **badge**, enabled, threshold, role | Yöneticiler: rozeti düzenler, açar ya da kapatır |
| `/badge grant` | **badge**, **member** | Yetkililer: rozet verir |
| `/badge revoke` | **badge**, **member** | Yetkililer: rozeti geri alır |

**Günlük sorular ve haftalık meydan okumalar:** `/config prompts` ile kanal, saat ve gün seçilir. İçerikler hazır gelir. Kendi
içeriğini eklersen o tür için hazır olanlar kullanılmaz. Bu komutlar topluluk ekibi içindir.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/prompt add` | **text**, period | Kendi sorunu ya da meydan okumanı ekler |
| `/prompt list` | | Eklediklerini listeler |
| `/prompt remove` | **id** | Bir içeriği kaldırır |
| `/prompt post` | period | Sıradakini hemen gönderir |

Seviye ve rozet ayarları: `/config engagement`

## Anket, çekiliş ve diğer araçlar

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/poll create` | **question**, **options**, duration, secret, multiple | Anket başlatır. Seçenekleri `pizza \| döner` gibi ayır |
| `/poll end` | **poll** | Anketi bitirir |
| `/poll voters` | **poll** | Kimin neye oy verdiğini gösterir, gizli anketlerde çalışmaz |
| `/giveaway create` | **prize**, **duration**, winners | Yetkililer: çekiliş başlatır |
| `/giveaway end` | **giveaway** | Yetkililer: çekilişi hemen yapar |
| `/giveaway reroll` | **giveaway**, count | Yetkililer: sıradaki kişiye geçer |
| `/giveaway audit` | **giveaway** | Sonucun doğrulanabildiği dökümü verir |
| `/remind create` | **when**, **text**, recurrence | Sana özelden hatırlatma yapar |
| `/remind list` | | Hatırlatıcılarını listeler |
| `/remind cancel` | **reminder** | Hatırlatıcıyı siler |
| `/suggest` | | Sunucu için öneri gönderir, üyeler oylar |
| `/suggestion list` | status | Önerileri gösterir |
| `/suggestion status` | **id**, **status**, response | Yetkililer: öneriyi yanıtlar, önerene haber verir |
| `/announce create` | **channel**, when, delete_after, recurrence, role, important | Yetkililer: hemen, ileri tarihli ya da süreli duyuru yapar. Önemli duyuru turuncu görünür |
| `/announce list` | | Yetkililer: planlanan duyuruları listeler |
| `/announce cancel` | **id** | Yetkililer: planlanan duyuruyu iptal eder |
| `/random choice` | **options** | Seçeneklerden birini seçer |
| `/random number` | **maximum**, minimum | Rastgele sayı söyler |
| `/random member` | role | Rastgele bir üye seçer |
| `/server info` | | Sunucu bilgilerini gösterir |
| `/server page` | **page** | Kurallar gibi bir bilgi sayfasını açar |
| `/server editpage` | **page** | Yöneticiler: bilgi sayfası yazar ya da düzenler |
| `/server deletepage` | **page** | Yöneticiler: bilgi sayfasını siler |

Süreler `30dk`, `2sa`, `1g 12sa` gibi, tarihler `2027-03-14 20:30` gibi yazılır. Çekilişlerin nasıl doğrulandığı
[GIVEAWAYS.md](docs/GIVEAWAYS.md) dosyasında anlatılıyor.

Ayarlar: `/config utility`

## Destek talepleri

Üye bir konu seçer, yalnızca kendisinin ve ilgili ekibin gördüğü bir kanal açılır. Hazır konular: genel destek, moderasyon
itirazı, ortaklık, topluluk başvurusu ve diğer. Her konuya ayrı ekip atayabilirsin. Talep kapanınca yazışmanın dökümü
gizli kayıt kanalına gider. Kapanan talep yeniden açılabilir.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/ticket open` | **category** | Talep açar |
| `/ticket close` | reason | Talebi kapatır |
| `/ticket list` | status | Talepleri listeler |
| `/ticket assign` | member | Destek ekibi: talebi üstlenir ya da birine verir |
| `/ticket transcript` | | Destek ekibi: yazışmanın dökümünü verir |
| `/ticket panel` | **channel** | Yöneticiler: konu düğmelerini bir kanala koyar |
| `/ticket setcategory` | **category**, label, role, second_role | Yöneticiler: konu ekler ya da düzenler |
| `/ticket removecategory` | **category** | Yöneticiler: konuyu kaldırır |

Ayarlar: `/config tickets`

## Moderasyon

Her işlem numaralı bir kayıt olur ve seçtiğin kanala yazılır. Üyeye özelden sebep bildirilir, üye düğmeyle itiraz edebilir.
Yetkilinin Discord'da da ilgili izni olmalıdır: bottaki bir rol tek başına atma ya da yasaklama yetkisi vermez. Kimse kendi
rolüne eşit ya da daha yüksek birine işlem yapamaz.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/mod warn` | **member**, **reason**, evidence | Uyarır |
| `/mod timeout` | **member**, **duration**, **reason**, evidence | Susturur, en fazla 28 gün |
| `/mod untimeout` | **member**, reason | Susturmayı kaldırır |
| `/mod kick` | **member**, **reason**, evidence | Sunucudan atar |
| `/mod softban` | **member**, **reason**, evidence | Atar ve son bir günlük mesajlarını siler |
| `/mod ban` | **user**, **reason**, evidence, delete_days | Yasaklar |
| `/mod unban` | **user**, reason | Yasağı kaldırır |
| `/mod purge` | **count**, member, reason | **Bu kanaldaki** son mesajları siler (en fazla 200 ve son 14 gün) |
| `/mod history` | **user** | Kişinin geçmişini gösterir |
| `/mod reports` | | Açık bildirimleri gösterir |
| `/mod report` | **member**, **reason**, evidence | Herkes: bir üyeyi yetkililere gizlice bildirir |
| `/purge` | **user**, reason | Yöneticiler: kişinin **bütün kanallardaki** mesajlarını siler |

Bir mesaja sağ tıklayıp *Uygulamalar → Mesajı bildir* diyerek de bildirim gönderilebilir.

**`/purge` nasıl çalışır?**

- Önce kişiyi ve kapsamı gösterir, sonra kullanıcı adını yazarak onaylamanı ister. **Geri dönüşü yoktur.**
- Yazı ve ses kanallarını, forumları ve arşivlenmiş alt başlıkları tarar.
- 14 günden eski mesajları Discord yalnızca tek tek sildirir, bu yüzden uzun sürebilir. İlerlemeyi görebilir, durdurabilirsin.
  Bot yeniden başlarsa kaldığı yerden sürer.
- Kaç mesajın bulunduğunu, silindiğini, silinemediğini ve giremediği yerleri raporlar. Mesaj metinlerini saklamaz.

**Uyarı eşikleri:** Başlangıçta 3 uyarıda 1 saat susturma, 5 uyarıda atma önerilir. Kendiliğinden uygulanması kapalı gelir.
Uyarılar 90 gün sonra düşer.

**Otomatik koruma** (`/config automod`, kapalı gelir): hızlı mesaj, tekrarlanan mesaj, toplu etiketleme ve davet bağlantılarını
yakalar. Mesajı silebilir ve ekibe haber verir, ama kimseye kendi kararıyla ceza vermez.

**Baskın koruması** (`/config raid`, kapalı gelir): kısa sürede çok kişi katılırsa ekibi uyarır. İstersen davetleri bir
saatliğine durdurur. Çok yeni hesapları da bildirir.

Diğer ayarlar: `/config moderation` ve `/config logging`

## İstatistikler ve bekleyen işler

| Komut | Ne gösterir? |
| --- | --- |
| `/stats pending` | Senden karar bekleyen her şey: bildirimler, itirazlar, demolar, talepler, öneriler, tanışmalar |
| `/stats overview` | Son 30 günün özeti |
| `/stats members` | Üye sayısı, katılanlar ve ayrılanlar |
| `/stats activity` | Mesajlar, aktif üyeler ve en hareketli gün |
| `/stats events` | Etkinliklere katılım |
| `/stats moderation` | Moderasyon sayıları |

Bu komutlar yetkililer içindir. Yetkililer `/stats pending` listesinde yalnızca kendi alanlarını görür.

## Kişisel ayarlar ve gizlilik

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/help` | | Komutları konu konu açıklar, herkese kendi kullanabileceği konuları gösterir |
| `/preferences view` | | Tercihlerini gösterir |
| `/preferences language` | **language** | Botun seninle konuşacağı dili seçer |
| `/preferences timezone` | **timezone** | Saat dilimini seçer |
| `/preferences notifications` | | Hangi özel mesajları alacağını seçer |
| `/privacy export` | | Hakkında tutulan verileri indirir |
| `/privacy delete` | | Verilerini siler, moderasyon kayıtları kalır |

Bot mesaj metinlerini veritabanında saklamaz. Ayrıntılar: [Gizlilik Politikası](PRIVACY_POLICY.md) ve
[Kullanım Şartları](TERMS_OF_SERVICE.md)

## Yönetim ve yetkiler

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/setup` | | Adım adım kurulum |
| `/config overview` | | Genel durumu ve düzeltilmesi gerekenleri gösterir |
| `/config language` | language, timezone | Sunucunun dili ve saat dilimi |
| `/config audit` | | Son yönetim kayıtları |
| `/config modules` | | Özellikleri açar ya da kapatır |
| `/config permissions` | | Hangi rolün neyi yönetebileceğini belirler |
| `/config welcome` | | Karşılama, ayrılık ve doğrulama |
| `/config onboarding` | | Yeni gelenlerle tanışma |
| `/config roles` | | Otomatik roller |
| `/config introductions` | | Tanıtımlar |
| `/config moderation` | | Uyarılar, bildirimler ve itirazlar |
| `/config automod` | | Otomatik koruma |
| `/config raid` | | Baskın koruması |
| `/config logging` | | Kayıt kanalları |
| `/config notifications` | | Botun özelden gönderebileceği bildirimler |
| `/config events` | | Etkinlikler |
| `/config collaborations` | | Ortak iş ilanları |
| `/config music` | | Demolar ve vitrin |
| `/config engagement` | | XP, seviye ve rozetler |
| `/config prompts` | | Günlük sorular ve meydan okumalar |
| `/config utility` | | Öneriler, anketler ve sunucu bilgisi |
| `/config tickets` | | Destek talepleri |

Yetkili rolleri `/config permissions` ile seçilir:

| Grup | Ne yönetir? |
| --- | --- |
| Bot yöneticileri | Ayarlar ve aşağıdakilerin hepsi. Yetkili rollerini yalnızca Discord'da "Sunucuyu Yönet" izni olanlar değiştirebilir |
| Moderatörler | Bildirimler, geçmiş, itirazlar |
| Topluluk ekibi | Tanışmalar, tanıtım onayı, öneriler, duyurular, çekilişler, günlük sorular |
| Etkinlik ekibi | Etkinlikler |
| Müzik ekibi | Demolar ve vitrin |
| Destek ekibi | Destek talepleri |

Botun rolü, vereceği rollerin ve işlem yapacağı üyelerin **üstünde** olmalıdır. Gereken Discord izinleri
[DEPLOYMENT.md](docs/DEPLOYMENT.md) dosyasında listelidir.

## Paneller ve görünüm

Panel, bir kanalda duran ve düğmeleri olan mesajdır. Panelin kendisi sunucunun dilinde, düğmeye basınca açılanlar üyenin kendi
dilindedir.

| Komut | Seçenekler | Ne yapar? |
| --- | --- | --- |
| `/panel` | **panel_type**, **channel** | Yöneticiler: aşağıdaki panellerden birini bir kanala koyar |

| Panel | Düğmeleri |
| --- | --- |
| Demo kutusu | Demo gönder. Ses dosyası doğrudan forma eklenir |
| Ortak iş | İlan aç, İlanlara göz at |
| Öneriler | Öneri yaz |
| Bilgi sayfaları | Her bilgi sayfası için bir düğme, varsa Roller ve Destek |

Doğrulama, karşılama ve tanıtım panelleri `/welcome panel`, destek paneli `/ticket panel`, rol panelleri `/rolepanel post` ile
gönderilir. Bir ayarı ya da bilgi sayfalarını değiştirirsen eski paneli silip yeniden gönder.

Mesajın rengi türünü anlatır:

| Renk | Anlamı |
| --- | --- |
| Mor `#7C5CFF` | Panel, tanıtım, bilgi |
| Yeşil `#3BA55D` | Doğrulama, onay |
| Turuncu `#FAA61A` | Uyarı, yaklaşan süre, önemli duyuru |
| Kırmızı `#ED4245` | Ret, hata, moderasyon |
| Mavi `#5865F2` | Destek |
| Koyu gri | Bitmiş ya da kapanmış şeyler |

Botun profil resmi ve bannerı `assets` klasöründedir.

## Kurulum ve diğer belgeler

Bot, Docker ile çalışır. `.env.example` dosyasını `.env` adıyla kopyalayıp token ve veritabanı şifresini yazdıktan sonra:

```powershell
docker compose up -d --build
```

`.env` dosyasını kimseyle paylaşma, içinde botunun token'ı var.

Aşağıdaki teknik belgeler İngilizcedir:

| Belge | İçeriği |
| --- | --- |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Kurulum, güncelleme, yedekleme ve sorun giderme |
| [COMMANDS.md](docs/COMMANDS.md) | Koddan üretilen komut listesi |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Yapı, teknik kararlar, veri saklama süreleri |
| [CHECKLIST.md](docs/CHECKLIST.md) | Neler yapıldı, neler henüz gerçek ortamda denenmedi |
| [README.md](README.md) | Geliştiriciler için kısa tanıtım |
