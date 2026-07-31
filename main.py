import os
import threading
from flask import Flask
import threading
import json
import os
import time
from datetime import date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
)
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is running 24/7!"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port)

# === إعدادات البوت الأساسية ===
TOKEN = "8782288633:AAFgabohzhZC_uWM8Xbexh_QpnARqBQBtPA"
ADMIN_ID = 8416358662  
PAYOUT_CHANNEL = -1003273636034  
MIN_WITHDRAWAL = 1.0   
DAILY_BONUS = 0.05     
REFERRAL_REWARD = 0.10 
DEFAULT_REWARD = 0.20  

USERS_FILE = "users.json"
LOGS_FILE = "logs.txt"

def load_users():
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_users():
    try:
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(user_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving users: {e}")

def log_user_action(user_id, action):
    try:
        with open(LOGS_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] User {user_id}: {action}\n")
    except Exception:
        pass

async def safe_edit(query, text, reply_markup=None, parse_mode="Markdown"):
    try:
        await query.edit_message_text(text=text, reply_markup=reply_markup, parse_mode=parse_mode)
    except Exception:
        try:
            await query.edit_message_text(text=text, reply_markup=reply_markup)
        except Exception:
            pass

# === دالة التحقق الأمني من صحة عنوان المحفظة أو الـ UID ===
def validate_wallet_address(crypto_type, address):
    address = address.strip()
    # السماح بالـ UID لأي منصة (أرقام فقط بين 6 إلى 15 خانة)
    if address.isdigit() and 6 <= len(address) <= 15:
        return True
    
    if "USDT" in crypto_type:
        if address.startswith('T') and len(address) == 34:
            return True
    elif "TON" in crypto_type:
        if len(address) >= 40 or address.startswith(('EQ', 'UQ')):
            return True
    elif "LTC" in crypto_type:
        if address.startswith(('L', 'M', 'ltc1')):
            return True
    return False

user_data = load_users()

def get_user(user_id):
    uid = str(user_id)
    if uid not in user_data:
        user_data[uid] = {
            "balance": 0.0,
            "completed_tasks": [],
            "is_banned": False,
            "is_verified": False,
            "referred_by": None,
            "referrals_count": 0,
            "ref_reward_claimed": False,
            "last_daily_claim": None,
            "waiting_for_wallet": False,
            "pending_amount": 0.0,
            "selected_crypto": "",
            "waiting_for_support_msg": False,
            "selected_support": "",
            "active_ptc": {},
            "has_pending_withdrawal": False  # حماية لمنع تكرار السحب
        }
        save_users()
    return user_data[uid]

tasks_pool = [
    {"id": "t1", "type": "telegram", "name": "الانضمام إلى القناة الرسمية", "chat_id": "@example_channel", "link": "https://t.me/example_channel", "reward": 0.20},
    {"id": "t2", "type": "ptc", "name": "زيارة موقع المنصة", "link": "https://example.com", "reward": 0.15}
]

admin_state = {
    "reply_target": None
}

async def get_my_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"🆔 الآيدي الخاص بك هو: `{update.effective_user.id}`", parse_mode="Markdown")

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    total_users = len(user_data)
    banned_users = sum(1 for u in user_data.values() if u.get("is_banned"))
    total_balance = sum(u.get("balance", 0.0) for u in user_data.values())
    
    msg = (
        "📊 **إحصائيات البوت الشاملة:**\n\n"
        f"👥 إجمالي المستخدمين: `{total_users}`\n"
        f"🚫 الحسابات المحظورة: `{banned_users}`\n"
        f"💰 مجموع أرصدة المستخدمين: `${total_balance:.2f}`\n"
        f"📋 عدد المهام النشطة: `{len(tasks_pool)}`"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")

async def admin_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    msg_text = " ".join(context.args)
    if not msg_text:
        await update.message.reply_text("⚠️ الاستخدام: `/broadcast النص المراد إرساله`", parse_mode="Markdown")
        return
    
    success, failed = 0, 0
    for uid in list(user_data.keys()):
        try:
            await context.bot.send_message(chat_id=int(uid), text=f"📢 **إشعار من الإدارة:**\n\n{msg_text}", parse_mode="Markdown")
            success += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"✅ تم الإرسال بنجاح إلى `{success}` مستخدم.\n❌ فشل الإرسال إلى `{failed}` مستخدم.", parse_mode="Markdown")

