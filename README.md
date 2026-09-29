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