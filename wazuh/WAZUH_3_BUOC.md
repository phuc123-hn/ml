# WebGuard + Wazuh: nối trong 3 bước

Không cần mã nguồn của web, không cần mô hình, không mở cổng. Web chỉ ghi một file log JSON; Wazuh đọc file đó.

**Điều kiện:** Wazuh agent chạy trên máy đang chạy web (hoặc máy có file log).

## Bước 1: Manager (nhận luật)
Chép `webguard_rules.xml` vào `/var/ossec/etc/rules/` rồi khởi động lại manager:
```
sudo systemctl restart wazuh-manager
```

## Bước 2: Máy chạy web (đọc log)
Dán nội dung `ossec_localfile_snippet.xml` vào `ossec.conf` của agent (trong `<ossec_config>`), sửa đường dẫn nếu cần, rồi:
```
sudo systemctl restart wazuh-agent
```
Web ghi vào `/var/log/webguard/events.jsonl` (đổi bằng biến môi trường `WEBGUARD_LOG`). Trên Windows dùng đường dẫn đầy đủ của `webguard_events.jsonl`.

## Bước 3: Thử
Trên manager chạy `/var/ossec/bin/wazuh-logtest`, dán MỘT dòng từ `sample_events.jsonl` (dữ liệu giả):
- dòng có `"wg_decision":"block"` → mong đợi luật **100902** (level 10)
- dòng có `"wg_decision":"warn"` → mong đợi luật **100901** (level 8)
- dòng có `"wg_decision":"allow"` và `"wg_ml_flag":"yes"` → mong đợi luật **100903** (level 6, chỉ tư vấn)

## Ghi chú
- Chỉ request bị gắn cờ mới được ghi, và log **không chứa nội dung request** (chỉ đường dẫn, tên tham số, SHA-256, độ dài).
- Điểm mô hình là **tư vấn, chưa đo, chưa tuyên bố được gì**. Luật cho nó dừng ở level 6 nên không tự mở sự cố.
- Wazuh Autopilot (nếu dùng) mặc định chỉ nhận cảnh báo từ level 10 trở lên, tức là chỉ các `block`.
- **Chưa kiểm tra trên Wazuh thật.** Nếu `wazuh-logtest` không khớp, kiểm tra trước tiên: bộ giải mã `json` có bật không, và agent có quyền đọc file log không.
- Gỡ bỏ: xóa file luật và khối `localfile`, khởi động lại.
