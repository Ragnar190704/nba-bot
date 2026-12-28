import os
import time
import threading
from datetime import datetime, timezone, timedelta
import requests
import telebot
from flask import Flask
from google import genai

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
ODDS_API_KEY = os.environ.get("ODDS_API_KEY")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

bot = telebot.TeleBot(TELEGRAM_TOKEN)
ai_client = genai.Client(api_key=GEMINI_API_KEY)
app = Flask(__name__)

# Çift mesaj gitmesini önleyen kilit
son_istek_zamani = {}

@app.route('/')
def ana_sayfa():
    return "NBA Analiz Botu Aktif!"

def uzun_mesaj_gonder(chat_id, metin):
    """Telegram'ın 4096 karakter sınırını aşan analizleri bölerek gönderir."""
    if len(metin) <= 4000:
        bot.send_message(chat_id, metin)
        return
    parcalar = []
    while len(metin) > 4000:
        bolme_noktasi = metin.rfind('\n\n', 0, 4000)
        if bolme_noktasi == -1:
            bolme_noktasi = 4000
        parcalar.append(metin[:bolme_noktasi])
        metin = metin[bolme_noktasi:].strip()
    if metin:
        parcalar.append(metin)
    for parca in parcalar:
        bot.send_message(chat_id, parca)
        time.sleep(0.5)

def gercek_nba_verilerini_cek():
    sonuc = {"mac_listesi": [], "oyuncu_baremleri": [], "sakatliklar": {}}
    odds_domain = "api." + "the-odds-api.com"
    odds_url = f"https://{odds_domain}/v4/sports/basketball_nba/odds"
    
    # Önümüzdeki 28 saat içindeki (o gecenin tüm bülteni) maçları çek
    su_an = datetime.now(timezone.utc)
    bitis = su_an + timedelta(hours=28)
    
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "us",
        "markets": "totals",
        "oddsFormat": "decimal",
        "commenceTimeTo": bitis.strftime('%Y-%m-%dT%H:%M:%SZ')
    }
    try:
        r = requests.get(odds_url, params=params, timeout=12)
        if r.status_code == 200:
            maclar = r.json()
            oyuncu_listesi = []
            for m in maclar:
                ev = m.get("home_team")
                dep = m.get("away_team")
                m_id = m.get("id")
                sonuc["mac_listesi"].append(f"{ev} - {dep}")
                
                p_url = f"https://{odds_domain}/v4/sports/basketball_nba/events/{m_id}/odds"
                p_params = {
                    "apiKey": ODDS_API_KEY,
                    "regions": "us",
                    "markets": "player_points,player_rebounds,player_assists,player_points_alternate,player_rebounds_alternate,player_assists_alternate",
                    "oddsFormat": "decimal"
                }
                pr = requests.get(p_url, params=p_params, timeout=10)
                if pr.status_code == 200:
                    veri = pr.json()
                    if veri.get("bookmakers"):
                        veri["bookmakers"] = veri["bookmakers"][:1]
                    oyuncu_listesi.append({
                        "mac": f"{ev} - {dep}",
                        "oranlar": veri.get("bookmakers", [])
                    })
            sonuc["oyuncu_baremleri"] = oyuncu_listesi
        else:
            sonuc["hata_odds"] = f"API Kod: {r.status_code}"
    except Exception as e:
        sonuc["hata_odds"] = str(e)

    try:
        espn_domain = "site.api." + "espn.com"
        inj_url = f"https://{espn_domain}/apis/site/v2/sports/basketball/nba/injuries"
        ir = requests.get(inj_url, timeout=8)
        if ir.status_code == 200:
            data = ir.json()
            for grup in data.get("injuries", []):
                for i in grup.get("injuries", []):
                    sporcu = i.get("athlete", {})
                    ad = sporcu.get("displayName")
                    takim = sporcu.get("team", {}).get("displayName") or grup.get("displayName", "Bilinmeyen Takım")
                    durum = i.get("status", "")
                    if ad and durum in ["Out", "Doubtful", "Questionable", "Day-To-Day"]:
                        sonuc["sakatliklar"].setdefault(takim, []).append(f"{ad} ({durum})")
    except Exception:
        pass

    return sonuc

@bot.message_handler(commands=['start', 'yardim'])
def karsilama(message):
    metin = (
        "🏀 NBA Analiz Botu Aktif\n\n"
        "Komutlar:\n"
        "• /analiz - En üstte gecenin en net 3 kilit tercihini, altında ise bültendeki TÜM maçların Sayı/Ribaund/Asist analizini sunar.\n"
        "• /mac Takım1 - Takım2 - Tek bir maçın detaylı Sayı/Ribaund/Asist analizini yapar."
    )
    bot.reply_to(message, metin)

