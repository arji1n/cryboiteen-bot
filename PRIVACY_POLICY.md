# CRYBOITEEN Gizlilik Politikası

**Son güncelleme:** 16 Aralık 2026

Bu politika, CRYBOITEEN Discord botunun ("bot") hangi verileri neden işlediğini, ne kadar sakladığını ve bu veriler
üzerindeki haklarını açıklar.

**Veri sorumlusu:** [AD SOYAD VEYA TOPLULUK ADI] ("biz")
**İletişim:** [İLETİŞİM E-POSTASI]

## Kısaca

- Mesajlarının metnini veritabanında saklamayız.
- Verilerini satmayız, reklam için kullanmayız ve yapay zekâ eğitiminde kullanmayız.
- `/privacy export` ile verilerini indirebilir, `/privacy delete` ile silebilirsin.
- Moderasyon kayıtları silme isteğinden sonra da saklanır.

## 1. İşlediğimiz veriler

### Discord'dan gelenler

- **Kimlikler:** Discord kullanıcı, sunucu, kanal, rol ve mesaj kimlikleri (ID).
- **Üyelik bilgileri:** görünen adın, rollerin, sunucuya katılma ve ayrılma olayların, hesabının açılış tarihi. Bunlar
  karşılama, doğrulama, yetki kontrolü ve istatistik için kullanılır. Sunucu açtıysa katıldığın ve ayrıldığın,
  kullanıcı adınla birlikte sunucudaki bir kanalda duyurulur.
- **Mesajlar:** Bot, bulunduğu kanallardaki yeni ve düzenlenen mesajları okuyabilir. Ayrıntılar 2. bölümdedir.

### Senin verdiklerin

| Özellik | Saklanan veri |
| --- | --- |
| Profil ve tanıtım | Görünen ad, biyografi, ilgi alanları, hobiler, beceriler, görünürlük tercihi, tanıtım cevapların |
| Yeni gelenlerle tanışma | Sana nasıl seslenileceği, ilgi alanların, uğraşların, burada ne aradığın, sunucunun eklediği soruların cevapları ve hangi soruda kaldığın |
| Tercihler | Dil, saat dilimi, kapattığın bildirimler |
| Bağlantılar | Bağlantı isteklerin, bağlantıların ve engellediğin kişiler |
| İş birlikleri | İlanların, yazdığın konum, başvuruların ve mesajları |
| Etkinlikler | Oluşturduğun etkinlikler ve katılım cevapların |
| Müzik | Sanatçı adı, parça adı, bağlantı, dosya adı, etiketler, açıklama, yayın iznin, verdiğin geri bildirimler |
| Anket ve çekiliş | Oyların ve katılımların |
| Diğer | Hatırlatıcıların, önerilerin, öneri oyların, rol panelinden seçtiğin roller |
| Destek talepleri | Konu, kategori, mesajların kime ait olduğu, zamanı ve ek sayısı |

Tanışma sorularının çoğunu geçebilirsin. Bitirince cevapların profiline eklenir. Sorular sana özel bir kanalda sorulur; bu
kanalı sunucu yetkilileri de görebilir ve kanal tanışma bitince silinir.

Yüklediğin demo dosyaları bizim veritabanımızda değil, sunucunun Discord'daki inceleme kanalında durur.

### Kullanım sırasında oluşanlar

- **Seviye ve rozetler:** XP, seviye ve kazandığın rozetler.
- **Etkinlik istatistiği:** Hangi gün aktif olduğun. Bunun dışındaki sunucu istatistikleri yalnızca toplam sayılardır.
- **Moderasyon:** Uyarılar, işlemler, gerekçeleri, yetkilinin eklediği kanıt notu, itirazlar, üye bildirimleri (raporlar)
  ve otomatik moderasyon kayıtları.
- **Denetim kaydı:** Yetkili işlemleri ve ayar değişiklikleri; destek talebi açmak gibi bazı üye işlemleri de buna
  dahildir.
- **Teknik kayıtlar:** Hata ve çalışma kayıtları. Kullanıcı ve sunucu kimliği içerebilir, mesaj metni içermez.

Discord şifreni, e-postanı, IP adresini veya ödeme bilgilerini almayız.

## 2. Mesajların nasıl kullanılıyor?

