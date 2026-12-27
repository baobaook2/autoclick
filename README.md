# Auto Clicker (Random Delay)

Phần mềm Auto Clicker gọn nhẹ cho Windows viết bằng Python + Tkinter (Dark Mode tối giản), hỗ trợ **Random Delay**, **Global Hotkey**, và tự động đóng gói thành `AutoClicker.exe` qua GitHub Actions.

## Tính năng chính
- **Random Delay (ms):** Tự động sinh thời gian chờ ngẫu nhiên trong khoảng `[Min, Max]` cho mỗi lần click (có kiểm tra lỗi nếu `Min < 0` hoặc `Min > Max`).
- **Tùy chọn click:** Nút Trái / Phải / Giữa, kiểu Đơn (Single) / Đúp (Double).
- **Vị trí click:** Theo vị trí chuột hiện tại hoặc tọa độ cố định `(X, Y)` với nút **Lấy tọa độ** (di chuột rồi nhấn `Enter` hoặc `Space`, nhấn `Esc` để hủy).
- **Chế độ lặp:** Vô hạn hoặc theo số lần nhập sẵn, hiển thị bộ đếm trực tiếp.
- **Global Hotkey:** Mặc định `F6` để Bật / Tắt ở bất kỳ đâu, có thể đổi phím trực tiếp trên giao diện.
- **Tự lưu cấu hình:** Lưu lại thiết lập lần dùng gần nhất vào `config.json` cạnh file `.exe`.

## Tải file `.exe` từ GitHub
1. Mở repository trên GitHub và chuyển sang tab **Actions**.
2. Chọn lần chạy workflow **Build Windows EXE** mới nhất (có dấu tích xanh).
3. Kéo xuống mục **Artifacts** và tải `AutoClicker-Windows` về, giải nén để dùng `AutoClicker.exe`.
4. Nếu bạn push tag dạng `v1.0.0`, file `AutoClicker.exe` cũng sẽ xuất hiện sẵn trong mục **Releases**.

> Lưu ý: Một số phần mềm diệt virus hoặc Windows Defender có thể cảnh báo nhầm với file `.exe` tự đóng gói bằng PyInstaller chưa ký số.

## Chạy thử bằng Python (tùy chọn)
```bash
pip install -r requirements.txt
python main.py
```
