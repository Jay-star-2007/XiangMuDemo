# Alembic 迁移

执行迁移：

- `alembic -c alembic.ini upgrade head`

生成新迁移（基于 ORM 自动比对）：

- `alembic -c alembic.ini revision --autogenerate -m "msg"`

仅导出 SQL（不真正执行）：

- `alembic -c alembic.ini upgrade head --sql > schema.sql`
