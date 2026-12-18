"""规则表资产（R1–R11）：逐条登记依据、判定算子、可判定性与严重度。

规则先落成资产再落成执行器：每条规则必须带「依据（文件 + 文号 + 条款）+
判定算子 + 可判定性」。无官方口径的输入标「经验推断」并进待确认清单，
不得混进硬规则。依据原文一律来自 ``domain/``，不凭印象写条款。

可从项目子目录定位到 round 根的 ``domain/``（两者是兄弟目录）：
    <round>/domain/...        语料真源
    <round>/<project>/src/icc/rules/registry.py   本文件
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .basis import R5_BASIS, RuleBasis

#: 从本文件回溯到 round 根目录（domain/ 的父目录）。
_THIS = Path(__file__).resolve()
ROUND_ROOT = _THIS.parents[4]  # src/icc/rules -> project -> round


def domain_path(relative: str) -> Path:
    """把 ``domain/xxx`` 相对路径解析成磁盘绝对路径（供自检文件真实存在）。"""
    return ROUND_ROOT / relative


@dataclass(frozen=True)
class RuleSpec:
    """一条规则的完整资产定义（规则 DSL 的 RuleSpec）。"""

    id: str
    name: str
    basis: RuleBasis
    operator: str
    decidability: str
    severity: str
    exempted_codes: tuple[str, ...] = field(default_factory=tuple)
    needs_input: tuple[str, ...] = field(default_factory=tuple)
    case_refs: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_decidable(self) -> bool:
        return self.decidability == "可判定"


def _basis(
    rule_id: str,
    name: str,
    source_file: str,
    doc_no: str,
    clause: str,
    quote: str,
    operator: str,
    decidability: str,
    severity: str,
    case_refs: tuple[str, ...] = (),
) -> RuleBasis:
    return RuleBasis(
        rule_id=rule_id,
        name=name,
        source_file=source_file,
        doc_no=doc_no,
        clause=clause,
        quote=quote,
        operator=operator,
        decidability=decidability,
        severity=severity,
        case_refs=case_refs,
    )


NEG_LIST = "domain/rules/医保违规负面清单.md"
REG735 = "domain/corpus/regulation/regulation_735_医疗保障基金使用监督管理条例.html"
RX_REVIEW = "domain/corpus/prescribing/rx_review_interpretation_处方审核规范解读审方规则来源要求.html"
DRUG_NO1 = "domain/corpus/regulation/drug_usage_mgmt_no1_基本医疗保险用药管理暂行办法医保局1号令.html"
FIXED_NO2 = "domain/corpus/regulation/hosp_fixed_mgmt_no2_医疗机构医疗保障定点管理暂行办法医保局2号令.html"
SETTLEMENT_SPEC = "domain/dictionaries/医保结算清单字段规范.md"

#: 11 条规则逐条登记（registry 是唯一真源）。
RULES: tuple[RuleSpec, ...] = (
    RuleSpec(
        id="R1",
        name="按日计费天数超过实际住院天数（超标准收费）",
        basis=_basis(
            "R1", "按日计费天数超过实际住院天数", NEG_LIST,
            "国务院令第735号", "§3.3 超标准收费",
            "超标准收费：……按日计费项目收费数量大于实际住院天数；改变计价单位多收费。",
            "count(daily_item_charge_days) > (dischtime - admittime).days", "可判定", "error",
            ("domain/cases/fraud_review_cases.json#fraud-004",),
        ),
        operator="按日计费天数 > 住院天数（向上取整到日）",
        decidability="可判定",
        severity="error",
        exempted_codes=("E_DAILY_DAYS_LEGAL",),
    ),
    RuleSpec(
        id="R2",
        name="已收项目又单独收其内涵已含项目（重复收费）",
        basis=_basis(
            "R2", "重复收费", NEG_LIST,
            "国务院令第735号", "§3.3 重复收费",
            "重复收费：已收取某诊疗项目费用，再单独收取该项目内涵或步骤已包含的相关项目费用。",
            "item_code(A) ∈ 内含项目集(B)", "不可判定", "error",
        ),
        operator="item_code(A) 属于项目 B 的内含项目集",
        decidability="不可判定",
        severity="error",
        needs_input=("院内价格项目内涵表",),
    ),
    RuleSpec(
        id="R3",
        name="一个项目内涵被拆成若干项目分别收费（分解项目收费）",
        basis=_basis(
            "R3", "分解项目收费", NEG_LIST,
            "国务院令第735号", "§3.3 分解项目收费",
            "分解项目收费：将一个项目内涵、步骤分解为若干项目分别收费。",
            "R2 包含判定 + 金额合计比较", "不可判定",
            "error",
        ),
        decidability="不可判定",
        operator="R2 包含判定 + 分项金额合计 > 母项价格",
        severity="error",
        needs_input=("院内价格项目内涵表",),
    ),
    RuleSpec(
        id="R4",
        name="虚构医药服务项目",
        basis=_basis(
            "R4", "虚构医药服务项目", NEG_LIST,
            "国务院令第735号", "§3.6 / 第40条第3项",
            "虚构医药服务项目；费用清单记录与医嘱或实际使用不符。",
            "charge ∧ 无匹配医嘱 ∧ 无匹配执行记录 → 强阳性；仅无医嘱而执行有 → 弱阳性交模型",
            "可判定",
            "error",
            case_refs=("domain/cases/fraud_review_cases.json#fraud-006",),
        ),
        decidability="可判定",
        severity="error",
        operator="charge ∧ ¬order ∧ ¬execution → 强阳性；charge ∧ ¬order ∧ execution → 弱阳性",
    ),
    RuleSpec(
        id="R5",
        name="费用发生日期超出住院日期范围",
        basis=R5_BASIS,
        operator="admittime <= charge_time <= dischtime + 出账宽限窗口",
        decidability="可判定",
        severity="error",
        case_refs=("domain/cases/settlement_qc_cases.json#qc-004",),
    ),
    RuleSpec(
        id="R6",
        name="非目录或超目录限定支付范围",
        basis=_basis(
            "R6", "非目录 / 超目录限定支付范围", NEG_LIST,
            "国家医保局令第1号 / 第735号", "§4 智能审核规则第 1 条",
            "非目录审核：自费或限工伤/限生育的药品与项目纳入基本医保报销。",
            "is_in_catalog == False → 命中；或目录限定支付范围与付款方式冲突",
            "可判定", "error",
        ),
        operator="not is_in_catalog OR 超出目录限定支付范围",
        decidability="可判定",
        severity="error",
    ),
    RuleSpec(
        id="R7",
        name="限定频次超规",
        basis=_basis(
            "R7", "超限定频次", NEG_LIST,
            "国务院令第735号", "§4 智能审核规则第 7 条",
            "超限定频次：诊疗项目在时间区间内使用频次超规。",
            "count(item within window) > freq_limit(item)",
            "需模型辅助",
            "warning",
        ),
        operator="count(item in window) > 频次上限字典[item_code]",
        decidability="不可判定",
        severity="warning",
        needs_input=("频次上限字典",),
    ),
    RuleSpec(
        id="R8",
        name="收费金额超过政府最高指导价",
        basis=_basis(
            "R1", "超标准收费（超过政府最高指导价）", NEG_LIST,
            "国务院令第735号", "§3.3 超标准收费 / 定点管理暂行办法第十八条",
            "超标准收费：超过政府最高指导价。定点医疗机构应当严格执行医疗保障行政部门制定的医药价格政策。",
            "amount > guide_price",
            "可判定",
            "error",
        ),
        operator="amount > guide_price（Decimal 比较，不做 float 转换）",
        decidability="可判定",
        severity="error",
        needs_input=("政府指导价字典",),
    ),
    RuleSpec(
        id="R9",
        name="未经审核通过的医嘱已产生费用",
        basis=_basis(
            "R9", "未审医嘱收费", RX_REVIEW,
            "国卫办医发〔2018〕14号", "第四条（处方审核管理要求）",
            "医疗机构应当建立处方审核制度，未经审核通过的处方不得收费、调配。",
            "charge ∧ order_status != 已通过",
            "可判定",
            "error",
        ),
        operator="order_no 存在 ∧ order_status 不在 {已通过} → 命中",
        decidability="可判定",
        severity="error",
    ),
    RuleSpec(
        id="R10",
        name="药品费用无医嘱（基金支付药品须凭处方或住院医嘱）",
        basis=_basis(
            "R10", "药品无医嘱收费", DRUG_NO1,
            "国家医保局令第1号", "第十八条（用药管理）",
            "原则上谈判药品协议有效期为两年；医保用药应凭处方或医嘱使用。",
            "class_code ∈ 药品分类 ∧ order_no 缺失 → 强阳性",
            "可判定",
            "error",
        ),
        operator="is_drug(class_code) ∧ order_no is None → 命中",
        decidability="可判定",
        severity="error",
    ),
    RuleSpec(
        id="R11",
        name="收费明细与医嘱、执行记录存在性一致",
        basis=_basis(
            "R11", "费用如实出具、存在性一致", REG735,
            "国务院令第735号", "第十五条",
            "向参保人员如实出具费用单据和相关资料，……不得虚构医药服务项目。",
            "存在性(charge ↔ order ↔ execution) 一致检查",
            "可判定",
            "error",
            ("domain/cases/settlement_qc_cases.json#qc-004",),
        ),
        operator="缺执行记录只出 WARNING 不定性；无医嘱无执行强阳性",
        decidability="可判定",
        severity="error",
    ),
)

RULES_BY_ID: dict[str, RuleSpec] = {rule.id: rule for rule in RULES}


def list_by_severity(severity: str) -> tuple[RuleSpec, ...]:
    """按严重度分级列出规则（ERROR / WARNING）。"""
    return tuple(rule for rule in RULES if rule.severity == severity)


def exempted_codes() -> tuple[str, ...]:
    """可枚举的全部显式豁免错误码。"""
    codes: list[str] = []
    for rule in RULES:
        codes.extend(rule.exempted_codes)
    codes.extend(("E_DUPLICATE", "E_INVALID_STATE", "E_AMOUNT_MISMATCH"))
    return tuple(dict.fromkeys(codes))


def missing_basis_files() -> tuple[str, ...]:
    """返回依据指向的、磁盘上实际不存在的 domain 文件（自检用）。"""
    missing: list[str] = []
    for rule in RULES:
        relative = rule.basis.source_file
        if domain_path(relative).exists():
            continue
        # 案例类锚点用 # 分割，文件部分同样校验
        file_part = relative.split("#")[0]
        if not domain_path(file_part).exists():
            missing.append(f"{rule.id}:{file_part}")
    return tuple(missing)
