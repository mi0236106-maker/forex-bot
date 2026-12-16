import os, time, threading, io
import yfinance as yf
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, BotCommand
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Live"

alarm_on = True

def get_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True, is_persistent=True)
    # SAME AS BEFORE - NOT CHANGED
    kb.row(KeyboardButton("🔔 ALARM ON"), KeyboardButton("🔕 ALARM OFF"))
    return kb

PAIRS = ["EUR/USD", "GBP/JPY", "EUR/JPY", "CAD/JPY", "AUD/JPY", "USD/JPY", "CHF/JPY"]
YF_MAP = {"EUR/USD":"EURUSD=X","GBP/JPY":"GBPJPY=X","EUR/JPY":"EURJPY=X","CAD/JPY":"CADJPY=X","AUD/JPY":"AUDJPY=X","USD/JPY":"USDJPY=X","CHF/JPY":"CHFJPY=X"}

def get_analysis(pair):
    try:
        df = yf.download(YF_MAP[pair], period="1d", interval="1m", progress=False)
        if df is None or len(df) < 60:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        close = df['Close']
        delta = close.diff()
        gain = delta.where(delta>0,0).rolling(14).mean()
        loss = -delta.where(delta<0,0).rolling(14).mean()
        rsi = 100 - (100/(1+(gain/loss)))
        rsi_val = float(rsi.iloc[-1])
        ema9 = float(close.ewm(span=9).mean().iloc[-1])
        ema21 = float(close.ewm(span=21).mean().iloc[-1])
        ema_txt = "Uptrend -> BUY" if ema9 > ema21 else "Downtrend -> SELL"
        low14 = float(df['Low'].rolling(14).min().iloc[-1])
        high14 = float(df['High'].rolling(14).max().iloc[-1])
        price = float(close.iloc[-1])
        stoch_val = (price - low14)/(high14 - low14)*100 if high14!=low14 else 50
        if stoch_val > 80: stoch_txt = f"Overbought -> SELL ({stoch_val:.0f})"
        elif stoch_val < 20: stoch_txt = f"Oversold -> BUY ({stoch_val:.0f})"
        else: stoch_txt = f"Neutral ({stoch_val:.0f})"
        if rsi_val > 70: rsi_txt = f"Overbought -> SELL ({rsi_val:.0f})"
        elif rsi_val < 30: rsi_txt = f"Oversold -> BUY ({rsi_val:.0f})"
        elif rsi_val > 50: rsi_txt = f"Bearish ({rsi_val:.0f})"
        else: rsi_txt = f"Bullish ({rsi_val:.0f})"
        if pd.isna(rsi_val):
            rsi_txt = f"Neutral (nan)"
        if pd.isna(stoch_val):
            stoch_txt = f"Neutral (nan)"
        votes_buy = 0; votes_sell = 0
        if ema9 > ema21: votes_buy+=1
        else: votes_sell+=1
        if rsi_val < 30: votes_buy+=1
        elif rsi_val > 70: votes_sell+=1
        if stoch_val < 20: votes_buy+=1
        elif stoch_val > 80: votes_sell+=1
        if votes_buy == votes_sell: return None
        direction = "UP" if votes_buy > votes_sell else "DOWN"
        if max(votes_buy, votes_sell) < 3: return None
        analysis = f"📊 Analysis:\n• RSI: {rsi_txt}\n• EMA: {ema_txt}\n• Stoch: {stoch_txt}"
        return direction, analysis, df, price
    except Exception as e:
        print(f"Error {pair}: {e}")
        return None

def make_chart(df, pair):
    plt.figure(figsize=(8,4))
    plt.plot(df['Close'].tail(60), linewidth=2, color='blue')
    plt.title(f"{pair} - 1 MIN")
    plt.grid(True, alpha=0.3)
    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    plt.close()
    buf.seek(0)
    return buf

@bot.message_handler(func=lambda m: m.text == "🔔 ALARM ON")
def alarm_on_func(m):
    global alarm_on
    alarm_on = True
    bot.send_message(m.chat.id, "🔔 Alarm ON ✅\nAlarm 60 sec analyzing before every trade.\nTrade 1 MIN | Analyzing 3 Min | Total 5 MIN", reply_markup=get_keyboard())

