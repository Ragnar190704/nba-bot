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

def nba_verilerini_cek():
    url = f"https://the-odds-api.com{ODDS_API_KEY}&regions=us,eu&markets=h2h,totals&oddsFormat=decimal"
    try:
        yanit = requests.get(url, timeout=10)
        if yanit.status_code == 200:
            return yanit.json()[:6]
    except Exception:
        return None
    return None

@bot.message_handler(commands=['start', 'yardim'])
def karsilama(message):
    metin = (
        "🏀 **NBA Yapay Zeka & Oran Analiz Botu Aktif!**\n\n"
        "Kullanabileceğin komutlar:\n"
        "• `/analiz` - Günün NBA maçlarını, yurt dışı oranlarını, sakatlıkları ve takım temposunu tarayıp **en mantıklı oyuncu ve alt/üst bahislerini** önerir.\n"
        "• `/mac Takım1 - Takım2` - İstediğin tek bir maçı detaylı analiz eder (Örn: `/mac Lakers - Celtics`)."
    )
    bot.reply_to(message, metin, parse_mode="Markdown")

@bot.message_handler(commands=['analiz'])
def gunun_analizi(message):
    bot.reply_to(message, "⏳ Günün NBA maçları, yurt dışı oran açıkları ve güncel kadro eksikleri analiz ediliyor... Lütfen 10-15 saniye bekleyin.")
    oran_verisi = nba_verilerini_cek()
    istek = f"""
    Sen profesyonel bir NBA bahis ve istatistik analistisin. 
    Elimizdeki güncel yurt dışı maç ve barem verileri şunlar: {oran_verisi}
    
    Görevin:
    1. Bugünün NBA programındaki maçları, güncel sakatlık/eksik oyuncu durumlarını, takımların oyun temposunu (Pace) ve yukarıdaki yurt dışı oran hareketlerini değerlendir.
    2. Ağırlıklı olarak **Oyuncu Bahisleri (Sayı, Ribaund, Asist Üst/Alt)** olmak üzere, yanına en güvenilir **Maç Alt/Üst** fırsatlarını da ekleyerek **en mantıklı 3 bahis önerisini** seç.
    3. Her öneri için şu formatta kısa, net ve Türkçe yanıt ver:
       🏀 Maç: [Ev Sahibi - Deplasman]
       🎯 Öneri: [Oyuncu Adı + Barem veya Alt/Üst Seçeneği]
       📉 Oran / Değer Analizi: [Yurt dışı oranı ve İddaa için dikkat edilmesi gereken oran açığı/barem farkı]
       💡 Gerekçe: [Sakatlık etkisi, dakika artışı veya takım temposu açıklaması - max 2 cümle]
    """
    try:
        cevap = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=istek,
        )
        bot.send_message(message.chat.id, cevap.text)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Analiz sırasında bir hata oluştu: {e}")

@bot.message_handler(commands=['mac'])
def ozel_mac_analizi(message):
    mac_adi = message.text.replace('/mac', '').strip()
    if not mac_adi:
        bot.reply_to(message, "Lütfen komutun yanına maç adını yazın. Örnek:\n`/mac Boston Celtics - Miami Heat`", parse_mode="Markdown")
        return
    bot.reply_to(message, f"🔍 **{mac_adi}** maçı için kadro eksikleri, oyuncu eşleşmeleri ve oran fırsatları taranıyor...", parse_mode="Markdown")
    istek = f"""
    NBA'deki '{mac_adi}' karşılaşmasını detaylı analiz et.
    Güncel sakat/eksik oyuncuları, takımların savunma zaafiyetlerini ve temposunu dikkate alarak:
    - En mantıklı 2 **Oyuncu Bahsi** (Sayı/Ribaund/Asist)
    - En mantıklı 1 **Maç Alt/Üst** tahminini gerekçeleriyle ve yurt dışı barem beklentisiyle Türkçe olarak yaz.
    """
    try:
        cevap = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=istek,
        )
        bot.send_message(message.chat.id, cevap.text)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Hata oluştu: {e}")

def botu_baslat():
    bot.infinity_polling()

if __name__ == "__main__":
    threading.Thread(target=botu_baslat, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
    
