import streamlit as st
import pandas as pd
import os
import io
from scopus_analyzer import (
    search_scopus_api,
    fetch_pdf_links_parallel,
    match_sjr_data,
    score_and_rank
)

st.set_page_config(
    page_title="AI Liability Academic Researcher",
    page_icon="⚖️",
    layout="wide"
)

st.title("⚖️ AI Liability Academic Researcher & Scopus SJR Pipeline")
st.markdown("""
Ứng dụng hỗ trợ tìm kiếm, phân tích và lọc các bài báo khoa học thuộc lĩnh vực **Trách nhiệm pháp lý của chủ thể triển khai AI**.
Hệ thống tự động liên kết dữ liệu xếp hạng tạp chí của **SCImago (SJR Q1-Q4)** và tìm kiếm link PDF miễn phí (**Open Access via Unpaywall**).
""")

st.sidebar.header("⚙️ Cấu hình API & Dữ liệu")
api_key = st.sidebar.text_input("Elsevier API Key", value="6c0d6be0894157260026fa634d5a19d7", type="password")
inst_token = st.sidebar.text_input("Institutional Token (Nếu có)", value="", type="password")
email = st.sidebar.text_input("Email (để quét PDF Unpaywall)", value="researcher@example.com")

st.sidebar.markdown("---")
st.sidebar.header("📂 Tải lên cơ sở dữ liệu SJR")
sjr_file = st.sidebar.file_uploader("Upload file SCImago SJR CSV", type=["csv"])

if sjr_file is not None:
    sjr_path = "temp_sjr.csv"
    with open(sjr_path, "wb") as f:
        f.write(sjr_file.getbuffer())
    st.sidebar.success("✅ Upload thành công!")
else:
    sjr_path = None
    st.sidebar.warning("⚠️ Vui lòng upload file SJR CSV tải từ scimagojr.com!")

st.header("🔍 Thiết lập Từ khóa & Truy vấn")

col1, col2, col3 = st.columns(3)

with col1:
    st.subheader("🤖 Nhóm 1: AI / Công nghệ")
    ai_input = st.text_area(
        "Nhập các từ khóa AI (mỗi dòng một cụm)",
        value='"artificial intelligence"\n"AI"\n"algorithm"\n"algorithmic system"'
    )

with col2:
    st.subheader("⚖️ Nhóm 2: Trách nhiệm pháp lý")
    liab_input = st.text_area(
        "Nhập các từ khóa Pháp lý (mỗi dòng một cụm)",
        value='"liability"\n"civil liability"\n"strict liability"\n"legal responsibility"'
    )

with col3:
    st.subheader("🏢 Nhóm 3: Chủ thể triển khai / Luật")
    dep_input = st.text_area(
        "Nhập các từ khóa Đối tượng (mỗi dòng một cụm)",
        value='"deployer"\n"operator"\n"user organization"\n"EU AI Act"'
    )

limit = st.slider("Số lượng bài viết tối đa cần lấy mỗi truy vấn", min_value=10, max_value=200, value=50, step=10)

ai_terms = [t.strip() for t in ai_input.split("\n") if t.strip()]
liab_terms = [t.strip() for t in liab_input.split("\n") if t.strip()]
dep_terms = [t.strip() for t in dep_input.split("\n") if t.strip()]

q1 = f"TITLE-ABS-KEY(({' OR '.join(ai_terms)}) AND ({' OR '.join(liab_terms)}) AND ({' OR '.join(dep_terms)}))"
q2 = f"TITLE-ABS-KEY(\"strict liability\" AND ({' OR '.join(ai_terms)} OR {' OR '.join(dep_terms)}))"
q3 = f"TITLE-ABS-KEY(\"EU AI Act\" AND ({' OR '.join(dep_terms)} OR {' OR '.join(liab_terms)}))"

with st.expander("👁️ Xem các câu truy vấn Scopus sẽ chạy"):
    st.code(f"Query 1: {q1}\n\nQuery 2: {q2}\n\nQuery 3: {q3}", language="sql")

