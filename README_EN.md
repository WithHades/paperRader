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
  <b>AI Infra Paper Tracking & Intelligent Summarization System</b><br>
  <sub>Multi-source discovery · LLM-powered summaries · Team collaboration · Push notifications</sub>
</p>

<p align="center">
  <a href="README.md">中文</a>
</p>

---

## Introduction

PaperRadar is a lightweight paper and technology tracking system designed for AI Infra research teams. It automatically discovers papers from multiple sources, generates Chinese summaries and detailed reading notes using LLMs, and delivers them to your team via Feishu (Lark), WeChat Work, or personal WeChat.

**Use cases:** Internal research group paper sharing, technology trend tracking, collaborative reading

## Features

| Feature | Description |
|---------|-------------|
| 🔍 **Multi-source Search** | arXiv, GitHub, HuggingFace, HackerNews, RSS/Atom feeds |
| 🤖 **AI Summarization** | LLM-generated summaries, key contributions, relevance scoring, tech tags |
| 📖 **Deep Reading Notes** | One-click structured notes (overview/motivation/method/experiments/insights) |
| 💬 **Paper Q&A** | Built-in AI chat box on the deep read page |
| 📨 **Push Notifications** | Feishu / WeChat Work / Personal WeChat / ServerChan with custom templates |
| 👥 **Multi-user** | Registration & login, per-user config (LLM/keywords/prompts/notifications) |
| 🔐 **Admin Panel** | Root admin can manage users (disable/reset password/delete) |
| 📄 **PDF Upload** | Upload local PDFs, AI extracts metadata automatically |
| ⏰ **Scheduled Push** | Daily scheduled push of top papers to configured channels |

## Quick Start

```bash
# 1. Clone
git clone <repo-url> paperradar
cd paperradar

# 2. Install dependencies
pip install -r requirements.txt
# or
make install

# 3. Start server
python run.py
# or
make run

# 4. Open http://localhost:8765
# Default admin: root / root1234
```

## Project Structure

```
paperradar/
├── README.md                  # Chinese documentation
├── README_EN.md               # English documentation
├── LICENSE                    # MIT License
├── Makefile                   # Quick commands
├── requirements.txt           # Python dependencies
├── config.example.yaml        # Example config (no secrets)
├── run.py                     # Entry point
├── data/                      # Data directory (auto-created)
│   └── papers.db              # SQLite database
├── paperradar/                # Main package
│   ├── __init__.py            # Version
│   ├── app.py                 # FastAPI server (API + auth + routes)
│   ├── auth.py                # JWT auth + password hashing
│   ├── models.py              # Database models (users/papers/config)
│   ├── fetcher.py             # Multi-source fetcher (arXiv/GitHub/HF/HN/RSS)
│   ├── summarizer.py          # LLM summarization/deep-read/chat
│   ├── notifier.py            # Push notifications (Feishu/WeCom/claw/ServerChan)
│   ├── pdf_parser.py          # PDF parsing + metadata extraction
│   ├── scripts/
│   │   └── daily_scan.py      # Daily scan script
│   └── templates/             # Frontend pages
│       ├── login.html         # Login/register page
│       ├── index.html         # Homepage (paper list)
│       ├── paper.html         # Deep read page (AI-generated + chat)
│       ├── settings.html      # Settings page (4 tabs)
│       └── admin.html         # Admin page
```

## Pages

| Page | URL | Description |
|------|-----|-------------|
| Login | `/login` | User registration/login |
| Home | `/` | Paper list, tag filter, search, PDF upload |
| Deep Read | `/paper/{id}` | AI deep reading notes + chat Q&A |
| Settings | `/settings` | LLM / Search Sources / Notifications / Templates |
| Admin | `/admin` | User management (root only) |

## Configuration

### LLM Settings

Supports OpenAI-compatible API (works with various LLM services):

| Field | Description |
|-------|-------------|
| API Key | LLM service API key |
| Base URL | API endpoint (custom supported) |
| Model | Model name |

### Search Sources

| Source | Description |
|--------|-------------|
| arXiv | Academic papers, keyword-matched |
| GitHub | Open repos, track project updates |
| HuggingFace | Models and datasets |
| HackerNews | Tech community discussions |
| RSS/Atom | Subscribe to tech blogs and research group feeds |

### Push Notifications

Four channels, each independently configured:

| Channel | Method |
|---------|--------|
| Feishu (Lark) | Bot webhook |
| WeChat Work | Bot webhook |
| Personal WeChat | claw API (generic webhook) |
| ServerChan | SendKey (QR code binding) |

### Notification Template Variables

**Global template:**

| Variable | Description |
|----------|-------------|
| `{time}` | Current time |
| `{date}` | Current date |
| `{count}` | Total papers |
| `{high_count}` | High-relevance papers |
| `{papers}` | Paper list |
| `{dashboard}` | Dashboard URL |

**Per-paper template:**

| Variable | Description |
|----------|-------------|
| `{index}` | Index number |
| `{fire}` | 🔥/📄 icon |
| `{title}` | Title |
| `{stars}` | ⭐ rating |
| `{relevance}` | Score 1-5 |
| `{summary}` | Summary |
| `{link}` | Paper URL |
| `{view}` | Deep read page URL |
| `{deep_read}` | Deep read content (plain text) |

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/auth/register` | POST | User registration |
| `/api/auth/login` | POST | User login |
| `/api/auth/logout` | POST | User logout |
| `/api/auth/me` | GET | Current user info |
| `/api/papers` | GET | Paper list (filter/sort/paginate) |
| `/api/papers/{id}` | GET | Paper detail |
| `/api/papers/{id}/status` | PUT | Update read status |
| `/api/papers/{id}/deep-read` | GET/POST | Get/generate deep read |
| `/api/papers/{id}/chat` | GET/POST | Chat history/send message |
| `/api/scan` | POST | Trigger scan |
| `/api/upload` | POST | Upload PDF |
| `/api/tags` | GET | Tag list |
| `/api/stats` | GET | Statistics |
| `/api/config` | GET/PUT | User configuration |
| `/api/notifications/test` | POST | Test notification |
| `/api/notifications/send` | POST | Manual push |
| `/api/notifications/status` | GET | Notification status |
| `/api/admin/users` | GET | User list (admin) |
| `/api/admin/disable` | POST | Disable/enable user |
| `/api/admin/reset-password` | POST | Reset password |
| `/api/admin/delete` | POST | Delete user |

## Quick Commands

```bash
make install    # Install dependencies
make run        # Start server
make scan       # Manual scan
make clean      # Clean cache
make init-db    # Initialize database
```

## Tech Stack

- **Backend:** Python 3.10+ / FastAPI / SQLite
- **Frontend:** Vanilla HTML/CSS/JS (zero-dependency single files)
- **Auth:** JWT Token + PBKDF2 password hashing
- **LLM:** OpenAI API compatible (custom endpoint supported)
- **Fetchers:** arXiv API / GitHub API / HuggingFace API / Algolia HN / RSS

## License

[MIT](LICENSE)
