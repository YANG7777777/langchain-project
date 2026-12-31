# langchain-project

这是一个 **FastAPI 做的 HR 人事考勤后端**，附带一点 LangChain/AI 对话。建议按「入口 → 骨架 → 一条业务线 → 再铺开」来读。

## 1. 先建立全局图（30 分钟）

| 顺序 | 看什么 | 目的 |
|------|--------|------|
| ① | `app/main.py` | 应用怎么创建、挂了哪些路由（根目录 `main.py` 只是启动入口） |
| ② | `.env.example` | 依赖哪些配置（DB / JWT / CORS / AI） |
| ③ | `app/core/constants.py` | 角色、状态等业务常量 |
| ④ | 浏览器打开 `/docs` | 直接看全部接口清单（比翻代码快） |

跑起来后看 Swagger，比干读路由文件更直观：

```bash
# 1. 用项目 venv 的 Python 调用（最稳妥，推荐）
./venv/bin/python -m uvicorn main:app --reload --port 8000

# 2. 先激活 venv，再直接输 uvicorn
source venv/bin/activate
uvicorn main:app --reload --port 8000


# 打开 http://localhost:8000/docs
```

### 目录结构

按功能域聚合，域内再分层：

```
main.py                 # 启动入口
app/
├── main.py             # 应用工厂，注册各域路由
├── models.py           # 汇总全部 ORM 模型（供 Alembic / init_db 使用）
├── core/               # 与业务无关的公共能力
│   ├── config.py       # 环境变量，只在这里读取
│   ├── database.py     # engine / Base / get_db
│   ├── security.py     # 密码哈希、JWT 签发与解析
│   ├── crypto.py       # 登录密码的 RSA 加解密
│   ├── auth.py         # 鉴权中间件、get_current_user
│   ├── middleware.py   # CORS 等中间件注册
│   ├── errors.py       # BusinessError、handle_errors
│   ├── response.py     # ok() / fail() / page()
│   ├── validators.py   # 通用校验
│   └── constants.py    # 角色、状态等业务常量
└── features/
    ├── auth/           # 登录、退出、公钥
    ├── users/          # 账号
    ├── roles/          # 角色
    ├── permissions/    # 菜单与角色授权
    ├── departments/    # 部门
    ├── employees/      # 员工
    ├── clock_records/  # 打卡
    ├── leave/          # 请假
    ├── overtime/       # 加班
    └── ai/             # AI 对话
```

每个域内的文件和职责：

| 文件 | 做什么 | 不做什么 |
|------|--------|----------|
| `router.py` | 解析请求、调 service、包装响应、`Depends` 注入 | 不操作数据库、不写业务规则 |
| `service.py` | 业务规则、协调多个 repository、提交事务 | 不感知 Request / Response |
| `repository.py` | 封装 SQL 查询与写入 | 不提交事务、不调用 service、不含业务决策 |
| `schemas.py` | Pydantic 入参 / 出参 | 不导入 service / router |
| `models.py` | ORM 模型 | 不导入 service / router |

约定：

- 业务校验不通过时，service 抛 `BusinessError("提示文案")`，由路由上的 `@handle_errors` 统一回滚并转成响应。
- 需要别的域的数据时，service 可以导入对方的 service 或 repository；repository 之间互不导入。
- `auth` 没有自己的表，所以没有 `models.py`。

### 数据库迁移（Alembic）

项目使用 Alembic 管理 SQLAlchemy 模型对应的数据库结构。模型元数据来自：

- 各功能域的 `app/features/<域>/models.py`
- `app/models.py` 负责汇总，**新增模型后要在这里导入**，否则 Alembic 检测不到

迁移脚本保存在 `alembic/versions/`，数据库会用 `alembic_version` 表记录当前已经执行到的版本。
迁移文件名格式已经配置为 `YYYYMMDD_HHMM_版本号_描述.py`。

#### 1. 准备环境

先在项目根目录创建虚拟环境、安装依赖，并配置 `.env`：

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# 编辑 .env，至少填写 DATABASE_URL 和 JWT_SECRET_KEY
# JWT_SECRET_KEY 用随机值：python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

`.env`、`app/core/*.pem`、`migrations/backup_*.sql` 都含敏感信息，已被 git 忽略，不要提交。开发环境在
RSA 密钥对缺失时会自动生成；生产环境需设置 `APP_ENV=production`，并通过
`RSA_PRIVATE_KEY_PATH` / `RSA_PUBLIC_KEY_PATH` 显式挂载密钥文件。

