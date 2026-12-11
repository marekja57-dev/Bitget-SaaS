import gc
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import streamlit as st

try:
    import ccxt
except ImportError:
    ccxt = None

st.set_page_config(page_title="Bitget-SaaS Futures", page_icon="📈", layout="wide")

APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("BITGET_SAAS_DB", str(APP_DIR / "bitget_saas.db")))
LOG_PATH = APP_DIR / "trading.log"

logging.basicConfig(
    filename=str(LOG_PATH),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

STRIPE_CHECKOUT_FALLBACK = "https://buy.stripe.com/8x2dRa4CbdaXfSAf6V3oA03"
ADMIN_EMAILS = {"marekja57@wp.pl", "admin@bot-bitget.pl"}

TF_OPTIONS = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "1d"]
MIN_ORDER_NOTIONAL_USDT = 10.0

DEFAULT_TF_SETTINGS = {
    "1m": {"ema_fast": 9, "ema_slow": 21, "adx_threshold": 20.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 25.0, "rsi_max": 75.0},
    "3m": {"ema_fast": 9, "ema_slow": 21, "adx_threshold": 20.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 25.0, "rsi_max": 75.0},
    "5m": {"ema_fast": 9, "ema_slow": 21, "adx_threshold": 20.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 25.0, "rsi_max": 75.0},
    "15m": {"ema_fast": 9, "ema_slow": 21, "adx_threshold": 20.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 25.0, "rsi_max": 75.0},
    "30m": {"ema_fast": 9, "ema_slow": 21, "adx_threshold": 20.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 25.0, "rsi_max": 75.0},
    "1h": {"ema_fast": 12, "ema_slow": 26, "adx_threshold": 20.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 30.0, "rsi_max": 70.0},
    "2h": {"ema_fast": 12, "ema_slow": 26, "adx_threshold": 18.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 30.0, "rsi_max": 70.0},
    "4h": {"ema_fast": 9, "ema_slow": 21, "adx_threshold": 18.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 30.0, "rsi_max": 70.0},
    "1d": {"ema_fast": 20, "ema_slow": 50, "adx_threshold": 15.0, "rsi_period": 14, "rsi_long_min": 45.0, "rsi_long_max": 75.0, "rsi_short_min": 25.0, "rsi_short_max": 55.0, "rsi_min": 30.0, "rsi_max": 70.0},
}

DEFAULTS = {
    "exchange": "bitget",
    "market_type": "swap",
    "candle_limit": 150,
    "refresh_seconds": 30,
    "risk_usdt": 10.0,
    "max_positions": 3,
    "max_leverage": 10,
    "sl_roe": 20.0,
    "tp_roe": 40.0,
    "enable_roe": True,
    "close_on_neutral": True,
    "timeframes": ["4h", "1d"],
    "tf_settings": DEFAULT_TF_SETTINGS,
    "auto_refresh": True,
    "auto_trade": False,
    "paper_mode": True,
    "max_notional_usdt": 200.0,
    "cooldown_seconds": 600,
    "allow_short": True,
    "allow_long": True,
    "scan_limit_count": 10,
    "lang": "pl",
}

I18N = {
    "pl": {
        "brand_sub": "Autonomiczny System Transakcyjny",
        "welcome": "Witaj",
        "nav_label": "NAWIGACJA",
        "page_scanner": "Automatyczny Skaner i Auto-Handel",
        "page_strategy": "Ustawienia Strategii",
        "page_api": "Połączenie API",
        "page_logs": "Dziennik",
        "page_guide": "Regulamin i Instrukcja",
        "page_admin": "Panel Administratora",
        "admin_full_access": "Administrator - pełny dostęp",
        "sub_active": "Subskrypcja aktywna",
        "sub_unpaid": "Subskrypcja nieopłacona",
        "pay_sub": "OPŁAĆ SUBSKRYPCJĘ (49 PLN)",
        "pay_note": "Po płatności administrator potwierdza transakcję.",
        "logout": "Wyloguj",
        "clear_cache": "Wyczyść cache danych",
        "cache_cleared": "Cache wyczyszczony. Odśwież stronę.",
        "login_tab": "Zaloguj się",
        "reg_tab": "Załóż konto i subskrypcję",
        "login_user": "Nazwa użytkownika / e-mail",
        "login_pass": "Hasło",
        "login_btn": "ZALOGUJ SIĘ",
        "login_err": "Nieprawidłowy login lub hasło.",
        "reg_title": "Rejestracja - 49 PLN / miesiąc",
        "reg_user": "Nazwa użytkownika",
        "reg_email": "Adres e-mail",
        "reg_pass": "Hasło",
        "reg_plan": "Subskrypcja",
        "reg_btn": "ZAREJESTRUJ SIĘ",
        "reg_missing": "Uzupełnij login, e-mail i hasło.",
        "reg_bad_email": "Podaj prawidłowy adres e-mail.",
        "reg_ok": "Konto utworzone. Zaloguj się, a następnie opłać subskrypcję.",
        "reg_exists": "Taki login lub adres e-mail już istnieje.",
        "dashboard_h1": "Bitget-SaaS — Główny Pulpit Transakcyjny",
        "quick_panel": "Szybki Panel: Automat / Tryb Ręczny",
        "autotrader_lbl": "Status Autohandlu",
        "autotrader_on": "WŁĄCZONY (Bot sam otwiera pozycje)",
        "autotrader_on_note": "Tryb automatycznego skanowania i handlu jest aktywny.",
        "autotrader_off": "WYŁĄCZONY (Działa tylko tryb ręczny)",
        "autotrader_off_note": "Możesz bezpiecznie handlować ręcznie z poziomu panelu poniżej.",
        "stop_autotrader": "Zatrzymaj autohandel (Przejdź na tryb ręczny)",
        "start_autotrader": "Włącz autohandel (Automatyczne wejścia)",
        "exec_mode_lbl": "Tryb Wykonania",
        "mode_paper": "Tryb: PAPER (Symulacja)",
        "mode_real": "Tryb: REAL (Prawdziwe środki)",
        "mode_note": "Możesz w każdej chwili przełączyć tryb symulacji na rzeczywisty.",
        "toggle_mode": "Zmień tryb Paper / Real",
        "adv_mode": "Zaawansowane ustawienia trybu pracy",
        "close_neutral_chk": "Zamykaj pozycję przy zmianie trendu na NEUTRALNY",
        "close_neutral_help": "Gdy sygnał dla otwartej pozycji przestaje potwierdzać trend (np. przechodzi w NEUTRALNY lub przeciwny), pozycja zostaje zamknięta.",
        "m_balance": "Saldo / wolne środki",
        "m_balance_note": "Saldo całkowite / dostępne",
        "m_pnl": "Niezrealizowany PnL",
        "m_pnl_note": "Łączny PnL otwartych pozycji",
        "m_pos": "Otwarte pozycje",
        "m_pos_note": "Margin w użyciu",
        "m_time": "Czas sesji",
        "m_time_note": "Odświeżanie co",
        "active_pos_h3": "Aktywne pozycje na giełdzie",
        "no_pos": "Brak otwartych pozycji.",
        "no_api_warn": "Brak połączenia API - podaj klucze w zakładce Połączenie API.",
        "manual_h3": "Ręczny Panel Sterowania (Wszystkie pary z giełdy)",
        "manual_cap": "Wybierz dowolną parę z listy i zdecyduj sam, czy wchodzisz w LONG czy SHORT, całkowicie ręcznie.",
        "scanner_h3": "Skaner Rynku (Ustawiony rygorystycznie według wolumenu)",
        "scanner_h4": "Zestawienie skanera (Posortowane ściśle wg największego wolumenu)",
        "kill_h3": "Awaryjne zamknięcie wszystkich pozycji",
        "kill_warn": "To polecenie wysyła prawdziwe zlecenia rynkowe.",
        "kill_btn": "ZAMKNIJ WSZYSTKIE POZYCJE",
        "admin_h3": "Panel Administratora - Zarządzanie Użytkownikami",
        "admin_activate_lbl": "ID użytkownika do aktywacji subskrypcji",
        "admin_activate_btn": "Aktywuj subskrypcję dla wybranego ID",
        "admin_delete_h4": "Zamknij / usuń konto użytkownika",
        "admin_delete_lbl": "ID użytkownika do trwałego zamknięcia konta",
        "admin_delete_confirm": "Potwierdzam bezpowrotne zamknięcie i usunięcie tego konta",
        "admin_delete_btn": "Zamknij i usuń konto",
        "admin_delete_self_err": "Nie możesz zamknąć własnego konta administratora ani konta głównego admin.",
        "admin_delete_missing": "Zaznacz pole potwierdzenia przed zamknięciem konta.",
        "admin_delete_not_found": "Nie znaleziono użytkownika o podanym ID.",
        "admin_delete_ok": "Zamknięto i usunięto konto użytkownika ID:",
        "lang_label": "Język / Language",
    },
    "en": {
        "brand_sub": "Autonomous Trading System",
        "welcome": "Welcome",
        "nav_label": "NAVIGATION",
        "page_scanner": "Auto Scanner & Auto-Trading",
        "page_strategy": "Strategy Settings",
        "page_api": "API Connection",
        "page_logs": "Activity Log",
        "page_guide": "Terms & Guide",
        "page_admin": "Admin Panel",
        "admin_full_access": "Administrator - full access",
        "sub_active": "Subscription active",
        "sub_unpaid": "Subscription unpaid",
        "pay_sub": "PAY SUBSCRIPTION (49 PLN)",
        "pay_note": "Administrator confirms payment after checkout.",
        "logout": "Log out",
        "clear_cache": "Clear data cache",
        "cache_cleared": "Cache cleared. Refresh the page.",
        "login_tab": "Sign in",
        "reg_tab": "Create account & subscription",
        "login_user": "Username / e-mail",
        "login_pass": "Password",
        "login_btn": "SIGN IN",
        "login_err": "Invalid username or password.",
        "reg_title": "Registration - 49 PLN / month",
        "reg_user": "Username",
        "reg_email": "E-mail address",
        "reg_pass": "Password",
        "reg_plan": "Subscription",
        "reg_btn": "REGISTER",
        "reg_missing": "Please fill in username, e-mail, and password.",
        "reg_bad_email": "Please enter a valid e-mail address.",
        "reg_ok": "Account created. Sign in and pay for your subscription.",
        "reg_exists": "Username or e-mail already exists.",
        "dashboard_h1": "Bitget-SaaS — Main Trading Dashboard",
        "quick_panel": "Quick Panel: Auto / Manual Mode",
        "autotrader_lbl": "Auto-Trading Status",
        "autotrader_on": "ENABLED (Bot opens positions automatically)",
        "autotrader_on_note": "Automatic scanning and trading mode is active.",
        "autotrader_off": "DISABLED (Manual mode only)",
        "autotrader_off_note": "You can safely trade manually using the panel below.",
        "stop_autotrader": "Stop Auto-Trade (Switch to Manual Mode)",
        "start_autotrader": "Enable Auto-Trade (Automatic Entries)",
        "exec_mode_lbl": "Execution Mode",
        "mode_paper": "Mode: PAPER (Simulation)",
        "mode_real": "Mode: REAL (Live Funds)",
        "mode_note": "Switch between simulation and live execution at any time.",
        "toggle_mode": "Switch Paper / Real Mode",
        "adv_mode": "Advanced Execution Mode Settings",
        "close_neutral_chk": "Close position when trend turns NEUTRAL",
        "close_neutral_help": "When an open position's signal no longer confirms its trend (e.g., turns NEUTRAL or opposite), the position is closed.",
        "m_balance": "Balance / free margin",
        "m_balance_note": "Total / available balance",
        "m_pnl": "Unrealized PnL",
        "m_pnl_note": "Total PnL of open positions",
        "m_pos": "Open positions",
        "m_pos_note": "Margin in use",
        "m_time": "Session time",
        "m_time_note": "Refresh every",
        "active_pos_h3": "Active Exchange Positions",
        "no_pos": "No open positions.",
        "no_api_warn": "No API connection - add keys in the API Connection tab.",
        "manual_h3": "Manual Control Panel (All Exchange Pairs)",
        "manual_cap": "Choose any pair from the list and decide manually whether to open LONG or SHORT.",
        "scanner_h3": "Market Scanner (Strictly Sorted by Volume)",
        "scanner_h4": "Scanner Overview (Sorted strictly by highest 24h volume)",
        "kill_h3": "Emergency Close All Positions",
        "kill_warn": "This command sends live market orders.",
        "kill_btn": "CLOSE ALL POSITIONS",
        "admin_h3": "Admin Panel - User Management",
        "admin_activate_lbl": "User ID to activate subscription",
        "admin_activate_btn": "Activate subscription for selected ID",
        "admin_delete_h4": "Close / delete user account",
        "admin_delete_lbl": "User ID to permanently close account",
        "admin_delete_confirm": "I confirm permanent closure and deletion of this account",
        "admin_delete_btn": "Close and delete account",
        "admin_delete_self_err": "You cannot close your own administrator account or the primary admin account.",
        "admin_delete_missing": "Tick the confirmation checkbox before closing the account.",
        "admin_delete_not_found": "No user found with the given ID.",
        "admin_delete_ok": "Closed and deleted user account ID:",
        "lang_label": "Język / Language",
    },
}

