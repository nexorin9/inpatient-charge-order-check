# 设计系统 · 住院费用医嘱核查系统

> 令牌唯一真源：`design-system/tokens.json`；生成物：`theme.qss`、`design-system/tokens.css`。
> 改令牌的顺序永远是：改 `tokens.json` → `python3 -m icc.ui.theme --write` → `pytest tests/test_theme.py`。
> 硬约束：`uis/UI_BASELINE.md`（令牌先行 / 一屏一个主角 / 七态齐备）。

本文件是**给做界面的人看的施工说明**：每个控件用哪些令牌、动效只允许出现在哪三处、
焦点态怎么写、关掉动画怎么降级。不重复令牌表本身（表在 `tokens.json`）。

---

## 一、令牌层

| 组 | 令牌 | 取值 | 说明 |
|----|------|------|------|
| 主色 | `color.primary` | `#0B5A6E` | 机构识别色（深青）。只用于主按钮、选中态、关键数据；不做大面积底色 |
| 主色态 | `color.primary-hover` / `primary-pressed` | `#0D6B83` / `#084654` | 悬停 / 按下；`primary-pressed` 同时用作焦点环加深档 |
| 主色弱底 | `color.primary-muted` | `#E6F0F2` | 选中行、弱强调底色 |
| 语义四色 | `color.danger` / `warning` / `success` / `info` | `#B42318` / `#B54708` / `#067647` / `#175CD3` | 状态专用，**不得挪作装饰**；严重度 = danger（ERROR）/ warning（WARNING） |
| 中性 | `color.background` / `surface` / `surface-muted` / `surface-sunken` | `#F7F8F8` / `#FFFFFF` / `#F1F3F5` / `#EAEEEF` | 页面底 / 卡片 / 次级面 / 按下沉面 |
| 分隔 | `color.border` / `border-strong` | `#E3E7EA` / `#C9D1D6` | 1px hairline；`border-strong` 供输入框与按钮描边 |
| 文字 | `color.text` / `text-muted` / `text-placeholder` | `#1A1F24` / `#5B6670` / `#98A2AC` | 正文 4.5:1 以上；占位色只用于 placeholder 与禁用态 |
| 焦点环 | `color.ring` | `#084654` | 与主色同色系加深一档；**所有可交互元素都要有** |
| 行状态 | `color.row-hover` / `row-selected` / `row-striped` | `#F2F6F7` / `#E6F0F2` / `#FAFBFB` | 悬停 / 选中 / 斑马纹，三态必须能互相区分 |
| 字号 | `font-size.2xs → 3xl` | 11 / 12 / 13 / 14 / 16 / 20 / 26 / 32 px | 界面基数 14px；正文不小于 12px |
| 字重 | `font-weight.regular/medium/semibold` | 400 / 500 / 600 | 700 以上在中文里会糊 |
| 间距 | `space.1 → space.10` | 4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 px | 4 为基数、8 为主格 |
| 圆角 | `radius.sm/md/lg/pill` | 4 / 6 / 10 / 999 px | 控件用 `md`；标签与滚动条用 `pill` |
| 动效 | `motion.duration-1 → 4` | 120 / 180 / 240 / 320 ms | 见第四节，只允许三处使用 |
| 表格 | `table.row-height` / `header-height` / `cell-padding-x` | 36 / 40 / 8 px | 行高三档：36 标准 / 32 紧凑 / 44 可点击行 |

字体栈（`font.sans`）：`PingFang SC → HarmonyOS Sans SC → Source Han Sans SC → Microsoft YaHei → Noto Sans CJK SC`。
院内网通常出不去，**不引入需要联网加载的字体**。等宽栈（`font.mono`）只用于编码列与金额列。

---

## 二、控件映射（theme.qss 覆盖 12 类以上）

