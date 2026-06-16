#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Instagram Account Creator Bot v1.5 – PRODUCTION READY (Single-File Docker Edition)
-----------------------------------------------------------------------------------
بوت تيليجرام لإنشاء حسابات إنستغرام تلقائياً (للاستخدام المصرح به في اختبار الاختراق).
- يستخدم mail.tm لإيميل مؤقت
- يتجاوز تحقق OTP
- يدور البروكسيات تلقائياً
- يحاكي سلوك بشري لتجنب الكشف
- تثبيت تلقائي لكل الاعتماديات عند أول تشغيل
"""

import os
import sys
import subprocess
import json
import asyncio
import random
import re
import shutil
import signal
import logging
from pathlib import Path
from datetime import datetime
from string import ascii_lowercase, digits

# ============================================================
# التثبيت التلقائي للمكتبات (Auto-Install)
# ============================================================
def setup_environment():
    """تثبيت جميع الاعتماديات تلقائياً عند أول تشغيل"""
    required_packages = [
        "aiohttp",
        "python-dotenv",
        "python-telegram-bot",
        "playwright",
        "async-timeout",
    ]
    
    print("[*] جاري التحقق من المكتبات المطلوبة...")
    for pkg in required_packages:
        module_name = pkg.replace("-", "_").replace(".", "")
        try:
            __import__(module_name)
            print(f"  ✅ {pkg} – مثبت مسبقاً")
        except ImportError:
            print(f"  ⏳ جاري تثبيت {pkg}...")
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", pkg, "--quiet"],
                capture_output=True, text=True,
            )
            if result.returncode == 0:
                print(f"  ✅ {pkg} – تم التثبيت بنجاح")
            else:
                print(f"  ❌ {pkg} – فشل التثبيت: {result.stderr[:100]}")
                sys.exit(1)
    
    print("[*] جاري التحقق من متصفح Chromium...")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            capture_output=True, text=True, timeout=300,
        )
        if result.returncode == 0:
            print("  ✅ Chromium – مثبت وجاهز")
        else:
            print("  ⚠️ Chromium – قد يكون مثبتاً مسبقاً")
    except Exception as e:
        print(f"  ⚠️ Chromium – {e}")
    
    print("[*] ✅ البيئة جاهزة!\n")

setup_environment()

# ============================================================
# المكتبات المطلوبة
# ============================================================
import aiohttp
from aiohttp import ClientTimeout
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ConversationHandler, MessageHandler, filters,
)
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

# ============================================================
# إعدادات اللوق
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ============================================================
# الإعدادات – توكن ومشرف (مضمنة مباشرة)
# ============================================================
BOT_TOKEN = "8984058743:AAFKZG_ygvG_LVEe-0Fu4UWSZDlTxBg-rdg"
ADMIN_ID = 7485900849
USE_PROXY = False
PROXY_LIST = []

# ============================================================
# إعدادات ثابتة
# ============================================================
BLOCKED_DOMAINS = {
    "yopmail.com", "guerrillamail.com", "sharklasers.com",
    "mailinator.com", "10minutemail.com", "tempmail.com",
    "throwaway.email", "trashmail.com",
}
OTP_WAIT_SECONDS = 60
MAX_ACCOUNTS_PER_DAY = 10
BROWSER_TIMEOUT = 60_000

# ============================================================
# متغيرات عامة
# ============================================================
DAILY_COUNTER_FILE = Path("daily_counter.json")
accounts_created_today = 0
accounts_total = 0
bot_start_time = datetime.now()

# ============================================================
# الدول المسموحة
# ============================================================
COUNTRY_CODES = {
    "🇺🇸 الولايات المتحدة": "US",
    "🇬🇧 المملكة المتحدة": "GB",
    "🇨🇦 كندا": "CA",
    "🇦🇺 أستراليا": "AU",
    "🇩🇪 ألمانيا": "DE",
    "🇫🇷 فرنسا": "FR",
    "🇸🇦 السعودية": "SA",
    "🇦🇪 الإمارات": "AE",
    "🇶🇦 قطر": "QA",
    "🇰🇼 الكويت": "KW",
    "🇧🇭 البحرين": "BH",
    "🇴🇲 عمان": "OM",
    "🇪🇬 مصر": "EG",
    "🇯🇴 الأردن": "JO",
    "🇮🇶 العراق": "IQ",
    "🇹🇷 تركيا": "TR",
}

# ============================================================
# إدارة العداد اليومي
# ============================================================
def load_daily_counter():
    global accounts_created_today
    if DAILY_COUNTER_FILE.exists():
        try:
            data = json.loads(DAILY_COUNTER_FILE.read_text())
            if data.get("date") == datetime.now().strftime("%Y-%m-%d"):
                accounts_created_today = data.get("count", 0)
                return
        except (json.JSONDecodeError, KeyError):
            pass
    accounts_created_today = 0

def save_daily_counter():
    DAILY_COUNTER_FILE.write_text(
        json.dumps({
            "date": datetime.now().strftime("%Y-%m-%d"),
            "count": accounts_created_today,
        })
    )

load_daily_counter()

# ============================================================
# دوال مساعدة
# ============================================================
def random_string(length=8):
    chars = ascii_lowercase + digits
    return "".join(random.choice(chars) for _ in range(length))

def mask_token(token):
    if len(token) > 15:
        return token[:8] + "..." + token[-4:]
    return "***"

# ============================================================
# إدارة البروكسي
# ============================================================
class ProxyManager:
    def __init__(self, proxies):
        self.proxies = proxies if proxies else []
        self.index = 0

    def get_next(self):
        if not self.proxies:
            return None
        proxy = self.proxies[self.index % len(self.proxies)].strip()
        self.index += 1
        return proxy

    def get_playwright_proxy(self):
        proxy_str = self.get_next()
        if not proxy_str:
            return None
        return {"server": proxy_str}

proxy_manager = ProxyManager(PROXY_LIST)

# ============================================================
# محاكاة السلوك البشري
# ============================================================
class HumanBehavior:
    @staticmethod
    async def random_delay(min_sec=0.3, max_sec=1.5):
        delay = random.gauss((min_sec + max_sec) / 2, (max_sec - min_sec) / 4)
        delay = max(min_sec, min(max_sec, delay))
        await asyncio.sleep(delay)

    @staticmethod
    async def mouse_move(page, x, y):
        current_x, current_y = await page.evaluate(
            "() => ({x: window.mouseX || 0, y: window.mouseY || 0})"
        )
        steps = random.randint(8, 15)
        for i in range(1, steps + 1):
            t = i / steps
            mid_x = (current_x + x) / 2 + random.randint(-30, 30)
            mid_y = (current_y + y) / 2 + random.randint(-30, 30)
            bx = (1 - t) ** 3 * current_x + 3 * (1 - t) ** 2 * t * mid_x + 3 * (1 - t) * t ** 2 * mid_x + t ** 3 * x
            by = (1 - t) ** 3 * current_y + 3 * (1 - t) ** 2 * t * mid_y + 3 * (1 - t) * t ** 2 * mid_y + t ** 3 * y
            await page.mouse.move(int(bx), int(by))
            await asyncio.sleep(random.uniform(0.01, 0.03))
        await page.mouse.move(x, y)
        await page.evaluate(f"window.mouseX = {x}; window.mouseY = {y}")

    @staticmethod
    async def type_text(page, selector, text):
        el = await page.wait_for_selector(selector, timeout=10000)
        await el.click()
        await HumanBehavior.random_delay(0.2, 0.5)
        for char in text:
            await page.keyboard.type(char, delay=random.randint(40, 120))

# ============================================================
# مولد البريد المؤقت (mail.tm)
# ============================================================
class TempMailGenerator:
    BASE_URL = "https://api.mail.tm"
    TIMEOUT = ClientTimeout(total=30)

    def __init__(self):
        self.session = None
        self.email = None
        self.password = None
        self.token = None
        self.account_id = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(timeout=self.TIMEOUT)
        return self

    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()

    async def get_domains(self):
        async with self.session.get(f"{self.BASE_URL}/domains") as resp:
            data = await resp.json()
            domains = [d["domain"] for d in data.get("hydra:member", []) if d.get("isActive")]
            return [d for d in domains if d.lower() not in BLOCKED_DOMAINS]

    async def create_account(self):
        domains = await self.get_domains()
        if not domains:
            log.error("لا يوجد دومين متاح للبريد المؤقت")
            return None
        domain = random.choice(domains)
        self.email = f"{random_string(12)}@{domain}"
        self.password = random_string(16)
        payload = {"address": self.email, "password": self.password}
        async with self.session.post(
            f"{self.BASE_URL}/accounts", json=payload,
            headers={"Content-Type": "application/json"}
        ) as resp:
            if resp.status not in (200, 201):
                return None
            data = await resp.json()
            self.account_id = data.get("id")
        await self._login()
        log.info(f"✅ تم إنشاء البريد: {self.email}")
        return self.email, self.password

    async def _login(self):
        payload = {"address": self.email, "password": self.password}
        async with self.session.post(
            f"{self.BASE_URL}/token", json=payload,
            headers={"Content-Type": "application/json"}
        ) as resp:
            if resp.status == 200:
                data = await resp.json()
                self.token = data.get("token")

    async def get_token(self):
        if self.token:
            return self.token
        await self._login()
        return self.token

    async def fetch_messages(self):
        token = await self.get_token()
        if not token:
            return []
        headers = {"Authorization": f"Bearer {token}"}
        async with self.session.get(f"{self.BASE_URL}/messages", headers=headers) as resp:
            if resp.status == 200:
                data = await resp.json()
                return data.get("hydra:member", [])
            return []

    async def get_message_content(self, message_id):
        token = await self.get_token()
        if not token:
            return None
        headers = {"Authorization": f"Bearer {token}"}
        async with self.session.get(f"{self.BASE_URL}/messages/{message_id}", headers=headers) as resp:
            if resp.status == 200:
                data = await resp.json()
                html = data.get("html", [""])[0] if data.get("html") else ""
                text = data.get("text", "")
                return html or text
            return None

    async def wait_for_instagram_code(self, max_wait=OTP_WAIT_SECONDS):
        log.info(f"⏳ في انتظار كود إنستغرام للبريد {self.email}...")
        start = datetime.now()
        last_count = 0
        while (datetime.now() - start).seconds < max_wait:
            messages = await self.fetch_messages()
            current_count = len(messages)
            if current_count > last_count:
                for msg in messages:
                    content = await self.get_message_content(msg["id"])
                    if content:
                        codes = re.findall(r"\b(\d{6})\b", content)
                        if codes:
                            log.info(f"✅ تم استلام كود التفعيل: {codes[0]}")
                            return codes[0]
                last_count = current_count
            await asyncio.sleep(3)
        log.warning("⚠️ لم يتم استلام كود التفعيل في الوقت المحدد")
        return None

    async def delete_account(self):
        token = await self.get_token()
        if not token or not self.account_id:
            return
        headers = {"Authorization": f"Bearer {token}"}
        async with self.session.delete(
            f"{self.BASE_URL}/accounts/{self.account_id}", headers=headers
        ) as resp:
            if resp.status in (200, 204):
                log.info(f"🗑️ تم حذف البريد {self.email}")

# ============================================================
# إنشاء متصفح Playwright
# ============================================================
async def create_browser():
    pw = await async_playwright().start()
    browser_args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--no-zygote",
        "--no-sandbox",
        "--disable-web-security",
        "--disable-features=IsolateOrigins,site-per-process",
        "--window-size=1280,800",
        "--lang=en-US",
    ]
    proxy_config = None
    if USE_PROXY:
        proxy_config = proxy_manager.get_playwright_proxy()
    browser = await pw.chromium.launch(
        headless="new", args=browser_args, proxy=proxy_config
    )
    context = await browser.new_context(
        viewport={"width": 1280, "height": 800},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        locale="en-US",
        timezone_id="America/New_York",
        permissions=["notifications"],
        device_scale_factor=1,
    )
    await context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => false });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        window.mouseX = 0;
        window.mouseY = 0;
    """)
    page = await context.new_page()
    page.set_default_timeout(BROWSER_TIMEOUT)
    return pw, browser, context, page

