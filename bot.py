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
        bot.reply_to(m, "⛔ Özel kullanıma aittir.")
        return False
    return True

def spam(cid, cmd):
    k, now = f"{cid}_{cmd}", time.time()
    if k in son_istek and now - son_istek[k] < 8: return True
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
    ayar = types.GenerateContentConfig(temperature=0.1)
    for m in ["gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]:
        try: return ai_client.models.generate_content(model=m, contents=prompt, config=ayar).text
        except Exception: time.sleep(1)
    raise Exception("AI yoğun, tekrar dene.")

def sakatlik_cek():
    sk = {}
    try:
        dom = "site.api." + "espn.com"
        r = requests.get(f"https://{dom}/apis/site/v2/sports/basketball/nba/injuries", timeout=8)
        if r.status_code == 200:
            for g in r.json().get("injuries", []):
                t_ust = g.get("displayName", "")
                for i in g.get("injuries", []):
                    sp = i.get("athlete", {})
                    ad = sp.get("displayName")
                    tk = sp.get("team", {}).get("displayName") or t_ust
                    st = i.get("status", "")
                    if ad and tk and st in ["Out", "Doubtful", "Questionable"]:
                        sk.setdefault(tk, []).append(f"{ad} ({st})")
    except Exception: pass
    return sk

def havuz_birlestir(bookmakers):
    havuz = {}
    for b in bookmakers:
        for mk in b.get("markets", []):
            m_key = mk.get("key")
            for out in mk.get("outcomes", []):
                if out.get("name") == "Over":
                    oyuncu = out.get("description")
                    barem = out.get("point")
                    oran = out.get("price")
                    if oyuncu and barem is not None:
                        havuz.setdefault(oyuncu, []).append(f"{m_key}:{barem}({oran})")
    return havuz

def veri_cek(spor, saat=36):
    now = time.time()
    if spor in veri_cache and now - veri_cache[spor]["t"] < 10800:
        return veri_cache[spor]["d"]
    res = {"maclar": [], "ana": [], "alt": [], "sakat": {}, "hata": ""}
    if spor == "basketball_nba":
        res["sakat"] = sakatlik_cek()
    dom = "api." + "the-odds-api.com"
    bitis = (datetime.now(timezone.utc) + timedelta(hours=saat)).strftime('%Y-%m-%dT%H:%M:%SZ')
    try:
        r = requests.get(f"https://{dom}/v4/sports/{spor}/odds", params={
            "apiKey": ODDS_API_KEY, "regions": "us,eu", "markets": "totals",
            "oddsFormat": "decimal", "commenceTimeTo": bitis
        }, timeout=12)
        if r.status_code != 200:
            res["hata"] = f"API Kod: {r.status_code}"
            return res
        for m in r.json():
            ad = f"{m.get('home_team')} - {m.get('away_team')}"
            res["maclar"].append(ad)
            pr1 = requests.get(f"https://{dom}/v4/sports/{spor}/events/{m.get('id')}/odds", params={
                "apiKey": ODDS_API_KEY, "regions": "us,eu",
                "markets": "player_points,player_rebounds,player_assists", "oddsFormat": "decimal"
            }, timeout=8)
            if pr1.status_code == 200:
                res["ana"].append({"mac": ad, "havuz": havuz_birlestir(pr1.json().get("bookmakers", []))})
            pr2 = requests.get(f"https://{dom}/v4/sports/{spor}/events/{m.get('id')}/odds", params={
                "apiKey": ODDS_API_KEY, "regions": "us,eu",
                "markets": "player_points_alternate,player_rebounds_alternate,player_assists_alternate", "oddsFormat": "decimal"
            }, timeout=8)
            if pr2.status_code == 200:
                res["alt"].append({"mac": ad, "havuz": havuz_birlestir(pr2.json().get("bookmakers", []))})
        if res["maclar"]: veri_cache[spor] = {"t": now, "d": res}
    except Exception as e: res["hata"] = str(e)
    return res
    def analiz_yap(lig, veri):
    s = len(veri["maclar"])
    p = f"""Sen uzman bir {lig} analistisin. MAÇLAR ({s}): {veri['maclar']} | SAKATLAR: {veri['sakat']} | ANA HAVUZ: {veri['ana']} | ALT HAVUZ: {veri['alt']}
    KESİN KURALLAR:
    1. EN MANTIKLI TERCİH ÖNCELİĞİ (ZORUNLU EŞİT DAĞILIM YOK): Sayı, Ribaund ve Asist marketlerini eşit dağıtmak zorunda değilsin! Takım oyun tarzına (tempo, savunma zaafı), eşleşmelere ve sakatlıklara bakarak o gün gelme ihtimali en yüksek, en mantıklı bahis hangisiyse (ister 3'ü de Sayı, ister Ribaund veya Asist) özgürce onu seç. Hem yıldızlara hem rol oyuncularına değerine göre yer ver.
    2. SADECE OYUNCU BAHİSİ: Asla maç sonucu, handikap veya takım toplam sayı verme! Sadece Oyuncu Sayı, Ribaund ve Asist bahisi ver.
    3. BAREM KİLİDİ: İlk 2 bölümde SADECE `ANA HAVUZ` listesindeki sayıları kullan, asla 1 sayı yukarı yuvarlama (5.5 ise 5.5 Asist Üst / 6+ Asist yaz).
    4. 'EN NET 3 KİLİT TERCİH' mutlaka 3 FARKLI MAÇTAN seçilsin.
    5. MERDİVEN ADAYI: Yukarıda seçtiğin oyunculardan TAMAMEN FARKLI, `ALT HAVUZ` listesinde en az 3 kademesi açık olan ve maç eşleşmesine göre tavan yapmaya en uygun oyuncuyu seç; İddaa formatında (15+ / 18+ / 21+ gibi) yaz.
    6. SIFIR UYDURMA YASAĞI: Sakatlıktan bahsederken SADECE `SAKATLAR` listesinde o takımın karşısında yazan isimleri kullan, listede yoksa sakatlıktan bahsetme. Maddeler arası 1 boş satır bırak, yıldız (*) kullanma.

    ŞABLON:
    🔒 {lig} EN NET 3 KİLİT TERCİH

    1) [1. Farklı Maç]
    🎯 [Oyuncu] — [Ana Barem + Sayı/Ribaund/Asist Üst] ([Tam Sayı+]) (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    2) [2. Farklı Maç]
    🎯 [Oyuncu] — [Ana Barem + Sayı/Ribaund/Asist Üst] ([Tam Sayı+]) (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    3) [3. Farklı Maç]
    🎯 [Oyuncu] — [Ana Barem + Sayı/Ribaund/Asist Üst] ([Tam Sayı+]) (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    ━━━━━━━━━━━━━━━━━━━━

    📋 TÜM {lig} BÜLTENİ ({s} MAÇ)

    1) [Maç]
    🎯 [Oyuncu] — [Ana Barem + Sayı/Ribaund/Asist Üst] ([Tam Sayı+]) (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    (Tüm {s} maçı aralarında 1 boş satırla yaz)

    ━━━━━━━━━━━━━━━━━━━━

    🪜 {lig} MERDİVEN ADAYI

    👤 [Yukarıdakilerden Farklı Oyuncu] ([Maç])
    📈 Basamaklar: [1. Basamak]+ / [2. Basamak]+ / [3. Basamak]+
    📌 Neden: [1-2 kısa cümle]"""
    return ai_sor(p)

@bot.message_handler(commands=['start', 'yardim'])
def cmd_start(m):
    if not yetkili(m): return
    gonder(m.chat.id, "🏀 NBA & EuroLeague Pro Bot Aktif\n\n🇺🇸 NBA: /analiz | /paylas | /kupon | /mac\n🇪🇺 EL: /euroleague | /elpaylas | /elkupon | /elmac\n🔄 /yenile — Hafızayı sıfırlar")

@bot.message_handler(commands=['yenile'])
def cmd_yenile(m):
    if not yetkili(m): return
    veri_cache.clear()
    yanit_cache.clear()
    bot.reply_to(m, "🔄 Hafıza sıfırlandı!")

@bot.message_handler(commands=['analiz', 'euroleague'])
def cmd_tam(m):
    el = m.text.startswith('/euroleague')
    if not yetkili(m) or spam(m.chat.id, "el" if el else "nba"): return
    lig = "EUROLEAGUE" if el else "NBA"
    k = f"{lig}_{(datetime.now(timezone.utc) + timedelta(hours=3)).strftime('%Y-%m-%d')}"
    if k in yanit_cache: return gonder(m.chat.id, yanit_cache[k])
    bot.reply_to(m, f"⏳ {lig} tüm bürolardaki geniş oyuncu havuzu taranıyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 36)
    if not v["maclar"]: return bot.reply_to(m, f"⚠️ Veri alınamadı ({v.get('hata', 'Maç yok')})")
    try:
        res = analiz_yap(lig, v)
        yanit_cache[k] = res
        gonder(m.chat.id, res)
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")
@bot.message_handler(commands=['value', 'elvalue'])
def cmd_value(m):
    el = m.text.startswith('/elvalue')
    if not yetkili(m) or spam(m.chat.id, "val"): return
    lig = "EUROLEAGUE" if el else "NBA"
    spor = "basketball_euroleague" if el else "basketball_nba"
    bot.reply_to(m, f"💎 {lig} takım oyun tarzları ve eksik boşluklarına göre Value bahisler taranıyor...")
    veri_cache.pop(spor, None)
    v = veri_cek(spor, 72 if el else 36)
    if not v["maclar"]: return bot.reply_to(m, f"⚠️ {lig} verisi alınamadı.")
    p = f"""Sen {lig} istatistik, takım temposu ve 'Usage Rate (Top Kullanım Oranı)' uzmanısın.
    MAÇLAR: {v['maclar']}
    GÜNCEL SAKATLIK LİSTESİ: {v['sakat']}
    ANA OYUNCU BAREMLERİ: {v['ana']}

    GÖREV (TAKIM OYUN TARZI + EKSİK BOŞLUĞU VALUE ANALİZİ):
    1. Her maçta iki kriteri birlikte değerlendir:
       a) TAKIM OYUN TARZI: Hızlı tempo oynayan, boyalı alan savunması yumuşak olan, dış şutörlere veya asistlere ligde en çok izin veren takımların yarattığı eşleşme avantajları.
       b) EKSİK BOŞLUĞU: `GÜNCEL SAKATLIK LİSTESİ` içinde o gün oynayacak takımlarda 'Out' veya 'Doubtful' olan oyuncuların bıraktığı Sayı, Ribaund veya Asist yükünü devralacak takım arkadaşları.
    2. Bahis bürosunun baremi henüz düşük bıraktığı en değerli (VALUE) 3 farklı maçtan 3 oyuncu tercihini seç.
    3. KESİN KURAL: Sakatlık listesinde adı olmayan hiçbir oyuncuya sakat deme! Baremi asla yuvarlama (5.5 ise '5.5 Ribaund Üst / 6+ Ribaund' yaz). Yıldız (*) kullanma, maddeler arası 1 boş satır bırak.

    ŞABLON:
    💎 {lig} GECENİN VALUE (OYUN TARZI & EKSİK) TERCİHLERİ

    1) [1. Farklı Maç]
    🔍 Etken: [Takım Oyun Tarzı ve/veya Gerçek Eksik Oyuncu]
    🎯 Value Tercih: [Oyuncu Adı] — [Ana Barem Üst] ([Tam Sayı+]) (Oran: [Oran])
    📌 Analiz: [Oyun tarzı ve eksik boşluğunun bu oyuncunun sayı/ribaund/asistini nasıl yukarı çekeceğini 2 kısa cümleyle yaz.]

    2) [2. Farklı Maç]
    🔍 Etken: [Takım Oyun Tarzı ve/veya Gerçek Eksik Oyuncu]
    🎯 Value Tercih: [Oyuncu Adı] — [Ana Barem Üst] ([Tam Sayı+]) (Oran: [Oran])
    📌 Analiz: [2 kısa cümle]

    3) [3. Farklı Maç]
    🔍 Etken: [Takım Oyun Tarzı ve/veya Gerçek Eksik Oyuncu]
    🎯 Value Tercih: [Oyuncu Adı] — [Ana Barem Üst] ([Tam Sayı+]) (Oran: [Oran])
    📌 Analiz: [2 kısa cümle]"""
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")


@bot.message_handler(commands=['paylas', 'elpaylas'])
def cmd_paylas(m):
    el = m.text.startswith('/elpaylas')
    if not yetkili(m) or spam(m.chat.id, "p"): return
    lig = "EuroLeague" if el else "NBA"
    bot.reply_to(m, f"✍️ {lig} kanal metni hazırlanıyor...")
    v = veri_cek("basketball_euroleague" if el else "basketball_nba", 72 if el else 36)
    if not v["maclar"]: return bot.reply_to(m, f"⚠️ Veri yok ({v.get('hata', '')})")
    p = f"SAKATLAR: {v['sakat']} | ANA HAVUZ ({lig}): {v['ana']}\nKESİN KURAL: Sadece OYUNCU bahisi (Sayı, Ribaund veya Asist arasından en mantıklı 3 tanesini) seç! Eşit dağıtmak zorunda değilsin, hangisi en bankoysa onu al. 3 FARKLI MAÇTAN seç, baremi yuvarlama (5.5 ise 5.5 Üst / 6+ yaz). Sakatlık uydurma. Telegram kanalında doğrudan paylaşılacak akıcı, samimi 'ben' diliyle gönderi hazırla. Yıldız (*) kullanma, maddeler arası 1 boş satır bırak, en alta beğeni isteyen kapanış ekle."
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
    p = f"""SAKATLAR: {v['sakat']} | ANA HAVUZ ({lig}): {v['ana']}
    KESİN KURALLAR:
    1. SADECE standart ana oyuncu baremlerinden 2 FARKLI MAÇTAN en sağlam 2 oyuncu tercihini seç.
    2. HİÇBİR YERDE yıldız (*) işareti veya İngilizce terim (Player Points, Over vb.) kullanma! Tamamen Türkçe yaz.
    3. Baremi asla yuvarlama (5.5 ise '5.5 Asist Üst / 6+ Asist' yaz).
    4. Yurt dışı oranını API'den al, İddaa tahmini oranını ise yurt dışı oranının yaklaşık %12-15 altı olarak hesapla ve çarpımlarını en alta yaz.

    ŞABLON:
    🎟️ {lig} GECENİN KASA KATLAMA KOMBİNESİ

    1) [1. Maç]
    🎯 [Oyuncu Adı] — [Barem Üst] / [Tam Sayı+]
    📊 Yurt Dışı: [YD Oran] | İddaa Tahmini: [İddaa Oran]
    📌 Neden: [1 kısa cümle]

    2) [2. Maç]
    🎯 [Oyuncu Adı] — [Barem Üst] / [Tam Sayı+]
    📊 Yurt Dışı: [YD Oran] | İddaa Tahmini: [İddaa Oran]
    📌 Neden: [1 kısa cümle]

    ━━━━━━━━━━━━━━━━━━━━
    💰 Toplam Oran: Yurt Dışı [YD Toplam] | İddaa ~[İddaa Toplam]"""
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
    p = f"SAKATLAR: {v['sakat']} | ANA: {v['ana']} | ALT: {v['alt']}\n'{ad}' maçı için standart ana baremlerden En Net Sayı, En Net Ribaund, En Net Asist tercihini ve alternatif baremi açık farklı bir oyuncudan 3 basamaklı Merdiven Adayını yaz. Sakatlık uydurma, yıldız (*) kullanma, maddeler arası 1 boş satır bırak."
    try: gonder(m.chat.id, ai_sor(p))
    except Exception as e: bot.reply_to(m, f"⚠️ Hata: {e}")

def zamanlayici():
    ng, eg = None, None
    while True:
        try:
            tr = datetime.now(timezone.utc) + timedelta(hours=3)
            g = tr.strftime("%Y-%m-%d")
            if YETKILI_ID != 0 and tr.hour == 23 and tr.minute == 0 and ng != g:
                ng = g
                veri_cache.clear()
                v = veri_cek("basketball_nba", 36)
                if v["maclar"]:
                    s = analiz_yap("NBA", v)
                    yanit_cache[f"NBA_{g}"] = s
                    gonder(YETKILI_ID, "🌙 Saat 00:30 Otomatik NBA Analizi:\n\n" + s)
            if YETKILI_ID != 0 and tr.hour == 18 and tr.minute == 30 and eg != g:
                eg = g
                veri_cache.clear()
                v = veri_cek("basketball_euroleague", 12)
                if v["maclar"]:
                    s = analiz_yap("EUROLEAGUE", v)
                    yanit_cache[f"EUROLEAGUE_{g}"] = s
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
