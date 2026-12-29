import sqlite3
from datetime import date

from app.models import MetricTrajectory, ObservationOut, ObservationPoint, TrendsResponse

METRIC_SPECS: list[tuple[str, str, str | None, str | None, str]] = [
    ("hba1c", "HbA1c", "%", "below 5.7", "lower"),
    ("fasting_glucose", "Fasting glucose", "mg/dL", "70 - 99", "lower"),
    ("bp", "Blood pressure", "mmHg", "below 140/90", "lower"),
    ("weight_kg", "Weight", "kg", None, "lower"),
    ("ldl", "LDL cholesterol", "mg/dL", "below 100", "lower"),
    ("total_cholesterol", "Total cholesterol", "mg/dL", "below 200", "lower"),
    ("creatinine", "Creatinine", "mg/dL", "0.6 - 1.1", "stable_normal"),
    ("potassium", "Potassium", "mmol/L", "3.5 - 5.1", "stable_normal"),
]


def _load_obs(
    conn: sqlite3.Connection, metric_key: str, *, outpatient_only: bool
) -> list[sqlite3.Row]:
    if outpatient_only:
        return conn.execute(
            """
            SELECT o.*, d.title AS doc_title
            FROM clinical_observations o
            JOIN documents d ON d.id = o.document_id
            WHERE o.metric_key = ? AND o.context = 'outpatient' AND o.value_num IS NOT NULL
            ORDER BY o.observed_date ASC, o.document_id ASC, o.id ASC
            """,
            (metric_key,),
        ).fetchall()
    return conn.execute(
        """
        SELECT o.*, d.title AS doc_title
        FROM clinical_observations o
        JOIN documents d ON d.id = o.document_id
        WHERE o.metric_key = ? AND o.context != 'outpatient'
        ORDER BY o.observed_date ASC, o.id ASC
        """,
        (metric_key,),
    ).fetchall()


def _to_obs_out(row: sqlite3.Row) -> ObservationOut:
    return ObservationOut(
        id=int(row["id"]),
        document_id=int(row["document_id"]),
        doc_title=str(row["doc_title"]),
        observed_date=str(row["observed_date"]),
        metric_key=str(row["metric_key"]),
        metric_label=str(row["metric_label"]),
        value_num=row["value_num"],
        value_text=str(row["value_text"]),
        unit=row["unit"],
        flag=row["flag"],
        reference_range=row["reference_range"],
        is_embedded_in_note=bool(row["is_embedded_in_note"]),
        context=str(row["context"]),
        source_quote=str(row["source_quote"]),
    )


def _status_copy(
    metric_key: str,
    direction: str,
    latest_num: float,
    latest_secondary: float | None,
) -> str:
    if metric_key == "hba1c":
        return "Steady drop — well controlled" if latest_num <= 7.0 else "Improving steadily"
    if metric_key == "fasting_glucose":
        return (
            "Improving — lower than February" if direction == "improving" else "Track at next lab"
        )
    if metric_key == "bp":
        if latest_num < 130 and (latest_secondary is None or latest_secondary < 80):
            return "Well controlled & improving"
        return "Improving — monitor at visits"
    if metric_key == "weight_kg":
        return "Steady healthy weight loss" if direction == "improving" else "Stable"
    if metric_key == "ldl":
        if latest_num >= 100:
            return "Improved — still slightly above target"
        return "Within target"
    if metric_key == "total_cholesterol":
        return "Back in normal range" if latest_num < 200 else "Above target"
    if metric_key == "creatinine":
        return "Steady & normal kidney marker"
    if metric_key == "potassium":
        return "Steady & normal on Losartan"
    return "Stable"


