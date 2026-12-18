# 住院费用医嘱核查系统

> 住院收费处在日结前点一次「拉今日费用」，窗口里几秒出一张按差异类别与责任岗位分组的**住院费用与医嘱差异清单**——每条都能点回费用行号、医嘱号与依据条款原文；逐条点「确认」后一次提交，HIS 那边生成处置单并回一张回执号，走不完的条目显式挂在「待补」里，一个字节都没被改过。

本系统只做**账目与文书层面**的结构化、归因与提示：把住院费用明细、住院医嘱、护理执行记录三份表对齐成一张可核对的差异清单，并按「该谁处理、依据哪一款、能不能提交」分派下去。它不出诊断与治疗建议，不自动签名，处置意见一律是草稿，须人工逐条确认后才可提交。

## 适用场景 / 目标岗位

| 岗位 | 什么时候用 | 得到什么 |
|------|------------|----------|
| 住院收费处收费员 | 每日 16:30–17:30 日结前，拉当日结算日期的费用明细 | 一张按差异类别与责任岗位分组的差异清单，每条挂费用行号、医嘱号、执行记录号与依据条款号；逐条确认后一次提交并拿回执号 |
| 病区护士 | 收费员把「执行记录待核」分派到本区时 | 本区待核条目视图：哪条医嘱缺执行记录、哪条执行与开立时间倒挂 |
| 管床医师 | 收费员把「医嘱与说明待核」分派过来时 | 待核医嘱条目连同开立、停嘱时刻与其对应费用行 |
| 住院收费处主管 | 提交前批量复核 | 本批次分级汇总（ERROR / WARNING 计数）与已确认进度；走不完的条目单列「待补」，不混进差异总数 |
| 信息科 | 取数与回写接口变更、凭据配置 | 配置项清单、连通性自检命令、批次台账与步骤级 trace |

> 月末结算清单报送前，用同一批次再跑一次复核即可复用，不必重新导表。

## 能力要点

- **三份表对齐成一张清单**：住院费用明细、住院医嘱、护理执行记录按「住院流水号 + 项目编码 + 时间窗」对齐；一对多即判为歧义并拒绝出结论，不取第一条也不取最近一条。
- **每条差异都带原文依据**：不是「这里不一样」，而是「费用行 ZD2026110003 的收费时间晚于出院时间加出账宽限窗口，依据《医保违规负面清单》§4 智能审核规则第 6 条」。
- **按责任岗位分派**：差异类别 → 责任岗位的映射表可配置，改分工不改引擎代码。
- **缺输入就不下结论**：没有指导价、没有目录字典、没有住院日期时，相应规则**不产出条目**并记入待确认清单——不猜、不降级为启发式。
- **逐条确认才允许提交**：ERROR 级未确认时提交按钮直接禁用（按钮态，不是弹窗提醒）；模型输出永远不写回 HIS、不推进条目状态。
- **幂等回写**：同一笔差异重复提交只生成一张处置单，第二次复用首次回执号；写回失败不静默改数据，退回「待补」并点名单条原因。
- **取数失败说人话**：编码判不出、缺列、令牌失效、当日未出账——每种失败都报出「错在哪、怎么改」，尤其当日未出账绝不会被当成「今日无差异」。

## 快速开始

### 依赖

- Python ≥ 3.10（院内 Windows 办公机常用 3.10 / 3.11）
- 依赖：`pydantic>=2.5`、`httpx>=0.27`、`SQLAlchemy>=2.0`、`PySide6>=6.6`、`openpyxl>=3.1`
- 开发依赖：`pytest>=8.0`、`pytest-qt>=4.4`
- 院内离线单机部署即可；**不需要**独立数据库服务，批次台账用本地 SQLite

### 安装

```bash
cd inpatient-charge-order-check

# 建议用虚拟环境，避免污染院内办公机既有 Python 环境
python3 -m venv .venv
source .venv/bin/activate        # Windows：.venv\Scripts\activate

pip install -e .                 # 可编辑安装，桌面入口与 icc 命令同时可用
pip install -e ".[dev]"          # 需要跑测试时
```

