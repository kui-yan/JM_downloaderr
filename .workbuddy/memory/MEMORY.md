# JM Downloader 项目长期笔记

## 结构约定
- `jm_downloader/core/` 不依赖 Qt，可单独脚本测试；`jm_downloader/gui/` 界面层。
- 运行时数据全部在 `data/`（library.db、covers/、cache/search/、logs/、settings.json）；下载根目录写在 `option.yml` 的 `dir_rule.base_dir`。
- 测试：`tools/core_tests.py`（业务）、`tools/gui_smoke_test.py`（界面截图）；打包：`tools/build.py`。

## 关键决策
- 多章本子目录：`<下载位置>/<本子名>/第N话 章节名/`（dir_rule `Bd / Aname / Pchapter`，Pchapter 为自定义字段，见 core/jm.py）。
- 仓库显示名 = 本子文件夹名（用户要求）。
- 图片排序用自然排序（文件名可能是 00001.png 也可能是 1.png）。
- 搜索 = 按车牌号查询（不走官网搜索），缓存封面 + 本子名到 data/cache/search。
- 导出本子用 py7zr，默认仅打包（FILTER_COPY），可选 LZMA2。

## 环境
- `.venv`（Python 3.13）；pip 用清华源快。jmcomic 第一个域名失败时自动切换。
