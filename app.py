"""
Early Warning System — Monitoring Berita Negatif Dana Pensiun
=============================================================
Streamlit application for monitoring negative Pension Fund news from Google News,
with AI-powered risk categorization, summarization, and sentiment analysis
using the Gemini API. Designed for senior auditors assessing pension fund health.

Author : Senior Auditor Tools
Stack  : Streamlit · Google News RSS · newspaper3k · trafilatura · Gemini API · xlsxwriter
"""

import streamlit as st
from google import genai
import feedparser
import requests
from urllib.parse import quote_plus
from googlenewsdecoder import gnewsdecoder
from newspaper import Article
import trafilatura
import json
import pandas as pd
from datetime import datetime, date, timedelta
from io import BytesIO
import time
import re
import base64

# ─────────────────────────────────────────────────────────────
# Page Configuration
# ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Sistem Web Scraping Berita Dana Pensiun",
    page_icon="🔴",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────────────────────
# Custom CSS
# ─────────────────────────────────────────────────────────────
st.markdown(
    """
<style>
/* ── Global ── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

/* ── Header banner ── */
.hero-banner {
    background: linear-gradient(135deg, #8B0000 0%, #B22222 50%, #DC143C 100%);
    padding: 2.2rem 2rem;
    border-radius: 14px;
    margin-bottom: 1.6rem;
    text-align: center;
    border: 1px solid rgba(255,255,255,0.15);
    box-shadow: 0 8px 32px rgba(139,0,0,0.3);
}
.hero-banner h1 {
    color: #FFFFFF;
    font-size: 2rem;
    font-weight: 800;
    margin-bottom: 0.3rem;
}
.hero-banner p {
    color: #FFD6D6;
    font-size: 0.95rem;
    margin: 0;
}

/* ── Metric cards ── */
.metric-row { display: flex; gap: 1rem; margin-bottom: 1.4rem; }
.metric-card {
    flex: 1;
    background: #FFFFFF;
    border: 1px solid #E0E0E0;
    border-radius: 12px;
    padding: 1.1rem 1rem;
    text-align: center;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
}
.metric-card .num {
    font-size: 2rem;
    font-weight: 800;
    color: #1a1a2e;
}
.metric-card .label { color: #666; font-size: 0.82rem; margin-top: 2px; font-weight: 500; }

/* ── Sentiment badges ── */
.badge { padding: 4px 14px; border-radius: 20px; font-size: 0.78rem; font-weight: 600; display: inline-block; }
.badge-positive { background: #d4edda; color: #155724; }
.badge-neutral  { background: #fff3cd; color: #856404; }
.badge-negative { background: #f8d7da; color: #721c24; }

/* ── Sidebar ── */
section[data-testid="stSidebar"] {
    background: #F8F9FA;
    border-right: 1px solid #DEE2E6;
}
section[data-testid="stSidebar"] .stMarkdown h1,
section[data-testid="stSidebar"] .stMarkdown h2,
section[data-testid="stSidebar"] .stMarkdown h3,
section[data-testid="stSidebar"] .stMarkdown h4 { color: #8B0000; }

/* ── Primary button ── */
button[kind="primary"], .stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #B22222, #DC143C) !important;
    color: #FFFFFF !important;
    border: none !important;
    font-weight: 700 !important;
    letter-spacing: 0.4px;
}

/* ── Dataframe tweaks ── */
.stDataFrame { border-radius: 10px; overflow: hidden; }
</style>
""",
    unsafe_allow_html=True,
)

# ─────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────
AVAILABLE_MODELS = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-2.5-flash-lite"]
DEFAULT_MODEL = "gemini-2.5-flash"
API_DELAY = 4          # seconds between Gemini calls (rate-limit guard)
MAX_ARTICLE_CHARS = 4000  # truncation limit sent to Gemini
MIN_TEXT_LENGTH = 100     # minimum chars to consider extraction valid
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

