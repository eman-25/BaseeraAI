"""Customer Retention Intelligence - Streamlit app (BaseeraAI | بَصيرة)."""
import base64
import json
import os
from pathlib import Path

import altair as alt
import joblib
import pandas as pd
import streamlit as st

import churn_engine as eng
import churn_lib as lib
from churn_lib import ADDON_SERVICES, AUTOPAY_METHODS

BASE_DIR = Path(__file__).resolve().parent
ART = BASE_DIR / "artifacts"
MODELS_DIR = BASE_DIR / "models"
ASSETS_DIR = BASE_DIR / "assets"

NAVY, TEAL, CYAN, CORAL, GOLD, INK = "#071a2b", "#08b7c7", "#43d7e6", "#E76F51", "#E9C46A", "#10283d"
HOME, ANALYZE, SINGLE, WATCH, PROFILE = "home", "analyze", "single", "watch", "profile"
TIER_COLORS = alt.Scale(domain=["High", "Medium", "Low"], range=[CORAL, GOLD, TEAL])

# رابط صفحة الاندكس (يمكن ضبطه في .streamlit/secrets.toml أو متغيرات البيئة)
try:
    INDEX_URL = st.secrets.get("BASEERA_INDEX_URL", None) or os.getenv("BASEERA_INDEX_URL", "index.html")
except Exception:
    INDEX_URL = os.getenv("BASEERA_INDEX_URL", "index.html")


def logo_data_uri(path: Path):
    if not path.exists():
        return None
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


LOGO_URI = logo_data_uri(ASSETS_DIR / "baseeraai-logo.png")

