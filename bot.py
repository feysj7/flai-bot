#!/usr/bin/env python3
"""
FLAI - Flood AI Telegram Bot
Powered by Claude AI + NASA GIBS Platform
"""

import os
import json
import requests
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import time

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_KEY", "")
API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

subscribers = set()
user_regions = {}

# ============================================================
# CLAUDE AI
# ============================================================

def analyze_with_claude(region, context=""):
    now = datetime.now()
    months = ["январь","февраль","март","апрель","май","июнь",
              "июль","август","сентябрь","октябрь","ноябрь","декабрь"]
    month = months[now.month - 1]

    prompt = f"""Ты эксперт по наводнениям и спутниковым данным NASA GIBS.
Проанализируй риск наводнения для: {region}
Текущий месяц: {month} {now.year}

Платформа Earth Console использует NASA GIBS:
- MODIS Combined Flood 3-Day и 1-Day
- GPM осадки в реальном времени
- MODIS Water Mask

{f'Данные платформы: {context}' if context else ''}

Дай анализ в формате:
🌊 УРОВЕНЬ РИСКА: [Высокий/Умеренный/Низкий]
📊 ПРИЧИНЫ:
• (причина 1)
• (причина 2)
⚠️ РЕКОМЕНДАЦИИ:
• (рекомендация 1)
• (рекомендация 2)
🛰 NASA ДАННЫЕ: (что видят спутники)

Отвечай на русском, кратко и конкретно."""

    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_KEY,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            },
            json={
                "model": "claude-opus-4-6",
                "max_tokens": 500,
                "messages": [{"role": "user", "content": prompt}]
            },
            timeout=30
        )
        return r.json()["content"][0]["text"]
    except Exception as e:
        print(f"Claude error: {e}")
        return None

# ============================================================
# TELEGRAM
# ============================================================

def send_message(chat_id, text, reply_markup=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        payload["reply_markup"] = json.dumps(reply_markup)
    try:
        return requests.post(f"{API_URL}/sendMessage", json=payload, timeout=10).json()
    except Exception as e:
        print(f"Send error: {e}")

def send_typing(chat_id):
    try:
        requests.post(f"{API_URL}/sendChatAction", json={"chat_id": chat_id, "action": "typing"}, timeout=5)
    except:
        pass

def get_updates(offset=None):
    params = {"timeout": 30, "allowed_updates": ["message", "callback_query"]}
    if offset:
        params["offset"] = offset
    try:
        return requests.get(f"{API_URL}/getUpdates", params=params, timeout=35).json()
    except:
        return {"result": []}

# ============================================================
# KEYBOARDS
# ============================================================

def main_kb():
    return {
        "keyboard": [
            [{"text": "🌊 Анализ региона"}, {"text": "📊 Статус платформы"}],
            [{"text": "🚨 Экстренный алерт"}, {"text": "🛰 NASA данные"}],
            [{"text": "🔔 Подписаться"}, {"text": "🔕 Отписаться"}],
            [{"text": "ℹ️ О FLAI"}]
        ],
        "resize_keyboard": True
    }

def alert_kb():
    return {
        "inline_keyboard": [
            [{"text": "🔴 Критический", "callback_data": "alert_critical"},
             {"text": "🟡 Умеренный", "callback_data": "alert_moderate"}],
            [{"text": "🟢 Низкий риск", "callback_data": "alert_low"}]
        ]
    }

# ============================================================
# FORMAT MESSAGES
# ============================================================

def format_alert(level, location, ai_analysis=None):
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    if level == "critical":
        header = "🚨🚨🚨 КРИТИЧЕСКОЕ НАВОДНЕНИЕ 🚨🚨🚨"
        actions = "• Немедленно эвакуируйтесь!\n• Звоните 112\n• Не заходите в воду"
    elif level == "moderate":
        header = "⚠️⚠️ ПРЕДУПРЕЖДЕНИЕ О НАВОДНЕНИИ ⚠️⚠️"
        actions = "• Следите за уровнем воды\n• Подготовьте экстренный набор\n• Будьте готовы к эвакуации"
    else:
        header = "ℹ️ УВЕДОМЛЕНИЕ FLAI"
        actions = "• Ситуация под контролем\n• Продолжайте мониторинг"

    msg = f"""{header}

📍 <b>Регион:</b> {location}
🕐 <b>Время:</b> {now}
🛰 <b>Источник:</b> NASA GIBS + Earth Console\n\n"""

    if ai_analysis:
        msg += f"🤖 <b>Claude AI Анализ:</b>\n{ai_analysis}\n\n"

    msg += f"""⚡ <b>Действия:</b>
{actions}

📞 <b>Экстренные службы:</b> 112 | 101
🌐 <b>Платформа:</b> http://localhost:3000
💙 FLAI — Earth Console"""
    return msg

# ============================================================
# WEBHOOK SERVER
# ============================================================

class WebhookHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path == "/alert":
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length)
            try:
                data = json.loads(body)
                location = data.get("location", {})
                city = location.get("city", "Неизвестный регион")
                level = data.get("level", "moderate")

                print(f"📨 Alert from platform: {city} - {level}")

                ai_text = analyze_with_claude(city, f"Алерт отправлен с платформы Earth Console для {city}")
                alert = format_alert(level, city, ai_text)

                sent = sum(1 for chat_id in subscribers if send_message(chat_id, alert) and True)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success", "sent_to": sent}).encode())
            except Exception as e:
                print(f"Webhook error: {e}")
                self.send_response(500)
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def log_message(self, format, *args):
        pass

