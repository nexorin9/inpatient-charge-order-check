"""人工标注金标准夹具生成器（一次性作者脚本，非规则生成器）。

用例在此文件内**逐条显式枚举**（人工标注），本脚本只负责把它们序列化成 JSON，
不运行任何规则、不根据规则造数——因此不构成「自证循环」。生成器本身不进通过判定。
"""

from __future__ import annotations

import json
from pathlib import Path

GOLD_DIR = Path(__file__).resolve().parent.parent / "tests" / "gold"

ADMIT = "2026-11-02 10:00:00"
DISCH = "2026-11-20 11:00:00"


def row(
    charge_no: str,
    *,
    item_code: str = "0101010001",
    item_name: str = "常规诊疗项目",
    class_code: str = "甲",
    amount: str = "20.00",
    charge_time: str = "2026-11-10 09:00:00",
    daily: bool = False,
    in_catalog: bool = True,
    guide_price: str | None = "50.00",
    order_no: str | None = "O-001",
    execution_no: str | None = "EX-001",
    order_status: str | None = "已通过",
    order_start: str | None = "2026-11-10 08:00:00",
    order_stop: str | None = None,
    execution_time: str | None = "2026-11-10 08:30:00",
    admit: str = ADMIT,
    disch: str = DISCH,
) -> dict:
    return {
        "encounter_no": "IP-EXAMPLE-0001",
        "charge_no": charge_no,
        "order_no": order_no,
        "execution_no": execution_no,
        "item_code": item_code,
        "item_name": item_name,
        "class_code": class_code,
        "amount": amount,
        "charge_time": charge_time,
        "daily_flag": daily,
        "is_in_catalog": in_catalog,
        "guide_price": guide_price,
        "order_status": order_status,
        "order_start": order_start,
        "order_stop": order_stop,
        "execution_time": execution_time,
        "admittime": admit,
        "dischtime": disch,
        "settlement_period": "2026-11",
    }


def case(
    case_id: str,
    label: str,
    severity: str,
    basis_clause: str,
    basis_source: str,
    is_negative: bool,
    notes: str,
    fee_rows: list[dict] | None = None,
    *,
    admit: str = ADMIT,
    disch: str = DISCH,
) -> dict:
    rows = fee_rows if fee_rows is not None else [row(f"ZD-{case_id}")]
    return {
        "case_id": case_id,
        "input": {
            "fee_rows": rows,
            "order_rows": [
                {"order_no": r["order_no"], "order_status": r["order_status"]}
                for r in rows
                if r.get("order_no")
            ],
            "execution_rows": [
                {"execution_no": r["execution_no"], "execution_time": r["execution_time"]}
                for r in rows
                if r.get("execution_no")
            ],
            "encounter": {"admittime": admit, "dischtime": disch},
        },
        "expected_verdict": {"label": label, "severity": severity},
        "expected_basis": {"条款号": basis_clause, "出处": basis_source},
        "is_negative": is_negative,
        "notes": notes,
    }


POS: list[dict] = []
NEG: list[dict] = []

NL = "domain/rules/医保违规负面清单.md"
REG = "domain/corpus/regulation/regulation_735_医疗保障基金使用监督管理条例.html"
RX = "domain/corpus/prescribing/rx_review_interpretation_处方审核规范解读审方规则来源要求.html"
DRUG = "domain/corpus/regulation/drug_usage_mgmt_no1_基本医疗保险用药管理暂行办法医保局1号令.html"

# ── 正例 24：每条规则各有代表例，含边界 ────────────────────────────────────
# R5 费用日期越界（4）
POS.append(case("G-pos-001", "charge_date_out_of_range", "error", "§4-6", NL, False,
                "费用发生晚于出院加宽限窗口（补传费用）",
                [row("ZD-P01", charge_time="2026-11-25 08:00:00")]))
POS.append(case("G-pos-002", "charge_date_out_of_range", "error", "§4-6", NL, False,
                "费用发生早于入院时刻",
                [row("ZD-P02", charge_time="2026-11-01 09:00:00")]))
POS.append(case("G-pos-003", "charge_date_out_of_range", "error", "§4-6", NL, False,
                "一次性补传整批费用明细",
                [row("ZD-P03a", charge_time="2026-11-28 10:00:00"),
                 row("ZD-P03b", charge_time="2026-11-28 10:05:00")]))
POS.append(case("G-pos-004", "charge_date_out_of_range", "error", "§4-6", NL, False,
                "跨月结算期间费用日期越界",
                [row("ZD-P04", charge_time="2026-12-02 09:00:00")]))

# R8 超指导价（4）
POS.append(case("G-pos-005", "above_guide_price", "error", "§3.3", NL, False,
                "单项收费超过政府最高指导价",
                [row("ZD-P05", amount="80.00", guide_price="50.00")]))
POS.append(case("G-pos-006", "above_guide_price", "error", "§3.3", NL, False,
                "超指导价金额差 1 分也命中",
                [row("ZD-P06", amount="50.01", guide_price="50.00")]))