# ─────────────────────────────────────────────────────────────
# Early Warning — Negative Keywords & Risk Categories
# ─────────────────────────────────────────────────────────────
NEGATIVE_KEYWORDS = [
    "korupsi dana pensiun",
    "penggelapan dana pensiun",
    "penyelewengan dana pensiun",
    "penyalahgunaan dana pensiun",
    "fraud dana pensiun",
    "telat bayar pensiun",
    "gagal bayar pensiun",
    "gagal cair pensiun",
    "pensiun macet",
    "pensiun tidak dibayar",
    "tunggakan dana pensiun",
    "mangkir bayar pensiun",
    "dana pensiun rugi",
    "investasi dana pensiun rugi",
    "dana pensiun defisit",
    "kerugian dana pensiun",
    "dana pensiun bermasalah",
    "dana pensiun bangkrut",
    "dana pensiun pailit",
    "dana pensiun dibekukan",
    "sanksi dana pensiun",
    "OJK dana pensiun pelanggaran",
    "tindak pidana dana pensiun",
    "dana pensiun dicabut izin",
]

RISK_CATEGORIES = {
    "Fraud & Korupsi": ["korupsi", "penggelapan", "penyelewengan", "penyalahgunaan", "fraud", "tindak pidana", "suap", "gratifikasi"],
    "Gagal Bayar": ["telat bayar", "gagal bayar", "gagal cair", "macet", "tidak dibayar", "mangkir", "tunggakan"],
    "Kerugian Investasi": ["rugi", "defisit", "investasi gagal", "kerugian", "merosot", "anjlok", "merugi"],
    "Sanksi & Regulasi": ["sanksi", "dibekukan", "dicabut izin", "OJK", "pelanggaran", "teguran", "denda"],
    "Mismanagement": ["bermasalah", "bangkrut", "pailit", "gagal kelola", "salah kelola", "tidak transparan"],
}

# ─────────────────────────────────────────────────────────────
# Gemini API – secure key from secrets.toml
# ─────────────────────────────────────────────────────────────
try:
    GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
except (FileNotFoundError, KeyError):
    GEMINI_API_KEY = None

if not GEMINI_API_KEY:
    st.error("⚠️ **GEMINI_API_KEY** tidak ditemukan.")
    st.info(
        "Buat file `.streamlit/secrets.toml` dengan isi:\n\n"
        '```\nGEMINI_API_KEY = "your-api-key-here"\n```'
    )
    st.stop()

gemini_client = genai.Client(api_key=GEMINI_API_KEY)


# ═════════════════════════════════════════════════════════════
# Helper Functions
# ═════════════════════════════════════════════════════════════


def fetch_news_single(query: str, start: date, end: date) -> list[dict]:
    """
    Fetch news from Google News RSS feed for a single query.
    Returns list of dicts with keys: title, url, published date, keyword.
    """
    date_query = f'{query} after:{start.isoformat()} before:{(end + timedelta(days=1)).isoformat()}'
    encoded = quote_plus(date_query)
    rss_url = f"https://news.google.com/rss/search?q={encoded}&hl=id&gl=ID&ceid=ID:id"

    try:
        resp = requests.get(rss_url, headers=HTTP_HEADERS, timeout=20)
        resp.raise_for_status()
    except Exception:
        return []

    feed = feedparser.parse(resp.text)
    articles = []
    for entry in feed.entries:
        articles.append({
            "title": entry.get("title", "Tanpa Judul"),
            "url": entry.get("link", ""),
            "published date": entry.get("published", ""),
            "keyword": query,
        })
    return articles


def fetch_news_multi(keywords: list[str], start: date, end: date, progress_callback=None) -> list[dict]:
    """
    Fetch news for multiple keywords, deduplicate by URL.
    """
    seen_urls = set()
    all_articles = []
    for i, kw in enumerate(keywords):
        if progress_callback:
            progress_callback(i, len(keywords), kw)
        results = fetch_news_single(kw, start, end)
        for art in results:
            url = art["url"]
            if url not in seen_urls:
                seen_urls.add(url)
                all_articles.append(art)
        time.sleep(0.5)  # polite delay between RSS requests
    return all_articles


