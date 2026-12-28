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
YETKILI_KULLANICI_ID = 5459306402

bot = telebot.TeleBot(TELEGRAM_TOKEN)
ai_client = genai.Client(api_key=GEMINI_API_KEY)
app = Flask(__name__)
son_istek = {}

@app.route('/')
def ana_sayfa():
    return "Bot Aktif!"

def yetki_kontrol(m):
    if YETKILI_KULLANICI_ID != 0 and m.from_user.id != YETKILI_KULLANICI_ID:
        bot.reply_to(m, "⛔ Özel kullanıma aittir.")
        return False
    return True

def spam_var(chat_id, cmd):
    k = f"{chat_id}_{cmd}"
    now = time.time()
    if k in son_istek and now - son_istek[k] < 15:
        return True
    son_istek[k] = now
    return False

def uzun_gonder(chat_id, metin):
    if len(metin) <= 3800:
        bot.send_message(chat_id, metin)
        return
    while len(metin) > 3800:
        idx = metin.rfind('\n\n', 0, 3800)
        if idx == -1:
            idx = 3800
        bot.send_message(chat_id, metin[:idx])
        metin = metin[idx:].strip()
        time.sleep(0.5)
    if metin:
        bot.send_message(chat_id, metin)

def ai_sor(prompt):
    for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        try:
            r = ai_client.models.generate_content(model=m, contents=prompt)
            return r.text
        except Exception:
            time.sleep(1)
    raise Exception("Yapay zeka sunucuları şu an yoğun.")

def veri_cek(spor_kodu, saat=28, oyuncu_cek=True):
    sonuc = {"maclar": [], "oranlar": [], "oyuncular": []}
    domain = "api." + "the-odds-api.com"
    url = f"https://{domain}/v4/sports/{spor_kodu}/odds"
    bitis = datetime.now(timezone.utc) + timedelta(hours=saat)
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "us,eu",
        "markets": "totals,spreads",
        "oddsFormat": "decimal",
        "commenceTimeTo": bitis.strftime('%Y-%m-%dT%H:%M:%SZ')
    }
    try:
        r = requests.get(url, params=params, timeout=12)
        if r.status_code == 200:
            for m in r.json():
                ad = f"{m.get('home_team')} - {m.get('away_team')}"
                sonuc["maclar"].append(ad)
                if m.get("bookmakers"):
                    sonuc["oranlar"].append({"mac": ad, "b": m["bookmakers"][:1]})
                if oyuncu_cek:
                    pu = f"https://{domain}/v4/sports/{spor_kodu}/events/{m.get('id')}/odds"
                    pp = {
                        "apiKey": ODDS_API_KEY,
                        "regions": "us,eu",
                        "markets": "player_points,player_rebounds,player_assists,player_points_alternate,player_rebounds_alternate,player_assists_alternate",
                        "oddsFormat": "decimal"
                    }
                    pr = requests.get(pu, params=pp, timeout=8)
                    if pr.status_code == 200 and pr.json().get("bookmakers"):
                        sonuc["oyuncular"].append({"mac": ad, "o": pr.json()["bookmakers"][:1]})
    except Exception as e:
        sonuc["hata"] = str(e)
    return sonuc

def nba_analiz_metni(veri):
    sayi = len(veri["maclar"])
    p = f"""
    Sen profesyonel bir NBA bahis analistisin.
    BÜLTEN ({sayi} MAÇ): {veri['maclar']}
    OYUNCU BAREMLERİ: {veri['oyuncular']}

    KESİN KURALLAR:
    1. SAKATLIK UYDURMA YASAĞI: Sakatlık verisi verilmediği için HİÇBİR oyuncuya 'sakat' veya 'yok' deme! Oyuncuların takımlarını kesinlikle karıştırma (Sadece yukarıdaki `OYUNCU BAREMLERİ` listesindeki güncel oyuncu-takım eşleşmelerini kullan).
    2. Gerekçeleri SADECE takım temposu, oyun tarzı (hızlı hücum, dış şut ağırlığı, boyalı alan savunması, asist trafiği) ve istatistiksel eşleşme üzerinden kur.
    3. FERAH DÜZEN: Maddeler arasında mutlaka 1 boş satır bırak, yıldız (*) kullanma.
    4. SAYI, RİBAUND VE ASİST DENGESİ: Sadece sayı verme; bültende SAYI, RİBAUND ve ASİST tercihlerini dengeli dağıt.
    5. Merdiven adayı yukarıdaki listeden FARKLI bir oyuncu olsun.

    ŞABLON:

    🔒 NBA GECENİN EN NET 3 KİLİT TERCİHİ

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist] (Oran: [Oran])
    📌 Neden: [Oyun tarzı ve eşleşme gerekçesi - 1-2 kısa cümle]

    2) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist] (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    3) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist] (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    ━━━━━━━━━━━━━━━━━━━━

    📋 TÜM NBA BÜLTENİ ANALİZİ ({sayi} MAÇ)

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist] (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    (Tüm {sayi} maçı aralarında 1 boş satır bırakarak sırayla yaz)

    ━━━━━━━━━━━━━━━━━━━━

    🪜 NBA GECENİN MERDİVEN ADAYI

    👤 [Farklı Bir Oyuncu] ([Maç])
    📈 Basamaklar: [1. Barem] / [2. Barem] / [3. Barem]
    📌 Neden: [1-2 kısa cümle]
    """
    return ai_sor(p)

