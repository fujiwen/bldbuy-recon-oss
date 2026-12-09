# 拓易云对账通 v2.0 界面重设计

## 完成内容

为「拓易云对账通」创建了全新的 **简洁轻盈风格** 界面设计方案，从原有 Swiss 国际主义硬朗派转向 Apple 柔和派。

### 交付物

1. **`design-system-spec.html`** — 设计系统规范文档（可交互活样式指南）
   - 完整 Design Token 体系：色彩（中性基底 + 单一强调色 #0071E3）、字体阶梯、4pt 间距网格、7 级圆角、5 级阴影、动效曲线
   - 明暗双主题完整覆盖（暗色模式纯黑 #000 OLED 省电）
   - 组件库展示：按钮（4 变体 × 3 尺寸）、表单元素、Radio/Check 卡片、KPI 卡片、上传区域、进度条、Alert 提示、Badge 徽章、Modal 弹窗
   - 交互模式规范：响应式断点、WCAG AA 无障碍标准、组件状态约定

2. **`prototype-index.html`** — 首页可交互原型
   - 完整还原首页全部区块：Hero（渐变光晕背景）、上传表单、功能特性、使用流程、结果弹窗
   - 保留原有交互逻辑：文件拖拽上传、进度模拟、结果展示、5 分钟清理倒计时
   - 内置 mock 数据，可在浏览器直接预览完整流程

### 设计决策

| 维度 | 旧版（Swiss） | 新版（简洁轻盈） |
|------|--------------|----------------|
| 主色 | IKB 蓝 #002FA7 | 系统蓝 #0071E3 |
| 圆角 | 2-6px 锐角 | 8-28px 柔和 |
| 阴影 | 极简 1px | 5 级柔和阴影 |
| 导航 | 实色 | 毛玻璃 backdrop-blur |
| 模态 | 方角硬边 | 28px 圆角 + 弹簧缓动 |
| 间距 | 紧凑 | 大留白呼吸感 |

### 后续建议

- 验收通过后，可将 Token 体系迁移到实际 `style.css`
- 原型中的 mock 交互逻辑可直接对接现有 Flask 后端接口
- 其余页面（task_status / error_report / result）可复用同一组件库快速落地

---

## 第二阶段：全站落地（已完成）

### 完成内容

将 v2.0 设计系统从原型正式迁移到实际 Flask 项目，全站升级完成。

### 改动文件

| 文件 | 改动说明 |
|------|---------|
| `static/css/style.css` | 完整重写（2247行 → 新体系），含旧 Token 别名映射层，100% 向后兼容 |
| `templates/index.html` | feature 图标 SVG 硬编码颜色 → currentColor，适配明暗主题 |
| `templates/base.html` | 无需改动，CSS 兼容现有结构 |
| `templates/task_status.html` | 无需改动，靠 CSS 升级焕新 |
| `templates/error_report.html` | 无需改动，靠 CSS 升级焕新 |
| `templates/result.html` | 无需改动，靠 CSS 升级焕新 |

### 关键技术决策

1. **旧 Token 别名映射层**：在 `:root` 同时定义新 Token（`--accent`/`--s-4`/`--fs-body`）和旧别名（`--color-blue: var(--accent)`/`--space-4: var(--s-4)`），保证模板内联 `style="var(--text-primary)"` 等 100% 兼容
2. **class 名零改动**：所有现有 class（`.btn-primary`/`.form-card`/`.radio-card`/`.kpi-grid` 等）保持不变，降低回归风险
3. **JS 零改动**：main.js 里的 ThemeManager/MobileMenu/TaskMonitor/Toast 全部正常工作
4. **备份策略**：所有原文件备份为 `*_backup_v2.*`，可随时回滚

### 预览方式

- `preview-subpages.html` — 三个子页面 mock 数据预览（任务状态/错误报告/处理结果）
- 启动 Flask 应用（`python app.py`）即可看到全站实际效果
