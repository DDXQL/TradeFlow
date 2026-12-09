# 源码与学习路径

| 阅读顺序 | 源码 | 阅读时验证的问题 |
|---|---|---|
| 启动与表结构 | [启动类](src/main/java/dev/tradeflow/TradeFlow.java) · [数据库](src/main/resources/schema.sql) · [配置](src/main/resources/application.properties) | 哪些约束依赖唯一键，哪些依赖事务？ |
| 身份与认证 | [Accounts](src/main/java/dev/tradeflow/Accounts.java) · [请求日志](src/main/java/dev/tradeflow/RequestLog.java) · [指标鉴权](src/main/java/dev/tradeflow/MetricsApi.java) | Bearer 会话如何过期？限流器为何用 Lua？ |
| 商品与入库 | [Catalog](src/main/java/dev/tradeflow/Catalog.java) · [StockReceipts](src/main/java/dev/tradeflow/StockReceipts.java) | 调价如何切换缓存版本？取消待支付单时是否还留有库存空间？ |
| 交易入口 | [TradeApi](src/main/java/dev/tradeflow/TradeApi.java) · [错误映射](src/main/java/dev/tradeflow/Fault.java) | 哪个参数来自登录身份？哪些动作允许重放？ |
| 订单一致性 | [OrderService](src/main/java/dev/tradeflow/OrderService.java) · [状态机测试](src/test/java/dev/tradeflow/OrderStateTest.java) | 在纸上列出每次 SQL 失败对应的回滚结果。 |
| 消息与补偿 | [Delivery](src/main/java/dev/tradeflow/Delivery.java) · [故障注入](tests/recovery.py) · [发送标记与租约交接](tests/relay_window.py) · [事务中断](tests/rollback.py) | 哪两个时间窗口允许重复消息？如何从持久数据恢复？ |
| 两种角色的界面 | [页面](src/main/resources/static/index.html) · [交互](src/main/resources/static/app.js) · [样式](src/main/resources/static/style.css) | 查看 Network 中的幂等键，跟踪退款后的订单和库存。 |
| 黑盒验证 | [集成](tests/integration.py) · [浏览器](tests/browser.py) · [入库](tests/stock.py) · [交易守恒](tests/trade_invariants.py) · [浏览器异常流程](tests/browser_errors.py) | 分别从 HTTP、MySQL 与浏览器观察同一业务结果。 |
| 性能与交付 | [基准驱动](tests/benchmark.py) · [离线复算](tests/verify_benchmark.py) · [Compose](compose.yaml) · [CI](.github/workflows/acceptance.yml) | 比较两种策略时有哪些变量须固定？ |

推荐练习：先运行一次买家流程，再在源码里标出事务边界。随后阅读故障记录，预测同一幂等键重试的结果，最后用各轮 CSV 自行计算 nearest-rank P99，与 BENCHMARK.md 核对。
