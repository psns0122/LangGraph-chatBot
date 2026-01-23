import streamlit as st
import requests
import uuid
import time

BACKEND = "http://localhost:8080"

st.set_page_config(page_title="BRIQUE ChatBot", layout="wide")
st.title("BRIQUE ChatBot")

if "sessionId" not in st.session_state:
    st.session_state.sessionId = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state.messages = []  # [{"role":"user/assistant","content":...}]

# 상단 상태 체크
with st.sidebar:
    st.header("참고자료 목록")

    def loadSources():
        s = requests.get(f"{BACKEND}/api/sources", timeout=30).json()
        return s.get("files", [])

    if st.button("새로고침(인덱스 재생성)"):
        r = requests.post(f"{BACKEND}/api/ingest/rebuild", timeout=600).json()
        st.success(r.get("message", "OK"))

    files = loadSources()
    if files:
        for f in files:
            st.write("•", f["name"])
    else:
        st.write("(파일 없음)")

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

    # assistant 자리 미리 만들기
    with st.chat_message("assistant"):
        thinkingBox = st.empty()
        timeBox = st.empty()  # 소요시간 표시 영역(답변 아래)
        start = time.perf_counter()  # 측정 시작

        try:
            with st.spinner("생각 중…"):
                res = requests.post(f"{BACKEND}/api/chat", json=payload, timeout=120).json()

            elapsed = time.perf_counter() - start  # 측정 종료

            answer = res.get("answer", "")
            thinkingBox.markdown(answer)
            timeBox.caption(f"소요시간: {elapsed:.2f}s")  # 소요시간 표시
            st.session_state.messages.append({"role": "assistant", "content": answer})

        except Exception as e:
            thinkingBox.error(e)
            timeBox.caption(f"소요시간: {elapsed:.2f}s")  # 소요시간 표시