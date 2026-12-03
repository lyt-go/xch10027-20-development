"""水质复测版本领域服务。

复测只替代指定采样点和指定参数：
- 登记复测时校验原水质记录、复测参数合法，并按既有版本链自动递增版本号；
- 「确认回执」后复测转为已采用，对应参数的当前生效值切换到复测读数；
- 同一水样的其它参数与邻近站记录不动；
- 原测量保留在水质记录与版本链中可回查，但不再进入当前趋势。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.water_evidence import (
    RETESTABLE_PARAMS,
    effective_value,
    retest_chain,
)
from app.store import store


class WaterQualityRetestService(BaseModuleService):
    MODULE = "water_quality_retest"
    ENTITY = "水质复测版本"
    OPERATION_TERM = "登记复测"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "关联样品编号", "监测站点", "复测参数", "复测读数", "复测人", "复测日期",
        "复测编号", "原水质记录id", "原读数", "版本号", "替代版本号", "备注说明",
    ]
    REQUIRED_FIELDS = ["关联样品编号", "监测站点", "复测参数", "复测读数", "复测人", "复测日期"]
    STATUS_ORDER = ["待回执", "已采用", "已驳回"]
    ACTION_RULES = {"确认回执": "已采用", "驳回复测": "已驳回"}
    NEGATIVE_ACTIONS = ["驳回复测"]

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            sample = item.get("关联样品编号")
            parameter = item.get("复测参数")
            original = store.find("water_quality", int(item.get("原水质记录id") or 0))
            item["_link_sample"] = sample or "未关联"
            item["_link_station"] = item.get("监测站点", "未知")
            if original is not None:
                evidence = effective_value(store, original, parameter)
                item["_当前生效读数"] = evidence["value"]
                item["_当前生效版本"] = evidence["version"]
                item["_原读数留存"] = evidence["original_value"]
            item["_版本链"] = " → ".join(
                f"{r.get('版本号')}:{r.get('复测读数')}({r.get('status')})"
                for r in retest_chain(store, sample)
            ) if sample else "—"
        return items, total

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        sample_code = str(values.get("关联样品编号") or "").strip()
        parameter = str(values.get("复测参数") or "").strip()
        if parameter not in RETESTABLE_PARAMS:
            return None, [f"复测参数「{parameter}」不支持，可选：{'、'.join(RETESTABLE_PARAMS)}"]
        original = next(
            (row for row in store.rows("water_quality")
             if row.get("样品编号") == sample_code),
            None,
        )
        if original is None:
            return None, [f"样品编号「{sample_code}」找不到原水质采样记录"]
        station = str(values.get("监测站点") or "").strip()
        if station and station != original.get("监测站点"):
            return None, [
                f"复测采样点「{station}」与原记录「{original.get('监测站点')}」不一致，"
                "复测只允许替代原采样点"
            ]
        rows = store.rows(self.MODULE)
        chain = retest_chain(store, sample_code)
        next_version = f"V{len(chain) + 2}"  # 原始记录占 V1
        previous_version = chain[-1].get("版本号") if chain else "V1"
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        payload = {field: values.get(field) for field in self.LIST_FIELDS}
        if not str(payload.get("复测编号") or "").strip():
            payload["复测编号"] = f"wqr_{entry['id']:04d}"
        payload["监测站点"] = original.get("监测站点")
        payload["原水质记录id"] = original.get("id")
        payload["原读数"] = effective_value(store, original, parameter)["value"]
        payload["版本号"] = next_version
        payload["替代版本号"] = previous_version
        entry.update(payload)
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target != "已采用":
            return
        retest = store.find(self.MODULE, entry_id)
        if retest is None:
            return
        # 回执下达后仅切换该采样点该参数的生效版本；原测量保留，其它参数与邻近站不动。
        original = store.find("water_quality", int(retest.get("原水质记录id") or 0))
        if original is not None:
            original.setdefault("_superseded_versions", []).append({
                "参数": retest.get("复测参数"),
                "原读数": retest.get("原读数"),
                "复测读数": retest.get("复测读数"),
                "版本号": retest.get("版本号"),
                "复测编号": retest.get("复测编号"),
                "复测日期": retest.get("复测日期"),
            })
