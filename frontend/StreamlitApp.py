import streamlit as st
import requests
import uuid

BACKEND = "http://localhost:8080"

st.set_page_config(page_title="BRIQUE ChatBot", layout="wide")
st.title("BRIQUE ChatBot")

if "sessionId" not in st.session_state:
    st.session_state.sessionId = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state.messages = []  # [{"role":"user/assistant","content":...}]

# 상단 상태 체크
with st.sidebar:
    st.header("Backend")
    try:
        h = requests.get(f"{BACKEND}/api/health", timeout=5).json()
        st.success(f"health: {h}")
    except Exception as e:
        st.error(f"health check failed: {e}")

# 대화 렌더
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

prompt = st.chat_input("질문을 입력하세요")
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    payload = {
        "sessionId": st.session_state.sessionId,
        "message": prompt,
    }

    try:
        res = requests.post(f"{BACKEND}/api/chat", json=payload, timeout=120).json()
        st.session_state.sessionId = res.get("sessionId", st.session_state.sessionId)

        answer = res.get("answer", "")
        st.session_state.messages.append({"role": "assistant", "content": answer})

        with st.chat_message("assistant"):
            st.markdown(answer)
            st.caption(f"historySize = {res.get('historySize')}")
    except Exception as e:
        with st.chat_message("assistant"):
            st.error(e)
