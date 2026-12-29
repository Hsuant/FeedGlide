const CACHE_TTL = 10 * 60 * 1000;

function httpUrl(value) {
    if (typeof value !== 'string' || !/^https?:\/\/[^/?#]+/i.test(value) ||
        /[\s\\\x00-\x1f]/.test(value) || value.split(/[/?#]/)[2].includes('@')) return null;
    try {
        const url = new URL(value);
        return url.port === '0' ? null : url;
    } catch {
        return null;
    }
}

function normalize(data) {
    const stats = data?.statistical_data;
    const posts = data?.article_data;
    if (!Array.isArray(posts) || typeof stats?.last_updated_time !== 'string' ||
        !['friends_num', 'active_num', 'error_num', 'article_num'].every(k => Number.isInteger(stats[k]) && stats[k] >= 0) ||
        stats.article_num !== posts.length || stats.active_num + stats.error_num !== stats.friends_num) {
        throw new Error('文章数据格式错误');
    }
    const articles = [];
    for (const post of posts) {
        const link = httpUrl(post?.link);
        if (!link || !['title', 'author', 'created'].every(k => typeof post[k] === 'string')) continue;
        const site = httpUrl(post.site);
        if (('site' in post && !site) || ('avatar' in post && typeof post.avatar !== 'string')) continue;
        articles.push({
            ...post,
            avatar: httpUrl(post.avatar)?.href,
            site: site ? site.origin + site.pathname.replace(/\/+$/, '') : link.origin,
        });
    }
    if (posts.length && !articles.length) throw new Error('无有效文章');
    return { statistical_data: { ...stats, article_num: articles.length }, article_data: articles };
}

export async function loadArticles(base, refresh) {
    const url = new URL('all.json', new URL(base ? base.replace(/\/?$/, '/') : './', document.baseURI)).href;
    const key = 'HsuantCircle:' + url;
    try {
        const cached = JSON.parse(localStorage.getItem(key));
        if (!refresh && cached?.expires > Date.now()) return normalize(cached.data);
    } catch {
        // 缓存损坏或浏览器禁用存储时直接请求。
    }

    const response = await fetch(url, { cache: refresh ? 'reload' : 'default' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = normalize(await response.json());
    try {
        localStorage.setItem(key, JSON.stringify({ expires: Date.now() + CACHE_TTL, data }));
    } catch {
        // 存储空间不足时，本页仍使用刚取到的数据。
    }
    return data;
}