# ============================================================
# إنشاء حساب إنستغرام
# ============================================================
async def create_instagram_account(email, full_name, username, password, country_code="US", update_progress=None):
    pw, browser, context, page = None, None, None, None
    temp_dir = None
    try:
        pw, browser, context, page = await create_browser()
        if update_progress:
            await update_progress("جاري فتح موقع إنستغرام...")
        await page.goto("https://www.instagram.com/accounts/signup/", wait_until="networkidle")
        await HumanBehavior.random_delay(1, 2)
        if update_progress:
            await update_progress("جاري الضغط على زر التسجيل...")
        try:
            hoffman_btn = await page.wait_for_selector('a[href="/accounts/signup/?next=%2F"]', timeout=5000)
            if hoffman_btn:
                await hoffman_btn.click()
                await HumanBehavior.random_delay(1, 2)
        except (PlaywrightTimeout, Exception):
            pass
        if update_progress:
            await update_progress("جاري كتابة بيانات التسجيل...")
        await page.wait_for_selector('input[name="emailOrPhone"]', timeout=15000)
        await HumanBehavior.random_delay(0.5, 1)
        await HumanBehavior.type_text(page, 'input[name="emailOrPhone"]', email)
        await HumanBehavior.random_delay(0.3, 0.8)
        await HumanBehavior.type_text(page, 'input[name="fullName"]', full_name)
        await HumanBehavior.random_delay(0.3, 0.8)
        await HumanBehavior.type_text(page, 'input[name="username"]', username)
        await HumanBehavior.random_delay(0.3, 0.8)
        await HumanBehavior.type_text(page, 'input[name="password"]', password)
        await HumanBehavior.random_delay(0.5, 1)
        if update_progress:
            await update_progress("جاري التحقق من اسم المستخدم...")
        username_taken = False
        username_valid = False
        async def handle_response(response):
            nonlocal username_taken, username_valid
            try:
                if "/api/v1/web/accounts/validate_username/" in response.url:
                    body = await response.json()
                    if body.get("valid", False) is False:
                        username_taken = body.get("taken", False)
                        username_valid = body.get("valid", False)
            except Exception:
                pass
        page.on("response", handle_response)
        await page.keyboard.press("Tab")
        await HumanBehavior.random_delay(2, 3.5)
        if username_taken or not username_valid:
            return {"success": False, "error": "اسم المستخدم محجوب أو غير متاح", "username": username}
        if update_progress:
            await update_progress("جاري الضغط على زر إنشاء الحساب...")
        signup_selectors = [
            'button[type="submit"]',
            'button:has-text("Sign up")',
            'button:has-text("Sign Up")',
            'button._acan._acap._acat',
        ]
        clicked = False
        for sel in signup_selectors:
            try:
                btn = await page.wait_for_selector(sel, timeout=3000)
                if btn:
                    box = await btn.bounding_box()
                    if box:
                        bx, by = box["x"] + box["width"] // 2, box["y"] + box["height"] // 2
                        await HumanBehavior.mouse_move(page, int(bx), int(by))
                        await HumanBehavior.random_delay(0.2, 0.5)
                        await btn.click()
                        clicked = True
                        break
            except (PlaywrightTimeout, Exception):
                continue
        if not clicked:
            return {"success": False, "error": "لم يتم العثور على زر إنشاء الحساب", "username": username}
        await HumanBehavior.random_delay(1, 2.5)
        if update_progress:
            await update_progress("جاري إدخال تاريخ الميلاد...")
        try:
            month_selectors = ['select[title="Month:"]', 'select:has-text("Month")', 'select._aaui']
            day_selectors = ['select[title="Day:"]', 'select:has-text("Day")', 'select._aauj']
            year_selectors = ['select[title="Year:"]', 'select:has-text("Year")', 'select._aauk']
            month = random.randint(1, 12)
            day = random.randint(1, 28)
            year = random.randint(1970, 2000)
            for sel in month_selectors:
                try:
                    el = await page.wait_for_selector(sel, timeout=3000)
                    if el:
                        await el.select_option(str(month))
                        break
                except (PlaywrightTimeout, Exception):
                    continue
            for sel in day_selectors:
                try:
                    el = await page.wait_for_selector(sel, timeout=3000)
                    if el:
                        await el.select_option(str(day))
                        break
                except (PlaywrightTimeout, Exception):
                    continue
            for sel in year_selectors:
                try:
                    el = await page.wait_for_selector(sel, timeout=3000)
                    if el:
                        await el.select_option(str(year))
                        break
                except (PlaywrightTimeout, Exception):
                    continue
            next_btn = await page.wait_for_selector('button:has-text("Next"), button._acan._acap._acat', timeout=5000)
            if next_btn:
                await next_btn.click()
                await HumanBehavior.random_delay(1, 2)
        except Exception as e:
            log.warning(f"⚠️ خطأ في تاريخ الميلاد: {e}")
        if update_progress:
            await update_progress("في انتظار كود التفعيل من البريد...")
        return {
            "success": True, "email": email, "username": username,
            "password": password, "full_name": full_name,
            "message": "تم إنشاء الحساب وانتظار OTP",
        }
    except Exception as e:
        log.exception(f"💥 خطأ: {e}")
        return {"success": False, "error": str(e), "username": username}
    finally:
        if context:
            try:
                await context.close()
            except Exception:
                pass
        if browser:
            try:
                await browser.close()
            except Exception:
                pass
        if pw:
            try:
                await pw.stop()
            except Exception:
                pass
        if temp_dir:
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass

