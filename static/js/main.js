/**
 * 拓易云对账通 — 瑞士国际主义风格
 * Shared JavaScript modules
 */

/* ========================================
   Theme Manager
   ======================================== */
const ThemeManager = {
    STORAGE_KEY: 'theme',

    init() {
        this.toggle = document.getElementById('themeToggle');
        this.mobileToggle = document.getElementById('mobileThemeToggle');
        this.lightIcon = document.querySelector('.theme-icon-light');
        this.darkIcon = document.querySelector('.theme-icon-dark');

        this.applyTheme();
        this.bindEvents();
    },

    applyTheme() {
        const saved = localStorage.getItem(this.STORAGE_KEY);
        const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
        const theme = saved || (prefersDark ? 'dark' : 'light');
        document.documentElement.setAttribute('data-theme', theme);
        this.updateIcons(theme);
    },

    updateIcons(theme) {
        if (this.lightIcon && this.darkIcon) {
            this.lightIcon.style.display = theme === 'dark' ? 'block' : 'none';
            this.darkIcon.style.display = theme === 'dark' ? 'none' : 'block';
        }
    },

    switch() {
        const current = document.documentElement.getAttribute('data-theme');
        const next = current === 'dark' ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', next);
        localStorage.setItem(this.STORAGE_KEY, next);
        this.updateIcons(next);
    },

    bindEvents() {
        if (this.toggle) {
            this.toggle.addEventListener('click', () => this.switch());
        }
        if (this.mobileToggle) {
            this.mobileToggle.addEventListener('click', () => {
                this.switch();
                const menu = document.getElementById('mobileMenu');
                if (menu) menu.classList.remove('open');
            });
        }
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
            if (!localStorage.getItem(this.STORAGE_KEY)) {
                const theme = e.matches ? 'dark' : 'light';
                document.documentElement.setAttribute('data-theme', theme);
                this.updateIcons(theme);
            }
        });
    }
};

/* ========================================
   Mobile Menu
   ======================================== */
const MobileMenu = {
    init() {
        this.menu = document.getElementById('mobileMenu');
        this.openBtn = document.getElementById('mobileMenuBtn');
        this.closeBtn = document.getElementById('mobileMenuClose');
        if (!this.menu) return;
        this.bindEvents();
    },

    bindEvents() {
        this.openBtn?.addEventListener('click', () => this.open());
        this.closeBtn?.addEventListener('click', () => this.close());
        this.menu.addEventListener('click', (e) => {
            if (e.target === this.menu) this.close();
        });
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && this.menu.classList.contains('open')) this.close();
        });
        this.menu.querySelectorAll('.mobile-nav-link').forEach(link => {
            link.addEventListener('click', () => this.close());
        });
    },

    open() {
        this.menu.classList.add('open');
        document.body.style.overflow = 'hidden';
    },

    close() {
        this.menu.classList.remove('open');
        document.body.style.overflow = '';
    }
};

/* ========================================
   Task Monitor (Celery polling)
   ======================================== */
class TaskMonitor {
    constructor(taskId, { onProgress, onSuccess, onError } = {}) {
        this.taskId = taskId;
        this.onProgress = onProgress;
        this.onSuccess = onSuccess;
        this.onError = onError;
        this.timer = null;
    }

    start(interval = 2000) {
        this.poll();
        this.timer = setInterval(() => this.poll(), interval);
    }

    stop() {
        if (this.timer) {
            clearInterval(this.timer);
            this.timer = null;
        }
    }

    async poll() {
        try {
            const res = await fetch(`/status/${this.taskId}`);
            const data = await res.json();

            switch (data.state) {
                case 'PENDING':
                    this.onProgress?.(0, 100, '任务等待中...');
                    break;
                case 'PROGRESS':
                    this.onProgress?.(data.current, data.total, data.status || '');
                    break;
                case 'SUCCESS':
                    this.stop();
                    this.onSuccess?.(data.result);
                    break;
                case 'FAILURE':
                    this.stop();
                    this.onError?.(data.error);
                    break;
            }
        } catch (err) {
            console.error('[TaskMonitor] 查询失败:', err);
        }
    }
}

/* ========================================
   Utilities
   ======================================== */
function formatFileSize(bytes) {
    if (bytes === 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(1024));
    return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 2)} ${units[i]}`;
}

function validateExcelFile(file) {
    const ext = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();
    if (!['.xlsx', '.xls'].includes(ext)) {
        return { valid: false, message: '不支持的文件格式，请上传 .xlsx 或 .xls 文件' };
    }
    const maxSize = 50 * 1024 * 1024;
    if (file.size > maxSize) {
        return { valid: false, message: `文件过大，最大支持 50MB，当前大小：${formatFileSize(file.size)}` };
    }
    return { valid: true };
}

function createFileList(file) {
    const dt = new DataTransfer();
    dt.items.add(file);
    return dt.files;
}

/* ========================================
   Init
   ======================================== */
document.addEventListener('DOMContentLoaded', () => {
    ThemeManager.init();
    MobileMenu.init();

    // Nav link active state
    const path = window.location.pathname;
    document.querySelectorAll('.nav-link, .mobile-nav-link').forEach(link => {
        const href = link.getAttribute('href');
        if (href === path || (href !== '/' && path.includes(href))) {
            link.classList.add('active');
        }
    });
});

// Smooth scroll for anchor links
document.querySelectorAll('a[href^="#"]').forEach(a => {
    a.addEventListener('click', function(e) {
        const id = this.getAttribute('href');
        if (id === '#') return;
        const el = document.querySelector(id);
        if (el) {
            e.preventDefault();
            el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    });
});
