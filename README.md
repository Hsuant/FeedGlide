[![FeedGlide · 一页读遍友链。点击观看 16 秒操作演示](docs/media/cover.jpg)](docs/media/tour.mp4?raw=true)

<p align="center">
  <a href="docs/media/tour.mp4?raw=true"><strong>▶ 演示 16 秒</strong></a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#部署到-vercel">部署到 Vercel</a> ·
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

**GitHub Actions 在默认分支（通常是 `main`）运行，Vercel 从 `page` 分支发布。** 保持 GitHub 默认分支不变。每次发布都会覆盖 `page`，请在默认分支修改配置和页面。

1. [Fork 本仓库](https://github.com/Hsuant/FeedGlide/fork)。工作流默认跟随当前所有者名下 FriendLinks 的公开配置。例如 `alice/FeedGlide` 会从 `alice/FriendLinks` 的 `config.yml` 获取 CDN 仓库。使用其他地址时请先[配置友链来源](#友链抓取)。博客首页、页面标题和申请入口可通过[页面配置](#页面配置)调整。
2. 在自己的仓库启用 **Actions**，选择 **FeedGlide → Run workflow**。选中默认分支。首次体验保持邮件订阅关闭，**不要勾选** `initialize_subscriptions`，直接点击面板底部的 **Run workflow**。
3. 等待 **publish** 任务成功，回到 **Code** 切换到 `page`，确认根目录有 `index.html`、`all.json` 和 `errors.json`。此后工作流每 4 小时运行一次。

![GitHub Actions 中选择 FeedGlide，在 main 分支运行，不勾选订阅初始化](docs/media/deploy-actions.png)

使用 [FriendLinks](https://github.com/Hsuant/FriendLinks) 时请先发布 `active.json`。独立部署也可以提供自己的 v1 名单或旧版 `friends` 数据。默认关闭合并。合法空名单显示「暂无文章」。名单请求失败或格式有误时保留上次成功发布的页面。

### 部署到 Vercel

#### 1. 导入已有仓库

打开 [Vercel 新建项目](https://vercel.com/new)，在 **Import Git Repository** 中找到刚才生成 `page` 的仓库，点击 **Import**。已有项目可在 **Settings → Git → Connected Git Repository** 核对仓库所有者和名称，避免连到没有 `page` 的副本。

选择 **Framework Preset → Other**，**Root Directory** 保持仓库根目录，构建、输出目录和安装命令都保留默认值。点击 **Deploy** 创建项目。如果已选了 Python，在 **Settings → Build and Deployment** 中改为 **Other** 并保存。

![Vercel 构建设置中选择 Other，保留默认的构建、输出目录和安装命令](docs/media/deploy-framework.png)

#### 2. 设置生产分支

进入 **Settings → Environments → Production**，在 **Branch Tracking** 中填入 `page`，点击 **Save**。请勿将源码分支或 `state/` 目录作为公开站点。

![从 Environments 打开 Production，将 Branch Tracking 设为 page 并保存](docs/media/deploy-branch.png)

#### 3. 发布并验证

在 GitHub 默认分支再运行一次 **FeedGlide**，新提交推送到 `page` 后会触发 Vercel 部署。也可以在 Vercel 的 **Deployments → … → Create Deployment** 中输入 `page`，直接部署已有的静态文件。

在 **Deployments** 中确认同一条记录显示 **Ready**、**Production** 和 **`page`**。打开生产域名，检查首页能否加载文章、`/all.json` 和 `/errors.json` 能否返回 JSON。邮件由 GitHub Actions 发送，Vercel 无需配置 SMTP 凭据。

![Vercel 部署记录中核对 Ready、Production 和 page](docs/media/deploy-ready.png)

**绑定自定义域名（可选）**　在 **Settings → Domains → Add Existing** 添加子域名（如 `circle.example.com`），选择 **Production**。在 DNS 服务商处为该子域名添加 Vercel 显示的 CNAME 记录，验证通过后用 HTTPS 访问。详见 [Vercel 域名配置](https://vercel.com/docs/domains/working-with-domains/add-a-domain)。

<details>
<summary>找不到 page 分支，或首页出现 404、500 怎么办？</summary>

- **找不到 `page`**　先检查 **FeedGlide → publish** 是否成功，再确认 Vercel 连接的是运行该工作流的仓库。不要手动创建空分支。
- **首页 404 或 `500 FUNCTION_INVOCATION_FAILED`**　核对当前生产部署的来源分支、构建预设和根目录。改为 `page`、`Other` 和仓库根目录后，从 `page` 创建新部署。重新部署旧的 `main` 提交仍会使用源码。

</details>

### 页面配置

使用 FriendLinks 时，在上游的 `config.yml` 维护 `site` 即可。抓取任务默认尝试读取 `active.json` 同目录的 `site.json`，从中获取站名、导航地址和申请仓库。只有以 `/active.json` 结尾的清单地址会自动推导该文件。抓取成功后将页面所需信息写入 `state/site.json`，静态发布和自部署首页都使用本地文件，访客无需请求上游。

**独立部署**可设置 `SITE_SOURCE_URL=off`。没有站点文件、读取失败或字段无效时，仍会抓取文章。以下变量优先于共享值。在本仓库的 **Settings → Secrets and variables → Actions → Variables** 中按需填写下表。变量只需填在使用它的仓库中，修改后重新运行 FeedGlide 即可更新页面。

| 变量 | 默认行为 | 示例 |
| --- | --- | --- |
| `SITE_SOURCE_URL` | 可选的公开站点 JSON 地址，填 `off` 关闭 | `https://example.org/site.json` |
| `FRIEND_LINKS_REPO` | 设置上游配置仓库并覆盖申请入口，未设置时从 `<当前所有者>/FriendLinks` 获取配置，申请入口优先使用 `issues_repo` | `my-org/blog-links` |
| `BLOG_URL` | 默认使用 `link`，缺失时隐藏博客入口。也可覆盖邮件订阅的站长博客地址 | `https://example.org/blog/` |
| `LINKS_URL` | 默认使用 `links`。缺失或本地覆盖为其他博客时，在首页地址后追加 `links/`，没有地址则隐藏 | `https://example.org/friends/` |
| `CIRCLE_TITLE` | 默认使用「站名 的朋友圈」，缺少 `title` 时使用仓库所有者 | `小站的朋友圈` |

这些值会出现在公开页面，请使用公开地址。项目链接与抓取请求的 User-Agent 自动使用当前仓库地址。自建服务器可设置同名环境变量，并用 `GITHUB_REPOSITORY=alice/my-circle` 提供本地仓库信息。无法推断目标的入口会隐藏。

### 在本地运行

本地可设置 `FRIEND_LINKS_REPO` 跟随上游，或用 `CDN_REPO`、`CDN_SOURCE_URL` 固定来源，也可在 [conf.yaml](conf.yaml) 中填写 `spider_settings.json_url`。在仓库根目录使用 Python 3.12 执行以下命令。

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

与 FriendLinks 同账号部署时，只需在上游的 `config.yml` 设置 `cdn.repo`。例如填入 `my-org/blog-assets`，FeedGlide 就会读取该仓库的 `main/links/active.json` 和同目录的 `site.json`。上游改名或跨账号时，在 **Settings → Secrets and variables → Actions → Variables** 设置 `FRIEND_LINKS_REPO` 指定上游仓库。

按以下顺序使用第一个非空值。

1. 本仓库的 `CDN_SOURCE_URL`，填写完整的公开清单地址，例如 `https://example.org/links/active.json`。
2. 本仓库的 `CDN_REPO`，填写 `owner/repo`。该变量现在优先于 `spider_settings.json_url`。
3. [conf.yaml](conf.yaml) 中的 `spider_settings.json_url`。
4. 本次工作流的 `cdn_repo` 输入。FriendLinks 联动时传入实际发布仓库，手动运行时可留空。
5. 上游默认分支的公开 `config.yml` 中的 `cdn.repo`。未配置或文件返回 404 时使用上游所有者名下的 `CDN` 仓库。

**自动跟随**时清空前三项。定时运行和未填写输入的手动运行无法读取上游的 Actions Variables，请把长期地址写入 FriendLinks 的 `config.yml`。上游请求超时或配置无效时本轮停止发布，保留已有页面。`--check` 仅做离线校验，实际运行时才读取远程配置。

**独立部署**时设置前三项之一即可跳过上游查询。`SITE_SOURCE_URL=off` 只关闭本站信息读取。

| 选项 | 示例配置 | 用途 |
| --- | --- | --- |
| `spider_settings.enable` | `true` | 启用友链抓取。关闭后仍可单独运行邮件订阅。 |
| `spider_settings.json_url` | `""` | 留空使用仓库配置，或填写[友链名单](docs/guide.md#友链来源)的完整 URL。 |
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
| `rss_subscribe.your_blog_url` | 按 `BLOG_URL`、此字段、共享 `link` 的顺序选择。使用共享博客时优先读 `rss`。邮件主题依次使用 `website_info.title`、共享 `title`、朋友圈。 |
| `rss_subscribe.email_template` | 默认使用 [HTML 模板](notify/template.html)，留空发送纯文本。 |
| `smtp.server`、`smtp.port`、`smtp.use_tls` | 示例使用 `smtp.gmail.com`、`587` 和 STARTTLS。请按邮件服务商要求填写。 |

独立启用订阅时请填写本地博客地址。若依赖共享地址但本轮未能获取，暂停本轮发信并报告错误，已生成的朋友圈仍可发布。

发件地址 `SMTP_EMAIL` 和授权凭据 `SMTP_PWD` 通过 Actions Secrets 或环境变量提供，请勿写进仓库。Actions 自动使用当前仓库。自部署时订阅仓库依次取 `FCL_REPO`、`GITHUB_REPOSITORY` 和 `rss_subscribe` 下的 `github_username` 与 `github_repo`。

**页面与嵌入**　[首页模板](static/index.html) 在发布时和本地服务中使用同一套配置渲染。嵌入博客时，用 `private_api_url` 指向部署地址，`page_turning_number` 设置每页文章数，详见[嵌入示例](docs/guide.md#部署到你的页面)。

## 问题与贡献

- **报告故障**　先查阅[运行报告](docs/guide.md#运行报告)和[已有问题](https://github.com/Hsuant/FeedGlide/issues)。若仍无法解决，请[提交 Issue](https://github.com/Hsuant/FeedGlide/issues/new)，附上部署方式、复现步骤、预期与实际结果，以及隐去邮箱和凭据的日志。
- **建议功能**　说明你想完成的操作和遇到的限制。涉及较大改动时，欢迎先在 Issue 中讨论方案。
- **贡献代码或文档**　Fork 后创建分支，参考[模块分工](docs/guide.md#数据流与模块边界)修改相关文件。修复缺陷时补充复现测试，运行[本地回归](docs/guide.md#本地回归)，再[发起 Pull Request](https://github.com/Hsuant/FeedGlide/compare)。请说明改动和验证结果，界面变更可附前后截图。

申请友链时，请使用对应站点页脚的「申请友链」入口。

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
