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

son_istek_zamani = {}

@app.route('/')
def ana_sayfa():
    return "NBA & EuroLeague Pro Analiz Botu Aktif!"

def yetki_kontrol(message):
    if YETKILI_KULLANICI_ID == 0:
        return True
    if message.from_user.id != YETKILI_KULLANICI_ID:
        bot.reply_to(message, "⛔ Bu bot özel kullanıma aittir.")
        return False
    return True

def spam_kilidi(chat_id, komut):
    anahtar = f"{chat_id}_{komut}"
    simdi = time.time()
    if anahtar in son_istek_zamani and simdi - son_istek_zamani[anahtar] < 15:
        return True
    son_istek_zamani[anahtar] = simdi
    return False

def uzun_mesaj_gonder(chat_id, metin):
    if len(metin) <= 3800:
        bot.send_message(chat_id, metin)
        return
    parcalar = []
    while len(metin) > 3800:
        bolme_noktasi = metin.rfind('\n\n', 0, 3800)
        if bolme_noktasi == -1:
            bolme_noktasi = 3800
        parcalar.append(metin[:bolme_noktasi])
        metin = metin[bolme_noktasi:].strip()
    if metin:
        parcalar.append(metin)
    for parca in parcalar:
        bot.send_message(chat_id, parca)
        time.sleep(0.6)

def yapay_zekaya_sor(istek_metni):
    modeller = ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
    son_hata = ""
    for m in modeller:
        try:
            cevap = ai_client.models.generate_content(
                model=m,
                contents=istek_metni,
            )
            return cevap.text
        except Exception as e:
            son_hata = str(e)
            time.sleep(1)
    raise Exception(son_hata)

def gercek_nba_verilerini_cek():
    sonuc = {
        "mac_listesi": [],
        "oyuncu_baremleri": [],
        "sakatliklar": {},
        "takim_formlari": {}
    }
    odds_domain = "api." + "the-odds-api.com"
    odds_url = f"https://{odds_domain}/v4/sports/basketball_nba/odds"
    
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

def gercek_euroleague_verilerini_cek(saat_araligi=48):
    sonuc = {"mac_listesi": [], "mac_oranlari": [], "oyuncu_baremleri": []}
    odds_domain = "api." + "the-odds-api.com"
    odds_url = f"https://{odds_domain}/v4/sports/basketball_euroleague/odds"
    
    su_an = datetime.now(timezone.utc)
    bitis = su_an + timedelta(hours=saat_araligi)
    
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "eu",
        "markets": "h2h,spreads,totals",
        "oddsFormat": "decimal",
        "commenceTimeTo": bitis.strftime('%Y-%m-%dT%H:%M:%SZ')
    }
    try:
        r = requests.get(odds_url, params=params, timeout=12)
        if r.status_code == 200:
            maclar = r.json()
            for m in maclar:
                ev = m.get("home_team")
                dep = m.get("away_team")
                m_id = m.get("id")
                sonuc["mac_listesi"].append(f"{ev} - {dep}")
                
                if m.get("bookmakers"):
                    sonuc["mac_oranlari"].append({
                        "mac": f"{ev} - {dep}",
                        "oranlar": m["bookmakers"][:1]
                    })
                
                p_url = f"https://{odds_domain}/v4/sports/basketball_euroleague/events/{m_id}/odds"
                p_params = {
                    "apiKey": ODDS_API_KEY,
                    "regions": "eu,us",
                    "markets": "player_points,player_rebounds,player_assists,player_points_alternate,player_rebounds_alternate,player_assists_alternate",
                    "oddsFormat": "decimal"
                }
                pr = requests.get(p_url, params=p_params, timeout=8)
                if pr.status_code == 200:
                    p_veri = pr.json()
                    if p_veri.get("bookmakers"):
                        sonuc["oyuncu_baremleri"].append({
                            "mac": f"{ev} - {dep}",
                            "oyuncular": p_veri["bookmakers"][:1]
                        })
        else:
            sonuc["hata"] = f"API Kod: {r.status_code}"
    except Exception as e:
        sonuc["hata"] = str(e)
    return sonuc