def resolve_url(google_url: str) -> str:
    """Decode Google News redirect URL to actual article URL."""
    if "news.google.com" not in google_url:
        return google_url

    # Method 1: googlenewsdecoder (most reliable)
    try:
        decoded = gnewsdecoder(google_url)
        if decoded.get("status") and decoded.get("decoded_url"):
            return decoded["decoded_url"]
    except Exception:
        pass

    # Method 2: HTTP redirect fallback
    try:
        r = requests.get(
            google_url, headers=HTTP_HEADERS,
            timeout=12, allow_redirects=True,
        )
        if "news.google.com" not in r.url:
            return r.url
    except Exception:
        pass

    return google_url


def extract_text(url: str) -> tuple[str | None, str]:
    """
    Extract main article body.
    Tries newspaper3k → trafilatura → requests+trafilatura.
    Returns *(text, resolved_url)*.
    """
    # Resolve Google News redirect first
    resolved = resolve_url(url)

    # ── Method 1: newspaper3k with custom User-Agent ──
    try:
        art = Article(resolved)
        art.config.browser_user_agent = HTTP_HEADERS["User-Agent"]
        art.download()
        art.parse()
        if art.text and len(art.text.strip()) >= MIN_TEXT_LENGTH:
            return art.text.strip(), resolved
    except Exception:
        pass

    # ── Method 2: trafilatura (its own downloader) ──
    try:
        html = trafilatura.fetch_url(resolved)
        if html:
            body = trafilatura.extract(html)
            if body and len(body.strip()) >= MIN_TEXT_LENGTH:
                return body.strip(), resolved
    except Exception:
        pass

    # ── Method 3: download with browser headers → trafilatura parse ──
    try:
        resp = requests.get(resolved, headers=HTTP_HEADERS, timeout=15)
        if resp.status_code == 200 and len(resp.text) > 500:
            body = trafilatura.extract(resp.text)
            if body and len(body.strip()) >= MIN_TEXT_LENGTH:
                return body.strip(), resolved
    except Exception:
        pass

    return None, resolved


def call_gemini(text: str, model_name: str, retries: int = 2) -> dict | None:
    """
    Ask Gemini to analyze pension fund news for early warning signals.
    Risk-focused prompt designed for senior auditor surveillance.
    Returns parsed dict or *None* on failure.
    """
    risk_cats = ", ".join(RISK_CATEGORIES.keys())
    prompt = (
        "Anda adalah AUDITOR SENIOR Dana Pensiun Indonesia yang sedang melakukan "
        "surveillance berita untuk Sistem Web Scraping Berita Dana Pensiun penilaian tingkat kesehatan dana pensiun.\n\n"
        f"Teks Berita:\n---\n{text[:MAX_ARTICLE_CHARS]}\n---\n\n"
        "Analisis berita di atas dan respons HANYA JSON berikut (tanpa teks lain):\n"
        "{\n"
        '  "is_relevant": true/false (apakah berita terkait dana pensiun/program pensiun/jaminan hari tua),\n'
        '  "fund_name_mentioned": "nama dana pensiun yang disebut, atau Umum jika tidak spesifik",\n'
        '  "summary": "Rangkuman 2-3 kalimat FOKUS pada isu/masalah/risiko yang teridentifikasi",\n'
        '  "sentiment": "Positive" / "Neutral" / "Negative",\n'
        f'  "risk_category": salah satu dari [{risk_cats}, Tidak Ada Risiko],\n'
        '  "risk_indicators": ["daftar keyword risiko yang terdeteksi dalam berita"],\n'
        '  "recommended_action": "saran tindak lanjut singkat untuk auditor"\n'
        "}\n\n"
        "ATURAN PENTING:\n"
        "- is_relevant = true jika berita membahas dana pensiun, program pensiun, DPLK, DPPK, "
        "jaminan hari tua, atau entitas terkait pengelolaan dana pensiun.\n"
        "- PRIORITASKAN berita bersentimen NEGATIF — indikasi korupsi, penggelapan, gagal bayar, "
        "kerugian investasi, sanksi regulator, mismanagement.\n"
        "- Jika berita positif/netral tapi tetap relevan dengan dana pensiun, tetap is_relevant = true.\n"
        '- Jika is_relevant false, isi field lain dengan string kosong "" atau array kosong [].'
    )

    for attempt in range(retries + 1):
        try:
            resp = gemini_client.models.generate_content(
                model=model_name, contents=prompt
            )
            raw = resp.text.strip()

            # strip markdown fences
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\s*\n?", "", raw)
                raw = re.sub(r"\n?\s*```$", "", raw)

            return json.loads(raw)

        except json.JSONDecodeError:
            if attempt < retries:
                time.sleep(2)
                continue
            return None
        except Exception as exc:
            err = str(exc).lower()
            if "429" in err or "resource_exhausted" in err or "quota" in err:
                if "limit: 0" in err or attempt == retries:
                    st.error(
                        f"🚫 **Quota habis** untuk model `{model_name}`. "
                        "Coba pilih model lain di sidebar, atau tunggu quota reset (biasanya 1 menit / 1 hari)."
                    )
                    return "QUOTA_EXHAUSTED"
                wait = API_DELAY * (attempt + 2)
                st.toast(f"⏳ Rate-limit – menunggu {wait}s …")
                time.sleep(wait)
            elif attempt < retries:
                time.sleep(2)
            else:
                st.warning(f"Gemini error: {exc}")
                return None
    return None