_BG_RANKED_CACHE: dict[str, tuple[float, list]] = {}
_BG_LOCK = threading.Lock()


def get_lang() -> str:
    lang = str(st.session_state.get("lang") or DEFAULTS["lang"]).lower()
    return lang if lang in I18N else "pl"


def tr(key: str) -> str:
    lang = get_lang()
    return I18N.get(lang, I18N["pl"]).get(key, I18N["pl"].get(key, key))


st.markdown(
    """<style>
.stApp { background: radial-gradient(ellipse at 40% -20%,#103e78 0%,#071a36 42%,#050e20 100%); color: #eaf3ff; }
[data-testid="stHeader"] { background: rgba(3,12,29,.96); }
[data-testid="stAppViewContainer"] .main .block-container { padding-top: 2rem; max-width: 1600px; }
[data-testid="stSidebar"] { background: linear-gradient(180deg,#06152d,#081f42); }

.brand-box {
border: 2px solid #D4AF37;
border-radius: 16px;
padding: 20px;
text-align: center;
background: linear-gradient(145deg,#0b2318,#061225);
margin-bottom: 25px;
}
.brand { font-weight: 900; font-size: 36px; color: #D4AF37; margin: 0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; letter-spacing: 1.5px; }
.brand-sub { font-size: 14px; color: #b9c9df; letter-spacing: 2px; text-transform: uppercase; margin-top: 5px; font-weight: 700; }

div[data-testid="stMetric"], .metric-card, .status-card {
border: 2px solid #D4AF37 !important;
border-radius: 14px;
padding: 18px;
display: flex;
flex-direction: column;
justify-content: center;
background: linear-gradient(145deg,#0b2318,#061225) !important;
overflow: hidden;
}
.status-card {
min-height: 110px;
margin-bottom: 15px;
}
.metric-label { color: #b9c9df; font-size: 12px; font-weight: 700; letter-spacing: 1px; text-transform: uppercase; margin-bottom: 8px; }
.metric-value { color: #fff2c7; font-size: clamp(16px,1.5vw,24px); font-weight: 850; line-height: 1.2; overflow-wrap: anywhere; }
.metric-note { color: #a9bdd7; font-size: 12px; margin-top: 6px; }
h1, h2, h3 {
color: #D4AF37 !important;
font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
}
</style>""",
    unsafe_allow_html=True,
)


# -------------------- Baza danych --------------------

def db():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=20000")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS user_credentials(user_id INTEGER PRIMARY KEY,exchange TEXT,api_key TEXT,secret TEXT,password TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,ts TEXT,level TEXT,message TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS pair_cooldowns(symbol TEXT PRIMARY KEY, closed_at REAL NOT NULL, reason TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT UNIQUE NOT NULL,password TEXT NOT NULL,subscription TEXT,stripe_paid INTEGER NOT NULL DEFAULT 0,email TEXT UNIQUE)")
    con.commit()
    return con


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 240000).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(stored, password):
    if stored == password:
        return True, True
    try:
        scheme, salt, digest = stored.split("$", 2)
        if scheme != "pbkdf2":
            return False, False
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 240000).hex()
        return hmac.compare_digest(check, digest), False
    except Exception:
        return False, False


def load_cfg():
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        with db() as con:
            row = con.execute("SELECT v FROM settings WHERE k='main'").fetchone()
            if row:
                cfg.update(json.loads(row["v"]))
        merged = json.loads(json.dumps(DEFAULT_TF_SETTINGS))
        for tf, vals in (cfg.get("tf_settings") or {}).items():
            if tf in merged and isinstance(vals, dict):
                merged[tf].update(vals)
        cfg["tf_settings"] = merged
    except Exception:
        logging.exception("Nie udało się wczytać ustawień")
    return cfg