### 配置

全部凭据从环境变量读取，代码里不写死任何密钥。先复制模板再按院内实际填写：

```bash
cp .env.example .env
# 编辑 .env，填入院内 HIS 只读视图与接口信息
```

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `HIS_DB_URL` | — | HIS 只读视图连接串（Oracle 方言），缺失时文件投递形态仍可用 |
| `HIS_DB_USER` | — | 只读账号；无视图 SELECT 权限时报「只读账号无权访问该视图」 |
| `HIS_DB_PASSWORD` | — | 只读账号口令，不入库 |
| `HIS_BASE_URL` | — | HIS 正式接口根地址，出站写处置单与 trace 都走这里 |
| `HIS_API_TOKEN` | — | 访问令牌（Bearer）；缺失时写回会显式报错，不静默跳过 |
| `MODEL_BASE_URL` | — | OpenAI-compatible 模型端点；不可达时降级为纯硬检子集 |
| `MODEL_API_KEY` | — | 模型端点密钥，不入库 |
| `MODEL_NAME` | — | 模型名 |
| `MODEL_TIMEOUT` | `30` | 读超时（秒）；连接超时固定 3 秒 |
| `MODEL_MAX_RETRIES` | `2` | 5xx 与超时的最大退避重试次数 |

### 构建与验证

```bash
# 跑测试（含金标准回归）
pip install -e ".[dev]"
pytest -q

# 跑一次端到端竖切：读真实形态样例 → 出带依据的差异清单
python -m icc.cli run-batch --source file --dir tests/samples/ --settlement-period 2026-11 --out out/findings.csv
cat out/findings.csv

# 界面质量自检（令牌、图标、七态）
python3 cf_ui_ref.py --audit .
```

### 主命令速查

```bash
# 1) 跑批：从投递目录取数并跑一次判定，产出差异清单
python -m icc.cli run-batch --source file --dir tests/samples/ --out out/findings.csv

# 2) 指定结算期间（跨月口径差识别用）
python -m icc.cli run-batch --source file --dir tests/samples/ --settlement-period 2026-11 --out out/findings.csv

# 3) 环境自检：缺哪项凭据、三项接口连通性如何
python -m icc.cli doctor

# 4) 导出差异清单（CSV / XLSX，按输出文件后缀选格式）
python -m icc.cli export --input out/findings.json --out out/findings.xlsx

# 5) 按步重放（月末复核用，仅做对照、不触发真实写回）
python -m icc.cli replay --batch out/batch-snapshot.json --step judge
```

四个子命令 `run-batch` / `export` / `replay` / `doctor` 均已可用；现场主入口仍是桌面窗口，CLI 只作运维排障通道。

## 命令 / API / 配置说明

### 关键配置项

见上文「快速开始 → 配置」的配置表。补充两条纪律：

- 凭据**只**从环境变量读；`.env` 不入库，`.gitignore` 已排除。
- 默认启动路径不指向任何本地替身：文件投递形态开箱即用，但**写回**必须配齐 `HIS_BASE_URL` 与 `HIS_API_TOKEN`，否则写回显式报错，不会假装成功。

### CLI 子命令 / 接口端点