def build_excel(df: pd.DataFrame) -> BytesIO:
    """Return a BytesIO buffer containing a professionally formatted .xlsx."""
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as writer:
        df.to_excel(writer, sheet_name="Monitoring Berita", index=False, startrow=2)

        wb = writer.book
        ws = writer.sheets["Monitoring Berita"]

        # ── Formats ──
        hdr_fmt = wb.add_format(
            {
                "bold": True,
                "text_wrap": True,
                "valign": "vcenter",
                "align": "center",
                "fg_color": "#0f3460",
                "font_color": "#FFFFFF",
                "border": 1,
                "font_size": 11,
                "font_name": "Calibri",
            }
        )
        cell_fmt = wb.add_format(
            {
                "text_wrap": True,
                "valign": "top",
                "border": 1,
                "font_size": 10,
                "font_name": "Calibri",
            }
        )
        link_fmt = wb.add_format(
            {
                "text_wrap": True,
                "valign": "top",
                "border": 1,
                "font_size": 10,
                "font_color": "#0563C1",
                "underline": True,
                "font_name": "Calibri",
            }
        )
        title_fmt = wb.add_format(
            {
                "bold": True,
                "font_size": 14,
                "align": "center",
                "valign": "vcenter",
                "font_name": "Calibri",
                "font_color": "#0f3460",
            }
        )
        pos_fmt = wb.add_format({"bg_color": "#d4edda", "border": 1, "font_size": 10,
                                  "align": "center", "valign": "top", "font_name": "Calibri"})
        neu_fmt = wb.add_format({"bg_color": "#fff3cd", "border": 1, "font_size": 10,
                                  "align": "center", "valign": "top", "font_name": "Calibri"})
        neg_fmt = wb.add_format({"bg_color": "#f8d7da", "border": 1, "font_size": 10,
                                  "align": "center", "valign": "top", "font_name": "Calibri"})

        # column widths
        widths = [5, 24, 38, 15, 55, 35, 14]
        for i, w in enumerate(widths):
            ws.set_column(i, i, w, cell_fmt)

        # title row
        ws.merge_range(0, 0, 0, len(df.columns) - 1,
                       "Sistem Web Scraping Berita Dana Pensiun", title_fmt)
        ws.set_row(0, 30)

        # subtitle row with generation timestamp
        sub_fmt = wb.add_format({"italic": True, "font_size": 9, "align": "center",
                                  "font_color": "#666666", "font_name": "Calibri"})
        ws.merge_range(1, 0, 1, len(df.columns) - 1,
                       f"Dibuat: {datetime.now().strftime('%d %B %Y %H:%M')}", sub_fmt)

        # headers
        for col_idx, col_name in enumerate(df.columns):
            ws.write(2, col_idx, col_name, hdr_fmt)

        # data rows
        for r in range(len(df)):
            for c, col_name in enumerate(df.columns):
                val = df.iloc[r, c]
                if col_name == "Link Sumber" and isinstance(val, str) and val.startswith("http"):
                    ws.write_url(r + 3, c, val, link_fmt, string=val[:60] + "…" if len(val) > 60 else val)
                elif col_name == "Sentimen":
                    fmt_map = {"Positive": pos_fmt, "Neutral": neu_fmt, "Negative": neg_fmt}
                    ws.write(r + 3, c, val, fmt_map.get(val, cell_fmt))
                else:
                    ws.write(r + 3, c, val, cell_fmt)

        # freeze panes
        ws.freeze_panes(3, 0)
        ws.autofilter(2, 0, 2 + len(df), len(df.columns) - 1)

    buf.seek(0)
    return buf


