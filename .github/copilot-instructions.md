# Birdollect! Workspace Instructions

## Project Overview

Birdollect! 是一款以拍鸟为核心的放置网页游戏。玩家从常驻区域出发，携带相机、镜头、服装与补给，前往不同地区挂机观察与拍摄鸟类，每分钟结算获得照片卡片、图鉴进度与技能成长。

## Tech Stack

- **Backend**: Python 3.12+ / FastAPI / SQLAlchemy 2 (async) / SQLite
- **Frontend**: React 19 / TypeScript / Zustand / Vite
- **Communication**: HTTP REST + WebSocket (per-minute tick push)
- **Type Safety**: pyright strict (backend), TypeScript strict (frontend)

## Progressive Documentation System

本项目采用渐进式分层文档体系。**修改代码时必须检查并同步更新对应层级的文档。**

### 文档层级

| 文档 | 职责 |
|------|------|
| [design.md](../design.md) | 总设计文档：玩法、内容范围、技术路径 |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | 项目总览：目录结构、技术栈、核心循环 |
| [backend/ARCHITECTURE.md](../backend/ARCHITECTURE.md) | 后端架构：模块职责、类型约束 |
| [frontend/ARCHITECTURE.md](../frontend/ARCHITECTURE.md) | 前端架构：页面、状态管理、视觉设计 |
| [data/ARCHITECTURE.md](../data/ARCHITECTURE.md) | 数据架构：静态 JSON、关系、扩展点 |

### 文档更新规则

- 新增模块/文件时 → 更新对应目录的 ARCHITECTURE.md
- 改变接口/数据契约时 → 更新涉及的所有层级文档
- 新增技术决策时 → 在最相关的 ARCHITECTURE.md 追加记录
- 不为内部小修小补制造文档噪音

### 文档扩展（复杂度上升时按需创建）

```
backend/app/models/ARCHITECTURE.md
backend/app/services/ARCHITECTURE.md
frontend/src/components/ARCHITECTURE.md
frontend/src/services/ARCHITECTURE.md
```

## Core Conventions

### Backend

- pyright strict 级别，所有共享边界函数必须有显式返回类型
- WebSocket 载荷使用明确类型模型，不接受裸 `dict[str, Any]`
- ORM 使用 SQLAlchemy 2 typed mappings
- 静态数据使用 TypedDict / dataclass 约束

### Frontend

- TypeScript strict 模式
- Zustand 管理全局状态
- 移动端优先，暖色纸张感视觉风格
- 主色板：cream (#FFF8E7)、moss (#7A9E7E)、brown (#B8956A)

### Data

- 所有游戏内容定义在 `data/*.json`
- 后端启动时通过 `game_data.py` 加载
- 数据结构预留 `season_tags`、`weather_tags` 等扩展字段

## Key Design Decisions

- **双稀有度体系**: 鸟类玩法稀有度（遭遇难度）≠ 卡片级稀有度（照片质量）
- **家附近拍摄**: 零补给消耗、无限持续、基础鸟池
- **卡面模板**: 每个「鸟类 + 动作」固定 3 张 AI 生成卡面 (I/II/III)
- **卡片堆叠键**: bird_id + behavior_id + template_number + card_rarity
- **异步 AI 出图**: 卡片拥有状态与图片素材状态解耦
- **最小堆事件调度**: 旅行、返程、定时事件统一调度
