from lib.contracts import contract_columns, contract_primary_key, enum
from lib.types import Contract


def review(document: dict, orders: Contract, customers: Contract) -> list[str]:
    """Nhận document ODCS dự thảo (dict đọc từ YAML) và hai đối tượng Contract chuẩn
    (lib.contracts.load_contract), không phải dict.
    Trả danh sách mã sai lệch, mỗi mã tối đa một lần: PHONE_CLASSIFICATION (nhãn phone khác
    customers), AMOUNT_REQUIRED (required của amount_vnd khác orders), STATUS_ENUM (miền status
    khác orders), PRIMARY_KEY (khóa chính khác orders). Bản nháp không đọc được thành hợp đồng
    được ghi nhận ở run() bằng mã INVALID_DRAFT.
    So cả thuộc tính thiếu và miền enum thiếu giá trị.
    Bản nháp mock có 4 sai lệch, trong đó enum status thiếu 1 giá trị.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    draft = Contract(document, "")
    draft_cols = contract_columns(draft)
    order_cols = contract_columns(orders)
    customer_cols = contract_columns(customers)

    issues: list[str] = []
    if draft_cols.get("phone", {}).get("classification") != customer_cols["phone"].get("classification"):
        issues.append("PHONE_CLASSIFICATION")
    if bool(draft_cols.get("amount_vnd", {}).get("required", False)) != bool(
        order_cols["amount_vnd"].get("required", False)
    ):
        issues.append("AMOUNT_REQUIRED")
    draft_status_enum = enum(draft_cols.get("status", {}))
    order_status_enum = enum(order_cols["status"])
    if (
        "status" not in draft_cols
        or (draft_status_enum is None) != (order_status_enum is None)
        or (
            draft_status_enum is not None
            and order_status_enum is not None
            and set(draft_status_enum) != set(order_status_enum)
        )
    ):
        issues.append("STATUS_ENUM")
    if contract_primary_key(draft) != contract_primary_key(orders):
        issues.append("PRIMARY_KEY")
    return issues