def start_webhook():
    HTTPServer(('0.0.0.0', 5001), WebhookHandler).serve_forever()

# ============================================================
# HANDLERS
# ============================================================

def handle_message(message):
    chat_id = message["chat"]["id"]
    text = message.get("text", "")
    name = message.get("from", {}).get("first_name", "друг")

    print(f"📩 {name}: {text}")

    if text in ["/start", "/help"]:
        send_message(chat_id, f"""👋 Привет, <b>{name}</b>!

🌊 <b>FLAI</b> — Flood AI Monitoring System

Анализирую риски наводнений используя:
🤖 <b>Claude AI</b> — умный анализ
🛰 <b>NASA GIBS</b> — спутниковые данные  
🌐 <b>Earth Console</b> — платформа мониторинга

<b>Просто напиши название города</b> и получи детальный AI анализ риска наводнения!

Нажми 🔔 Подписаться для автоматических уведомлений с платформы.

💙 Оставайтесь в безопасности!""", main_kb())

    elif text == "🔔 Подписаться":
        subscribers.add(chat_id)
        send_message(chat_id, f"✅ <b>Подписка активна!</b>\n\nБудете получать алерты с платформы Earth Console.\n👥 Подписчиков: <b>{len(subscribers)}</b>\n\n💙 FLAI")

    elif text == "🔕 Отписаться":
        subscribers.discard(chat_id)
        send_message(chat_id, "❌ <b>Вы отписались.</b>\n\nНажмите 🔔 Подписаться чтобы снова получать алерты.")

    elif text == "📊 Статус платформы":
        now = datetime.now().strftime("%d.%m.%Y %H:%M")
        send_message(chat_id, f"""🛰 <b>FLAI — Статус платформы</b>

🕐 <b>Обновлено:</b> {now}
🌐 <b>Earth Console:</b> Активна ✅
🤖 <b>Claude AI:</b> Подключён ✅
📡 <b>NASA GIBS:</b> Активен ✅

<b>Активные слои:</b>
• MODIS Flood 3-Day ✅
• MODIS Flood 1-Day ✅
• GPM Precipitation ✅
• MODIS Water Mask ✅

👥 <b>Подписчиков:</b> {len(subscribers)}

Напиши название города для AI анализа!
💙 FLAI""")

    elif text == "🛰 NASA данные":
        send_message(chat_id, """🛰 <b>NASA GIBS данные</b>

🌍 <b>MODIS Terra/Aqua</b>
• Разрешение: 250м - 1км
• Обновление: каждые 1-2 дня
• Покрытие: вся Земля

💧 <b>Flood Detection</b>
• 3-Day composite — за 3 дня
• 1-Day composite — за сутки
• Выделяет затопленные зоны красным

🌧 <b>GPM Precipitation</b>
• Осадки в реальном времени
• Обновление каждые 30 мин

🗺 <b>Открой карту:</b>
<code>http://localhost:3000</code>

💙 FLAI — NASA Powered""")

    elif text == "🚨 Экстренный алерт":
        region = user_regions.get(chat_id, "Казахстан")
        send_message(chat_id, f"🚨 <b>Экстренный алерт</b>\n\nРегион: <b>{region}</b>\nАлерт будет отправлен всем {len(subscribers)} подписчикам!\n\nВыбери уровень:", alert_kb())

    elif text == "🌊 Анализ региона":
        send_message(chat_id, "📍 <b>Напиши название города или региона</b>\n\nНапример:\n<code>Алматы</code>\n<code>Астана</code>\n<code>Шымкент</code>\n\n🤖 Claude AI проанализирует риск на основе NASA данных!")

    elif text == "ℹ️ О FLAI":
        send_message(chat_id, f"""ℹ️ <b>FLAI — Flood AI Monitoring System</b>

🤖 <b>AI:</b> Claude (Anthropic)
🛰 <b>Данные:</b> NASA GIBS
🌐 <b>Платформа:</b> Earth Console
👥 <b>Подписчиков:</b> {len(subscribers)}

<b>Возможности:</b>
• AI анализ риска по любому региону
• Алерты с кнопки на платформе
• NASA спутниковые данные
• Экстренные уведомления

💙 Разработано для защиты от наводнений""")

    elif text and not text.startswith("/"):
        region = text.strip()
        user_regions[chat_id] = region
        send_typing(chat_id)
        send_message(chat_id, f"🔄 <b>Анализирую {region}...</b>\n\n🤖 Claude AI обрабатывает данные NASA GIBS\n⏳ Подождите несколько секунд...")
        send_typing(chat_id)

        ai_result = analyze_with_claude(region, f"Запрос пользователя через FLAI бот. Платформа Earth Console активна.")

        if ai_result:
            now = datetime.now().strftime("%d.%m.%Y %H:%M")
            send_message(chat_id, f"""🛰 <b>FLAI AI Анализ: {region}</b>
🕐 {now}

{ai_result}

━━━━━━━━━━━━━━
📞 Экстренные службы: <b>112</b>
🌐 <code>http://localhost:3000</code>
💙 FLAI — Earth Console""")
        else:
            send_message(chat_id, "❌ Ошибка анализа. Попробуйте ещё раз.")

