# 📡 PaperRadar

<p align="center">
  <img src="https://img.shields.io/badge/version-v2.8-blue?style=flat-square" alt="version">
  <img src="https://img.shields.io/badge/python-3.10+-green?style=flat-square&logo=python&logoColor=white" alt="python">
  <img src="https://img.shields.io/badge/framework-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="fastapi">
  <img src="https://img.shields.io/badge/database-SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="sqlite">
  <img src="https://img.shields.io/badge/license-MIT-yellow?style=flat-square" alt="license">
  <img src="https://img.shields.io/badge/AI-powered-FF6F00?style=flat-square&logo=openai&logoColor=white" alt="ai">
</p>

<p align="center">
  <b>AI Infra 论文追踪 & 智能摘要系统</b><br>
  <sub>多源自动发现 · LLM 智能摘要 · 团队协作阅读 · 消息推送</sub>
</p>

<p align="center">
  <a href="README_EN.md">English</a>
</p>

---

## 简介

PaperRadar 是一个面向 AI Infra 研究团队的轻量级论文/技术追踪系统。它能自动从多个来源抓取论文和技术动态，利用大语言模型生成中文摘要和精读笔记，并通过飞书/企业微信/微信推送到团队。

**适用场景：** 研究组内部论文分享、技术动态追踪、团队协作阅读

## 核心功能

| 功能 | 描述 |
|------|------|
| 🔍 **多源搜索** | arXiv、GitHub、HuggingFace、HackerNews、RSS/Atom 订阅 |
| 🤖 **AI 摘要** | LLM 自动生成中文摘要、核心贡献、相关度评分、技术标签 |
| 📖 **精读笔记** | 一键生成结构化精读（概览/动机/方法/实验/启发/讨论） |
| 💬 **论文问答** | 精读页内置 AI 聊天框，随时提问论文细节 |
| 📨 **消息推送** | 飞书 / 企业微信 / 微信个人 / Server酱，支持自定义模板 |
| 👥 **多用户** | 注册登录，每人独立配置（LLM/关键词/Prompt/通知） |
| 🔐 **管理员** | root 管理员可管理用户（禁用/重置密码/删除） |
| 📄 **PDF 上传** | 上传本地论文 PDF，AI 自动提取元数据 |
| ⏰ **定时推送** | 每日定时推送 Top 论文到指定渠道 |

## 快速开始

```bash
# 1. 克隆项目
git clone <repo-url> paperradar
cd paperradar

# 2. 安装依赖
pip install -r requirements.txt
# 或
make install

# 3. 启动服务
python run.py
# 或
make run

# 4. 访问 http://localhost:8765
# 默认管理员: root / root1234
```

## 项目结构

```
paperradar/
├── README.md                  # 中文文档
├── README_EN.md               # English documentation
├── LICENSE                    # MIT License
├── Makefile                   # 快捷命令
├── requirements.txt           # Python 依赖
├── config.example.yaml        # 配置示例（不含密钥）
├── run.py                     # 启动入口
├── data/                      # 数据目录（自动创建）
│   └── papers.db              # SQLite 数据库
├── paperradar/                # 主包
│   ├── __init__.py            # 版本号
│   ├── app.py                 # FastAPI 主服务（API + 认证 + 路由）
│   ├── auth.py                # JWT 认证 + 密码哈希
│   ├── models.py              # 数据库模型（用户/论文/配置）
│   ├── fetcher.py             # 多源抓取（arXiv/GitHub/HF/HN/RSS）
│   ├── summarizer.py          # LLM 摘要/精读/聊天
│   ├── notifier.py            # 通知推送（飞书/企微/claw/Server酱）
│   ├── pdf_parser.py          # PDF 解析 + 元数据提取
│   ├── scripts/
│   │   └── daily_scan.py      # 每日扫描脚本
│   └── templates/             # 前端页面
│       ├── login.html         # 登录/注册页
│       ├── index.html         # 首页（论文列表）
│       ├── paper.html         # 精读页（AI 生成 + 聊天）
│       ├── settings.html      # 设置页（4 个 Tab）
│       └── admin.html         # 管理员页面
```

## 页面说明

