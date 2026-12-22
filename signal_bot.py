import os
import json
import ccxt
import pandas as pd
import requests

# Telegram sozlamalari
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

# Demo kuzatuv sozlamalari
SYMBOLS = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
TIMEFRAME = "15m"
STATE_FILE = "last_sent.json"

exchange = ccxt.binance({"enableRateLimit": True})


def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        print("BOT_TOKEN yoki CHAT_ID topilmadi")
        return False

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    response = requests.post(
        url,
        data={"chat_id": CHAT_ID, "text": message},
        timeout=20
    )
    response.raise_for_status()
    return response.json().get("ok", False)


def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def get_signal(symbol):
    candles = exchange.fetch_ohlcv(
        symbol, timeframe=TIMEFRAME, limit=220
    )
    df = pd.DataFrame(
        candles,
        columns=["time", "open", "high", "low", "close", "volume"]
    )

    # Faqat yopilgan shamdan foydalanamiz
    df = df.iloc[:-1].copy()

    df["ema50"] = df["close"].ewm(span=50).mean()
    df["ema200"] = df["close"].ewm(span=200).mean()

    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, float("nan"))
    df["rsi"] = 100 - (100 / (1 + rs))

    last = df.iloc[-1]
    entry = float(last["close"])

    if pd.isna(last["rsi"]):
        return None

    side = None

    if last["ema50"] > last["ema200"] and last["rsi"] > 50:
        side = "BUY"
    elif last["ema50"] < last["ema200"] and last["rsi"] < 50:
        side = "SELL"

    if side is None:
        return None

    if side == "BUY":
        tp = entry * 1.02
        sl = entry * 0.99
        tp_percent = "+2%"
        sl_percent = "-1%"
    else:
        tp = entry * 0.98
        sl = entry * 1.01
        tp_percent = "-2%"
        sl_percent = "+1%"

    message = (
        f"{side} — {symbol}\n"
        f"Entry: {entry:.4f}\n"
        f"Take Profit: {tp:.4f} ({tp_percent})\n"
        f"Stop Loss: {sl:.4f} ({sl_percent})"
    )

    candle_time = str(int(last["time"]))
    return candle_time, message


def main():
    state = load_state()

    for symbol in SYMBOLS:
        try:
            result = get_signal(symbol)

            if result is None:
                continue

            candle_time, message = result

            if state.get(symbol) == candle_time:
                continue

            if send_telegram(message):
                state[symbol] = candle_time
                save_state(state)

        except Exception as error:
            print(f"{symbol}: {error}")


if __name__ == "__main__":
    main()
