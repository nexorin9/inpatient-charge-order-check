# 实测截图清单

触发命令：`QT_QPA_PLATFORM=offscreen python3 scripts/capture_screenshots.py`（Qt 离屏真实渲染，非设计稿）

| 截图 | 场景 | 数据来源 |
|------|------|----------|
| 01-main-filled.png | 主屏满数据 | tests/samples/charge_detail_20261126.csv 形态的 3 条差异 |
| 02-empty.png | 空态 | 无差异行 |
| 03-error.png | 错态 | 取数失败文案 |
| 04-loading.png | 加载态 | 取数与判定中 |
| 05-evidence-drawer.png | 证据抽屉展开 | ZD2026110003 三段证据 + 时间倒挂标色 |
| 06-confirm-in-progress.png | 逐条确认进行中 | 2 条 ERROR + 1 条 WARNING，提交闸门禁用 |