def save_cfg(cfg):
    with db() as con:
        con.execute("INSERT INTO settings(k,v) VALUES('main',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (json.dumps(cfg, ensure_ascii=False),))
        con.commit()


def event(level, message):
    message = str(message)[:1500]
    logging.log(getattr(logging, str(level).upper(), logging.INFO), message)
    with db() as con:
        con.execute("INSERT INTO events(ts,level,message) VALUES(?,?,?)", (datetime.now(timezone.utc).isoformat(), str(level), message))
        con.commit()


def set_pair_cooldown(symbol, reason, seconds=1800):
    if not symbol:
        return
    with db() as con:
        con.execute("INSERT INTO pair_cooldowns(symbol, closed_at, reason) VALUES(?,?,?) ON CONFLICT(symbol) DO UPDATE SET closed_at=excluded.closed_at, reason=excluded.reason", (str(symbol), time.time(), str(reason)))
        con.commit()


def pair_cooldown_remaining(symbol, seconds=1800):
    if not symbol:
        return 0
    try:
        with db() as con:
            row = con.execute("SELECT closed_at FROM pair_cooldowns WHERE symbol=?", (str(symbol),)).fetchone()
            if not row:
                return 0
            remaining = int(max(0, float(seconds) - (time.time() - float(row["closed_at"]))))
            if remaining <= 0:
                with db() as con:
                    con.execute("DELETE FROM pair_cooldowns WHERE symbol=?", (str(symbol),))
                con.commit()
            return remaining
    except Exception:
        logging.exception("Nie udało się sprawdzić blokady pary %s", symbol)
        return int(seconds)


def load_creds(user_id):
    if not user_id:
        return ("bitget", "", "", "")
    with db() as con:
        row = con.execute("SELECT exchange,api_key,secret,password FROM user_credentials WHERE user_id=?", (user_id,)).fetchone()
        return tuple(row) if row else ("bitget", "", "", "")


def save_creds(user_id, exchange, api_key, secret, passphrase):
    if not user_id:
        return
    with db() as con:
        con.execute("INSERT INTO user_credentials(user_id,exchange,api_key,secret,password) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET exchange=excluded.exchange, api_key=excluded.api_key,secret=excluded.secret,password=excluded.password", (user_id, exchange, api_key, secret, passphrase))
        con.commit()


def delete_user_account(target_uid: int) -> tuple[bool, str]:
    with db() as con:
        row = con.execute("SELECT id, username, email FROM users WHERE id=?", (int(target_uid),)).fetchone()
        if not row:
            return False, tr("admin_delete_not_found")
        uname = str(row["username"] or "").strip().lower()
        uemail = str(row["email"] or "").strip().lower()
        active_uid = st.session_state.get("user_id")
        if (active_uid is not None and int(active_uid) == int(target_uid)) or uname == "admin" or uemail in ADMIN_EMAILS:
            return False, tr("admin_delete_self_err")
        con.execute("DELETE FROM user_credentials WHERE user_id=?", (int(target_uid),))
        con.execute("DELETE FROM users WHERE id=?", (int(target_uid),))
        con.commit()
    event("ADMIN", f"Usunięto konto użytkownika id={target_uid} ({row['username']})")
    return True, f"{tr('admin_delete_ok')} {target_uid} ({row['username']})"


def create_stripe_checkout_url():
    if not STRIPE_CHECKOUT_FALLBACK.startswith("https://buy.stripe.com/"):
        raise ValueError("Ustaw prawidłowy aktywny link płatności Stripe.")
    return STRIPE_CHECKOUT_FALLBACK


# -------------------- Giełda --------------------

def asfloat(value):
    try:
        number = float(value)
        return number if np.isfinite(number) else 0.0
    except (TypeError, ValueError):
        return 0.0


@st.cache_resource(show_spinner=False)
def exchange_client(ex_id, api_key, secret, passphrase, market_type):
    if ccxt is None:
        raise RuntimeError("Brak biblioteki ccxt. Zainstaluj: pip install ccxt")
    cls = getattr(ccxt, ex_id, None)
    if cls is None:
        raise ValueError(f"Nieobsługiwana giełda: {ex_id}")
    opts = {
        "enableRateLimit": True,
        "timeout": 25000,
        "options": {"defaultType": market_type, "defaultSubType": "linear"},
    }
    if api_key and secret:
        opts.update(apiKey=api_key, secret=secret)
    if passphrase:
        opts["password"] = passphrase
    return cls(opts)


@st.cache_data(ttl=20, max_entries=500, show_spinner=False)
def get_candles(ex_id, market_type, symbol, timeframe, limit):
    ex = exchange_client(ex_id, "", "", "", market_type)
    rows = ex.fetch_ohlcv(symbol, timeframe=timeframe, limit=int(limit))
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])


def fetch_live_prices(ex, symbols):
    prices = {}
    clean_syms = [s for s in dict.fromkeys(symbols or []) if s]
    for offset in range(0, len(clean_syms), 40):
        batch = clean_syms[offset : offset + 40]
        try:
            tickers = ex.fetch_tickers(batch) or {}
        except Exception:
            tickers = {}
        for sym in batch:
            t = tickers.get(sym) or {}
            px = asfloat(t.get("last") or t.get("mark") or t.get("markPrice") or t.get("close"))
            if px <= 0 and isinstance(t.get("info"), dict):
                info = t["info"]
                px = asfloat(info.get("lastPr") or info.get("markPrice") or info.get("indexPrice") or info.get("close"))
            if px > 0:
                prices[sym] = px
    return prices


