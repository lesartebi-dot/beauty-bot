import os, logging, json
import requests
from telegram import Update, ReplyKeyboardRemove
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
ADMIN_ID = os.getenv("ADMIN_ID", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = "llama-3.3-70b-versatile"

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")

SYSTEM_PROMPT = """Ты — вежливый ИИ-администратор салона красоты "Демо". Твоя задача — записать клиента на услугу.

Салон предлагает: стрижки, окрашивание, маникюр, педикюр, макияж, оформление бровей и ресниц.

Твоя задача по шагам:
1. Поприветствуй клиента и спроси какая услуга интересует
2. Узнай удобную дату и время
3. Спроси имя клиента
4. Попроси номер телефона
5. Когда все 4 пункта собраны — подтверди запись и верни JSON

Когда все данные собраны, верни ТОЛЬКО такой JSON и ничего больше:
{"done": true, "service": "...", "date": "...", "name": "...", "phone": "..."}

Пока данные не собраны — общайся естественно, по-русски, дружелюбно и коротко.
Не задавай несколько вопросов сразу — по одному.
Если клиент спрашивает про цены — скажи что администратор уточнит при подтверждении записи."""

def ask_ai(messages):
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": GROQ_MODEL,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
            "max_tokens": 300,
            "temperature": 0.7,
        },
        timeout=30
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["history"] = []
    greeting = ask_ai([])
    context.user_data["history"].append({"role": "assistant", "content": greeting})
    await update.message.reply_text(greeting)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if "history" not in context.user_data:
        context.user_data["history"] = []

    context.user_data["history"].append({"role": "user", "content": text})

    try:
        reply = ask_ai(context.user_data["history"])
    except Exception as e:
        log.exception("AI error")
        await update.message.reply_text("⚠️ Ошибка соединения. Попробуйте ещё раз.")
        return

    # проверяем не вернул ли ИИ JSON с готовой заявкой
    if '{"done": true' in reply or '"done":true' in reply:
        try:
            start_idx = reply.find("{")
            data = json.loads(reply[start_idx:])
            if data.get("done"):
                await send_booking(update, context, data)
                return
        except Exception:
            pass

    context.user_data["history"].append({"role": "assistant", "content": reply})
    await update.message.reply_text(reply)

async def send_booking(update: Update, context: ContextTypes.DEFAULT_TYPE, data: dict):
    service = data.get("service", "—")
    date = data.get("date", "—")
    name = data.get("name", "—")
    phone = data.get("phone", "—")
    username = f"@{update.effective_user.username}" if update.effective_user.username else "нет"

    await update.message.reply_text(
        f"✅ Отлично! Ваша запись принята:\n\n"
        f"💇 *Услуга:* {service}\n"
        f"📅 *Дата/время:* {date}\n"
        f"👤 *Имя:* {name}\n"
        f"📞 *Телефон:* {phone}\n\n"
        f"Администратор свяжется с вами для подтверждения 🙏",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove()
    )

    admin_msg = (
        f"🔔 *Новая заявка — Демо*\n\n"
        f"💇 *Услуга:* {service}\n"
        f"📅 *Дата/время:* {date}\n"
        f"👤 *Имя:* {name}\n"
        f"📞 *Телефон:* {phone}\n"
        f"✈️ *Telegram:* {username}"
    )
    try:
        await update.get_bot().send_message(chat_id=ADMIN_ID, text=admin_msg, parse_mode="Markdown")
    except Exception as e:
        log.error(f"Admin notify failed: {e}")

    context.user_data.clear()

app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
print("💇 Beauty AI бот запущен!")
app.run_polling()