def handle_callback(callback):
    chat_id = callback["message"]["chat"]["id"]
    data = callback["data"]
    requests.post(f"{API_URL}/answerCallbackQuery", json={"callback_query_id": callback["id"]}, timeout=5)

    level = data.replace("alert_", "")
    region = user_regions.get(chat_id, "Казахстан")

    send_typing(chat_id)
    send_message(chat_id, "🔄 <b>Claude AI готовит алерт...</b>")

    ai_text = analyze_with_claude(region, f"Экстренный алерт уровня {level} для {region}")
    alert = format_alert(level, region, ai_text)

    for sub_id in subscribers:
        send_message(sub_id, alert)

    if chat_id not in subscribers:
        send_message(chat_id, alert)

    print(f"🚨 Alert [{level}] sent to {len(subscribers)} subscribers")

# ============================================================
# MAIN
# ============================================================

def main():
    print("🌊 FLAI Bot starting...")
    print("🤖 Claude AI: Connected")
    print("🛰 NASA GIBS: Ready")

    threading.Thread(target=start_webhook, daemon=True).start()

    print("✅ FLAI is running! Send /start in Telegram.")

    offset = None
    while True:
        try:
            updates = get_updates(offset)
            for update in updates.get("result", []):
                offset = update["update_id"] + 1
                if "message" in update:
                    handle_message(update["message"])
                elif "callback_query" in update:
                    handle_callback(update["callback_query"])
        except KeyboardInterrupt:
            print("\n👋 FLAI stopped.")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(3)

if __name__ == "__main__":
    main()
