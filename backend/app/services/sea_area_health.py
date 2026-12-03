"""海域健康判定领域服务（健康判定采用单）。

分析员在评级接口提交一轮判定（如 H31）时，服务冻结一份当时可查的水质证据快照：
- 一轮判定中的健康分级和具体数字来自同一份证据，逐参数记录证据版本与来源；
- 待回执的复测不进入证据，待确认期间不收取半套更正；
- 「确认结果」只有在证据链无待回执复测时才下达回执；
- 已定稿的旧判定永久留存，可在详情页回查其采用单与复测来源。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.water_evidence import (
    build_health_evidence,
    grade_for_do,
    parse_number,
    retest_chain,
)
from app.store import store


class SeaAreaHealthService(BaseModuleService):
    MODULE = "sea_area_health"
    ENTITY = "海域健康判定"
    OPERATION_TERM = "提交评级"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "判定单号", "判定海域", "监测站点", "健康分级", "判定人", "判定日期",
        "关联样品编号", "采用溶解氧", "采用盐度", "证据版本", "待办说明", "备注说明",
    ]
    REQUIRED_FIELDS = ["判定单号", "判定海域", "监测站点", "判定人", "判定日期"]
    STATUS_ORDER = ["待确认", "已确认", "已退回"]
    ACTION_RULES = {"确认结果": "已确认", "退回判定": "已退回"}
    NEGATIVE_ACTIONS = ["退回判定"]

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            sample = item.get("关联样品编号")
            chain = retest_chain(store, sample) if sample else []
            item["_link_evidence"] = f"证据{len(item.get('证据快照', {}).get('证据行', []))}行"
            item["_link_retest"] = len(chain)
            item["_待回执数"] = len(item.get("证据快照", {}).get("待回执复测", []))
        return items, total

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        ticket = str(values.get("判定单号") or "").strip()
        if any(row.get("判定单号") == ticket for row in store.rows(self.MODULE)):
            return None, [f"判定单号「{ticket}」已存在，续办请在原判定单上执行动作"]
        station = str(values.get("监测站点") or "").strip()
        sample = str(values.get("关联样品编号") or "").strip() or None
        evidence = build_health_evidence(store, station, sample)
        if not evidence["证据行"]:
            return None, [f"监测站点「{station}」没有可查的水质采样记录，无法形成采用单"]
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        # 分级与数字一律以冻结证据为准，忽略请求里夹带的手工值，杜绝半套更正。
        entry["关联样品编号"] = evidence["关联样品编号"] or sample
        entry["采用溶解氧"] = evidence["采用溶解氧"]
        entry["采用盐度"] = evidence["采用盐度"]
        entry["证据版本"] = evidence["溶解氧证据版本"]
        entry["健康分级"] = evidence["健康分级"]
        entry["证据快照"] = evidence
        if evidence["待回执复测"]:
            pending_desc = "、".join(
                f"{item['复测编号']}（{item['复测参数']} {item['复测读数']} {item['版本号']}）"
                for item in evidence["待回执复测"]
            )
            entry["待办说明"] = f"等待复测回执：{pending_desc}；确认前不收取半套更正"
        else:
            entry["待办说明"] = "证据链齐备，可执行确认结果"
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if action == "确认结果":
            # 续办时重新核对当前证据：仍有待回执复测则拒绝确认，避免半套更正进入定稿。
            station = entry.get("监测站点", "")
            sample = entry.get("关联样品编号")
            latest = build_health_evidence(store, station, sample)
            if latest["待回执复测"]:
                pending_desc = "、".join(
                    f"{item['复测编号']}（{item['复测参数']} {item['复测读数']}）"
                    for item in latest["待回执复测"]
                )
                return None, (
                    f"判定单{entry.get('判定单号')}尚有复测回执未下达：{pending_desc}；"
                    "请先在水质复测版本办理确认回执，本单不收取半套更正"
                )
            # 回执齐全后刷新采用单：分级与数字随已采用复测更新，并重新冻结快照。
            entry["证据快照"] = latest
            entry["采用溶解氧"] = latest["采用溶解氧"]
            entry["采用盐度"] = latest["采用盐度"]
            entry["证据版本"] = latest["溶解氧证据版本"]
            entry["健康分级"] = latest["健康分级"]
            entry["待办说明"] = "回执齐备，确认定稿"
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        self._on_status_change(entry_id, action, target)
        return entry, f"{self.ENTITY}已{action}"

    def health_grade_preview(self, station: str, sample: str | None = None) -> dict:
        """评级接口预览：返回当前可查证据将产生的分级与卡点，不写入判定单。"""
        evidence = build_health_evidence(store, station, sample)
        do_numeric = parse_number(evidence["采用溶解氧"])
        return {
            "station": station,
            "sample": sample,
            "dissolved_oxygen": evidence["采用溶解氧"],
            "do_version": evidence["溶解氧证据版本"],
            "salinity": evidence["采用盐度"],
            "salinity_version": evidence["盐度证据版本"],
            "grade": grade_for_do(do_numeric) if do_numeric is not None else None,
            "pending_retests": evidence["待回执复测"],
            "confirmable": not evidence["待回执复测"],
            "evidence": evidence,
        }

    def domain_snapshot(self) -> dict:
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": "健康判定采用单",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
            "awaiting_retest_receipt": sum(
                1 for row in rows if row.get("证据快照", {}).get("待回执复测")
            ),
        }
