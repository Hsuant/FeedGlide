"""可选离线测试。安装 Playwright 与 Chromium 后执行 python -m tests.browser。"""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from deploy.stage import render_home

ROOT = Path(__file__).resolve().parents[1]
ARTICLE = dict(title='Page <em>literal</em>', link='https://example.org/story', author='A', created='')
POSTS = [dict(ARTICLE, link=ARTICLE['link'] + str(i)) for i in range(25)]


def snapshot(posts):
    count = int(bool(posts))
    stats = dict(friends_num=count, active_num=count, error_num=0, article_num=len(posts), last_updated_time='test')
    return dict(article_data=posts, statistical_data=stats)


def check(browser, mode):
    attempts = 0
    errors = []
    page = browser.new_page(color_scheme='light')
    if mode == 'names':
        page.set_viewport_size({'width': 375, 'height': 670})
    page.set_default_timeout(4000)
    page.on('pageerror', lambda e: errors.append(str(e)))

    def serve(route):
        nonlocal attempts
        path = route.request.url.removeprefix('http://testserver').removeprefix('https://assets.example')
        if path == '/all.json':
            attempts += 1
            posts = POSTS
            if attempts == 1 and mode == 'retry':
                return route.fulfill(status=500, json={})
            if attempts == 1 and mode == 'malformed':
                posts = [dict(ARTICLE, created=123)]
            if attempts == 1 and mode == 'stats':
                data = snapshot([])
                data['statistical_data']['error_num'] = 1
                return route.fulfill(json=data)
            if mode == 'empty':
                posts = []
            if mode == 'single':
                posts = [dict(ARTICLE, avatar='https://offline.example/missing.png')]
            if mode == 'mixed':
                posts = POSTS + [None, dict(ARTICLE, link='javascript:void(0)')]
            if mode == 'names':
                posts = [dict(ARTICLE, site='https://example.org/blog/'),
                         dict(ARTICLE, link='https://example.org/other/1', site='https://example.org/other')]
            return route.fulfill(json=snapshot(posts))
        if path == '/':
            html = render_home()
            if mode == 'alias':
                html = html.replace('feedglide', 'friend-circle-lite-root')
            if mode == 'legacy':
                html = html.replace('feedglide', 'hsuantcircle')
            if mode in ('alias', 'external'):
                url = '/fclite.js' if mode == 'alias' else 'https://assets.example/main/fclite.js'
                html = html.replace('./main/fclite.js', url)
            return route.fulfill(body=html, content_type='text/html; charset=utf-8')
        if path == '/main/icon.svg':
            return route.fulfill(path=ROOT / path[1:], content_type='image/svg+xml')
        if path.startswith('/fclite'):
            path = '/main' + path
        if path in ('/main/home.css', '/main/fclite.css', '/main/fclite.js', '/main/fclite/view.js', '/main/fclite/data.js'):
            mime = 'text/css' if path.endswith('.css') else 'text/javascript'
            return route.fulfill(path=ROOT / path[1:], content_type=mime, headers={'Access-Control-Allow-Origin': '*'})
        route.abort()

    page.route('**/*', serve)
    if mode == 'blocked':
        page.add_init_script("Object.defineProperty(window,'localStorage',{get(){throw new Error('blocked')}})")
    if mode in ('corrupt', 'expired', 'invalid'):
        value = {'corrupt': "'{'", 'expired': 'JSON.stringify({expires:1})',
                 'invalid': 'JSON.stringify({expires:Date.now()+5000,data:{article_data:[null],statistical_data:{}}})'}
        page.add_init_script("localStorage.setItem('HsuantCircle:http://testserver/all.json',"
                             + value[mode] + ")")
    page.goto('http://testserver/')
    assert page.title() == page.locator('h1').inner_text() and page.title()
    assert page.locator('link[rel="icon"][type="image/svg+xml"]').get_attribute('href') == './main/icon.svg'
    assert page.locator('.brand img').evaluate('el => el.naturalWidth > 0')
    root = {'alias': '#friend-circle-lite-root', 'legacy': '#hsuantcircle'}.get(mode, '#feedglide')
    assert page.locator(root).count() == 1
    assert page.locator('.brand').inner_text().strip() == 'FeedGlide'
    button = page.locator('#fcl-load-more-btn')
    cards = page.locator('.fcl-card')
    modal = page.locator('#fcl-modal')
    retry = mode in ('retry', 'malformed', 'stats')
    if retry:
        page.get_by_role('button', name='重新加载').click()
    if mode == 'empty':
        page.get_by_text('暂无文章').wait_for()
        assert not button.is_visible() and cards.count() == 0
    else:
        cards.first.wait_for()
        assert page.locator('.fcl-random-title').inner_text() == ARTICLE['title']
        assert '日期未知' in page.locator('.fcl-card-date').first.inner_text()
        if mode == 'single':
            assert cards.count() == 1 and not button.is_visible()
            assert not page.locator('#fcl-refresh-random-article').is_visible()
            page.locator('.fcl-avatar img').first.wait_for(state='detached')
            assert page.locator('.fcl-card .fcl-avatar').inner_text() == 'A'
        elif mode != 'names':
            assert cards.count() == 24
            button.click()
            assert cards.count() == 25 and not button.is_visible()
            random = page.locator('.fcl-random-title')
            selected = random.get_attribute('href')
            page.locator('#fcl-refresh-random-article').click()
            assert random.get_attribute('href') != selected
            assert random.get_attribute('href') == page.locator('.fcl-read').get_attribute('href')
        if mode in ('full', 'names'):
            assert page.locator('.fcl-card-author .fcl-avatar').first.inner_text() == 'A'
            author = page.locator('.fcl-card-author').first
            author.focus()
            author.press('Enter')
            modal.wait_for()
            assert page.locator('.fcl-modal-article').count() == (1 if mode == 'names' else 4)
            if mode == 'names':
                assert page.locator('#fcl-modal-author-name-link').get_attribute('href').rstrip('/') == 'https://example.org/blog'
            page.keyboard.press('Escape')
            modal.wait_for(state='hidden')
            author.click()
            page.mouse.click(5, 5)
            modal.wait_for(state='hidden')
        if mode == 'full':
            search = page.get_by_role('searchbox')
            search.fill('does not exist')
            page.get_by_text('没有匹配的文章').wait_for()
            assert not button.is_visible() and cards.count() == 0
            search.fill('LiTeRaL')
            assert cards.count() == 24 and button.is_visible()
            search.clear()
            assert cards.count() == 24
            surface = page.locator('#fcl-articles-container')
            assert surface.evaluate("el => getComputedStyle(el).backgroundColor") == 'rgb(255, 255, 255)'
            page.locator('#theme-toggle').click()
            assert surface.evaluate("el => getComputedStyle(el).backgroundColor") == 'rgb(24, 40, 59)'
            assert page.evaluate("""getComputedStyle(document.querySelector('.landscape'), '::before')
                                  .backgroundImage.includes('bg-dark.webp')""")
            assert page.evaluate("localStorage.getItem('HsuantCircle.theme')") == 'dark'
            page.reload(wait_until='networkidle')
            assert page.locator('#theme-toggle').get_attribute('aria-pressed') == 'true'
            page.evaluate("document.dispatchEvent(new Event('pjax:complete'))")
            cards.first.wait_for()
            assert cards.count() == 24 and modal.count() == 1
    assert attempts == (2 if retry else 1), (mode, attempts)
    assert 'FeedGlide' in page.locator('#fcl-stats-container').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    page.close()
    print(mode, 'ok')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        for mode in ('malformed', 'names', 'empty', 'full', 'retry', 'blocked', 'alias', 'legacy',
                     'corrupt', 'invalid', 'expired', 'external', 'mixed', 'stats', 'single'):
            check(browser, mode)
        browser.close()
