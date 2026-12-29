-- ============================================================================
-- 001_fix_hr_schema.sql —— 员工管理模块数据层整治
--
-- 背景：员工管理相关的 8 张表此前零外键约束，导致：
--   * clock_records.date 是 varchar，存进了 'qwerqwer'、'123' 这类非日期
--   * clock_records.employee_id = 1 / 29 指向不存在的员工
--   * employees.approver_id = 4 指向不存在的员工
--   * employees 与 users 的关联键不统一（接口里一会儿 email 一会儿 id）
--   * roles.role_code 作为 users.role 的关联键却没有唯一约束
--
-- 前置：已用 mysqldump 备份到 migrations/backup_20260821_pre_hr_migration.sql
-- 体检：执行前后各跑一次 ./venv/bin/python scripts/hr_data_check.py
--
-- 执行（--default-character-set 必须显式指定，否则本文件里的中文 COMMENT
-- 会被 mysql 客户端按 latin1 导入而变成乱码）：
--   mysql --default-character-set=utf8mb4 -u root -p admin_system < migrations/001_fix_hr_schema.sql
--
-- 注意：MySQL 的 ADD COLUMN / ADD CONSTRAINT 不支持 IF NOT EXISTS，
--       本脚本只能执行一次，重复执行会因对象已存在而报错。
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 第一步：清理脏数据（必须先做，否则下面加约束会失败）
-- ---------------------------------------------------------------------------

-- 悬空的上级领导人引用置空（已知 employees.id=2 的 approver_id=4 不存在）
UPDATE employees e
SET e.approver_id = NULL
WHERE e.approver_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM (SELECT id FROM employees) x WHERE x.id = e.approver_id);

-- 悬空的部门编码置空
UPDATE employees e
SET e.dept_code = NULL
WHERE e.dept_code IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM departments d WHERE d.dept_code = e.dept_code);

-- 在职状态兜底为「在职」，避免既不在职也不离职的第三态
UPDATE employees SET status = 1 WHERE status IS NULL;

-- 删除 date 非法的打卡记录（已知 id=1 'qwerqwer'、id=2 '123'）
-- 用 REGEXP 而不是 STR_TO_DATE：严格模式下 STR_TO_DATE('qwerqwer', ...) 在 DML 里
-- 会直接报 ERROR 1411 而不是返回 NULL。
DELETE FROM clock_records
WHERE `date` NOT REGEXP '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$';

-- 删除员工已不存在的打卡记录
DELETE cr FROM clock_records cr
LEFT JOIN employees e ON e.id = cr.employee_id
WHERE e.id IS NULL;

-- 删除员工已不存在的请假申请，审批人悬空的置空
DELETE la FROM leave_applications la
LEFT JOIN employees e ON e.id = la.employee_id
WHERE e.id IS NULL;

UPDATE leave_applications la
SET la.approver_id = NULL, la.approver_name = NULL
WHERE la.approver_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM employees e WHERE e.id = la.approver_id);

-- 删除员工已不存在的加班申请
DELETE o FROM overtime_requests o
LEFT JOIN employees e ON e.id = o.user_id
WHERE e.id IS NULL;

-- 删除菜单/角色已不存在的授权记录
DELETE rm FROM role_menus rm LEFT JOIN roles r ON r.id = rm.role_id WHERE r.id IS NULL;
DELETE rm FROM role_menus rm LEFT JOIN menus m ON m.id = rm.menu_id WHERE m.id IS NULL;

-- ---------------------------------------------------------------------------
-- 第二步：employees —— 建立与 users 的唯一关联键 user_id
-- 此前 /employees/all、/employees/update 按 email 关联，/employees/admins 按 id
-- 关联，新增员工时又强行让 users.id = employees.id（users 自增已到 37、
-- employees 才 25，迟早撞车）。统一成显式外键 user_id。
-- ---------------------------------------------------------------------------

ALTER TABLE employees
    ADD COLUMN user_id INT NULL COMMENT '关联的登录账号 users.id' AFTER id;

