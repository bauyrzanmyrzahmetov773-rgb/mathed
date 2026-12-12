(function () {
    const root = document.documentElement;

    if (localStorage.getItem('theme') === 'dark') {
        root.classList.add('dark');
    }

    window.toggleDarkMode = function () {
        const isDark = root.classList.toggle('dark');
        localStorage.setItem('theme', isDark ? 'dark' : 'light');
    };
})();
