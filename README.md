# 桌面便签 DeskSticky

一个贴在 Windows 桌面上的事项便签：无边框、可置顶、可嵌入桌面层、可贴边吸附，
带系统托盘。记录事项、勾选完成，预留 AI 接口（拆解事项 / 今日建议）。

![DeskSticky 界面](docs/screenshot.svg)

## 快速开始（Windows）

需要 Python 3.11+（你电脑上的 3.12 就行）。

1. 解压后双击 **`run.bat`**：首次运行会自动建虚拟环境、装依赖（只需一次），然后启动。
   如果 bat 在你的机器上行为异常，在该文件夹打开 PowerShell 运行兜底脚本：
   `powershell -ExecutionPolicy Bypass -File .\run.ps1`
2. 想打包成单个 exe（拷到别的电脑也能用）：双击 **`build_exe.bat`**，
   产物是 `dist\DeskSticky.exe`。未签名，首次运行 SmartScreen 提示时点「更多信息 → 仍要运行」。

## 功能

- **记录**：点击最后一项下方，在下一个事项位置原地出现一行空事项，
  填名字、选分类，回车确认、Esc 取消；
  双击事项可编辑备注、截止日期、标签。
- **完成**：勾选左侧方框，事项进入「已完成」页签（可取消勾选恢复待办）。
- **已完成**：勾选后进入已完成页签，可取消勾选恢复待办，或彻底删除。
- **分类与颜色**：事项可归入分类，标题按分类颜色显示。默认分类：长期事项（紫）、
  短期事项（红）、查资料（蓝）、工作（橙）、生活（绿）。添加时在底部选分类，
  双击事项可改；「设置 → 事项分类」可增删分类、改名称和颜色。
- **透明度**：便签最下面的滑杆只调背景和无关控件的透明度，事项标题与分类文字
  始终不透明——拉到最左就只剩事项浮在桌面上；悬停和添加都不改变透明度。
- **字号**：设置里可调事项字号（11–22px），标题与类别一起缩放。
- **窗口**：拖标题栏移动，拖近屏幕边缘自动吸附；四边和四角都可拉伸改大小；
  「置顶」按钮让它始终在最前面；关窗口只是收进系统托盘（双击托盘图标重开，
  托盘右键可退出）。右键标题栏 / 托盘图标有：置顶、嵌入桌面层（实验）、
  锁定位置、贴到屏幕顶部 / 左侧 / 右侧、设置、检查更新。
- **嵌入桌面层（实验）**：把窗口嵌到壁纸层，像桌面小部件一样不遮挡其他窗口。
  依赖 Windows 窗口层级实现，大版本更新后可能失效；失效时自动回退普通窗口，
  不影响数据。默认关闭，在设置或右键菜单里打开。
- **外观**：浅色（便签纸）/ 深色主题，背景颜色可自选（可恢复主题默认），
  不透明度可调，开机自启可选。都在「设置 → 外观与窗口」。
- **数据**：事项和配置存在 `%APPDATA%\DeskSticky\`（`tasks.json` / `config.json`），
  原子写入并保留 `.bak` 备份；设置里可导出 / 导入 JSON、打开数据文件夹。
  删掉该文件夹即完全清除数据。

## AI 接口（预留，已可直接用）

默认按 **DeepSeek** 的 OpenAI 兼容格式预填，任何 OpenAI 兼容服务
（通义、Kimi、本地 Ollama 等）改地址和模型名即可。

1. 打开「设置 → AI 接口」，勾选「启用 AI 功能」。
2. 填接口地址（默认 `https://api.deepseek.com`）、你账号可用的**模型名**、API Key，
   点「测试连接」确认。
3. 在同一设置页用 **AI 拆解选中事项**（拆成子事项勾选加入待办）
   和 **AI 今日建议**（根据待办给今日安排）。

- 不想联网时勾「离线演示模式」，返回示例结果，方便先看效果。
- API Key 明文存在本地 `config.json`；更推荐设环境变量 `DESKSTICKY_AI_KEY`，
  程序会优先读它，配置文件里就不用写 key。
- AI 只在你点按钮时联网，平时不发送任何数据。

## 检查更新（预留）

在「设置 → 数据与更新」填一个返回如下 JSON 的地址，右键菜单「检查更新」即生效：

```json
{"version": "0.2.0", "notes": "更新说明", "download_url": "https://example.com/DeskSticky.exe"}
```

不填则不联网检查。

## 项目结构（方便维护）

```
main.pyw                  入口（双击运行 / 打包入口）
run.bat / build_exe.bat   一键启动 / 一键打包 exe
src/desksticky/
  __init__.py             版本号唯一出处
  models.py               事项数据模型与状态流转（待办/完成）
  storage.py              JSON 存取、导入导出、数据格式迁移入口
  config.py               配置（外观、窗口、AI 设置）与数据目录
  platform_win.py         Windows 专属：开机自启、嵌入桌面层
  updater.py              检查更新
  ai/
    base.py               AI 抽象接口 + 离线演示实现
    openai_compatible.py  OpenAI 兼容接口实现（标准库 urllib，无额外依赖）
    service.py            AI 业务：拆解、建议、提示词、结果解析
  ui/
    main_window.py        主窗口、托盘、拖动/吸附、页签
    task_item.py          列表里的一行事项
    dialogs.py            编辑事项 / 设置 / AI 结果弹窗
    styles.py             主题配色（QSS）
    worker.py             后台线程（AI 请求不卡界面）
tests/test_core.py        核心逻辑测试（不依赖界面）
```

分层原则：界面只调 `TaskStore` 和 `AIService`；换存储（SQLite）只改 `storage.py`，
接新 AI 厂商只在 `ai/` 里加一个实现并在 `service.make_provider()` 注册，
改配色只改 `ui/styles.py`。

## 快速迭代（免反复解压）

两种方式，任选其一：

1. **本机改代码 + 热重载**：双击 `run_dev.bat` 启动，之后用本机 Claude Code /
   Codex 直接改这个文件夹的源码，保存后程序自动重启加载新代码。
2. **Git 更新**：把项目放进 GitHub 仓库后，本机 `git clone` 一份，
   以后双击 `update.bat` 即 `git pull` 拉最新代码并启动（先从托盘退出旧便签）。

覆盖升级时把新 zip 解压覆盖旧文件夹即可：`.venv` 和数据
（`%APPDATA%\DeskSticky`）都不受影响，不用重装依赖。

## 开发与测试

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

改完代码双击 `run.bat` 即可看效果；发新版时改 `src/desksticky/__init__.py`
里的 `__version__`，并在 `CHANGELOG.md` 记一笔，再跑 `build_exe.bat`。

数据格式升级：`storage.py` 的 `_migrate()` 是迁移入口，改格式时把
`SCHEMA_VERSION` +1 并在那里写旧→新转换，旧数据会自动升级。