| 命令或路径 | 用途 | 关键参数 |
|------------|------|----------|
| `icc run-batch` | 取数 → 判定 → 导出差异清单（运维排障通道） | `--source file` / `--dir` / `--settlement-period` / `--out` |
| `icc export` | 把 findings.json 导出为 CSV / XLSX | `--input` / `--out`（按后缀选格式） |
| `icc replay` | 从指定步骤重放批次，产出改判对照（不触发写回） | `--batch` / `--step`（fetch / judge / merge / submit） |
| `icc doctor` | 逐项报缺失凭据（含可复制修复动作）与三项接口配置态 | 无 |
| `GET {HIS_BASE_URL}/api/v1/encounters/{encounter_no}/orders` | 入站读：住院医嘱 | Bearer `HIS_API_TOKEN`；分页遍历 |
| `POST {HIS_BASE_URL}/api/v1/charge/adjustments` | 出站写：提交住院费用处置单 | Bearer + `Idempotency-Key`；体含 `encounter_no` / `charge_no` / `action` / `reason_code` / `evidence_refs[]` / `operator` / `confirmed_at` |
| `POST {HIS_BASE_URL}/api/v1/batches/trace` | 出站写：批次四段 trace | `init → events → finalize / failed`；失败批次必须发 `failed` |

### 错误与降级

| 场景 | 表现 | 处理方式 |
|------|------|----------|
| 表头缺必需列 | 报 `COLUMN_MISSING`，列名逐个列出 | 核对导出模板与院内字段规范，信息科补齐映射后重跑 |
| 文件编码判不出 | 报 `ENCODING_UNDETECTED`，**不静默替换字符** | 请导出方注明编码或另存 UTF-8 后重投 |
| 金额不可解析 / 必填值为空 / 列数多于表头 | 该行跳过并计数，进批次摘要 | 其余条目照常判定；重跑本批次补齐 |
| 当日未出账（0 条） | 报 `EMPTY_BATCH`，摘要显式点名「当日未出账」 | **不产出「无差异」结论**；确认出账后重跑 |
| 只读账号无视图权限 | 报 `PERMISSION_DENIED` | 信息科授予 SELECT 权限，或改用文件投递 |
| 访问令牌失效 | 报 `UNAUTHORIZED`，本批次不写入 | 更新 `HIS_API_TOKEN` 后重跑 |
| 模型端点不可达 / 超时 / 结构化校验失败 | 语义类条目全部落 `pending_human`，不进可提交集合 | 批次摘要打出「已对齐 N / 差异 M / 硬检命中 K / 待人工判读 J / 模型调用失败 T」 |
| 写回失败超次 | 条目落 `pending_writeback`，不改业务状态 | 可单独重投，仍走同一幂等键，不产生第二张处置单 |

### 对接现有系统

| 对端 | 方向 | 协议 | 凭据来源 |
|------|------|------|----------|
| HIS 只读视图（住院费用、医嘱、执行记录等 5 个视图） | 读 | SQLAlchemy 只读 SQL（Oracle 方言） | `HIS_DB_URL` / `HIS_DB_USER` / `HIS_DB_PASSWORD` |
| HIS 文件投递目录（费用明细 xlsx / csv、护理执行单） | 读 | 文件投递 | 无（内网共享目录） |
| HIS 正式接口 | 读 / 写 | HTTP + JSON（Bearer / `Idempotency-Key`） | `HIS_BASE_URL` / `HIS_API_TOKEN` |
| 院内模型端点 | 读 | OpenAI-compatible（`/v1/chat/completions`） | `MODEL_BASE_URL` / `MODEL_API_KEY` |

`tests/` 下的脱敏样例与本地协议替身**只用于验证**，不是最终对接方式；产品代码里始终是真实协议、真实字段规范与真实凭据位。

## 典型场景

### 场景 1：住院收费处收费员每日日结前拉今日费用

1. 把 HIS 当日导出的费用明细投递到共享目录（或直接连 HIS 只读视图）。
2. 在桌面窗口点「拉今日费用」，选结算日期；窗口几秒后出差异清单。
3. 逐条点开证据抽屉看三段证据（费用行 / 医嘱行 / 执行记录行），逐条点「确认」。
4. ERROR 级全部确认后，提交按钮解锁；点提交，HIS 生成处置单并回一张回执号。

```bash
# 等价 CLI（运维排障通道）
python -m icc.cli run-batch --source file --dir /共享目录/2026-11-26 --settlement-period 2026-11 --out out/findings.csv
```

### 场景 2：主管提交前批量复核