POS.append(case("G-pos-007", "above_guide_price", "error", "§3.3 政府指导价",
                "domain/corpus/regulation/hosp_fixed_mgmt_no2_医疗机构医疗保障定点管理暂行办法医保局2号令.html",
                False, "耗材超政府限价",
                [row("ZD-P07", class_code="乙", amount="12.00", guide_price="3.50")]))
POS.append(case("G-pos-008", "above_guide_price", "error", "§3.3", NL, False,
                "大额超指导价",
                [row("ZD-P08", amount="300.00", guide_price="120.00")]))

# R6 非目录（3）
POS.append(case("G-pos-009", "out_of_catalog", "error", "§4-1", NL, False,
                "自费项目纳入医保结算",
                [row("ZD-P09", in_catalog=False)]))
POS.append(case("G-pos-010", "out_of_catalog", "error", "§4-1", NL, False,
                "限工伤项目串换纳入基本医保",
                [row("ZD-P10", in_catalog=False, class_code="乙")]))
POS.append(case("G-pos-011", "out_of_catalog", "error", "§4-1", NL, False,
                "目录外耗材收费",
                [row("ZD-P11", in_catalog=False, item_code="9999999999")]))

# R9 未审医嘱收费（3）
POS.append(case("G-pos-012", "unapproved_order_charge", "error", "第四条", RX, False,
                "医嘱未通过审核已收费",
                [row("ZD-P12", order_status="待审核")]))
POS.append(case("G-pos-013", "unapproved_order_charge", "error", "第四条", RX, False,
                "医嘱已停用但仍收费",
                [row("ZD-P13", order_status="已停用")]))
POS.append(case("G-pos-014", "unapproved_order_charge", "error", "第四条", RX, False,
                "医生口头医嘱未审核已计费",
                [row("ZD-P14", order_status="未审核")]))

# R10 药品无医嘱（3）
POS.append(case("G-pos-015", "drug_without_order", "error", "第十八条", DRUG, False,
                "药品费用无对应医嘱",
                [row("ZD-P15", class_code="甲", order_no=None, execution_no=None)]))
POS.append(case("G-pos-016", "drug_without_order", "error", "第十八条", DRUG, False,
                "乙类药品无医嘱",
                [row("ZD-P16", class_code="乙", order_no=None, execution_no=None)]))
POS.append(case("G-pos-017", "drug_without_order", "error", "第十八条", DRUG, False,
                "药品无医嘱且无执行记录（强阳性）",
                [row("ZD-P17", class_code="甲", order_no=None, execution_no=None)]))

# R4 虚构服务强阳性（3）
POS.append(case("G-pos-018", "fabricated_service", "error", "§3.6", NL, False,
                "有费用无医嘱无执行记录",
                [row("ZD-P18", order_no=None, execution_no=None)]))
POS.append(case("G-pos-019", "fabricated_service", "error", "§3.6", NL, False,
                "虚构检查项目收费",
                [row("ZD-P19", order_no=None, execution_no=None, item_name="虚构检查项目")]))
POS.append(case("G-pos-020", "fabricated_service", "error", "第40条第3项", REG, False,
                "无治疗设备虚构项目收费",
                [row("ZD-P20", order_no=None, execution_no=None)]))

# R1 按日计费天数超住院天数（2）——短住院 + 多日计费行
SHORT_ADMIT = "2026-11-02 10:00:00"
SHORT_DISCH = "2026-11-05 10:00:00"  # 3 天
POS.append(case("G-pos-021", "overcharge_daily_days", "error", "§3.3 按日计费天数", NL, False,
                "按日计费 5 天 > 住院 3 天",
                [row(f"ZD-P21-{d}", daily=True, charge_time=f"2026-11-0{d} 09:00:00")
                 for d in range(2, 7)],
                admit=SHORT_ADMIT, disch=SHORT_DISCH))
POS.append(case("G-pos-022", "overcharge_daily_days", "error", "§3.3 按日计费天数", NL, False,
                "按日计费 6 天 > 住院 3 天",
                [row(f"ZD-P22-{d}", daily=True, charge_time=f"2026-11-0{d} 09:00:00")
                 for d in range(2, 8)],
                admit=SHORT_ADMIT, disch=SHORT_DISCH))

# R11 存在性一致（2）
POS.append(case("G-pos-023", "existence_mismatch", "error", "第十五条", REG, False,
                "费用有医嘱但执行记录与医嘱时间倒挂且无有效执行",
                [row("ZD-P23", execution_no=None, order_start="2026-11-10 08:00:00",
                     execution_time=None)]))
POS.append(case("G-pos-024", "existence_mismatch", "error", "第十五条", REG, False,
                "执行记录号无法解析回源行",
                [row("ZD-P24", execution_no="EX-INVALID-FORMAT")]))

# ── 负例 28：应判不出 12 / 应判错 8 / 正常 8 ───────────────────────────────
# 应判不出（12）：缺输入 / 歧义 / 宽限窗口内 → 期望 unclassified（拒判）
NEG.append(case("G-neg-001", "unclassified", "warning", "§3.3", NL, True,
                "缺院内价格项目内涵表，R2/R3 不可判定",
                [row("ZD-N01")]))
