import sqlite3
import json
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, WebAppInfo
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes

TOKEN = "7981880067:AAGf0nmCUiv8DGlzjSbo0iIcGaw4bphvPTA"
ADMIN_ID =  1850502512
WEB_APP_URL = "PASTE_YOUR_GITHUB_PAGES_LINK_HERE"


main_keyboard = [
    ["☕ Coffee", "🍩 Donuts"],
    ["🥐 Snacks", "🛒 Cart"],
    ["🎁 My Points", "✅ Checkout"],
    [KeyboardButton("🌐 Open Snackly App", web_app=WebAppInfo(url=WEB_APP_URL))]
]

coffee_keyboard = [
    ["Latte", "Cappuccino"],
    ["Espresso", "⬅ Back"]
]

donuts_keyboard = [
    ["Chocolate Donut", "Strawberry Donut"],
    ["Classic Donut", "⬅ Back"]
]

snacks_keyboard = [
    ["Croissant", "Muffin"],
    ["Bagel", "⬅ Back"]
]

payment_keyboard = [
    ["💳 Pay Order"],
    ["❌ Cancel"]
]

main_markup = ReplyKeyboardMarkup(main_keyboard, resize_keyboard=True)
coffee_markup = ReplyKeyboardMarkup(coffee_keyboard, resize_keyboard=True)
donuts_markup = ReplyKeyboardMarkup(donuts_keyboard, resize_keyboard=True)
snacks_markup = ReplyKeyboardMarkup(snacks_keyboard, resize_keyboard=True)
payment_markup = ReplyKeyboardMarkup(payment_keyboard, resize_keyboard=True)


products = {
    "Latte": 4,
    "Cappuccino": 3.5,
    "Espresso": 3,
    "Chocolate Donut": 2,
    "Strawberry Donut": 2,
    "Classic Donut": 1.5,
    "Croissant": 3,
    "Muffin": 2.5,
    "Bagel": 2
}

user_carts = {}
user_orders = {}