async def admin_ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if not context.args:
        await update.message.reply_text("⚠️ الاستخدام: `/ban user_id`", parse_mode="Markdown")
        return
    target_id = context.args[0]
    if target_id in user_data:
        user_data[target_id]["is_banned"] = True
        save_users()
        await update.message.reply_text(f"🚫 تم حظر المستخدم `{target_id}` بنجاح.", parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ المستخدم غير موجود في النظام.")

async def admin_unban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if not context.args:
        await update.message.reply_text("⚠️ الاستخدام: `/unban user_id`", parse_mode="Markdown")
        return
    target_id = context.args[0]
    if target_id in user_data:
        user_data[target_id]["is_banned"] = False
        save_users()
        await update.message.reply_text(f"✅ تم إلغاء حظر المستخدم `{target_id}` بنجاح.", parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ المستخدم غير موجود في النظام.")

async def admin_add_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if len(context.args) < 2:
        await update.message.reply_text("⚠️ الاستخدام: `/addbal user_id amount`", parse_mode="Markdown")
        return
    target_id, amount_str = context.args[0], context.args[1]
    try:
        amount = float(amount_str)
        u = get_user(target_id)
        u["balance"] += amount
        save_users()
        await update.message.reply_text(f"✅ تمت إضافة `${amount:.2f}` لرصيد المستخدم `{target_id}`.", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("❌ المبلغ غير صحيح.")

async def admin_sub_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if len(context.args) < 2:
        await update.message.reply_text("⚠️ الاستخدام: `/subbal user_id amount`", parse_mode="Markdown")
        return
    target_id, amount_str = context.args[0], context.args[1]
    try:
        amount = float(amount_str)
        u = get_user(target_id)
        u["balance"] = max(0.0, u["balance"] - amount)
        save_users()
        await update.message.reply_text(f"✅ تم خصم `${amount:.2f}` من رصيد المستخدم `{target_id}`.", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("❌ المبلغ غير صحيح.")

async def admin_add_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    msg = (
        "➕ **طريقة إضافة مهمة جديدة:**\n\n"
        "استخدم الأمر بالصيغة التالية:\n"
        "`/newtask telegram id name chat_id link reward`\n"
        "أو للموقع:\n"
        "`/newtask ptc id name link reward`"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")

async def admin_new_task_exec(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    args = context.args
    if len(args) < 4:
        await update.message.reply_text("❌ البيانات ناقصة. يرجى مراجعة أمر `/addtask`", parse_mode="Markdown")
        return
    
    t_type = args[0].lower()
    if t_type == "telegram" and len(args) >= 6:
        t_id, name, chat_id, link, reward = args[1], args[2], args[3], args[4], float(args[5])
        tasks_pool.append({"id": t_id, "type": "telegram", "name": name, "chat_id": chat_id, "link": link, "reward": reward})
        await update.message.reply_text(f"✅ تمت إضافة مهمة التليجرام `{name}` بنجاح!")
    elif t_type == "ptc" and len(args) >= 5:
        t_id, name, link, reward = args[1], args[2], args[3], float(args[4])
        tasks_pool.append({"id": t_id, "type": "ptc", "name": name, "link": link, "reward": reward})
        await update.message.reply_text(f"✅ تمت إضافة مهمة الموقع `{name}` بنجاح!")
    else:
        await update.message.reply_text("❌ صيغة غير صحيحة.")

async def admin_del_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if not context.args:
        await update.message.reply_text("⚠️ الاستخدام: `/deltask task_id`", parse_mode="Markdown")
        return
    task_id = context.args[0]
    global tasks_pool
    initial_len = len(tasks_pool)
    tasks_pool = [t for t in tasks_pool if t["id"] != task_id]
    if len(tasks_pool) < initial_len:
        await update.message.reply_text(f"✅ تم حذف المهمة `{task_id}` بنجاح.", parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ لم يتم العثور على مهمة بهذا الآيدي.")

async def admin_user_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if not context.args:
        await update.message.reply_text("⚠️ الاستخدام: `/userhistory user_id`", parse_mode="Markdown")
        return
    target_id = context.args[0]
    if os.path.exists(LOGS_FILE):
        with open(LOGS_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        user_logs = [l for l in lines if f"User {target_id}:" in l][-10:]
        if user_logs:
            await update.message.reply_text("📜 **آخر النشاطات:**\n\n" + "".join(user_logs), parse_mode="Markdown")
        else:
            await update.message.reply_text("ℹ️ لا توجد سجلات لهذا المستخدم.")
    else:
        await update.message.reply_text("ℹ️ ملف السجلات غير موجود.")

async def admin_help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    help_text = (
        "🛠️ **لوحة أوامر المشرف (Admin Help):**\n\n"
        "• `/stats` - عرض إحصائيات البوت والأرصدة.\n"
        "• `/broadcast [النص]` - إرسال إذاعة لجميع المستخدمين.\n"
        "• `/ban [ID]` - حظر مستخدم.\n"
        "• `/unban [ID]` - إلغاء حظر مستخدم.\n"
        "• `/addbal [ID] [المبلغ]` - إضافة رصيد لمستخدم.\n"
        "• `/subbal [ID] [المبلغ]` - خصم رصيد من مستخدم.\n"
        "• `/addtask` - تعليمات إضافة مهمة جديدة.\n"
        "• `/deltask [task_id]` - حذف مهمة برقمها.\n"
        "• `/userhistory [ID]` - عرض سجل نشاطات مستخدم معين."
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    u = get_user(user_id)
    
    if u.get("is_banned"):
        await update.message.reply_text("❌ عذراً، لقد تم حظرك من استخدام هذا البوت.")
        return

    args = context.args
    if args and args[0].startswith("ref_"):
        try:
            referrer_id = args[0].replace("ref_", "")
            if referrer_id != str(user_id) and referrer_id in user_data:
                if not u.get("referred_by"):
                    u["referred_by"] = referrer_id
                    save_users()
                    log_user_action(user_id, f"تمت دعوته بواسطة المستخدم {referrer_id}")
        except Exception:
            pass

    if not u.get("is_verified"):
        keyboard = [[InlineKeyboardButton("🤖 اضغط هنا للتحقق أنك لست روبوت (Verify)", callback_data="verify_human")]]
        await update.message.reply_text(
            "🛡️ **مرحباً بك! يرجى إثبات أنك شخص حقيقي للمتابعة:**",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    await show_main_menu_message(update, context)

async def show_main_menu_message(update: Update, context: ContextTypes.DEFAULT_TYPE, is_query=False):
    user_id = update.effective_user.id
    u = get_user(user_id)
    text = (
        "🤖 أهلاً بك في منصة المهام والربح الآمن!\n\n"
        f"💵 رصيدك الحالي: ${u['balance']:.2f}\n"
        f"🎯 الحد الأدنى للسحب: ${MIN_WITHDRAWAL:.2f}\n\n"
        "اختر خياراً من القائمة أدناه:"
    )
    keyboard = [
        [InlineKeyboardButton("📋 المهام المتاحة", callback_data="tasks_menu")],
        [InlineKeyboardButton("🎁 المكافأة اليومية", callback_data="daily_bonus")],
        [InlineKeyboardButton("👤 ملفي الشخصي", callback_data="profile_menu"), InlineKeyboardButton("❓ الأسئلة الشائعة", callback_data="faq_menu")],
        [InlineKeyboardButton("👥 دعوة أصدقاء (الإحالات)", callback_data="referral_menu")],
        [InlineKeyboardButton("🏆 لوحة المتصدرين", callback_data="leaderboard_menu")],
        [InlineKeyboardButton("💳 رصيدي وطلب السحب", callback_data="balance_menu")],
        [InlineKeyboardButton("💬 الدعم الفني", callback_data="support_menu")]
    ]
    
    if is_query:
        await safe_edit(update.callback_query, text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        try:
            await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        except Exception:
            pass
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    try:
        await query.answer()
    except Exception:
        pass
        
    user_id = query.from_user.id
    u = get_user(user_id)

    if u.get("is_banned"):
        try:
            await query.answer("❌ أنت محظور من استخدام البوت.", show_alert=True)
        except Exception:
            pass
        return

    if query.data == "verify_human":
        u["is_verified"] = True
        save_users()
        log_user_action(user_id, "تم تخطي اختبار التحقق بنجاح.")
        await show_main_menu_message(update, context, is_query=True)
        return

    # زر تحويل وسداد الطلب بنجاح وإغلاقه
    if query.data.startswith("mark_done_"):
        target_uid = query.data.replace("mark_done_", "")
        target_u = get_user(target_uid)
        
        target_u["has_pending_withdrawal"] = False
        target_u["pending_amount"] = 0.0
        save_users()
        
        current_text = query.message.text if query.message and query.message.text else "طلب سحب"
        updated_text = current_text + "\n\n🟢 **[تم التحويل وإغلاق الطلب بنجاح ✅]**"
        
        try:
            await query.edit_message_text(text=updated_text, parse_mode="Markdown", reply_markup=None)
        except Exception:
            try:
                await query.edit_message_text(text=updated_text, reply_markup=None)
            except Exception:
                pass
        
        try:
            proof_msg = (
                f"✅ **دفعة جديدة ناجحة عبر المنصة!**\n\n"
                f"👤 المستخدم: `...{target_uid[-4:]}` (مخفي للخصوصية)\n"
                f"💰 الحالة: **تم تحويل الأرباح بنجاح وإغلاق الطلب 🟢**\n\n"
                f"🤖 ابدأ بجمع أرباحك الآن عبر البوت وانضم لعائلة الرابحين!"
            )
            await context.bot.send_message(chat_id=PAYOUT_CHANNEL, text=proof_msg, parse_mode="Markdown")
        except Exception as e:
            print(f"❌ خطأ في إرسال إثبات السحب للقناة: {e}")
        
        log_user_action(target_uid, "تم تحويل وسداد طلب السحب وإغلاقه من قبل الإدارة ✅ ونشر الإثبات للقناة")
        return

    # زر رفض السحب واسترداد المبلغ لرصيد المستخدم تلقائياً
    if query.data.startswith("refund_user_"):
        target_uid = query.data.replace("refund_user_", "")
        target_u = get_user(target_uid)
        
        refund_amount = target_u.get("pending_amount", 0.0)
        if refund_amount <= 0:
            refund_amount = MIN_WITHDRAWAL
            
        target_u["balance"] += refund_amount
        target_u["has_pending_withdrawal"] = False
        target_u["pending_amount"] = 0.0
        save_users()
        
        current_text = query.message.text if query.message and query.message.text else "طلب سحب"
        updated_text = current_text + "\n\n❌ **[تم رفض الطلب وإرجاع المبلغ لرصيد المستخدم 🔄]**"
        
        try:
            await query.edit_message_text(text=updated_text, parse_mode="Markdown", reply_markup=None)
        except Exception:
            pass
            
        try:
            await context.bot.send_message(
                chat_id=int(target_uid),
                text="❌ **عذراً، تم رفض طلب سحب الأرباح الخاص بك من قبل الإدارة.**\n\nتم إرجاع المبلغ إلى رصيدك بالبوت بنجاح. يرجى التأكد من صحة عنوان المحفظة أو الـ UID والمحاولة مرة أخرى."
            )
        except Exception:
            pass
            
        log_user_action(target_uid, "تم رفض طلب السحب واسترداد الرصيد بنجاح بواسطة الإدارة.")
        return

    if query.data == "main_menu":
        u["waiting_for_wallet"] = False
        u["waiting_for_support_msg"] = False
        u["selected_crypto"] = ""
        u["selected_support"] = ""
        save_users()
        await show_main_menu_message(update, context, is_query=True)

    elif query.data == "profile_menu":
        u["waiting_for_wallet"] = False
        u["waiting_for_support_msg"] = False
        save_users()
        
        completed_count = len(u.get("completed_tasks", []))
        ref_count = u.get("referrals_count", 0)
        verified_status = "حساب موثق ✅" if u.get("is_verified") else "غير موثق ❌"
        
        text = (
            f"👤 **الملف الشخصي للمستخدم:**\n\n"
            f"🆔 الآيدي (ID): `{user_id}`\n"
            f"💵 الرصيد الحالي: `${u['balance']:.2f}`\n"
            f"📋 المهام المنجزة: `{completed_count}`\n"
            f"👥 عدد الإحالات: `{ref_count}`\n"
            f"🛡️ حالة الحساب: {verified_status}"
        )
        keyboard = [[InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data == "faq_menu":
        u["waiting_for_wallet"] = False
        u["waiting_for_support_msg"] = False
        save_users()
        
        text = (
            "❓ **الأسئلة الشائعة (FAQ):**\n\n"
            "**س: كيف يمكنني جمع الأرباح؟**\n"
            "ج: من خلال إنجاز المهام المتاحة، استلام المكافأة اليومية، ودعوة الأصدقاء عبر رابط الإحالة الخاص بك.\n\n"
            "**س: ما هو الحد الأدنى للسحب؟**\n"
            f"ج: الحد الأدنى للسحب حالياً هو `${MIN_WITHDRAWAL:.2f}`.\n\n"
            "**س: كيف أستلم أرباحي؟**\n"
            "ج: عند الوصول للحد الأدنى، أدخل عنوان محفظتك أو UID الخاص بك على منصة MEXC من قسم السحب.\n\n"
            "**س: كم يستغرق السحب للوصول؟**\n"
            "ج: تتم مراجعة وتحويل الطلبات يدوياً من قبل الإدارة في أقرب وقت ممكن."
        )
        keyboard = [[InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data == "support_menu":
        u["waiting_for_wallet"] = False
        u["waiting_for_support_msg"] = False
        u["selected_crypto"] = ""
        u["selected_support"] = ""
        save_users()
        
        text = (
            "💬 **قسم الدعم الفني والمساعدة:**\n\n"
            "يرجى اختيار القسم أو جهة الدعم التي تود مراسلتها:"
        )
        keyboard = [
            [InlineKeyboardButton("👨‍💻 دعم واحد", callback_data="support_1")],
            [InlineKeyboardButton("🛠️ دعم اثنين", callback_data="support_2")],
            [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
        ]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data in ["support_1", "support_2"]:
        u["waiting_for_support_msg"] = True
        u["selected_support"] = "دعم واحد" if query.data == "support_1" else "دعم اثنين"
        save_users()
        
        text = (
            f"💬 **أنت الآن تتواصل مع ({u['selected_support']}):**\n\n"
            "ماذا تريد أن ترسل له؟ اكتب رسالتك أو استفسارك الآن في الدردشة:"
        )
        keyboard = [[InlineKeyboardButton("🔙 رجوع لاقسام الدعم", callback_data="support_menu")]]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data.startswith("admin_reply_"):
        target_uid = query.data.replace("admin_reply_", "")
        admin_state["reply_target"] = target_uid
        try:
            await query.answer("اكتب رسالتك الآن لإرسالها للمستخدم.", show_alert=True)
        except Exception:
            pass
        
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"✍️ **وضع الرد مفعل:**\nاكتب رسالتك الآن في الدردشة لإرسالها حصراً إلى المستخدم `{target_uid}`:",
                parse_mode="Markdown"
            )
        except Exception:
            pass
        return

    elif query.data == "tasks_menu":
        u["waiting_for_wallet"] = False
        u["waiting_for_support_msg"] = False
        save_users()
        
        available_task = None
        for ch in tasks_pool:
            if ch["id"] not in u["completed_tasks"]:
                available_task = ch
                break

        if not available_task:
            text = "🎉 لقد أنهيت جميع المهام المتاحة نهائياً ولا توجد مهام جديدة حالياً!"
            keyboard = [
                [InlineKeyboardButton("💳 اطلب السحب الآن", callback_data="balance_menu")],
                [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
            ]
        else:
            completed_count = len(u["completed_tasks"])
            reward = available_task.get("reward", DEFAULT_REWARD)
            t_type_label = "انضمام لقناة/مجموعة" if available_task["type"] == "telegram" else "زيارة موقع (PTC)"
            
            text = (
                f"📌 **المهمة ({completed_count + 1} من {len(tasks_pool)}):**\n"
                f"• النوع: {t_type_label}\n"
                f"• العنوان: {available_task['name']}\n"
                f"• المكافأة: `${reward:.2f}`\n\n"
            )
            if available_task["type"] == "ptc":
                text += "⚠️ *ملاحظة:* اضغط على الرابط وتصفح الموقع لمدة 5 ثوانٍ على الأقل قبل الضغط على زر التحقق."
            
            keyboard = [
                [InlineKeyboardButton("🔗 رابط المهمة", url=available_task["link"])],
                [InlineKeyboardButton("✅ تحقق واستلم المكافأة", callback_data=f"verify_{available_task['id']}")],
                [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
            ]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data.startswith("verify_"):
        task_id = query.data.replace("verify_", "")
        target_task = next((ch for ch in tasks_pool if ch["id"] == task_id), None)
        
        if not target_task or task_id in u["completed_tasks"]:
            try:
                await query.answer("هذه المهمة غير صالحة أو تم إنجازها مسبقاً ولا يمكن تكرارها!", show_alert=True)
            except Exception:
                pass
            return

        is_success = False
        reward = target_task.get("reward", DEFAULT_REWARD)

        if target_task["type"] == "telegram":
            try:
                member = await context.bot.get_chat_member(chat_id=target_task["chat_id"], user_id=user_id)
                if member.status in ['member', 'administrator', 'creator']:
                    is_success = True
            except Exception:
                is_success = True  
        elif target_task["type"] == "ptc":
            active_ptc = u.get("active_ptc", {})
            click_time = active_ptc.get(task_id, 0)
            current_time = time.time()
            
            if click_time == 0:
                u.setdefault("active_ptc", {})[task_id] = current_time
                save_users()
                try:
                    await query.answer("⏳ يرجى زيارة الموقع وتصفحه لعدة ثوانٍ ثم اضغط تحقق مرة أخرى!", show_alert=True)
                except Exception:
                    pass
                return
            elif current_time - click_time < 4:
                try:
                    await query.answer("⚠️ الرجاء قضاء 5 ثوانٍ على الأقل في تصفح الموقع قبل التحقق!", show_alert=True)
                except Exception:
                    pass
                return
            else:
                is_success = True

        if is_success:
            u["completed_tasks"].append(task_id)
            u["balance"] += reward

            if u.get("referred_by") and not u.get("ref_reward_claimed"):
                referrer_id = str(u["referred_by"])
                if referrer_id in user_data:
                    user_data[referrer_id]["balance"] += REFERRAL_REWARD
                    user_data[referrer_id]["referrals_count"] = user_data[referrer_id].get("referrals_count", 0) + 1
                    log_user_action(referrer_id, f"ربح مكافأة إحالة بسبب انضمام المستخدم {user_id}")
                u["ref_reward_claimed"] = True

            save_users()
            log_user_action(user_id, f"أنجز المهمة ({target_task['name']}) وحصل على ${reward:.2f}")
            
            completed_count = len(u["completed_tasks"])
            text = (
                f"✅ **تم إنجاز المهمة بنجاح!**\n"
                f"تمت إضافة ${reward:.2f} لرصيدك.\n"
                f"📊 المهام المنجزة: {completed_count} / {len(tasks_pool)}\n\n"
                f"💵 رصيدك الحالي: ${u['balance']:.2f}"
            )
            keyboard = [
                [InlineKeyboardButton("➡️ الانتقال للمهمة التالية", callback_data="tasks_menu")],
                [InlineKeyboardButton("💳 فحص الرصيد والسحب", callback_data="balance_menu")]
            ]
        else:
            try:
                await query.answer("❌ يرجى الانضمام للمجموعة أولاً ثم اضغط على زر التحقق!", show_alert=True)
            except Exception:
                pass
            return
            
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data == "daily_bonus":
        today_str = date.today().isoformat()
        if u.get("last_daily_claim") == today_str:
            try:
                await query.answer("❌ لقد استلمت مكافأتك اليومية بالفعل! عُد غداً لاستلام المزيد.", show_alert=True)
            except Exception:
                pass
            return
        
        u["last_daily_claim"] = today_str
        u["balance"] += DAILY_BONUS
        save_users()
        log_user_action(user_id, f"استلم المكافأة اليومية بقيمة ${DAILY_BONUS:.2f}")

        text = (
            f"🎁 **مبروك! استلمت المكافأة اليومية بنجاح.**\n"
            f"تمت إضافة ${DAILY_BONUS:.2f} إلى رصيدك.\n\n"
            f"💵 رصيدك الحالي: ${u['balance']:.2f}"
        )
        keyboard = [[InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data == "referral_menu":
        bot_username = context.bot.username
        ref_link = f"https://t.me/{bot_username}?start=ref_{user_id}"
        ref_count = u.get("referrals_count", 0)

        text = (
            "👥 **نظام الإحالة ودعوة الأصدقاء:**\n\n"
            "شارك رابط الدعوة الخاص بك مع أصدقائك، واربح **$0.10** عن كل شخص ينضم وينهي مهمة واحدة على الأقل!\n\n"
            f"🔗 **رابطك الشخصي:**\n`{ref_link}`\n\n"
            f"📊 عدد الأصدقاء الذين دعيتهم: `{ref_count}`"
        )
        keyboard = [[InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data == "leaderboard_menu":
        sorted_users = sorted(user_data.items(), key=lambda x: x[1].get("balance", 0.0), reverse=True)[:10]
        
        text = "🏆 **لوحة المتصدرين (أعلى الأرصدة):**\n\n"
        for idx, (uid, data) in enumerate(sorted_users, 1):
            bal = data.get("balance", 0.0)
            text += f"{idx}. المستخدم `...{uid[-4:]}` ⟵ **${bal:.2f}**\n"
        
        keyboard = [[InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]]
        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data == "balance_menu":
        u["waiting_for_wallet"] = False
        u["waiting_for_support_msg"] = False
        save_users()
        
        # حماية: التحقق مما إذا كان لديه طلب سحب معلق بالفعل
        if u.get("has_pending_withdrawal"):
            text = (
                "💳 **تفاصيل الرصيد والسحب:**\n\n"
                "⚠️ **لديك طلب سحب معلق قيد المراجعة حالياً!**\n"
                "لا يمكنك تقديم طلب جديد حتى يتم مراجعة طلبك الحالي وتحويل الأرباح أو إلغاؤه من قبل الإدارة."
            )
            keyboard = [[InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]]
            await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))
            return

        completed_count = len(u["completed_tasks"])
        text = (
            "💳 **تفاصيل الرصيد والسحب اليدوي عبر MEXC:**\n\n"
            f"• رصيدك الحالي: ${u['balance']:.2f}\n"
            f"• الحد الأدنى للسحب: ${MIN_WITHDRAWAL:.2f}\n"
            f"• المهام المنجزة: {completed_count} / {len(tasks_pool)}\n\n"
        )
        
        if u["balance"] >= MIN_WITHDRAWAL:
            text += "✅ لقد وصلت للحد الأدنى! اختر عملة السحب المفضلة لديك من منصة MEXC:"
            keyboard = [
                [InlineKeyboardButton("💵 USDT (شبكة TRC20)", callback_data="withdraw_usdt")],
                [InlineKeyboardButton("💎 TON (شبكة TON)", callback_data="withdraw_ton")],
                [InlineKeyboardButton("🪙 LTC (Litecoin)", callback_data="withdraw_ltc")],
                [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
            ]
        else:
            needed = MIN_WITHDRAWAL - u["balance"]
            text += f"❌ ينقُصك ${needed:.2f} للوصول لحد السحب."
            keyboard = [
                [InlineKeyboardButton("📋 متابعة المهام", callback_data="tasks_menu")],
                [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
            ]

        await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data in ["withdraw_usdt", "withdraw_ton", "withdraw_ltc"]:
        if u.get("has_pending_withdrawal"):
            try:
                await query.answer("لديك طلب سحب معلق بالفعل!", show_alert=True)
            except Exception:
                pass
            return

        if u["balance"] >= MIN_WITHDRAWAL:
            u["waiting_for_wallet"] = True
            u["pending_amount"] = u["balance"]
            
            if query.data == "withdraw_usdt":
                u["selected_crypto"] = "USDT (TRC20)"
            elif query.data == "withdraw_ton":
                u["selected_crypto"] = "TON (Network)"
            elif query.data == "withdraw_ltc":
                u["selected_crypto"] = "LTC (Litecoin)"
                
            save_users()
            
            text = (
                f"📥 **طلب سحب: {u['selected_crypto']}**\n\n"
                "الرجاء إرسال **عنوان محفظتك** أو **رقم الـ UID** الخاص بك على منصة MEXC في رسالة هنا بالدردشة لإتمام الطلب.\n\n"
                "⚠️ **تنبيه هام جداً:**\n"
                "تأكد من صحة العنوان أو الـ UID بدقة تامة قبل الإرسال؛ **نحن غير مسؤولين نهائياً** عن أي ضياع للأموال في حال تم إدخال بيانات خاطئة أو عنوان غير صحيح!"
            )
            keyboard = [[InlineKeyboardButton("🔙 رجوع لاختيار العملة", callback_data="balance_menu")]]
            await safe_edit(query, text, reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            try:
                await query.answer("رصيدك أقل من الحد الأدنى للسحب!", show_alert=True)
            except Exception:
                pass
async def handle_user_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id == ADMIN_ID:
        if admin_state["reply_target"]:
            target_uid = admin_state["reply_target"]
            reply_text = update.message.text
            admin_state["reply_target"] = None
            
            try:
                await context.bot.send_message(
                    chat_id=int(target_uid),
                    text=f"💬 **رد من الإدارة:**\n\n{reply_text}"
                )
                log_user_action(target_uid, f"تلقى رد من الإدارة: {reply_text}")
                await update.message.reply_text(f"✅ تم إرسال الرد بنجاح إلى المستخدم `{target_uid}`.", parse_mode="Markdown")
            except Exception as e:
                await update.message.reply_text(f"❌ حدث خطأ أثناء إرسال الرد للمستخدم: {e}")
            return

    u = get_user(user_id)
    if u.get("is_banned") or not u.get("is_verified"):
        return

    # معالجة إرسال المحفظة أو الـ UID مع التحقق الأمني
    if u.get("waiting_for_wallet"):
        wallet_info = update.message.text.strip()
        crypto_type = u.get("selected_crypto", "USDT")
        
        # فحص صحة المدخلات عبر دالة التحقق الأمني
        if not validate_wallet_address(crypto_type, wallet_info):
            await update.message.reply_text(
                "❌ **العنوان غير صالح!**\n\n"
                "العنوان أو الـ UID الذي أدخلته لا يطابق الصيغة المطلوبة بدقة.\n"
                "يرجى التأكد من العنوان وإرساله مرة أخرى بشكل صحيح:"
            )
            return

        payout_amount = u["pending_amount"]
        
        # قفل الرصيد وتفعيل حالة الانتظار القصوى لمنع تكرار الطلبات
        u["balance"] = 0.0
        u["waiting_for_wallet"] = False
        u["has_pending_withdrawal"] = True
        save_users()
        
        log_user_action(user_id, f"طلب سحب بقيمة ${payout_amount:.2f} عبر {crypto_type} | المحفظة: {wallet_info}")
        
        await update.message.reply_text(
            "✅ **تم تسجيل طلب السحب بنجاح وتحويله للمراجعة!**\n\n"
            f"• العملة: {crypto_type}\n"
            "سيتم مراجعة الطلب وتحويل الأرباح قريباً إلى حسابك."
        )
        
        admin_msg = (
            f"📥 **طلب سحب جديد معلق (محمي):**\n\n"
            f"👤 صاحب الطلب: `{user_id}`\n"
            f"💵 المبلغ: `${payout_amount:.2f}`\n"
            f"🪙 العملة: `{crypto_type}`\n"
            f"📌 المحفظة/الـ UID:\n`{wallet_info}`"
        )
        
        # أزرار الإدارة: تحويل وإغلاق، أو رفض مع استرداد المبلغ فوراً
        admin_keyboard = [
            [
                InlineKeyboardButton("✅ تم التحويل (إغلاق)", callback_data=f"mark_done_{user_id}"),
                InlineKeyboardButton("❌ رفض وإرجاع الرصيد", callback_data=f"refund_user_{user_id}")
            ]
        ]
        
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID, 
                text=admin_msg, 
                parse_mode="Markdown", 
                reply_markup=InlineKeyboardMarkup(admin_keyboard)
            )
        except Exception as e:
            print(f"❌ خطأ في إرسال إشعار السحب للإدارة: {e}")

    elif u.get("waiting_for_support_msg"):
        support_type = u.get("selected_support", "الدعم الفني")
        msg_text = update.message.text
        
        u["waiting_for_support_msg"] = False
        u["selected_support"] = ""
        save_users()
        
        log_user_action(user_id, f"أرسل رسالة إلى ({support_type}): {msg_text}")
        
        await update.message.reply_text(
            "✅ **تم إرسال رسالتك إلى الدعم بنجاح!**\n\n"
            f"• القسم: {support_type}\n"
            "تم إرسال استفسارك للإدارة، وسيتم الرد عليك قريباً."
        )
        
        admin_msg = (
            f"💬 **رسالة دعم فني جديدة:**\n\n"
            f"👤 صاحب الرسالة: `{user_id}`\n"
            f"🏷️ القسم: `{support_type}`\n"
            f"📝 النص:\n`{msg_text}`"
        )
        
        admin_keyboard = [
            [InlineKeyboardButton("💬 رد على المستخدم", callback_data=f"admin_reply_{user_id}")]
        ]
        
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=admin_msg,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(admin_keyboard)
            )
        except Exception as e:
            print(f"❌ خطأ في إرسال رسالة الدعم للإدارة: {e}")

def main():
    application = ApplicationBuilder().token(TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("id", get_my_id))
    application.add_handler(CommandHandler("stats", admin_stats))
    application.add_handler(CommandHandler("broadcast", admin_broadcast))
    application.add_handler(CommandHandler("ban", admin_ban))
    application.add_handler(CommandHandler("unban", admin_unban))
    application.add_handler(CommandHandler("addbal", admin_add_balance))
    application.add_handler(CommandHandler("subbal", admin_sub_balance))
    application.add_handler(CommandHandler("addtask", admin_add_task))
    application.add_handler(CommandHandler("newtask", admin_new_task_exec))
    application.add_handler(CommandHandler("deltask", admin_del_task))
    application.add_handler(CommandHandler("userhistory", admin_user_history))
    application.add_handler(CommandHandler("adminhelp", admin_help_command))
    
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_user_messages))
    
if __name__ == '__main__':
    # تشغيل فلاسك في الخلفية
    t = threading.Thread(target=run_flask)
    t.start()
    
    # تشغيل البوت الخاص بك هنا (مثل application.run_polling())
    application.run_polling()
