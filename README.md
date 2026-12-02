# 院梯 · 古风院落微景陶阶高差拼板

石榴院微景志愿组手拼陶阶，正面缝口常在干装后偏斜。旧做法直接估填料，事后发现有的误差来自端唇宽、片底弓形，有的需要翻件复核背缝。本服务记录模片身份、两面测量、历史尺寸与签发的填缝凭证。所有模片、尺寸和历史读数为合成演示。

| 环节 | 任务 |
|---|---|
| 拼板干装 | 同模具、同烧制类别的两片才可拼板。 |
| 正面与翻板 | 正面超出工位缝宽即锁定翻板要求，背面读数保留独立版本。 |
| 主要驱动 | worker 用已烧制样本的 Lasso 筛出非零尺寸，输出预计台阶与留出集误差。 |
| 复核填缝 | 独立人员验证翻板缝口和填缝厚度是否匹配实际高差，写入凭证。 |

```sh
cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

网关 `http://127.0.0.1:18487`，API `19487`，数据库 `17987`，请求规范 `GET /openapi.json`。`POST /auth/login` 获取 JWT。viewer、operator、admin 的密码为 `viewer-hexin-demo`、`operator-hexin-demo`、`admin-hexin-demo`。viewer 查结果，operator 干拼和记录，admin 复核和查看审计。

1. 09:00 在 `YARD-03` 领用模号 MOLD-15 的两片陶阶。
2. 09:20 从 `yard03-front.csv` 记录 1.7 mm 正面缝隙及 2.1 mm 高差。
3. 09:25 历史模型出结果，端唇差和底弓为驱动项；正面缝宽仍超出 1.2 mm，需要翻板。
4. 09:45 读取 `yard03-reverse.csv` 的 0.75 mm 缝隙和 1.82 mm 台阶。
5. 10:00 独立人员用 0.8 mm 缝隙量规和 1.8 mm 填料签证。
6. 10:05 接缝进入已填，验收关联背面调查版本。

输入为唇差、宽差、底弓、缩水比例和倒角。模型标准化后做 L1 正则 Lasso，固定 alpha 0.16。历史 ID 每五条抽一条留出误差，系数转回原单位。至少需要 40 条历史，演示含 120 条。真实缝隙和高差决定施工放行，填料须距背面观察不超过 0.5 mm。

接口包括 `GET /stations`、`GET /tiles`、`POST /joints`、`POST /joints/{id}/surveys`、`GET /joint-surveys/{id}`、`POST /joints/{id}/fill`。角色见 `core/access.py`、`migrations/001_core.sql` 和路由；面向与材料枚举见 `domain/contracts.py`、`migrations/030_joint_surveys.sql`、`040_fill_receipts.sql`。五服务为 Nginx、FastAPI、scikit-learn worker、PostgreSQL 和 Redis。领域代码在 `backend/domain/`，配置见 `.env.example`。机外部署用独立口令，`docker compose down -v --remove-orphans` 清除演示数据。MIT License。
