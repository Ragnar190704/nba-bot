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
    sonuc = {"maclar_ve_oranlar": [], "oyuncu_baremleri": [], "sakatliklar": []}
    odds_domain = "api." + "the-odds-api.com"
    
    # 1. Günün gerçek maçlarını ve toplam sayı baremlerini çeker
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
            sonuc["maclar_ve_oranlar"] = maclar
            
            # 2. İlk 4 maç için hem ana (1.80-2.10) hem alternatif oyuncu baremlerini çeker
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

    # 3. ESPN üzerinden güncel NBA sakatlık raporunu eksiksiz çeker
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
                    sonuc["sakatliklar"].append(f"{t_adi}: {', '.join(eksikler)}")
    except Exception:
        pass

    return sonuc

@bot.message_handler(commands=['start', 'yardim'])
def karsilama(message):
    metin = (
        "🏀 **NBA Rol Kayması & Merdiven (Ladder) Analiz Botu Aktif!**\n\n"
        "Komutlar:\n"
        "• `/analiz` - Bu gecenin maçlarındaki sakatlıkları (iki takım için de) ve oyun tarzlarını tarayıp **en mantıklı sayı/ribaund/asist tercihlerini + günün merdiven adayını** yurt dışı oranlarıyla verir.\n"
        "• `/mac Takım1 - Takım2` - Seçtiğin tek bir maçtaki iki takımın eksiklerini, rol kaymalarını ve o maçın merdiven oyuncusunu analiz eder."
    )
    bot.reply_to(message, metin, parse_mode="Markdown")

@bot.message_handler(commands=['analiz'])
def gunun_analizi(message):
    bot.reply_to(message, "⏳ İki taraflı kadro eksikleri, rol kaymaları, takım oyun tarzları ve merdiven adayları taranıyor... Lütfen 15-20 saniye bekleyin.")
    
    canli_veri = gercek_nba_verilerini_cek()
    
    if not canli_veri.get("maclar_ve_oranlar"):
        hata_detay = canli_veri.get("hata_odds", "Bağlantı hatası")
        bot.reply_to(message, f"⚠️ Veri çekilemedi: {hata_detay}")
        return

    istek = f"""
    Sen üst düzey bir NBA taktik ve oyuncu bahisleri (Player Props) analistisin. 
    SADECE aşağıdaki CANLI verilere dayanarak analiz yap; listede olmayan hiçbir maçı veya oyuncuyu uydurma.

    CANLI VERİLER:
    {canli_veri}

    ANALİZ MANTIĞI VE KURALLAR:
    1. **Oran Kısıtlaması Yok:** Hem 1.80 - 2.15 bandındaki ana baremleri hem de alternatif baremleri serbestçe değerlendir. Yurt dışındaki gerçek baremi ve gerçek oranı net olarak yaz ki kullanıcı İddaa'daki oranla kıyaslayabilsin.
    2. **Çift Taraflı Eksik Etkisi:** Bir takımda önemli bir oyuncu eksikse (örneğin X takımında yıldız forvet veya pivot yoksa), sadece o takımda top kullanımı/ribaundu artacak oyuncuyu değil; **RAKİP TAKIMDA** da savunma eşleşmesi rahatlayacak veya boyalı alanda üstünlük kuracak oyuncuyu mutlaka değerlendir.
    3. **Takım Oyun Tarzı Eşleşmesi:** Takımların temposu (Pace), üçlük hacmi (uzun ribaundlar), boyalı alan savunma zaafı ve top paylaşım düzenine göre **Sayı, Ribaund ve Asist** fırsatlarını ayıkla.
    4. **Ana Öneriler (3 Adet):** Gecenin en net **Sayı, Ribaund ve Asist** tercihlerini (hem eksik olan takımdan hem rakiplerden karmalayarak) seç.
    5. **Günün Merdiven (Ladder) Adayı (1 Adet):** Eksiklerin yarattığı boşluk ve oyun temposu nedeniyle tavan yapma potansiyeli en yüksek tek oyuncuyu seç ve **3 basamaklı merdiven baremi** (Örn: 18+ / 20+ / 22+ Sayı veya 8+ / 10+ / 12+ Ribaund) öner.

    YANIT FORMATI (Net, akıcı ve Türkçe):
    
    🔥 **GECENİN EN MANTIKLI OYUNCU TERCİHLERİ**
    
    1️⃣ **Maç:** [Ev Sahibi - Deplasman]
    👤 **Tercih:** [Oyuncu Adı — Sayı / Ribaund / Asist Seçeneği]
    📉 **Yurt Dışı Barem & Oran:** [Verideki gerçek yurt dışı baremi ve oranı — Örn: 1.88]
    🧠 **Oyun Tarzı & Eksik Analizi:** [Hangi eksiğin dakikası/rolü kayıyor veya rakip takımda hangi eşleşme avantajı doğuyor? 2-3 net cümle]

    *(2️⃣ ve 3️⃣. tercihleri de aynı formatta yaz)*

    🪜 **GECENİN MERDİVEN (LADDER) ADAYI**
    👤 **Oyuncu & Maç:** [Oyuncu Adı — Maç]
    📈 **Merdiven Basamakları:** [Düşük Barem / Orta Barem / Yüksek Tavan Barem ve yurt dışı oranları]
    💡 **Neden Merdiven Alınmalı?:** [Dakika artışı, eksikler ve takım oyun tarzı üzerinden tavan yapma gerekçesi]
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
        bot.reply_to(message, "Lütfen komutun yanına maç adını yazın. Örnek:\n`/mac Boston - Cleveland`", parse_mode="Markdown")
        return
    bot.reply_to(message, f"🔍 **{mac_adi}** maçı için iki takımın eksikleri, oyun tarzları ve merdiven adayı analiz ediliyor...", parse_mode="Markdown")
    canli_veri = gercek_nba_verilerini_cek()
    istek = f"""
    Aşağıdaki CANLI NBA verilerini kullanarak '{mac_adi}' maçını iki takımın eksikleri ve oyun tarzları açısından analiz et. Veride olmayan hiçbir bilgi uydurma!
    CANLI VERİ: {canli_veri}
    
    1. **Ev Sahibi Tarafından En Mantıklı Tercih (Sayı/Ribaund/Asist):** (Eksikler ve rakibin savunma tarzına göre + yurt dışı barem ve oranı)
    2. **Deplasman Tarafından En Mantıklı Tercih (Sayı/Ribaund/Asist):** (Rakibin eksiklerinden doğan eşleşme avantajına göre + yurt dışı barem ve oranı)
    3. **Bu Maçın Merdiven (Ladder) Oyuncusu:** (3 basamaklı barem, yurt dışı oranları ve tavan yapma gerekçesi)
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
    
