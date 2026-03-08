import requests
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters

# ============================================================
TELEGRAM_TOKEN = "8778395053:AAHyIRCB4ID7LrxIDFeR27C3MgmWhj2QRU8"
SHUFERSAL_COOKIE = os.environ.get("SHUFERSAL_COOKIE", "")
ADMIN_ID = 0  # נמלא אחרי
# ============================================================

session = requests.Session()

def update_session_cookie(cookie):
    global SHUFERSAL_COOKIE
    SHUFERSAL_COOKIE = cookie
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "he-IL,he;q=0.9",
        "Referer": "https://www.shufersal.co.il/",
        "Cookie": cookie,
    })
    xsrf = ""
    for c in cookie.split("; "):
        if c.startswith("XSRF-TOKEN="):
            xsrf = c.split("=", 1)[1]
            break
    if xsrf:
        session.headers.update({"X-XSRF-TOKEN": xsrf})

update_session_cookie(SHUFERSAL_COOKIE)

user_search_results = {}


def search_product(query):
    try:
        url = f"https://www.shufersal.co.il/online/he/search/results?q={requests.utils.quote(query)}%3Arelevance&currentPage=0&pageSize=5&format=json"
        r = session.get(url, timeout=10)
        data = r.json()
        products = []
        for item in data.get("results", data.get("products", []))[:5]:
            price_val = 0
            price_data = item.get("price", {})
            if isinstance(price_data, dict):
                price_val = price_data.get("value", 0)
            product = {
                "id": item.get("code", ""),
                "name": item.get("name", ""),
                "brand": item.get("manufacturer", "לא ידוע"),
                "price": price_val,
            }
            if product["name"] and product["id"]:
                products.append(product)
        return products
    except Exception as e:
        print(f"Search error: {e}")
        return []


def add_to_cart(product_id, quantity=1):
    try:
        url = (
            "https://www.shufersal.co.il/online/he/cart/add"
            "?cartContext%5BopenFrom%5D=PRODUCT"
            "&cartContext%5BrecommendationType%5D=REGULAR"
        )
        headers = {**dict(session.headers), "Content-Type": "application/x-www-form-urlencoded"}
        payload = (
            f"productCodePost={product_id}"
            f"&productCode={product_id}"
            f"&sellingMethod=BY_UNIT"
            f"&qty={quantity}"
            f"&frontQuantity={quantity}"
            f"&affiliateCode="
            f"&comment="
        )
        r = session.post(url, data=payload, headers=headers, timeout=10)
        print(f"Cart status: {r.status_code}")
        return r.status_code in [200, 201]
    except Exception as e:
        print(f"Cart error: {e}")
        return False


async def start(update: Update, context):
    await update.message.reply_text(
        "🛒 *ברוכים הבאים לבוט קניות שופרסל!*\n\nפשוט כתבו שם מוצר 🎉\n\nלדוגמה: חלב תנובה, לחם, שמפו",
        parse_mode="Markdown"
    )


async def update_cookie_command(update: Update, context):
    """פקודה לעדכון קוקי: /cookie <הקוקי>"""
    if not context.args:
        await update.message.reply_text("שלח: /cookie <הקוקי החדש>")
        return
    new_cookie = " ".join(context.args)
    update_session_cookie(new_cookie)
    await update.message.reply_text("✅ הקוקי עודכן בהצלחה!")


async def handle_message(update: Update, context):
    query = update.message.text.strip()
    user_id = update.effective_user.id
    searching_msg = await update.message.reply_text(f"🔍 מחפש *{query}*...", parse_mode="Markdown")
    products = search_product(query)
    await searching_msg.delete()
    if not products:
        await update.message.reply_text(f"😕 לא מצאתי תוצאות עבור *{query}*\nנסה לכתוב אחרת", parse_mode="Markdown")
        return
    if len(products) == 1:
        product = products[0]
        success = add_to_cart(product["id"])
        if success:
            await update.message.reply_text(
                f"✅ *נוסף לעגלה!*\n\n🛍️ {product['name']}\n🏭 יצרן: {product['brand']}\n💰 מחיר: ₪{product['price']:.2f}",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text("❌ הקוקי פג — שלח /cookie עם קוקי חדש")
    else:
        user_search_results[user_id] = products
        text = f"🔍 מצאתי {len(products)} תוצאות עבור *{query}*:\n\n"
        keyboard = []
        for i, product in enumerate(products, 1):
            text += f"*{i}.* {product['name']}\n   🏭 {product['brand']} | 💰 ₪{product['price']:.2f}\n\n"
            label = f"{i}. {product['name'][:35]} | ₪{product['price']:.2f}"
            keyboard.append([InlineKeyboardButton(label, callback_data=f"add_{i-1}_{user_id}")])
        keyboard.append([InlineKeyboardButton("❌ ביטול", callback_data="cancel")])
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def handle_callback(update: Update, context):
    query = update.callback_query
    await query.answer()
    if query.data == "cancel":
        await query.edit_message_text("❌ בוטל")
        return
    parts = query.data.split("_")
    product_index = int(parts[1])
    user_id = int(parts[2])
    products = user_search_results.get(user_id, [])
    if not products or product_index >= len(products):
        await query.edit_message_text("❌ שגיאה, נסה לחפש שוב")
        return
    product = products[product_index]
    await query.edit_message_text(f"⏳ מוסיף *{product['name']}*...", parse_mode="Markdown")
    success = add_to_cart(product["id"])
    if success:
        await query.edit_message_text(
            f"✅ *נוסף לעגלה!*\n\n🛍️ {product['name']}\n🏭 יצרן: {product['brand']}\n💰 מחיר: ₪{product['price']:.2f}\n\nרוצים עוד? כתבו 😊",
            parse_mode="Markdown"
        )
    else:
        await query.edit_message_text("❌ הקוקי פג — שלח /cookie עם קוקי חדש")
    if user_id in user_search_results:
        del user_search_results[user_id]


async def cart_command(update: Update, context):
    await update.message.reply_text("🛒 *לצפייה בעגלה:*\nhttps://www.shufersal.co.il/online/he/cart", parse_mode="Markdown")


def main():
    print("🚀 הבוט עולה...")
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cart", cart_command))
    app.add_handler(CommandHandler("cookie", update_cookie_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(handle_callback))
    print("✅ הבוט פועל!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
