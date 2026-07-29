import urllib.parse
def generate_vietqr_url(order):
    store = order.store
    bank_id = store.bank_id if store.bank_id else "MB"
    account_no = store.bank_account_no if store.bank_account_no else "0000000000"
    raw_name = store.bank_account_name if store.bank_account_name else "CHUA CAP NHAT"
    account_name = urllib.parse.quote(raw_name)
    amount = int(order.total)
    description = f"DH_{order.id}"
    order.payment_code = description
    order.save(update_fields=['payment_code'])
    url = f"https://img.vietqr.io/image/{bank_id}-{account_no}-compact.png?amount={amount}&addInfo={description}&accountName={account_name}"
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