| 控件 | 默认态 | 悬停 | 按下 | 焦点 | 禁用 |
|------|--------|------|------|------|------|
| `QPushButton` | surface 底 + `border-strong` 描边 | `row-hover` 底 + 主色描边 | `surface-sunken` 底 + `primary-pressed` 描边 | 2px `ring` 边框 | `surface-muted` 底 + `text-placeholder` 字 |
| `QPushButton[variant=primary]` | `primary` 底 + 白字 | `primary-hover` | `primary-pressed` | 2px `ring` | 退回禁用底色 |
| `QPushButton[variant=secondary]` | 白底 + 主色字 | `primary-muted` 底 | `surface-sunken` | 2px `ring` | 退回禁用底色 |
| `QPushButton[variant=danger]` | `danger` 底 + 白字 | `danger-muted` 底 + `danger` 字 | 同悬停 | 2px `ring` | 退回禁用底色 |
| `QPushButton[variant=ghost]` | 透明底 + 次要字 | `row-hover` 底 | `surface-sunken` 底 | 2px `ring` | `text-placeholder` 字 |
| `QLineEdit` 等输入 | surface 底 + `border-strong` | 主色描边 | — | 2px `ring` | `surface-muted` 底 |
| `QLineEdit[state=error]` | — | — | — | — | 2px `danger` 描边（就近配 `QLabel[role=error]` 写清错在哪、怎么改） |
| `QComboBox` | 同输入框 | 主色描边 | — | 2px `ring` | 禁用底色 |
| `QCheckBox` / `QRadioButton` | 16px 指示器 + `border-strong` | 指示器主色描边 | — | 文字转 `ring` 色 | `text-placeholder` |
| `QTableView` | surface 底 + `border` 圆角描边 + 斑马纹 | `row-hover` 行底 | — | 2px `ring` 边框 | — |
| `QHeaderView::section` | `surface-muted` 底 + `text-muted` 字 + 12px | — | — | — | — |
| `QTabBar::tab` | 透明底 + 次要字 | `row-hover` 底 | — | 2px `ring` | `text-placeholder` |
| `QScrollBar` | 12px 宽，handle `border-strong` 圆角 | handle `text-placeholder` | — | — | — |
| `QToolTip` | `text` 底 + 白字 | — | — | — | — |
| `QStatusBar` | `surface-muted` 底 + 顶部 hairline + 12px | — | — | — | — |
| `QProgressBar` | `surface-muted` 槽 + 主色 chunk | — | — | — | — |
| `QMenu` / `QMenuBar::item` | surface 底 + `border-strong` 描边 | `row-hover` 底 | — | — | `text-placeholder` |
| `QDialog` | `background` 底 | — | — | — | — |
| `QGroupBox` | 透明底 + `border` 描边 + 12px 标题 | — | — | — | — |
| `QSplitter::handle` | 1px `border` | `primary` | — | — | — |

### 七态落到哪里

| 状态 | 落地方式 |
|------|---------|
| 默认 | 上表「默认态」列 |
| 悬停 | `:hover` 伪状态（按钮 / 输入 / 表头 / 菜单项 / 滚动条 handle） |
| 按下 | `:pressed` 伪状态 + `primary-pressed` 底色 |
| 焦点可见 | `:focus` 伪状态 + 2px `ring` 边框（QSS 无 `outline` 属性，故用边框表达） |
| 禁用 | `:disabled` 伪状态 + `text-placeholder` + `surface-muted` |
| 加载 | `QProgressBar[state=loading]` + `QWidget[state=loading]`（虚线描边容器） |
| 空 / 错 | `QWidget[state=empty]`（虚线描边 + 下一步动作文案）/ `QWidget[state=error]`（`danger-muted` 底 + `danger` 描边） |

---

## 三、焦点态规范

1. 每个可交互元素都要有焦点可见样式，**禁止**只写 `outline: none` 了事（QSS 本来就没有 outline 属性，用 2px `ring` 边框代替）。
2. 焦点环颜色与主色同源但更深（`color.ring` = `#084654`），与相邻底色对比度 ≥ 3:1。
3. 焦点态用 `border` 表达，代价是边框宽度从 1px 变 2px —— 对应规则里同步调整 padding，避免文字位移。
4. 键盘顺序：批次条 → 筛选控件 → 差异表格 → 逐条确认 → 提交按钮；表格内 `Tab` 不跳列，方向键走行。

---

## 四、动效：只允许三处

| 位置 | 时长令牌 | 效果 | 关闭动画时 |
|------|----------|------|-----------|
| 证据抽屉进出 | `motion.duration-3`（240ms） | 位移 ≤ 24px + 透明度 0→1，缓动 `cubic-bezier(.2,.8,.2,1)` | 时长置 0，直接切换 |
| 表格行悬停 | `motion.duration-1`（120ms） | 底色过渡 | 时长置 0 |
| 按钮按下 | `motion.duration-1`（120ms） | 下压 1px + 阴影收紧 | 时长置 0 |

其余一律静态：不做入场 stagger、不做装饰循环动画、不动画 `width/height/top/left`（只动 `transform` 与 `opacity`）。

### 降级（等价 prefers-reduced-motion）

QSS 没有媒体查询，降级走**开关**而不是媒体查询：

```python
from icc.ui import theme

tokens = theme.load_tokens()
durations = theme.motion_durations(tokens, animations_enabled=False)   # 全为 0
```

「关闭动画」开关落在这张表上：抽屉动画、悬停过渡、按钮回弹全部读同一份时长表，
开关一开，三处同时归零，界面不会出现「有的动有的不动」的割裂感。

---

## 五、图标

