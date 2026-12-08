# HTTP API

启动后使用 `http://127.0.0.1:8180`，浏览器工作台位于 `/`。JSON 数值字段使用整数，所有金额单位为人民币分。受保护接口传 `Authorization: Bearer <token>`。每个响应带 `X-Request-Id`（指标鉴权提前返回除外）。

| 方法与路径 | 身份 | 输入与返回 |
|---|---|---|
| POST /api/register | 公开 | `{"username":"buyer_01","password":"example-pass"}`，返回用户名 |
| POST /api/login | 公开 | 同上，返回 token、role、username。角色 BUYER 或 ADMIN |
| POST /api/logout | 会话 | 撤销当前会话，空响应 |
| GET /api/products | 公开 | 最近 200 个商品，含 id、name、price_cents、stock、revision |
| GET /api/products/{id} | 公开 | 商品详情，缺失 404 |
| POST /api/orders | 会话 | 必传 Idempotency-Key。输入 productId、quantity；返回订单当前快照 |
| GET /api/orders | 会话 | 当前账户最近 100 单 |
| POST /api/orders/{id}/pay | 订单所有者 | 演示买家模拟支付，返回订单 |
| POST /api/orders/{id}/cancel | 订单所有者 | 取消待支付订单，恢复库存 |
| POST /api/orders/{id}/refund | 订单所有者 | 已支付订单全额退款，恢复库存 |
| POST /api/admin/payments/{id}/callback | ADMIN | `{"amountCents":32900}`，验证成交金额后进入支付迁移 |
| POST /api/admin/products | ADMIN | name、priceCents、stock；返回 id |
| PATCH /api/admin/products/{id} | ADMIN | priceCents；更新价格及版本，空响应 |
| POST /api/admin/products/{id}/receipts | ADMIN | Idempotency-Key 与 quantity；返回入库凭证 |
| GET /api/admin/desk | ADMIN | 最近 40 笔 orders、ordersTotal、available、pendingEvents、audited |
| GET /actuator/health | 公开 | 健康状态，故障时可返回 503 |
| GET /actuator/health/readiness | 公开 | 应用初始化就绪状态 |
| GET /actuator/prometheus | ADMIN | Prometheus 文本格式 |

### 下单与重试

```sh
curl -sS http://127.0.0.1:8180/api/orders \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: interview-order-001' -d '{"productId":1,"quantity":1}'
```

订单响应字段为 id（UUID）、account_id、request_key、product_id、quantity、total_cents、state、created_at。使用同一账户、同一键和相同商品数量重试，返回原订单的当前状态。第一次失败若为库存不足，可在补货后再次尝试。不同用户可使用相同键。

用户名为 3–48 个英文字母、数字或下划线，密码为 8–64 个可打印 ASCII 字符。单次订单数量 1–1,000，新商品库存 0–1,000,000，入库数量 1–1,000,000，单价 1–100,000,000 分。幂等键允许 1–96 个 ASCII 字母、数字、下划线或连字符。

| HTTP | 常见原因 | 客户端处理 |
|---:|---|---|
| 400 | 参数、数量、键格式或请求体无效 | 修正输入 |
| 401 / 403 | 凭据无效、未登录、角色不足 | 重新登录或使用对应角色 |
| 404 | 商品或本人的订单不存在 | 检查对象与账户 |
| 409 | STOCK_UNAVAILABLE、KEY_REUSED、AMOUNT_MISMATCH、非法迁移、STOCK_CAPACITY | 依据 error 字段展示业务反馈 |
| 429 | 固定窗口请求配额用尽 | 等待下一窗口 |
| 5xx / 连接中断 | 依赖故障或响应丢失 | 恢复后用原幂等键复核订单或入库单 |

业务异常返回 `{"error":"代码"}`。Spring MVC 对 JSON 解析失败等协议错误使用默认错误结构。模拟回调使用运营 Bearer 鉴权，未接入外部支付网络。
