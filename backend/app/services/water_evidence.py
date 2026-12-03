"""水质证据与复测版本解析。

复测（water_quality_retest）只替代指定采样点和指定参数：
- 同一水样的其它参数（如盐度）仍从原水质条目取用；
- 邻近站的任何参数不受影响；
- 已被替代的旧版本仍可回查，但不再进入当前趋势。

健康判定采用单（sea_area_health）在提交评级时通过本模块冻结一份证据快照，
保证同一轮判定的分级与具体数字来自同一份当时可查的水质证据。
"""
from __future__ import annotations

from typing import Any

# 可被复测替代的水质参数：参数名 -> 读数单位后缀
RETESTABLE_PARAMS: dict[str, str] = {
    "溶解氧": "mg/L",
    "水温读数": "℃",
    "盐度读数": "psu",
    "pH值": "",
    "浊度": "NTU",
}

# 溶解氧健康分级阈值（mg/L）：从差到好逐级判定
DO_GRADES: list[tuple[float, str]] = [
    (3.0, "差"),
    (5.0, "亚健康"),
    (7.0, "良好"),
]


def grade_for_do(value: float) -> str:
    """按溶解氧读数给出健康分级。"""
    for threshold, grade in DO_GRADES:
        if value < threshold:
            return grade
    return "优秀"


def parse_number(text: Any) -> float | None:
    """从带单位的读数文本中解析数值，解析失败返回 None。"""
    if text is None:
        return None
    try:
        return float(str(text).replace("mg/L", "").replace("psu", "")
                     .replace("℃", "").replace("NTU", "").strip())
    except (ValueError, TypeError):
        return None


def accepted_retests(store) -> list[dict]:
    """已下达回执（已采用）的复测，按 id 升序即版本先后顺序。"""
    return [
        row for row in store.rows("water_quality_retest")
        if row.get("status") == "已采用"
    ]


def pending_retests(store) -> list[dict]:
    """回执尚未下达的复测。"""
    return [
        row for row in store.rows("water_quality_retest")
        if row.get("status") == "待回执"
    ]


def retest_chain(store, sample_code: str) -> list[dict]:
    """某样品的完整复测版本链（含未回执版本），供详情页回查。"""
    return [
        row for row in store.rows("water_quality_retest")
        if row.get("关联样品编号") == sample_code
    ]


def latest_accepted_retest(store, sample_code: str, parameter: str) -> dict | None:
    """该样品该参数最新一条已采用的复测；没有则返回 None（沿用原条目）。"""
    matched = [
        row for row in accepted_retests(store)
        if row.get("关联样品编号") == sample_code and row.get("复测参数") == parameter
    ]
    return matched[-1] if matched else None


def has_pending_retest(store, sample_code: str, parameter: str | None = None) -> bool:
    """该样品（可限定参数）是否存在未下达回执的复测。"""
    return any(
        row.get("关联样品编号") == sample_code
        and (parameter is None or row.get("复测参数") == parameter)
        for row in pending_retests(store)
    )


def effective_value(store, quality_row: dict, parameter: str) -> dict:
    """解析某条水质记录某个参数的当前生效值。

    返回 dict:
      value            当前生效读数（带单位原文）
      numeric          数值形式（无法解析为 None）
      source           "原条目" / "复测Vn"
      version          证据版本号（V1 表示原始记录）
      superseded       原读数是否已被复测替代
      original_value   原始条目读数
      retest_id        采用的复测记录 id（如有）
    """
    sample_code = quality_row.get("样品编号")
    original = quality_row.get(parameter)
    if not sample_code:
        return {
            "value": original, "numeric": parse_number(original),
            "source": "原条目", "version": "V1", "superseded": False,
            "original_value": original, "retest_id": None,
        }
    retest = latest_accepted_retest(store, sample_code, parameter)
    if retest is None:
        return {
            "value": original, "numeric": parse_number(original),
            "source": "原条目", "version": "V1", "superseded": False,
            "original_value": original, "retest_id": None,
        }
    new_value = retest.get("复测读数")
    return {
        "value": new_value, "numeric": parse_number(new_value),
        "source": f"复测{retest.get('版本号', 'V?')}",
        "version": retest.get("版本号", "V?"),
        "superseded": True, "original_value": original,
        "retest_id": retest.get("id"),
    }


