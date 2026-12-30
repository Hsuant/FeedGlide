# FeedGlide 使用指南

[返回项目首页](../README.md) · [配置文件](../conf.yaml) · [部署](#配置与部署) · [嵌入博客](#部署到你的页面) · [测试](#本地回归)

## 数据流与模块边界

GitHub Actions 默认根据 [FriendLinks](https://github.com/Hsuant/FriendLinks) 的 `config.yml` 选择 CDN 仓库，读取 `main/links/active.json`。默认只读取已发布名单。添加、移除或调整分组均在上游完成。

| 环节 | 模块 | 职责 |
| --- | --- | --- |
| 调度与配置 | `run.py`、`circle/config.py` | 校验配置与环境变量，根据功能开关构建抓取和推送配置，再依次执行任务 |
| 名单与抓取 | `circle/crawl.py` | 将 v1 的 `content[].title/link/avatar` 或旧版 `friends` 三元组统一为站点列表，按站点并发抓取 |
| 订阅读取 | `circle/feeds.py` | `FeedReader` 读取 RSS 和 Atom，`FeedCache` 记录探测成功的地址 |
| 聚合与验证 | `circle/aggregate.py`、`circle/schema.py` | 合并、去重、排序，校验公开数据结构 |
| 文件发布 | `circle/storage.py` | 暂存两份快照，替换第二份失败时回滚第一份。运行状态按文件写入后替换 |
| 运行监控 | `circle/monitor.py` | `RunMonitor` 汇总抓取统计，记录本次执行结果 |
| 展示 | `server.py`、`main/` | API 提供快照，`fclite.js` 负责初始化和分页，`fclite/data.js` 负责请求与缓存，`fclite/view.js` 负责渲染和交互 |
| 邮件订阅 | `notify/members.py`、`notify/subscriptions.py`、`notify/sender.py` | 单独读取站长博客，按文章链接判重，从订阅 Issue 获取收件人并发送邮件 |

### 配置检查

在项目根目录运行 `python run.py --check` 可单独校验配置。检查不会访问网络、修改快照或发信。正常运行 `python run.py` 时也会先检查，失败会提示对应字段并以非零状态退出。

- `spider_settings.enable` 开启时，`article_count` 必须是非负整数。启用合并才需要填写 `merge_json_url`。特殊源 `specific_RSS` 可以省略或留空，建议按 `site` 指定站点。旧版 `name` 只在名单中名称唯一时生效，同一站点或名称只能配置一次。
- 开源配置默认只抓取友链，无需邮箱或密码。旧配置升级时删除 `email_push` 整段和 `smtp.email` 字段。
- 启用订阅时设置 `rss_subscribe.enable: true`，通过环境变量 `SMTP_EMAIL` 和 `SMTP_PWD` 提供发件人地址和凭据。仓库优先取 `FCL_REPO`（格式为 `owner/repo`），否则使用 YAML 中的用户名与仓库名。邮件模板路径相对于配置文件，留空使用纯文本。

### 运行报告

每轮任务在控制台和 GitHub Actions 任务摘要中显示结果，自部署可查看最新的 `state/run.json`。报告不发布到页面，不包含密码、邮箱或逐站原始响应。未启用抓取时不生成 `crawl` 统计。

| 字段 | 含义 |
| --- | --- |
| `status` | `success` 完成，`partial` 存在单站或可恢复的环节失败，`failed` 配置失败、抓取未能发布或单独运行的订阅任务失败，`skipped` 所有任务均已关闭 |
| `started_at` / `duration_seconds` | UTC 开始时间和本轮总耗时，单位为秒 |
| `stage` / `error` / `errors` / `warnings` | 首个失败阶段、原因、各任务的异常及可恢复警告，按需记录 |
| `crawl.sites` / `active` / `failed` / `success_percent` | 本机处理站点数、成功数、失败数及百分比。空名单的百分比为 `null`，合并远端数据不会改写本机成功率 |
| `crawl.feed_requests` / `cache_hits` | 友链订阅源请求次数和成功复用缓存地址的站点数，不计名单、合并和站长博客请求 |
| `crawl.articles` / `published` / `duration_seconds` | 本机按站点限量后的文章数、最终发布数和抓取至写入的耗时。发布未完成时发布数为 `null` |
| `crawl.failures` | 按失败站点的最后一次探测或处理原因计数，如 `timeout`、`http_404`、`invalid_feed`，对应名单见 `errors.json` |

### 输出规则

- 名单返回合法的空 `content` 时发布空结果，页面显示“暂无文章”，`/random` 返回 404。名单请求失败或结构错误时终止本次抓取，保留原文件。
- 部分站点失败时照常发布，失败名单写入 `errors.json`。非空名单全部失败且远端未能恢复时，保留两份旧快照，记录 `failed` 并以非零状态退出。合法空源计为活跃。订阅源损坏或存在条目却没有有效文章时，继续尝试其他候选地址。可解析的异常源保留有效文章并记录警告。文章时间转换为 UTC+8，缺失时尝试更新时间，仍未知则排在最后。
- 站点地址统一主机名大小写、默认端口和末尾斜杠，忽略查询参数和片段，重复站点保留第一条。每站按链接去重并取最新的 `article_count` 篇。全局按链接去重、排序后保留前 150 篇涉及的站点的全部入选文章，因此最终可能超过 150 篇。`article_num` 等于输出文章数，`friends_num` 等于 `active_num` 与 `error_num` 之和。

默认 `merge_result.enable: false`。手动开启时，`merge_json_url` 应提供 `all.json` 和 `errors.json`。只有两份数据均有效才合并，可能引入名单外文章。合法空名单始终跳过合并。

## 配置与部署

通过[页面配置](../README.md#页面配置)设置 `CIRCLE_TITLE`、`BLOG_URL`、`LINKS_URL` 和 `FRIEND_LINKS_REPO`。静态发布和 `server.py` 均渲染 [首页模板](../static/index.html)。默认取 FriendLinks 发布的 `site.json`。`SITE_SOURCE_URL=off` 可关闭共享，已有页面变量优先。订阅地址依次取 `BLOG_URL`、`rss_subscribe.your_blog_url` 和共享 `link`。邮件主题优先使用 `rss_subscribe.website_info.title`，留空时跟随共享站名。

### GitHub Actions

1. 检查 [conf.yaml](../conf.yaml) 中的友链数据源。若要启用邮件订阅，请先配置仓库 Actions Secrets `SMTP_EMAIL`、`SMTP_PWD`，确认 SMTP 服务器、博客地址和站点名称，再开启 `rss_subscribe.enable`。
2. 开启 Actions，邮件订阅另需开启 Issues。工作流 `FeedGlide` 每 4 小时运行一次。只有默认分支能执行生产抓取、发信和发布。工作流文件路径保留，以便继续恢复同一工作流的历史产物。
3. **首次启用订阅或旧版订阅升级**时，如果没有 `state/subscribers.json`，请在默认分支手动运行 `FeedGlide` 并勾选 `initialize_subscriptions`。已有登记表不会被覆盖。日常运行缺少登记表时会暂停发信并报告失败，优先恢复历史。只有确定需要重新确认所有邮箱时才重新初始化。
4. 在静态托管平台选择 `page` 为生产分支，检查首页、`/all.json`、`/errors.json` 与 `/main/fclite/data.js`。不要公开托管源码根目录或 `state/`。可参考 [Vercel](../README.md#部署到-vercel)、[Zeabur](../static/zeabur.png)、[Cloudflare Pages](../static/cloudflare.png) 的分支设置。

抓取任务仅需读取代码、Issue 和历史产物。独立发布任务只接收本轮验证通过的公开文件，保留对 `page` 分支的覆盖发布行为。工作流不再批量删除运行历史。回归测试由 `test.yml` 在代码推送、Pull Request 或手动运行时执行，不使用生产密钥。

### 友链来源

默认使用 FriendLinks v1 格式。兼容旧版 JSON，例如 `{"friends":[["小站","https://example.org/","https://example.org/avatar.png"]]}`。[来源优先级](../README.md#友链抓取) 从高到低依次为 `CDN_SOURCE_URL`、`CDN_REPO`、`spider_settings.json_url`、工作流输入 `cdn_repo`、FriendLinks 的 `cdn.repo` 和上游所有者的 `CDN` 仓库。特殊 RSS 地址可按站点设置，路径也参与匹配。

```yaml
specific_RSS:
  - site: "https://example.org/blog/"
    url: "https://example.org/custom.xml"
```

### 邮箱订阅与升级

未启用订阅时，工作流关闭新申请，不登记邮箱，原申请人仍可退订。启用后，**旧订阅和新申请都需要确认邮箱。** 只有已关闭且带 `subscribed` 标签的申请会进入验证。标签本身不授权文章推送。

1. 按[模板](../.github/ISSUE_TEMPLATE/邮箱订阅.md)新建 Issue，标题如 `[邮箱订阅]name@example.org`。公开仓库的标题会公开邮箱。旧订阅保留原 Issue 即可。
2. 首次运行任务时向申请邮箱发送确认邮件。请在 7 天内使用创建 Issue 的账号，在原 Issue 下单独评论完整的 `确认 <确认码>`。以定时任务核验时为准，过期请重新申请。
3. 核验通过后才会收到新检测到的站长博客文章。退订时使用原账号在对应 Issue 下单独评论 `退订`，工作流会移除标签。
4. 重复申请优先保留原来的已确认或未过期申请。系统先完成名单分页和评论核验，再发送确认邮件。每次发信后单独记录结果。
5. 自部署时可用 `GITHUB_TOKEN` 读取 Issue，`FCL_REPO` 指定实际的 Issue 仓库（例如 `alice/my-circle`），Actions 自动提供这两项。请仅保留一个推送任务，避免多台机器重复发信。SMTP 使用 `use_tls: true` 时通过 STARTTLS 加密。

### 跨轮状态

页面使用的 `state/site.json` 每次成功抓取时重新生成，无需跨轮恢复。Actions 用 `last_articles` 产物保存以下三个文件。自部署需保留 `state/` 并避免并行写入。首次运行可从旧版 `rss_subscribe/` 复制缓存和历史，原文件保留。旧版默认模板路径兼容 `notify/template.html`。

- `feed_cache.json` 记录已验证的 RSS 地址。指定源优先，自动探测的缓存失效后按候选列表重新查找。
- `subscribers.json` 以邮箱摘要关联申请地址和确认状态。记录丢失后需要重新确认。确认邮件临时失败最多尝试 3 次，永久拒收或达到上限后需重新申请。
- `last_articles.json` 在 `seen` 中保留最近 1000 条链接或完整当期订阅源，取较大值。首次缺少历史时，以首次非空结果建档，不群发旧文章。`pending` 按文章和收件人保存待补发记录。临时失败最多尝试 3 次，已成功、永久拒收、未确认和已退订的地址不再补发。订阅名单查询失败不计次数。

SMTP 4xx 和网络错误可有限重试，5xx 永久拒收停止重试。认证失败会中止当轮发送，保留待发记录。若 SMTP 已接收邮件，但保存或上传状态前任务中断，下轮仍可能重复投递。

通过配置检查后，抓取与订阅分别执行。任一任务失败时进程返回非零，已成功生成的快照仍可发布。只有订阅失败且抓取成功时，报告标记为 `partial`。单站失败或可选合并失败也会记录 `partial`，不阻止本轮正常退出。

## 部署到你的页面

将示例中的 `https://example.com/` 替换成实际的静态站点地址。跨站嵌入时，`all.json` 和两个 JS 模块都要允许博客域名跨域读取。保留整个 `main/` 目录，入口脚本会自动加载相邻模块。

```html
<div id="feedglide"></div>
<script>
  window.UserConfig = {
    private_api_url: 'https://example.com/',
    page_turning_number: 20,
    error_img: 'https://example.com/favicon.ico'
  };
</script>
<link rel="stylesheet" href="https://example.com/main/fclite.css">
<script src="https://example.com/main/fclite.js"></script>
```

新页面推荐使用 `#feedglide`。已有的 `#hsuantcircle` 和 `#friend-circle-lite-root` 挂载点仍可使用，每个页面保留一个挂载点即可。

独立首页使用 `main/home.css` 和项目自带的昼夜背景，跟随系统主题并记住手动选择。嵌入博客时只需要加载上面的组件 CSS 和 JS。可以按标题或作者搜索，搜索覆盖全部已加载的文章，清空关键词恢复分页。前端按接口地址缓存 10 分钟。点击重试会重新请求数据。作者弹窗展示同一站点最近的 4 篇文章，旧文章缺少 `site` 时使用文章链接的来源地址。支持 `data-theme="dark"`、Esc 关闭弹窗和 `pjax:complete` 重新挂载。自定义样式请使用 `#feedglide` 下的 `fcl-` 前缀选择器。

## 自部署

使用 Python 3.12，本地请先设置 `FRIEND_LINKS_REPO` 跟随上游，或设置 `CDN_REPO`、`CDN_SOURCE_URL`、`spider_settings.json_url` 之一固定来源，然后在仓库根目录安装依赖并检查配置。正常运行会访问配置的数据源，启用订阅后也会发送邮件。

```bash
python3 -m pip install -r requirements.txt -r deploy/requirements.txt
python3 run.py --check
python3 run.py
python3 server.py
```

API 默认监听 `0.0.0.0:1223`。Linux 也可以使用 `bash deploy.sh` 在后台启动并检查首页，日志保存在 `state/server.log`。脚本显示进程号，输入 1 可执行一次抓取。定时任务可从任意目录执行 `python3 /path/to/FeedGlide/run.py`，脚本按自身目录定位配置和数据。

| 路径 | 内容 |
| --- | --- |
| `/`、`/main/` | 首页及前端资源 |
| `/all.json`、`/errors.json` | 文章和统计数据、失败站点列表。缺文件返回 404，统计矛盾或整批文章无效返回 500。展示时剔除个别无效文章，发布时严格校验全部文章 |
| `/random` | 自部署 API 随机返回一篇文章，空列表返回 404 |

## 本地回归

核心测试使用模拟 HTTP 和 SMTP。API 和浏览器测试依赖单独安装。工作流测试需要 Node.js 22，用模拟接口核对 Issue 事件、权限和发布文件。

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v

python -m pip install -r deploy/requirements.txt httpx playwright
python -m unittest tests.api tests.workflows -v
python -m playwright install chromium
python -m tests.browser
```

## 许可与反馈

项目代码遵循 [MIT 许可证](../LICENSE)。重新发布时请保留原版权声明和许可文本。

请在本仓库的 Issues 中反馈问题。友链申请请使用部署站点页脚的「申请友链」入口。