# ═════════════════════════════════════════════════════════════
# UI  –  Hero Banner
# ═════════════════════════════════════════════════════════════
st.markdown(
    '<div class="hero-banner">'
    "<h1>🔴 Sistem Web Scraping Berita Dana Pensiun</h1>"
    "<p>Surveillance berita negatif otomatis · Kategorisasi risiko AI (Gemini) · Ekspor laporan Excel</p>"
    "</div>",
    unsafe_allow_html=True,
)

# ═════════════════════════════════════════════════════════════
# Sidebar – Inputs
# ═════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("### 🔧 Pengaturan Pencarian")

    st.markdown("#### 🏢 Dana Pensiun Target")
    pension_fund_name = st.text_input(
        "Nama Dana Pensiun (opsional)",
        placeholder="cth: Dana Pensiun Telkom",
        help="Kosongkan untuk memantau semua dana pensiun. Isi untuk fokus pada satu DP tertentu.",
    )

    st.markdown("#### 🔑 Keyword Pencarian")
    keyword_mode = st.radio(
        "Mode Pencarian",
        options=["Keyword Negatif (Recommended)", "Custom Keyword"],
        index=0,
        help="Gunakan keyword negatif bawaan atau masukkan keyword sendiri.",
    )

    if keyword_mode == "Keyword Negatif (Recommended)":
        selected_keywords = st.multiselect(
            "Pilih Keyword Negatif",
            options=NEGATIVE_KEYWORDS,
            default=NEGATIVE_KEYWORDS[:5],
            help="Pilih keyword negatif yang ingin dicari. Lebih banyak = lebih banyak berita tapi lebih lama.",
        )
        if st.checkbox("Pilih Semua Keyword", value=False):
            selected_keywords = NEGATIVE_KEYWORDS
    else:
        custom_kw = st.text_area(
            "Masukkan Keyword (satu per baris)",
            value="korupsi dana pensiun\ngagal bayar pensiun\ndana pensiun bermasalah",
            height=120,
        )
        selected_keywords = [kw.strip() for kw in custom_kw.strip().split("\n") if kw.strip()]

    st.markdown("#### 📅 Rentang Tanggal")
    col_d1, col_d2 = st.columns(2)
    with col_d1:
        start_date = st.date_input("Mulai", value=date.today() - timedelta(days=30))
    with col_d2:
        end_date = st.date_input("Akhir", value=date.today())

    st.markdown("#### 🏷️ Filter Hasil")
    sentiment_options = ["All", "Negative", "Neutral", "Positive", "-"]
    sentiment_filter = st.multiselect(
        "Filter Sentimen",
        options=sentiment_options,
        default=["All"],
        help="Pilih 'All' untuk semua. '-' = berita yang belum dianalisis AI (quota habis).",
    )

    risk_cat_options = ["All"] + list(RISK_CATEGORIES.keys())
    risk_filter = st.multiselect(
        "Filter Kategori Risiko",
        options=risk_cat_options,
        default=["All"],
        help="Filter berdasarkan kategori risiko.",
    )

    st.markdown("#### 🤖 Model Gemini")
    selected_model = st.selectbox(
        "Pilih Model",
        options=AVAILABLE_MODELS,
        index=0,
        help="Jika quota habis, coba model lain.",
    )

    st.markdown("#### 📊 Jumlah Data")
    max_articles = st.slider(
        "Maks. Berita Diproses",
        min_value=5,
        max_value=100,
        value=20,
        step=5,
        help="Batasi jumlah berita yang diproses untuk hemat quota API.",
    )

    st.divider()
    process_btn = st.button("🚀 Mulai Surveillance", type="primary", use_container_width=True)

    st.divider()
    with st.expander("ℹ️ Cara Kerja EWS", expanded=False):
        st.markdown(
            "1. Cari berita dari **multiple keyword negatif** di Google News.\n"
            "2. Deduplikasi & ekstrak teks artikel.\n"
            "3. AI Gemini **menganalisis risiko**: kategori, indikator, dan rekomendasi.\n"
            "4. Tampilkan hasil fokus **sentimen negatif** & unduh Excel."
        )