UPDATE employees e
JOIN users u ON u.email = e.email
SET e.user_id = u.id;

ALTER TABLE employees
    ADD UNIQUE KEY uk_employees_user_id (user_id),
    ADD CONSTRAINT fk_employees_user
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL;

-- email 是员工与账号的业务唯一标识，补上非空 + 唯一
ALTER TABLE employees
    MODIFY COLUMN email VARCHAR(100) NOT NULL COMMENT '邮箱，与 users.email 一致',
    ADD UNIQUE KEY uk_employees_email (email);

-- 在职状态默认「在职」
ALTER TABLE employees
    MODIFY COLUMN status INT NOT NULL DEFAULT 1 COMMENT '在职状态: 0-离职, 1-在职';

-- 部门用 RESTRICT：部门下还有员工时不允许删部门，避免静默清空员工的部门归属
ALTER TABLE employees
    ADD CONSTRAINT fk_employees_dept
        FOREIGN KEY (dept_code) REFERENCES departments (dept_code) ON DELETE RESTRICT;

-- 上级领导人自引用
ALTER TABLE employees
    ADD KEY idx_employees_approver_id (approver_id),
    ADD CONSTRAINT fk_employees_approver
        FOREIGN KEY (approver_id) REFERENCES employees (id) ON DELETE SET NULL;

-- ---------------------------------------------------------------------------
-- 第三步：clock_records —— date 改真日期类型，并靠唯一约束顶掉「先查后插」
-- ---------------------------------------------------------------------------

ALTER TABLE clock_records
    MODIFY COLUMN `date` DATE NOT NULL COMMENT '打卡日期';

-- 一人一天一条：让数据库来保证，替代应用层 TOCTOU 式的重复打卡判断
ALTER TABLE clock_records
    ADD UNIQUE KEY uk_clock_employee_date (employee_id, `date`),
    ADD CONSTRAINT fk_clock_employee
        FOREIGN KEY (employee_id) REFERENCES employees (id) ON DELETE CASCADE;

-- ---------------------------------------------------------------------------
-- 第四步：leave_applications / overtime_requests —— 补外键，员工删除时级联
-- ---------------------------------------------------------------------------

ALTER TABLE leave_applications
    ADD KEY idx_leave_approver_id (approver_id),
    ADD CONSTRAINT fk_leave_employee
        FOREIGN KEY (employee_id) REFERENCES employees (id) ON DELETE CASCADE,
    ADD CONSTRAINT fk_leave_approver
        FOREIGN KEY (approver_id) REFERENCES employees (id) ON DELETE SET NULL;

-- 列名沿用 user_id（接口返回体保持兼容），但它引用的是 employees.id
ALTER TABLE overtime_requests
    MODIFY COLUMN user_id INT NOT NULL COMMENT '申请人，引用 employees.id',
    ADD KEY idx_overtime_user_id (user_id),
    ADD CONSTRAINT fk_overtime_employee
        FOREIGN KEY (user_id) REFERENCES employees (id) ON DELETE CASCADE;

-- ---------------------------------------------------------------------------
-- 第五步：roles / role_menus —— role_code 是 users.role 的关联键，必须唯一
-- ---------------------------------------------------------------------------

ALTER TABLE roles
    ADD UNIQUE KEY uk_roles_role_code (role_code);

ALTER TABLE role_menus
    ADD UNIQUE KEY uk_role_menus_role_menu (role_id, menu_id),
    ADD CONSTRAINT fk_role_menus_role
        FOREIGN KEY (role_id) REFERENCES roles (id) ON DELETE CASCADE,
    ADD CONSTRAINT fk_role_menus_menu
        FOREIGN KEY (menu_id) REFERENCES menus (id) ON DELETE CASCADE;

-- ---------------------------------------------------------------------------
-- 第六步：删除废弃表 take_off
-- 请假功能由 leave_applications 实现，take_off 表 0 行、对应的
-- app/routes/take_off.py 是 0 字节空文件，无任何代码引用。
-- ---------------------------------------------------------------------------

DROP TABLE IF EXISTS take_off;
