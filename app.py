import logging
import math
import pickle
import sys
import uuid
from pathlib import Path

import streamlit as st

from services.accessibility_pipeline import (
    AccessibilityScanError,
    scan_accessibility_website,
)
from services.accessibility_pipeline.reporting.report_generator import (
    generate_html,
)
from services.accessibility_scanner import scan_accessibility_page
from services.chatbot import (
    ChatbotConfigurationError,
    ChatbotDependencyError,
    ChatbotRequestError,
    get_response,
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "defectForecating.sav"
MODEL_FEATURES = (
    "lines_of_code",
    "cyclomatic_complexity",
    "num_developers",
    "developer_experience_years",
    "past_defects",
    "static_analysis_warnings",
)
INTEGER_FEATURES = {
    "lines_of_code",
    "cyclomatic_complexity",
    "num_developers",
    "past_defects",
    "static_analysis_warnings",
}

st.set_page_config(
    page_title="EDP AI",
    page_icon="🐞",
    layout="wide",
)


@st.cache_resource
def load_prediction_model():
    with MODEL_PATH.open("rb") as model_file:
        model = pickle.load(model_file)

    model_features = tuple(str(name) for name in model.feature_names_in_)
    if model_features != MODEL_FEATURES:
        raise ValueError(
            "The defect prediction model features do not match the form fields."
        )

    return model


def render_brand():
    logo_path = BASE_DIR / "static" / "ckdApp" / "bug_detection.png"
    columns = st.columns([1, 5])
    with columns[0]:
        st.image(str(logo_path), width="stretch")
    with columns[1]:
        st.title("EDP AI")
        st.caption("Early Defect Prediction Artificial Intelligence")


def render_prediction_page():
    st.header("Early Defect Prediction")
    st.write(
        "Provide your development team's metrics to estimate potential "
        "software defects."
    )

    with st.form("prediction_form"):
        values = {
            "lines_of_code": st.number_input(
                "Lines of Code", min_value=0, step=1
            ),
            "cyclomatic_complexity": st.number_input(
                "Cyclomatic Complexity", min_value=0, step=1
            ),
            "developer_experience_years": st.number_input(
                "Developer Experience (Years)", min_value=0.0, step=0.5
            ),
            "num_developers": st.number_input(
                "Number of Developers", min_value=0, step=1
            ),
            "past_defects": st.number_input("Past Defects", min_value=0, step=1),
            "static_analysis_warnings": st.number_input(
                "Static Analysis Warnings", min_value=0, step=1
            ),
        }
        submitted = st.form_submit_button("Get Prediction", type="primary")

    if not submitted:
        return

    if any(
        not math.isfinite(float(value))
        or value < 0
        or (name in INTEGER_FEATURES and not float(value).is_integer())
        for name, value in values.items()
    ):
        st.error("Metrics must be non-negative; counts must be whole numbers.")
        return

    try:
        import pandas as pd
    except ModuleNotFoundError as error:
        if error.name != "pandas":
            raise
        st.error(
            "The prediction feature requires pandas, which is missing from this "
            f"interpreter: `{sys.executable}`. Install it in this environment "
            "and restart Streamlit."
        )
        return

    prediction = int(
        load_prediction_model().predict(
            pd.DataFrame([values], columns=MODEL_FEATURES)
        )[0]
    )
    if prediction == 1:
        st.warning("The model predicts potential defects in future development.")
    else:
        st.success("The model predicts zero potential defects in future development.")

    st.subheader("Metrics provided")
    st.json(values)


def render_accessibility_page():
    st.header("AI Accessibility Testing")
    st.write("Enter a public website URL to scan its accessibility.")

    with st.form("accessibility_form"):
        website_url = st.text_input("Website URL", placeholder="https://example.com")
        submitted = st.form_submit_button("Start Scan", type="primary")

    if not submitted:
        return
    if len(website_url) > 2048:
        st.error("The website URL is too long.")
        return

    report_directory = BASE_DIR / "instance" / "accessibility_reports"
    try:
        report_path = scan_accessibility_website(
            website_url.strip(),
            report_directory,
        )
    except AccessibilityScanError as error:
        if error.status_code != 502:
            st.error(str(error))
            return

        try:
            findings = scan_accessibility_page(website_url.strip())
        except AccessibilityScanError as fallback_error:
            st.error(f"{error}\n\nThe HTML-only fallback also failed: {fallback_error}")
            return

        fallback_report = {
            "pages": [
                {
                    "page": website_url.strip(),
                    "score": None,
                    "scan_note": (
                        "HTML-only fallback. Chromium could not load the page "
                        f"({error}). Visual checks, OCR, interactive checks, and "
                        "multi-page crawling were not performed."
                    ),
                    "issues": [
                        {
                            "element": "page",
                            "severity": "Review",
                            "issue": finding,
                            "suggestion": (
                                "Review this finding manually. The browser-based "
                                "accessibility checks were not run."
                            ),
                        }
                        for finding in findings
                    ],
                }
            ]
        }
        fallback_directory = report_directory / f"html_only_{uuid.uuid4().hex}"
        report_path = generate_html(fallback_report, fallback_directory)
        st.warning(
            "Chromium could not load the site. A limited HTML-only report is "
            "available; browser-based and visual checks were skipped."
        )
        st.download_button(
            "Download limited HTML accessibility report",
            data=Path(report_path).read_bytes(),
            file_name="accessibility_report_html_only.html",
            mime="text/html",
        )
        return

    report_html = Path(report_path).read_bytes()
    st.success("Accessibility scan completed.")
    st.download_button(
        "Download accessibility report",
        data=report_html,
        file_name="accessibility_report.html",
        mime="text/html",
    )


def render_chat_page():
    st.header("Chatbot")
    st.write("Ask a question and continue the conversation here.")

    history = st.session_state.setdefault("conversation", [])
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    prompt = st.chat_input("Your message", max_chars=8000)
    if not prompt:
        return

    conversation = history[-18:]
    conversation.append({"role": "user", "content": prompt})
    try:
        response = get_response(list(conversation))
    except ChatbotDependencyError:
        logger.exception("The chatbot dependency is unavailable.")
        st.error(
            "The OpenAI SDK is missing from this Python interpreter: "
            f"`{sys.executable}`. Install it with "
            f'`"{sys.executable}" -m pip install openai==1.78.1`, '
            "then restart Streamlit."
        )
        return
    except ChatbotConfigurationError:
        logger.error("Chatbot is unavailable because its API key is not configured.")
        st.error(
            "The chatbot API key is missing. Set `OPENAI_API_KEY` in your "
            "environment or in the project `.env` file."
        )
        return
    except ChatbotRequestError:
        logger.exception("The chatbot request failed.")
        st.error("The chatbot could not respond right now. Please try again.")
        return

    history[:] = conversation + [{"role": "assistant", "content": response}]
    st.rerun()


def render_manual_page():
    st.header("Product Manual & User Documentation")
    st.subheader("Product overview")
    st.write(
        "Early Defect Prediction AI uses a machine-learning model to forecast "
        "potential software defects before quality-assurance testing."
    )
    st.write(
        "Use the prediction page to enter lines of code, cyclomatic complexity, "
        "developer experience, team size, past defects, and static-analysis warnings."
    )
    st.markdown(
        "- **1 — Potential defects:** the model predicts defects may occur.\n"
        "- **0 — No potential defects predicted:** the model predicts no defects.\n\n"
        "The model is based on a limited dataset and should be validated against "
        "real project outcomes before using its predictions for decisions."
    )


def render_design_flow_page():
    st.header("System Design & Workflow")
    st.subheader("Prediction workflow")
    st.code(
        "Project metrics → Streamlit form → Input validation → "
        "Trained model → Defect prediction",
        language="text",
    )
    st.write(
        "The application validates project metrics, loads the trained "
        "scikit-learn model, and displays its prediction with the submitted values."
    )
    flow_image = BASE_DIR / "static" / "flow.png"
    if flow_image.is_file():
        st.image(str(flow_image), caption="EDP AI workflow")


def render_about_page():
    st.header("About the Author")
    image_path = BASE_DIR / "static" / "ckdApp" / "Rajkumar_Ranjitham.jpg"
    columns = st.columns([1, 2])
    with columns[0]:
        if image_path.is_file():
            st.image(str(image_path), caption="Rajkumar Ranjitham")
    with columns[1]:
        st.subheader("Rajkumar Ranjitham")
        st.write("QA Lead & AI Enthusiast")
        st.write(
            "A quality-assurance professional focused on applying AI and "
            "predictive learning to software testing and validation."
        )
        st.write("11+ years of QA experience, including e-commerce and test automation.")


def main():
    render_brand()
    page = st.sidebar.radio(
        "Navigate",
        (
            "Defect prediction",
            "Accessibility scanner",
            "Chatbot",
            "Product manual",
            "Design & flow",
            "About the author",
        ),
    )

    if page == "Defect prediction":
        render_prediction_page()
    elif page == "Accessibility scanner":
        render_accessibility_page()
    elif page == "Chatbot":
        render_chat_page()
    elif page == "Product manual":
        render_manual_page()
    elif page == "Design & flow":
        render_design_flow_page()
    else:
        render_about_page()


if __name__ == "__main__":
    main()
