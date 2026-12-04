import statistics


def _prop_unit(prop: dict):
    for item in prop.get("customProperties", []):
        if isinstance(item, dict) and item.get("property") == "unit":
            return item.get("value")
    return None


def classify_unit_change(base_props: list, candidate_props: list) -> list:
    """Nhận danh sách property ODCS của bản base và candidate.
    Đơn vị nằm trong customProperties với property == "unit" (ODCS 3.x không có trường unit cho cột).
    Trả [{"column", "from", "to", "change": "major"}] cho mỗi cột có mặt ở cả hai bản mà đơn vị khác nhau,
    sắp theo tên cột. Kiểu dữ liệu giữ nguyên vẫn là major vì ý nghĩa giá trị đổi (km → m).

    Khi bị kẹt, xem Track 5 Ngày 4, tình huống km → m.
    """
    old = {p["name"]: p for p in base_props}
    new = {p["name"]: p for p in candidate_props}
    changes = []
    for name in sorted(old.keys() & new.keys()):
        old_unit = _prop_unit(old[name])
        new_unit = _prop_unit(new[name])
        if old_unit != new_unit:
            changes.append({"column": name, "from": old_unit, "to": new_unit, "change": "major"})
    return changes


def unit_drift_check(baseline: list, observed: list, low: float = 0.5, high: float = 2.0) -> dict:
    """So trung vị quan sát với trung vị nền của cùng cột.
    Trả {"median_ratio": float làm tròn 3 chữ số hoặc None, "action": "PASS" | "BLOCK" | "NO_DATA"}.
    Danh sách rỗng hoặc trung vị nền bằng 0 cho NO_DATA. Tỷ lệ ngoài [low, high] cho BLOCK.
    """
    if not baseline or not observed:
        return {"median_ratio": None, "action": "NO_DATA"}
    base_med = statistics.median(baseline)
    if base_med == 0:
        return {"median_ratio": None, "action": "NO_DATA"}
    ratio = statistics.median(observed) / base_med
    action = "PASS" if low <= ratio <= high else "BLOCK"
    return {"median_ratio": round(ratio, 3), "action": action}
