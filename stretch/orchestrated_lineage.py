"""S11: lineage cấp orchestrator. Mô phỏng sự kiện mà provider OpenLineage của Airflow 3 phát ra.

Một DAG run có job tên dag_id, jobType DAG. Mỗi task có job tên "{dag_id}.{task_id}", jobType TASK,
và facet parent trỏ về DAG run (root cũng là DAG run). Nhờ đó Marquez/DataHub nối task với DAG.
Hằng số và hàm kiểm nằm ở stretch/ol_facets.py; runId dùng lib.clock.run_id(batch, job).
"""


from collections import defaultdict
from datetime import timedelta

from lib.clock import parse_utc, run_id, utc
from lib.runevent import RUN_SCHEMA
from stretch.ol_facets import JOB_TYPE_SCHEMA, NAMESPACE, PARENT_SCHEMA, PRODUCER


def _make_event(event_type: str, event_time: str, job_name: str, run_identifier: str,
                run_facets: dict, job_facets: dict, inputs: list[str], outputs: list[str]) -> dict:
    return {
        "eventType": event_type,
        "eventTime": event_time,
        "producer": PRODUCER,
        "schemaURL": RUN_SCHEMA + "#/$defs/RunEvent",
        "run": {"runId": run_identifier, "facets": run_facets},
        "job": {"namespace": NAMESPACE, "name": job_name, "facets": job_facets},
        "inputs": [{"namespace": NAMESPACE, "name": name, "facets": {}} for name in inputs],
        "outputs": [{"namespace": NAMESPACE, "name": name, "facets": {}} for name in outputs],
    }


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    """Nhận dag_id, logical_date UTC dạng "...Z", danh sách task theo thứ tự chạy
    [{"task_id", "inputs": [tên dataset], "outputs": [tên dataset]}] và task lỗi (nếu có).
    Trả danh sách RunEvent 2-0-2 theo thứ tự thời gian:
    DAG START, rồi mỗi task START và COMPLETE (task lỗi phát FAIL, các task sau không chạy),
    cuối cùng DAG COMPLETE hoặc FAIL.

    Quy ước:
    - batch = "{dag_id}/{logical_date}"; runId = run_id(batch, tên job).
    - eventTime = logical_date + i giây, i là chỉ số sự kiện trong danh sách (0, 1, 2, ...).
    - job.facets.jobType: processingType "BATCH", integration "AIRFLOW", jobType "DAG" hoặc "TASK".
    - Sự kiện task có run.facets.parent: run.runId và job của DAG, root cũng trỏ về DAG run.
    - Dataset dùng namespace NAMESPACE, facets rỗng. Sự kiện DAG không có inputs/outputs.
    Mọi facet có _producer = PRODUCER và _schemaURL đúng phiên bản. validate_full phải qua.

    Khi bị kẹt, xem docs/STRETCH.md mục S11 và tài liệu Airflow OpenLineage "Job hierarchy".
    """
    base_dt = parse_utc(logical_date)
    batch = f"{dag_id}/{logical_date}"
    dag_rid = run_id(batch, dag_id)
    dag_job_type = {
        "_producer": PRODUCER,
        "_schemaURL": JOB_TYPE_SCHEMA,
        "processingType": "BATCH",
        "integration": "AIRFLOW",
        "jobType": "DAG",
    }
    task_job_type = {
        "_producer": PRODUCER,
        "_schemaURL": JOB_TYPE_SCHEMA,
        "processingType": "BATCH",
        "integration": "AIRFLOW",
        "jobType": "TASK",
    }
    parent_facet = {
        "_producer": PRODUCER,
        "_schemaURL": PARENT_SCHEMA,
        "run": {"runId": dag_rid},
        "job": {"namespace": NAMESPACE, "name": dag_id},
        "root": {
            "run": {"runId": dag_rid},
            "job": {"namespace": NAMESPACE, "name": dag_id},
        },
    }

    events: list[dict] = []

    def emit(event_type: str, job_name: str, rid: str, run_facets: dict, job_facets: dict,
             inputs: list[str], outputs: list[str]) -> None:
        event_time = utc(base_dt + timedelta(seconds=len(events)))
        events.append(_make_event(event_type, event_time, job_name, rid, run_facets, job_facets, inputs, outputs))

    emit("START", dag_id, dag_rid, {}, {"jobType": dag_job_type}, [], [])
    dag_failed = False
    for task in tasks:
        task_job = f"{dag_id}.{task['task_id']}"
        task_rid = run_id(batch, task_job)
        task_inputs = list(task.get("inputs", []))
        task_outputs = list(task.get("outputs", []))
        emit("START", task_job, task_rid, {"parent": parent_facet}, {"jobType": task_job_type}, task_inputs, [])
        if task["task_id"] == failed_task:
            emit("FAIL", task_job, task_rid, {"parent": parent_facet}, {"jobType": task_job_type}, task_inputs, [])
            dag_failed = True
            break
        emit("COMPLETE", task_job, task_rid, {"parent": parent_facet}, {"jobType": task_job_type},
             task_inputs, task_outputs)
    emit("FAIL" if dag_failed else "COMPLETE", dag_id, dag_rid, {}, {"jobType": dag_job_type}, [], [])
    return events


def derive_task_graph(events: list) -> list:
    """Nhận danh sách sự kiện do dag_run_events tạo.
    Chỉ xét sự kiện COMPLETE của task (có facet parent). Một cạnh nối task A → task B khi một output
    của A là input của B và cả hai cùng DAG run. Trả [{"upstream", "downstream", "dataset"}]
    với upstream/downstream là tên job, sắp theo (upstream, downstream, dataset).
    """
    by_parent: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        if event.get("eventType") != "COMPLETE":
            continue
        parent = event.get("run", {}).get("facets", {}).get("parent")
        if not parent:
            continue
        by_parent[parent["run"]["runId"]].append(event)

    edges: set[tuple[str, str, str]] = set()
    for group in by_parent.values():
        for upstream in group:
            up_name = upstream["job"]["name"]
            up_outputs = {ds["name"] for ds in upstream.get("outputs", [])}
            if not up_outputs:
                continue
            for downstream in group:
                down_name = downstream["job"]["name"]
                if up_name == down_name:
                    continue
                down_inputs = {ds["name"] for ds in downstream.get("inputs", [])}
                for ds_name in up_outputs & down_inputs:
                    edges.add((up_name, down_name, ds_name))
    return [
        {"upstream": u, "downstream": d, "dataset": ds}
        for u, d, ds in sorted(edges)
    ]