def indicators(df, fast, slow, rsi_period=14):
    d = df.copy()
    for col in ["open", "high", "low", "close", "volume"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=["high", "low", "close"]).reset_index(drop=True)
    d["ema_fast"] = d["close"].ewm(span=int(fast), adjust=False).mean()
    d["ema_slow"] = d["close"].ewm(span=int(slow), adjust=False).mean()
    delta = d["close"].diff()
    rsi_period = max(2, int(rsi_period))
    gain = delta.clip(lower=0).ewm(alpha=1 / rsi_period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / rsi_period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    d["rsi"] = 100 - 100 / (1 + rs)
    tr = pd.concat([
        (d["high"] - d["low"]).abs(),
        (d["high"] - d["close"].shift()).abs(),
        (d["low"] - d["close"].shift()).abs(),
    ], axis=1).max(axis=1)
    up, down = d["high"].diff(), -d["low"].diff()
    plus = pd.Series(np.where((up > down) & (up > 0), up, 0), index=d.index)
    minus = pd.Series(np.where((down > up) & (down > 0), down, 0), index=d.index)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean().replace(0, np.nan)
    pdi = 100 * plus.ewm(alpha=1 / 14, adjust=False).mean() / atr
    mdi = 100 * minus.ewm(alpha=1 / 14, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    d["adx"] = dx.ewm(alpha=1 / 14, adjust=False).mean()
    return d


def effective_tf_cfg(cfg, tf):
    base = cfg.get("tf_settings", {}).get(tf, DEFAULT_TF_SETTINGS.get(tf, DEFAULT_TF_SETTINGS["1h"]))
    fast = max(2, int(round(float(base["ema_fast"]))))
    slow = max(fast + 1, int(round(float(base["ema_slow"]))))
    return {
        "ema_fast": fast,
        "ema_slow": slow,
        "adx_threshold": float(base["adx_threshold"]),
        "rsi_period": max(2, min(100, int(base.get("rsi_period", 14)))),
        "rsi_long_min": float(base.get("rsi_long_min", 45.0)),
        "rsi_long_max": float(base.get("rsi_long_max", 75.0)),
        "rsi_short_min": float(base.get("rsi_short_min", 25.0)),
        "rsi_short_max": float(base.get("rsi_short_max", 55.0)),
        "rsi_min": float(base.get("rsi_min", 30.0)),
        "rsi_max": float(base.get("rsi_max", 70.0)),
    }


def signal_for_symbol(cfg, symbol, timeframe):
    try:
        t = effective_tf_cfg(cfg, timeframe)
        raw = get_candles(cfg["exchange"], cfg["market_type"], symbol, timeframe, cfg["candle_limit"])
        d = indicators(raw, t["ema_fast"], t["ema_slow"], t["rsi_period"])
        if len(d) < max(35, t["ema_slow"] + 5, t["rsi_period"] + 5):
            return {"symbol": symbol, "tf": timeframe, "signal": "NEUTRALNY", "price": None, "candle_close": None, "adx": None, "rsi": None, "reason": "Za mało świec"}

        r_prev = d.iloc[-2]
        if not all(pd.notna(r_prev[x]) and np.isfinite(float(r_prev[x])) for x in ["close", "open", "ema_fast", "ema_slow", "adx", "rsi"]):
            return {"symbol": symbol, "tf": timeframe, "signal": "NEUTRALNY", "price": asfloat(r_prev["close"]), "candle_close": asfloat(r_prev["close"]), "adx": None, "rsi": None, "reason": "Brak danych wskaźników"}

        close_val = float(r_prev["close"])
        open_val = float(r_prev["open"])
        ema_f = float(r_prev["ema_fast"])
        ema_s = float(r_prev["ema_slow"])
        adx_val = float(r_prev["adx"])
        rsi_val = float(r_prev["rsi"])
        trend_up = ema_f > ema_s
        trend_down = ema_f < ema_s
        adx_ok = adx_val >= t["adx_threshold"]

        deviation_pct = abs(close_val - ema_f) / ema_f * 100.0
        not_overextended = deviation_pct <= 4.5
        candle_body_pct = ((close_val - open_val) / open_val) * 100.0
        is_exhausted_top = candle_body_pct > 5.0
        rsi_falling = rsi_val < float(d.iloc[-3]["rsi"]) if len(d) > 3 else True
        rsi_rising = rsi_val > float(d.iloc[-3]["rsi"]) if len(d) > 3 else True
        long_rsi_ok = (t["rsi_long_min"] <= rsi_val <= t["rsi_long_max"]) and (rsi_val < 70.0) and rsi_rising
        short_rsi_ok = (t["rsi_short_min"] <= rsi_val <= t["rsi_short_max"]) and (rsi_val > 30.0) and rsi_falling

        reasons = []
        if not adx_ok:
            reasons.append(f"ADX {adx_val:.1f} < {t['adx_threshold']}")
        if not not_overextended:
            reasons.append(f"Zbyt duże odchylenie od EMA ({deviation_pct:.1f}%)")
        if is_exhausted_top:
            reasons.append(f"Świeca wyczerpana/szczytowa ({candle_body_pct:.1f}% korpusu)")
        if trend_up and not long_rsi_ok:
            reasons.append("RSI LONG niespełnione / brak rosnącego momentum")
        if trend_down and not short_rsi_ok:
            reasons.append("RSI SHORT niespełnione / dołek lub brak spadku")
        if not trend_up and not trend_down:
            reasons.append("EMA trend neutralny")

        long_ok = bool(cfg["allow_long"] and trend_up and adx_ok and long_rsi_ok and not_overextended and not is_exhausted_top)
        short_ok = bool(cfg["allow_short"] and trend_down and adx_ok and short_rsi_ok and not_overextended)
        reason_str = "OK" if (long_ok or short_ok) else (", ".join(reasons) if reasons else "Warunki niespełnione")
        return {
            "symbol": symbol,
            "tf": timeframe,
            "signal": "LONG" if long_ok else "SHORT" if short_ok else "NEUTRALNY",
            "price": close_val,
            "candle_close": close_val,
            "adx": adx_val,
            "rsi": rsi_val,
            "reason": reason_str,
        }
    except Exception as exc:
        return {"symbol": symbol, "tf": timeframe, "signal": "BŁĄD", "price": None, "candle_close": None, "adx": None, "rsi": None, "reason": str(exc)[:180]}
    finally:
        gc.collect()


def balance_usdt(ex, positions=None):
    balance = ex.fetch_balance() or {}
    row = balance.get("USDT") if isinstance(balance.get("USDT"), dict) else {}
    free_map, used_map, total_map = (
        balance.get("free") or {},
        balance.get("used") or {},
        balance.get("total") or {},
    )

    def number(*values):
        for value in values:
            try:
                if value is not None and value != "":
                    n = float(value)
                    if np.isfinite(n) and n >= 0:
                        return n
            except (TypeError, ValueError):
                pass
        return None

    free = number(row.get("free"), free_map.get("USDT"))
    used = number(row.get("used"), used_map.get("USDT"))
    total = number(row.get("total"), total_map.get("USDT"))

    if total is None:
        total = 0.0
    if free is None:
        free = total

    position_margin = 0.0
    for p in (positions or []):
        m = number(
            p.get("initialMargin"),
            p.get("margin"),
            p.get("maintenanceMargin"),
            (p.get("info") or {}).get("margin"),
            (p.get("info") or {}).get("holdMargin"),
            (p.get("info") or {}).get("initialMargin"),
        )
        if m is not None:
            position_margin += m
    allocated = max(float(used or 0.0), position_margin)

    if total > 0:
        if allocated > 0:
            free = max(0.0, total - allocated)
        elif free > total:
            free = total
    return max(0.0, free), max(0.0, total)


def active_positions(ex):
    return [p for p in (ex.fetch_positions() or []) if abs(asfloat(p.get("contracts"))) > 0]


def market_order(ex, symbol, side, qty, reduce_only=False, reference_price=None):
    qty = float(ex.amount_to_precision(symbol, qty))
    if not np.isfinite(qty) or qty <= 0:
        raise ValueError("Ilość zlecenia jest nieprawidłowa.")
    if not reduce_only:
        price = asfloat(reference_price)
        if price <= 0:
            raise ValueError("Brak prawidłowej ceny do sprawdzenia wartości pozycji.")
        market = ex.market(symbol)
        notional = qty * price * (asfloat(market.get("contractSize")) or 1.0)
        if not np.isfinite(notional) or notional < MIN_ORDER_NOTIONAL_USDT:
            raise ValueError(f"Wartość zlecenia {notional:.4f} USDT jest poniżej minimum 10 USDT.")
    return ex.create_order(symbol, "market", side, qty, None, {"reduceOnly": True} if reduce_only else {})


def manage_position_exits(ex, positions, cfg):
    sl_roe = max(5.0, float(cfg.get("sl_roe", 20.0)))
    tp_roe = max(5.0, float(cfg.get("tp_roe", 40.0)))
    enable_roe = bool(cfg.get("enable_roe", True))
    leverage = float(cfg.get("max_leverage", 10))
    closed = []
    if not enable_roe:
        return closed
    for pos in positions:
        symbol = pos.get("symbol")
        side = str(pos.get("side") or "").lower()
        qty = abs(asfloat(pos.get("contracts")))
        if not symbol or qty <= 0 or side not in ("long", "short"):
            continue
        entry_price = asfloat(pos.get("entryPrice"))
        mark_price = asfloat(pos.get("markPrice") or pos.get("lastPrice") or entry_price)
        if entry_price > 0 and mark_price > 0:
            if side == "long":
                roe = ((mark_price - entry_price) / entry_price) * leverage * 100.0
            else:
                roe = ((entry_price - mark_price) / entry_price) * leverage * 100.0
        else:
            pnl_value = asfloat(pos.get("unrealizedPnl"))
            margin_value = asfloat(pos.get("initialMargin") or pos.get("margin"))
            if margin_value <= 0:
                continue
            roe = (pnl_value / margin_value) * 100.0

        reason = None
        if roe <= -sl_roe:
            reason = f"STOP LOSS (ROE: {roe:.2f}% <= -{sl_roe}%)"
        elif roe >= tp_roe:
            reason = f"TAKE PROFIT (ROE: {roe:.2f}% >= {tp_roe}%)"
        if reason is None:
            continue

        close_side = "sell" if side == "long" else "buy"
        try:
            order = market_order(ex, symbol, close_side, qty, reduce_only=True)
            msg = f"{reason}: {side.upper()} {symbol}; order_id={order.get('id')}"
            event("TRADE", msg)
            set_pair_cooldown(symbol, reason, 1800)
            closed.append(msg)
        except Exception as exc:
            event("ERROR", f"{reason}: nie udało się zamknąć {symbol}: {exc}")
    return closed


def manage_neutral_exits(ex, positions, all_signals, cfg):
    """Zamyka pozycję, gdy sygnał przestaje potwierdzać trend (np. przechodzi w NEUTRALNY lub przeciwny)."""
    closed_messages = []
    if not bool(cfg.get("close_on_neutral", True)):
        return closed_messages

    for pos in positions:
        sym = pos.get("symbol")
        pos_side = str(pos.get("side") or "").lower()
        qty = abs(asfloat(pos.get("contracts")))
        if not sym or qty <= 0 or pos_side not in ("long", "short"):
            continue
        if sym not in all_signals:
            continue

        current_sig = all_signals.get(sym, "NEUTRALNY")
        should_close = (pos_side == "long" and current_sig != "LONG") or (pos_side == "short" and current_sig != "SHORT")
        if not should_close:
            continue

        close_side = "sell" if pos_side == "long" else "buy"
        try:
            if cfg.get("paper_mode", True):
                msg = f"[PAPER NEUTRAL/EXIT] Zamknięto {pos_side.upper()} na {sym} (sygnał: {current_sig})"
                event("TRADE", msg)
            else:
                ord_res = market_order(ex, sym, close_side, qty, reduce_only=True)
                msg = f"[REAL NEUTRAL/EXIT] Zamknięto {pos_side.upper()} na {sym} (sygnał: {current_sig}), ID: {ord_res.get('id')}"
                event("TRADE", msg)

            set_pair_cooldown(sym, f"SIGNAL_{current_sig}", 1800)
            closed_messages.append(msg)
        except Exception as exc:
            event("ERROR", f"Nie udało się zamknąć pozycji ({current_sig}) dla {sym}: {exc}")
    return closed_messages


def manage_signal_reversals(ex, positions, all_signals, cfg):
    if bool(cfg.get("close_on_neutral", True)):
        return manage_neutral_exits(ex, positions, all_signals, cfg)

    closed_messages = []
    for pos in positions:
        sym = pos.get("symbol")
        pos_side = str(pos.get("side") or "").lower()
        current_sig = all_signals.get(sym, "NEUTRALNY")

        if (pos_side == "long" and current_sig == "SHORT") or (pos_side == "short" and current_sig == "LONG"):
            qty = abs(asfloat(pos.get("contracts")))
            close_side = "sell" if pos_side == "long" else "buy"
            try:
                if cfg.get("paper_mode", True):
                    msg = f"[PAPER ODWRÓCENIE] Zamknięto {pos_side.upper()} na {sym} z powodu odwrócenia sygnału na {current_sig}"
                    event("TRADE", msg)
                else:
                    ord_res = market_order(ex, sym, close_side, qty, reduce_only=True)
                    msg = f"[REAL ODWRÓCENIE] Zamknięto {pos_side.upper()} na {sym} (Odwrócenie na {current_sig}), ID: {ord_res.get('id')}"
                    event("TRADE", msg)

                set_pair_cooldown(sym, "SIGNAL_REVERSAL", 1800)
                closed_messages.append(msg)
            except Exception as exc:
                event("ERROR", f"Nie udało się zamknąć pozycji przy odwróceniu dla {sym}: {exc}")
    return closed_messages


def calc_qty(ex, symbol, total_usdt, free_usdt, price, cfg, custom_usdt=None):
    price = asfloat(price)
    leverage = max(1, int(cfg.get("max_leverage", 10)))
    risk_budget = float(custom_usdt) if custom_usdt is not None else min(max(0.0, float(cfg.get("risk_usdt", 10.0))), max(0.0, total_usdt) * 0.05)
    sl_roe = float(cfg.get("sl_roe", 20.0))
    if price <= 0 or sl_roe <= 0 or free_usdt <= 0:
        return 0.0, 0.0
    stop_fraction = max(0.001, (sl_roe / 100.0) / leverage)
    target = min(risk_budget / stop_fraction, max(0.0, float(cfg.get("max_notional_usdt", 200.0))), free_usdt * leverage * 0.90)
    target = max(MIN_ORDER_NOTIONAL_USDT, target)
    market = ex.market(symbol)
    contract_size = asfloat(market.get("contractSize")) or 1.0
    min_amount = asfloat(((market.get("limits") or {}).get("amount") or {}).get("min"))
    qty = float(ex.amount_to_precision(symbol, target / (price * contract_size)))
    if min_amount > qty:
        qty = float(ex.amount_to_precision(symbol, min_amount))
    notional = qty * price * contract_size
    if not np.isfinite(qty) or qty <= 0 or notional < MIN_ORDER_NOTIONAL_USDT:
        return 0.0, 0.0
    return qty, notional


def ranked_symbols(ex, limit_count, from_bg=False):
    now = time.time()
    limit_count = max(1, int(limit_count))
    default_type = ex.options.get("defaultType", "")
    cache_key = f"ranked_symbols:{ex.id}:{default_type}:{limit_count}"

    if from_bg:
        with _BG_LOCK:
            cached = _BG_RANKED_CACHE.get(cache_key)
            if cached and now - cached[0] < 180:
                return cached[1]
    else:
        cached = st.session_state.get(cache_key)
        if cached and now - cached.get("ts", 0) < 180:
            return cached["ranked"]

    try:
        markets = ex.load_markets()
        candidates = [
            s for s, m in markets.items()
            if m.get("active") is not False
            and m.get("quote") == "USDT"
            and m.get("linear")
            and m.get("swap", False)
        ]
        if not candidates:
            candidates = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "ADA/USDT"]

        ranked = []
        for offset in range(0, len(candidates), 40):
            batch = candidates[offset : offset + 40]
            try:
                tickers = ex.fetch_tickers(batch)
            except Exception:
                tickers = {}
            for symbol in batch:
                ticker = tickers.get(symbol) or {}
                volume = asfloat(ticker.get("quoteVolume"))
                if volume <= 0:
                    volume = asfloat(ticker.get("baseVolume")) * asfloat(ticker.get("last"))
                if volume <= 0:
                    volume = 1000.0
                ranked.append((symbol, volume))

        if not ranked:
            ranked = [("BTC/USDT", 1000000.0), ("ETH/USDT", 500000.0)]

        ranked.sort(key=lambda x: x[1], reverse=True)
        ranked = ranked[:limit_count]
        if from_bg:
            with _BG_LOCK:
                _BG_RANKED_CACHE[cache_key] = (now, ranked)
        else:
            st.session_state[cache_key] = {"ts": now, "ranked": ranked}
        gc.collect()
        return ranked
    except Exception as exc:
        logging.exception("Błąd w ranked_symbols: %s", exc)
        return [("BTC/USDT", 1000000.0), ("ETH/USDT", 500000.0)]


@st.cache_data(ttl=300, show_spinner=False)
def get_all_usdt_symbols(ex_id, market_type):
    try:
        ex = exchange_client(ex_id, "", "", "", market_type)
        markets = ex.load_markets()
        all_syms = sorted([s for s, m in markets.items() if m.get("active") is not False and m.get("quote") == "USDT" and m.get("linear") and m.get("swap", False)])
        return all_syms
    except Exception:
        return ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "ADA/USDT"]