@bot.message_handler(func=lambda m: m.text == "🔕 ALARM OFF")
def alarm_off_func(m):
    global alarm_on
    alarm_on = False
    bot.send_message(m.chat.id, "🔕 Alarm OFF ❌\nNo more alarm. Signals paused.\nPress 🔔 ALARM ON to start again.", reply_markup=get_keyboard())

# --- ADDED ONLY - ALARM BOTTOM UNDER THE BOT - NOTHING ELSE CHANGED ---
@bot.message_handler(commands=['alarm'])
def alarm_cmd(m):
    global alarm_on
    alarm_on = True
    bot.send_message(m.chat.id, "🔔 Alarm ON ✅ via Bottom Menu\nAlarm 60 sec analyzing before every trade.\nTrade 1 MIN | analyzing 3 min | Total 5 MIN", reply_markup=get_keyboard())

@bot.message_handler(commands=['start'])
def start(m):
    global alarm_on
    if len(m.text.split()) > 1 and m.text.split()[1] == "alarm":
        alarm_on = True
        bot.send_message(m.chat.id, "🔔 Alarm ON ✅ via Menu Button", reply_markup=get_keyboard())
    else:
        bot.send_message(m.chat.id, "Ism154 Bot ON ✅\n5 Indicators - Kabir Style - 5 Min\n60 sec analyzing + 60 Sec Trade + 3 Min analyzing", reply_markup=get_keyboard())
        
def run_bot():
    chat_id_str = os.environ.get("CHAT_ID")
    if not chat_id_str:
        print("CHAT_ID missing")
        return
    chat_id = int(chat_id_str)
    idx = 0
    while True:
        if not alarm_on:
            time.sleep(10)
            continue
        pair = PAIRS[idx % len(PAIRS)]
        idx += 1
        try:
            result = get_analysis(pair)
            if not result:
                print(f"No signal for {pair}")
                time.sleep(5)
                continue
            direction, analysis, df, price = result
            bot.send_message(chat_id, analysis, reply_markup=get_keyboard())
            chart = make_chart(df, pair)
            bot.send_photo(chat_id, chart, caption=f"✔️ {pair}\n\n⏰ TIME : 1 MIN\n\n⏳ 60 SECONDS LEFT - GET READY!", reply_markup=get_keyboard())
            for _ in range(6):
                new_result = get_analysis(pair)
                if new_result:
                    direction, analysis, df, price = new_result
                time.sleep(10)
            if not alarm_on:
                bot.send_message(chat_id, "🔕 Alarm turned OFF - Trade skipped", reply_markup=get_keyboard())
                continue
            emoji = "⬆️ UP" if direction == "UP" else "⬇️ DOWN"
            bot.send_message(chat_id, f"✔️ {pair}\n\n{emoji}\n\n⏰ TIME : 1 MIN\n\n🟢 TRADE NOW! - 60 SEC CANDLE STARTED\n\n{analysis}", reply_markup=get_keyboard())
            time.sleep(60)
            bot.send_message(chat_id, f"🔍 {pair} Trade Finished. Analyzing ALL pairs for 3 Min to find BEST signal...")
            best_signal = None
            start = time.time()
            while time.time() - start < 180:
                if not alarm_on:
                    break
                for p in PAIRS:
                    result = get_analysis(p)
                    if result:
                        best_signal = result
                        break
                if best_signal:
                    break
                    time.sleep(10)
                time.sleep(60)
                if best_signal:
                    bot.send_message(chat_id, best_signal[1])
        except Exception as e:
            print(f"Loop error: {e}")
            time.sleep(10)

# --- ADDED ONLY - SET BOTTOM MENU UNDER THE BOT - NOTHING ELSE CHANGED ---
try:
    bot.set_my_commands([
        BotCommand("start", "Start Bot"),
        BotCommand("alarm", "🔔 Alarm ON - Bottom Under Bot")
    ])
except:
    pass

threading.Thread(target=run_bot, daemon=True).start()
threading.Thread(target=lambda: bot.infinity_polling(skip_pending=True), daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
