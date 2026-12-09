# V1.0 RC1 验收记录

本页保留 RC1 初验记录。复审覆盖、修复和求职版本定位见[独立工程审计](docs/RC1_AUDIT.md)。

云环境以 Docker Compose 启动真实 MySQL 8.4.13、Redis 7.4.12、Kafka 3.9.1 以及 Spring Boot 应用。业务验收走实际 HTTP、数据库、Kafka 消费组与 Chromium 页面。测试轮次使用独立用户、商品与请求键。

| 能力 | 检查方式与结果 | 精选证据 |
|---|---|---|
| 状态机 | 四个状态 × 三个操作，12 个 JUnit 用例通过 | [构建摘要](evidence/unit.txt) · [参数化用例](src/test/java/dev/tradeflow/OrderStateTest.java) |
| 注册、认证、权限 | 实际注册、登录和撤销；未登录 401、买家操作运营接口 403；越权访问他人订单 404 | [集成结果](evidence/integration.json) |
| 商品与缓存 | 同 SKU 填充详情缓存并命中，运营调价后读到新价格和版本 2 | [集成结果](evidence/integration.json) |
| 库存入库 | 12 次并发重放只加 7 件，浏览器再入库 3 件，库存 5 → 12 → 15；已预留单位的退款上界得到保护 | [入库结果](evidence/receipts.json) |
| 下单与事务 | 同键 16 次获得一个订单；异参同键拒绝；剩余 11 件遭遇 32 次请求，11 次成功，21 次 409，零超卖 | [集成结果](evidence/integration.json) |
| 模拟支付与退款 | 金额不符返回 409；12 次支付回调、12 次退款仅产生三条生命周期事件；退款后迟到支付回调保持 REFUNDED | [集成结果](evidence/integration.json) |
| 取消、竞态与补偿 | 支付和取消争抢同一订单，只有一个迁移成功；单独预留单通过真实定时任务自动取消 | [集成结果](evidence/integration.json) |
| 限流与日志 | Redis 计数边界实测 429；请求日志记录耗时和标识；已授权实读 Prometheus 消费计数 | [HTTP 日志样本](evidence/request.json) · [恢复结果](evidence/recovery.json) |
| 提交前进程崩溃 | 测试连接持有商品行锁，确认 InnoDB 存在等待再 SIGKILL 应用。订单数为零、库存保持 2。重启原键重试后库存 1、事件数 1 | [事务回滚](evidence/rollback.json) |
| 提交后进程崩溃 | 停 Kafka 后下单，确认未发送 outbox 行，SIGKILL 应用；重启后同键仍为原订单，补投后审计可见 | [故障恢复](evidence/recovery.json) |
| 重复消息 | 命令行生产者向真实 topic 额外发送同一事件 3 次，消费计数增加 3，审计唯一行数为 1 | [恢复结果](evidence/recovery.json) |
| 真实工作台 | Chromium 完成注册、下单、支付、退款、取消与运营登录、建品、调价、入库，检查 390 px 视口；买家/运营主流程无页面脚本错误 | [操作记录](evidence/browser.json) · [运营截图](evidence/operations.png) · [买家截图](evidence/buyer-paid.png) |
| 性能评测 | ABBA 四轮、同镜像和独立卷，2,048 请求/轮。吞吐、P50/P95/P99、错误率、进程级 CPU/RSS 和逐请求数据已归档 | [基准报告](BENCHMARK.md) |
| 交付资产 | Docker 启动、PR 自动验收、API、架构、源码索引及求职素材 | [入口索引](README.md) |

### 核验边界

限流检查以人为预置的单买家测试窗口验证边界；超时检查只将专属订单时间向前移动。提交前故障使用 MySQL 行锁制造可观察的中断点。提交后故障中 MySQL 和 Redis 保持运行。故障测试覆盖进程丢失、broker 短时离线和消息重放，整机磁盘丢失与多副本切换不在本版本验收范围。

性能组在库存充足时考核系统错误率；正确性组单独统计售罄的 409。完整原始记录允许检查每个计时样本。候选冻结后以 Git 标签定位版本，以 PR 的 Checks 查看托管 CI 状态。
