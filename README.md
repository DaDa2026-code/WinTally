<div align="center">

# WinTally

**一款为课堂即时反馈设计的桌面积分板 —— 最高 45 人、一键加减分、学生详情页、分组 PK、课堂计时、自动存档**

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D6?logo=windows&logoColor=white)](#兼容性)
[![UI](https://img.shields.io/badge/UI-customtkinter-1F6FEB)](https://github.com/TomSchimansky/CustomTkinter)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/DaDa2026-code/WinTally/ci.yml?label=CI)](../../actions)
[![Release](https://img.shields.io/github/v/release/DaDa2026-code/WinTally?label=release)](../../releases)

</div>

---

## 简介

**WinTally** 是一个单文件运行的 Windows 桌面小程序，面向中小学课堂的即时评价场景。老师上课时打开它，学生卡片整齐排开，点名、加分、扣分、抽人、排行、分组、计时、导出，一步到位。人数支持 1~45 人自由设定，卡片会按人数自动调整列数与大小，人多时点开卡片即可进入该生的详情页操作。

它不联网、不依赖数据库、不需要安装服务端：所有状态存在同目录一个 `student_data.json` 里，关掉再开自动续分。素材全部为本地 PNG，界面用 `customtkinter` 绘制，支持深浅双主题与高分屏。

当前版本：**V1.1.1**（在 V1.1.1 大幅扩充的基础上，新增面板独立配色与「跟随系统」配色，并修正标题栏按钮顺序与开关滑块可见性）。

## 项目官网

仓库内 `website/` 目录提供单文件静态官网：

| 文件 | 说明 |
| :--- | :--- |
| `website/WinTally.html` | 官网主页面，包含项目介绍、核心功能、积分规则、使用流程、下载与技术说明 |
| `website/index.html` | Gitee Pages 根目录入口，自动跳转到 WinTally.html |

页面无任何外部依赖，可直接把 `website/` 目录部署到 Gitee Pages 或 GitHub Pages。下载按钮中的 `https://github.com/DaDa2026-code/WinTally/releases/download/v1.1.1/WinTally-v1.1.1.exe` / `{{DOWNLOAD_ZIP_URL}}` 为占位符，上线前替换为实际文件地址。

## 界面预览

| 浅色主题 | 深色主题 |
| :---: | :---: |
| ![浅色主题](screenshots/main-light.png) | ![深色主题](screenshots/main-dark.png) |

左侧是可滚动的学生卡片区（列数随人数自适应，人少时卡片大、人多时自动缩小），右侧是「加分分值 / 课堂工具 / 抽选展示 / 快捷积分 / 操作记录」五段式侧栏，顶部是自绘标题栏（主题、置顶、全清、迷你、菜单、最小化、关闭）。单击任意卡片可打开该生的详情页。

## 功能特性

### 计分与卡片

| 功能 | 说明 |
| :--- | :--- |
| **一键加减分** | 卡片中央大按钮按当前分值加分，支持 `+1 / +2 / +5` 三档；下方 `－1` 与「清零」只影响该学生 |
| **允许负分** | 可选关闭 0 分下限，让积分可以扣成负数 |
| **撤销 / 重做** | 双栈实现，加减分、清零、改名、快捷积分等操作均可回退与重放 |
| **双击改名** | 双击卡片姓名弹出输入框，重名会被拒绝，改名后卡片位置不跳变 |
| **学生详情页** | 单击任意卡片打开专属窗口：头像、当前积分、`＋N / －1 / 清零`大按钮、三条快捷规则，以及**个人积分记录**（时间 → 原因 → ±分 → 变动后分数） |
| **个人积分档案** | 每次变动写入 `student_log`，每人保留最近 100 条，重启后仍可回看 |

### 人数与布局

| 功能 | 说明 |
| :--- | :--- |
| **自定义人数（最高 45）** | 学生管理面板直接输入人数即可一次调整到位，增加自动补「学生N」，减少需二次确认，超过 45 自动收敛 |
| **学生增删** | 可逐个添加、删除学生，带重复与数量校验 |
| **布局自适应** | 列数按人数切换（≤4 两列 / ≤9 三列 / ≤16 四列 / ≤25 五列 / 更多六列），内容等比缩放，卡片区可上下滚动 |
| **多班级** | 每个班级独立存档，支持新建、切换、删除，换班不用清数据 |

### 课堂互动

| 功能 | 说明 |
| :--- | :--- |
| **随机点名** | 姓名高速滚动，点「停止抽选」定人并显示头像 |
| **抽签不重复** | 可选一轮内不重复，点名框显示「本轮剩 N 人」，抽完提示并自动开新一轮 |
| **键盘快捷键** | `1`~`6` 加分、`Shift`+`1`~`6` 减分、`空格` 点名、`Ctrl+Z` 撤销、`Ctrl+Y` 重做 |
| **快捷积分规则** | 侧栏三枚快捷按钮（默认发言+2 / 优秀+5 / 违纪−3），可自定义名称与分值（−10~+10） |
| **操作提示音** | 加分、减分、抽中、光荣榜各有音调，后台线程播放不卡界面，可关闭 |
| **分组 PK** | 按积分蛇形分配自动平分 2/3/4 组，显示各组总分，最高组高亮，支持全组加分 |
| **课堂计时器** | 1/3/5/10/15 分钟预设，开始/暂停/继续/重置，剩余 10 秒变红，归零提示音 + 弹窗 |

### 数据与统计

| 功能 | 说明 |
| :--- | :--- |
| **光荣榜** | 今日之星前三名颁奖卡 + 全班完整排名 |
| **每日快照** | 每次变动写入当天快照，保留最近 60 天 |
| **数据中心** | 三个概览卡（总分 / 本周加分 / 人数）+ 本周每日加分折线图 |
| **周报导出** | 导出 HTML 周报（排名、本周进步、评语栏、每日加分表），自动用浏览器打开 |
| **导出积分表** | 生成 `课堂积分表_时间.csv`，UTF-8 with BOM，Excel 双击不乱码 |
| **数据备份 / 恢复** | 整体打包为 JSON；恢复前自动备份当前数据，防止误操作丢失 |

### 界面与日志

| 功能 | 说明 |
| :--- | :--- |
| **设置面板** | 左侧分类导航（外观/计分/动效/课堂/窗口/数据）+ 分组卡片，可滚动，支持恢复默认 |
| **深浅双主题** | 一键切换，配色整体联动，选择持久化 |
| **窗口圆角** | 直角 / 小 / 中 / 大四档，通过 Windows DWM 圆角实现 |
| **界面缩放** | 90% / 100% / 110% 三档 |
| **类别化菜单** | 标题栏「菜单」集中入口：操作记录、快捷规则、数据中心、光荣榜、分组 PK、班级管理、课堂计时、学生管理、设置、关于 |
| **里程碑庆祝** | 分数跨过设定阈值（5/10/20 分）时弹出庆祝贴纸 |
| **迷你悬浮窗** | 收成 2×3 小卡，边讲边点 |
| **操作日志** | 启动即写 `.log` 文件并实时落盘；侧栏可打开完整记录弹窗，支持复制与直接打开文件 |
| **异常记录** | 未捕获异常自动带完整堆栈写入日志，方便排查 |

## 环境要求

| 项目 | 要求 |
| :--- | :--- |
| 操作系统 | Windows 10（1809 及以上）或 Windows 11，64 位 |
| Python | 3.9 及以上（CI 在 3.12 / 3.13 上校验，开发实测 3.13 与 3.15） |
| 分辨率 | 1280×720 及以上（窗口会按屏宽 90%、屏高 92% 自适应，宽高夹在 1260–1340 × 720–900 之间） |
| 显示缩放 | 100%–200% 均可，程序启动时自动适配 |
| 依赖库 | `customtkinter`、`Pillow` |

## 快速开始

### 1. 获取代码

```bash
git clone https://github.com/DaDa2026-code/WinTally.git
cd classroom-score-app
```

也可以直接在仓库页面点 `Code → Download ZIP` 解压。

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

`requirements.txt` 内容：

```text
customtkinter>=5.2.0
Pillow>=9.0.0
```

### 3. 运行

```bash
python WinTally.py
```

首次运行会自动生成 `student_data.json`（6 位「学生1」到「学生6」，分数全 0），双击卡片姓名即可改成真实名单。

> 直接双击 `.py` 文件通常只会被编辑器打开而不是运行。请用上面的命令，或使用打包好的 exe。

## 使用说明

| 操作 | 位置 | 效果 |
| :--- | :--- | :--- |
| 加分 | 卡片中央 `＋ N` | 按当前分值加分，触发闪色与气泡 |
| 扣分 | 卡片下方 `－1` | 该学生减 1 分，默认不低于 0 |
| 单人清零 | 卡片下方「清零」 | 仅该学生归零 |
| 打开详情页 | 单击任意卡片 | 查看该生积分、加减分、快捷规则与个人记录 |
| 改分值 | 右侧「加分分值」 | 切换 `+1 / +2 / +5` |
| 改名 | 双击卡片姓名 | 弹出输入框，重名会被拒绝 |
| 随机点名 | 右侧「随机点名」 | 开始滚动，再点一次定人 |
| 抽签不重复 | 点名框左下开关 | 一轮内不重复，右侧显示剩余人数 |
| 快捷积分 | 先点选卡片，再点侧栏「发言/优秀/违纪」 | 直接按规则加减，可撤销 |
| 撤销 / 重做 | 右侧对应按钮 或 `Ctrl+Z` / `Ctrl+Y` | 回退或重放最近一次操作 |
| 光荣榜 | 右侧「光荣榜」 | 今日之星 + 全班排名 |
| 课堂计时 | 右侧「课堂计时」 | 预设时长、开始/暂停、到点提醒 |
| 导出积分表 | 右侧「导出积分表」 | 生成带时间戳的 CSV |
| 主题 / 置顶 / 全清 / 迷你 | 顶部标题栏 | 切换主题、窗口置顶、全部归零、迷你悬浮 |
| 菜单 | 顶部「菜单」 | 数据中心、分组 PK、班级管理、学生管理、设置、关于等 |
| 拖动 | 标题栏空白处 | 自定义拖动，无系统标题栏 |

### 键盘快捷键

| 按键 | 作用 |
| :--- | :--- |
| `1` ~ `9` | 给对应顺序的学生加分 |
| `Shift` + `1` ~ `9` | 给对应顺序的学生减分 |
| `空格` | 开始 / 停止随机点名 |
| `Ctrl` + `Z` | 撤销 |
| `Ctrl` + `Y` | 重做 |

> 输入框获得焦点时快捷键自动让路，不影响改名等文字输入。可在「设置 → 课堂」中关闭。

## 数据存档

程序把全部状态写在**运行目录下的 `student_data.json`**，每次计分、改名、切主题、开关置顶、修改设置都会立即落盘。

```json
{
  "theme": "light",
  "point_value": 1,
  "students": { "学生1": 0, "学生2": 0 },
  "history": { "2026-12-05": { "学生1": 3, "学生2": 1 } },
  "student_log": {
    "学生1": [{ "t": "12-05 21:42", "d": 2, "s": 3, "r": "课堂发言" }]
  },
  "groups": { "第1组": { "members": ["学生1", "学生2"], "score": 0 } },
  "classes": { "二班": { "甲": 0, "乙": 0 } },
  "current_class": "默认班级",
  "quick_rules": [{ "label": "课堂发言", "short": "发言", "delta": 2 }]
}
```

| 字段 | 类型 | 含义 |
| :--- | :--- | :--- |
| `theme` | string | `light` 或 `dark` |
| `always_on_top` | bool | 窗口是否置顶 |
| `point_value` | number | 加分步长，默认 `1` |
| `students` | object | 姓名 → 积分，键的顺序即卡片顺序，最多 45 人 |
| `history` | object | 每日快照：日期 → 当天分数表，保留最近 60 天 |
| `student_log` | object | 每位学生的积分变动记录，每人最多 100 条 |
| `groups` | object | 分组 PK：组名 → 成员列表与分数 |
| `classes` | object | 其他班级的独立学生表 |
| `current_class` | string | 当前班级名称 |
| `quick_rules` | array | 快捷积分规则的名称、短名与分值 |
| `corner_radius` / `ui_scale` | number | 窗口圆角与界面缩放 |
| `roll_no_repeat` / `shortcuts` / `sound` | bool | 抽签不重复、键盘快捷键、提示音开关 |
| `milestone_step` / `roll_speed` | number/string | 里程碑阈值、点名滚动速度 |
| `always_on_top` / `start_topmost` / `mini_topmost` | bool | 主窗置顶、启动即置顶、迷你窗置顶 |

> 文件损坏或缺失时会自动回退到默认名单，不会崩溃；所有字段读取时都做类型校验，旧版存档可直接升级。想重置课堂，删掉该文件重启即可。

### 日志文件

每次运行会在同目录生成 `WinTally日志_YYYYMMDD_HHMMSS.log`，实时记录所有操作与报错：

- 启动即创建并写入文件头，每条记录立即落盘，崩溃也不会丢失已发生的内容
- 未捕获异常带完整 Traceback 写入；窗口关闭瞬间的无害 TclError 降级为一行提示
- 退出时补写结束时间与全班积分快照
- 侧栏「查看操作记录」可打开弹窗阅读，支持复制与直接打开文件

## 打包成 EXE

用 PyInstaller 打单文件，素材随包内嵌，拷给别人无需装 Python：

```bash
pip install pyinstaller
pyinstaller -F -w -n "WinTally" --add-data "assets_proc;assets_proc" "WinTally.py"
```

产物在 `dist\WinTally.exe`（约 18 MB）。打包后程序通过 `sys._MEIPASS` 找到内嵌素材，而存档仍写在 **exe 同级目录**，所以升级 exe 不会丢分。

## 项目结构

```text
WinTally/
├── WinTally.py                  # 主程序，单文件实现全部逻辑
├── assets_proc/                 # 全部视觉素材
│   ├── avatars/                 # 学生头像 student-01 ~ student-06（超过 6 人循环复用）
│   ├── bg/                      # 背景图 bg-light / bg-dark
│   ├── icons/                   # 按钮图标（含 timer.png 计时器图标）
│   └── stickers/                # 庆祝贴纸 medal / star / thumb / trophy-big
├── website/                     # 项目官网（静态，无外部依赖）
│   ├── WinTally.html            # 官网主页面
│   └── index.html               # Gitee Pages 入口，跳转到 WinTally.html
├── index.html                   # GitHub Pages 入口（根目录同名页面）
├── screenshots/                 # README 用界面截图
├── requirements.txt
├── README.md
├── CHANGELOG.md
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── LICENSE
└── .github/workflows/ci.yml     # 提交时自动做语法检查
```

## 兼容性

| 系统 / 场景 | 状态 | 备注 |
| :--- | :---: | :--- |
| Windows 11 24H2 | ✅ 已验证 | 深浅主题、迷你窗、导出均正常 |
| Windows 10 22H2 | ✅ 已验证 | 同上 |
| 3200×2000 / 200% 缩放 | ✅ 已验证 | 主窗夹到 1340×900 并居中 |
| 1920×1080 / 100% 缩放 | ✅ 支持 | 主窗约 1340×900，迷你窗贴合右下角 |
| macOS / Linux | ⚠️ 未测试 | 代码无平台绑定，但字体与 DPI 适配按 Windows 调优 |
| 多人班级 / 超过 6 人 | ⚠️ 受限 | 卡片区按 3 列 × 2 行布局，人数更多需要改 `build_cards` 的网格配置 |

## 下载

不想装 Python 的话，直接到 [Releases](../../releases) 下载最新的：

| 文件 | 平台 | 说明 |
| :--- | :--- | :--- |
| [`WinTally-v1.1.1.exe`](../../releases/download/v1.1.1/WinTally-v1.1.1.exe) | Windows 10 / 11 64 位 | 当前版本，双击即用，无需 Python |

历史版本同样保留在 Releases 中：`v1.1.0`、`v1.0.3`、`v1.0.2`、`v1.0.1`、`v1.0.0`。
本地归档目录 `releases/` 也保存了各版本安装包（不纳入 git，避免仓库膨胀）。

> 首次运行会在 exe 同级目录生成 `student_data.json`。请把它放在可写目录（桌面、文档、D 盘均可），不要放进 `Program Files`；升级版本时保留该文件即可续分。

## 常见问题

<details>
<summary><b>双击 .py 没反应，直接打开了编辑器？</b></summary>

Windows 默认把 `.py` 关联到编辑器。请在终端执行 `python WinTally.py`，或改用 Release 里的 exe。
</details>

<details>
<summary><b>分数重启后没了？</b></summary>

存档是运行目录下的 `student_data.json`。打包成 exe 后请把它和 exe 放在同一个文件夹，别单独挪走 exe；也别把这个文件放进只读目录。
</details>

<details>
<summary><b>高分屏字发虚？</b></summary>

程序启动时会声明 DPI 感知。若仍觉得糊，检查系统「显示 → 缩放」是否为非整数倍（如 125%），可临时切到 100% 或 150% 对比。
</details>

<details>
<summary><b>想加学生、改人数？</b></summary>

双击姓名改名即可。加人需要编辑 `student_data.json` 的 `students` 里新增键值，同时调整 `build_cards` 中 `range` 的列行配置，否则卡片会挤在 3×2 网格外。
</details>

<details>
<summary><b>导出的 CSV 里中文乱码？</b></summary>

导出使用 `utf-8-sig`，Excel 双击应正常。若用记事本打开看到乱码，是编码识别问题，改用 Excel 或 VS Code 打开。
</details>

## 参与贡献

欢迎 Issue 与 PR。提交前请先读 [CONTRIBUTING.md](CONTRIBUTING.md)，安全相关问题请按 [SECURITY.md](SECURITY.md) 私下反馈，不要在公开 Issue 里贴敏感信息。

## 许可证

本项目基于 [MIT License](LICENSE) 发布，可自由用于教学、修改与二次分发，保留版权声明即可。

## English

**Classroom Score Board Pro** is a single-file Windows desktop app for real-time classroom assessment. Six student cards, one-click plus/minus scoring, undo/redo, random student picker, live leaderboard, CSV export, light/dark themes, always-on-top, a mini floating panel, and automatic persistence to a local `student_data.json`.

```bash
pip install -r requirements.txt
python WinTally.py
```

Built with Python + [`customtkinter`](https://github.com/TomSchimansky/CustomTkinter) + Pillow. Licensed under MIT. Prebuilt `.exe` is available under [Releases](../../releases).

---

<div align="center">
<sub>为每一节课的即时反馈而生 · Built for classroom feedback</sub>
</div>
