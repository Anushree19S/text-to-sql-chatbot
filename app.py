
import streamlit as st
import pandas as pd

from text_to_sql_chatbot.chatbot import TextToSQLChatbot
from text_to_sql_chatbot.database import get_tables, DB_PATH


# ==================================================
# PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="Query Studio",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================================================
# CUSTOM STYLING
# ==================================================

st.markdown("""
<style>

/* ================================================
   MAIN APPLICATION
================================================ */

.stApp {
    background: #0B1120;
    color: #E2E8F0;
}

[data-testid="stAppViewContainer"] {
    background: #0B1120;
}

[data-testid="stHeader"] {
    background: #0B1120;
}

[data-testid="stToolbar"] {
    visibility: hidden;
}

[data-testid="stBottom"],
[data-testid="stBottomBlockContainer"] {
    background: #0B1120 !important;
}

[data-testid="stBottomBlockContainer"] {
    padding-top: 10px;
}

.block-container {
    padding-top: 3.5rem;
    padding-bottom: 5rem;
    max-width: 980px;
}


/* ================================================
   MAIN TYPOGRAPHY
================================================ */

h1, h2, h3, h4, h5, h6 {
    color: #F8FAFC !important;
}

p {
    color: #CBD5E1;
}

[data-testid="stCaptionContainer"] {
    color: #94A3B8 !important;
}


/* ================================================
   SIDEBAR
================================================ */

[data-testid="stSidebar"] {
    background: #101827;
    border-right: 1px solid #263247;
}

[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.8rem;
}

[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] h4,
[data-testid="stSidebar"] h5,
[data-testid="stSidebar"] h6 {
    color: #F8FAFC !important;
}

[data-testid="stSidebar"] p {
    color: #CBD5E1;
}

[data-testid="stSidebar"] label {
    color: #CBD5E1 !important;
}

[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
    color: #94A3B8 !important;
}


/* ================================================
   WELCOME SECTION
================================================ */

.welcome {
    margin: 36px auto 24px;
    max-width: 680px;
    text-align: center;
}

.welcome-tag {
    color: #60A5FA;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 2px;
}

.welcome-title {
    color: #FFFFFF;
    font-size: 32px;
    font-weight: 750;
    margin-top: 12px;
    line-height: 1.2;
    letter-spacing: -0.6px;
}

.welcome-description {
    color: #CBD5E1;
    font-size: 14px;
    line-height: 1.8;
    margin: 12px auto 0;
}


/* ================================================
   SECTION LABELS
================================================ */

.section-label {
    color: #94A3B8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.4px;
    margin-bottom: 12px;
}


/* ================================================
   DATABASE EXPLORER
================================================ */

.table-item {
    background: #172338;
    border: 1px solid #293B56;
    border-radius: 9px;
    padding: 11px 13px;
    margin: 7px 0;
    color: #F1F5F9;
    font-size: 13px;
}


/* ================================================
   SUGGESTION BUTTONS
================================================ */

.stButton > button[kind="secondary"] {
    background: linear-gradient(145deg, #172338, #131F32);
    border: 1px solid #293B56;
    border-radius: 12px;
    color: #F1F5F9;
    min-height: 76px;
    height: auto;
    padding: 14px 16px;
    text-align: left;
    white-space: normal;
    font-size: 13px;
    line-height: 1.6;
    transition: all 0.2s ease;
}

.stButton > button[kind="secondary"]:hover {
    border-color: #3B82F6;
    background: #1A2B43;
    color: #FFFFFF;
}

.stButton > button[kind="secondary"] p {
    color: #F1F5F9 !important;
}


/* ================================================
   PRIMARY BUTTONS
================================================ */

.stButton > button[kind="primary"] {
    background: #1D4ED8;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    border-radius: 9px;
    padding: 9px 14px;
    font-weight: 600;
}

.stButton > button[kind="primary"]:hover {
    background: #2563EB;
    border-color: #60A5FA;
    color: #FFFFFF;
}


/* ================================================
   SUCCESS ALERT
   Dark green background + light green text
================================================ */

[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) {
    background: #123524 !important;
    border: 1px solid #26734D !important;
    border-radius: 12px;
}

[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) p,
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) span {
    color: #BBF7D0 !important;
}


/* ================================================
   ERROR ALERT
   Dark red background + light red text
================================================ */

[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) {
    background: #3B1518 !important;
    border: 1px solid #7F3038 !important;
    border-radius: 12px;
}

[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) p,
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) span {
    color: #FECACA !important;
}


/* ================================================
   INFO ALERT
================================================ */

[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) {
    background: #172C46 !important;
    border: 1px solid #31577E !important;
    border-radius: 12px;
}

[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) p,
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) span {
    color: #BFDBFE !important;
}


/* ================================================
   CHAT MESSAGES
================================================ */

[data-testid="stChatMessage"] {
    background: #131F32;
    border: 1px solid #253650;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 12px;
}

[data-testid="stChatMessage"] p {
    color: #E2E8F0;
}


/* ================================================
   CHAT INPUT
================================================ */

[data-testid="stChatInput"] {
    border: 1px solid #344966;
    border-radius: 14px;
    background: #131F32;
}

[data-testid="stChatInput"] > div {
    background: #131F32 !important;
    border-color: #344966 !important;
}

[data-testid="stChatInput"] textarea {
    background: transparent !important;
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    caret-color: #60A5FA;
}

[data-testid="stChatInput"] textarea::placeholder {
    color: #94A3B8 !important;
    -webkit-text-fill-color: #94A3B8 !important;
    opacity: 1 !important;
}


/* Chat send button */

[data-testid="stChatInput"] button {
    background: #2563EB !important;
    border-radius: 9px !important;
}

[data-testid="stChatInput"] button svg {
    color: #FFFFFF !important;
    stroke: #FFFFFF !important;
}


/* ================================================
   SQL VIEWER
================================================ */

[data-testid="stCode"] {
    border: 1px solid #344966;
    border-radius: 10px;
}


/* ================================================
   RESULTS TABLE
================================================ */

[data-testid="stDataFrame"] {
    border: 1px solid #293B56;
    border-radius: 10px;
    overflow: hidden;
}


/* ================================================
   EXPANDERS
================================================ */

[data-testid="stExpander"] {
    background: #111C2E;
    border: 1px solid #293B56;
    border-radius: 10px;
}

[data-testid="stExpander"] summary {
    color: #F8FAFC !important;
}


/* ================================================
   DIVIDERS
================================================ */

hr {
    border-color: #26364D;
}


/* ================================================
   HIDE STREAMLIT BRANDING
================================================ */

#MainMenu {
    visibility: hidden;
}

footer {
    visibility: hidden;
}

</style>
""", unsafe_allow_html=True)