# -------------------- Sesja / logowanie --------------------

for key, default in {
    "authenticated": False,
    "logged_in": False,
    "username": "",
    "user_id": None,
    "stripe_paid": 0,
    "user_email": "",
    "lang": "pl",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

if "session_started_at" not in st.session_state:
    st.session_state["session_started_at"] = time.time()


def is_user_admin():
    return str(st.session_state.get("user_email", "")).strip().lower() in ADMIN_EMAILS or str(st.session_state.get("username", "")).strip().lower() == "admin"


def is_user_paid():
    return bool(st.session_state.get("stripe_paid", 0)) or is_user_admin()


if st.query_params.get("success") == "true":
    st.info("Powrót z płatności. Administrator potwierdzi płatność przed aktywacją dostępu.")
    st.query_params.clear()

if not st.session_state["authenticated"]:
    lang_choice = st.selectbox(tr("lang_label"), ["pl", "en"], index=0 if get_lang() == "pl" else 1, key="login_lang_select")
    st.session_state["lang"] = lang_choice

    st.markdown(f"""
    <div class="brand-box">
    <div class="brand">Bitget-SaaS</div>
    <div class="brand-sub">{tr("brand_sub")}</div>
    </div>
    """, unsafe_allow_html=True)

    login_tab, reg_tab = st.tabs([tr("login_tab"), tr("reg_tab")])
    with login_tab:
        with st.form("login_form"):
            login_name = st.text_input(tr("login_user"))
            login_pass = st.text_input(tr("login_pass"), type="password")
            submit_login = st.form_submit_button(tr("login_btn"), use_container_width=True)
            if submit_login:
                with db() as con:
                    row = con.execute("SELECT id,password,stripe_paid,email,username FROM users WHERE username=? OR email=?", (login_name.strip(), login_name.strip().lower())).fetchone()
                valid, legacy = verify_password(row["password"], login_pass) if row else (False, False)
                if row and valid:
                    if legacy:
                        with db() as con:
                            con.execute("UPDATE users SET password=? WHERE id=?", (password_hash(login_pass), row["id"]))
                            con.commit()
                    st.session_state.update(
                        authenticated=True,
                        logged_in=True,
                        user_id=row["id"],
                        stripe_paid=row["stripe_paid"],
                        user_email=(row["email"] or "").lower(),
                        username=row["username"],
                        session_started_at=time.time(),
                    )
                    st.rerun()
                else:
                    st.error(tr("login_err"))
    with reg_tab:
        st.subheader(tr("reg_title"))
        with st.form("reg_form"):
            reg_user = st.text_input(tr("reg_user"))
            reg_email = st.text_input(tr("reg_email"))
            reg_pass = st.text_input(tr("reg_pass"), type="password")
            reg_plan = st.selectbox(tr("reg_plan"), ["Pro Trader (49 PLN / miesiąc)", "VIP SaaS (Roczny)"])
            submit_reg = st.form_submit_button(tr("reg_btn"), use_container_width=True)
            if submit_reg:
                if not reg_user.strip() or not reg_pass.strip() or not reg_email.strip():
                    st.error(tr("reg_missing"))
                elif "@" not in reg_email or "." not in reg_email.rsplit("@", 1)[-1]:
                    st.error(tr("reg_bad_email"))
                else:
                    try:
                        with db() as con:
                            con.execute("INSERT INTO users(username,password,subscription,stripe_paid,email) VALUES(?,?,?,0,?)", (reg_user.strip(), password_hash(reg_pass), reg_plan, reg_email.strip().lower()))
                            con.commit()
                        st.success(tr("reg_ok"))
                    except sqlite3.IntegrityError:
                        st.error(tr("reg_exists"))
    st.stop()

cfg = load_cfg()
current_user_id = st.session_state.get("user_id")
ex_id, api_key_saved, secret_saved, passphrase_saved = load_creds(current_user_id)

with st.sidebar:
    lang_choice = st.selectbox(tr("lang_label"), ["pl", "en"], index=0 if get_lang() == "pl" else 1, key="sidebar_lang_select")
    if lang_choice != st.session_state.get("lang"):
        st.session_state["lang"] = lang_choice
        st.rerun()

    st.markdown(f'<div class="brand" style="font-size:24px;">Bitget-SaaS</div><div style="color:#b9c9df; margin-bottom:15px;">{tr("welcome")}, {st.session_state["username"]}</div>', unsafe_allow_html=True)
    pages = [
        tr("page_scanner"),
        tr("page_strategy"),
        tr("page_api"),
        tr("page_logs"),
        tr("page_guide"),
    ]
    if is_user_admin():
        pages.append(tr("page_admin"))
    page = st.radio(tr("nav_label"), pages)
    st.divider()
    if is_user_admin():
        st.success(tr("admin_full_access"))
    if is_user_paid():
        st.success(tr("sub_active"))
    else:
        st.warning(tr("sub_unpaid"))
        try:
            st.link_button(tr("pay_sub"), create_stripe_checkout_url(), use_container_width=True)
        except Exception as exc:
            st.error(f"Stripe link error: {exc}")
        st.caption(tr("pay_note"))
    if st.button(tr("logout"), use_container_width=True):
        for key, default in [
            ("authenticated", False),
            ("logged_in", False),
            ("username", ""),
            ("user_id", None),
            ("stripe_paid", 0),
            ("user_email", ""),
        ]:
            st.session_state[key] = default
        st.rerun()
    if st.button(tr("clear_cache"), use_container_width=True):
        get_candles.clear()
        st.cache_data.clear()
        st.cache_resource.clear()
        st.success(tr("cache_cleared"))
    st.markdown(f'<div style="margin-top:20px; font-weight:bold; color:#D4AF37;">Bitget-SaaS Futures</div><div style="font-size:11px; color:#a9bdd7;">{tr("brand_sub").upper()}</div>', unsafe_allow_html=True)


# -------------------- Pulpit --------------------

if page == tr("page_scanner"):
    st.markdown(f"<h1>{tr('dashboard_h1')}</h1>", unsafe_allow_html=True)
    st.markdown(f"### {tr('quick_panel')}")
    col_mode1, col_mode2 = st.columns(2)
    with col_mode1:
        if cfg.get("auto_trade", False):
            st.markdown(f"""
            <div class="status-card" style="border-color: #ff4b4b !important;">
            <div class="metric-label" style="color: #ff9999;">{tr("autotrader_lbl")}</div>
            <div class="metric-value" style="color: #ffcccc; font-size: 18px;">{tr("autotrader_on")}</div>
            <div class="metric-note">{tr("autotrader_on_note")}</div>
            </div>
            """, unsafe_allow_html=True)
            if st.button(tr("stop_autotrader"), use_container_width=True):
                cfg["auto_trade"] = False
                save_cfg(cfg)
                event("INFO", "Wyłączono autohandel ręcznie z pulpitu.")
                st.rerun()
        else:
            st.markdown(f"""
            <div class="status-card">
            <div class="metric-label">{tr("autotrader_lbl")}</div>
            <div class="metric-value" style="color: #a3ffb4; font-size: 18px;">{tr("autotrader_off")}</div>
            <div class="metric-note">{tr("autotrader_off_note")}</div>
            </div>
            """, unsafe_allow_html=True)
            if st.button(tr("start_autotrader"), use_container_width=True):
                cfg["auto_trade"] = True
                save_cfg(cfg)
                event("INFO", "Włączono autohandel ręcznie z pulpitu.")
                st.rerun()
    with col_mode2:
        current_paper = bool(cfg.get("paper_mode", True))
        paper_label = tr("mode_paper") if current_paper else tr("mode_real")
        paper_color = "#4ba3ff" if current_paper else "#ffc04b"
        st.markdown(f"""
        <div class="status-card" style="border-color: {paper_color} !important;">
        <div class="metric-label">{tr("exec_mode_lbl")}</div>
        <div class="metric-value" style="font-size: 18px; color: {paper_color};">{paper_label}</div>
        <div class="metric-note">{tr("mode_note")}</div>
        </div>
        """, unsafe_allow_html=True)
        if st.button(tr("toggle_mode"), use_container_width=True):
            cfg["paper_mode"] = not current_paper
            save_cfg(cfg)
            st.rerun()

    with st.expander(tr("adv_mode"), expanded=False):
        with st.form("control_form"):
            c1, c2 = st.columns(2)
            with c1:
                auto_trade_form = st.checkbox("Auto-Trade", value=bool(cfg["auto_trade"]))
                paper_mode_form = st.checkbox("PAPER mode", value=bool(cfg["paper_mode"]))
                close_neutral_form = st.checkbox(tr("close_neutral_chk"), value=bool(cfg.get("close_on_neutral", True)), help=tr("close_neutral_help"))
            with c2:
                auto_refresh = st.checkbox("Auto-refresh", value=bool(cfg["auto_refresh"]))
                refresh_seconds = st.slider("Refresh interval (s)", 10, 120, int(cfg["refresh_seconds"]))
            if st.form_submit_button("SAVE / ZAPISZ", use_container_width=True):
                cfg.update(
                    auto_trade=auto_trade_form,
                    paper_mode=paper_mode_form,
                    close_on_neutral=close_neutral_form,
                    auto_refresh=auto_refresh,
                    refresh_seconds=refresh_seconds,
                )
                save_cfg(cfg)
                st.rerun()

    refresh_sec = max(10, int(cfg.get("refresh_seconds", 30)))

    # --- POBIERANIE DANYCH DO DASHBOARDU ---
    current_cfg = load_cfg()
    total_balance = free_balance = session_pnl = used_margin = 0.0
    active = []
    connected = bool(api_key_saved and secret_saved)
    api_ok = False
    if connected:
        try:
            client = exchange_client(ex_id, api_key_saved, secret_saved, passphrase_saved, current_cfg["market_type"])
            active = active_positions(client)
            if not current_cfg.get("paper_mode", True) and active:
                for msg in manage_position_exits(client, active, current_cfg):
                    st.warning(msg)
                active = active_positions(client)
            free_balance, total_balance = balance_usdt(client, active)
            session_pnl = sum(asfloat(p.get("unrealizedPnl")) for p in active)
            used_margin = sum(asfloat(p.get("initialMargin") or p.get("margin")) for p in active)
            api_ok = True
        except Exception as exc:
            st.warning(f"Exchange / positions error: {exc}")

    def metric_card(label, value, note=""):
        st.markdown(f'<div class="metric-card"><div class="metric-label">{label}</div><div class="metric-value">{value}</div><div class="metric-note">{note}</div></div>', unsafe_allow_html=True)

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    with m1:
        metric_card(tr("m_balance"), f"{total_balance:.2f} / {free_balance:.2f} USDT", tr("m_balance_note"))
    with m2:
        metric_card(tr("m_pnl"), f"{session_pnl:+.2f} USDT", tr("m_pnl_note"))
    with m3:
        metric_card(tr("m_pos"), f"{len(active)} / {int(current_cfg['max_positions'])}", f"{tr('m_pos_note')}: {used_margin:.2f} USDT")
    with m4:
        elapsed = max(0, int(time.time() - st.session_state["session_started_at"]))
        clock = f"{elapsed//3600:02d}:{(elapsed%3600)//60:02d}:{elapsed%60:02d}"
        metric_card(tr("m_time"), clock, f"{tr('m_time_note')} {refresh_sec}s")

    st.divider()
    st.markdown(f"### {tr('active_pos_h3')}")
    if active:
        st.dataframe(pd.DataFrame([{
            "Symbol": p.get("symbol"),
            "Side": str(p.get("side")).upper(),
            "Contracts": p.get("contracts"),
            "Entry": p.get("entryPrice"),
            "Mark": p.get("markPrice"),
            "PnL (USDT)": p.get("unrealizedPnl"),
            "Margin (USDT)": p.get("initialMargin") or p.get("margin"),
            "Leverage": p.get("leverage"),
        } for p in active]), use_container_width=True, hide_index=True)
    elif connected and api_ok and not active:
        st.info(tr("no_pos"))
    elif not connected:
        st.warning(tr("no_api_warn"))

    st.divider()
    st.markdown(f"### {tr('manual_h3')}")
    st.caption(tr("manual_cap"))

    all_market_symbols = get_all_usdt_symbols(current_cfg["exchange"], current_cfg["market_type"])
    with st.form("manual_trade_form"):
        mc1, mc2, mc3 = st.columns(3)
        with mc1:
            manual_symbol = st.selectbox("Pair / Para", all_market_symbols, index=0 if all_market_symbols else 0)
        with mc2:
            manual_amount = st.number_input("Amount / Kwota (USDT)", min_value=10.0, max_value=5000.0, value=float(current_cfg.get("risk_usdt", 10.0)), step=5.0)
        with mc3:
            manual_direction = st.selectbox("Direction / Kierunek", ["LONG", "SHORT"])

        msub1, msub2 = st.columns(2)
        with msub1:
            submit_manual_long = st.form_submit_button("LONG", use_container_width=True)
        with msub2:
            submit_manual_short = st.form_submit_button("SHORT", use_container_width=True)

        if submit_manual_long or submit_manual_short:
            chosen_dir = "LONG" if submit_manual_long else "SHORT"
            sym_input = manual_symbol
            if not (api_key_saved and secret_saved):
                st.error("Missing API keys.")
            else:
                try:
                    live_client = exchange_client(ex_id, api_key_saved, secret_saved, passphrase_saved, current_cfg["market_type"])
                    ticker = live_client.fetch_ticker(sym_input)
                    current_price = asfloat(ticker.get("last") or ticker.get("close"))
                    positions = active_positions(live_client)
                    free, total = balance_usdt(live_client, positions)
                    if free < MIN_ORDER_NOTIONAL_USDT:
                        st.error(f"Insufficient free margin: {free:.2f} USDT (min {MIN_ORDER_NOTIONAL_USDT} USDT).")
                    else:
                        qty, notional = calc_qty(live_client, sym_input, total, free, current_price, current_cfg, custom_usdt=manual_amount)
                        if qty <= 0 or notional < MIN_ORDER_NOTIONAL_USDT:
                            st.error(f"Calculated order value ({notional:.2f} USDT) is below minimum 10 USDT.")
                        else:
                            try:
                                live_client.set_leverage(int(current_cfg["max_leverage"]), sym_input)
                            except Exception:
                                pass
                            order_side = "buy" if chosen_dir == "LONG" else "sell"
                            if current_cfg["paper_mode"]:
                                st.success(f"[PAPER MANUAL] Opened {chosen_dir} on {sym_input} @ ${current_price} ({notional:.2f} USDT)")
                                event("TRADE", f"[PAPER RĘCZNY] {chosen_dir} {sym_input} notional={notional:.2f} USDT")
                            else:
                                ord_res = market_order(live_client, sym_input, order_side, qty, reference_price=current_price)
                                st.success(f"Opened {chosen_dir} on {sym_input} (ID: {ord_res.get('id')})")
                                event("TRADE", f"Ręczna decyzja: {chosen_dir} {sym_input} qty={qty} notional={notional:.2f} USDT")
                except Exception as exc:
                    st.error(f"Order error for {sym_input}: {exc}")

    st.divider()
    st.markdown(f"### {tr('scanner_h3')}")
    try:
        ex = exchange_client(current_cfg["exchange"], "", "", "", current_cfg["market_type"])
        scan_limit_val = int(current_cfg.get("scan_limit_count", 10))
        ranked = ranked_symbols(ex, scan_limit_val, from_bg=False)
        symbols = [x[0] for x in ranked]
        volume_map = dict(ranked)
        live_prices = fetch_live_prices(ex, symbols)

        tfs = [tf for tf in current_cfg.get("timeframes", ["4h", "1d"]) if tf in TF_OPTIONS]

        all_signals = []
        signal_map_for_exit = {}
        for symbol in symbols:
            live_px = live_prices.get(symbol)
            for tf in tfs:
                res = signal_for_symbol(current_cfg, symbol, tf)
                res["volume_24h_usdt"] = volume_map.get(symbol, 0.0)
                if live_px and live_px > 0:
                    res["price"] = live_px
                all_signals.append(res)

                if symbol not in signal_map_for_exit:
                    signal_map_for_exit[symbol] = res["signal"]
                elif res["signal"] in ("LONG", "SHORT"):
                    signal_map_for_exit[symbol] = res["signal"]

        if connected and api_ok and active and current_cfg.get("close_on_neutral", True):
            for msg in manage_neutral_exits(client, active, signal_map_for_exit, current_cfg):
                st.info(msg)

        all_signals.sort(key=lambda x: x.get("volume_24h_usdt", 0), reverse=True)

        df_scanner = pd.DataFrame([{
            "Symbol": item["symbol"],
            "TF": item["tf"],
            "Signal": item["signal"],
            "Price": item["price"],
            "Close": item.get("candle_close"),
            "24h Vol (USDT)": round(item["volume_24h_usdt"], 2),
            "ADX": round(item["adx"], 1) if item["adx"] is not None else 0.0,
            "RSI": round(item["rsi"], 1) if item["rsi"] is not None else 0.0,
            "Info": item["reason"],
        } for item in all_signals])

        if not df_scanner.empty:
            st.markdown(f"#### {tr('scanner_h4')}")
            st.dataframe(df_scanner, use_container_width=True, hide_index=True)
        else:
            st.warning("Scanner returned no results.")

    except Exception as exc:
        st.error(f"Scanner error: {exc}")
    finally:
        gc.collect()

    st.divider()
    st.markdown(f"### {tr('kill_h3')}")
    st.warning(tr("kill_warn"))
    if st.button(tr("kill_btn")):
        try:
            if not (api_key_saved and secret_saved):
                raise RuntimeError("Missing API keys.")
            client = exchange_client(ex_id, api_key_saved, secret_saved, passphrase_saved, cfg["market_type"])
            outcomes = []
            for pos in active_positions(client):
                qty, symbol = abs(asfloat(pos.get("contracts"))), pos.get("symbol")
                if qty <= 0 or not symbol:
                    continue
                side = "sell" if str(pos.get("side") or "").lower() in ("long", "buy") else "buy"
                try:
                    order = market_order(client, symbol, side, qty, reduce_only=True)
                    outcomes.append(f"{symbol}: closed; order={order.get('id')}")
                except Exception as exc:
                    outcomes.append(f"{symbol}: ERROR: {exc}")
            for line in outcomes:
                event("KILL", line)
            st.write("\n".join(outcomes) if outcomes else tr("no_pos"))
        except Exception as exc:
            st.error(f"Emergency close failed: {exc}")

    if cfg.get("auto_refresh", True):
        time.sleep(refresh_sec)
        st.rerun()


# -------------------- Ustawienia strategii --------------------

if page == tr("page_strategy"):
    st.subheader(tr("page_strategy"))
    if "selected_tf_edit" not in st.session_state:
        st.session_state["selected_tf_edit"] = "1d"
    selected_tf = st.selectbox("TF", TF_OPTIONS, index=TF_OPTIONS.index(st.session_state["selected_tf_edit"]))
    st.session_state["selected_tf_edit"] = selected_tf
    base = cfg["tf_settings"].get(selected_tf, DEFAULT_TF_SETTINGS[selected_tf])
    with st.form("cfgform"):
        left, right = st.columns(2)
        with left:
            exchange_name = st.selectbox("Exchange / Giełda", ["bitget", "binanceusdm", "bybit", "okx"], index=(["bitget", "binanceusdm", "bybit", "okx"].index(cfg["exchange"]) if cfg["exchange"] in ["bitget", "binanceusdm", "bybit", "okx"] else 0), key="cfg_exchange_select")
            market_type = st.selectbox("Market / Rynek", ["swap", "future"], index=0 if cfg["market_type"] == "swap" else 1, key="cfg_market_type_select")
            scan_limit = st.slider("Top volume pairs", 5, 200, int(cfg.get("scan_limit_count", 10)), key="cfg_scan_limit")
            timeframes = st.multiselect("Timeframes / Interwały", TF_OPTIONS, default=[x for x in cfg.get("timeframes", ["4h", "1d"]) if x in TF_OPTIONS], key="cfg_timeframes_multiselect")
            candle_limit = st.slider("Candles / Liczba świec", 100, 250, min(250, int(cfg.get("candle_limit", 150))), key="cfg_candle_limit")
        with right:
            risk = st.number_input("Max risk per position (USDT)", 1.0, 10000.0, float(cfg["risk_usdt"]), key="cfg_risk_usdt")
            max_notional = st.number_input("Max notional (USDT)", 10.0, 100000.0, float(cfg["max_notional_usdt"]), key="cfg_max_notional")
            max_positions = st.number_input("Max open positions", 1, 20, int(cfg["max_positions"]), key="cfg_max_positions")
            max_leverage = st.number_input("Max leverage", 1, 50, int(cfg["max_leverage"]), key="cfg_max_leverage")
            enable_roe = st.checkbox("TP / SL (ROE)", bool(cfg.get("enable_roe", True)), key="cfg_enable_roe")
            close_on_neutral_cfg = st.checkbox(tr("close_neutral_chk"), bool(cfg.get("close_on_neutral", True)), help=tr("close_neutral_help"), key="cfg_close_on_neutral")
            sl_roe = st.slider("Stop Loss — ROE (%)", 1, 95, int(cfg["sl_roe"]), 1, key="cfg_sl_roe")
            tp_roe = st.slider("Take Profit — ROE (%)", 1, 500, int(cfg["tp_roe"]), 1, key="cfg_tp_roe")
            allow_long = st.checkbox("Allow LONG", bool(cfg["allow_long"]), key="cfg_allow_long")
            allow_short = st.checkbox("Allow SHORT", bool(cfg["allow_short"]), key="cfg_allow_short")

        st.markdown(f"### {selected_tf}")
        c1, c2, c3 = st.columns(3)
        with c1:
            fast = st.slider("EMA fast", 2, 100, int(base["ema_fast"]), 1, key=f"ema_fast_{selected_tf}")
        with c2:
            slow = st.slider("EMA slow", 3, 300, int(base["ema_slow"]), 1, key=f"ema_slow_{selected_tf}")
        with c3:
            adx = st.number_input("Min ADX", 0.0, 100.0, float(base["adx_threshold"]), key=f"adx_threshold_{selected_tf}")

        st.markdown("#### RSI")
        r1, r2, r3 = st.columns(3)
        with r1:
            rsi_period = st.number_input("RSI period", 2, 100, int(base.get("rsi_period", 14)), 1, key=f"rsi_period_{selected_tf}")
        with r2:
            rsi_long_min = st.number_input("RSI LONG min", 0.0, 100.0, float(base.get("rsi_long_min", 45.0)), 1.0, key=f"rsi_long_min_{selected_tf}")
        with r3:
            rsi_long_max = st.number_input("RSI LONG max", 0.0, 100.0, float(base.get("rsi_long_max", 75.0)), 1.0, key=f"rsi_long_max_{selected_tf}")
        r4, r5 = st.columns(2)
        with r4:
            rsi_short_min = st.number_input("RSI SHORT min", 0.0, 100.0, float(base.get("rsi_short_min", 25.0)), 1.0, key=f"rsi_short_min_{selected_tf}")
        with r5:
            rsi_short_max = st.number_input("RSI SHORT max", 0.0, 100.0, float(base.get("rsi_short_max", 55.0)), 1.0, key=f"rsi_short_max_{selected_tf}")

        save = st.form_submit_button("SAVE / ZAPISZ", use_container_width=True)
        if save:
            if fast >= slow:
                st.error("EMA fast must be < EMA slow.")
            elif rsi_long_min >= rsi_long_max:
                st.error("RSI LONG min must be < max.")
            elif rsi_short_min >= rsi_short_max:
                st.error("RSI SHORT min must be < max.")
            else:
                cfg.update(
                    exchange=exchange_name,
                    market_type=market_type,
                    scan_limit_count=scan_limit,
                    timeframes=timeframes or ["4h", "1d"],
                    candle_limit=candle_limit,
                    risk_usdt=risk,
                    max_notional_usdt=max_notional,
                    max_positions=int(max_positions),
                    max_leverage=int(max_leverage),
                    enable_roe=enable_roe,
                    close_on_neutral=close_on_neutral_cfg,
                    sl_roe=float(sl_roe),
                    tp_roe=float(tp_roe),
                    allow_long=allow_long,
                    allow_short=allow_short,
                )
                cfg["tf_settings"][selected_tf] = {
                    "ema_fast": int(fast),
                    "ema_slow": int(slow),
                    "adx_threshold": float(adx),
                    "rsi_period": int(rsi_period),
                    "rsi_long_min": float(rsi_long_min),
                    "rsi_long_max": float(rsi_long_max),
                    "rsi_short_min": float(rsi_short_min),
                    "rsi_short_max": float(rsi_short_max),
                    "rsi_min": float(base.get("rsi_min", 30.0)),
                    "rsi_max": float(base.get("rsi_max", 70.0)),
                }
                save_cfg(cfg)
                exchange_client.clear()
                get_candles.clear()
                st.cache_data.clear()
                gc.collect()
                st.success("OK")
                st.rerun()


# -------------------- Połączenie API --------------------

if page == tr("page_api"):
    st.subheader(tr("page_api"))
    with st.form("credentials"):
        exchange_choice = st.selectbox("Exchange / Giełda", ["bitget", "binanceusdm", "bybit", "okx"], index=(["bitget", "binanceusdm", "bybit", "okx"].index(ex_id) if ex_id in ["bitget", "binanceusdm", "bybit", "okx"] else 0))
        api_key_input = st.text_input("API Key", value=api_key_saved, type="password")
        secret_input = st.text_input("Secret Key", value=secret_saved, type="password")
        passphrase_input = st.text_input("Passphrase", value=passphrase_saved, type="password")
        submit_creds = st.form_submit_button("SAVE API KEYS / ZAPISZ KLUCZE", use_container_width=True)
        if submit_creds:
            if not current_user_id:
                st.error("Login required.")
            else:
                save_creds(current_user_id, exchange_choice, api_key_input.strip(), secret_input.strip(), passphrase_input.strip())
                exchange_client.clear()
                st.success("OK")
                st.rerun()


# -------------------- Dziennik --------------------

if page == tr("page_logs"):
    st.subheader(tr("page_logs"))
    col_del1, col_del2 = st.columns([4, 1])
    with col_del2:
        if st.button("Clear / Wyczyść", use_container_width=True):
            try:
                with db() as con:
                    con.execute("DELETE FROM events")
                    con.commit()
                st.rerun()
            except Exception as exc:
                st.error(f"Error: {exc}")
    try:
        with db() as con:
            rows = con.execute("SELECT ts, level, message FROM events ORDER BY id DESC LIMIT 100").fetchall()
            if rows:
                st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)
            else:
                st.info("No log entries.")
    except Exception as exc:
        st.error(f"Error: {exc}")