Bot mesajları şu amaçlarla okur:

- **Otomatik moderasyon:** davet bağlantıları, toplu etiketleme, hızlı mesaj ve tekrar kontrolü,
- **XP:** mesajın uzunluğuna ve tekrar olup olmadığına bakma,
- **İstatistik:** mesaj sayısı ve günlük aktif üyeler.

Mesaj metni bu kontroller sırasında bellekte işlenir, veritabanına yazılmaz. Metnin Discord üzerinde başka bir yere
kopyalandığı iki durum vardır:

1. **Otomatik moderasyon uyarısı:** Bir mesaj kurala takılırsa metninden bir bölüm, sunucu yetkililerinin inceleme
   kanalına gönderilir.
2. **Destek talebi dökümü:** Talep kapanınca yazışmanın dökümü sunucunun özel kayıt kanalına gönderilebilir. Talebe bakan
   yetkililer de döküm alabilir.

Bir sunucu yöneticisi `/purge` ile bir üyenin o sunucudaki mesajlarını topluca silebilir. Bot bunun için kanal geçmişini
okur, ama mesaj metnini kaydetmez. Yalnızca işlemi kimin, kime, neden yaptığını ve kaç mesaj bulunup silindiğini tutar.

Otomatik moderasyon mesaj silebilir, ama kendi başına kimseyi cezalandırmaz. Sunucu yöneticileri isterse, yetkililerin
verdiği uyarılar belirli bir sayıya ulaştığında otomatik işlem uygulanmasını açabilir. Moderasyon işlemleriyle ilgili
bildirimdeki düğmeyle itiraz edebilirsin; sunucu itirazları kapatmışsa bu düğme görünmez.

## 3. Verileri neden işliyoruz?

- İstediğin özellikleri çalıştırmak (profil, etkinlik, hatırlatıcı, destek talebi gibi),
- topluluğu güvende tutmak ve kuralları uygulamak,
- sunucu yöneticilerine toplu istatistik sunmak,
- hataları bulmak ve kötüye kullanımı önlemek.

Hukuki dayanağımız, duruma göre, kullandığın hizmeti sunmak, topluluğun güvenliğine ilişkin meşru menfaatimiz ve demo
yayınlamak gibi isteğe bağlı konularda verdiğin izindir.

## 4. Verileri kimler görebilir?

- **Sunucu üyeleri:** Herkese açık profilin, ilanların, tanıtımın, etkinlik katılımın, seviyen ve yayınlanan içeriklerin.
  Profiller başlangıçta sunucuya açıktır; `/profile privacy` ile değiştirebilirsin.
- **Gizli olmayan anketler:** Kimin neye oy verdiği görülebilir.
- **Çekilişler:** Sonucun doğrulanabilmesi için çekiliş sonrası dosyada katılımcıların kullanıcı kimlikleri yer alır ve
  üyeler bu dosyayı alabilir.