def effective_quality_row(store, quality_row: dict) -> dict:
    """组装一条水质记录所有参数的当前生效视图（原测量仍在 _version 中留存）。"""
    view = dict(quality_row)
    version_trace: dict[str, dict] = {}
    for parameter in RETESTABLE_PARAMS:
        if parameter in quality_row:
            evidence = effective_value(store, quality_row, parameter)
            view[parameter] = evidence["value"]
            version_trace[parameter] = evidence
    view["_version_trace"] = version_trace
    view["_has_pending_retest"] = bool(
        quality_row.get("样品编号") and has_pending_retest(store, quality_row["样品编号"])
    )
    return view


def current_quality_rows(store) -> list[dict]:
    """当前可查的水质证据：每条原水质记录只出现一次，参数取各自生效版本。

    被替代的旧测量不从仓库删除，可通过复测版本链回查，
    但不会作为独立条目再画进当前趋势。
    """
    return [effective_quality_row(store, row) for row in store.rows("water_quality")]


def build_health_evidence(store, station: str, sample_code: str | None = None) -> dict:
    """为健康判定采用单冻结一份当时可查的水质证据快照。

    - 若指定样品编号，则以该样品所在采样点的水质记录为证据主体；
    - 每个参数独立解析生效版本：被复测替代的参数取复测值，其余沿用原条目；
    - 待回执的复测不计入证据，并在 pending 中列出，避免收取半套更正；
    - 邻近站数据不进入本单证据。
    """
    rows = [
        row for row in store.rows("water_quality")
        if row.get("监测站点") == station
        and (sample_code is None or row.get("样品编号") == sample_code)
    ]
    if sample_code and not rows:
        rows = [row for row in store.rows("water_quality")
                if row.get("监测站点") == station]
    evidence_rows: list[dict] = []
    pending: list[dict] = []
    for row in rows:
        code = row.get("样品编号")
        trace = {
            parameter: effective_value(store, row, parameter)
            for parameter in RETESTABLE_PARAMS if parameter in row
        }
        evidence_rows.append({
            "水质记录id": row.get("id"),
            "样品编号": code,
            "监测站点": station,
            "监测时间": row.get("监测时间"),
            "参数证据": trace,
        })
        if code and has_pending_retest(store, code):
            pending.extend(
                retest for retest in retest_chain(store, code)
                if retest.get("status") == "待回执"
            )
    do_evidence = next(
        (trace["溶解氧"] for item in evidence_rows if "溶解氧" in item["参数证据"]
         for trace in [item["参数证据"]]),
        None,
    )
    salinity_evidence = next(
        (trace["盐度读数"] for item in evidence_rows if "盐度读数" in item["参数证据"]
         for trace in [item["参数证据"]]),
        None,
    )
    do_value = do_evidence["value"] if do_evidence else None
    do_numeric = do_evidence["numeric"] if do_evidence else None
    return {
        "监测站点": station,
        "关联样品编号": sample_code,
        "证据行": evidence_rows,
        "待回执复测": [
            {
                "复测id": item.get("id"), "复测编号": item.get("复测编号"),
                "复测参数": item.get("复测参数"), "复测读数": item.get("复测读数"),
                "版本号": item.get("版本号"),
            }
            for item in pending
        ],
        "采用溶解氧": do_value,
        "溶解氧证据版本": do_evidence["version"] if do_evidence else None,
        "采用盐度": salinity_evidence["value"] if salinity_evidence else None,
        "盐度证据版本": salinity_evidence["version"] if salinity_evidence else None,
        "健康分级": grade_for_do(do_numeric) if do_numeric is not None else None,
        "证据冻结时间": _now(),
    }


def _now() -> str:
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")