# -------------------- Regulamin i Instrukcja --------------------

if page == tr("page_guide"):
    st.subheader(tr("page_guide"))
    if get_lang() == "en":
        st.markdown("""
        ### Welcome to Bitget-SaaS Futures

        Automated futures trading application.
        - **Volume Scanner:** Scans selected top USDT pairs on configured timeframes.
        - **Neutral / Reversal Exit:** Closes open positions when the trend signal turns NEUTRAL or reverses direction.
        - **Paper Mode:** Simulates signals without placing live orders on the exchange.
        - **Auto-Trade:** Automatically opens and manages positions 24/7.
        """)
    else:
        st.markdown("""
        ### Witaj w Bitget-SaaS Futures

        System automatycznego handlu kontraktami futures.
        - **Skaner Wolumenowy:** Analizuje wybraną liczbę topowych kryptowalut o największym obrocie USDT na zaznaczonych interwałach.
        - **Zamknięcie na NEUTRALNY / Odwrócenie:** Zamyka otwartą pozycję, gdy sygnał trendu przechodzi w `NEUTRALNY` lub zmienia kierunek na przeciwny.
        - **Tryb Paper:** Pozwala testować sygnały bez otwierania prawdziwych pozycji na giełdzie.
        - **Auto-Trade:** Po włączeniu bot automatycznie otwiera i zamyka pozycje 24/7.
        """)


