// Seleção do tema armazenada apenas neste navegador.
(() => {
    const key = 'resolve-ia-theme';
    const valid = ['light', 'dark', 'system'];
    const system = window.matchMedia('(prefers-color-scheme: dark)');
    let preference = 'system';
    try {
        const stored = localStorage.getItem(key);
        if (valid.includes(stored)) preference = stored;
    } catch (_) {
        // O tema continua funcionando se o armazenamento estiver desativado.
    }
    function apply() {
        document.documentElement.dataset.theme = preference === 'system'
            ? (system.matches ? 'dark' : 'light')
            : preference;
    }
    apply();
    const systemChanged = () => { if (preference === 'system') apply(); };
    if (system.addEventListener) system.addEventListener('change', systemChanged);
    else if (system.addListener) system.addListener(systemChanged);
    document.addEventListener('DOMContentLoaded', () => {
        const select = document.getElementById('themeSelect');
        if (!select) return;
        select.value = preference;
        select.addEventListener('change', () => {
            if (!valid.includes(select.value)) return;
            preference = select.value;
            try { localStorage.setItem(key, preference); } catch (_) {}
            apply();
        });
    });
})();
