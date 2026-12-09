"use strict";
const $ = (s) => document.querySelector(s);
let user = JSON.parse(sessionStorage.getItem("tradeflow-user") || "null"),
  registering = false,
  view = "",
  renderVersion = 0,
  action,
  timer;
const states = {
  PAID: "已支付",
  PENDING: "待支付",
  CANCELLED: "已取消",
  REFUNDED: "已退款",
};
const words = {
  BAD_CREDENTIALS: "用户名或密码错误",
  STOCK_UNAVAILABLE: "库存不足，请关闭窗口并刷新商品库存",
  LOGIN_REQUIRED: "登录已过期，请重新登录",
  CANNOT_CANCEL: "订单状态已变更，无法取消，请刷新订单",
  CANNOT_REFUND: "当前订单无法退款，请刷新订单",
  ORDER_CLOSED: "订单已关闭，请刷新订单",
  STOCK_CAPACITY: "入库数量超出库存上限",
  INVALID_INPUT: "请检查输入的格式和范围",
  KEY_REUSED: "请求已处理，请关闭窗口并刷新记录",
  NAME_TAKEN: "用户名已被使用",
  RATE_LIMITED: "请求过于频繁，请稍后重试",
};
const escape = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (x) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        x
      ],
  );
const money = (n) => "¥" + (n / 100).toFixed(2);
function notice(msg) {
  $("#notice").textContent = msg;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#notice").textContent = ""), 3500);
}
async function api(path, method = "GET", body, headers = {}) {
  const caller = user;
  const res = await fetch("/api/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(user ? { Authorization: "Bearer " + user.token } : {}),
      ...headers,
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.text();
  let value;
  try {
    value = data ? JSON.parse(data) : {};
  } catch {
    value = {};
  }
  if (!res.ok) {
    if (res.status === 401 && caller && user === caller) {
      setUser(null);
      render();
    }
    throw Error(words[value.error] || value.error || "请求失败 " + res.status);
  }
  return value;
}
function setUser(value) {
  notice("");
  $("#dialog").close();
  $("#panel").replaceChildren();
  user = value;
  sessionStorage.setItem("tradeflow-user", JSON.stringify(user));
  view = user?.role === "ADMIN" ? "运营总览" : "商品库存";
}
function field(name, label, type = "text", min = "", max = "") {
  return (
    "<label>" +
    label +
    '<input required name="' +
    name +
    '" type="' +
    type +
    '" min="' +
    min +
    '" max="' +
    max +
    '"></label>'
  );
}
function dialog(title, fields, label, fn) {
  $("#dialogTitle").textContent = title;
  $("#fields").innerHTML = fields;
  $("#confirm").textContent = label;
  $("#dialogError").textContent = "";
  action = fn;
  $("#dialog").showModal();
}
$("#closeDialog").onclick = () => $("#dialog").close();
$("#dialog").oncancel = (e) => {
  if ($("#confirm").disabled) e.preventDefault();
};
$("#actionForm").onsubmit = async (e) => {
  e.preventDefault();
  const b = $("#confirm");
  b.disabled = true;
  $("#closeDialog").disabled = true;
  $("#dialogError").textContent = "";
  try {
    await action(Object.fromEntries(new FormData(e.target)));
    $("#dialog").close();
    notice("操作成功");
    await render().catch(() => notice("操作已提交，刷新失败，请点击刷新数据"));
  } catch (e) {
    if ($("#dialog").open) $("#dialogError").textContent = e.message;
    else notice(e.message);
  } finally {
    b.disabled = false;
    $("#closeDialog").disabled = false;
  }
};
$("#switchAuth").onclick = () => {
  registering = !registering;
  $("#formTitle").textContent = registering ? "注册买家账户" : "登录账户";
  $("#submitAuth").textContent = registering ? "注册并登录" : "登录";
  $("#switchAuth").textContent = registering
    ? "已有账户，登录"
    : "注册买家账户";
};
$("#auth").onsubmit = async (e) => {
  e.preventDefault();
  $("#submitAuth").disabled = true;
  try {
    const body = Object.fromEntries(new FormData(e.target));
    if (registering) await api("register", "POST", body);
    setUser(await api("login", "POST", body));
    e.target.reset();
    if (registering) $("#switchAuth").click();
    await render();
  } catch (e) {
    notice(e.message);
  } finally {
    $("#submitAuth").disabled = false;
  }
};
function table(title, cols, rows, button = "") {
  return (
    '<article class="box"><div class="boxhead"><h2>' +
    title +
    "</h2>" +
    button +
    "</div>" +
    (rows.length
      ? '<div class="scroll"><table><thead><tr>' +
        cols.map((c) => "<th>" + c + "</th>").join("") +
        "</tr></thead><tbody>" +
        rows
          .map(
            (c) =>
              "<tr>" + c.map((v) => "<td>" + v + "</td>").join("") + "</tr>",
          )
          .join("") +
        "</tbody></table></div>"
      : '<div class="empty">暂无记录</div>') +
    "</article>"
  );
}
const btn = (name, id, label) =>
  '<button class="mini" data-op="' +
  name +
  '" data-id="' +
  id +
  '">' +
  label +
  "</button>";
function orderTable(rows, admin) {
  return table(
    admin ? "最近交易" : "我的交易记录",
    ["订单号", "商品编号", "数量", "金额", "状态", admin ? "账户" : "操作"],
    rows.map((o) => [
      '<span class="code" title="' +
        o.id +
        '">' +
        o.id.slice(0, 8).toUpperCase() +
        "</span>",
      o.product_id,
      o.quantity,
      money(o.total_cents),
      '<span class="badge ' + o.state + '">' + states[o.state] + "</span>",
      admin
        ? o.account_id
        : o.state === "PENDING"
          ? btn("pay", o.id, "模拟支付") + " " + btn("cancel", o.id, "取消订单")
          : o.state === "PAID"
            ? btn("refund", o.id, "申请退款")
            : "—",
    ]),
  );
}
async function render() {
  const version = ++renderVersion;
  $("#access").hidden = !!user;
  $("#workspace").hidden = !user;
  $("#identity").innerHTML = "";
  if (!user) return;
  const admin = user.role === "ADMIN";
  if (!view) view = admin ? "运营总览" : "商品库存";
  $("#identity").innerHTML =
    "<span>" +
    escape(user.username) +
    '</span><button id="logout">退出</button>';
  $("#logout").onclick = async () => {
    try {
      await api("logout", "POST");
      setUser(null);
      await render();
    } catch (e) {
      notice(e.message);
    }
  };
  $("#sectionTag").textContent = admin ? "OPERATIONS" : "TRADING";
  $("#viewTitle").textContent = view;
  const tabs = admin
    ? ["运营总览", "商品库存", "我的订单"]
    : ["商品库存", "我的订单"];
  $("#tabs").innerHTML = tabs
    .map(
      (t) => '<button aria-current="' + (t === view) + '">' + t + "</button>",
    )
    .join("");
  $("#tabs").onclick = (e) => {
    if (e.target.tagName === "BUTTON") {
      view = e.target.textContent;
      render().catch((e) => notice(e.message));
    }
  };
  $("#panel").replaceChildren();
  let panel = "";
  if (view === "运营总览") {
    const d = await api("admin/desk");
    panel =
      '<div class="metrics">' +
      [
        ["累计订单", d.ordersTotal],
        ["可售库存", d.available],
        ["待投递事件", d.pendingEvents],
        ["已审计事件", d.audited],
      ]
        .map(
          ([l, n]) =>
            '<div class="metric"><span>' + l + "</span><b>" + n + "</b></div>",
        )
        .join("") +
      "</div>" +
      orderTable(d.orders, true);
  } else if (view === "我的订单")
    panel = orderTable(await api("orders"), false);
  else {
    const items = await api("products");
    panel = table(
      "商品目录",
      ["商品", "编号", "单价", "可售数量", "操作"],
      items.map((p) => [
        escape(p.name),
        p.id,
        money(p.price_cents),
        p.stock,
        (p.stock ? btn("buy", p.id, "下单") : '<button class="mini" disabled>已售罄</button>') +
          (admin
            ? " " +
              btn("price", p.id, "调价") +
              " " +
              btn("receive", p.id, "入库")
            : ""),
      ]),
      admin ? btn("add", "", "新增商品") : "",
    );
  }
  if (version === renderVersion) $("#panel").innerHTML = panel;
}
$("#panel").onclick = async (e) => {
  const op = e.target.dataset.op,
    id = e.target.dataset.id;
  if (!op) return;
  try {
    if (op === "buy") {
      const version = renderVersion;
      const p = await api("products/" + id);
      if (renderVersion !== version || $("#dialog").open) return;
      if (p.stock === 0) {
        await render();
        notice("商品已售罄");
        return;
      }
      const key = crypto.randomUUID();
      dialog(
        "下单 · " + p.name,
        field(
          "quantity",
          "数量（打开时可售 " + p.stock + "）",
          "number",
          1,
          Math.min(p.stock, 1000),
        ),
        "提交订单",
        (f) =>
          api(
            "orders",
            "POST",
            { productId: +id, quantity: +f.quantity },
            { "Idempotency-Key": key },
          ),
      );
      $("#fields input").value = 1;
    } else if (op === "add")
      dialog(
        "新增商品",
        field("name", "商品名称") +
          field("priceCents", "单价（分）", "number", 1, 100000000) +
          field("stock", "初始库存", "number", 0, 1000000),
        "保存商品",
        (f) =>
          api("admin/products", "POST", {
            name: f.name,
            priceCents: +f.priceCents,
            stock: +f.stock,
          }),
      );
    else if (op === "receive") {
      const key = crypto.randomUUID();
      dialog(
        "登记入库",
        field("quantity", "入库数量", "number", 1, 1000000),
        "确认入库",
        (f) =>
          api(
            "admin/products/" + id + "/receipts",
            "POST",
            { quantity: +f.quantity },
            { "Idempotency-Key": key },
          ),
      );
    } else if (op === "price")
      dialog(
        "调整单价",
        field("priceCents", "新单价（分）", "number", 1, 100000000),
        "保存价格",
        (f) =>
          api("admin/products/" + id, "PATCH", { priceCents: +f.priceCents }),
      );
    else
      dialog(
        e.target.textContent,
        "<p>订单 " + escape(id.slice(0, 8).toUpperCase()) + "</p>",
        "确认" + e.target.textContent,
        () => api("orders/" + id + "/" + op, "POST"),
      );
  } catch (e) {
    notice(e.message);
  }
};
$("#refresh").onclick = () => render().catch((e) => notice(e.message));
render().catch((e) => notice(e.message));