@bot.message_handler(commands=['analiz'])
def gunun_analizi(message):
    chat_id = message.chat.id
    simdi = time.time()
    if chat_id in son_istek_zamani and simdi - son_istek_zamani[chat_id] < 15:
        return
    son_istek_zamani[chat_id] = simdi

    bot.reply_to(message, "⏳ Gecenin en net 3 kilidi ve tüm bültenin Sayı/Ribaund/Asist analizleri hazırlanıyor... Lütfen 20 saniye bekleyin.")
    canli_veri = gercek_nba_verilerini_cek()
    if not canli_veri.get("mac_listesi"):
        hata_detay = canli_veri.get("hata_odds", "Bugün için maç bulunamadı veya bağlantı hatası")
        bot.reply_to(message, f"⚠️ Veri çekilemedi: {hata_detay}")
        return

    mac_sayisi = len(canli_veri["mac_listesi"])
    istek = f"""
    Sen profesyonel bir NBA bahis analistisin. 
    BÜLTEN MAÇLARI ({mac_sayisi} MAÇ): {canli_veri['mac_listesi']}
    GÜNCEL SAKATLIK LİSTESİ: {canli_veri['sakatliklar']}
    OYUNCU BAREMLERİ VE ORANLAR: {canli_veri['oyuncu_baremleri']}

    KESİN KURALLAR:
    1. İKİ BÖLÜMLÜ YAPI:
       - İlk bölümde, tüm bülten içinden gelme ihtimali en yüksek, en banko EN NET 3 TERCİHİ (1.65 - 1.95 oran aralığı öncelikli) seç.
       - İkinci bölümde, bültende yer alan {mac_sayisi} maçın TAMAMINI (hiçbir maçı atlamadan) tek tek listele ve her maç için takım oyun tarzları ile sakatlıklara bakarak en mantıklı Sayı, Ribaund veya Asist tercihini yaz. (Eğer bir maçın oyuncu baremi henüz açılmamışsa 'Oyuncu baremleri henüz açılmadı' yazıp geç, asla oyuncu uydurma).
    2. SIFIR SAKATLIK UYDURMA YASAĞI: Sakatlıklardan bahsederken SADECE yukarıdaki `GÜNCEL SAKATLIK LİSTESİ` içinde yazan isimleri ve o ismin karşısındaki takımı kullan. Listede olmayan hiçbir oyuncuya 'sakat' veya 'yok' deme. Bir takımın sakatı listede yoksa sakatlıktan hiç bahsetme, sadece takım temposu ve eşleşme üzerinden gerekçe yaz.
    3. SAYI, RİBAUND VE ASİST DENGESİ: Sadece sayı bahisi verme! Takımların temposuna, boyalı alan savunmasına ve asist izin oranlarına göre SAYI, RİBAUND ve ASİST tercihlerini dengeli dağıt.
    4. Merdiven adayı için yukarıdaki listede seçtiğin oyunculardan FARKLI, tavan yapmaya en uygun tek bir oyuncu seç.
    5. Yıldız (*) işareti veya gereksiz parantezler kullanma. Sadece aşağıdaki sade şablonu uygula:

    🔒 GECENİN EN NET 3 KİLİT TERCİHİ

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Yurt dışı: [Oran])
    📌 Neden: [En net istatistiksel / oyun tarzı / eksik gerekçesi - maksimum 2 kısa cümle.]

    2) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Yurt dışı: [Oran])
    📌 Neden: [Maksimum 2 kısa cümle.]

    3) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Yurt dışı: [Oran])
    📌 Neden: [Maksimum 2 kısa cümle.]

    ──────────────

    📋 TÜM NBA BÜLTENİ ANALİZİ ({mac_sayisi} MAÇ)

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Yurt dışı: [Oran])
    📌 Neden: [Oyun tarzı ve eksiklere göre kısa gerekçe - maksimum 2 kısa cümle.]

    (Bültendeki {mac_sayisi} maçın tamamını 2, 3, 4... şeklinde sırayla yaz)

    ──────────────

    🪜 GECENİN MERDİVEN ADAYI

    👤 [Farklı Bir Oyuncu Adı] ([Maç])
    📈 Basamaklar: [1. Barem] / [2. Barem] / [3. Barem]
    📌 Neden: [Tavan yapma gerekçesi - maksimum 2 kısa cümle.]
    """
    try:
        cevap = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=istek,
        )
        uzun_mesaj_gonder(chat_id, cevap.text)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Yapay zeka yanıt hatası: {e}")

@bot.message_handler(commands=['mac'])
def ozel_mac_analizi(message):
    mac_adi = message.text.replace('/mac', '').strip()
    if not mac_adi:
        bot.reply_to(message, "Örnek kullanım: /mac Boston - Cleveland")
        return
    bot.reply_to(message, f"🔍 {mac_adi} maçı Sayı, Ribaund ve Asist yönünden analiz ediliyor...")
    canli_veri = gercek_nba_verilerini_cek()
    istek = f"""
    Aşağıdaki CANLI NBA verilerini kullanarak '{mac_adi}' maçını analiz et. 
    KESİN KURAL: Sakatlıklardan bahsederken SADECE `sakatliklar` listesindeki o takıma ait isimleri kullan, listede olmayan oyuncu uydurma, yıldız (*) kullanma, sade ve kısa yaz:
    GÜNCEL SAKATLIKLAR: {canli_veri['sakatliklar']}
    OYUNCU BAREMLERİ: {canli_veri['oyuncu_baremleri']}
    
    🏀 {mac_adi}
    
    1) En Net Sayı Tercihi: [Oyuncu — Barem (Yurt dışı oranı)]
    📌 Neden: [1-2 kısa cümle]

    2) En Net Ribaund Tercihi: [Oyuncu — Barem (Yurt dışı oranı)]
    📌 Neden: [1-2 kısa cümle]

    3) En Net Asist Tercihi: [Oyuncu — Barem (Yurt dışı oranı)]
    📌 Neden: [1-2 kısa cümle]

    🪜 Maçın Merdiven Adayı: [Oyuncu — 3 Basamak]
    📌 Neden: [1-2 kısa cümle]
    """
    try:
        cevap = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=istek,
        )
        uzun_mesaj_gonder(message.chat.id, cevap.text)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Hata: {e}")

def botu_baslat():
    while True:
        try:
            bot.remove_webhook()
            print("Telegram dinleme başlatıldı...", flush=True)
            bot.infinity_polling(timeout=20, long_polling_timeout=10)
        except Exception as e:
            print(f"Bağlantı yenileniyor: {e}", flush=True)
            time.sleep(3)

if __name__ == "__main__":
    threading.Thread(target=botu_baslat, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    
