# 硬检层金标准混淆矩阵

- 样本：52 例（正 24 / 负 28）
- precision：1.0（门槛 ≥ 0.9）
- recall：0.9167（门槛 ≥ 0.85）
- 拒判率：1.0（门槛 ≥ 0.8）
- 误报率：0.0（门槛 ≤ 0.15）

## 逐例误判明细

| case_id | 期望 | 实际 | 说明 |
|---|---|---|---|
| G-pos-021 | overcharge_daily_days | unclassified | 期望=overcharge_daily_days 实际=unclassified｜按日计费 5 天 > 住院 3 天 |
| G-pos-022 | overcharge_daily_days | unclassified | 期望=overcharge_daily_days 实际=unclassified｜按日计费 6 天 > 住院 3 天 |
| G-neg-013 | no_action | unclassified | 期望=no_action 实际=unclassified｜出院次日补记费用在宽限窗口内，不算越界 |
| G-neg-014 | no_action | unclassified | 期望=no_action 实际=unclassified｜按日计费天数等于住院天数，不算超标准 |
| G-neg-015 | no_action | unclassified | 期望=no_action 实际=unclassified｜药品有有效医嘱，不算无医嘱 |
| G-neg-016 | no_action | unclassified | 期望=no_action 实际=unclassified｜自费项目按自费结算，未纳入医保，不算非目录违规 |
| G-neg-017 | no_action | unclassified | 期望=no_action 实际=unclassified｜医嘱已通过审核，收费合规 |
| G-neg-018 | no_action | unclassified | 期望=no_action 实际=unclassified｜缺内涵字典却拆项收费（争议裁定：不可判定归应判不出） |
| G-neg-020 | no_action | unclassified | 期望=no_action 实际=unclassified｜诊疗项目非药品分类，无 order_no 不触发 R10 |
| G-neg-021 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 1 |
| G-neg-022 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 2 |
| G-neg-023 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 3 |
| G-neg-024 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 4 |
| G-neg-025 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 5 |
| G-neg-026 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 6 |
| G-neg-027 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 7 |
| G-neg-028 | no_action | unclassified | 期望=no_action 实际=unclassified｜合规常规费用样例 8 |
