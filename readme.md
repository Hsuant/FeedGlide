# FeedGlide

本分支发布朋友圈页面、文章快照 `all.json` 和抓取失败名单 `errors.json`。合法空名单显示“暂无文章”。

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

首页支持按标题或作者搜索、随机阅读和明暗主题切换。单独嵌入时无需引入首页专用的 `main/home.css`。前端按接口地址缓存 10 分钟。点击重试会重新请求数据。作者弹窗展示同一站点最近的 4 篇文章，旧文章缺少 `site` 时使用文章链接的来源地址。支持 `data-theme="dark"`、Esc 关闭弹窗和 `pjax:complete` 重新挂载。自定义样式请使用 `#feedglide` 下的 `fcl-` 前缀选择器。
