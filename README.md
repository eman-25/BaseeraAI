# بَصيرة | BaseeraAI

## Repository layout

```text
eman-25/
├── index.html                 # GitHub Pages landing / confirmation entry
├── app.py                     # Streamlit application
├── requirements.txt
├── churn_engine.py            # Existing macro-analysis engine
├── churn_lib.py               # Existing feature engineering and training utilities
├── artifacts/                 # Notebook-generated pipeline artifacts
│   ├── churn_pipeline.joblib
│   ├── metadata.json
│   └── demo_customers.csv
├── models/                    # Optional legacy model format
│   ├── churn_model.pkl
│   └── model_columns.pkl
└── .streamlit/config.toml
```

## Paths and deployment

- Keep `index.html` in the repository root; enable GitHub Pages from `main` / root.
- GitHub Pages hosts only static HTML. Deploy Streamlit separately (e.g. Streamlit Community Cloud).
- Replace `STREAMLIT_APP_URL` in `index.html` with the deployed Streamlit URL. The link appends `?confirmed=1`.
- Keep `churn_engine.py` and `churn_lib.py` beside `app.py`.
- The app loads `artifacts/churn_pipeline.joblib` + `artifacts/metadata.json` first. If absent, it attempts `models/churn_model.pkl` + `models/model_columns.pkl`, preserving the listed column order.
- Never commit private customer data, credentials, or proprietary artifacts to a public repository.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Production checklist

The current sign-in/profile is demo session state, not production authentication. Watchlist state is also session-scoped. Before handling real customer data, add an identity provider, role-based authorization, durable encrypted storage, audit logging, retention/deletion policies, and secrets management.

## Landing page visual update
- `index.html` includes a sticky branded header, custom BaseeraAI logo (`assets/baseeraai-logo.png`), animated hero dashboard preview, subtle background motion, scroll-reveal sections, hover interactions, responsive layouts, and Arabic/English RTL/LTR switching.
- Replace `STREAMLIT_APP_URL` in `index.html` with the deployed Streamlit URL before publishing.
- To change the logo later, replace `assets/baseeraai-logo.png` with another transparent PNG using the same filename.


## Approved brand logo
- The header now uses the user-approved BaseeraAI logo supplied in the conversation.
- The logo is stored at `assets/baseeraai-logo.png` with a transparent background and a compact header fit.
- To replace it later, overwrite that file while keeping the same filename.