if st.button("🚀 Bắt đầu thu thập & Phân tích", type="primary"):
    if not api_key:
        st.error("❌ Vui lòng nhập Elsevier API Key ở thanh bên trái!")
    elif not sjr_path:
        st.error("❌ Vui lòng upload file SJR CSV ở thanh bên trái!")
    else:
        st.info("⚡ Đang thực hiện quy trình tự động... Vui lòng đợi trong giây lát.")
        
        all_papers = []
        seen_dois = set()
        seen_titles = set()
        
        progress_bar = st.progress(0)
        
        queries = [q1, q2, q3]
        for i, q in enumerate(queries):
            st.write(f"🔄 Đang chạy truy vấn {i+1}/3...")
            papers = search_scopus_api(q, api_key, inst_token, limit)
            st.write(f"  ↳ Tìm thấy {len(papers)} bài viết.")
            
            for p in papers:
                doi = p.get("doi", "").lower().strip()
                title = p.get("title", "").lower().strip()
                
                if doi and doi in seen_dois:
                    continue
                if title and title in seen_titles:
                    continue
                    
                if doi:
                    seen_dois.add(doi)
                if title:
                    seen_titles.add(title)
                all_papers.append(p)
            progress_bar.progress((i + 1) / 4)
            
        st.success(f"🎉 Đã thu thập tổng cộng {len(all_papers)} bài viết độc bản!")
        
        if all_papers:
            st.write("🔄 Đang tìm kiếm link PDF miễn phí (Unpaywall)...")
            all_papers = fetch_pdf_links_parallel(all_papers, email)
            progress_bar.progress(0.85)
            
            st.write("🔄 Đang liên kết phân hạng SCImago SJR (ISSN & Fuzzy)...")
            df = pd.DataFrame(all_papers)
            try:
                df = match_sjr_data(df, sjr_path)
            except Exception as e:
                st.error(f"❌ Lỗi khi đối chiếu SJR: {e}")
                st.stop()
                
            df = score_and_rank(df)
            progress_bar.progress(1.0)
            
            st.success("✅ Quy trình hoàn tất thành công!")
            st.session_state["results_df"] = df
        else:
            st.warning("⚠️ Không tìm thấy bài viết nào từ các truy vấn trên.")

if "results_df" in st.session_state:
    df = st.session_state["results_df"]
    
    st.header("📊 Kết quả Phân tích & Lọc")
    
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tổng số bài", len(df))
    c2.metric("Tạp chí Q1", len(df[df["quartile"] == "Q1"]))
    c3.metric("Tạp chí Q2", len(df[df["quartile"] == "Q2"]))
    c4.metric("Có link tải PDF", len(df[df["pdf_link"] != ""]))
    
    st.subheader("🎯 Bộ lọc kết quả")
    col_f1, col_f2, col_f3 = st.columns(3)
    
    with col_f1:
        selected_quartiles = st.multiselect(
            "Lọc theo Phân hạng (Quartiles)",
            options=["Q1", "Q2", "Q3", "Q4", "Unranked"],
            default=["Q1", "Q2", "Q3", "Q4", "Unranked"]
        )
        
    with col_f2:
        only_oa = st.checkbox("Chỉ hiển thị bài có file PDF tải trực tiếp (Open Access)", value=False)
        
    with col_f3:
        min_score = st.slider("Điểm Relevance tối thiểu", min_value=0, max_value=int(df["relevance_score"].max() or 1), value=0)
        
    filtered_df = df[
        (df["quartile"].isin(selected_quartiles)) &
        (df["relevance_score"] >= min_score)
    ]
    if only_oa:
        filtered_df = filtered_df[filtered_df["pdf_link"] != ""]
        
    st.write(f"Đang hiển thị **{len(filtered_df)}** trên tổng số **{len(df)}** bài viết.")
    
    col_dl1, col_dl2 = st.columns(2)
    with col_dl1:
        csv_data = filtered_df.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 Tải xuống kết quả dạng CSV",
            data=csv_data,
            file_name="ket_qua_nghien_cuu.csv",
            mime="text/csv"
        )
    with col_dl2:
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
            filtered_df.to_excel(writer, index=False)
        st.download_button(
            label="📥 Tải xuống kết quả dạng Excel (.xlsx)",
            data=buffer.getvalue(),
            file_name="ket_qua_nghien_cuu.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        
    display_df = filtered_df.copy()
    
    def make_clickable_pdf(url):
        if url:
            return f'<a href="{url}" target="_blank">📥 Download PDF</a>'
        return "🔒 Closed Access"
        
    def make_clickable_doi(doi):
        if doi:
            return f'<a href="https://doi.org/{doi}" target="_blank">{doi}</a>'
        return ""
        
    display_df["Download Link"] = display_df["pdf_link"].apply(make_clickable_pdf)
    display_df["DOI Link"] = display_df["doi"].apply(make_clickable_doi)
    
    cols_to_show = [
        "title", "journal", "quartile", "sjr_score", 
        "relevance_score", "citations", "coverDate", 
        "Download Link", "DOI Link", "match_method", "categories"
    ]
    
    cols_to_show = [c for c in cols_to_show if c in display_df.columns]
    
    st.write(display_df[cols_to_show].to_html(escape=False, index=False), unsafe_allow_html=True)