1. 打开批次汇总页，看 ERROR / WARNING 计数与已确认进度。
2. 对「待补」条目逐条看原因（缺执行记录、歧义、缺输入），决定是补材料还是挂起。
3. 导出可打印版差异清单（含责任岗位分组小计与依据条款列）交科长。

```bash
# 导出交科长（含责任岗位分组小计与依据条款列）
python -m icc.cli export --input out/findings.json --out out/findings.xlsx
```

### 场景 3：信息科排查取数为什么没跑出来

1. 跑 `doctor`，看缺哪项凭据、三项接口各自连通性如何。
2. 按报出的修复动作逐项处理（更新令牌 / 授予视图权限 / 让导出方注明编码）。
3. 重跑同一批次；失败条目仍在「待补」，数据未被改动。

```bash
python -m icc.cli doctor
python -m icc.cli run-batch --source file --dir /共享目录/2026-11-26 --out out/findings.csv
```

## 输出样例

### 差异清单 CSV

`out/findings.csv`（列序固定，便于直接对账）：

```csv
费用行号,住院流水号,医嘱号,执行记录号,项目名称,金额,差异类别,责任岗位,严重度,依据条款号,建议处置,状态
ZD2026110003,IP2026110001,O20261101003,,一次性使用无菌注射器（带针）,3.50,费用日期不在住院期间,病区执行记录核查,ERROR,医保违规负面清单.md§4 智能审核规则第 6 条,EXPLAIN,已归因
ZD2026110004,IP2026110002,O20261104004,EX20261104004,床位费（普通病房）,15.00,费用日期不在住院期间,病区执行记录核查,ERROR,医保违规负面清单.md§4 智能审核规则第 6 条,EXPLAIN,已归因
```

### 终端输出

```text
来源文件：charge_detail_20261126.csv
已对齐 5 条费用行 · 发现 2 条差异 · 硬检命中 2 条 · 跳过 4 行（脏行）
  跳过 charge_detail_20261126.csv 第 9 行：「金额」金额无法解析：'12.3X'
  跳过 charge_detail_20261126.csv 第 10 行：缺少必填值：「金额」
  跳过 charge_detail_20261126.csv 第 11 行：空行
  跳过 charge_detail_20261126.csv 第 12 行：列数多于表头（20 > 19）
  [ERROR] ZD2026110003 一次性使用无菌注射器（带针） 3.50 · 费用日期不在住院期间 · 依据 医保违规负面清单.md§4 智能审核规则第 6 条
  [ERROR] ZD2026110004 床位费（普通病房） 15.00 · 费用日期不在住院期间 · 依据 医保违规负面清单.md§4 智能审核规则第 6 条
差异清单已写出：out/findings.csv
```

### 真实运行截图

`docs/screenshots/` 下的主屏满数据、空态、错态、加载态、证据抽屉展开态与逐条确认进行中
六张截图，由 `QT_QPA_PLATFORM=offscreen python3 scripts/capture_screenshots.py` 在本机 Qt 离屏真实渲染采集，
每张对应的触发命令与数据来源见 `docs/screenshots/MANIFEST.md`。`docs/concepts/` 内只放结构化视觉目标卡，不放任何伪造图片。

## 概念 / 实测对照

### 视觉目标

`docs/concepts/visual-target.md` 是本项目的结构化视觉目标卡，写清三个状态（起始态 /
首个可用瞬间 / 成形态）、画面类型（桌面窗口 + 托盘常驻）、配色与字号令牌、信息层级
（一屏一个主角：差异表格占屏 ≥70% 宽）与「必须可达的约束」（只用 PySide6 原生控件 +
`theme.qss` 令牌层能真做出来的元素）。

### 实测证据

真实运行截图见 `docs/screenshots/`：主屏满数据、空态、错态、加载态、证据抽屉展开态、
逐条确认进行中（六张，均为本机实跑采集）。关键实测数字：金标准 52 例
（负样本 28）、硬检层 precision 1.0 / recall 0.9167 / 拒判率 1.0 / 误报率 0.0，
详见 `reports/gold-matrix.json` 与 `reports/gold-model-matrix.json`。

