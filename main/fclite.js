(() => {
    const modules = new URL('./fclite/', document.currentScript.src);

    async function initialize_fc_lite(refresh = false) {
        const root = document.querySelector('#feedglide, #hsuantcircle, #friend-circle-lite-root');
        if (!root) return;

        const config = typeof UserConfig === 'undefined' ? {} : UserConfig;
        const status = document.createElement('div');
        status.className = 'fcl-state';
        status.setAttribute('role', 'status');
        status.textContent = '正在加载文章…';
        root.replaceChildren(status);

        try {
            const [{ loadArticles }, { CircleView }] = await Promise.all([
                import(new URL('data.js', modules).href),
                import(new URL('view.js', modules).href),
            ]);
            const data = await loadArticles(config.private_api_url, refresh === true);
            if (!root.contains(status)) return;
            new CircleView(root, data, config);
        } catch (error) {
            if (!root.contains(status)) return;
            console.error('朋友圈加载失败', error);
            status.innerHTML = '<strong>文章加载失败</strong><p>请检查网络连接，稍后再试。</p><button type="button">重新加载</button>';
            status.querySelector('button').onclick = () => initialize_fc_lite(true);
        }
    }

    if (window.initialize_fc_lite) {
        document.removeEventListener('pjax:complete', window.initialize_fc_lite);
    }
    window.initialize_fc_lite = initialize_fc_lite;
    document.addEventListener('pjax:complete', initialize_fc_lite);
    initialize_fc_lite();
})();