以下命令使用项目虚拟环境中的 Alembic。如果已经执行了 `source venv/bin/activate`，也可以把
`venv/bin/alembic` 简写为 `alembic`。

#### 2. 新数据库初始化

在空数据库上直接执行，基线迁移会建出全部表：

```bash
venv/bin/alembic upgrade head
```

`upgrade head` 会按顺序执行所有迁移，并创建 `alembic_version` 记录当前版本。

#### 3. 已有数据库接入迁移

同样执行 `venv/bin/alembic upgrade head`。基线迁移会跳过已存在的表，只补缺失的表并登记版本。

后续迁移会删除废弃的 `blogs` 表，并把旧库的索引名、外键和注释对齐到模型，所以执行前先备份。完成后用
`venv/bin/alembic check` 确认，正常应显示 `No new upgrade operations detected.`。

#### 4. 记录后续模型修改

修改 `app/features/<域>/models.py` 中的模型后，生成新的迁移文件：

```bash
venv/bin/alembic revision --autogenerate -m "add employee position"
```

检查新生成的脚本，特别是删除列、修改类型、外键和索引。确认无误后应用：

```bash
venv/bin/alembic upgrade head
```

每一次结构修改都新增一个迁移文件，并把迁移文件和对应的模型修改一起提交到 Git。不要修改已经在其他环境执行过的迁移文件。

#### 5. 常用命令

```bash
# 查看当前数据库版本
venv/bin/alembic current

# 查看迁移历史
venv/bin/alembic history

# 查看待执行的迁移并升级到最新版本
venv/bin/alembic upgrade head

# 回退一个版本
venv/bin/alembic downgrade -1

# 生成 SQL 文件但不直接执行
venv/bin/alembic upgrade head --sql
```

自动生成只负责比较模型和数据库结构，生成后必须人工检查。数据清洗、数据迁移或复杂 SQL 需要手动编辑迁移文件中的 `upgrade()` 和 `downgrade()`。

## 2. 再摸「请求怎么走一遍」（基础设施）

按这个链路读，之后看任何接口都不会懵：

```
请求
 → core/middleware、core/auth（CORS / 鉴权）
 → features/<域>/router（接口，schemas 校验入参）
 → features/<域>/service（业务规则、事务）
 → features/<域>/repository（SQL）
 → core/response（统一返回）
```

重点文件：

- `app/core/middleware.py` — CORS  
- `app/core/auth.py` — JWT 鉴权  
- `app/core/database.py` — 数据库连接  
- `app/core/errors.py` — 业务错误与统一异常处理  
- `app/core/response.py` — `ok()` / `fail()` / `page()`  
- `app/core/security.py` — 密码哈希、JWT 工具  

## 3. 选一条主业务线吃透（最重要）

别一上来把所有 `features` 扫完。建议按前端菜单对应读：

**推荐第一条线：登录 → 员工 → 部门**

1. `app/features/auth/` — 登录发 token  
2. `app/features/employees/router.py` → `service.py` → `repository.py` — 员工 CRUD（核心业务）  
3. `app/features/employees/schemas.py` — 入参校验长什么样  
4. `app/features/employees/models.py` — 表结构/ORM  

读懂这一条后，再平行看（都在 `app/features/` 下）：

- 账号：`users/`  
- 角色权限：`roles/`、`permissions/`  
- 考勤：`clock_records/`、`leave/`、`overtime/`  
- AI：`ai/`（可最后看，和 HR 主线相对独立）  

## 4. 辅助材料怎么用

| 东西 | 何时看 |
|------|--------|
| `docs/员工管理审计报告.md` | 想知道「为什么这么写、修过哪些坑」时翻，很有价值 |
| `scripts/smoke_hr.py` | 当你想看「正确用法/完整链路断言」时当说明书 |
| `migrations/001_*.sql` | 想搞清表约束、外键时看 |
| `scripts/`、`crawler/` | 可后看或忽略，不影响理解主业务 |

## 5. 实用读法建议

1. **以接口为中心**：在 `/docs` 点一个接口，再跳到对应域的 `router.py`。  
2. **跟着前端点**：你已经有 `react-ts-redux`，从前端点「员工管理」→ 看 Network 路径 → 回后端同名路由，理解最快。  
3. **先忽略细节实现**：第一次读跳过校验边角、拼音用户名等，先抓住「入参 → 查库/写库 → 返回」。  
4. **AI 部分单独一块**：HR CRUD 和 LangChain 对话几乎是两条线，别混着一起啃。

---

**最短路径一句话**：`app/main.py` → `/docs` → `features/auth` → `features/employees` → 其余考勤模块；审计报告当注释书翻。