> **诚实标注**：左侧是视觉目标（结构化目标卡），右侧是本机实跑的截图。目标与实测**必然
> 有差距**——配色与密度以最终 `theme.qss` 令牌为准，交互以真实运行截图为准；本项目不会
> 用事后生成的效果图去抹平差距。

## 架构与数据流

```
   取数三形态                    统一内部结构              判定内核              人工闸门            出站
┌──────────────────┐      ┌──────────────────┐    ┌─────────────────┐   ┌──────────────┐   ┌──────────────┐
│ HIS 只读视图      │      │                  │    │ 规则表（带依据） │   │              │   │              │
│ (SQLAlchemy 只读) │─────▶│                  │───▶│ R1..R11 依据锚点 │──▶│ 逐条确认      │──▶│ HIS 处置单    │
├──────────────────┤      │ NormalizedCharge │    │ 硬检层（确定性） │   │ ERROR 未确认  │   │ (Idempotency)│
│ 文件投递          │─────▶│ Record           │    │ 模型层（语义）   │   │ → 按钮禁用    │──▶├──────────────┤
│ (csv / xlsx)     │      │ (18 字段 ·       │    └────────┬────────┘   └──────┬───────┘   │ 批次四段 trace│
├──────────────────┤      │  Decimal 金额)    │             │                    │           └──────────────┘
│ HIS 正式接口      │─────▶│                  │             ▼                    ▼
│ (Bearer / 分页)   │      └────────┬─────────┘    ┌─────────────────┐   ┌──────────────┐
└──────────────────┘               │              │ Finding          │   │ 审计链        │
                                   │              │ 四元证据锚点      │   │ (只增不改)    │
                                   │              │ 标签/严重度/处置   │──▶│ + SQLite 台账│
                                   ▼              └─────────────────┘   └──────────────┘
                          来源归一 → 编码判定
                          （GB18030 / GBK / UTF-8）
```

### 关键不变量

- **多形态归一**：三种取数形态产出**同一** `NormalizedChargeRecord`，逐字段相等；下游只认这一种形状。
- **金额不用 float**：金额一律 `Decimal`，float 输入在构造期即被拦下，杜绝 0.1 + 0.2 ≠ 0.3。
- **缺输入不产出**：指导价 / 目录字典 / 住院日期缺失时，相应规则输出 0 条并记待确认——不猜、不降级。
- **失败不静默改数据**：脏行跳过并计数；写回超次置 `pending_writeback`；当日未出账不产出「无差异」。
- **人工确认是唯一提交入口**：模型输出在代码层无法触达写回请求体；ERROR 级未确认时提交按钮禁用。
- **幂等键固定**：同一笔差异重复提交只生成一张处置单，第二次复用首次回执号。

## 安全与合规边界

- 只做账目与文书层面的结构化、归因与提示，**不出诊断与治疗建议**，不判断临床必要性。
- 处置意见一律是**草稿**（停费 / 退费 / 补材料 / 请说明 四选一），须人工逐条确认后方可提交；不自动签名、不代签。
- 产物只落住院流水号、费用行号、医嘱号、执行记录号与依据条款号，**不落患者可识别明细**（无姓名、身份证、住院号明文）。
- 审计链只增不改，导出列序固定，供内审与飞检取用。
- 模型输出仅作语义归类与依据对齐，**永不写回 HIS、永不推进条目状态**；模型不可达时降级为纯硬检子集，语义类条目一律挂人工判读。

## 验收与自检