st.set_page_config(
    page_title="بَصيرة | BaseeraAI",
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# -----------------------------------------------------------------------------
# Query Parameters & Session State (from access.html)
# -----------------------------------------------------------------------------
try:
    _qp = st.query_params
    _confirmed = _qp.get("confirmed") in ("1", "true") or _qp.get("entry") == "1"
    _qp_lang = _qp.get("lang")
    _qp_email = _qp.get("email", "")
    _qp_name = _qp.get("name", "")
except Exception:
    _confirmed, _qp_lang, _qp_email, _qp_name = False, None, "", ""

if "language" not in st.session_state:
    st.session_state.language = "العربية" if _qp_lang == "ar" else "English"
if "nav" not in st.session_state:
    st.session_state.nav = HOME
if "industry" not in st.session_state:
    st.session_state.industry = "Small Business / SME"
if "watchlist" not in st.session_state:
    st.session_state.watchlist = []
if "profile_name" not in st.session_state:
    st.session_state.profile_name = _qp_name.strip() if _qp_name else "Demo User"
if "profile_email" not in st.session_state:
    st.session_state.profile_email = _qp_email.strip() if _qp_email else "—"

# -----------------------------------------------------------------------------
# Localization Dictionary (English & Arabic)
# -----------------------------------------------------------------------------
LANG = {
    "English": {
        "brand_sub": "BaseeraAI",
        "home": "Home",
        "analyze": "Analyze Data",
        "single": "Single Customer",
        "watch": "Watchlist",
        "profile": "Profile",
        "exit": "Exit",
        "lang_toggle": "العربية",
        "hero_badge": "CUSTOMER INTELLIGENCE • POWERED BY AI",
        "hero_title": "See the signals.<br><span class='accent'>Understand your customers.</span>",
        "hero_desc": "BaseeraAI turns customer data into clearer insight—helping teams identify churn risk, understand behavioural patterns, and make more informed retention decisions.",
        "confirmed": "Your access has been confirmed. Welcome to the active BaseeraAI workspace.",
        "cta_analyze": "Analyze my data ↗",
        "cta_demo": "See a live demo",
        "dash_title": "Customer overview",
        "dash_live": "● LIVE INSIGHT",
        "dash_label": "Customer intelligence snapshot",
        "dash_sub": "From data to decisions",
        "dash_m1": "Discover risk",
        "dash_m2": "Understand why",
        "dash_m3": "Take action",
        "how_title": "How it works",
        "trust_text": "Baseera means insight: the ability to understand what the data may be telling us. AI outputs are estimates—not guarantees or proof of causation—and should be reviewed by people before decisions are made.",
        "pillars": [
            ("Foresight | Early signals", "Identify customers with elevated churn-risk estimates early, so teams can prioritise timely follow-up."),
            ("Clarity | Understand drivers", "Explore factors associated with customer behaviour, including contract, billing, tenure, and services."),
            ("Action | Retention priorities", "Turn risk signals into prioritised retention actions that teams can review, test, measure, and refine."),
        ],
        "steps": [
            ("Provide your data", "Upload a supported CSV or Excel file inside the workspace."),
            ("Explore customer risk", "Review churn-risk estimates, segments, and model evaluation where labels are available."),
            ("Prioritise next steps", "Organise follow-ups, monitor selected accounts, and export results."),
        ],
        "analyze_title": "Analyze your customer data",
        "analyze_sub": "Step 1 Upload  →  Step 2 Review column matching  →  Step 3 Click Analyze",
        "upload_label": "Upload a CSV or Excel file (max 50,000 customers)",
        "no_file": "No file handy?",
        "btn_template": "Template",
        "btn_sample": "Use sample",
        "btn_run_analyze": "Analyze Data",
        "info_upload": "Upload a file or click **Use sample** to see the platform in action.",
        "exec_title": "Executive Brief",
        "exec_status": "Portfolio Status",
        "exec_risk": "Risk Concentration",
        "exec_next": "Immediate Action",
        "tab_findings": "Findings",
        "tab_projections": "Projections",
        "tab_recs": "Recommendations",
        "tab_customers": "Customers & Export",
        "tier_labels": {"High": "High", "Medium": "Medium", "Low": "Low"},
        "kpi_customers": "Customers analysed",
        "kpi_churn": "Expected churn",
        "kpi_high": "High-risk customers",
        "kpi_var": "Monthly revenue at risk",
        "kpi_auc": "Model accuracy (AUC)",
        "kpi_cov": "Data coverage",
        "single_title": "Single customer risk check",
        "single_sub": "Score one customer and see which retention levers the model responds to.",
        "single_btn": "Predict churn risk",
        "watch_title": "Customer Watchlist",
        "watch_sub": "Monitor selected accounts and revisit their latest available assessment.",
        "profile_title": "Session Profile",
        "profile_sub": "Active workspace identity for the current session.",
        "profile_note": "Demo access is local to this Streamlit session; connect an identity provider before production deployment.",
        "industry": "Business category",
        "currency": "Currency label",
        "footer_right": "Evidence-led customer intelligence. Human-reviewed decisions.",
    },
    "العربية": {
        "brand_sub": "BaseeraAI",
        "home": "الرئيسية",
        "analyze": "تحليل البيانات",
        "single": "عميل واحد",
        "watch": "المتابعة",
        "profile": "الحساب",
        "exit": "خروج",
        "lang_toggle": "English",
        "hero_badge": "ذكاء العملاء • مدعوم بالذكاء الاصطناعي",
        "hero_title": "اقرأ المؤشرات.<br><span class='accent'>وافهم عملاءك بعمق.</span>",
        "hero_desc": "تحوّل بصيرة بيانات العملاء إلى رؤى أوضح؛ فتساعد الفرق على اكتشاف مخاطر فقدان العملاء، وفهم أنماط سلوكهم، واتخاذ قرارات أكثر وعياً لتعزيز الاحتفاظ بهم.",
        "confirmed": "تم تأكيد دخولك بنجاح. أهلاً بك في مساحة عمل بَصيرة.",
        "cta_analyze": "ابدأ تحليل بياناتي ↗",
        "cta_demo": "جرّب بيانات توضيحية",
        "dash_title": "نظرة عامة على العملاء",
        "dash_live": "● LIVE INSIGHT",
        "dash_label": "ملخص ذكاء العملاء",
        "dash_sub": "من البيانات إلى القرارات",
        "dash_m1": "اكتشاف المخاطر",
        "dash_m2": "فهم الأسباب",
        "dash_m3": "اتخاذ الإجراء",
        "how_title": "خطوات واضحة من رفع البيانات إلى اتخاذ القرار",
        "trust_text": "تعني بصيرة عمق الفهم والقدرة على قراءة ما قد تكشفه البيانات. مخرجات الذكاء الاصطناعي تقديرات وليست ضمانات أو إثباتاً لعلاقة سببية، ويجب أن تخضع للمراجعة البشرية قبل اتخاذ القرارات.",
        "pillars": [
            ("رؤية استباقية | مؤشرات مبكرة", "اكتشف العملاء الذين تشير البيانات إلى ارتفاع مخاطر فقدانهم، لترتيب المتابعة في الوقت المناسب."),
            ("وضوح | فهم العوامل", "استكشف العوامل المرتبطة بسلوك العملاء، بما فيها العقود والفواتير ومدة الاشتراك والخدمات."),
            ("إجراء | أولويات الاحتفاظ", "حوّل مؤشرات المخاطر إلى إجراءات احتفاظ مرتبة يمكن للفرق مراجعتها واختبارها وقياسها وتحسينها."),
        ],
        "steps": [
            ("أدخل بياناتك", "ارفع ملف بيانات العملاء بصيغة CSV أو Excel داخل مساحة العمل."),
            ("استكشف مخاطر العملاء", "راجع تقديرات مخاطر فقدان العملاء وشرائح العملاء وتقييم النموذج عند توفر النتائج الفعلية."),
            ("حدّد الخطوات التالية", "نظّم المتابعات وراقب الحسابات المختارة وصدّر النتائج بعد كل تحديث."),
        ],
        "analyze_title": "تحليل بيانات العملاء",
        "analyze_sub": "الخطوة 1 رفع الملف  ←  الخطوة 2 مراجعة الأعمدة  ←  الخطوة 3 بدء التحليل",
        "upload_label": "ارفع ملف CSV أو Excel (بحد أقصى 50,000 عميل)",
        "no_file": "لا يوجد ملف جاهز؟",
        "btn_template": "تحميل القالب",
        "btn_sample": "استخدم عينة",
        "btn_run_analyze": "بدء التحليل",
        "info_upload": "ارفع ملفاً أو اضغط **استخدم عينة** لتجربة المنصة فوراً.",
        "exec_title": "الملخص التنفيذي الذكي",
        "exec_status": "الوضع العام للمحفظة",
        "exec_risk": "تركّز المخاطر المالية",
        "exec_next": "الخطوة الفورية المقترحة",
        "tab_findings": "النتائج والأنماط",
        "tab_projections": "التوقعات المالية",
        "tab_recs": "التوصيات الذكية",
        "tab_customers": "العملاء والتصدير",
        "tier_labels": {"High": "مرتفع", "Medium": "متوسط", "Low": "منخفض"},
        "kpi_customers": "العملاء المحللون",
        "kpi_churn": "نسبة المغادرة المتوقعة",
        "kpi_high": "عملاء خطر مرتفع",
        "kpi_var": "إيراد شهري معرض للخطر",
        "kpi_auc": "دقة النموذج (AUC)",
        "kpi_cov": "تغطية البيانات",
        "single_title": "فحص عميل واحد",
        "single_sub": "احسب احتمالية مغادرة عميل محدد واستعرض العوامل المؤثرة.",
        "single_btn": "احسب احتمالية المغادرة",
        "watch_title": "قائمة المتابعة",
        "watch_sub": "راقب الحسابات المختارة وراجع آخر تقييم للمخاطر.",
        "profile_title": "بيانات الجلسة",
        "profile_sub": "هوية الجلسة النشطة داخل مساحة عمل بَصيرة.",
        "profile_note": "تسجيل الدخول الحالي محلي للجلسة التجريبية؛ اربط مزود هوية قبل النشر الإنتاجي.",
        "industry": "قطاع الأعمال",
        "currency": "العملة",
        "footer_right": "ذكاء العملاء المستند إلى الأدلة. والقرار النهائي بمراجعة بشرية.",
    },
}


def is_ar() -> bool:
    return st.session_state.language == "العربية"


def tr(key):
    return LANG[st.session_state.language].get(key, key)


def toggle_language():
    st.session_state.language = "English" if is_ar() else "العربية"


def go(page: str):
    st.session_state["nav"] = page


def exit_to_index():
    for k in ("data", "analysis", "analysis_sig", "analysis_demo", "watchlist"):
        st.session_state.pop(k, None)
    st.markdown(
        f'<meta http-equiv="refresh" content="0; url={INDEX_URL}">'
        f'<script>window.top.location.href = {json.dumps(INDEX_URL)};</script>',
        unsafe_allow_html=True,
    )


# -----------------------------------------------------------------------------
# Global Styles (Faithful to index.html)
# -----------------------------------------------------------------------------
_dir = "rtl" if is_ar() else "ltr"
_font = "'Cairo', 'Tahoma', Arial, sans-serif" if is_ar() else "'DM Sans', 'Manrope', sans-serif"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@700;800&display=swap');

:root {{
  --navy: #071a2b;
  --teal: #08b7c7;
  --cyan: #43d7e6;
  --ink: #10283d;
  --muted: #647b8d;
  --line: #dce8ee;
  --paper: #f5fafc;
}}

html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
  background: var(--paper) !important;
  color: var(--ink);
  font-family: {_font};
  direction: {_dir};
}}