# ==================================================
# SESSION STATE
# ==================================================

if "chatbot" not in st.session_state:
    st.session_state.chatbot = None

if "messages" not in st.session_state:
    st.session_state.messages = []


# ==================================================
# DATABASE INFORMATION
# ==================================================

try:
    tables = get_tables()
    database_available = DB_PATH.exists()

except Exception:
    tables = []
    database_available = False


# ==================================================
# SIDEBAR
# ==================================================

with st.sidebar:

    # Brand

    st.markdown("""
    <div style="display:flex;align-items:center;gap:12px;margin-bottom:25px;">
        <div style="background:linear-gradient(135deg,#2563EB,#60A5FA);width:42px;height:42px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:22px;color:white;">✦</div>
        <div>
            <div style="color:white;font-size:19px;font-weight:750;">Query Studio</div>
            <div style="color:#94A3B8;font-size:10px;letter-spacing:1px;">AI DATA ASSISTANT</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("---")

    st.markdown("#### Workspace")

    st.markdown(
        '<div class="section-label">DATABASE CONNECTION</div>',
        unsafe_allow_html=True
    )

    if database_available:
        st.success("SQLite Connected")
    else:
        st.error("Database unavailable")

    st.caption("ecommerce.db")

    st.markdown("---")

    st.markdown("#### Database Explorer")

    st.caption(f"{len(tables)} tables available")

    if tables:

        for table in tables:

            st.markdown(
                f"""
                <div class="table-item">
                    ▦ &nbsp; {table}
                </div>
                """,
                unsafe_allow_html=True
            )

    else:
        st.info("No database tables found.")

    st.markdown("---")

    st.markdown("#### Conversation")

    st.caption(
        f"{len(st.session_state.messages) // 2} conversation turns"
    )

    if st.button(
        "＋ New conversation",
        use_container_width=True,
        type="primary"
    ):

        st.session_state.messages = []
        st.rerun()

    st.markdown("---")

    st.markdown("""
    <div style="color:#CBD5E1;font-size:11px;line-height:1.8;">
        <div style="color:#F8FAFC;font-weight:700;">
            YOUR WORKSPACE
        </div>
        Natural Language → SQL<br>
        Python · SQLite
    </div>
    """, unsafe_allow_html=True)


# ==================================================
# CHAT HEADER
# ==================================================

st.markdown("## Query Studio")
st.caption("Ask questions about your data in plain language.")


# ==================================================
# SUGGESTED QUESTIONS
# ==================================================

suggested_question = None

if not st.session_state.messages:

    st.markdown("""
    <div class="welcome">
        <div class="welcome-tag">YOUR DATA ASSISTANT</div>
        <div class="welcome-title">What would you like to know?</div>
        <div class="welcome-description">
            Ask a question in plain language and I’ll find the answer in your database.
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("### Try a question")

    suggestions = [
        "Show me the top 5 customers by total spending.",
        "Which city has the highest number of customers?",
        "Show me all orders that are still processing.",
        "What is the average order value?"
    ]

    suggestion_cols = st.columns(2)

    for index, suggestion in enumerate(suggestions):

        with suggestion_cols[index % 2]:

            if st.button(
                f"✦  {suggestion}",
                key=f"suggestion_{index}",
                use_container_width=True,
                type="secondary"
            ):
                suggested_question = suggestion


# ==================================================
# DISPLAY CHAT HISTORY
# ==================================================

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])

        if message.get("results"):

            result_df = pd.DataFrame(message["results"])

            st.dataframe(
                result_df,
                use_container_width=True,
                hide_index=True
            )

            st.caption(
                f"{len(result_df)} records returned"
            )


