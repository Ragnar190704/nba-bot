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
son_istek, veri_cache, yanit_cache = {}, {}, {}

@app.route('/')
def home(): return "Aktif"

def yetkili(m):
    if YETKILI_ID != 0 and m.from_user.id != YETKILI_ID:
        bot.reply_to(m, "⛔ Özel kullanıma aittir."); return False
    return True

def spam(cid, cmd):
    k, now = f"{cid}_{cmd}", time.time()
    if k in son_istek and now - son_istek[k] < 8: return True
    son_istek[k] = now; return False

def gonder(cid, metin):
    while len(metin) > 3800:
        i = metin.rfind('\n\n', 0, 3800)
        if i == -1: i = 3800
        bot.send_message(cid, metin[:i]); metin = metin[i:].strip(); time.sleep(0.5)
    if metin: bot.send_message(cid, metin)

def ai_sor(prompt):
    ayar = types.GenerateContentConfig(temperature=0.1)
    for m in ["gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]:
        try: return ai_client.models.generate_content(model=m, contents=prompt, config=ayar).text
        except Exception: time.sleep(1)
    raise Exception("AI yoğun, tekrar dene.")

def sakatlik_cek():
    try:
        u = "https://" + "site.api." + "espn" + ".com/apis/site/v2/sports/basketball/nba/injuries"
        r = requests.get(u, timeout=8).json()
        return {t.get("team", {}).get("displayName", ""): [f"{i.get('athlete',{}).get('displayName','')} ({i.get('status','')})" for i in t.get("injuries", [])] for t in r.get("injuries", [])}
    except Exception: return {}
        
        
    

def havuz(bms):
    hv = {}
    for b in bms:
        for mk in b.get("markets", []):
            for o in mk.get("outcomes", []):
                if o.get("name") == "Over" and o.get("description") and o.get("point") is not None:
                    hv.setdefault(o["description"], []).append(f"{mk['key']}:{o['point']}({o['price']})")
    return hv
def veri_cek(spor, saat=36):
    now = time.time()
    if spor in veri_cache and now - veri_cache[spor]["t"] < 10800: return veri_cache[spor]["d"]
    res = {"maclar": [], "ana": [], "alt": [], "sakat": {}, "hata": ""}
    if spor == "basketball_nba": res["sakat"] = sakatlik_cek()
    dom = "api." + "the-odds-api.com"
    bitis = (datetime.now(timezone.utc) + timedelta(hours=saat)).strftime('%Y-%m-%dT%H:%M:%SZ')
    try:
        r = requests.get(f"https://{dom}/v4/sports/{spor}/odds", params={"apiKey": ODDS_API_KEY, "regions": "us,eu", "markets": "totals", "oddsFormat": "decimal", "commenceTimeTo": bitis}, timeout=12)
        if r.status_code != 200: res["hata"] = f"Kod:{r.status_code}"; return res
        for m in r.json():
            ad = f"{m.get('home_team')} - {m.get('away_team')}"; res["maclar"].append(ad)
            p1 = requests.get(f"https://{dom}/v4/sports/{spor}/events/{m.get('id')}/odds", params={"apiKey": ODDS_API_KEY, "regions": "us,eu", "markets": "player_points,player_rebounds,player_assists", "oddsFormat": "decimal"}, timeout=8)
            if p1.status_code == 200: res["ana"].append({"mac": ad, "h": havuz(p1.json().get("bookmakers", []))})
            p2 = requests.get(f"https://{dom}/v4/sports/{spor}/events/{m.get('id')}/odds", params={"apiKey": ODDS_API_KEY, "regions": "us,eu", "markets": "player_points_alternate,player_rebounds_alternate,player_assists_alternate", "oddsFormat": "decimal"}, timeout=8)
            if p2.status_code == 200: res["alt"].append({"mac": ad, "h": havuz(p2.json().get("bookmakers", []))})
        if res["maclar"]: veri_cache[spor] = {"t": now, "d": res}
    except Exception as e: res["hata"] = str(e)
    return res

def analiz_yap(lig, v):
    s = len(v["maclar"])
    p = f"Uzman {lig} analistisin. MAÇLAR: {v['maclar']} | SAKATLAR/EKSİKLER: {v['sakat']} | GÜNCEL OYUNCU HAVUZU: {v['ana']} | ALTERNATİF: {v['alt']}. KURALLAR: 1) API'den gelen 'player_points', 'player_rebounds', 'player_assists' gibi İngilizce ham etiketleri ASLA yazma! Bunları Türkçeye çevir ve tek sefer oran yaz (Örn: 'player_assists:8.5(2.08)' yerine SADECE '8.5 Asist Üst (9+) (Oran: 2.08)' yaz). 2) Yıldız oyuncu seçme zorunluluğun KESİNLİKLE yok; eksikler yüzünden süresi/rolü artan yan parçaları veya eşleşmeden en çok faydalanan tercihi seç. 3) Sakat veya Out durumundaki oyuncuları asla yazma; sadece 2026-2027 güncel kadrolarındaki sağlıklı oyuncuları yaz. 4) Parantez içindeki tam sayı baremin sadece 0.5 fazlası olsun (Örn: 7.5 Ribaund Üst -> (8+), 15.5 Sayı Üst -> (16+)). 5) Sayı, Ribaund ve Asist seçeneklerini dengeli dağıt. 6) 'Neden' kısmında varsa SAKATLAR listesindeki somut eksik isimlerini mutlaka geçirerek rakip oyun tarzını ve rol değişimini 2 net cümleyle açıkla. 7) Bülten {s} maç ise {s} maçın TAMAMINI eksiksiz yaz. ŞABLON:\n🔒 {lig} EN NET 3 KİLİT TERCİH\n\n1) [Maç]\n🎯 [Oyuncu] — [Barem + Sayı/Ribaund/Asist Üst] ([Tam Sayı+]) (Oran: [Oran])\n📌 Neden: [Varsa somut sakat isimleri + rakip oyun tarzı + rol etkisi]\n\n(İlk 3 maçı bu şablonla yaz)\n\n━━━━━━━━━━━━━━━━━━━━\n\n📋 TÜM {lig} BÜLTENİ ({s} MAÇ)\n\n1) [Maç]\n🎯 [Oyuncu] — [Barem + Sayı/Ribaund/Asist Üst] ([Tam Sayı+]) (Oran: [Oran])\n📌 Neden: [Varsa somut sakat isimleri + rakip oyun tarzı + rol etkisi]\n\n({s} maçın tamamını bu şablonla yaz)\n\n━━━━━━━━━━━━━━━━━━━━\n\n🪜 {lig} MERDİVEN ADAYI\n\n👤 [Oyuncu] ([Maç])\n📈 Basamaklar: [Tam sayı basamaklar, Örn: 15+ / 18+ / 21+ Sayı]\n📌 Neden: [Somut oyun tarzı ve eşleşme avantajı]"
   

    return ai_sor(p)



@bot.message_handler(commands=['start', 'yardim'])
def cmd_start(m):
    if yetkili(m): gonder(m.chat.id, "🏀 NBA & EuroLeague Pro Bot Aktif\n\n🇺🇸 NBA: /analiz | /value | /paylas | /kupon | /mac\n🇪🇺 EL: /euroleague | /elvalue | /elpaylas | /elkupon | /elmac\n🔄 /yenile — Hafızayı sıfırlar")

@bot.message_handler(commands=['yenile'])
def cmd_yenile(m):
    if yetkili(m): veri_cache.clear(); yanit_cache.clear(); bot.reply_to(m, "🔄 Hafıza sıfırlandı!")

@bot.message_handler(commands=['analiz', 'euroleague'])
def cmd_tam(m):
    el = m.text.startswith('/euroleague')
    if not yetkili(m) or spam(m.chat.id, "el" if el else "nba"): return
    lig = "EUROLEAGUE" if el else "NBA"
    k = f"{lig}_{(datetime.now(timezone.utc) + timedelta(hours=3)).strftime('%Y-%m-%d')}"
    if k in yanit_cache: return gonder(m.chat.id, yanit_cache[k])
    bot.reply_to(m, f"⏳ {lig} geniş kadro havuzu analiz ediliyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 36)
    if not v["maclar"]: return bot.reply_to(m, f"⚠️ Veri alınamadı ({v.get('hata', 'Maç yok')})")
    try: res = analiz_yap(lig, v); yanit_cache[k] = res; gonder(m.chat.id, res)
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['value', 'elvalue'])
def cmd_value(m):
    el = m.text.startswith('/elvalue')
    if not yetkili(m) or spam(m.chat.id, "val"): return
    lig, spor = ("EUROLEAGUE", "basketball_euroleague") if el else ("NBA", "basketball_nba")
    k = f"VAL_{lig}_{(datetime.now(timezone.utc) + timedelta(hours=3)).strftime('%Y-%m-%d')}"
    if k in yanit_cache: return gonder(m.chat.id, yanit_cache[k])
    bot.reply_to(m, f"💎 {lig} oyun tarzları ve eşleşmelere göre en değerli Value bahisler taranıyor...")
    v = veri_cek(spor, 72 if el else 36)
    if not v["maclar"]: return bot.reply_to(m, f"⚠️ {lig} verisi alınamadı.")
    p = f"{lig} istatistik ve takım temposu uzmanısın. MAÇLAR: {v['maclar']} | ANA: {v['ana']}. Takım oyun tarzlarına (tempo, boyalı alan savunması, asist izni, ribaund zaafı) ve rotasyon rollerine göre 3 FARKLI MAÇTAN en değerli (VALUE) 3 oyuncu tercihini seç. KESİN KURAL: Sayı, Ribaund, Asist çeşitliliği yapmak ZORUNDA DEĞİLSİN; o gün en değerli 3 fırsatın 3'ü de Ribaund veya 3'ü de Sayı ise hepsini aynı marketten ver! Asla 'player_points' gibi İngilizce etiket yazma, doğrudan '20.5 Sayı Üst (21+)' şeklinde Türkçe yaz. Barem tam sayı karşılığını 0.5 ekleyerek hesapla, yıldız (*) kullanma, maddeler arası 1 boş satır bırak.\n\nŞABLON:\n💎 {lig} VALUE (OYUN TARZI & EŞLEŞME) TERCİHLERİ\n\n1) [Maç]\n🔍 Etken: [Takım Oyun Tarzı / Eşleşme Avantajı]\n🎯 Value: [Oyuncu] — [Barem + Sayı/Ribaund/Asist Üst] ([Tam Sayı+]) (Oran: [Oran])\n📌 Analiz: [2 kısa cümle]\n\n(3 farklı maçı bu şablonla yaz)"

    try: res = ai_sor(p); yanit_cache[k] = res; gonder(m.chat.id, res)
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")


@bot.message_handler(commands=['paylas', 'elpaylas'])
def cmd_paylas(m):
    el = m.text.startswith('/elpaylas')
    if not yetkili(m) or spam(m.chat.id, "p"): return
    lig = "EuroLeague" if el else "NBA"
    bot.reply_to(m, f"✍️ {lig} kanal metni hazırlanıyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 36)
    if not v["maclar"]: return bot.reply_to(m, f"⚠️ Veri yok ({v.get('hata', '')})")
    p = f"SAKATLAR: {v['sakat']} | ANA ({lig}): {v['ana']}. Sadece OYUNCU bahisi (en mantıklı 3 tanesini, yıldız veya rol oyuncusu fark etmeksizin) 3 FARKLI MAÇTAN seç, yuvarlama (5.5 ise 5.5 Üst / 6+ yaz). Sakat uydurma. Telegram kanalında doğrudan paylaşılacak akıcı, samimi 'ben' diliyle gönderi hazırla. Yıldız (*) kullanma, maddeler arası 1 boş satır bırak, en alta beğeni isteyen kapanış ekle."
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['kupon', 'elkupon'])
def cmd_kupon(m):
    el = m.text.startswith('/elkupon')
    if not yetkili(m) or spam(m.chat.id, "k"): return
    lig = "EUROLEAGUE" if el else "NBA"
    bot.reply_to(m, f"🎟️ {lig} Kasa Katlama kombinesi hazırlanıyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 36)
    if not v["maclar"]: return bot.reply_to(m, f"⚠️ Veri yok ({v.get('hata', '')})")
    p = f"SAKATLAR: {v['sakat']} | ANA ({lig}): {v['ana']}. SADECE standart ana oyuncu baremlerinden 2 FARKLI MAÇTAN en sağlam 2 oyuncu tercihini (eksiklerden faydalanan rol oyuncuları dahil) seç. Yıldız (*) veya İngilizce terim kullanma! Yuvarlama (5.5 ise 5.5 Üst / 6+ yaz). Yurt dışı oranını API'den al, İddaa tahmini oranını %12-15 altı hesapla ve çarpımlarını yaz.\n\nŞABLON:\n🎟️ {lig} KASA KATLAMA KOMBİNESİ\n\n1) [1. Maç]\n🎯 [Oyuncu Adı] — [Barem Üst] / [Tam Sayı+]\n📊 Yurt Dışı: [YD Oran] | İddaa Tahmini: [İddaa Oran]\n📌 Neden: [1 kısa cümle]\n\n2) [2. Maç]\n🎯 [Oyuncu Adı] — [Barem Üst] / [Tam Sayı+]\n📊 Yurt Dışı: [YD Oran] | İddaa Tahmini: [İddaa Oran]\n📌 Neden: [1 kısa cümle]\n\n━━━━━━━━━━━━━━━━━━━━\n💰 Toplam Oran: Yurt Dışı [YD Toplam] | İddaa ~[İddaa Toplam]"
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

@bot.message_handler(commands=['mac', 'elmac'])
def cmd_tek(m):
    if not yetkili(m): return
    el = m.text.startswith('/elmac')
    ad = m.text.replace('/elmac', '').replace('/mac', '').strip()
    if not ad: return bot.reply_to(m, "Örnek: /mac Boston - Cleveland")
    bot.reply_to(m, f"🔍 {ad} analiz ediliyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 96 if el else 36)
    p = f"SAKATLAR: {v['sakat']} | ANA: {v['ana']} | ALT: {v['alt']}. '{ad}' maçı için geniş havuzdan (rol oyuncuları dahil) standart ana baremlerle En Net Sayı, En Net Ribaund, En Net Asist tercihini ve alternatif baremi açık farklı bir oyuncudan 3 basamaklı Merdiven Adayını yaz. Sakat uydurma, yıldız (*) kullanma, maddeler arası 1 boş satır bırak."
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

def zamanlayici():
    ng, eg = None, None
    while True:
        try:
            tr = datetime.now(timezone.utc) + timedelta(hours=3); g = tr.strftime("%Y-%m-%d")
            if YETKILI_ID != 0 and tr.hour == 23 and tr.minute == 0 and ng != g:
                ng = g; veri_cache.clear(); v = veri_cek("basketball_nba", 36)
                if v["maclar"]: s = analiz_yap("NBA", v); yanit_cache[f"NBA_{g}"] = s; gonder(YETKILI_ID, "🌙 Saat 23:00 Otomatik NBA Analizi:\n\n" + s)
            if YETKILI_ID != 0 and tr.hour == 18 and tr.minute == 30 and eg != g:
                eg = g; veri_cache.clear(); v = veri_cek("basketball_euroleague", 12)
                if v["maclar"]: s = analiz_yap("EUROLEAGUE", v); yanit_cache[f"EUROLEAGUE_{g}"] = s; gonder(YETKILI_ID, "🇪🇺 Saat 18:30 Otomatik EuroLeague Analizi:\n\n" + s)
        except Exception: pass
        time.sleep(30)

def baslat():
    while True:
        try: bot.remove_webhook(); bot.infinity_polling(timeout=20, long_polling_timeout=10)
        except Exception: time.sleep(3)

threading.Thread(target=baslat, daemon=True).start()
threading.Thread(target=zamanlayici, daemon=True).start()
app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