[data-testid="stMarkdownContainer"], label, input, textarea {{
  text-align: {_dir};
}}

#MainMenu, footer, [data-testid="stToolbar"], .stAppDeployButton, [data-testid="stDecoration"] {{
  visibility: hidden;
  display: none;
}}

header[data-testid="stHeader"] {{
  background: transparent;
  height: 0;
}}

.block-container {{
  padding-top: 1.1rem;
  padding-bottom: 3rem;
  max-width: 1180px;
}}

/* Sticky header bar */
[data-testid="stMainBlockContainer"] > div > div > div[data-testid="stHorizontalBlock"]:first-of-type {{
  position: sticky;
  top: 12px;
  z-index: 999;
  background: rgba(247, 251, 253, 0.94);
  backdrop-filter: blur(18px);
  border: 1px solid #dce8eea8;
  border-radius: 20px;
  padding: 0.55rem 1rem;
  margin-bottom: 1.5rem;
  box-shadow: 0 8px 30px rgba(8, 40, 61, 0.08);
  align-items: center;
}}

[data-testid="stHorizontalBlock"]:first-of-type .stButton > button {{
  border-radius: 12px;
  font-weight: 800;
  font-size: 0.85rem;
  padding: 0.45rem 0.6rem;
  border: 1px solid #dce8ee;
  background: #ffffff;
  color: #071a2b;
  transition: all 0.2s ease;
  white-space: nowrap;
}}

[data-testid="stHorizontalBlock"]:first-of-type .stButton > button:hover {{
  border-color: #08b7c7;
  transform: translateY(-1px);
}}

[data-testid="stHorizontalBlock"]:first-of-type .stButton > button[kind="primary"] {{
  background: #071a2b;
  color: #ffffff;
  border-color: #071a2b;
}}

.brand-box {{
  display: flex;
  align-items: center;
  gap: 0.65rem;
}}

.brand-box strong {{
  font-size: 1.15rem;
  font-weight: 800;
  color: #071a2b;
  line-height: 1.1;
}}

.brand-box small {{
  display: block;
  font-size: 0.72rem;
  color: #647b8d;
  font-weight: 700;
  font-family: 'DM Sans', sans-serif;
}}

.hero-wrap {{
  background: radial-gradient(circle at 78% 18%, rgba(11, 130, 155, 0.35), transparent 32%),
              linear-gradient(120deg, #061827 0%, #0b2940 55%, #0a3b50 100%);
  border-radius: 30px;
  padding: 2.5rem;
  color: #fff;
  box-shadow: 0 28px 75px rgba(8, 40, 61, 0.2);
  margin-bottom: 1.4rem;
}}

.eyebrow {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border: 1px solid rgba(108, 229, 237, 0.35);
  background: rgba(48, 201, 213, 0.14);
  color: #baf8fb;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 800;
}}

.pulse {{
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #4ce2d6;
}}

.hero-wrap h1 {{
  font-size: clamp(2.1rem, 3.8vw, 3.2rem);
  font-weight: 800;
  line-height: 1.18;
  margin: 1rem 0 0.85rem;
  color: #fff;
}}

