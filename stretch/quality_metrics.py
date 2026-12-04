"""S13: xuất kết quả chất lượng thành metric Prometheus (Track 5 / Module 6: Prometheus + Grafana).

Job batch không sống đủ lâu để Prometheus scrape, nên mẫu chuẩn là đẩy lên Pushgateway
rồi Prometheus scrape Pushgateway với honor_labels: true. Bài này viết định dạng text exposition
bằng tay để hiểu nó; khi làm thật có thể dùng prometheus-client (CollectorRegistry + push_to_gateway).
"""

from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from lib.clock import parse_utc

ACTION_LEVEL = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def _escape_label(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _format_labels(labels: dict[str, str]) -> str:
    pairs = [f'{k}="{_escape_label(labels[k])}"' for k in sorted(labels)]
    return "{" + ",".join(pairs) + "}"


def render_metrics(rules: list, batch_action: str, finished_at: str) -> str:
    """Nhận kết quả luật [{"rule_id", "dimension", "pass_rate" (0–100 hoặc None), "eligible_count"}],
    hành động của batch (PASS/WARN/QUARANTINE/HOLD) và mốc kết thúc UTC "...Z".
    Trả văn bản text exposition 0.0.4, mỗi họ metric có dòng # HELP và # TYPE gauge:
    - n20_quality_rule_pass_ratio{dimension,rule_id}: pass_rate / 100, làm tròn 4 chữ số.
      Luật có pass_rate None (không có hàng đủ điều kiện) thì bỏ qua, không phát NaN.
    - n20_quality_rule_eligible_rows{dimension,rule_id}: eligible_count (mọi luật).
    - n20_quality_batch_action_level: theo ACTION_LEVEL.
    - n20_quality_last_success_timestamp_seconds: epoch giây của finished_at, chỉ khi batch PASS hoặc WARN.
    Nhãn sắp theo tên; giá trị nhãn thoát \\ thành \\\\, " thành \\" và xuống dòng thành \\n.
    Mẫu trong cùng họ sắp theo rule_id. Văn bản kết thúc bằng một ký tự xuống dòng.
    """
    if batch_action not in ACTION_LEVEL:
        raise ValueError(f"Hành động batch không hợp lệ: {batch_action}")
    ordered = sorted(rules, key=lambda item: item["rule_id"])
    lines: list[str] = []

    pass_samples = [r for r in ordered if r.get("pass_rate") is not None]
    lines.append("# HELP n20_quality_rule_pass_ratio Pass ratio (0 to 1) per quality rule.")
    lines.append("# TYPE n20_quality_rule_pass_ratio gauge")
    for rule in pass_samples:
        lbl = _format_labels({"dimension": rule["dimension"], "rule_id": rule["rule_id"]})
        ratio = round(float(rule["pass_rate"]) / 100.0, 4)
        lines.append(f"n20_quality_rule_pass_ratio{lbl} {ratio}")

    lines.append("# HELP n20_quality_rule_eligible_rows Number of eligible rows evaluated per quality rule.")
    lines.append("# TYPE n20_quality_rule_eligible_rows gauge")
    for rule in ordered:
        lbl = _format_labels({"dimension": rule["dimension"], "rule_id": rule["rule_id"]})
        lines.append(f"n20_quality_rule_eligible_rows{lbl} {rule['eligible_count']}")

    lines.append("# HELP n20_quality_batch_action_level Severity level of the batch quality action.")
    lines.append("# TYPE n20_quality_batch_action_level gauge")
    lines.append(f"n20_quality_batch_action_level {ACTION_LEVEL[batch_action]}")

    if batch_action in ("PASS", "WARN"):
        epoch = parse_utc(finished_at).timestamp()
        epoch_str = str(int(epoch)) if epoch.is_integer() else str(epoch)
        lines.append("# HELP n20_quality_last_success_timestamp_seconds UTC epoch seconds of last successful batch.")
        lines.append("# TYPE n20_quality_last_success_timestamp_seconds gauge")
        lines.append(f"n20_quality_last_success_timestamp_seconds {epoch_str}")

    return "\n".join(lines) + "\n"


def push_metrics(text: str, gateway_url: str, job: str = "n20_quality") -> int:
    """Tùy chọn, cần Pushgateway (compose profile obs). Gửi PUT {gateway_url}/metrics/job/{job}
    với Content-Type "text/plain; version=0.0.4". Trả mã HTTP. Chỉ chạy với địa chỉ 127.0.0.1.
    """
    parsed = urlsplit(gateway_url)
    if parsed.hostname != "127.0.0.1":
        raise ValueError("Chỉ cho phép đẩy metric tới địa chỉ loopback 127.0.0.1")
    url = f"{gateway_url.rstrip('/')}/metrics/job/{job}"
    req = Request(url, data=text.encode("utf-8"), method="PUT",
                  headers={"Content-Type": "text/plain; version=0.0.4"})
    with urlopen(req, timeout=10) as response:
        return response.status