| 页面 | URL | 说明 |
|------|-----|------|
| 登录 | `/login` | 用户注册/登录 |
| 首页 | `/` | 论文列表、标签筛选、搜索、上传 PDF |
| 精读 | `/paper/{id}` | AI 精读笔记 + 聊天问答 |
| 设置 | `/settings` | 大模型 / 搜索源 / 通知推送 / 生成模板 |
| 管理 | `/admin` | 用户管理（仅 root） |

## 配置说明

### 大模型设置

支持 OpenAI 兼容 API（可对接各种 LLM 服务）：

| 字段 | 说明 |
|------|------|
| API Key | LLM 服务的 API 密钥 |
| Base URL | API 端点地址（支持自定义） |
| 模型 | 模型名称 |

### 搜索源

| 源 | 说明 |
|----|------|
| arXiv | 学术论文，按关键词匹配最新提交 |
| GitHub | 开源仓库，追踪相关项目更新 |
| HuggingFace | 模型和数据集 |
| HackerNews | 技术社区热门讨论 |
| RSS/Atom | 订阅技术博客和研究组动态 |

### 通知推送

支持四个渠道，每个渠道独立配置：

| 渠道 | 接入方式 |
|------|----------|
| 飞书 | 群机器人 webhook |
| 企业微信 | 群机器人 webhook |
| 微信个人 | claw API（通用 webhook 格式） |
| Server酱 | SendKey（扫码绑定公众号） |

### 通知模板变量

**整体模板：**

| 变量 | 说明 |
|------|------|
| `{time}` | 当前时间 |
| `{date}` | 当前日期 |
| `{count}` | 论文总数 |
| `{high_count}` | 高相关度论文数 |
| `{papers}` | 论文列表 |
| `{dashboard}` | 仪表盘链接 |

**单篇论文模板：**

| 变量 | 说明 |
|------|------|
| `{index}` | 序号 |
| `{fire}` | 🔥/📄 图标 |
| `{title}` | 标题 |
| `{stars}` | ⭐ 评级 |
| `{relevance}` | 评分 1-5 |
| `{summary}` | 摘要 |
| `{link}` | 论文链接 |
| `{view}` | 精读页链接 |
| `{deep_read}` | 精读内容（纯文本） |

## API 接口

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/auth/register` | POST | 用户注册 |
| `/api/auth/login` | POST | 用户登录 |
| `/api/auth/logout` | POST | 退出登录 |
| `/api/auth/me` | GET | 当前用户信息 |
| `/api/papers` | GET | 论文列表（支持筛选/排序/分页） |
| `/api/papers/{id}` | GET | 论文详情 |
| `/api/papers/{id}/status` | PUT | 更新阅读状态 |
| `/api/papers/{id}/deep-read` | GET/POST | 获取/生成精读 |
| `/api/papers/{id}/chat` | GET/POST | 聊天历史/发送消息 |
| `/api/scan` | POST | 触发扫描 |
| `/api/upload` | POST | 上传 PDF |
| `/api/tags` | GET | 标签列表 |
| `/api/stats` | GET | 统计数据 |
| `/api/config` | GET/PUT | 用户配置 |
| `/api/notifications/test` | POST | 测试通知 |
| `/api/notifications/send` | POST | 手动推送 |
| `/api/notifications/status` | GET | 通知配置状态 |
| `/api/admin/users` | GET | 用户列表（管理员） |
| `/api/admin/disable` | POST | 禁用/启用用户 |
| `/api/admin/reset-password` | POST | 重置密码 |
| `/api/admin/delete` | POST | 删除用户 |

## 快捷命令

```bash
make install    # 安装依赖
make run        # 启动服务
make scan       # 手动扫描
make clean      # 清理缓存
make init-db    # 初始化数据库
```

## 技术栈

- **后端：** Python 3.10+ / FastAPI / SQLite
- **前端：** 原生 HTML/CSS/JS（零依赖单文件）
- **认证：** JWT Token + PBKDF2 密码哈希
- **LLM：** 兼容 OpenAI API（支持自定义 endpoint）
- **抓取：** arXiv API / GitHub API / HuggingFace API / Algolia HN / RSS

## License

[MIT](LICENSE)
