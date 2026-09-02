import urllib.parse

from .models import StandardProcess


def generate_vietqr_url(order):
    store = order.store
    bank = store.bank if store.bank else "MB"
    account_no = store.bank_account_no if store.bank_account_no else "0000000000"
    raw_name = store.bank_account_name if store.bank_account_name else "CHUA CAP NHAT"
    account_name = urllib.parse.quote(raw_name)
    amount = int(order.total)
    description = f"DH_{order.id}"
    order.payment_code = description
    order.save(update_fields=['payment_code'])
    url = f"https://img.vietqr.io/image/{bank}-{account_no}-compact.png?amount={amount}&addInfo={description}&accountName={account_name}"
    return url

def get_expense_category(product_category_name):
    name = product_category_name.lower()
    if 'phân' in name:
        return 'FERTILIZER'
    elif 'thuốc' in name:
        return 'PESTICIDE'
    elif 'giống' in name or 'lúa' in name:
        return 'SEED'
    elif 'máy bay' in name:
        return 'DRONE'
    elif 'nhân công' in name or 'mướn' in name:
        return 'SALARY'
    return 'OTHER'


def generate_standard_process(rice_variety):
    T = rice_variety.growth_days
    if not T or T < 85:
        T = 90
    processes = [
        {
            "day_age": -5,
            "title": "Làm đất và Quản lý rơm rạ",
            "description": "Thu gom rơm rạ khỏi ruộng bằng máy cuốn rơm. Cày ải phơi đất, lồng phẳng. Nếu cày vùi rơm rạ phải dùng chế phẩm vi sinh phân hủy  trước sạ 10-15 ngày để tránh ngộ độc hữu cơ."
        },
        {
            "day_age": 0,
            "title": "Gieo sạ",
            "description": "Áp dụng sạ hàng hoặc cấy bằng máy. Lượng giống 60-80 kg/ha theo chuẩn Đề án 1 triệu ha. Giống phải đạt cấp xác nhận."
        },
        {
            "day_age": 2,
            "title": "Phun diệt cỏ và vô nước",
            "description": "Phun thuốc diệt cỏ tiền nảy mầm. Sau 3-5 ngày bắt đầu vô nước lấp xấp mặt ruộng."
        },
        {
            "day_age": 10,
            "title": "Bón phân lần 1 (Thúc đẻ nhánh)",
            "description": "Bón phân kết hợp giữ mực nước ruộng 3-5cm. Bắt đầu áp dụng chu kỳ tưới Ngập - Khô xen kẽ lần 1."
        },
        {
            "day_age": 20,
            "title": "Bón phân lần 2",
            "description": "Bón thúc đẻ nhánh tối đa. Tiếp tục theo dõi và áp dụng tưới Ngập - Khô xen kẽ."
        },
        {
            "day_age": int(T * 0.35),
            "title": "Rút nước phơi ruộng (Giữa vụ)",
            "description": "Rút cạn nước hoàn toàn để ruộng nứt nẻ chân chim trong khoảng 7-10 ngày. Giúp rễ lúa ăn sâu, chống đổ ngã, hạn chế đẻ nhánh vô hiệu và giảm cực mạnh phát thải khí mê-tan."
        },
        {
            "day_age": T - 55,
            "title": "Bón phân lần 3 (Đón đòng)",
            "description": "Cho nước vào ruộng lại. Sử dụng bảng so màu lá lúa để quyết định lượng phân Đạm cần bón. Bón kết hợp Kali để hạt lúa vô gạo tốt."
        },
        {
            "day_age": T - 40,
            "title": "Phòng trừ dịch hại (Trước trổ)",
            "description": "Áp dụng quản lý dịch hại tổng hợp. Phun thuốc ngừa Đạo ôn cổ bông và Lem lép hạt."
        },
        {
            "day_age": T - 25,
            "title": "Phòng trừ dịch hại (Sau trổ)",
            "description": "Khi lúa trổ đều, phun lặp lại để quản lý hạt lúa sáng mẩy nếu có áp lực dịch bệnh."
        },
        {
            "day_age": T - 12,
            "title": "Tháo cạn nước trước thu hoạch",
            "description": "Tháo cạn nước trong ruộng để lúa chín đồng đều, cứng cây và thuận tiện cho máy gặt đập liên hợp di chuyển."
        },
        {
            "day_age": T,
            "title": "Thu hoạch ",
            "description": "Tiến hành thu hoạch lúa."
        },
    ]
    process_instances = []
    for item in processes:
        obj = StandardProcess(
            rice_variety=rice_variety,
            day_age=item["day_age"],
            title=item["title"],
            description=item["description"]
        )
        process_instances.append(obj)
    StandardProcess.objects.bulk_create(process_instances)