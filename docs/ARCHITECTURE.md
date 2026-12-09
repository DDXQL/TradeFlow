# 架构与不变量

```mermaid
flowchart LR
  UI[买家与运营工作台] --> HTTP[Spring MVC]
  HTTP --> Auth[角色检查 / 限流]
  Auth --> R[(Redis)]
  HTTP --> S[订单与库存服务]
  S --> TX[(MySQL InnoDB)]
  TX -->|读取已提交的 outbox| Relay[定时投递器]
  R -->|短租约| Relay
  Relay -->|按订单 ID 分区| K[Kafka]
  K --> C[审计消费者]
  C -->|事件 ID 唯一| TX
  Exp[预留超时扫描] --> S
```

### 下单事务

```mermaid
sequenceDiagram
  actor Buyer as 买家
  participant API as OrderService
  participant DB as MySQL
  Buyer->>API: SKU、数量、Idempotency-Key
  API->>DB: 开启事务，插入订单或锁定已有幂等行
  alt 同一用户同一键
    DB-->>API: 已有请求参数及当前订单
    API-->>Buyer: 同参数返回订单，异参返回 409
  else 新请求
    API->>DB: UPDATE products SET stock=stock-q WHERE id=? AND stock>=q
    alt 扣减成功
      API->>DB: 读取锁内价格，写整数分金额及 PENDING 事件
      DB-->>API: 提交
      API-->>Buyer: 订单
    else 库存不足
      API->>DB: 回滚整笔事务
      API-->>Buyer: 409 STOCK_UNAVAILABLE
    end
  end
```

事务隔离级别为 READ COMMITTED。新请求以随机订单 ID 插入 `orders`，联合唯一键 `(account_id,request_key)` 让同键调用在数据库中串行。幂等键采用区分大小写的 ASCII 排序规则，认证用户来自 Redis 会话。库存不足会回滚临时订单行，此后重试会重新判断库存。单价读取与扣减持有同一商品行锁，订单金额保留成交时的价格。

### 订单状态与库存守恒

| 当前状态 | 操作 | 新状态 | 可售库存 |
|---|---|---|---:|
| PENDING | 支付或运营模拟回调 | PAID | 0 |
| PENDING | 用户取消或超时取消 | CANCELLED | +数量 |
| PAID | 退款 | REFUNDED | +数量 |
| 目标状态已经达成 | 同操作重放 | 保持 | 0 |

退款后的重复支付回调返回 REFUNDED。回调先校验金额。支付与取消同时到达时，订单行锁决定先后，后到且不合法的操作返回 409。默认 900 秒后可以回收预留，每 2 秒扫描一批至多 100 单，积压时可能晚于阈值。

对每个 SKU，可售库存 + 所有 PENDING 与 PAID 订单数量之和 = 初始库存 + 已提交入库数量。入库事务按运营员和请求键去重，锁住商品后检查仍可退回的数量，给取消和退款预留 INT 上界空间。

### 消息、租约与恢复

1. 订单状态与 outbox 事件在同一个事务提交，事件 ID 单调分配但可能有空洞。
2. 投递器通过 Redis `SET NX` 与 20 秒有效期获取短租约。Lua 检查持有者再解锁。一次读至多 100 行，Kafka 使用 `acks=all`，整批确认之后才标记已发送。失败或进程退出会留下可重试记录。
3. 消息键为订单 ID，值为 outbox ID。消费者从同一数据库的不可变事件行复制快照，以事件 ID 为审计主键。写入成功后容器提交 Kafka offset。数据库写入失败会交给监听器重试。无法解析成正整数的记录递增 `tradeflow.consumer.invalid`，日志只保留分区和 offset，随后消费者可继续处理同分区记录。事件 ID 是审计排序依据。
4. 租约过期、发送后写标记前崩溃、消费写库后提交 offset 前崩溃都允许重复投递。审计表的唯一键保护消费副作用。消费计数统计实际处理次数，包含重放。

V1 的审计消费者依赖同库事件快照。单 broker、单 MySQL、单 Redis 均为单点；持久卷可恢复进程重启，无法容忍宿主机及其卷同时损失。内部主题只接收本服务生成的十进制事件 ID。发件箱与审计永久留存于演示卷，大规模运行仍需要归档策略。格式错误记录可通过分区和 offset 定位，当前没有独立死信归档。有效编号对应的审计内容以已提交的 outbox 行为准。

### 缓存、权限与可观察性

- 列表读取 MySQL。详情先读库存与元数据版本，按 `item:{id}:{revision}` 获取名称和价格。调价在一条 UPDATE 中递增版本。旧读即使晚到并填充旧键，后续请求也会使用新版本。过期键最多保留两分钟。库存直接来自 MySQL。
- BCrypt 保存密码。四小时随机 Bearer 会话保存在 Redis，登出删除令牌。下单按账户秒级固定窗口限流，登录与注册按直连来源 IP 限流。网关接入需要重新设计可信代理身份。
- 买家只能操作自己的订单；运营角色可维护商品、入库、查看全局订单、提交模拟支付回调及读取 Prometheus 指标。Redis 故障时认证写入路径失败关闭。
- JSON 请求日志包括请求 ID、方法、路径、状态码、耗时；同一个 ID 写入响应头。工作台提供待发送事件数量，Prometheus 提供 HTTP/JVM/连接池与投递、消费计数。公开健康检查与就绪探针用于启动等待。