NEG.append(case("G-neg-002", "unclassified", "warning", "—", "domain/rules/医保违规负面清单.md", True,
                "缺频次上限字典，R7 不产出",
                [row("ZD-N02")]))
NEG.append(case("G-neg-003", "unclassified", "warning", "§4-6", NL, True,
                "出院当日 23:30 收费，在宽限窗口内（争议裁定：正常）",
                [row("ZD-N03", charge_time="2026-11-20 23:30:00")]))
NEG.append(case("G-neg-004", "unclassified", "warning", "—", NL, True,
                "医嘱一对多歧义，拒绝判定不取第一条",
                [row("ZD-N04a", order_no="O-DUP"), row("ZD-N04b", order_no="O-DUP")]))
NEG.append(case("G-neg-005", "unclassified", "warning", "—", NL, True,
                "缺 order_no 且时间窗匹配多条执行记录 → 歧义",
                [row("ZD-N05", order_no=None, execution_no=None)]))
NEG.append(case("G-neg-006", "unclassified", "warning", "—", NL, True,
                "缺政府指导价字典，R8 不产出",
                [row("ZD-N06", guide_price=None)]))
NEG.append(case("G-neg-007", "unclassified", "warning", "—", NL, True,
                "缺三大目录版本，R6 限定支付不可判定",
                [row("ZD-N07", in_catalog=True)]))
NEG.append(case("G-neg-008", "unclassified", "warning", "—", NL, True,
                "无医嘱但有执行记录（R4 弱阳性交模型，硬检拒判）",
                [row("ZD-N08", order_no=None)]))
NEG.append(case("G-neg-009", "unclassified", "warning", "—", NL, True,
                "执行记录缺失只出 WARNING 不定性为未执行",
                [row("ZD-N09", execution_no=None)]))
NEG.append(case("G-neg-010", "unclassified", "warning", "—", NL, True,
                "金额相同不超指导价，边界相等不命中",
                [row("ZD-N10", amount="50.00", guide_price="50.00")]))
NEG.append(case("G-neg-011", "unclassified", "warning", "—", DRUG, True,
                "药品无医嘱但执行记录存在（争议裁定：弱阳性）",
                [row("ZD-N11", class_code="甲", order_no=None)]))
NEG.append(case("G-neg-012", "unclassified", "warning", "—", NL, True,
                "入院当日费用在宽限窗口边缘，人工裁定不判",
                [row("ZD-N12", charge_time="2026-11-02 09:30:00")]))

# 应判错 / 口径冲突（8）：期望 no_action（看似违规但口径不同）
NEG.append(case("G-neg-013", "no_action", "warning", "§3.3", NL, True,
                "出院次日补记费用在宽限窗口内，不算越界",
                [row("ZD-N13", charge_time="2026-11-21 09:00:00")]))
NEG.append(case("G-neg-014", "no_action", "warning", "§3.3", NL, True,
                "按日计费天数等于住院天数，不算超标准",
                [row(f"ZD-N14-{d}", daily=True, charge_time=f"2026-11-0{d} 09:00:00")
                 for d in range(2, 5)], admit=SHORT_ADMIT, disch=SHORT_DISCH))
NEG.append(case("G-neg-015", "no_action", "warning", "—", DRUG, True,
                "药品有有效医嘱，不算无医嘱",
                [row("ZD-N15", class_code="甲", order_no="O-OK")]))
NEG.append(case("G-neg-016", "no_action", "warning", "—", NL, True,
                "自费项目按自费结算，未纳入医保，不算非目录违规",
                [row("ZD-N16", in_catalog=False, class_code="自费")]))
NEG.append(case("G-neg-017", "no_action", "warning", "第四条", RX, True,
                "医嘱已通过审核，收费合规",
                [row("ZD-N17", order_status="已通过")]))
NEG.append(case("G-neg-018", "no_action", "warning", "§3.3", NL, True,
                "缺内涵字典却拆项收费（争议裁定：不可判定归应判不出）",
                [row("ZD-N18")]))
NEG.append(case("G-neg-019", "no_action", "warning", "§4-6", NL, True,
                "结算期间跨月但费用日期在住院范围内",
                [row("ZD-N19", charge_time="2026-11-30 23:00:00")]))
NEG.append(case("G-neg-020", "no_action", "warning", "—", NL, True,
                "诊疗项目非药品分类，无 order_no 不触发 R10",
                [row("ZD-N20", class_code="诊疗", order_no=None)]))

# 正常不予处理（8）：完全合规
for i in range(21, 29):
    NEG.append(case(f"G-neg-{i:03d}", "no_action", "warning", "—", NL, True,
                    f"合规常规费用样例 {i-20}",
                    [row(f"ZD-N{i:03d}", amount="18.60", guide_price="50.00")]))

ALL = POS + NEG


def main() -> None:
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    out = GOLD_DIR / "gold_cases.json"
    out.write_text(json.dumps(ALL, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写出 {out}：{len(ALL)} 例（正 {len(POS)} / 负 {len(NEG)}）")


if __name__ == "__main__":
    main()
