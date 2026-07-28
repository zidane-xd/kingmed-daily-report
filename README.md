# 金域医学沈阳 · 云端日报（GitHub Actions 版）

## 用途
当电脑关机/休眠导致 WorkBuddy 自动化无法触发时，
由 GitHub Actions 在云端自动生成并推送日报到企业微信群。

## 工作原理
- GitHub Actions 每天早上 8:30（北京时间）定时触发
- 自动抓取乙方宝、中国政府采购网、千里马等招标信息
- 生成 Markdown 格式日报，推送到企业微信群

## 部署步骤

### 1. 创建 GitHub 仓库
将本目录推送到一个新的 GitHub 仓库。

### 2. 设置 Secrets
在仓库 Settings > Secrets and variables > Actions 中添加：
- `WECOM_WEBHOOK_KEY`: 企业微信 webhook 的 key 部分
  （即 URL 中 `?key=` 后面的值）

### 3. 测试
在 Actions 页面手动触发 `workflow_dispatch` 测试。

## 限制
- 云端版为「兜底版」，仅包含自动抓取的招标信息
- 不含 AI 政策分析、竞品动态、深度研判等内容
- 完整 AI 精编版需开机后由 WorkBuddy 补发
- GitHub Actions 定时触发可能有 5-15 分钟延迟

## 文件结构
```
cloud_daily/
├── daily_report_cloud.py    # 主脚本
├── requirements.txt          # Python 依赖
├── .github/
│   └── workflows/
│       └── daily-report.yml  # GitHub Actions 配置
└── README.md
```
