import os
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
    sonuc = {"maclar_ve_oranlar": [], "sakatliklar": []}
    
    # 1. The Odds API'den o gecenin gerçek NBA maçlarını ve alt/üst oranlarını çeker
    odds_domain = "api." + "the-odds-api.com"
    odds_url = f"https://{odds_domain}/v4/sports/basketball_nba/odds"
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "us,eu",
        "markets": "h2h,totals",
        "oddsFormat": "decimal"
    }
    try:
        r = requests.get(odds_url, params=params, timeout=10)
        if r.status_code == 200:
            maclar = r.json()[:6]
            sonuc["maclar_ve_oranlar"] = maclar
            
            # İlk 3 maç için gerçek oyuncu baremlerini (sayı, ribaund, asist) çeker
            oyuncu_listesi = []
            for m in maclar[:3]:
                m_id = m.get("id")
                p_url = f"https://{odds_domain}/v4/sports/basketball_nba/events/{m_id}/odds"
                p_params = {
                    "apiKey": ODDS_API_KEY,
                    "regions": "us",
                    "markets": "player_points,player_rebounds,player_assists",
                    "oddsFormat": "decimal"
                }
                pr = requests.get(p_url, params=p_params, timeout=8)
                if pr.status_code == 200:
                    oyuncu_listesi.append(pr.json())
            sonuc["oyuncu_baremleri"] = oyuncu_listesi
        else:
            sonuc["hata_odds"] = f"API Kod: {r.status_code} - {r.text}"
    except Exception as e:
        sonuc["hata_odds"] = str(e)

    # 2. ESPN üzerinden güncel NBA sakatlık raporunu çeker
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
                    for i in takim.get("injuries", [])[:4]
                ]
                if eksikler:
                    sonuc["sakatliklar"].append(f"{t_adi}: {', '.join(eksikler)}")
    except Exception:
        pass

    return sonuc

@bot.message_handler(commands=['start', 'yardim'])
def karsilama(message):
    metin = (
        "🏀 **NBA Yapay Zeka & Oran Analiz Botu Aktif!**\n\n"
        "Komutlar:\n"
        "• `/analiz` - Bu gecenin **gerçek NBA bültenini**, yurt dışı oyuncu baremlerini ve anlık sakatlık raporunu çekip en mantıklı 3 bahsi önerir.\n"
        "• `/mac Takım1 - Takım2` - Belirttiğin maçın gerçek oran ve sakatlık analizini yapar."
    )
    bot.reply_to(message, metin, parse_mode="Markdown")

@bot.message_handler(commands=['analiz'])
def gunun_analizi(message):
    bot.reply_to(message, "⏳ Bu gecenin gerçek NBA maçları, yurt dışı oyuncu baremleri ve güncel sakatlık raporu çekiliyor... Lütfen 15 saniye bekleyin.")
    
    canli_veri = gercek_nba_verilerini_cek()
    
    if not canli_veri.get("maclar_ve_oranlar"):
        hata_detay = canli_veri.get("hata_odds", "Bilinmeyen bağlantı hatası")
        bot.reply_to(message, f"⚠️ Yurt dışı oran verisi çekilemedi.\nDetay: {hata_detay}")
        return

    istek = f"""
    Sen profesyonel bir NBA bahis analistisin. SADECE aşağıda sana verdiğim CANLI ve GERÇEK verilere dayanarak analiz yap. Listede olmayan hiçbir maçı, oyuncuyu veya eski kadroyu kesinlikle uydurma!

    CANLI VERİLER:
    {canli_veri}

    Görevin:
    1. Yukarıdaki `maclar_ve_oranlar` ve `oyuncu_baremleri` listesindeki GERÇEK maçları ve GERÇEK baremleri incele.
    2. `sakatliklar` listesindeki eksik oyuncuların takımlara etkisini ve maç temposunu değerlendir.
    3. Ağırlıklı olarak **Oyuncu Bahisleri (Sayı, Ribaund, Asist)** ve yanına **Maç Alt/Üst** olmak üzere en mantıklı 3 bahis önerisini seç.
    4. Her öneriyi şu formatta net ve Türkçe yaz:
       🏀 Maç: [Gerçek Ev Sahibi - Gerçek Deplasman]
       🎯 Öneri: [Oyuncu Adı + Gerçek Barem Üst/Alt veya Maç Alt/Üst]
       📉 Yurt Dışı Oran & Barem: [Verideki gerçek yurt dışı oranı ve İddaa kıyaslama notu]
       💡 Gerekçe: [Canlı sakatlık raporundaki eksiklerin etkisi ve oyun temposu - max 2 cümle]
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
        bot.reply_to(message, "Lütfen komutun yanına maç adını yazın. Örnek:\n`/mac Lakers - Celtics`", parse_mode="Markdown")
        return
    bot.reply_to(message, f"🔍 **{mac_adi}** için canlı oranlar ve sakatlık raporu çekiliyor...", parse_mode="Markdown")
    canli_veri = gercek_nba_verilerini_cek()
    istek = f"""
    Aşağıdaki CANLI NBA verilerini kullanarak '{mac_adi}' maçını analiz et. Veride olmayan hiçbir bilgi uydurma!
    CANLI VERİ: {canli_veri}
    
    Bu maçtaki gerçek yurt dışı oranlarına ve canlı sakatlık listesine göre:
    - En mantıklı 2 **Oyuncu Bahsi**
    - En mantıklı 1 **Maç Alt/Üst** tahminini gerekçeleriyle Türkçe yaz.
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
    bot.infinity_polling()

if __name__ == "__main__":
    threading.Thread(target=botu_baslat, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
    
