# design-system · 目录说明

| 文件 | 角色 | 谁改 |
|------|------|------|
| `tokens.json` | **令牌唯一真源**（颜色 / 字体 / 字号 / 间距 / 圆角 / 动效 / 层级 / 表格规格） | 人工改 |
| `tokens.css` | 同源 CSS 视图（`--color-primary` 形式），供文档与 Web 复用 | `python3 -m icc.ui.theme --write` 生成，勿手改 |
| `default/MASTER.md` | `cf_ui_ref.py --design-system` 生成的通用建议稿（风格取向、组件写法、禁项清单） | 生成物；与实装冲突时以 `tokens.json` 与 `docs/DESIGN.md` 为准 |

## 改令牌的完整动作

```bash
# 1. 改 design-system/tokens.json（只改这一处）
# 2. 重新生成 theme.qss 与 design-system/tokens.css
python3 -m icc.ui.theme --write
# 3. 复核：令牌与 QSS 逐字一致、无游离色值、控件覆盖、七态、图标、无裸色值/emoji
python3 -m pytest tests/test_theme.py -q
# 4. 界面体检（error 必须为 0）
python3 cf_ui_ref.py --audit .
```

`theme.qss` 与 `tokens.css` 都是**生成物**，直接改会被下一次 `--write` 覆盖；
界面代码里也不许写裸色值与裸字号，一律引用令牌。

施工说明（控件映射、七态落点、焦点态、动效三处、降级方式）见 `docs/DESIGN.md`。
