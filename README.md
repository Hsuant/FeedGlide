[![FeedGlide · 一页读遍友链。点击观看 16 秒操作演示](docs/media/cover.jpg)](docs/media/tour.mp4?raw=true)

<p align="center">
  <a href="docs/media/tour.mp4?raw=true"><strong>▶ 演示 16 秒</strong></a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="docs/guide.md">使用指南</a><br>
  <a href="#配置选项">配置选项</a> ·
  <a href="#问题与贡献">问题与贡献</a> ·
  <a href="#star-增长曲线">Star 增长曲线</a>
</p>

# FeedGlide

朋友们最近写了什么？**FeedGlide** 把友链博客的 RSS 和 Atom 更新汇成一页。按时间浏览，点开标题就能回到朋友的博客，读完那篇文章。

用 GitHub Actions 定时更新，静态托管即可上线。也可以把文章列表嵌入现有博客，或用 Python 自部署。无需数据库，前端无需构建。

## 从一篇文章出发

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/media/search.jpg" alt="搜索博客，筛出不同作者写的相关文章" width="100%">
      <br><strong>找到那篇文章</strong><br>输入标题片段或作者名，就能搜索所有已加载的文章。
    </td>
    <td width="50%" valign="top">
      <img src="docs/media/author.jpg" alt="点击山海之间，展开同一博客最近发布的四篇文章" width="100%">
      <br><strong>顺着作者读下去</strong><br>点一下作者名，就能看到这个站点最近的四篇文章。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/media/random.jpg" alt="随机抽到一篇关于秋天看海的文章" width="100%">
      <br><strong>偶遇一篇旧文</strong><br>点「换一篇」，从已收录的文章里随机挑一篇。
    </td>
    <td width="50%" valign="top">
      <img src="docs/media/night.jpg" alt="深色模式下的夜景和文章列表" width="100%">
      <br><strong>从白天读到夜里</strong><br>页面跟随系统明暗主题，也会记住你手动选择的模式。
    </td>
  </tr>
</table>

<sub>图片和视频取自示例站「Hsuant 的朋友圈」。演示文章为虚构内容，不代表实际友链名单。</sub>

## 快速开始

### 用 GitHub Actions 发布