# -------------------- Panel Administratora --------------------

if page == tr("page_admin") and is_user_admin():
    st.subheader(tr("admin_h3"))
    try:
        with db() as con:
            users = con.execute("SELECT id, username, email, stripe_paid, subscription FROM users ORDER BY id ASC").fetchall()
        if users:
            df_users = pd.DataFrame([dict(u) for u in users])
            st.dataframe(df_users, use_container_width=True, hide_index=True)

            col_act, col_del = st.columns(2)
            with col_act:
                selected_uid = st.number_input(tr("admin_activate_lbl"), min_value=1, step=1, key="admin_act_uid")
                if st.button(tr("admin_activate_btn"), use_container_width=True):
                    with db() as con:
                        con.execute("UPDATE users SET stripe_paid=1 WHERE id=?", (int(selected_uid),))
                        con.commit()
                    st.success(f"ID: {selected_uid}")
                    st.rerun()

            with col_del:
                st.markdown(f"#### {tr('admin_delete_h4')}")
                del_uid = st.number_input(tr("admin_delete_lbl"), min_value=1, step=1, key="admin_del_uid")
                del_confirm = st.checkbox(tr("admin_delete_confirm"), key="admin_del_confirm")
                if st.button(tr("admin_delete_btn"), use_container_width=True):
                    if not del_confirm:
                        st.warning(tr("admin_delete_missing"))
                    else:
                        ok, msg = delete_user_account(int(del_uid))
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)
        else:
            st.info("No registered users.")
    except Exception as exc:
        st.error(f"Admin panel error: {exc}")


