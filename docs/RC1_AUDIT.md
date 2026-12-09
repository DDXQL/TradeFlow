# TradeFlow V1.0 RC1 独立工程审计

2026-12-09 · 单机本地模拟交易 · [PR #1](https://github.com/DDXQL/TradeFlow/pull/1)

**结论：修订版通过单机求职演示的本地冻结验收。** 核心交易对账、真实组件故障窗口、双角色浏览器及求职材料均已核查。PR 的最终 Git 提交与托管 CI 结果见 PR 中的冻结记录。

| 定位 | 修订 |
|---|---|
| 原候选与既有标签 `v1.0.0-rc.1` | [5af7568](https://github.com/DDXQL/TradeFlow/commit/5af7568c4793910e1b42adc99f8f9bb019b112b3) |
| 求职演示冻结准备所用程序、容器定义及回归脚本 | [a716181](https://github.com/DDXQL/TradeFlow/commit/a716181a12ee9c09a9553e414f3e7494a6792220) |
| 历史压测样本对应源码 | [2aca886](https://github.com/DDXQL/TradeFlow/commit/2aca8863f835db69c9d92f18686c219fc5efca9b) |

从 GitHub 克隆指定分支，核对干净工作树、远端引用、PR 头和原标签。原候选与修订版分别使用独立 Compose 项目及新卷。原候选复跑事务竞争与提交前崩溃，修订版运行受影响的投递、工作台及新增交叉检查。运行环境与最终镜像 ID 见[环境快照](../evidence/audit/environment.json)。原候选 CI [运行记录](https://github.com/DDXQL/TradeFlow/actions/runs/48097780355)单独保留。

## 业务与故障窗口

| 路径 | 独立观测 |
|---|---|
| 下单、库存和幂等 | 原候选实测 16 次同键同参返回同一订单，异参同键返回 409。剩 11 件时竞争 32 次，成交 11 次、拒绝 21 次，库存为 0。下单先占用户联合唯一键，再用条件 UPDATE 扣减，同事务锁内定价并插入 outbox。[记录](../evidence/audit/integration.json) |
| 回调、取消、超时和退款 | 买家支付、运营回调和超时扫描共用订单行锁。金额不符被拒绝，12 次重复回调与 12 次退款只产生 PENDING、PAID、REFUNDED 三条事件。真实定时扫描关闭已过期的测试单。[记录](../evidence/audit/integration.json) |
| 对账与缓存 | 20 件起始库存，重复入库凭证只加 5 件。先后强制两个合法胜者，再做 6 组回调与取消同时起跑；每单 3 件，逐单核对事件序列、可售量及终态，最后可售 25、占用 0。调价后把旧元数据写回旧版本键，新读和成交价仍为 1,999 分；命中时库存随预留和补偿实时变化。另测 INT 上界的退回空间。[对账](../evidence/audit/trade-invariants.json) · [入库](../evidence/audit/receipts.json) |
| MySQL 提交前中断 | 持有该 SKU 行锁并观测到 InnoDB 等待后强杀 app。原单回滚，库存保持 2；重启后原键重试仅扣 1、产生 1 个事件。[记录](../evidence/audit/rollback.json) |
| 已提交、broker 离线 | broker 停止时订单仍提交。强杀 app 后重启，原键取得原单；恢复投递后发送标记和一条审计均可见。向 Kafka 额外投递三份有效事件，消费计数从 1 到 4，审计仍为一行。[记录](../evidence/audit/recovery.json) |
| broker 已收、发送标记未写 | 用独占的 outbox 行锁延后 `sent_at`。独立连接观察到审计行存在且标记仍为空。分别让原租约自然到期、让 app 在此窗口退出，核对接任租约、恢复发送标记及唯一审计行。[定向实验](../tests/relay_window.py) · [记录](../evidence/audit/relay-window.json) |

消费写库与 offset 提交之间仍允许重放。本轮以真实重复投递验证副作用唯一性，未在 offset 指令边界定点强杀。有效消息引用本库的 outbox 快照。单 broker、单库、单 Redis 依赖本机卷，结果适用于进程级恢复。

## 缺陷与修复

- Kafka 监听器直接解析数字，无法解析的引用在无限重试配置下会阻塞后续消费。修订版对无效编号单独计数并记录分区与 offset，合法事件的数据库失败继续上抛，保留重试机会。新增 7 个定向用例覆盖空值、格式、上下界及数据库异常，连同原状态机共 19 项通过。[实现](../src/main/java/dev/tradeflow/Delivery.java) · [测试](../src/test/java/dev/tradeflow/DeliveryTest.java) · [构建摘要](../evidence/audit/unit.txt)
- 在原版 Chromium 打开买家下单弹窗并撤销该测试会话，登录页已出现，旧弹窗仍占用焦点。修订版清理失效弹窗、旧视图与提示，将并发售罄显示在当前表单内，刷新后「已售罄」禁用，重新登录后没有误生成订单。慢请求只更新对应视图。[原版观测](../evidence/audit/baseline-dialog.json) · [修复回归](../evidence/audit/browser-errors.json) · [库存不足现场](../evidence/audit/stock-conflict.png)
- 双角色浏览器回归从真实表单完成注册、下单、支付、退款、取消、运营登录、建品、调价及入库；检查 390 px 视口和脚本异常。首页演示路线、技术栈、架构、源码阅读顺序及面试材料均可从 README 到达。[操作记录](../evidence/audit/browser.json) · [买家](../evidence/buyer-paid.png) · [运营](../evidence/operations.png) · [演示入口](../README.md)

## 性能复算

独立脚本检查每轮 2,048 个请求编号完整且唯一、全部 HTTP 200，按排序后的整数微秒取 nearest rank。吞吐采用请求数除以 JSON 的整批墙钟；CPU 逐服务取 ticks 差，按时钟频率与墙钟换算；RSS 取结束快照合计。四轮结果如下。[复算程序](../tests/verify_benchmark.py) · [输入](../evidence/benchmark/) · [复算输出](../evidence/audit/benchmark.txt)

| 顺序 | 策略 | 请求/s | P50 / P95 / P99 毫秒 | 四进程 CPU 核 | 结束 RSS MiB |
|---:|---|---:|---|---:|---:|
| 1 | 锁定读 | 337.47 | 45.873 / 66.414 / 87.647 | 2.84 | 1297.7 |
| 2 | 条件更新 | 327.12 | 44.451 / 90.813 / 111.269 | 2.75 | 1297.0 |
| 3 | 条件更新 | 253.88 | 56.779 / 87.710 / 146.181 | 2.43 | 1295.7 |
| 4 | 锁定读 | 319.95 | 48.197 / 75.042 / 93.235 | 2.76 | 1318.6 |

两组共用镜像配置、SQL 事务、16 个闭环客户端、256 单预热和独立新卷。ABBA 平衡线性顺序效应，但每策略仅两次、单轮约 6–8 秒，且资源采样点略超出计时窗口；归档只记录一次镜像 ID，缺少逐轮镜像证明和独立外部监控。未观察到稳定提速；准确数字仅适用于该历史实验，本轮没有重新压测或从样本推算生产容量。

## 权限、凭据与容器

- 源码逐项核查公开商品、用户订单、运营接口、支付回调与指标端点。订单所有权检查位于事务内，买家越权读写和角色隔离按具体路由处理；受保护接口从 Redis 会话取得身份。真实请求核对未登录 401、买家读运营数据与指标 403、操作他人订单 404、登出后会话撤销。密码限长后用 BCrypt 存储，日志记录路径、状态、耗时与请求号。[入口](../src/main/java/dev/tradeflow/TradeApi.java) · [账户](../src/main/java/dev/tradeflow/Accounts.java) · [记录](../evidence/audit/integration.json)
- 检查原候选克隆可达历史的 77 个不同 Git blob，按 PEM 私钥、常见云端/托管服务令牌和带凭据 URL 特征筛查；同时查看配置、测试数据、构建脚本、CI 与证据图片。未发现匹配的真实凭据。仓库明文值用于本地演示账号、数据库及测试夹具；历史 Git 作者信息仍属公开元数据。模式筛查无法保证识别所有秘密。
- Compose 仅将应用映射到回环端口，数据服务在内部网络通信。应用运行时使用非特权 UID/GID 10001，丢弃 Linux capabilities 并设置 no-new-privileges。MySQL 健康探针改用进程环境传密码。构建代理配置由 BuildKit secret 挂载；CI 工作流权限为 contents: read。单节点内部明文协议、默认演示口令及可移动的基础镜像标签限制了使用范围。本轮未做面向公网的安全认证或依赖 CVE 全量扫描。

## 版本用途

求职演示以表首程序提交为基准，报告与精选实测证据随同一 PR 分支保存。原 RC1 标签继续定位原始候选。审阅者可以按 [CLOUD_SETUP.md](../CLOUD_SETUP.md) 重放单项实验，用 [PORTFOLIO.md](../PORTFOLIO.md) 演示交易、故障恢复和性能边界。
