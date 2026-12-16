"""Streamlit demo: streamlit run app.py"""
import pandas as pd
import sqlglot
import streamlit as st

from schemapilot.database import QueryError
from schemapilot.generate import ModelError
from schemapilot.service import Service

EXAMPLES = ["Top 5 khách hàng mang lại doanh thu nhiều nhất, kèm số tiền", "Xe nào tốn tiền sửa chữa nhiều nhất? Cho biển số và số tiền",
            "Mỗi tài xế đã giao bao nhiêu chuyến trong năm 2026?"]

st.set_page_config(page_title="SchemaPilot", page_icon="🚚", layout="wide")


@st.cache_resource(show_spinner="Đang đọc cấu trúc dữ liệu...")
def service():
    return Service()


st.title("Hỏi dữ liệu đội xe")
st.caption("Dữ liệu công ty vận tải giả lập, 1.200 chuyến từ 01/01/2025 đến 01/12/2026.")
with st.sidebar:
    st.caption("Chế độ: " + ("mô hình viết SQL" if service().llm else "chỉ trả lời câu hỏi đã có SQL mẫu"))
    with st.expander("Cấu trúc dữ liệu"):
        st.code(service().schema, language=None)
picked = st.pills("Câu hỏi mẫu", EXAMPLES, label_visibility="collapsed")
question = st.text_input("Câu hỏi", value=picked or "", placeholder="Ví dụ: Lợi nhuận năm 2025 là bao nhiêu?", max_chars=500)
if question.strip():
    try:
        with st.spinner("Đang truy vấn..."):
            result = service().answer(question)
    except (ModelError, QueryError) as error:
        st.error(str(error))
        st.stop()
    if result["mode"] == "no_match":
        st.warning("Chưa có SQL mẫu cho câu này. Đặt LLM_MODEL để mô hình tự viết SQL, hoặc thử câu gần giống:")
        st.markdown("\n".join(f"- {s}" for s in result["suggestions"]))
        st.stop()
    if result["error"]:
        st.error(f"Không tạo được câu truy vấn hợp lệ: {result['error']}")
    else:
        table = pd.DataFrame(result["rows"], columns=result["columns"])
        for column in table:
            if table[column].map(lambda v: hasattr(v, "quantize")).any():
                table[column] = table[column].astype(float)
        answer, chart = st.columns([3, 2], gap="large")
        answer.dataframe(table, hide_index=True, width="stretch")
        numbers = table.select_dtypes("number").columns
        if 1 < len(table) <= 31 and len(table.columns) == 2 and len(numbers):
            value = numbers[-1]
            chart.bar_chart(table, x=next(c for c in table.columns if c != value), y=value, horizontal=True, sort=False)
    if result["mode"] == "solved_question" and result["matched_question"] != result["question"]:
        st.info(f"Dùng SQL mẫu của câu: {result['matched_question']}")
    st.subheader("Câu SQL đã chạy")
    st.caption("Hãy đọc điều kiện lọc trước khi dùng con số này." + (f" Mô hình đã tự sửa {result['repairs']} lần." if result.get("repairs") else ""))
    try:
        st.code(sqlglot.transpile(result["sql"], read="postgres", write="postgres", pretty=True)[0], language="sql")
    except sqlglot.errors.SqlglotError:
        st.code(result["sql"], language="sql")
