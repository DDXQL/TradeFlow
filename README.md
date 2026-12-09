# TradeFlow V1.0 RC1

TradeFlow 是一个可本地运行的 Java 交易与库存平台。买家注册后可以下单、模拟支付、取消和退款；运营员可以管理商品、调价、登记入库，检查订单和事件投递进度。项目以单热点商品为例，展示请求重试、并发扣减和进程崩溃后的数据一致性。

![运营工作台的实测截图](evidence/operations.png)

### 演示与审阅入口

| 时间 | 路径 |
|---|---|
| 1 分钟 | 查看[买家支付画面](evidence/buyer-paid.png)、[运营工作台](evidence/operations.png)和[库存争抢后的页面反馈](evidence/audit/stock-conflict.png)。 |
| 5 分钟 | 按下方步骤启动工作台，跟随[双角色演示脚本](PORTFOLIO.md#五分钟演示)完成一笔退款并核对库存。 |
| 技术面试 | 从[独立审计与版本定位](docs/RC1_AUDIT.md)进入原始证据、[架构图](docs/ARCHITECTURE.md)、[源码索引](LEARNING_MAP.md)和[简历材料](PORTFOLIO.md)。 |

### 三步体验

1. 在已安装 Docker 和 Compose v2 的机器上执行下面的命令。
2. 打开 http://127.0.0.1:8180 ，注册买家账户，选一件商品下单，再从「我的订单」模拟支付或退款。
3. 使用运营演示账号 `operator` 和密码 `demo-operator-2026` 登录，进入「商品库存」入库或调价，再从「运营总览」查看审计进度。

```bash
docker compose up -d --build
```

默认启动 MySQL、Redis、单节点 Kafka 和应用，只对本机开放工作台。云机代理构建、环境变量、单独运行验收用例见 [CLOUD_SETUP.md](CLOUD_SETUP.md)。

### 核心结果

| 场景 | 本次观察 |
|---|---|
| 同键并发下单 | 16 次请求获得同一订单，库存只减 1 |
| 热点库存竞争 | 剩余 11 件、32 次下单，成功 11 单、库存不足 21 次，最终可售量 0 |
| 支付退款重放 | 同一订单 12 次回调与 12 次退款，状态事件依次为 PENDING、PAID、REFUNDED，仅回补一件 |
| 故障恢复 | 分别在数据库事务提交前和提交后强杀应用；验证回滚、原键重试与 Kafka 恢复补投 |
| 重复消费 | 已有事件额外写入 Kafka 三次，同一 event_id 保持一行审计 |
| 对照实验 | 两种策略合计 8,192 次计时请求，全部成功；条件更新未显示稳定速度优势 |

### 技术栈

| 层次 | 选型 |
|---|---|
| 后端 | Java 21、Spring Boot 3.5.8、Spring MVC、Spring JDBC、Bean Validation |
| 数据与事件 | MySQL 8.4 / InnoDB、Redis 7.4 / Spring Data Redis、Apache Kafka 3.9.1 / Spring Kafka |
| 权限与监控 | BCrypt、Redis Bearer 会话、Micrometer / Prometheus、Actuator、JSON 结构化日志 |
| 界面与构建 | 原生 HTML/CSS/JavaScript、Maven、Docker 多阶段构建、Docker Compose |
| 验证与交付 | JUnit 5、Python 标准库并发压测、Playwright / Chromium、GitHub Actions |

### 仓库导览

| 想了解的内容 | 入口 |
|---|---|
| 如何运行与调试 | [云环境与启动](CLOUD_SETUP.md) · [API 文档](docs/API.md) |
| 事务、架构图与权衡 | [架构](docs/ARCHITECTURE.md) · [决策记录](DECISIONS.md) |
| 功能矩阵与证据 | [验收报告](ACCEPTANCE.md) · [买家实测画面](evidence/buyer-paid.png) |
| 原始性能数据、延迟和资源占用 | [基准报告](BENCHMARK.md) · [CSV 与 JSON](evidence/benchmark/) |
| 找代码、准备面试 | [源码索引与学习路径](LEARNING_MAP.md) · [简历素材与面试题](PORTFOLIO.md) |
| 维护与持续集成 | [开发约定](AGENTS.md) · [CI 工作流](.github/workflows/acceptance.yml) |

候选版本演示全额模拟交易，所有用户、订单和金额均为虚构数据。