# ==================================================
# CHAT INPUT AND EXECUTION
# ==================================================

typed_question = st.chat_input(
    "Ask anything about your database..."
)

question = suggested_question or typed_question


if question:

    # Store user question

    st.session_state.messages.append({
        "role": "user",
        "content": question
    })

    with st.chat_message("user"):
        st.markdown(question)


    # Assistant response

    with st.chat_message("assistant"):

        try:

            # Initialize chatbot when first required

            if st.session_state.chatbot is None:

                with st.spinner("Initializing AI assistant..."):
                    st.session_state.chatbot = TextToSQLChatbot()


            # Process the question

            with st.spinner(
                "Understanding your question and querying data..."
            ):

                response = st.session_state.chatbot.ask(question)


            if response["message"]:

                answer = response["message"]
                st.error(answer)

            else:

                answer = "Your query was executed successfully."
                st.success(answer)

                if response["results"]:

                    result_df = pd.DataFrame(response["results"])

                    st.markdown("#### Query Results")

                    st.dataframe(
                        result_df,
                        use_container_width=True,
                        hide_index=True
                    )

                    st.caption(
                        f"{len(result_df)} records returned"
                    )

                else:

                    st.info("The query returned no records.")


            # Save assistant response

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer,
                "sql": response.get("sql"),
                "results": response.get("results", [])
            })


        except Exception as error:

            answer = (
                "Something went wrong while processing your question. "
                "Please try again."
            )

            st.error(answer)
            st.caption(str(error))

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer,
                "sql": None,
                "results": []
            })
