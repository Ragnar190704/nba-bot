import os, time, threading, requests, telebot
from datetime import datetime, timezone, timedelta
from flask import Flask
from google import genai
from google.genai import types

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
ODDS_API_KEY = os.environ.get("ODDS_API_KEY")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
YETKILI_ID = 5459306402

bot = telebot.TeleBot(TELEGRAM_TOKEN)
ai_client = genai.Client(api_key=GEMINI_API_KEY)
app = Flask(__name__)
son_istek, onbellek = {}, {}

@app.route('/')
def home(): return "Aktif"

def yetkili(m):
    if YETKILI_ID != 0 and m.from_user.id != YETKILI_ID:
        bot.reply_to(m, "⛔ Özel kullanıma aittir.")
        return False
    return True

def spam(cid, cmd):
    k, now = f"{cid}_{cmd}", time.time()
    if k in son_istek and now - son_istek[k] < 10: return True
    son_istek[k] = now
    return False

def gonder(cid, metin):
    while len(metin) > 3800:
        i = metin.rfind('\n\n', 0, 3800)
        if i == -1: i = 3800
        bot.send_message(cid, metin[:i])
        metin = metin[i:].strip()
        time.sleep(0.5)
    if metin: bot.send_message(cid, metin)

def ai_sor(prompt):
    ayar = types.GenerateContentConfig(temperature=0.0)
    for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        try: return ai_client.models.generate_content(model=m, contents=prompt, config=ayar).text
        except Exception: time.sleep(1)
    raise Exception("AI yoğun, tekrar dene.")

def veri_cek(spor, saat=28):
    res = {"maclar": [], "oranlar": [], "oyuncular": []}
    dom = "api." + "the-odds-api.com"
    bitis = (datetime.now(timezone.utc) + timedelta(hours=saat)).strftime('%Y-%m-%dT%H:%M:%SZ')
    try:
        r = requests.get(f"https://{dom}/v4/sports/{spor}/odds", params={
            "apiKey": ODDS_API_KEY, "regions": "us,eu", "markets": "totals,spreads",
            "oddsFormat": "decimal", "commenceTimeTo": bitis
        }, timeout=12)
        if r.status_code == 200:
            for m in r.json():
                ad = f"{m.get('home_team')} - {m.get('away_team')}"
                res["maclar"].append(ad)
                if m.get("bookmakers"): res["oranlar"].append({"mac": ad, "b": m["bookmakers"][:1]})
                pr = requests.get(f"https://{dom}/v4/sports/{spor}/events/{m.get('id')}/odds", params={
                    "apiKey": ODDS_API_KEY, "regions": "us,eu",
                    "markets": "player_points,player_rebounds,player_assists,player_points_alternate,player_rebounds_alternate,player_assists_alternate",
                    "oddsFormat": "decimal"
                }, timeout=8)
                if pr.status_code == 200 and pr.json().get("bookmakers"):
                    res["oyuncular"].append({"mac": ad, "o": pr.json()["bookmakers"][:1]})
    except Exception: pass
    return res

def analiz_yap(lig, veri):
    s = len(veri["maclar"])
    p = f"""Sen uzman bir {lig} analistisin. MAÇLAR ({s}): {veri['maclar']} | ORANLAR: {veri['oranlar']} | OYUNCULAR: {veri['oyuncular']}
KURALLAR:
1. 'EN NET 3 KİLİT TERCİH' bölümündeki 3 seçimi MUTLAKA 3 FARKLI MAÇTAN seç (1 Sayı, 1 Ribaund, 1 Asist olsun).
2. SAKATLIK UYDURMA YASAĞI: Hiçbir oyuncuya sakat/yok deme, sadece takım temposu ve eşleşme gerekçesi yaz.
3. Maddeler arası 1 boş satır bırak, yıldız (*) kullanma. Merdiven adayı farklı oyuncu olsun.
ŞABLON:
🔒 {lig} EN NET 3 KİLİT TERCİH

1) [1. Farklı Maç]
🎯 [Oyuncu] — [Barem + Sayı] (Oran: [Oran])
📌 Neden: [1-2 kısa cümle]

2) [2. Farklı Maç]
🎯 [Oyuncu] — [Barem + Ribaund] (Oran: [Oran])
📌 Neden: [1-2 kısa cümle]

3) [3. Farklı Maç]
🎯 [Oyuncu] — [Barem + Asist] (Oran: [Oran])
📌 Neden: [1-2 kısa cümle]

━━━━━━━━━━━━━━━━━━━━

📋 TÜM {lig} BÜLTENİ ({s} MAÇ)

1) [Maç]
🎯 [Oyuncu] — [Barem + Sayı/Ribaund/Asist] (Oran: [Oran])
📌 Neden: [1-2 kısa cümle]

(Tüm {s} maçı aralarında 1 boş satırla yaz)

━━━━━━━━━━━━━━━━━━━━

🪜 {lig} MERDİVEN ADAYI

👤 [Farklı Oyuncu] ([Maç])
📈 Basamaklar: [1. Barem] / [2. Barem] / [3. Barem]
📌 Neden: [1-2 kısa cümle]"""
    return ai_sor(p)