# -------------------- AUTONOMICZNY WĄTEK TŁA (24/7) --------------------

def background_loop():
    while True:
        try:
            time.sleep(20)
            cfg = load_cfg()
            if not cfg.get("auto_trade", False):
                continue

            with db() as con:
                cred = con.execute("SELECT user_id, exchange, api_key, secret, password FROM user_credentials WHERE api_key IS NOT NULL AND api_key != '' LIMIT 1").fetchone()

            if not cred:
                continue

            ex_id_bg = cred["exchange"] or cfg["exchange"]
            client = exchange_client(ex_id_bg, cred["api_key"], cred["secret"], cred["password"], cfg["market_type"])

            active = active_positions(client)
            if not cfg.get("paper_mode", True) and active:
                for msg in manage_position_exits(client, active, cfg):
                    event("TRADE", msg)
                active = active_positions(client)

            scan_limit = int(cfg.get("scan_limit_count", 10))
            ranked = ranked_symbols(client, scan_limit, from_bg=True)
            symbols = [x[0] for x in ranked]
            volume_map = dict(ranked)
            live_prices = fetch_live_prices(client, symbols)

            tfs = [tf for tf in cfg.get("timeframes", ["4h", "1d"]) if tf in TF_OPTIONS]

            all_signals = {}
            valid_signals = []

            for symbol in symbols:
                live_px = live_prices.get(symbol)
                for tf in tfs:
                    res = signal_for_symbol(cfg, symbol, tf)
                    res["volume_24h_usdt"] = volume_map.get(symbol, 0.0)
                    if live_px and live_px > 0:
                        res["price"] = live_px

                    if symbol not in all_signals:
                        all_signals[symbol] = res["signal"]
                    elif res["signal"] in ("LONG", "SHORT"):
                        all_signals[symbol] = res["signal"]

                    if res["signal"] in ("LONG", "SHORT"):
                        valid_signals.append(res)

            manage_neutral_exits(client, active, all_signals, cfg)

            active = active_positions(client)
            max_pos = int(cfg.get("max_positions", 3))

            valid_signals.sort(key=lambda x: x.get("volume_24h_usdt", 0), reverse=True)

            seen_symbols = set()
            unique_signals = []
            for s in valid_signals:
                if s["symbol"] not in seen_symbols and s["symbol"] in symbols:
                    seen_symbols.add(s["symbol"])
                    unique_signals.append(s)

            for item in unique_signals:
                current_positions = active_positions(client)
                if len(current_positions) >= max_pos:
                    break
                sym = item["symbol"]
                sig = item["signal"]
                price = live_prices.get(sym) or item["price"]

                if any(p.get("symbol") == sym for p in current_positions):
                    continue
                if pair_cooldown_remaining(sym) > 0:
                    continue

                free, total = balance_usdt(client, current_positions)
                if free < MIN_ORDER_NOTIONAL_USDT:
                    continue

                qty, notional = calc_qty(client, sym, total, free, price, cfg)
                if qty > 0 and notional >= MIN_ORDER_NOTIONAL_USDT:
                    try:
                        client.set_leverage(int(cfg["max_leverage"]), sym)
                    except Exception:
                        pass
                    order_side = "buy" if sig == "LONG" else "sell"
                    if cfg.get("paper_mode", True):
                        event("TRADE", f"[BG PAPER] {sig} {sym} @ {price} ({notional:.2f} USDT)")
                    else:
                        ord_res = market_order(client, sym, order_side, qty, reference_price=price)
                        event("TRADE", f"[BG REAL] Otwarto {sig} na {sym} (ID: {ord_res.get('id')})")
                    set_pair_cooldown(sym, "AUTO_OPEN", 1800)
        except Exception as exc:
            logging.exception("Błąd w wątku tła: %s", exc)
        finally:
            gc.collect()


if "bg_thread_started" not in st.session_state:
    st.session_state["bg_thread_started"] = True
    t = threading.Thread(target=background_loop, daemon=True)
    t.start()

