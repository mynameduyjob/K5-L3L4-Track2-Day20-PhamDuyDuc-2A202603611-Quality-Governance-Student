import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review


def _strip_fence(text: str) -> str:
    match = re.search(r"```(?:ya?ml)?\s*\n(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else text.strip()


def _valid_draft_shape(doc: object) -> bool:
    if not isinstance(doc, dict):
        return False
    schema = doc.get("schema")
    if not isinstance(schema, list) or not schema or not isinstance(schema[0], dict):
        return False
    props = schema[0].get("properties")
    return isinstance(props, list) and all(isinstance(p, dict) and isinstance(p.get("name"), str) for p in props)


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    out = Path(out)
    raw_rows = read_jsonl(DATA / "integration/order_events.jsonl")[:50]
    filtered = []
    for row in raw_rows:
        if isinstance(row, dict) and isinstance(row.get("after"), dict):
            after = row["after"]
            filtered.append({
                k: after.get(k)
                for k in ("order_id", "customer_id", "status", "amount_vnd", "currency", "event_at")
            })
    messages = [
        {"role": "system", "content": "Draft an ODCS v3.2.0 DataContract YAML with apiVersion, kind, id, version, schema[0].properties."},
        {"role": "user", "content": f"Sample receipts (filtered):\n{canonical(filtered)}"},
    ]
    reply = draft(messages, out)
    cleaned = _strip_fence(reply)
    write_text(out / "stretch/draft.odcs.yaml", cleaned + "\n")
    try:
        document = yaml.safe_load(cleaned)
    except yaml.YAMLError:
        document = None
    if not _valid_draft_shape(document):
        issues = ["INVALID_DRAFT"]
    else:
        orders = load_contract(CONTRACTS / "orders.odcs.yaml")
        customers = load_contract(CONTRACTS / "customers.odcs.yaml")
        issues = review(document, orders, customers)
    write_json(out / "stretch/draft_review.json", {"issues": issues})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