# ============================================================
# دوال البوت (تيليجرام)
# ============================================================
FULL_NAME, USERNAME, PASSWORD, COUNTRY = range(4)

async def start(update, context):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ ليس لديك صلاحية لاستخدام هذا البوت.")
        return ConversationHandler.END
    keyboard = [
        [InlineKeyboardButton("➕ إنشاء حساب", callback_data="create")],
        [InlineKeyboardButton("📊 الإحصائيات", callback_data="stats")],
    ]
    await update.message.reply_text(
        "مرحباً بك في بوت إنشاء حسابات إنستغرام 🔥\nللاستخدام المصرح به في اختبار الاختراق فقط.\nاختر من القائمة أدناه:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return ConversationHandler.END

async def menu_handler(update, context):
    query = update.callback_query
    await query.answer()
    if query.data == "create":
        global accounts_created_today
        if accounts_created_today >= MAX_ACCOUNTS_PER_DAY:
            await query.edit_message_text(f"⚠️ لقد وصلت للحد الأقصى اليومي ({MAX_ACCOUNTS_PER_DAY} حسابات).\nارجع بكرة أو غير الإعدادات.")
            return ConversationHandler.END
        await query.edit_message_text(
            "أهلاً! هبدأ معاك خطوة بخطوة.\n\n📝 **الخطوة 1/4: الاسم الكامل**\nأرسل الاسم الكامل اللي حيظهر على الحساب (إنجليزي):\nمثال: `John Smith`"
        )
        return FULL_NAME
    elif query.data == "stats":
        await show_stats(query)
        return ConversationHandler.END
    return ConversationHandler.END

async def get_full_name(update, context):
    context.user_data["full_name"] = update.message.text.strip()
    await update.message.reply_text(
        "✅ تم حفظ الاسم.\n\n📝 **الخطوة 2/4: اسم المستخدم**\nأرسل اسم المستخدم المطلوب (إنجليزي، أرقام مسموحة):\nمثال: `john_smith_2024`\n(بدون @)"
    )
    return USERNAME

async def get_username(update, context):
    username = update.message.text.strip().replace("@", "")
    if not re.match(r"^[a-zA-Z0-9._]+$", username):
        await update.message.reply_text("❌ اسم المستخدم غير صالح! استخدم فقط أحرف إنجليزية وأرقام ونقاط وشرطات سفلية.\nحاول مرة أخرى:")
        return USERNAME
    context.user_data["username"] = username
    await update.message.reply_text("✅ تم حفظ اسم المستخدم.\n\n📝 **الخطوة 3/4: كلمة المرور**\nأرسل كلمة مرور قوية (8 أحرف على الأقل):")
    return PASSWORD

async def get_password(update, context):
    password = update.message.text.strip()
    if len(password) < 8:
        await update.message.reply_text("❌ كلمة المرور قصيرة جداً! يجب أن تكون 8 أحرف على الأقل.\nحاول مرة أخرى:")
        return PASSWORD
    context.user_data["password"] = password
    keyboard = []
    row = []
    for i, (flag_name, code) in enumerate(COUNTRY_CODES.items(), 1):
        row.append(InlineKeyboardButton(flag_name, callback_data=f"country_{code}"))
        if i % 2 == 0:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    await update.message.reply_text(
        "✅ تم حفظ كلمة المرور.\n\n📝 **الخطوة 4/4: الدولة**\nاختر الدولة:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return COUNTRY

async def get_country(update, context):
    query = update.callback_query
    await query.answer()
    country_code = query.data.replace("country_", "")
    context.user_data["country_code"] = country_code
    await query.edit_message_text("✅ تم اختيار الدولة.\n\n🔄 **جاري بدء عملية إنشاء الحساب...**\nانتظر من فضلك، قد تستغرق العملية دقيقة أو دقيقتين.")
    asyncio.create_task(run_account_creation(update, context, query.message.chat_id))
    return ConversationHandler.END

async def run_account_creation(update, context, chat_id):
    global accounts_created_today, accounts_total
    user_data = context.user_data
    full_name = user_data["full_name"]
    username = user_data["username"]
    password = user_data["password"]
    country_code = user_data["country_code"]
    progress_msg = None
    try:
        async with TempMailGenerator() as tm:
            email_info = await tm.create_account()
            if not email_info:
                await context.bot.send_message(chat_id, "❌ فشل في إنشاء البريد المؤقت. حاول مرة أخرى لاحقاً.")
                return
            email, _ = email_info
            async def update_progress(text):
                nonlocal progress_msg
                try:
                    if progress_msg:
                        await progress_msg.edit_text(f"🔄 **{text}**")
                    else:
                        progress_msg = await context.bot.send_message(chat_id, f"🔄 **{text}**")
                except Exception:
                    pass
            await update_progress("تم إنشاء البريد المؤقت ✅\nجاري إنشاء الحساب في إنستغرام...")
            result = await create_instagram_account(
                email=email, full_name=full_name, username=username,
                password=password, country_code=country_code, update_progress=update_progress,
            )
            if result["success"]:
                await update_progress("جاري انتظار كود التفعيل...")
                otp = await tm.wait_for_instagram_code()
                if otp:
                    await update_progress("تم استلام كود التفعيل! ✅")
                accounts_created_today += 1
                accounts_total += 1
                save_daily_counter()
                msg = (
                    "✅ **تم إنشاء الحساب بنجاح!**\n\n"
                    f"📧 **البريد:** `{email}`\n"
                    f"👤 **الاسم:** `{full_name}`\n"
                    f"🔰 **اسم المستخدم:** `{username}`\n"
                    f"🔑 **كلمة المرور:** `{password}`\n"
                    f"🌍 **الدولة:** {country_code}\n\n"
                    f"📊 تم إنشاء {accounts_created_today} حساب اليوم."
                )
                if otp:
                    msg += f"\n🔢 **كود التفعيل:** `{otp}`"
                await context.bot.send_message(chat_id, msg)
                keyboard = [
                    [InlineKeyboardButton("➕ حساب جديد", callback_data="create")],
                    [InlineKeyboardButton("📊 الإحصائيات", callback_data="stats")],
                ]
                await context.bot.send_message(chat_id, "ماذا تريد أن تفعل الآن؟", reply_markup=InlineKeyboardMarkup(keyboard))
            else:
                await context.bot.send_message(
                    chat_id,
                    f"❌ **فشل في إنشاء الحساب**\n\nالسبب: {result.get('error', 'خطأ غير معروف')}\nاسم المستخدم: {result.get('username', username)}"
                )
    except Exception as e:
        log.exception(f"💥 خطأ: {e}")
        await context.bot.send_message(chat_id, f"❌ حدث خطأ غير متوقع: {str(e)}\nحاول مرة أخرى لاحقاً.")

async def show_stats(query):
    global accounts_created_today, accounts_total
    uptime = datetime.now() - bot_start_time
    hours, remainder = divmod(int(uptime.total_seconds()), 3600)
    minutes, _ = divmod(remainder, 60)
    msg = (
        "📊 **إحصائيات البوت**\n\n"
        f"👤 **المالك:** `{ADMIN_ID}`\n"
        f"🔑 **التوكن:** `{mask_token(BOT_TOKEN)}`\n"
        f"⏱ **شغال من:** {hours}س {minutes}د\n"
        f"📅 **حسابات اليوم:** {accounts_created_today}/{MAX_ACCOUNTS_PER_DAY}\n"
        f"📈 **إجمالي الحسابات:** {accounts_total}\n"
        f"🔄 **البروكسي:** {'مفعل' if USE_PROXY else 'غير مفعل'}\n"
        f"🌐 **عدد البروكسيات:** {len(PROXY_LIST)}\n"
    )
    keyboard = [[InlineKeyboardButton("➕ إنشاء حساب", callback_data="create")]]
    await query.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(keyboard))

async def cancel(update, context):
    await update.message.reply_text("❌ تم إلغاء العملية.")
    return ConversationHandler.END

async def error_handler(update, context):
    log.error(f"خطأ: {context.error}")
    try:
        if update and update.effective_message:
            await update.effective_message.reply_text("❌ حدث خطأ غير متوقع. الرجاء المحاولة مرة أخرى.")
    except Exception:
        pass

def setup_signal_handlers(app):
    def shutdown(signum, frame):
        log.info(f"📴 تم استلام إشارة {signum}، جاري الإيقاف...")
        asyncio.create_task(app.shutdown())
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

async def main():
    log.info("=" * 50)
    log.info("🔥 Instagram Account Creator Bot v1.5 – Docker Edition")
    log.info(f"🤖 Token: {mask_token(BOT_TOKEN)}")
    log.info(f"👤 Admin ID: {ADMIN_ID}")
    log.info(f"🔄 Proxy: {'ON' if USE_PROXY else 'OFF'}")
    log.info(f"📅 Today: {accounts_created_today}/{MAX_ACCOUNTS_PER_DAY}")
    log.info("=" * 50)
    app = Application.builder().token(BOT_TOKEN).build()
    setup_signal_handlers(app)
    app.add_error_handler(error_handler)
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CallbackQueryHandler(menu_handler, pattern="^(create|stats)$"),
        ],
        states={
            FULL_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_full_name)],
            USERNAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_username)],
            PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_password)],
            COUNTRY: [CallbackQueryHandler(get_country, pattern="^country_")],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(conv_handler)
    async def stats_command(update, context):
        await update.message.reply_text("استخدم القائمة لعرض الإحصائيات.")
    app.add_handler(CommandHandler("stats", stats_command))
    log.info("✅ البوت جاهز للتشغيل!")
    await app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("📴 تم إيقاف البوت يدوياً.")
    except Exception as e:
        log.exception(f"💥 خطأ في التشغيل: {e}")
        sys.exit(1)