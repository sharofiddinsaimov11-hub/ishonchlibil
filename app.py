import os
import sqlite3
import threading
from flask import Flask, render_template, request, jsonify
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

app = Flask(__name__)
DB_NAME = "ishonchlibil.db"

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
APP_URL = os.environ.get("APP_URL", "").strip()

bot = telebot.TeleBot(BOT_TOKEN) if BOT_TOKEN else None


def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            tg_id TEXT PRIMARY KEY,
            full_name TEXT,
            username TEXT,
            profession TEXT,
            can_offer TEXT,
            needs TEXT,
            trust_count INTEGER DEFAULT 0
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS trust_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_tg_id TEXT,
            to_tg_id TEXT,
            UNIQUE(from_tg_id, to_tg_id)
        )
    ''')
    conn.commit()
    conn.close()


init_db()


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/profile', methods=['POST'])
def save_profile():
    data = request.json or {}
    tg_id = str(data.get('tg_id', '')).strip()
    if not tg_id:
        return jsonify({"status": "error", "message": "Foydalanuvchi ID topilmadi"}), 400

    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute('''
        INSERT INTO users (tg_id, full_name, username, profession, can_offer, needs, trust_count)
        VALUES (?, ?, ?, ?, ?, ?, COALESCE((SELECT trust_count FROM users WHERE tg_id = ?), 0))
        ON CONFLICT(tg_id) DO UPDATE SET
            full_name=excluded.full_name,
            username=excluded.username,
            profession=excluded.profession,
            can_offer=excluded.can_offer,
            needs=excluded.needs
    ''', (
        tg_id,
        data.get('full_name', '').strip(),
        data.get('username', '').strip(),
        data.get('profession', '').strip(),
        data.get('can_offer', '').strip(),
        data.get('needs', '').strip(),
        tg_id
    ))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


@app.route('/api/users', methods=['GET'])
def get_users():
    query = request.args.get('q', '').strip().lower()
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    if query:
        like_q = f"%{query}%"
        c.execute('''
            SELECT * FROM users 
            WHERE LOWER(profession) LIKE ? OR LOWER(can_offer) LIKE ? OR LOWER(full_name) LIKE ? OR LOWER(needs) LIKE ?
            ORDER BY trust_count DESC
        ''', (like_q, like_q, like_q, like_q))
    else:
        c.execute('SELECT * FROM users ORDER BY trust_count DESC LIMIT 50')
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(rows)


@app.route('/api/trust/<target_id>', methods=['POST'])
def add_trust(target_id):
    data = request.json or {}
    from_id = str(data.get('from_tg_id', '')).strip()
    to_id = str(target_id).strip()

    if not from_id:
        return jsonify({"status": "error", "message": "ID aniqlanmadi"}), 400
    if from_id == to_id:
        return jsonify({"status": "error", "message": "O‘zingizga ishonch bildira olmaysiz"}), 400

    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        c.execute('INSERT INTO trust_logs (from_tg_id, to_tg_id) VALUES (?, ?)', (from_id, to_id))
        c.execute('UPDATE users SET trust_count = trust_count + 1 WHERE tg_id = ?', (to_id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "trusted", "message": "Ishonch bildirildi!"})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"status": "already_trusted", "message": "Siz bu insonga allaqachon ishonch bildirgansiz"}), 409


if bot:
    @bot.message_handler(commands=['start'])
    def send_welcome(message):
        text = (
            "🤝 *IshonchliBil* — ishonch va tavsiyalar tarmog‘i.\n\n"
            "• Nima bilan yordam bera olishingizni yozing\n"
            "• Kerakli mutaxassis yoki xizmatni toping\n"
            "• Tanishlaringizga ishonch bildiring"
        )
        markup = InlineKeyboardMarkup()
        if APP_URL.startswith("https://"):
            markup.add(InlineKeyboardButton("🚀 Ilovani ochish", web_app=WebAppInfo(url=APP_URL)))
            bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=markup)
        else:
            bot.send_message(
                message.chat.id,
                text + "\n\n_(Ilova HTTPS manzili hali ulanmagan)_",
                parse_mode="Markdown"
            )

    def run_bot():
        bot.infinity_polling(skip_pending=True)

    threading.Thread(target=run_bot, daemon=True).start()


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)