function dateText(article) {
    return article.created.slice(0, 10) || '日期未知';
}

export class CircleView {
    constructor(root, data, config) {
        this.articles = data.article_data;
        this.pageSize = Math.max(1, parseInt(config.page_turning_number, 10) || 20);
        this.fallback = config.error_img;
        const stats = data.statistical_data;
        const layout = document.createElement('div');
        layout.className = 'fcl-layout';
        layout.innerHTML = `
            <section class="fcl-feed" aria-label="最新文章">
                <div class="fcl-toolbar">
                    <h2>最新文章</h2>
                    <label class="fcl-search">
                        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
                        <input type="search" aria-label="搜索文章或作者" placeholder="搜索文章或作者">
                    </label>
                </div>
                <div id="fcl-articles-container"></div>
                <button id="fcl-load-more-btn" type="button">加载更多</button>
            </section>
            <aside class="fcl-aside">
                <div id="fcl-random-article">
                    <span class="fcl-stamp" aria-hidden="true">
                        <svg viewBox="0 0 60 70"><path fill="#87bcf4" d="M0 0h60v70H0z"/>
                        <circle fill="#fff7cd" cx="42" cy="18" r="9"/>
                        <path fill="#e9f5ff" d="M0 42 23 12l18 24 7-7 12 14v27H0z"/>
                        <path fill="#508bd0" d="m0 46 17-24 5 6 5-3 10 15 12-7 11 9v28H0z"/>
                        <path fill="#275989" d="m0 47 18-6 9 6 16-4 17-8v35H0z"/>
                        <path fill="#b7e1fa" d="M0 53h60v17H0z"/><path fill="#fff" d="M5 59h26l-9 2H5zm24 6h23l-5 2H32z"/></svg>
                    </span>
                    <h2>随机一篇</h2>
                    <div aria-live="polite">
                        <a class="fcl-random-title" target="_blank" rel="noopener"></a>
                        <div class="fcl-random-author"></div>
                    </div>
                    <div class="fcl-actions">
                        <button type="button" id="fcl-refresh-random-article">
                            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9a8 8 0 0 1 14-3l2 3m0-6v6h-6M20 15a8 8 0 0 1-14 3l-2-3m0 6v-6h6"/></svg>换一篇
                        </button>
                        <a class="fcl-read" target="_blank" rel="noopener">阅读原文 <span aria-hidden="true">↗</span></a>
                    </div>
                </div>
                <div id="fcl-stats-container">
                    <dl>
                        <div><dt>友站</dt><dd>${stats.friends_num}</dd></div>
                        <div><dt>活跃</dt><dd>${stats.active_num}</dd></div>
                        <div><dt>文章</dt><dd>${stats.article_num}</dd></div>
                    </dl>
                    <div class="fcl-updated"></div>
                    <a class="fcl-credit" target="_blank" rel="noopener">FeedGlide</a>
                </div>
            </aside>
            <dialog id="fcl-modal" aria-labelledby="fcl-modal-author-name-link">
                <div class="fcl-modal-content">
                    <button type="button" class="fcl-modal-close" aria-label="关闭">×</button>
                    <div class="fcl-avatar"></div>
                    <a id="fcl-modal-author-name-link" target="_blank" rel="noopener"></a>
                    <div id="fcl-modal-articles-container"></div>
                </div>
            </dialog>
        `;
        if (root.dataset.project?.startsWith('https://github.com/')) {
            layout.querySelector('.fcl-credit').href = root.dataset.project;
        }
        layout.querySelector('.fcl-updated').textContent = '更新于 ' + stats.last_updated_time.slice(0, 16);
        this.container = layout.querySelector('#fcl-articles-container');
        this.more = layout.querySelector('#fcl-load-more-btn');
        this.more.onclick = () => this.nextPage();
        this.modal = layout.querySelector('dialog');
        this.modal.onclick = event => {
            if (event.target === this.modal) this.modal.close();
        };
        this.modal.querySelector('button').onclick = () => this.modal.close();
        const search = layout.querySelector('input');
        search.oninput = () => this.filter(search.value.trim().toLowerCase());
        if (this.articles.length) {
            this.showRandom(layout.querySelector('#fcl-random-article'));
            this.filter('');
        } else {
            layout.querySelector('.fcl-search').remove();
            layout.querySelector('#fcl-random-article').remove();
            this.more.hidden = true;
            this.container.innerHTML = `
                <div class="fcl-state">
                    <svg viewBox="0 0 88 68" aria-hidden="true">
                        <path d="M15 32 44 9l29 23v29H15Z" fill="#c6dffb"/>
                        <path d="M24 45V18h40v27" fill="white"/><path d="M34 28h20m-20 8h13"/>
                        <path d="M15 32 44 49 73 32v29H15Z" fill="#deeeff"/><path d="m15 61 23-15m35 15L50 46M8 24l-5-3m74-7 4-5M66 7l1-5"/>
                    </svg>
                    <strong>暂无文章</strong><p>友站发布新文章后，会显示在这里。</p>
                </div>`;
        }
        root.replaceChildren(layout);
    }