def nba_tam_analiz_metni(canli_veri):
    mac_sayisi = len(canli_veri["mac_listesi"])
    istek = f"""
    Sen profesyonel bir NBA bahis analistisin. 
    BÜLTEN MAÇLARI ({mac_sayisi} MAÇ): {canli_veri['mac_listesi']}
    GÜNCEL SAKATLIK LİSTESİ: {canli_veri['sakatliklar']}
    OYUNCU BAREMLERİ VE ORANLAR: {canli_veri['oyuncu_baremleri']}

    KESİN KURALLAR:
    1. FERAH DÜZEN: Yazılar kesinlikle birbirine yapışık olmasın. Her madde arasında mutlaka 1 boş satır bırak, bölümler arasına çizgi koy. Yıldız (*) işareti kullanma.
    2. İKİ BÖLÜMLÜ YAPI:
       - İlk bölümde, tüm bülten içinden gelme ihtimali en yüksek, en banko EN NET 3 TERCİHİ (1.65 - 1.95 oran aralığı öncelikli) seç.
       - İkinci bölümde, bültende yer alan {mac_sayisi} maçın TAMAMINI sırayla yaz ve her maç için takım oyun tarzları ile sakatlıklara bakarak en mantıklı Sayı, Ribaund veya Asist tercihini sun.
    3. SIFIR SAKATLIK UYDURMA YASAĞI: Sakatlıklardan bahsederken SADECE yukarıdaki `GÜNCEL SAKATLIK LİSTESİ` içinde yazan isimleri ve o ismin karşısındaki takımı kullan.
    4. SAYI, RİBAUND VE ASİST DENGESİ: Takımların temposuna, boyalı alan savunmasına ve asist izin oranlarına göre SAYI, RİBAUND ve ASİST tercihlerini dengeli dağıt.
    5. Merdiven adayı için yukarıdaki listede seçtiğin oyunculardan FARKLI, tavan yapmaya en uygun tek bir oyuncu seç.

    ŞABLON:

    🔒 NBA GECENİN EN NET 3 KİLİT TERCİHİ

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    2) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    3) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    ━━━━━━━━━━━━━━━━━━━━

    📋 TÜM NBA BÜLTENİ ANALİZİ ({mac_sayisi} MAÇ)

    1) [Ev Sahibi - Deplasman]
    🎯 [Oyuncu Adı] — [Barem + Sayı / Ribaund / Asist] (Oran: [Oran])
    📌 Neden: [1-2 kısa cümle]

    (Tüm maçları aralarında 1 boş satır bırakarak sırayla yaz)

    ━━━━━━━━━━━━━━━━━━━━

    🪜 NBA GECENİN MERDİVEN ADAYI

    👤 [Farklı Bir Oyuncu Adı] ([Maç])
    📈 Basamaklar: [1. Barem] / [2. Barem] / [3. Barem]
    📌 Neden: [1-2 kısa cümle]
    """
    return yapay_zekaya_sor(istek)

def el_tam_analiz_metni(el_veri):
    mac_sayisi = len(el_veri["mac_listesi"])
    istek = f"""
    Sen Avrupa basketbolu ve EuroLeague konusunda uzman bir bahis analistisin. 
    EUROLEAGUE MAÇLARI ({mac_sayisi} MAÇ): {el_veri['mac_listesi']}
    MAÇ ORANLARI VE BAREMLERİ: {el_veri['mac_oranlari']}
    OYUNCU BAREMLERİ (VARSA): {el_veri['oyuncu_baremleri']}

    KESİN KURALLAR:
    1. FERAH DÜZEN: Maddeler arasında mutlaka 1 boş satır bırak, yıldız (*) kullanma.
    2. İKİ BÖLÜMLÜ YAPI:
       - İlk bölümde EuroLeague bültenindeki en sağlam EN NET 3 TERCİHİ seç.
       
