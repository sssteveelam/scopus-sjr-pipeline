# AI Liability Academic Researcher & Scopus SJR Pipeline

Dự án Python giúp tự động hóa quá trình thu thập tài liệu học thuật từ **Scopus**, đối chiếu phân hạng tạp chí từ **SCImago SJR (Q1-Q4)** và tìm kiếm link PDF miễn phí (**Open Access**) thông qua **Unpaywall API**.

## 🛠️ Hướng dẫn cài đặt

1. Đảm bảo máy tính đã cài đặt Python 3.10+
2. Giải nén thư mục và mở CMD/Terminal tại thư mục đó.
3. Cài đặt các thư viện phụ thuộc:
   ```bash
   pip install -r requirements.txt
   ```

## 🚀 Cách chạy dòng lệnh (CLI)

Chạy script với các tham số tương ứng (Thay thế mã API Key và tên file SJR CSV của bạn):
```bash
python cli_run.py --api-key "6c0d6be0894157260026fa634d5a19d7" --sjr-csv "scimagojr_2025.csv" --limit 50 --output "ket_qua_nghien_cuu.xlsx"
```

## 🖥️ Cách chạy giao diện Web (Streamlit)

Khởi chạy giao diện Web tương tác, trực quan:
```bash
streamlit run app.py
```
Giao diện cho phép bạn:
- Tự cấu hình từ khóa linh hoạt bằng ô nhập liệu.
- Upload trực tiếp file SJR CSV.
- Lọc trực quan theo Phân hạng (Q1-Q4), Relevance Score và bài báo có PDF (Open Access).
- Xuất file báo cáo Excel/CSV chỉ với 1 nút nhấn.