# ═════════════════════════════════════════════════════════════
# Main Processing
# ═════════════════════════════════════════════════════════════
if process_btn:
    # ── Validations ──
    if not selected_keywords:
        st.error("⚠️ Pilih minimal satu keyword pencarian.")
        st.stop()
    if start_date > end_date:
        st.error("⚠️ Tanggal mulai harus sebelum tanggal akhir.")
        st.stop()

    # Build combined queries: fund name + each keyword
    fund_name = pension_fund_name.strip()
    if fund_name:
        search_queries = [f'"{fund_name}" {kw}' for kw in selected_keywords]
        st.info(f'🔍 Mencari berita **"{fund_name}"** dengan **{len(selected_keywords)} keyword** negatif …')
    else:
        search_queries = selected_keywords
        st.info(f"🔍 Mencari berita industri dana pensiun dengan **{len(selected_keywords)} keyword** negatif …")

    # ── Step 1: Multi-keyword fetch from Google News ──
    with st.status(f"📡 Mengambil berita dari {len(search_queries)} query …", expanded=True) as status:
        def update_fetch(i, total, kw):
            status.update(label=f"📡 [{i+1}/{total}] Mencari: {kw[:60]} …")

        raw_articles = fetch_news_multi(search_queries, start_date, end_date, progress_callback=update_fetch)
        status.update(label=f"✅ Ditemukan **{len(raw_articles)}** berita unik dari {len(search_queries)} query.", state="complete")

    if not raw_articles:
        st.warning("Tidak ada berita ditemukan. Coba tambah keyword atau perluas rentang tanggal.")
        st.stop()

    # Limit to user-selected max
    total_found = len(raw_articles)
    raw_articles = raw_articles[:max_articles]
    if total_found > max_articles:
        st.info(f"📊 Memproses **{max_articles}** dari {total_found} berita yang ditemukan.")

    # ── Step 2 & 3: Extract text + Gemini summarization ──
    results: list[dict] = []
    progress = st.progress(0, text="Memproses artikel…")
    log_container = st.expander("📋 Log Pemrosesan", expanded=False)
    quota_exhausted = False  # track quota status

    total = len(raw_articles)
    for idx, art in enumerate(raw_articles):
        title = art.get("title", "Tanpa Judul")
        url = art.get("url", "")
        pub_date = art.get("published date", "")
        keyword_used = art.get("keyword", "")
        pct = (idx + 1) / total
        progress.progress(pct, text=f"[{idx+1}/{total}] {title[:60]}…")

        # ── Extract text ──
        text, resolved_url = extract_text(url)
        if not text:
            log_container.warning(f"⏭️ Gagal ekstrak: {title[:80]}")
            continue

        log_container.info(f"📝 Teks diekstrak ({len(text)} chars): {title[:80]}")

        # ── Parse date ──
        try:
            parsed_date = datetime.strptime(pub_date[:25], "%a, %d %b %Y %H:%M:%S").strftime("%Y-%m-%d")
        except Exception:
            parsed_date = pub_date[:10] if pub_date else "-"

        # ── Gemini summarization (only if quota available) ──
        summary = ""
        sentiment = ""
        risk_category = ""
        fund_mentioned = ""
        risk_indicators = ""
        recommended_action = ""

        if not quota_exhausted:
            analysis = call_gemini(text, selected_model)
            if analysis == "QUOTA_EXHAUSTED":
                quota_exhausted = True
                log_container.error("🛑 Quota API habis – berita tetap ditampilkan tanpa rangkuman AI.")
                summary = "⚠️ Quota Gemini habis"
                sentiment = "-"
                risk_category = "-"
                fund_mentioned = fund_name if fund_name else "-"
                risk_indicators = "-"
                recommended_action = "Tunggu quota reset, lalu proses ulang"
            elif analysis is None:
                log_container.warning(f"⚠️ Gemini gagal: {title[:80]}")
                summary = "⚠️ Gagal diproses AI"
                sentiment = "-"
                risk_category = "-"
                fund_mentioned = fund_name if fund_name else "-"
                risk_indicators = "-"
                recommended_action = "-"
            else:
                summary = analysis.get("summary", "")
                sentiment = analysis.get("sentiment", "Neutral")
                if sentiment not in ("Positive", "Neutral", "Negative"):
                    sentiment = "Neutral"
                # SKIP if not Negative — we only want negative news
                if sentiment != "Negative":
                    log_container.write(f"❌ Bukan negatif ({sentiment}): {title[:70]}")
                    continue
                risk_category = analysis.get("risk_category", "Tidak Ada Risiko")
                fund_mentioned = analysis.get("fund_name_mentioned", "Umum")
                ri = analysis.get("risk_indicators", [])
                risk_indicators = ", ".join(ri) if isinstance(ri, list) else str(ri)
                recommended_action = analysis.get("recommended_action", "")
        else:
            # Quota already exhausted — still add article without AI
            summary = "⚠️ Quota Gemini habis"
            sentiment = "-"
            risk_category = "-"
            fund_mentioned = fund_name if fund_name else "-"
            risk_indicators = "-"
            recommended_action = "Tunggu quota reset, lalu proses ulang"

        results.append(
            {
                "Judul": title,
                "Tanggal": parsed_date,
                "Dana Pensiun": fund_mentioned,
                "Rangkuman": summary,
                "Link": resolved_url,
                "Sentimen": sentiment,
                "Kategori Risiko": risk_category,
                "Indikator Risiko": risk_indicators,
                "Rekomendasi": recommended_action,
                "Keyword": keyword_used,
            }
        )

        emoji = "🔴" if sentiment == "Negative" else ("🟡" if sentiment in ("Neutral", "-") else "🟢")
        log_container.success(f"{emoji} [{sentiment}] {title[:70]}")

        # Rate-limit delay (only if Gemini was called)
        if not quota_exhausted and idx < total - 1:
            time.sleep(API_DELAY)

    progress.empty()

    # ── Step 4: Save results to session_state ──
    if not results:
        st.warning("Tidak ada artikel yang cocok keyword. Coba perluas rentang tanggal atau tambah keyword.")
        st.stop()

    df = pd.DataFrame(results)
    st.session_state["ews_results"] = df.copy()
    st.session_state["ews_sentiment_filter"] = sentiment_filter
    st.session_state["ews_risk_filter"] = risk_filter