1. Fork 本仓库，在 [conf.yaml](conf.yaml) 中将 `spider_settings.json_url` 指向[你的友链名单](docs/guide.md#友链来源)。在 [static/index.html](static/index.html) 修改站名、导航和申请链接。
2. 启用 Actions，在默认分支手动运行 **FeedGlide**。首次体验保持邮件订阅关闭，无需设置 SMTP 凭据或勾选订阅初始化。
3. 首次抓取成功后，在静态托管平台选择 **`page` 分支**。此后工作流每 4 小时运行一次。请勿将源码根目录或 `state/` 作为公开站点。

示例读取 [FriendLinks](https://github.com/Hsuant/FriendLinks) 发布的 [active.json](https://raw.githubusercontent.com/Hsuant/CDN/main/links/active.json)，默认关闭合并。合法空名单显示「暂无文章」。名单请求失败或格式有误时保留上次成功发布的页面。

### 在本地运行

在仓库根目录使用 Python 3.12 执行以下命令。

```bash
python -m pip install -r requirements.txt -r deploy/requirements.txt
python run.py --check
python run.py
python server.py
```

打开 [本地首页](http://127.0.0.1:1223/)。`--check` 仅校验配置，下一条命令才会联网抓取。要在本地持续更新，请定时运行 `python run.py`。详见[自部署 API](docs/guide.md#自部署) 和[状态文件说明](docs/guide.md#跨轮状态)。

## 配置选项

编辑 [conf.yaml](conf.yaml) 后运行 `python run.py --check`。它只检查配置，不联网抓取或发送邮件。

### 友链抓取

| 选项 | 示例配置 | 用途 |
| --- | --- | --- |
| `spider_settings.enable` | `true` | 启用友链抓取。关闭后仍可单独运行邮件订阅。 |
| `spider_settings.json_url` | [active.json](https://raw.githubusercontent.com/Hsuant/CDN/main/links/active.json) | 指向你发布的[友链名单](docs/guide.md#友链来源)。 |
| `spider_settings.article_count` | `15` | 每个站点最多保留的文章数，填写非负整数。 |
| `spider_settings.merge_result.enable` | `false` | 开启后还需填写同组的 `merge_json_url`。远端数据可能包含名单外文章。 |
| `specific_RSS` | 可选列表 | 自动发现失败时，用 `site` 和 `url` 指定博客主页及其订阅源。 |

下面的示例为一个博客指定 RSS 地址。已有 `specific_RSS` 时，只需追加列表项。

```yaml
specific_RSS:
  - site: "https://example.org/blog/"
    url: "https://example.org/updates.xml"
```

### 邮件订阅

[订阅](docs/guide.md#邮箱订阅与升级)默认关闭。启用后推送**站长博客**的新文章，收件人需要先确认邮箱。公开仓库的订阅 Issue 标题会公开申请人的邮箱。

| 选项 | 说明 |
| --- | --- |
| `rss_subscribe.enable` | 默认 `false`。首次启用或从旧版升级，请先阅读[登记表初始化步骤](docs/guide.md#github-actions)。 |
| `rss_subscribe.your_blog_url` | 填写站长博客地址。邮件主题中的站名取自同组的 `website_info.title`。 |
| `rss_subscribe.email_template` | 默认使用 [HTML 模板](notify/template.html)，留空发送纯文本。 |
| `smtp.server`、`smtp.port`、`smtp.use_tls` | 示例使用 `smtp.gmail.com`、`587` 和 STARTTLS。请按邮件服务商要求填写。 |

发件地址 `SMTP_EMAIL` 和授权凭据 `SMTP_PWD` 通过 Actions Secrets 或环境变量提供，请勿写进仓库。Actions 自动使用当前仓库。自部署时用 `FCL_REPO=用户名/仓库名` 指定订阅仓库，它优先于 `rss_subscribe` 下的 `github_username` 和 `github_repo`。

**页面与嵌入**　[独立首页](static/index.html) 可修改站名、图标和导航。嵌入博客时，用 `private_api_url` 指向部署地址，`page_turning_number` 设置每页文章数，详见[嵌入示例](docs/guide.md#部署到你的页面)。

## 问题与贡献

- **报告故障**　先查阅[运行报告](docs/guide.md#运行报告)和[已有问题](https://github.com/Hsuant/FeedGlide/issues)。若仍无法解决，请[提交 Issue](https://github.com/Hsuant/FeedGlide/issues/new)，附上部署方式、复现步骤、预期与实际结果，以及隐去邮箱和凭据的日志。
- **建议功能**　说明你想完成的操作和遇到的限制。涉及较大改动时，欢迎先在 Issue 中讨论方案。
- **贡献代码或文档**　Fork 后创建分支，参考[模块分工](docs/guide.md#数据流与模块边界)修改相关文件。修复缺陷时补充复现测试，运行[本地回归](docs/guide.md#本地回归)，再[发起 Pull Request](https://github.com/Hsuant/FeedGlide/compare)。请说明改动和验证结果，界面变更可附前后截图。

示例站的友链申请请前往 [Hsuant/FriendLinks](https://github.com/Hsuant/FriendLinks/issues/new/choose)。

## Star 增长曲线

<a href="https://www.star-history.com/#Hsuant/FeedGlide&amp;Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Hsuant/FeedGlide&amp;type=Date&amp;theme=dark">
    <img src="https://api.star-history.com/svg?repos=Hsuant/FeedGlide&amp;type=Date" alt="FeedGlide 在 GitHub 上的 Star 数随时间变化" width="100%">
  </picture>
</a>

<sub>数据来自 [Star History](https://www.star-history.com/)。图表按日期展示 [Hsuant/FeedGlide](https://github.com/Hsuant/FeedGlide) 的公开 Star 记录。</sub>

## 许可证

代码以 [MIT 许可证](LICENSE) 发布。再分发时请保留原版权声明与许可文本。