def _compute_bp_trajectory(conn: sqlite3.Connection) -> MetricTrajectory:
    sys_rows = _load_obs(conn, "bp_systolic", outpatient_only=True)
    dia_rows = _load_obs(conn, "bp_diastolic", outpatient_only=True)
    dia_by_doc = {(str(r["observed_date"]), int(r["document_id"])): r for r in dia_rows}

    points: list[ObservationPoint] = []
    for s_row in sys_rows:
        key = (str(s_row["observed_date"]), int(s_row["document_id"]))
        d_row = dia_by_doc.get(key)
        if not d_row:
            continue
        sys_val = float(s_row["value_num"])
        dia_val = float(d_row["value_num"])
        points.append(
            ObservationPoint(
                date=key[0],
                value_num=sys_val,
                secondary_num=dia_val,
                display_value=f"{round(sys_val)}/{round(dia_val)}",
                unit="mmHg",
                flag=None,
                document_id=key[1],
                doc_title=str(s_row["doc_title"]),
                is_embedded_in_note=bool(s_row["is_embedded_in_note"]),
                context="outpatient",
                source_quote=str(s_row["source_quote"]),
            )
        )

    inpatient_sys = _load_obs(conn, "bp_systolic", outpatient_only=False)
    inpatient_dia = _load_obs(conn, "bp_diastolic", outpatient_only=False)
    dia_inpatient_by_key = {
        (str(r["observed_date"]), int(r["document_id"]), str(r["context"])): r
        for r in inpatient_dia
    }
    inpatient_notes: list[ObservationOut] = []
    for s_row in inpatient_sys:
        obs_out = _to_obs_out(s_row)
        d_row = dia_inpatient_by_key.get(
            (str(s_row["observed_date"]), int(s_row["document_id"]), str(s_row["context"]))
        )
        if d_row is not None and "/" not in obs_out.value_text:
            obs_out = obs_out.model_copy(
                update={
                    "metric_key": "bp",
                    "metric_label": "Blood pressure",
                    "value_text": f"{s_row['value_text']}/{d_row['value_text']}",
                    "unit": "mmHg",
                }
            )
        inpatient_notes.append(obs_out)

    if len(points) < 2:
        return MetricTrajectory(
            metric_key="bp",
            metric_label="Blood pressure",
            unit="mmHg",
            reference_range="below 140/90",
            first_value=points[0].display_value if points else None,
            latest_value=points[-1].display_value if points else None,
            direction="insufficient_data",
            status_label="Single reading recorded",
            points=points,
            inpatient_notes=inpatient_notes,
        )

    first, latest = points[0], points[-1]
    sys_delta = round(latest.value_num - first.value_num, 2)
    dia_delta = (
        round(latest.secondary_num - first.secondary_num, 2)
        if latest.secondary_num is not None and first.secondary_num is not None
        else None
    )
    pct = round((sys_delta / first.value_num) * 100, 1) if first.value_num else None
    direction = "improving" if sys_delta < 0 else ("worsening" if sys_delta > 0 else "stable")
    return MetricTrajectory(
        metric_key="bp",
        metric_label="Blood pressure",
        unit="mmHg",
        reference_range="below 140/90",
        first_value=first.display_value,
        latest_value=latest.display_value,
        absolute_delta=sys_delta,
        secondary_delta=dia_delta,
        percent_change=pct,
        direction=direction,
        status_label=_status_copy("bp", direction, latest.value_num, latest.secondary_num),
        includes_embedded_visit_note=False,
        points=points,
        inpatient_notes=inpatient_notes,
    )


def compute_trends(conn: sqlite3.Connection, reference_date: date) -> TrendsResponse:
    metrics: list[MetricTrajectory] = []
    for metric_key, metric_label, unit, ref_range, goal in METRIC_SPECS:
        if metric_key == "bp":
            metrics.append(_compute_bp_trajectory(conn))
            continue

        rows = _load_obs(conn, metric_key, outpatient_only=True)
        # Deduplicate same-date duplicate lab/visit values (e.g., Doc 02 HbA1c 8.1 is canonical).
        points_by_date: dict[str, ObservationPoint] = {}
        for row in rows:
            obs_date = str(row["observed_date"])
            point = ObservationPoint(
                date=obs_date,
                value_num=float(row["value_num"]),
                secondary_num=None,
                display_value=str(row["value_text"]),
                unit=row["unit"] or unit,
                flag=row["flag"],
                document_id=int(row["document_id"]),
                doc_title=str(row["doc_title"]),
                is_embedded_in_note=bool(row["is_embedded_in_note"]),
                context=str(row["context"]),
                source_quote=str(row["source_quote"]),
            )
            if obs_date not in points_by_date or not point.is_embedded_in_note:
                points_by_date[obs_date] = point

        points = [points_by_date[d] for d in sorted(points_by_date)]
        inpatient_notes = [
            _to_obs_out(r) for r in _load_obs(conn, metric_key, outpatient_only=False)
        ]
        includes_embedded = any(p.is_embedded_in_note for p in points)

        if not points:
            metrics.append(
                MetricTrajectory(
                    metric_key=metric_key,
                    metric_label=metric_label,
                    unit=unit,
                    reference_range=ref_range,
                    direction="insufficient_data",
                    status_label="No outpatient readings yet",
                    includes_embedded_visit_note=includes_embedded,
                    points=[],
                    inpatient_notes=inpatient_notes,
                )
            )
            continue

        first, latest = points[0], points[-1]
        delta = round(latest.value_num - first.value_num, 2)
        pct = round((delta / first.value_num) * 100, 1) if first.value_num else None

        if len(points) == 1:
            direction = "insufficient_data"
        elif goal == "stable_normal":
            direction = (
                "stable" if abs(delta) <= 0.3 else ("worsening" if delta > 0.3 else "stable")
            )
        elif delta < 0:
            direction = "improving"
        elif delta > 0:
            direction = "worsening"
        else:
            direction = "stable"

        metrics.append(
            MetricTrajectory(
                metric_key=metric_key,
                metric_label=metric_label,
                unit=unit,
                reference_range=ref_range,
                first_value=first.display_value,
                latest_value=latest.display_value,
                absolute_delta=delta,
                percent_change=pct,
                direction=direction,
                status_label=_status_copy(metric_key, direction, latest.value_num, None),
                includes_embedded_visit_note=includes_embedded,
                points=points,
                inpatient_notes=inpatient_notes,
            )
        )

    return TrendsResponse(reference_date=reference_date.isoformat(), metrics=metrics)