@bot.message_handler(commands=['start', 'yardim'])
def cmd_start(m):
    if not yetkili(m): return
    gonder(m.chat.id, "🏀 NBA & EuroLeague Bot Aktif\n\n🇺🇸 NBA:\n• /analiz — En net 3 kilit (3 farklı maç) + tüm bülten\n• /paylas — Kanala hazır NBA metni\n• /kupon — Kasa Katlama kombinesi\n• /mac Takım1 - Takım2 — Tek maç\n\n🇪🇺 EUROLEAGUE:\n• /euroleague — En net 3 kilit + tüm bülten\n• /elpaylas — Kanala hazır EL metni\n• /elkupon — EL Kasa Katlama kombinesi\n• /elmac Takım1 - Takım2 — Tek EL maçı\n\n🔄 /yenile — Hafızayı sıfırlar")

@bot.message_handler(commands=['yenile'])
def cmd_yenile(m):
    if not yetkili(m): return
    onbellek.clear()
    bot.reply_to(m, "🔄 Hafıza sıfırlandı!")

@bot.message_handler(commands=['analiz', 'euroleague'])
def cmd_tam(m):
    el = m.text.startswith('/euroleague')
    if not yetkili(m) or spam(m.chat.id, "el" if el else "nba"): return
    lig = "EUROLEAGUE" if el else "NBA"
    gun = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%d")
    k = f"{lig}_{gun}"
    if k in onbellek:
        gonder(m.chat.id, onbellek[k])
        return
    bot.reply_to(m, f"⏳ {lig} analiz ediliyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 28)
    if not v["maclar"]:
        bot.reply_to(m, f"⚠️ {lig} maçı bulunamadı.")
        return
    try:
        res = analiz_yap(lig, v)
        onbellek[k] = res
        gonder(m.chat.id, res)
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['paylas', 'elpaylas'])
def cmd_paylas(m):
    el = m.text.startswith('/elpaylas')
    if not yetkili(m) or spam(m.chat.id, "p"): return
    lig = "EuroLeague" if el else "NBA"
    bot.reply_to(m, f"✍️ {lig} kanal metni hazırlanıyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 28)
    if not v["maclar"]: return bot.reply_to(m, "⚠️ Veri yok.")
    p = f"VERİ ({lig}): {v}\n3 FARKLI MAÇTAN en net 3 oyuncu tercihini (1 Sayı, 1 Ribaund, 1 Asist) seç. Sakatlık uydurma. Telegram kanalında paylaşılacak akıcı, samimi 'ben' diliyle gönderi hazırla. Yıldız (*) kullanma, maddeler arası 1 boş satır bırak, en alta beğeni isteyen kapanış ekle."
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['kupon', 'elkupon'])
def cmd_kupon(m):
    el = m.text.startswith('/elkupon')
    if not yetkili(m) or spam(m.chat.id, "k"): return
    lig = "EuroLeague" if el else "NBA"
    bot.reply_to(m, f"🎟️ {lig} Kasa Katlama hazırlanıyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 28)
    if not v["maclar"]: return bot.reply_to(m, "⚠️ Veri yok.")
    p = f"VERİ ({lig}): {v}\nFARKLI MAÇLARDAN güvenli alt baremlerle 1.45 - 1.72 oran aralığında 2 veya 3 seçimi birleştirip toplam 2.35 - 2.85 oranlı '{lig} Kasa Katlama Kombinesi' oluştur. Sakatlık uydurma, yıldız (*) kullanma, maddeler arası 1 boş satır bırak, toplam oranı yaz."
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['mac', 'elmac'])
def cmd_tek(m):
    if not yetkili(m): return
    el = m.text.startswith('/elmac')
    ad = m.text.replace('/elmac', '').replace('/mac', '').strip()
    if not ad: return bot.reply_to(m, "Örnek: /mac Boston - Cleveland")
    bot.reply_to(m, f"🔍 {ad} analiz ediliyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 96 if el else 28)
    p = f"VERİ: {v}\n'{ad}' maçı için En Net Sayı, En Net Ribaund, En Net Asist tercihini ve 3 basamaklı Merdiven Adayını yaz. Sakatlık uydurma, yıldız (*) kullanma, maddeler arası 1 boş satır bırak."
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

def zamanlayici():
    ng, eg = None, None
    while True:
        try:
            tr = datetime.now(timezone.utc) + timedelta(hours=3)
            g = tr.strftime("%Y-%m-%d")
            if YETKILI_ID != 0 and tr.hour == 0 and tr.minute == 30 and ng != g:
                ng = g
                v = veri_cek("basketball_nba", 28)
                if v["maclar"]:
                    s = analiz_yap("NBA", v)
                    onbellek[f"NBA_{g}"] = s
                    gonder(YETKILI_ID, "🌙 Saat 00:30 Otomatik NBA Analizi:\n\n" + s)
            if YETKILI_ID != 0 and tr.hour == 18 and tr.minute == 30 and eg != g:
                eg = g
                v = veri_cek("basketball_euroleague", 12)
                if v["maclar"]:
                    s = analiz_yap("EUROLEAGUE", v)
                    onbellek[f"EUROLEAGUE_{g}"] = s
                    gonder(YETKILI_ID, "🇪🇺 Saat 18:30 Otomatik EuroLeague Analizi:\n\n" + s)
        except Exception: pass
        time.sleep(30)

def baslat():
    while True:
        try:
            bot.remove_webhook()
            bot.infinity_polling(timeout=20, long_polling_timeout=10)
        except Exception: time.sleep(3)

threading.Thread(target=baslat, daemon=True).start()
threading.Thread(target=zamanlayici, daemon=True).start()
app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
