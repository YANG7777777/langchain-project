# langchain-project

这是一个 **FastAPI 做的 HR 人事考勤后端**，附带一点 LangChain/AI 对话。建议按「入口 → 骨架 → 一条业务线 → 再铺开」来读。

## 1. 先建立全局图（30 分钟）

| 顺序 | 看什么 | 目的 |
|------|--------|------|
| ① | `main.py` | 应用怎么创建、挂了哪些路由 |
| ② | `.env.example` | 依赖哪些配置（DB / JWT / CORS / AI） |
| ③ | `app/constants.py` | 角色、状态等业务常量 |
| ④ | 浏览器打开 `/docs` | 直接看全部接口清单（比翻代码快） |

跑起来后看 Swagger，比干读路由文件更直观：

```bash
uvicorn main:app --reload --port 8000
# 打开 http://localhost:8000/docs
```

### 数据库迁移（Alembic）

项目使用 Alembic 管理 SQLAlchemy 模型对应的数据库结构。模型元数据来自：

- `app/models/hr.py`
- `app/models/conversation.py`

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
```

以下命令使用项目虚拟环境中的 Alembic。如果已经执行了 `source venv/bin/activate`，也可以把
`venv/bin/alembic` 简写为 `alembic`。

#### 2. 新数据库初始化

如果数据库是空的，在空数据库上根据当前 ORM 模型生成第一份迁移：

```bash
venv/bin/alembic revision --autogenerate -m "initial schema"
```

生成后先检查 `alembic/versions/` 中的脚本，确认表、字段、索引和外键符合预期，再执行：

```bash
venv/bin/alembic upgrade head
```

`upgrade head` 会按顺序执行所有迁移，并创建 `alembic_version` 记录当前版本。

#### 3. 已有数据库建立迁移基线

如果数据库已经有业务表和数据，不要在这个库上直接生成并应用完整的初始迁移，否则可能重复建表。
建议先在一个空的临时数据库上生成并检查完整的 `initial schema` 迁移，再把该迁移文件提交到项目：

```bash
# 确认 .env 的 DATABASE_URL 指向空的临时数据库
venv/bin/alembic revision --autogenerate -m "initial schema"
```

将 `.env` 的 `DATABASE_URL` 切回已有数据库后，确认其表结构与初始迁移一致，再登记版本：

```bash
venv/bin/alembic stamp <初始迁移版本号>
```

`stamp` 只更新 `alembic_version`，不会执行建表或改表。若已有库和初始迁移存在差异，先备份并通过
经过检查的迁移脚本对齐结构；不要直接 stamp 掩盖差异。完成基线后，新环境执行 `upgrade head`
即可从空库按迁移历史建表。

#### 4. 记录后续模型修改

修改 `app/models/` 中的模型后，生成新的迁移文件：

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
 → middleware（CORS）
 → routes（接口）
 → dependencies/auth、database（鉴权 / 拿 DB）
 → models（表）+ schemas（入参校验）
 → utils/response（统一返回）
```

重点文件：

- `app/dependencies/middleware.py` — CORS  
- `app/dependencies/auth.py` — JWT 鉴权  
- `app/dependencies/database.py` / `app/db/*` — 数据库连接  
- `app/utils/response.py` — `ok()` / `fail()` / `page()`  
- `app/utils/jwt_utils.py`、`password.py` — 登录相关工具  

## 3. 选一条主业务线吃透（最重要）

别一上来把所有 `routes` 扫完。建议按前端菜单对应读：

**推荐第一条线：登录 → 员工 → 部门**

1. `app/routes/login.py` — 登录发 token
2. `app/routes/userInfo.py` — 员工 CRUD（核心业务）  
3. `app/schemas/employee.py` — 入参校验长什么样  
4. `app/models/hr.py` — 表结构/ORM  

读懂这一条后，再平行看：

- 账号：`user.py`  
- 角色权限：`roles.py`、`permission.py`  
- 考勤：`clock_records.py`、`ask_leave.py`、`overtime_requests.py`  
- AI：`ai.py` + `app/servers/DeepDeekServer.py`（可最后看，和 HR 主线相对独立）  
- `blogs.py` — 偏早期/旁路模块，优先级最低  

## 4. 辅助材料怎么用

| 东西 | 何时看 |
|------|--------|
| `docs/员工管理审计报告.md` | 想知道「为什么这么写、修过哪些坑」时翻，很有价值 |
| `scripts/smoke_hr.py` | 当你想看「正确用法/完整链路断言」时当说明书 |
| `migrations/001_*.sql` | 想搞清表约束、外键时看 |
| `scripts/`、`crawler/` | 可后看或忽略，不影响理解主业务 |

## 5. 实用读法建议

1. **以接口为中心**：在 `/docs` 点一个接口，再跳到对应 `routes` 文件。  
2. **跟着前端点**：你已经有 `react-ts-redux`，从前端点「员工管理」→ 看 Network 路径 → 回后端同名路由，理解最快。  
3. **先忽略细节实现**：第一次读跳过校验边角、拼音用户名等，先抓住「入参 → 查库/写库 → 返回」。  
4. **AI 部分单独一块**：HR CRUD 和 LangChain 对话几乎是两条线，别混着一起啃。

---

**最短路径一句话**：`main.py` → `/docs` → `login.py` → `userInfo.py` + `models/hr.py` → 其余考勤路由；审计报告当注释书翻。
