# 图标来源与许可

本目录下的图标全部来自 **Lucide**（<https://lucide.dev>），取用包 `lucide-static` v1.77.0。

- 许可：**ISC License**（Lucide 主体）
- 原始许可全文见 <https://github.com/lucide-icons/lucide/blob/main/LICENSE>
- 部分图标源自 Feather 项目（MIT，Copyright (c) 2013-present Cole Bemis），
  清单见上游 LICENSE 文件末段；本目录用到的 20 枚图标均不在该清单内。

## 本目录的内容

| 目录 | 内容 |
|------|------|
| `14/` | 14px 档（表头、标签、表格内联图标） |
| `16/` | 16px 档（按钮、菜单、工具栏） |
| `20/` | 20px 档（主屏动作、空态说明） |

三档来自**同一份矢量**（`viewBox="0 0 24 24"`），只改 `width/height`，
不是位图缩放，因此任意档都清晰。SVG 里的 `stroke="currentColor"` 由
`src/icc/ui/icons.py` 在渲染时替换为主题令牌色，图标本身不含写死的颜色。

## 清单（20 枚）

`refresh-cw`、`file-search`、`circle-check`、`triangle-alert`、`circle-alert`、`circle-x`、
`circle-pause`、`clock`、`file-text`、`receipt`、`list-checks`、`download`、`printer`、
`settings`、`panel-right`、`rotate-ccw`、`shield-check`、`user-round`、`search`、`circle-help`