| 验收项 | 命令 | 期望结果 |
|--------|------|----------|
| 端到端竖切 | `python -m icc.cli run-batch --source file --dir tests/samples/ --settlement-period 2026-11 --out out/findings.csv` | 退出码 0；`out/findings.csv` 至少 1 行，每行带费用行号与依据条款号 |
| 竖切测试 | `pytest tests/test_vertical_slice.py -q` | 全部通过：GB18030 生僻字原样保留（无 U+FFFD）、合并单元格向下填充、脏行跳过并计数、金额为 Decimal |
| 依据可溯源 | 打开 `src/icc/rules/basis.py` | R5 依据指向 `domain/rules/医保违规负面清单.md` §4 智能审核规则第 6 条，附原文摘录与案例 qc-004 |
| 失败显式 | 让投递目录内放一个缺列文件 | 报 `COLUMN_MISSING` 并列出缺哪几列，不静默补默认值 |
| 空批次语义 | 把 `--settlement-period` 指到没有费用的月份 | 报「未取到费用明细」，**不产出**「无差异」结论 |
| 界面质量 | `python3 cf_ui_ref.py --audit .` | 0 error（令牌先行、七态齐备、无 emoji 图标） |

## 项目结构

```
inpatient-charge-order-check/
├── README.md                  # 本文件：面向医院用户的产品说明
├── qrcode.jpg                 # 关注公众号二维码（随仓库发布）
├── pyproject.toml             # 依赖与打包配置（src 布局，pip install -e .）
├── .env.example               # 凭据模板，全部为占位值，不含任何真实密钥
├── .gitignore                 # 排除运行期产物与凭据，保留 qrcode.jpg 与 docs/
├── scripts/
│   └── make_sample_charge_detail.py  # 生成 GB18030 真实形态样例（可重跑）
├── docs/
│   ├── concepts/              # 视觉目标卡（结构化，不伪造图片）
│   └── screenshots/           # 本机实跑截图（收尾阶段采集）
├── src/icc/
│   ├── cli.py                 # 运维通道：run-batch / export / replay / doctor
│   ├── export.py              # 差异清单 CSV / XLSX 导出 + 可打印版（列序固定）
│   ├── bench.py               # 混淆矩阵计算器 + benchmark（人工基线 vs 本产品）
│   ├── adapters/              # 三取数形态：DB 视图 / 文件投递 / HIS 接口
│   │   ├── errors.py          # 七类错误码 + 中文「错在哪、怎么改」文案
│   │   ├── file_drop.py       # 文件投递 → 统一内部记录（多表头/合并单元格/脏行）
│   │   ├── db_view.py         # SQLAlchemy 只读视图（Oracle 方言）
│   │   └── his_api.py         # HIS 正式接口（分页/部分成功/幂等重投）
│   ├── binding/               # 三级实体键 + 歧义拒绝
│   ├── models/                # NormalizedChargeRecord / Finding / 双层状态机
│   ├── rules/                 # R1–R11 规则表 + 硬检引擎 + 分级预检 + 金标准评测
│   ├── model/                 # 单一 ModelGateway + 7 类语义归类 + 依据对齐 + 降级
│   ├── writeback/             # 幂等键/存储 + 命名锁 + HIS 客户端 + 回执 + 退避重试
│   ├── batch/                 # SQLite 台账四表 + 追加式审计链 + 四段 trace + 按步重放
│   └── ui/                    # 令牌主题 + 主屏表格 + 证据抽屉 + 确认闸门 + 托盘
├── tests/
│   ├── gold/                  # 52 例人工标注金标准（通过判定集）
│   ├── stress/                # 压力集（只做鲁棒性，不参与通过判定）
│   ├── stubs/                 # OpenAI-compatible 本地协议替身（仅测试层）
│   └── samples/               # 真实形态样例（GB18030 生僻字、多表头、脏行）
├── reports/                   # 金标准矩阵 / 模型层矩阵 / benchmark（判得对的证据）
└── out/                       # 运行期产物（差异清单与截图底图），已排除出版
```

## License

MIT

---

## 关注我们

欢迎扫码关注公众号，获取项目更新与交流加群：

![关注我们](qrcode.jpg)