* 来源：Lucide（ISC 许可），SVG 原件落在 `assets/icons/<14|16|20>/<名称>.svg`，三档尺寸由同一矢量改 `width/height` 得到，**不是 PNG 缩放**。
* 取用：`from icc.ui import icons` → `icons.icon("circle-check", 16)`（返回 `QIcon`）或 `icons.icon_pixmap(...)`（返回 `QPixmap`）。
* SVG 里的 `currentColor` 由 `icons.py` 按主题令牌替换（Qt 的 SVG 渲染器不解析 `currentColor`）；**图标颜色不写死在 SVG 里**。
* 禁 emoji 当图标。当前 20 枚图标：刷新、查差异、确认、ERROR 告警、WARNING 提示、退回、挂起、时钟、依据条款、回执、差异清单、导出、打印、设置、证据抽屉、重放、合规、操作者、检索、帮助。
* 许可：见 `assets/icons/LICENSE.md`。

---

## 六、数值列对齐

表格金额、计数、比例列必须**等宽数字**。QSS 不支持 `font-variant-numeric: tabular-nums`，
因此用 OpenType 特性 `tnum` 落地：

```python
from icc.ui import theme

font = theme.tabular_font(tokens, size_px=13)   # 等宽数字
```

---

## 七、层级（QSS 无 box-shadow 的替代）

QSS 不支持 `box-shadow`，层级一律用「1px hairline + 底色差」表达，且**只有三级**：

| 级 | 用途 | 令牌 | QSS 表达 |
|----|------|------|----------|
| 1 | 卡片 / 面板 | `elevation.1` | surface 底 + `border` 描边 |
| 2 | 弹层 / 浮层 / 菜单 | `elevation.2` | surface 底 + `border-strong` 描边 |
| 3 | 模态 | `elevation.3` | surface 底 + `border-strong` 描边（配 `QDialog` 底色） |

---

## 八、实测证据

| 图 | 是什么 | 怎么来的 |
|----|--------|----------|
| `docs/screenshots/theme-preview-controls.png` | **主题的真实离屏渲染**（控件板：按钮四态、输入、标签页、进度、状态文案） | `QT_QPA_PLATFORM=offscreen python3 scripts/render_theme_preview.py` |
| `docs/screenshots/theme-preview-table.png` | **主题的真实离屏渲染**（差异清单表格 + 依据条款区） | 同上；表格数据取自 task 1 真实产出的 `out/findings.csv` |

> **诚实标注**：这两张是**设计系统本身**的渲染，不是产品主屏。产品主屏 / 空态 / 错态 / 加载态 /
> 证据抽屉 / 逐条确认进行中六张实测截图由收尾任务（task 16）采集，届时与 `docs/concepts/` 的视觉目标卡并排对照。
> 概念图与实测图**必然有差距**，不声称一致。

---

## 九、与 uis/UI_BASELINE.md 的逐条改写

| 基线条款 | 通用生成结果 | 本项目取值 | 理由 |
|----------|--------------|------------|------|
| 主色 | `#2563EB` 通用蓝 | `#0B5A6E` 机构深青 | 医院识别色；主色只用于主按钮 / 选中态 / 关键数据 |
| 强调色 | 亮橙 `#EA580C` | **取消**，告警一律走语义四色 | 基线禁止语义色挪作装饰 |
| 背景 | `#F8FAFC` 冷白 | `#F7F8F8` + 卡片 `#FFFFFF` | 长时间盯屏不刺眼；靠 hairline 分层 |
| 正文色 | `#1E293B` | `#1A1F24`（次要 `#5B6670`，占位 `#98A2AC`） | 不用纯黑；三级文字层次 |
| 字体 | Poppins + Open Sans（需联网） | 中文系统字体栈（PingFang SC → 微软雅黑） | 院内网出不去，不引联网字体 |
| 语义色 | 单一 destructive | 四色齐全 + 各自 `-muted` 弱底 | 基线要求语义四色齐全 |
| 字号 | 16px 起 | 11/12/13/14/16/20/26/32 | 界面基数 14；正文不小于 12 |
| 间距 | 4/8/16/24 | 4/8/12/16/20/24/32/40 | 4 为基数、8 为主格；补 12 与 40 |
| 缺失令牌 | 无 `--font-mono` / 圆角 / 阴影 / 动效 / ring | 全部补齐（见第一节） | 基线「必须补齐的令牌」清单 |
| 动效 | 300–450ms stagger | 只三处：240 / 120 / 120 | 基线「动效不超过三处」 |
| 降级 | CSS 媒体查询 | 开关置零 + 同源时长表 | QSS 无媒体查询，用开关等价实现 |
| 字号单位 | rem | px | QSS 不支持 rem，只认 px；`cf_ui_ref.py --audit` 的 PX_FONT_SIZE 告警在本项目为**已知且可接受**的一条 |
| 表格 | 通用表格样式 | 粘性表头 + 斑马纹 + 悬停/选中可辨 + 数值列 tnum + >200 行虚拟滚动 | 核查类产品主界面 |
