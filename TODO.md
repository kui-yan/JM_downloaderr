# TODO — 接下来要做的事

> 记录时间：2026-12-13。已完成的部分见 [README.md](README.md)，这里只列**还没做**或**需要验证**的事项。
> 按优先级排列；每项标注所属分支（桌面 = `master`，安卓 = `android`）。

## 一、已完成（本次）

| 项目 | 分支 | 说明 |
| --- | --- | --- |
| 桌面版 album.json 元数据 | master | 下载完成后在本子文件夹写入 `album.json`，换设备可凭文件夹重建仓库 |
| 从下载目录重建仓库 / 清空仓库 | master | 设置页 + 仓库页空状态入口；后台执行不卡界面；清空只删记录不删文件 |
| 下载位置相对路径 | master | 默认 `downloads`（相对软件目录），项目外目录仍存绝对路径 |
| 本地本子 | master | 手动放进下载目录、没有车牌号的文件夹记为「本地」本子 |
| 打包保护 dist 数据 | master | `tools/build.py` 构建前自动备份并恢复 `data\` 和 `option.yml` |
| 安卓版完整实现 | android | Kotlin + Compose，仓库 / 搜索 / 详情 / 阅读 / 设置 / 前台服务下载 / 7z 导出 |
| 安卓版 album.json + 重建仓库 | android | 与桌面版同一套格式和目录结构，电脑与手机互相拷贝可直接重建 |
| 安卓 upsert 崩溃修复 | android | 重复登记同一本子时 UNIQUE 约束异常 → `CONFLICT_IGNORE` + `UPDATE` |
| 桌面 exe 重新打包 | — | `dist\JMDownloader\JMDownloader.exe`，用户 5 本书的仓库已完整保留 |

## 二、需要你手动验证（我无法在电脑上完成）

- [ ] **安卓真机重新测试单章本子**（2026-12-13 修复）：安装新 APK 后，搜索 JM1479156 或 JM1492927 下载，
      确认显示的页数大于 0（应为 24 页 / 59 页）、有封面、可以「开始阅读」。
      旧版本里这两本会入库成「0 页 / 无封面 / 找不到文件夹」，需要先「移出仓库」或「清空仓库」再重新下载。
- [ ] **安卓真机安装测试**：把 `android\app\build\outputs\apk\release\app-release.apk` 传到手机安装
      （需在系统设置里允许「安装未知来源应用」）。首次打开请授予「所有文件访问权限」和通知权限。
- [ ] **安卓下载流程**：搜索一个车牌号 → 下载 → 确认图片完整、能阅读、进度通知正常。
- [ ] **安卓「修改位置」**：切换下载目录后，确认已下载的本子文件夹一起搬过去。
- [ ] **电脑 ↔ 手机互相拷贝**：把电脑下载目录里的一个本子文件夹拷到手机下载目录，
      在手机上点「从下载目录重建仓库」，确认车牌号、章节、封面都正确恢复；反向同理。
- [ ] **新版桌面 exe**：打开 `dist\JMDownloader\JMDownloader.exe`，确认仓库里 5 本书都在、能阅读；
      在设置页点一次「从下载目录重建仓库」，确认数量正确且不产生重复。

## 三、已知问题 / 待改进

### 桌面版（master）
- [ ] **`album.json` 的回填**：现有 5 本书是在加入 `album.json` 功能之前下载的，文件夹里还没有这个文件。
      在设置页点一次「从下载目录重建仓库」即可为它们补写（同时会刷新仓库记录）。
- [ ] **下载位置默认值变更**：源码运行时默认目录从 `E:/download/Comic` 改为项目内 `downloads`。
      打包版 `dist\JMDownloader\option.yml` 里仍是 `E:/download/Comic`，**不受影响**；
      但若用 `python main.py` 从源码运行，新下载会落到项目目录的 `downloads\`，与 exe 的数据不共用。
- [ ] **重建仓库的封面**：重建时用第一页重新生成封面缩略图，已有封面会被覆盖（视觉上一样，只是重新生成）。
- [ ] **exe 窗口图标**：任务栏图标已配置，但部分 Windows 版本下窗口左上角图标可能仍显示为默认，需真机确认。
- [ ] **CLI 与 GUI 数据共用**：`python -m jm_downloader.cli` 和 GUI 共用同一 `data\`，CLI 下载后 GUI 需刷新才显示（目前无自动刷新）。

### 安卓版（android）
- [ ] **正式签名**：当前 release 包使用调试签名。要上架或长期使用，需生成自己的 keystore 并写入
      `android\keystore.properties`（该文件已在 `.gitignore`，不会提交）。格式：
      ```
      storeFile=your.jks
      storePassword=...
      keyAlias=...
      keyPassword=...
      ```
- [ ] **`local.properties`**：由构建脚本自动生成（指向 `.toolchain\android-sdk`），已忽略不入库。
      换电脑需先运行 `python android\tools\setup_toolchain.py` 重建工具链。
- [ ] **「所有文件访问权限」被拒**：此时下载目录回退到应用专属目录
      （`Android\data\com.jmdownloader.app\files\JMDownloader`），卸载应用会一并删除。
      设置页有提示，但建议后续增加「导出到公共目录」的引导。
- [ ] **SD 卡 / 自定义路径**：`treeUriToPath` 只识别主存储和标准 SD 卡挂载点，部分机型
      （如采用分区存储的特殊路径）可能识别失败，会提示「无法识别这个位置」。
- [ ] **图片保存格式**：默认 PNG（与桌面版一致，体积大）。设置页可切 JPG；已有下载不会转换。
- [ ] **阅读器**：目前是纵向连续滚动，暂不支持横向翻页、双页模式、缩放手势精细调节。
- [ ] **搜索页**：只支持按车牌号查询（与桌面版一致），不支持官网关键词搜索。
- [ ] **下载并发**：`IMAGE_PARALLELISM = 4`、`CHAPTER_PARALLELISM = 4` 写死，弱网下可考虑做成可配置。

### 两端共同
- [ ] **重建仓库的 `album.json` 缺失字段容错**：目前只读 `id / title / chapters`，若将来扩展字段
      需同步两端（桌面 `jm_downloader/core/library.py`，安卓 `core/LibraryDb.kt`）。
- [ ] **本地本子 id 规则**：`local-<sha1(文件夹名)前12位>`，两端一致；重命名文件夹后重建会生成新 id（视为新的本子）。
- [ ] **代理 / 域名配置**：桌面版通过 `option.yml` 配置域名和代理；安卓版域名列在 `JmApi.kt` 里写死，
      后续可考虑做成应用内可配置。

## 四、构建与测试命令（备忘）

```bash
# 桌面版
.venv\Scripts\python.exe tools\core_tests.py        # 业务逻辑测试（临时目录，不碰真实仓库）
.venv\Scripts\python.exe tools/gui_smoke_test.py    # 界面冒烟测试 + 截图到 tools/shots
.venv\Scripts\python.exe tools/build.py             # 打包 exe（自动保留 dist 里的 data/ 和 option.yml）

# 安卓版
.venv\Scripts\python.exe android\tools\setup_toolchain.py   # 首次：下载便携 JDK17 / Android SDK / Gradle
.venv\Scripts\python.exe android\tools\build.py             # 构建 debug + release APK
.venv\Scripts\python.exe android\tools\build.py test        # 单元测试（27 项，含 Robolectric 截图；2 项联网测试默认跳过）
.venv\Scripts\python.exe android\tools\build.py --network-test   # 需要联网的接口测试
```

APK 输出：`android\app\build\outputs\apk\{debug,release}\app-*.apk`
截图输出：`android\app\build\screenshots\`
桌面 exe：`dist\JMDownloader\JMDownloader.exe`

## 五、分支约定

| 分支 | 内容 | 提交规则 |
| --- | --- | --- |
| `master` | 桌面版（Python + PySide6） | 只提交桌面相关改动 |
| `android` | 桌面版 + 安卓版（`android/`） | 安卓改动提交到这里；桌面改动先提交 master，再 `git merge master` 进来 |

当前提交：`master` = `5598fdd`，`android` = `e0de9e7`（已包含 master 的全部改动）。