    showRandom(box) {
        const button = box.querySelector('button');
        const count = this.articles.length;
        let index = Math.floor(Math.random() * count);
        const update = () => {
            const article = this.articles[index];
            box.querySelector('.fcl-random-title').textContent = article.title || '无标题';
            box.querySelector('.fcl-random-author').textContent = article.author + ' · ' + dateText(article);
            box.querySelectorAll('a').forEach(a => a.href = article.link);
        };
        button.hidden = count === 1;
        button.onclick = () => {
            index = (index + 1 + Math.floor(Math.random() * (count - 1))) % count;
            update();
        };
        update();
    }

    avatar(box, article) {
        box.textContent = Array.from(article.author)[0] || '友';
        box.style.setProperty('--hue', (article.author.codePointAt(0) || 0) * 47 % 360);
        if (!article.avatar && !this.fallback) return;
        const img = document.createElement('img');
        img.alt = '';
        img.className = 'no-lightbox';
        img.loading = 'lazy';
        img.referrerPolicy = 'no-referrer';
        let fallback = article.avatar && this.fallback;
        img.onerror = () => {
            if (fallback) {
                img.src = fallback;
                fallback = null;
            } else img.remove();
        };
        img.src = article.avatar || this.fallback;
        box.append(img);
    }

    filter(query) {
        this.matches = query ? this.articles.filter(a =>
            a.author.toLowerCase().includes(query) || a.title.toLowerCase().includes(query)) : this.articles;
        this.offset = 0;
        this.container.replaceChildren();
        if (!this.matches.length) {
            this.container.innerHTML = '<div class="fcl-state" role="status"><strong>没有匹配的文章</strong><p>试试其他标题或作者。</p></div>';
        }
        this.nextPage();
    }

    nextPage() {
        for (const article of this.matches.slice(this.offset, this.offset + this.pageSize)) {
            const row = document.createElement('article');
            row.className = 'fcl-card';
            row.innerHTML = `
                <button type="button" class="fcl-card-author" aria-haspopup="dialog">
                    <span class="fcl-avatar" aria-hidden="true"></span><span></span>
                </button>
                <time class="fcl-card-date"></time>
                <a class="fcl-card-title" target="_blank" rel="noopener"></a>
            `;
            const title = row.querySelector('a');
            title.textContent = article.title || '无标题';
            title.href = article.link;
            const author = row.querySelector('button');
            author.lastElementChild.textContent = article.author;
            author.onclick = () => this.showAuthor(article);
            this.avatar(author.firstElementChild, article);
            row.querySelector('time').textContent = dateText(article);
            this.container.append(row);
        }
        this.offset += this.pageSize;
        this.more.hidden = this.offset >= this.matches.length;
    }

    showAuthor(article) {
        const name = this.modal.querySelector('#fcl-modal-author-name-link');
        name.textContent = article.author;
        name.href = article.site;
        this.avatar(this.modal.querySelector('.fcl-avatar'), article);
        const list = this.modal.querySelector('#fcl-modal-articles-container');
        list.replaceChildren();
        for (const post of this.articles.filter(post => post.site === article.site).slice(0, 4)) {
            const row = document.createElement('a');
            row.className = 'fcl-modal-article';
            row.href = post.link;
            row.target = '_blank';
            row.rel = 'noopener';
            row.innerHTML = '<span></span><time></time>';
            row.firstElementChild.textContent = post.title || '无标题';
            row.lastElementChild.textContent = dateText(post);
            list.append(row);
        }
        this.modal.showModal();
    }
}