# ---------- DATABASE ----------
conn = sqlite3.connect("snackly.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    name TEXT,
    phone TEXT,
    address TEXT,
    items TEXT,
    total REAL,
    payment_status TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS loyalty (
    user_id INTEGER PRIMARY KEY,
    points INTEGER DEFAULT 0
)
""")

conn.commit()

# ---------- HELPERS ----------
def get_user_points(user_id: int) -> int:
    cursor.execute("SELECT points FROM loyalty WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute("INSERT INTO loyalty (user_id, points) VALUES (?, ?)", (user_id, 0))
    conn.commit()
    return 0

def add_points(user_id: int, points: int) -> int:
    current = get_user_points(user_id)
    new_total = current + points
    cursor.execute("UPDATE loyalty SET points = ? WHERE user_id = ?", (new_total, user_id))
    conn.commit()
    return new_total

# ---------- COMMANDS ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["state"] = None
    user_id = update.message.from_user.id
    get_user_points(user_id)

    await update.message.reply_text(
        "☕ Welcome to Snackly!\nChoose what you want:",
        reply_markup=main_markup
    )

async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Your Telegram ID is: {update.message.from_user.id}")

async def my_points(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    points = get_user_points(user_id)
    await update.message.reply_text(f"🎁 You have {points} loyalty points.")

async def orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.from_user.id != ADMIN_ID:
        await update.message.reply_text("You are not allowed to use this command.")
        return

    cursor.execute("""
        SELECT id, name, phone, address, items, total, payment_status
        FROM orders
        ORDER BY id DESC
    """)
    rows = cursor.fetchall()

    if not rows:
        await update.message.reply_text("No orders yet.")
        return

    message = "📦 Orders:\n\n"

    for order in rows:
        message += (
            f"Order #{order[0]}\n"
            f"Name: {order[1]}\n"
            f"Phone: {order[2]}\n"
            f"Address: {order[3]}\n"
            f"Items: {order[4]}\n"
            f"Total: ${order[5]}\n"
            f"Payment: {order[6]}\n\n"
        )

        if len(message) > 3500:
            await update.message.reply_text(message)
            message = "📦 Orders (continued):\n\n"

    if message.strip():
        await update.message.reply_text(message)

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.from_user.id != ADMIN_ID:
        await update.message.reply_text("You are not allowed to use this command.")
        return

    cursor.execute("SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orders")
    count, revenue = cursor.fetchone()

    await update.message.reply_text(
        f"📊 Stats\n\n"
        f"Total orders: {count}\n"
        f"Total revenue: ${revenue}"
    )

async def handle_webapp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = json.loads(update.message.web_app_data.data)

    items = data.get("items", [])
    total = data.get("total", 0)

    items_text = ", ".join([f"{i['name']} x{i['quantity']}" for i in items]) if items else "No items"

    await update.message.reply_text(
        f"📲 Order from Mini App\n\nItems: {items_text}\nTotal: ${total}"
    )

# ---------- MAIN MENU LOGIC ----------
async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.message.from_user.id
    state = context.user_data.get("state")

    # ----- CHECKOUT STATES -----
    if state == "name":
        user_orders[user_id]["name"] = text
        context.user_data["state"] = "phone"
        await update.message.reply_text("Enter phone number:")
        return

    elif state == "phone":
        user_orders[user_id]["phone"] = text
        context.user_data["state"] = "address"
        await update.message.reply_text("Enter address:")
        return

    elif state == "address":
        user_orders[user_id]["address"] = text
        context.user_data["state"] = "payment"

        cart = user_orders[user_id]["cart"]
        total = sum(products[item] for item in cart)
        items_text = ", ".join(cart)

        user_orders[user_id]["items_text"] = items_text
        user_orders[user_id]["total"] = total

        await update.message.reply_text(
            f"Order summary:\n\n"
            f"Items: {items_text}\n"
            f"Total: ${total}\n\n"
            f"Please confirm payment.",
            reply_markup=payment_markup
        )
        return

    # ----- PAY ORDER -----
    if text == "💳 Pay Order":
        order = user_orders.get(user_id)

        if not order:
            await update.message.reply_text("No order found.", reply_markup=main_markup)
            return

        cursor.execute("""
            INSERT INTO orders (user_id, name, phone, address, items, total, payment_status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            order["name"],
            order["phone"],
            order["address"],
            order["items_text"],
            order["total"],
            "Paid (Demo)"
        ))
        conn.commit()

        # Loyalty: 10 points per confirmed order
        new_points = add_points(user_id, 10)

        await update.message.reply_text(
            f"💳 Payment successful ✅\n\n"
            f"Your order has been confirmed!\n"
            f"🎁 You earned 10 loyalty points.\n"
            f"Current balance: {new_points} points.",
            reply_markup=main_markup
        )

        user_carts[user_id] = []
        user_orders.pop(user_id, None)
        context.user_data["state"] = None
        return

    # ----- CANCEL -----
    if text == "❌ Cancel":
        context.user_data["state"] = None
        user_orders.pop(user_id, None)
        await update.message.reply_text("Order cancelled.", reply_markup=main_markup)
        return

    # ----- NAVIGATION -----
    if text == "☕ Coffee":
        await update.message.reply_text("Coffee menu:", reply_markup=coffee_markup)

    elif text == "🍩 Donuts":
        await update.message.reply_text("Donuts menu:", reply_markup=donuts_markup)

    elif text == "🥐 Snacks":
        await update.message.reply_text("Snacks menu:", reply_markup=snacks_markup)

    elif text == "⬅ Back":
        await update.message.reply_text("Back to main menu.", reply_markup=main_markup)

    elif text == "🎁 My Points":
        points = get_user_points(user_id)
        await update.message.reply_text(f"🎁 You have {points} loyalty points.")

    elif text == "🛒 Cart":
        cart = user_carts.get(user_id, [])

        if not cart:
            await update.message.reply_text("🛒 Cart is empty.")
            return

        total = 0
        message = "🛒 Cart\n\n"

        for item in cart:
            price = products[item]
            total += price
            message += f"{item} - ${price}\n"

        message += f"\nTotal: ${total}"
        await update.message.reply_text(message)

    elif text == "✅ Checkout":
        cart = user_carts.get(user_id, [])

        if not cart:
            await update.message.reply_text("🛒 Cart is empty.")
            return

        user_orders[user_id] = {"cart": cart.copy()}
        context.user_data["state"] = "name"
        await update.message.reply_text("Enter your name:")

    elif text in products:
        if user_id not in user_carts:
            user_carts[user_id] = []

        user_carts[user_id].append(text)
        await update.message.reply_text(f"{text} added to cart ✅")

    else:
        await update.message.reply_text("Please use menu buttons.")

# ---------- APP ----------
app = ApplicationBuilder().token(TOKEN).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("myid", myid))
app.add_handler(CommandHandler("orders", orders))
app.add_handler(CommandHandler("stats", stats))
app.add_handler(CommandHandler("points", my_points))

app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_webapp))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, menu))

print("Bot running...")

app.run_polling()