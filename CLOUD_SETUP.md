# 启动与复现

### 普通 Docker 环境

需要 Docker Engine 和 Compose v2、约 3 GiB 可用内存以及可拉取 Docker Hub 和 Maven Central 免费公开依赖的网络。首次构建运行 JUnit，应用等待 MySQL、Redis 和 Kafka 健康后启动。只将应用端口绑定到回环地址。

```bash
docker compose up -d --build
docker compose ps
curl -fsS http://127.0.0.1:8180/actuator/health/readiness
```

打开 http://127.0.0.1:8180 。注册一个买家账户，或用运营演示账户 `operator`、密码 `demo-operator-2026` 登录。运营员可以建商品、入库、调价并查看事件积压。首次初始化时可通过环境变量或本地 .env 设置下表参数。

| 变量 | 默认值 | 作用 |
|---|---|---|
| PORT | 8180 | 宿主机回环端口 |
| ADMIN_PASSWORD | demo-operator-2026 | 首次创建运营账号的密码，已有账号保留原哈希 |
| DB_PASSWORD / ROOT_PASSWORD | 见 compose.yaml | 初始化 MySQL 的应用与管理账户，本地测试使用 |
| ORDER_RATE | 120 | 每账户每秒下单请求上限 |
| ORDER_STRATEGY | conditional | 另可选 baseline，用于对照 |
| RESERVATION_SECONDS | 900 | 待支付预留超时阈值 |

停止用 `docker compose stop`，恢复用 `docker compose start`。普通 `docker compose down` 保留具名卷。初始化脚本兼容重复启动，产品种子行只在缺失时插入。

### 本次云环境

起点为远端 main 的 `8252c5651f4a9e3f6b82175af8bef346789c7d06`。在原工作树创建开发分支。云机具备 Docker socket、Chromium、Python Playwright、Java 21 运行时，缺少主机 Maven 与 javac。构建使用 Maven/JDK 镜像。现场另在忽略目录 work 下载 Maven 并从同一构建镜像提取 JDK，用于一次宿主机验证。

云中构建容器无法解析宿主机代理名。下面的脚本读取 Docker 为容器提供的代理地址，以 BuildKit secret 挂载 Maven 设置及系统 Java 信任库。这个入口已在该云环境执行。

```bash
python3 scripts/cloud-up.py
```

构建容器保留 TLS 校验。普通 Docker 环境可直接使用上面的 compose 命令。测试全程在本机回环端口访问，没有开放公网入口。

### 测试命令

在仓库根目录执行。API 和故障测试仅依赖 Python 标准库及 Docker CLI。浏览器测试优先复用本机 `chromium`，也可使用 Playwright 配套 Chromium。

```bash
python3 tests/integration.py
python3 tests/recovery.py
python3 tests/rollback.py
python3 -m pip install playwright==1.56.0
python3 -m playwright install chromium
python3 tests/browser.py
python3 tests/stock.py
```

每个脚本创建自己的买家或商品。恢复和回滚脚本均会中断正在运行的应用，仅在隔离栈上依次执行。结果默认写到 work/results；`EVIDENCE_DIR` 可指定目录。设置非默认端口时同步设置 BASE_URL；运营员密码与首次初始化值一致。

`docker compose logs app` 查看 JSON 日志。用运营会话访问 /actuator/prometheus。Kafka 中断期间查看 /api/admin/desk 的 pendingEvents，恢复后比较 MySQL 的 outbox 与 audit_events。限流测试会预置一个测试买家的 Redis 计数；超时测试只调整自己的订单时间；库存上界测试只修改独立商品。

GitHub Actions 的 PR 工作流使用公开仓库的标准 Linux runner，构建、执行单元/集成/故障/浏览器用例，上传验收产物。短时性能实验在同一台云机串行运行，独立于 CI 的共享 runner。

### 独立审计回归

在独占的本机演示栈依次运行 `python3 tests/trade_invariants.py`、`python3 tests/relay_window.py`、`python3 tests/browser_errors.py`。投递窗口脚本会临时持有专属 outbox 行、等待 Redis 租约自然到期并重启本项目 app，请为它预留约两分钟。浏览器异常脚本只撤销新建测试买家的会话。CSV 离线复核使用 `python3 tests/verify_benchmark.py`。审计覆盖和证据见[版本报告](docs/RC1_AUDIT.md)。