- **Sunucu yetkilileri:** Görevlerine göre moderasyon geçmişi, raporlar, demolar ve destek talepleri.
- **Bot işletmecisi:** Veritabanını barındırdığı için teknik olarak içindeki her kayda erişebilir.
- **Discord:** Bot, Discord üzerinden çalışır. Discord'daki verilerin için
  [Discord Gizlilik Politikası](https://discord.com/privacy) geçerlidir ve bu veriler yurt dışında işlenebilir.
- **Barındırma:** Bot ve veritabanı [BARINDIRMA YERİ, ör. "Türkiye'de kendi bilgisayarımızda"] çalışır.
- **Yetkili makamlar:** Yalnızca yasal olarak zorunluysak.

**"Anonim" ne demek?** Anonim geri bildirimde adın demo sahibine gösterilmez, ama kaydın kime ait olduğu veritabanında
tutulur. Gizli anketlerde kişisel oylar anket bitene kadar tutulur, bitince silinir ve yalnızca toplamlar kalır. Seni
kimin bildirdiği veri dosyanda gösterilmez.

## 5. Ne kadar saklıyoruz?

| Veri | Süre |
| --- | --- |
| Mesaj metni | Veritabanında saklanmaz |
| Gönderilmiş bildirimler, tamamlanmış görevler | Yaklaşık 30 gün |
| Kişi bazında günlük aktiflik | 35 gün |
| Yarım kalan tanışma cevapları | Son hareketten sonra 14 gün (sunucu bunu 1 ile 90 gün arasında değiştirebilir) |
| Toplu mesaj silme sayaçları | Yaklaşık 30 gün, moderasyon kaydı kalır |
| Denetim kaydı | 365 gün |
| Sonuçlanmış raporlar ve otomatik moderasyon kayıtları | Son güncellemeden sonra 365 gün |
| Uyarılar, moderasyon işlemleri ve itirazlar | Bot sunucuda olduğu sürece |
| Profil, seviye, ilan, demo ve diğer içerikler | Sen silene kadar ya da bot sunucuda olduğu sürece |
| Botun çıkarıldığı sunucunun verileri | Yaklaşık 30 gün sonra silinir |
| Yedekler | En fazla [YEDEK SÜRESİ, ör. 14] gün |

Sunucudan ayrılman verilerini kendiliğinden silmez. Silmek için `/privacy delete` kullan veya bize yaz.

## 6. Verilerini indirme ve silme

**`/privacy export`** hakkında tuttuğumuz verileri bir dosya olarak verir. Başkalarının gizliliğini ilgilendiren bilgiler,
örneğin seni kimin bildirdiği, dosyaya girmez.

**`/privacy delete`** botu kullandığın bütün sunuculardaki verilerini veritabanından siler. Geri alınamaz. Şunları bilmelisin:

- Profilin, tanıtımın, bağlantıların, ilanların, demoların, oyların, seviyen ve tercihlerin silinir.
- Oluşturduğun etkinlik, anket, çekiliş, öneri, rapor ve destek talepleri kalabilir, ama seninle bağlantısı kaldırılır.
- **Moderasyon kayıtların kalır.** Böylece silme isteği bir yasağı aşmak için kullanılamaz.
- Denetim kaydında, sana yapılmış bir işlemin hedefi olarak kullanıcı kimliğin, süresi dolana kadar kalabilir.
- **Discord'a gönderilmiş mesajlar ve dosyalar silinmez.** Tanıtım, ilan, demo dosyası veya destek dökümü gibi mesajların
  kaldırılması için sunucu yetkililerine ya da bize yaz.
- Yedeklerdeki kopyalar, yedeklerin süresi dolunca silinir.
- Botu yeniden kullanırsan ya da botun bulunduğu bir sunucuda yazmaya devam edersen yeni veri oluşur.

`/preferences notifications` ile isteğe bağlı bildirimleri kapatabilirsin.

## 7. Hakların

Yaşadığın yere göre KVKK'nın 11. maddesi veya GDPR kapsamında; verilerinin işlenip işlenmediğini öğrenme, verilerine erişme,
düzeltme, silme, işlemeye itiraz etme ve iznini geri çekme hakların olabilir. Yukarıdaki komutları kullanabilir veya
[İLETİŞİM E-POSTASI] adresine yazabilirsin. Başvuruları en geç 30 gün içinde yanıtlarız. Hesabın sahibi olduğunu doğrulamanı
isteyebiliriz. Ayrıca Kişisel Verileri Koruma Kurumu'na veya ülkendeki veri koruma kurumuna şikâyette bulunabilirsin.

## 8. Güvenlik

Üyelere ve yetkililere yalnızca izinlerine uygun bilgiler gösterilir, gizli anahtarlar veritabanında tutulmaz ve teknik
kayıtlarda maskelenir. Hiçbir sistem tamamen güvenli değildir. Bu yüzden bota şifre, kimlik numarası veya ödeme bilgisi yazma.
Verilerini etkileyen bir ihlal olursa yasaların gerektirdiği bildirimleri yaparız.

## 9. Çocuklar

Bot, Discord'u kullanmak için gereken asgari yaşın (en az 13, bazı ülkelerde daha yüksek) altındakiler için değildir. Böyle
bir kişinin verisini işlediğimizi öğrenirsek sileriz.

## 10. Değişiklikler

Bu politikayı güncelleyebiliriz. Önemli değişiklikleri [DUYURU YERİ, ör. destek sunucumuzda] duyurur ve yukarıdaki tarihi
değiştiririz.
