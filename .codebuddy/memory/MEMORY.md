# 项目记忆

## 设计规范

- **设计风格**: 瑞士国际主义 (Swiss International Style)
- **品牌色**: IKB 蓝 `#002FA7`（亮色）/ `#3B6EFF`（暗色）
- **强调色**: 柠檬黄 `#FFE600`（仅用于关键强调，占 <3% 视觉面积）
- **字体**: 系统原生字体栈（`-apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, ...`），零外部加载
- **设计原则**: 形式服从功能、网格即秩序、色彩克制、排版即设计、少即是多
- **反模式**: 禁止毛玻璃、过度圆角、渐变背景、霓虹发光、卡片套卡片

## 前端架构

- 模板引擎: Jinja2
- CSS: 单一 `static/css/style.css`，基于设计 token 系统
- JS: `static/js/main.js` 提供共享模块（ThemeManager, MobileMenu, TaskMonitor, Toast）
- 无外部 CSS/JS 框架依赖（除 SheetJS `xlsx.full.min.js` 用于 Excel 预览）

## 设计 Token 关键值

- 间距: 4pt 基础网格（--space-1 到 --space-24）
- 圆角: 极简（--radius-xs: 2px, --radius-sm: 4px）
- 动效: 指数缓出曲线 (ease-out-expo/quart)
- 最大内容宽度: 960px