def el_analiz_metni(veri):
    sayi = len(veri["maclar"])
    p = f"""
    Sen EuroLeague konusunda uzman bir bahis analistisin.
    EUROLEAGUE BÜLTENİ ({sayi} MAÇ): {veri['maclar']}
    MAÇ ORANLARI: {veri['oranlar']}
    OYUNCU BAREMLERİ: {veri['oyuncular']}

    KESİN KURALLAR:
    1. FERAH DÜZEN: Maddeler arasında 1 boş satır bırak, yıldız (*) kullanma.
    2. SAYI, RİBAUND VE ASİST DENGESİ: Takımların oyun tarzlarına (tempo, üçlük savunması, boyalı alan sertliği, asist trafiği) göre SAYI, RİBAUND ve ASİST tercihlerini dengeli dağıt.
    3. Emin olmadığın sakatlık veya transfer bilgisini asla uydurma.
    4. Merdiven adayı yukarıdakilerden FARKLI bir oyuncu olsun.

    ŞABLON:

    🔒 EUROLEAGUE EN NET 3 KİLİT TERCİH

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist]
    📌 Neden: [1-2 kısa cümle]

    2) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist]
    📌 Neden: [1-2 kısa cümle]

    3) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist]
    📌 Neden: [1-2 kısa cümle]

    ━━━━━━━━━━━━━━━━━━━━

    🇪🇺 TÜM EUROLEAGUE BÜLTENİ ANALİZİ ({sayi} MAÇ)

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı/Ribaund/Asist]
    📌 Neden: [1-2 kısa cümle]

    (Tüm {sayi} maçı aralarında 1 boş satır bırakarak sırayla yaz)

    ━━━━━━━━━━━━━━━━━━━━

    🪜 EUROLEAGUE MERDİVEN ADAYI

    👤 [Farklı Bir Oyuncu] ([Maç])
    📈 Basamaklar: [1. Basamak] / [2. Basamak] / [3. Basamak]
    📌 Neden: [1-2 kısa cümle]
    """
    return ai_sor(p)

@bot.message_handler(commands=['start', 'yardim'])
def start_cmd(m):
    if not yetki_kontrol(m):
        return
    txt = (
        "🏀 NBA & EuroLeague Pro Bot Aktif\n\n"
        "🇺🇸 NBA KOMUTLARI:\n"
        "• /analiz — En net 3 kilit + tüm NBA bülteni\n"
        "• /paylas — Kanala hazır akıcı NBA paylaşımı\n"
        "• /kupon — Güvenli alt baremlerden Kasa Katlama kombinesi\n"
        "• /mac Takım1 - Takım2 — Tek NBA maçı analizi\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🇪🇺 EUROLEAGUE KOMUTLARI:\n"
        "• /euroleague — En net 3 kilit + tüm EuroLeague bülteni\n"
        "• /elpaylas — Kanala hazır akıcı EuroLeague paylaşımı\n"
        "• /elkupon — EuroLeague Kasa Katlama kombinesi\n"
        "• /elmac Takım1 - Takım2 — Tek EuroLeague maçı analizi"
    )
    bot.reply_to(m, txt)

@bot.message_handler(commands=['analiz'])
def cmd_analiz(m):
    if not yetki_kontrol(m) or spam_var(m.chat.id, "analiz"):
        return
    bot.reply_to(m, "⏳ NBA en net 3 kilit ve tüm bülten analiz ediliyor...")
    v = veri_cek("basketball_nba", 28, True)
    if not v["maclar"]:
        bot.reply_to(m, "⚠️ NBA maç verisi alınamadı.")
        return
    try:
        uzun_gonder(m.chat.id, nba_analiz_metni(v))
    except Exception as e:
        bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['paylas'])
def cmd_paylas(m):
    if not yetki_kontrol(m) or spam_var(m.chat.id, "paylas"):
        return
    bot.reply_to(m, "✍️ NBA kanal paylaşım metni hazırlanıyor...")
    v = veri_cek("basketball_nba", 28, True)
    if not v["maclar"]:
        bot.reply_to(m, "⚠️ Veri alınamadı.")
        return
    p = f"CANLI NBA VERİSİ: {v}\nGecenin en net 3 oyuncu tercihini (Sayı, Ribaund, Asist karışık) seç. Sakatlık uydurma, sadece oyun tarzı ve eşleşme yaz. Telegram kanalında doğrudan paylaşılacak akıcı, samimi 'ben' diliyle yazılmış gönderi hazırla. Yıldız (*) kullanma, maddeler arası 1 boş satır bırak, en alta beğeni isteyen samimi kapanış ekle."
    try:
        uzun_gonder(m.chat.id, ai_sor(p))
    except Exception as e:
        bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['kupon'])
def cmd_kupon(m):
    if not yetki_kontrol(m) or spam_var(m.chat.id, "kupon"):
        return
    bot.reply_to(m, "🎟️ NBA Kasa Katlama kombinesi hazırlanıyor...")
    v = veri_cek("basketball_nba", 28, True)
    if not v["maclar"]:
        bot.reply_to(m, "⚠️ Veri alınamadı.")
        return
    p = f"CANLI NBA VERİSİ: {v}\nAlternatif baremleri kullanarak 1.45 - 1.72 oran aralığındaki EN GÜVENLİ 2 veya 3 seçimi birleştirip toplam 2.35 - 2.85 oranlı 'NBA Kasa Katlama Kombinesi' oluştur. Yıldız (*) kullanma, maddeler arası 1 boş satır bırak, sakatlık uydurma, toplam oranı yaz."
    try:
        uzun_gonder(m.chat.id, ai_sor(p))
    except Exception as e:
        bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['mac'])
def cmd_mac(m):
    if not yetki_kontrol(m):
        return
    ad = m.text.replace('/mac', '').strip()
    if not ad:
        bot.reply_to(m, "Örnek: /mac Boston - Cleveland")
        return
    bot.reply_to(m, f"🔍 {ad} analiz ediliyor...")
    v = veri_cek("basketball_nba", 28, True)
    
