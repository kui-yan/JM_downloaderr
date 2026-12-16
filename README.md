# JM Downloader

基于 [jmcomic](https://github.com/hect0x7/JMComic-Crawler-Python) 的本子下载 / 仓库 / 阅读器桌面应用（Python + PySide6）。

## 功能

| 页面 | 说明 |
| --- | --- |
| 仓库（首页） | 以「本子第一页」为封面、文件夹名为名字展示所有已下载的本子；点击进入详情页 |
| 详情页 | 显示封面、车牌号、名字。仓库里的本子提供「开始阅读」；搜索页进来的本子提供「下载」 |
| 阅读页 | 全部页面纵向连续排列、平滑滚动；右上角固定一个书签状的半透明框显示当前页码（页面底端高过书签即算上一页） |
| 搜索 | 不连接官网搜索，只按车牌号查询：第一次查询时通过下载逻辑获取本子名并下载第一页作为封面缓存，之后直接使用缓存；支持展开查看搜索记录 |
| 设置 | 导出漫画架（名单 + 车牌号）、导出本子（.7z）、清除缓存、修改下载位置（已下载的本子会一起移动）、从下载目录重建仓库、清空仓库 |
| 换电脑 / 搬动项目 | 下载位置默认是项目文件夹里的 `downloads`（相对路径），每个本子文件夹自带 `album.json`；把下载目录拷走后点「从下载目录重建仓库」即可恢复 |

> 仓库页里没有车牌号、手动放进下载目录的文件夹会显示为「本地」本子，同样可以阅读、导出。

## 分支说明

| 分支 | 内容 |
| --- | --- |
| `master` | 桌面版（Python + PySide6） |
| `android` | 桌面版 + 安卓版（`android/` 目录，Kotlin + Jetpack Compose），见 `android/README.md` |

两个版本用分支隔离：桌面版的改动提交到 `master`，安卓版的改动提交到 `android`，互不影响。
接下来要做的事情记录在 [TODO.md](TODO.md)。

## 安装与运行

```bash
# 1. 创建并激活虚拟环境（已带 .venv 的可跳过）
python -m venv .venv
.venv\Scripts\activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动
python main.py
```

命令行（不开界面）：

```bash
python -m jm_downloader.cli download JM1493634     # 下载
python -m jm_downloader.cli list                   # 列出仓库
```

## 目录结构

```
JM_downloader/
├── main.py                  # 图形界面入口
├── option.yml               # jmcomic 配置（首次运行自动生成，可手动修改）
├── requirements.txt
├── jm_downloader/
│   ├── paths.py             # 路径管理（兼容 PyInstaller 打包）
│   ├── option_template.py   # option.yml 模板
│   ├── cli.py               # 命令行
│   ├── core/                # 业务逻辑（不依赖界面）
│   │   ├── jm.py            #   jmcomic 封装：查询、下载第一页、整本下载（进度/取消/自动重试）
│   │   ├── library.py       #   仓库数据库（SQLite）
│   │   ├── search_cache.py  #   搜索缓存（车牌号 → 名字 + 封面）
│   │   ├── settings.py      #   settings.json 与 option.yml 读写
│   │   ├── files.py         #   页面枚举与自然排序、缩略图
│   │   ├── storage.py       #   迁移下载目录、清除缓存
│   │   └── exporter.py     #   导出漫画架 / 导出 7z
│   └── gui/
│       ├── app.py           # QApplication 启动、日志
│       ├── main_window.py   # 主窗口与导航
│       ├── download_manager.py
│       ├── theme.py / icons.py
│       ├── widgets/         #   封面网格、流式布局、轻提示
│       └── pages/           #   仓库页、搜索页、详情页、阅读页、设置页
├── downloads/               # 默认下载位置（自动生成，可在设置里修改）
├── tools/
│   ├── core_tests.py        # 业务逻辑测试（全部使用临时目录，不碰真实仓库）
│   ├── gui_smoke_test.py    # 界面冒烟测试（临时数据下自动进入各页面并截图到 tools/shots）
│   └── build.py             # PyInstaller 打包（自动保留 dist 里的 data/ 和 option.yml）
├── TODO.md                  # 接下来要做的事情
└── data/                    # 运行时数据（自动生成）：library.db、covers/、cache/、logs/
```

## 下载目录结构

`option.yml` 中的 `dir_rule.rule` 为 `Bd / Aname / Pchapter`（`Pchapter` 是本软件注册给 jmcomic 的自定义字段）：

- 单章本子：`下载位置/本子名字/00001.png …`
- 多章本子：`下载位置/本子名字/第N话 章节名/00001.png …`

这样一本本子的所有内容都在同一个文件夹里，仓库页显示的「名字」就是这个文件夹名。
单章本子的结构与原来的 `Bd_Ptitle` 规则完全一致；多章本子原来会散成多个平级文件夹，现在统一收纳。

每个本子文件夹里还会有一份 `album.json`（车牌号、标题、章节结构）。阅读时会忽略它，
它的作用是让文件夹「自带信息」：换电脑、重装、把下载目录拷到手机后，不用重新下载就能把仓库恢复回来。

### 下载位置

`option.yml` 里的 `dir_rule.base_dir` 支持三种写法：

- 相对路径（默认 `downloads`）：相对软件所在的目录，整个文件夹搬走或拷到别的电脑都有效
- 绝对路径：例如 `E:/download/Comic`
- 环境变量：例如 `${JM_DIR}/下载文件夹/`

在「设置 → 修改下载位置」里切换时，已下载的本子文件夹会一起搬过去。

### 从下载目录重建仓库

- 设置 → 仓库 → **从下载目录重建仓库**：把下载目录里的每个一级文件夹登记回仓库
  （优先读取文件夹里的 `album.json`；没有的按文件夹名记为「本地」本子；空文件夹自动跳过）。
- 仓库页为空时，中间的「从下载目录恢复」按钮做的是同一件事。
- **清空仓库**只删除仓库记录，不删除任何文件。

图片文件名可能是 `00001.png`（补零）也可能是 `1.png`（不补零），阅读页按「自然排序」读取，顺序不会出错。

## 搜索缓存

搜索页第一次查询某个车牌号时会联网获取本子名并下载第一页图片，保存到 `data/cache/search/`；
再查询同一车牌号时直接使用缓存。「设置 → 清除缓存」只删除这里的内容，不影响已下载的本子。

## 导出

- **导出漫画架**：导出本子名单与车牌号（一一对应，不含封面），支持 JSON / CSV / TXT。
- **导出本子**：每个本子打包成一个独立的 `.7z` 文件，可全部导出或自选；可选「仅打包」（快）或「LZMA2 压缩」（慢，体积略小）。

## 打包成 exe

```bash
.venv\Scripts\python.exe tools\build.py
```

产物位于 `dist\JMDownloader\JMDownloader.exe`，`option.yml` 与 `data\` 位于 exe 同级目录。

> exe 的仓库记录、封面、设置都在 `dist\JMDownloader\data\` 里，下载位置记录在同目录的 `option.yml`。
> 重新打包时脚本会自动把这两样备份再恢复，所以更新 exe 不会丢仓库；但**删除整个 `dist` 文件夹会丢**，
> 想彻底换位置请先备份 `data\` 和 `option.yml`。

## 测试

```bash
.venv\Scripts\python.exe tools\core_tests.py
.venv\Scripts\python.exe tools\gui_smoke_test.py
```

## 常见问题

- **查询 / 下载失败**：多为网络问题或域名失效。可在 `option.yml` 的 `client.domain.api` 里调整域名顺序（把可用域名放最前面）。下载过程中个别图片失败会自动重试，仍失败时重新点击下载即可续传（已下载的图片不会重复下载）。
- **日志**：`data/logs/app.log`。

## AI 声明

本项目在开发过程中使用了 AI 辅助：

- 桌面版（Python + PySide6）的核心逻辑、图形界面、测试与打包脚本由 AI 编程助手（WorkBuddy）协作编写。
  其中 `album.json` 元数据、相对路径下载目录、从下载目录重建仓库等改动最初由另一个 AI（DeepSeek）提出，
  经审查、补充测试并完善后合入。
- 安卓版（`android/`，Kotlin + Jetpack Compose）由 AI 协作完成。
- 项目依赖的开源库（[jmcomic](https://github.com/hect0x7/JMComic-Crawler-Python)、PySide6、OkHttp、Jetpack Compose 等）版权归各自作者所有。

AI 生成的代码已通过项目内的测试，但不对其正确性与稳定性作任何担保，请自行评估后使用。
