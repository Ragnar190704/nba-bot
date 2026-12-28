import os
import time
import threading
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

@app.route('/')
def ana_sayfa():
    return "NBA Analiz Botu Aktif!"

def gercek_nba_verilerini_cek():
    sonuc = {"maclar": [], "oyuncu_baremleri": [], "sakatliklar": []}
    odds_domain = "api." + "the-odds-api.com"
    odds_url = f"https://{odds_domain}/v4/sports/basketball_nba/odds"
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "us,eu",
        "markets": "totals",
        "oddsFormat": "decimal"
    }
    try:
        r = requests.get(odds_url, params=params, timeout=10)
        if r.status_code == 200:
            maclar = r.json()[:6]
            sonuc["maclar"] = maclar
            oyuncu_listesi = []
            for m in maclar[:4]:
                m_id = m.get("id")
                p_url = f"https://{odds_domain}/v4/sports/basketball_nba/events/{m_id}/odds"
                p_params = {
                    "apiKey": ODDS_API_KEY,
                    "regions": "us",
                    "markets": "player_points,player_rebounds,player_assists,player_points_alternate,player_rebounds_alternate,player_assists_alternate",
                    "oddsFormat": "decimal"
                }
                pr = requests.get(p_url, params=p_params, timeout=10)
                if pr.status_code == 200:
                    oyuncu_listesi.append(pr.json())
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
            for takim in data.get("injuries", []):
                t_adi = takim.get("displayName", "")
                eksikler = [
                    f"{i.get('athlete', {}).get('displayName')} ({i.get('status')})"
                    for i in takim.get("injuries", [])
                ]
                if eksikler:
                    sonuc["sakatliklar"].append(f"{t_adi} Eksikleri: {', '.join(eksikler)}")
    except Exception:
        pass

    return sonuc

@bot.message_handler(commands=['start', 'yardim'])
def karsilama(message):
    metin = (
        "🏀 NBA Analiz Botu Aktif\n\n"
        "Komutlar:\n"
        "• /analiz - Gecenin en mantıklı 3 oyuncu tercihini ve 1 merdiven adayını sade şekilde listeler.\n"
        "• /mac Takım1 - Takım2 - Tek bir maçın analizini yapar."
    )
    bot.reply_to(message, metin)

@bot.message_handler(commands=['analiz'])
def gunun_analizi(message):
    bot.reply_to(message, "⏳ Kadrolar, eksikler ve oranlar taranıyor... Lütfen 15 saniye bekleyin.")
    canli_veri = gercek_nba_verilerini_cek()
    if not canli_veri.get("maclar"):
        hata_detay = canli_veri.get("hata_odds", "Bağlantı hatası")
        bot.reply_to(message, f"⚠️ Veri çekilemedi: {hata_detay}")
        return

    istek = f"""
    Sen profesyonel bir NBA bahis analistisin. 
    CANLI VERİLER: {canli_veri}

    KURALLAR:
    1. ASLA eski hafızandan takım veya oyuncu uydurma (Örn: Kawhi Leonard Clippers oyuncusudur, Raptors değil). Sadece yukarıdaki `sakatliklar` ve `oyuncu_baremleri` listesindeki güncel takım-oyuncu eşleşmelerini kullan.
    2. Hem 1.80-2.10 bandındaki ana baremleri hem alternatif baremleri serbestçe kullan.
    3. Bir takımdaki eksik oyuncunun hem kendi takımına hem de RAKİP takıma etkisine ve takım oyun temposuna bakarak Sayı, Ribaund ve Asist tercihleri seç.
    4. Metni kesinlikle kalabalık yapma, yıldız (*) veya gereksiz parantez kullanma. Aşağıdaki sade şablonun dışına çıkma:

    🔥 GECENİN EN MANTIKLI 3 OYUNCU TERCİHİ

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist] (Yurt dışı: [Oran])
    📌 Neden: [Hangi eksik veya oyun tarzı bu tercihi doğuruyor? Maksimum 2 kısa cümle.]

    2) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist] (Yurt dışı: [Oran])
    📌 Neden: [Maksimum 2 kısa cümle.]

    3) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist] (Yurt dışı: [Oran])
    📌 Neden: [Maksimum 2 kısa cümle.]

    ──────────────

    🪜 GECENİN MERDİVEN ADAYI

    👤 [Oyuncu Adı] ([Maç])
    📈 Basamaklar: [1. Barem] / [2. Barem] / [3. Barem]
    📌 Neden: [Tavan yapma gerekçesi - maksimum 2 kısa cümle.]
    """
    try:
        cevap = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=istek,
        )
        bot.send_message(message.chat.id, cevap.text)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Yapay zeka yanıt hatası: {e}")

@bot.message_handler(commands=['mac'])
def ozel_mac_analizi(message):
    mac_adi = message.text.replace('/mac', '').strip()
    if not mac_adi:
        bot.reply_to(message, "Örnek kullanım: /mac Boston - Cleveland")
        return
    bot.reply_to(message, f"🔍 {mac_adi} maçı analiz ediliyor...")
    canli_veri = gercek_nba_verilerini_cek()
    istek = f"""
    Aşağıdaki CANLI NBA verilerini kullanarak '{mac_adi}' maçını analiz et. Eski hafızandan oyuncu/takım uydurma, yıldız (*) kullanma, sade ve kısa yaz:
    CANLI VERİ: {canli_veri}
    
    🏀 {mac_adi}
    
    1) Ev Sahibi Tercihi: [Oyuncu — Barem (Yurt dışı oranı)]
    📌 Neden: [1-2 kısa cümle]

    2) Deplasman Tercihi: [Oyuncu — Barem (Yurt dışı oranı)]
    📌 Neden: [1-2 kısa cümle]

    🪜 Maçın Merdiven Adayı: [Oyuncu — 3 Basamak]
    📌 Neden: [1-2 kısa cümle]
    """
    try:
        cevap = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=istek,
        )
        bot.send_message(message.chat.id, cevap.text)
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
    app.run(host="0.0.0.0", port=port)