# ═════════════════════════════════════════════════════════════
# Display Results (persisted via session_state)
# ═════════════════════════════════════════════════════════════
if "ews_results" in st.session_state:
    df = st.session_state["ews_results"].copy()
    s_filter = st.session_state.get("ews_sentiment_filter", ["All"])
    r_filter = st.session_state.get("ews_risk_filter", ["All"])

    # Sentiment filter
    if "All" not in s_filter and s_filter:
        df = df[df["Sentimen"].isin(s_filter)]

    # Risk category filter
    if "All" not in r_filter and r_filter:
        df = df[df["Kategori Risiko"].isin(r_filter)]

    if df.empty:
        st.warning("Tidak ada artikel yang cocok dengan filter.")
    else:
        # Add numbering
        df.insert(0, "No", range(1, len(df) + 1))
        df = df.rename(
            columns={
                "Judul": "Judul Berita",
                "Tanggal": "Tanggal Berita",
                "Rangkuman": "Rangkuman Berita",
                "Link": "Link Sumber",
            }
        )

        # ── Metrics Row ──
        pos_count = len(df[df["Sentimen"] == "Positive"])
        neu_count = len(df[df["Sentimen"] == "Neutral"])
        neg_count = len(df[df["Sentimen"] == "Negative"])
        noai_count = len(df[df["Sentimen"] == "-"])

        risk_counts = df["Kategori Risiko"].value_counts().to_dict()

        st.markdown(
            f"""
        <div class="metric-row">
            <div class="metric-card">
                <div class="num">{len(df)}</div>
                <div class="label">Total Berita</div>
            </div>
            <div class="metric-card">
                <div class="num" style="color:#B22222;">{neg_count}</div>
                <div class="label">⚠️ Negatif</div>
            </div>
            <div class="metric-card">
                <div class="num" style="color:#E67E22;">{neu_count}</div>
                <div class="label">Netral</div>
            </div>
            <div class="metric-card">
                <div class="num" style="color:#27AE60;">{pos_count}</div>
                <div class="label">Positif</div>
            </div>
            <div class="metric-card">
                <div class="num" style="color:#95A5A6;">{noai_count}</div>
                <div class="label">Belum Dianalisis</div>
            </div>
        </div>
        """,
            unsafe_allow_html=True,
        )

        # ── Risk Summary Cards ──
        risk_items = {k: v for k, v in risk_counts.items() if k not in ("Tidak Ada Risiko", "-", "")}
        if risk_items:
            st.markdown("### 🔴 Ringkasan Risiko Terdeteksi")
            risk_cols = st.columns(min(len(risk_items), 5))
            for i, (cat, cnt) in enumerate(sorted(risk_items.items(), key=lambda x: -x[1])):
                with risk_cols[i % len(risk_cols)]:
                    color = "#B22222" if cnt >= 3 else ("#E74C3C" if cnt >= 2 else "#E67E22")
                    st.markdown(
                        f'<div class="metric-card" style="border-left: 4px solid {color};">'
                        f'<div class="num" style="color:{color};">{cnt}</div>'
                        f'<div class="label">{cat}</div></div>',
                        unsafe_allow_html=True,
                    )

        # ── Data Table ──
        st.markdown("### 📊 Hasil Surveillance Early Warning")
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "No": st.column_config.NumberColumn(width="small"),
                "Link Sumber": st.column_config.LinkColumn("Link Sumber", display_text="Buka"),
                "Rangkuman Berita": st.column_config.TextColumn(width="large"),
                "Rekomendasi": st.column_config.TextColumn(width="medium"),
            },
        )

        # ── Excel Download ──
        if "ews_excel_bytes" not in st.session_state or st.session_state.get("ews_excel_len") != len(df):
            excel_buf = build_excel(df)
            st.session_state["ews_excel_bytes"] = excel_buf.getvalue()
            st.session_state["ews_excel_len"] = len(df)
            st.session_state["ews_excel_filename"] = f"EWS_DanaPensiun_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

        b64 = base64.b64encode(st.session_state["ews_excel_bytes"]).decode()
        fn = st.session_state["ews_excel_filename"]
        href = (
            f'<a href="data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,{b64}" '
            f'download="{fn}" '
            f'style="display:inline-block;width:100%;text-align:center;padding:0.75rem 1rem;'
            f'background:linear-gradient(135deg,#B22222,#DC143C);color:#fff;text-decoration:none;'
            f'border-radius:8px;font-weight:700;font-size:0.95rem;font-family:Inter,sans-serif;">'
            f'📥 Unduh Laporan Early Warning ({fn})</a>'
        )
        st.markdown(href, unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────
# Footer
# ─────────────────────────────────────────────────────────────
st.divider()
st.caption("🔴 Sistem Web Scraping Berita Dana Pensiun · Streamlit · Gemini AI · Google News")