.hero-wrap h1 .accent {{
  background: linear-gradient(90deg, #50e1e6, #61b7f4);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}}

.hero-wrap p {{
  color: #d3e6ee;
  font-size: 1.03rem;
  line-height: 1.7;
  margin: 0;
}}

.dash-card {{
  background: linear-gradient(145deg, rgba(255,255,255,0.12), rgba(255,255,255,0.04));
  border: 1px solid rgba(199, 247, 255, 0.24);
  border-radius: 22px;
  padding: 1.25rem;
  box-shadow: 0 24px 60px rgba(2, 14, 27, 0.45);
}}

.dash-head {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 800;
  font-size: 0.85rem;
  color: #eafcff;
}}

.dash-live {{
  font-size: 0.68rem;
  color: #70f1d5;
  background: rgba(86, 229, 195, 0.14);
  border: 1px solid rgba(86, 229, 195, 0.35);
  border-radius: 999px;
  padding: 3px 9px;
}}

.dash-stat {{
  margin: 0.9rem 0;
  padding: 0.9rem 1rem;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.08);
}}

.dash-num {{
  font-size: 2rem;
  font-weight: 800;
  color: #fff;
  line-height: 1.1;
}}

.dash-bars {{
  display: flex;
  align-items: flex-end;
  gap: 8px;
  height: 82px;
  padding-top: 8px;
  border-bottom: 1px solid rgba(255,255,255,0.2);
}}

.dash-bar {{
  flex: 1;
  border-radius: 6px 6px 2px 2px;
  background: linear-gradient(180deg, #5ce3e3, #278bc2);
}}

.dash-mini {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-top: 0.85rem;
}}

.dash-mini div {{
  background: rgba(255,255,255,0.08);
  border-radius: 10px;
  padding: 8px;
  text-align: center;
}}

.dash-mini b {{ display: block; font-size: 0.95rem; color: #fff; }}
.dash-mini span {{ font-size: 0.68rem; color: #c1d8e2; }}

.surface-card {{
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 20px;
  padding: 1.35rem 1.45rem;
  box-shadow: 0 7px 26px rgba(8, 40, 61, 0.05);
  height: 100%;
}}

.surface-card h4 {{
  margin: 0.45rem 0 0.35rem;
  color: var(--navy);
  font-size: 1.04rem;
  font-weight: 800;
}}

.surface-card p {{
  margin: 0;
  color: var(--muted);
  font-size: 0.92rem;
  line-height: 1.65;
}}

.step-badge {{
  display: inline-flex;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: #e0f8f8;
  color: #087f91;
  font-weight: 800;
  align-items: center;
  justify-content: center;
}}

.trust-banner {{
  background: linear-gradient(120deg, #e9f8fa, #eef5ff);
  border: 1px solid #cce8ed;
  border-radius: 22px;
  padding: 1.5rem 1.75rem;
  margin: 1.35rem 0;
  color: #38566a;
  line-height: 1.75;
}}

.kpi {{
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 18px;
  padding: 1rem 1.15rem;
  box-shadow: 0 6px 20px rgba(8, 40, 61, 0.04);
}}

.kpi .l {{ font-size: 0.76rem; font-weight: 700; color: var(--muted); }}
.kpi .v {{ font-size: 1.5rem; font-weight: 800; color: var(--navy); line-height: 1.25; }}
.kpi .s {{ font-size: 0.8rem; color: var(--muted); }}
.kpi.bad .v {{ color: #E76F51; }}
.kpi.good .v {{ color: #087f91; }}

.exec-brief {{
  background: linear-gradient(120deg, #061827 0%, #0b2940 55%, #0a3b50 100%);
  border-radius: 24px;
  padding: 1.5rem;
  color: #fff;
  margin: 0.8rem 0 1.25rem;
  box-shadow: 0 18px 45px rgba(8, 40, 61, 0.14);
}}

.exec-brief h3 {{ margin: 0 0 0.9rem; color: #5ce1d6; font-weight: 800; }}
.exec-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.9rem; }}
.exec-item {{
  background: rgba(255,255,255,0.08);
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 16px;
  padding: 1rem;
}}
.exec-item small {{ display: block; color: #9be8ee; font-weight: 700; margin-bottom: 0.3rem; }}
.exec-item div {{ color: #f1f8fb; font-size: 0.92rem; line-height: 1.55; }}

.rec {{
  background: #fff;
  border: 1px solid var(--line);
  border-inline-start: 5px solid #08b7c7;
  border-radius: 16px;
  padding: 1rem 1.2rem;
  margin-bottom: 0.8rem;
}}
.rec.campaign {{ border-inline-start-color: #E76F51; }}
.rec.data {{ border-inline-start-color: #E9C46A; }}
.rec b {{ display: block; color: var(--navy); font-size: 1rem; margin-bottom: 0.25rem; }}
.rec div {{ color: var(--muted); font-size: 0.92rem; }}

.site-footer {{
  margin-top: 2.5rem;
  padding-top: 1.2rem;
  border-top: 1px solid var(--line);
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
  color: var(--muted);
  font-size: 0.86rem;
}}

@media (max-width: 820px) {{
  .exec-grid {{ grid-template-columns: 1fr; }}
}}
</style>
""", unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# Model Loading Helpers
# -----------------------------------------------------------------------------
class LegacyColumnAlignedModel:
    def __init__(self, estimator, columns):
        self.estimator = estimator
        self.columns = [str(c) for c in list(columns)]

    def predict_proba(self, X):
        frame = pd.DataFrame(X).copy()
        aligned = frame.reindex(columns=self.columns, fill_value=0)
        return self.estimator.predict_proba(aligned)


def _legacy_metadata():
    categories = {
        "gender": ["Female", "Male"], "SeniorCitizen": ["No", "Yes"],
        "Partner": ["No", "Yes"], "Dependents": ["No", "Yes"],
        "PhoneService": ["No", "Yes"], "MultipleLines": ["No", "Yes", "No phone service"],
        "InternetService": ["DSL", "Fiber optic", "No"],
        "OnlineSecurity": ["No", "Yes", "No internet service"],
        "OnlineBackup": ["No", "Yes", "No internet service"],
        "DeviceProtection": ["No", "Yes", "No internet service"],
        "TechSupport": ["No", "Yes", "No internet service"],
        "StreamingTV": ["No", "Yes", "No internet service"],
        "StreamingMovies": ["No", "Yes", "No internet service"],
        "Contract": ["Month-to-month", "One year", "Two year"],
        "PaperlessBilling": ["No", "Yes"],
        "PaymentMethod": ["Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"],
    }
    return {
        "model_name": "Legacy PKL estimator", "trained_at": "Not recorded",
        "data_source": "Legacy model artifacts", "threshold": 0.50, "medium_threshold": 0.25,
        "holdout_metrics": {}, "categories": categories,
        "defaults": {k: v[0] for k, v in categories.items()},
        "numeric_ranges": {
            "tenure": {"min": 0, "max": 72, "median": 12},
            "MonthlyCharges": {"min": 0, "max": 300, "median": 70},
            "TotalCharges": {"min": 0, "max": 20000, "median": 800},
        },
    }


@st.cache_resource
def load_artifacts():
    pipeline_path = ART / "churn_pipeline.joblib"
    metadata_path = ART / "metadata.json"
    if pipeline_path.exists():
        model = joblib.load(pipeline_path)
        if not metadata_path.exists():
            raise FileNotFoundError(f"Missing metadata file: {metadata_path}")
        return model, json.loads(metadata_path.read_text(encoding="utf-8"))
    model_path, columns_path = MODELS_DIR / "churn_model.pkl", MODELS_DIR / "model_columns.pkl"
    if model_path.exists() and columns_path.exists():
        return LegacyColumnAlignedModel(joblib.load(model_path), joblib.load(columns_path)), _legacy_metadata()
    raise FileNotFoundError("Expected artifacts/churn_pipeline.joblib + metadata.json, or models/churn_model.pkl + model_columns.pkl.")


try:
    MODEL, META = load_artifacts()
except FileNotFoundError:
    st.error("Model artifacts were not found.")
    st.stop()


def html(s: str) -> None:
    st.markdown("\n".join(line.strip() for line in s.strip().splitlines()), unsafe_allow_html=True)


def kpi(label, value, sub="", tone=""):
    html(f'<div class="kpi {tone}"><div class="l">{label}</div><div class="v">{value}</div><div class="s">{sub}</div></div>')


def money(v, cur):
    return f"{v:,.0f} {cur}"


def chart_style(ch, height=280):
    return (
        ch.properties(height=height)
        .configure_axis(labelColor=INK, titleColor=INK, gridColor="#E4E7EB", domainColor="#CBD2D9")
        .configure_view(strokeWidth=0)
        .configure_legend(labelColor=INK, titleColor=INK)
    )


def render_brand_html() -> str:
    if LOGO_URI:
        img_tag = (
            f'<img src="{LOGO_URI}" alt="BaseeraAI Logo" '
            f'style="width:42px;height:42px;border-radius:12px;object-fit:cover;flex-shrink:0;" />'
        )
    else:
        img_tag = '<div class="step-badge">ب</div>'
    return (
        f'<div class="brand-box">{img_tag}'
        f'<div><strong>بَصيرة</strong><small>{tr("brand_sub")}</small></div></div>'
    )


# -----------------------------------------------------------------------------
# Sticky Top Navbar (Logo + Navigation + Language + Exit)
# -----------------------------------------------------------------------------
c_brand, c_home, c_ana, c_sin, c_wat, c_pro, c_lang, c_exit = st.columns(
    [2.1, 0.9, 1.25, 1.2, 0.95, 0.85, 0.9, 0.85]
)
with c_brand:
    html(render_brand_html())

for col, key, label in [
    (c_home, HOME, tr("home")),
    (c_ana, ANALYZE, tr("analyze")),
    (c_sin, SINGLE, tr("single")),
    (c_wat, WATCH, tr("watch")),
    (c_pro, PROFILE, tr("profile")),
]:
    col.button(
        label,
        key=f"nav_{key}",
        type="primary" if st.session_state.nav == key else "secondary",
        on_click=go,
        args=(key,),
        use_container_width=True,
    )

if c_lang.button(tr("lang_toggle"), key="nav_lang", use_container_width=True):
    toggle_language()
    st.rerun()

if c_exit.button(tr("exit"), key="nav_exit", use_container_width=True):
    exit_to_index()

with st.sidebar:
    st.markdown("**بَصيرة | BaseeraAI**")
    CUR = st.selectbox(tr("currency"), ["BHD", "USD", "SAR", "AED", "KWD", "EUR", "GBP"])
    st.selectbox(
        tr("industry"),
        ["Small Business / SME", "Telecommunications", "Electronics & Retail", "Other / Custom Industry"],
        key="industry",
    )
    st.caption(f"Model: {META['model_name']} ({META['trained_at'][:10]})")


# -----------------------------------------------------------------------------
# HOME PAGE
# -----------------------------------------------------------------------------
def page_home():
    m = META["holdout_metrics"]
    bars_heights = [38, 56, 47, 75, 61, 88, 72, 100]
    bars_html = "".join(f'<i class="dash-bar" style="height:{h}%"></i>' for h in bars_heights)

    html('<div class="hero-wrap">')
    left, right = st.columns([1.15, 0.85], gap="large", vertical_alignment="center")
    with left:
        html(f"""
        <div class="eyebrow"><span class="pulse"></span><span>{tr("hero_badge")}</span></div>
        <h1>{tr("hero_title")}</h1>
        <p>{tr("hero_desc")}</p>
        """)
        b1, b2 = st.columns([1.15, 1])
        b1.button(tr("cta_analyze"), type="primary", on_click=go, args=(ANALYZE,), use_container_width=True)
        b2.button(tr("cta_demo"), on_click=lambda: (go(ANALYZE), st.session_state.update(want_demo=True)), use_container_width=True)
    with right:
        html(f"""
        <div class="dash-card">
          <div class="dash-head"><span>{tr("dash_title")}</span><span class="dash-live">{tr("dash_live")}</span></div>
          <div class="dash-stat">
            <div style="font-size:0.75rem;color:#c5dbe4">{tr("dash_label")}</div>
            <div class="dash-num">360°</div>
            <div style="font-size:0.76rem;color:#75ead7;font-weight:700">{tr("dash_sub")}</div>
          </div>
          <div class="dash-bars">{bars_html}</div>
          <div class="dash-mini">
            <div><b>01</b><span>{tr("dash_m1")}</span></div>
            <div><b>02</b><span>{tr("dash_m2")}</span></div>
            <div><b>03</b><span>{tr("dash_m3")}</span></div>
          </div>
        </div>
        """)
    html('</div>')

    if _confirmed:
        st.success(tr("confirmed"))

    pcols = st.columns(3, gap="medium")
    for col, (title, desc) in zip(pcols, LANG[st.session_state.language]["pillars"]):
        with col:
            html(f'<div class="surface-card"><div class="step-badge">◉</div><h4>{title}</h4><p>{desc}</p></div>')

    html(f'<div class="trust-banner"><strong style="color:#071a2b">بَصيرة | BASEERAAI — </strong>{tr("trust_text")}</div>')

    st.markdown(f"### {tr('how_title')}")
    scols = st.columns(3, gap="medium")
    for idx, (col, (stitle, sdesc)) in enumerate(zip(scols, LANG[st.session_state.language]["steps"]), 1):
        with col:
            html(f'<div class="surface-card"><div class="step-badge">0{idx}</div><h4>{stitle}</h4><p>{sdesc}</p></div>')

    if m and all(k in m for k in ("roc_auc", "recall", "precision")):
        st.markdown("")
        c = st.columns(3, gap="medium")
        with c[0]:
            kpi(tr("kpi_auc"), f"{m['roc_auc']:.2f}", "hold-out test")
        with c[1]:
            kpi("Recall" if not is_ar() else "معدل الالتقاط", f"{m['recall']:.0%}", f"Precision {m['precision']:.0%}")
        with c[2]:
            kpi("Risk scores" if not is_ar() else "درجات المخاطر", "Estimated" if not is_ar() else "تقديرية", "Human-reviewed")


# -----------------------------------------------------------------------------
# ANALYZE PAGE
# -----------------------------------------------------------------------------
FRIENDLY = {
    "tenure": "Tenure (months) *",
    "MonthlyCharges": "Monthly charges *",
    eng.ID_FIELD: "Customer ID",
    eng.TARGET_FIELD: "Churn (Yes/No) - for learning",
}


@st.cache_data(show_spinner=False)
def cached_prepare(sig: str, mapping_json: str):
    return eng.prepare(st.session_state["data"]["df"], json.loads(mapping_json), META)


def load_demo():
    st.session_state["data"] = {
        "df": pd.read_csv(ART / "demo_customers.csv"),
        "name": "Sample dataset (1,500 customers)",
        "demo": True,
        "sig": "demo",
    }
    st.session_state.pop("analysis", None)


def page_analyze():
    st.markdown(f"## {tr('analyze_title')}")
    st.caption(tr("analyze_sub"))

    left, right = st.columns([3, 2], gap="large")
    with left:
        up = st.file_uploader(tr("upload_label"), type=["csv", "xlsx", "xls"], key="upload")
    with right:
        template = pd.read_csv(ART / "demo_customers.csv").head(5).to_csv(index=False)
        st.markdown(f"**{tr('no_file')}**")
        c1, c2 = st.columns(2)
        c1.download_button(tr("btn_template"), template, "customer_template.csv", "text/csv", use_container_width=True)
        if c2.button(tr("btn_sample"), use_container_width=True) or st.session_state.pop("want_demo", False):
            load_demo()
            st.rerun()

    if up is not None:
        sig = f"{up.name}-{up.size}"
        if st.session_state.get("data", {}).get("sig") != sig:
            try:
                st.session_state["data"] = {"df": eng.read_table(up, up.name), "name": up.name, "demo": False, "sig": sig}
                st.session_state.pop("analysis", None)
            except Exception as exc:
                st.error(f"Could not read that file: {exc}")
                return
    elif st.session_state.get("data", {}).get("demo") is False:
        st.session_state.pop("data", None)
        st.session_state.pop("analysis", None)

    data = st.session_state.get("data")
    if not data:
        st.info(tr("info_upload"))
        return

    df, sig = data["df"], data["sig"]
    st.success(f"**{data['name']}** — {len(df):,} rows, {df.shape[1]} columns.")
    with st.expander("Preview data / معاينة البيانات"):
        st.dataframe(df.head(8), hide_index=True, use_container_width=True)

    auto = eng.auto_map(list(df.columns))
    options = [eng.NOT_PROVIDED, *df.columns]
    missing_req = [f for f in eng.REQUIRED if not auto.get(f)]
    matched = sum(1 for f in lib.RAW_FEATURES if auto.get(f))
    with st.expander(f"Column matching ({matched}/{len(lib.RAW_FEATURES)})", expanded=bool(missing_req)):
        fields = [*eng.REQUIRED, eng.ID_FIELD, eng.TARGET_FIELD, *[f for f in lib.RAW_FEATURES if f not in eng.REQUIRED]]
        cols, mapping = st.columns(3), {}
        for i, f in enumerate(fields):
            default = options.index(auto[f]) if auto.get(f) else 0
            choice = cols[i % 3].selectbox(FRIENDLY.get(f, f), options, index=default, key=f"map_{sig}_{f}")
            mapping[f] = None if choice == eng.NOT_PROVIDED else choice

    try:
        prep = cached_prepare(sig, json.dumps(mapping, sort_keys=True))
    except ValueError as exc:
        st.error(str(exc))
        return

    retrain = False
    if prep.y is not None and eng.can_retrain(prep):
        retrain = st.checkbox(
            "Train a model on my own churn history (~20s)" if not is_ar() else "تدريب النموذج على بياناتي التاريخية (~20 ثانية)",
            value=True,
            key=f"retrain_{sig}",
        )

    run_sig = (sig, json.dumps(mapping, sort_keys=True), retrain)
    if st.button(tr("btn_run_analyze"), type="primary"):
        with st.spinner("Analyzing..." if not is_ar() else "جارٍ تحليل البيانات وبناء التقرير..."):
            st.session_state["analysis"] = eng.analyze(prep, META, MODEL, retrain)
            st.session_state["analysis_sig"] = run_sig
            st.session_state["analysis_demo"] = data["demo"]

    an = st.session_state.get("analysis")
    if an is None:
        return
    st.divider()
    render_results(an, st.session_state.get("analysis_demo", False))


# -----------------------------------------------------------------------------
# RESULTS VIEW
# -----------------------------------------------------------------------------
def render_results(an, is_demo):
    sc, m = an.scored, an.metrics
    n = len(sc)
    exp_rate = sc["risk"].mean()
    high = int((sc["tier"] == "High").sum())
    var_month = sc["value_at_risk"].sum()

    top20_n = max(1, int(round(0.20 * n)))
    top20_var = sc.head(top20_n)["value_at_risk"].sum()
    top20_share = (top20_var / var_month) if var_month > 0 else 0.0

    if is_ar():
        status_txt = f"من أصل {n:,} عميل، تشير التقديرات إلى مغادرة حوالي {exp_rate:.1%} مما يعرّض {money(var_month, CUR)} شهرياً للخطر."
        conc_txt = f"أعلى 20% من العملاء ({top20_n:,} عميل) يشكّلون {top20_share:.0%} من إجمالي الإيراد المعرض للخطر."
        next_txt = f"ابدأ بالتواصل مع {high:,} عميل في فئة الخطر المرتفع وراجع قائمة التوصيات ذات الأولوية العاجلة."
    else:
        status_txt = f"Across {n:,} customers, expected churn is {exp_rate:.1%}, putting {money(var_month, CUR)} of monthly revenue at risk."
        conc_txt = f"The top 20% ({top20_n:,} customers) account for {top20_share:.0%} of total monthly revenue at risk."
        next_txt = f"Prioritise outreach to the {high:,} high-risk accounts listed under Recommendations."

    html(f"""
    <div class="exec-brief">
      <h3>✦ {tr("exec_title")}</h3>
      <div class="exec-grid">
        <div class="exec-item"><small>{tr("exec_status")}</small><div>{status_txt}</div></div>
        <div class="exec-item"><small>{tr("exec_risk")}</small><div>{conc_txt}</div></div>
        <div class="exec-item"><small>{tr("exec_next")}</small><div>{next_txt}</div></div>
      </div>
    </div>
    """)

    c = st.columns(5)
    with c[0]:
        kpi(tr("kpi_customers"), f"{n:,}")
    with c[1]:
        kpi(tr("kpi_churn"), f"{exp_rate:.1%}", "", "bad")
    with c[2]:
        kpi(tr("kpi_high"), f"{high:,}", f"{high / n:.0%}", "bad")
    with c[3]:
        kpi(tr("kpi_var"), money(var_month, CUR), "", "bad")
    with c[4]:
        if m:
            kpi(tr("kpi_auc"), f"{m['roc_auc']:.2f}", "1.0 = perfect", "good")
        else:
            kpi(tr("kpi_cov"), f"{an.prepared.completeness:.0%}", "", "good")

    t1, t2, t3, t4 = st.tabs([tr("tab_findings"), tr("tab_projections"), tr("tab_recs"), tr("tab_customers")])

    with t1:
        a, b = st.columns([3, 2], gap="large")
        with a:
            hist = (
                alt.Chart(sc)
                .mark_bar(color=NAVY, opacity=0.88, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X("risk:Q", bin=alt.Bin(maxbins=30), axis=alt.Axis(format="%"), title="Churn probability"),
                    y=alt.Y("count()", title="Customers"),
                )
            )
            rule = alt.Chart(pd.DataFrame({"t": [an.threshold]})).mark_rule(color=CORAL, strokeDash=[5, 4], size=2).encode(x="t:Q")
            st.altair_chart(chart_style(hist + rule), use_container_width=True)
        with b:
            tiers = sc.groupby("tier").agg(customers=("risk", "size"), revenue=("monthly_revenue", "sum")).reset_index()
            bars = (
                alt.Chart(tiers)
                .mark_bar(cornerRadiusEnd=4)
                .encode(
                    y=alt.Y("tier:N", sort=["High", "Medium", "Low"], title=None),
                    x=alt.X("customers:Q", title="Customers"),
                    color=alt.Color("tier:N", scale=TIER_COLORS, legend=None),
                    tooltip=["tier", "customers", alt.Tooltip("revenue:Q", format=",.0f")],
                )
            )
            st.altair_chart(chart_style(bars), use_container_width=True)

    with t2:
        c = st.columns(4)
        success = c[0].slider("Save rate (%)", 5, 60, 20) / 100
        cost = c[1].number_input(f"Cost/contact ({CUR})", 0.0, 1000.0, 15.0, step=1.0)
        months = c[2].slider("Months kept", 3, 36, 12)
        curve = eng.campaign_curve(sc, success, cost, months)
        best = eng.best_campaign(curve)
        k = int(best["contacted"])
        row = curve.iloc[k - 1] if k > 0 else None
        gross = float(row["benefit"]) if row is not None else 0.0
        spend = float(row["cost"]) if row is not None else 0.0
        net = gross - spend
        k1 = st.columns(4)
        with k1[0]:
            kpi("Contacted" if not is_ar() else "العملاء المستهدفون", f"{k:,}")
        with k1[1]:
            kpi("Cost" if not is_ar() else "تكلفة الحملة", money(spend, CUR))
        with k1[2]:
            kpi("Revenue saved" if not is_ar() else "الإيراد المحفوظ", money(gross, CUR), "", "good")
        with k1[3]:
            kpi("Net benefit" if not is_ar() else "صافي العائد", money(net, CUR), "", "good" if net > 0 else "bad")

    with t3:
        for i, r in enumerate(eng.recommend(an, CUR, success, cost, months), 1):
            html(f'<div class="rec {r["kind"]}"><b>{i}. {r["title"]}</b><div>{r["detail"]}</div></div>')

    with t4:
        f1, f2 = st.columns([2, 1])
        tiers_sel = f1.multiselect("Risk tier", ["High", "Medium", "Low"], default=["High"])
        top_n = f2.number_input("Show top", 10, 5000, 50, step=10)
        view = sc[sc["tier"].isin(tiers_sel)].head(int(top_n)).copy()
        if is_ar():
            view["tier"] = view["tier"].map(tr("tier_labels"))
        st.dataframe(
            view.drop(columns=["value_at_risk"], errors="ignore"),
            hide_index=True,
            use_container_width=True,
            column_config={
                "risk": st.column_config.ProgressColumn("Churn risk", min_value=0, max_value=1, format="percent"),
                "monthly_revenue": st.column_config.NumberColumn(f"Monthly ({CUR})", format="%.0f"),
            },
        )
        st.download_button(
            "Download high-risk CSV" if not is_ar() else "تحميل عملاء الخطر المرتفع (CSV)",
            sc[sc["tier"] == "High"].to_csv(index=False),
            "high_risk_customers.csv",
            "text/csv",
        )


# -----------------------------------------------------------------------------
# SINGLE CUSTOMER PAGE
# -----------------------------------------------------------------------------
def page_single():
    st.markdown(f"## {tr('single_title')}")
    st.caption(tr("single_sub"))
    cat, rng, dflt = META["categories"], META["numeric_ranges"], META["defaults"]
    pick = lambda label, col: st.selectbox(label, cat[col], index=cat[col].index(dflt[col]), key=f"s_{col}")
    with st.form("customer_form"):
        a, b, c = st.columns(3, gap="medium")
        with a:
            tenure = st.slider("Tenure (months)", 0, int(rng["tenure"]["max"]), 12)
            monthly = st.number_input(f"Monthly charges ({CUR})", 0.0, 300.0, float(round(rng["MonthlyCharges"]["median"], 2)))
            contract = pick("Contract", "Contract")
            payment = pick("Payment method", "PaymentMethod")
            paperless = pick("Paperless billing", "PaperlessBilling")
        with b:
            internet = pick("Internet service", "InternetService")
            phone = pick("Phone service", "PhoneService")
            lines = pick("Multiple lines", "MultipleLines")
            addons = {s: st.selectbox(s, ["No", "Yes"], key=f"s_{s}") for s in ADDON_SERVICES}
        with c:
            gender = pick("Gender", "gender")
            senior = pick("Senior citizen", "SeniorCitizen")
            partner = pick("Has partner", "Partner")
            dependents = pick("Has dependents", "Dependents")
        submitted = st.form_submit_button(tr("single_btn"), type="primary")
    if not submitted:
        return
    if internet == "No":
        addons = {s: "No internet service" for s in ADDON_SERVICES}
    if phone == "No":
        lines = "No phone service"
    row = {
        "gender": gender, "SeniorCitizen": senior, "Partner": partner, "Dependents": dependents,
        "tenure": tenure, "PhoneService": phone, "MultipleLines": lines, "InternetService": internet,
        **addons, "Contract": contract, "PaperlessBilling": paperless, "PaymentMethod": payment,
        "MonthlyCharges": monthly, "TotalCharges": tenure * monthly,
    }
    p = float(MODEL.predict_proba(pd.DataFrame([row]))[0, 1])
    thr, med = META["threshold"], META["medium_threshold"]
    tier = "High" if p >= thr else "Medium" if p >= med else "Low"
    tier_txt = tr("tier_labels")[tier]
    kpi("Churn probability" if not is_ar() else "احتمالية المغادرة", f"{p:.1%}", f"{tier_txt}", "bad" if tier == "High" else "good")
    st.progress(min(p, 1.0))


# -----------------------------------------------------------------------------
# WATCHLIST & PROFILE PAGES
# -----------------------------------------------------------------------------
def page_watchlist():
    st.markdown(f"## {tr('watch_title')}")
    st.caption(tr("watch_sub"))
    an = st.session_state.get("analysis")
    if an is None:
        st.info("Run an analysis first to populate the watchlist." if not is_ar() else "نفّذ التحليل أولاً لإضافة عملاء إلى قائمة المتابعة.")
        return
    scored = an.scored
    ids = scored["customer"].astype(str).tolist()
    chosen = st.multiselect("Accounts", ids, default=[x for x in st.session_state.watchlist if x in ids])
    st.session_state.watchlist = chosen
    if chosen:
        view = scored[scored["customer"].astype(str).isin(chosen)].copy()
        st.dataframe(view, hide_index=True, use_container_width=True)
        st.download_button("Export CSV", view.to_csv(index=False), "baseera_watchlist.csv", "text/csv")


def page_profile():
    st.markdown(f"## {tr('profile_title')}")
    st.caption(tr("profile_sub"))
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        html(f'<div class="surface-card"><div style="color:#647b8d;font-size:0.8rem">{"Name" if not is_ar() else "الاسم"}</div><h4>{st.session_state.profile_name}</h4><p>{st.session_state.profile_email}</p></div>')
    with c2:
        html(f'<div class="surface-card"><div style="color:#647b8d;font-size:0.8rem">{tr("industry")}</div><h4>{st.session_state.industry}</h4><p>{"Active session" if not is_ar() else "جلسة نشطة"}</p></div>')
    st.markdown("")
    st.caption(tr("profile_note"))


# Router
{
    HOME: page_home,
    ANALYZE: page_analyze,
    SINGLE: page_single,
    WATCH: page_watchlist,
    PROFILE: page_profile,
}[st.session_state.nav]()

html(f'<div class="site-footer"><span>© 2026 بَصيرة | BaseeraAI</span><span>{tr("footer_right")}</span></div>')
