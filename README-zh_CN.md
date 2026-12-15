# par2do

将简单的 **parlang**（又名 **packup**）大纲转换为 Markdown 待办列表。

## 用法

```bash
par2do [OPTION]... [FILE]...
```

- 无 `FILE`，或 `FILE` 为 `-`：从标准输入读取。
- 默认输出到标准输出（`-o FILE` 写入文件）。

### 嵌套风格

**缩进式**（出现缩进行时自动识别）：

```text
Title

Frontend Team (@frontend-team)
    - Component library update
    - Responsive design fixes

QA Team (@qa-team)
    1. Test plan creation
    1. Automated test updates
```

**嵌套式**（父段落之间空两行）：

```text
Title


Frontend Team (@frontend-team)

Component library update
Responsive design fixes
```

可用 `--indented` 或 `--nested` 强制指定风格。

### 转换规则

- 第一个无子段落的段落 → 文档标题
- 带有子项的父段落 → 章节标题 + 复选框待办
- `-t` / `--toc-offset N`（默认 `1`）：标题为 `hN`，章节为 `hN+1`
- 同一节内形如重复 `1.` 的编号项会按序重新编号

示例结果：

```markdown
# Title

## Frontend Team (@frontend-team)
- [ ] Component library update
- [ ] Responsive design fixes

## QA Team (@qa-team)
- [ ] 1. Test plan creation
- [ ] 2. Automated test updates
```

### 选项

| 选项 | 含义 |
| --- | --- |
| `-t`, `--toc-offset N` | 标题级别（默认 1） |
| `--nested` / `--indented` | 强制嵌套风格 |
| `-o`, `--output FILE` | 写入 FILE |
| `-p`, `--print` | 经 xprinter/aclas 下传打印；或 `-g` 用 labelutils 渲染后送 CUPS |
| `-P`, `--print-preview` | PDF 预览；配合 `-o FILE` 写入该 PDF（否则打开查看器） |
| `-g`, `--generic` | 配合 `-p`：labelutils 渲染 PDF，再 `lp` 到 CUPS |
| `--sans` / `-T`/`--serif` / `-M`/`--monospace` | 正文字体栈（下传给 labelutils / 标签工具） |
| `-m`/`--margin` | CSS 页边距简写（下传给标签工具） |
| `--font-size` _SIZE_ | 正文字号（CSS 长度，默认单位 pt） |
| `--font-weight` _WEIGHT_ | 字重（`light`/`bold`/… 或 `100`..`900`） |
| `-x`, `--checked` | 输出 `- [x]` 而非 `- [ ]` |
| `-v` / `-q` | 详细 / 安静 |
| `-h` / `--version` | 帮助 / 版本 |

## 仓库布局

- `src/` — `par2do.py` 命令行、`parlang.py` 解析/转换
- `tests/` — Python 单元测试
- `debian/` — Debian 打包
- `po/` — gettext 目录
- `man/` — AsciiDoc 手册页
- `meson.build` — 构建、安装与测试

## 构建与测试

```bash
sudo apt install meson ninja-build python3 gettext asciidoctor
meson setup /build
ninja -C /build
meson test -C /build
```

## 国际化（gettext）

翻译文件在 `po/`。同步：

```bash
ninja -C /build posync
```

快速检查：

```bash
LANGUAGE=zh_CN /build/par2do -h
```

## 安装

```bash
meson install -C /build
# 或调试符号链接：
ninja -C /build install-symlinks
```

## 许可证

Copyright (C) 2026 Lenik <par2do@bodz.net>

以 **AGPL-3.0-or-later** 授权。
本项目明确反对 AI 剥削与 AI 霸权，并拒绝无脑 MIT 式许可证和政治幼稚的 BSD 式许可证。
完整文本与补充条款见 `LICENSE`。
