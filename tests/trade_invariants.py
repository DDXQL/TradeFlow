"""Reconcile buyer-visible inventory and immutable events after competing transitions."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from support import account, buy, compose, ok, product, ready, request, save, sql, unique


def main():
    ready()
    admin, buyer = account(True), account()
    sku = product(admin, 20)
    path = f"/api/products/{sku}"
    old = ok(path)
    old_key = f"item:{sku}:{old['revision']}"
    old_value = compose("exec", "-T", "redis", "redis-cli", "--raw", "GET", old_key)
    assert old_value.startswith("1250|")
    ok(f"/api/admin/products/{sku}", "PATCH", {"priceCents": 1999}, admin)
    compose("exec", "-T", "redis", "redis-cli", "SET", old_key, old_value, "EX", "120")
    assert ok(path)["price_cents"] == 1999
    receipt = f"/api/admin/products/{sku}/receipts"
    receipt_key = unique()
    first = ok(receipt, "POST", {"quantity": 5}, admin, receipt_key)
    assert ok(receipt, "POST", {"quantity": 5}, admin, receipt_key)["id"] == first["id"]
    assert ok(path)["stock"] == 25

    winners = []
    for trial in range(8):
        status, order = buy(buyer, sku, quantity=3)
        assert status == 200 and order["total_cents"] == 5997 and ok(path)["stock"] == 22
        oid = order["id"]
        callback = f"/api/admin/payments/{oid}/callback"
        cancel = f"/api/orders/{oid}/cancel"
        pay = lambda: request(callback, "POST", {"amountCents": 5997}, admin)
        abort = lambda: request(cancel, "POST", token=buyer)
        if trial < 2:
            responses = [fn() for fn in ((pay, abort) if trial == 0 else (abort, pay))]
        else:
            start = Barrier(2)
            def contender(fn):
                start.wait(timeout=5)
                return fn()
            with ThreadPoolExecutor(2) as pool:
                responses = list(pool.map(contender, (pay, abort)))
        assert sorted(code for code, _ in responses) == [200, 409]
        winner = next(body["state"] for code, body in responses if code == 200)
        winners.append(winner)
        if winner == "PAID":
            assert ok(path)["stock"] == 22
            refund = f"/api/orders/{oid}/refund"
            for _ in range(2):
                assert ok(refund, "POST", token=buyer)["state"] == "REFUNDED"
            assert pay()[1]["state"] == "REFUNDED"
            sequence = "PENDING,PAID,REFUNDED"
        else:
            assert winner == "CANCELLED" and abort()[1]["state"] == "CANCELLED"
            sequence = "PENDING,CANCELLED"
        assert ok(path)["stock"] == 25
        assert sql(f"SELECT GROUP_CONCAT(state ORDER BY id) FROM outbox WHERE order_id='{oid}'") == sequence
    assert sql(f"SELECT COUNT(*), SUM(quantity) FROM stock_receipts WHERE product_id={sku}") == "1\t5"
    result = {"initial": 20, "received": 5, "final_available": 25, "held": 0,
              "ordered_winners": winners[:2], "concurrent_winners": winners[2:],
              "late_old_revision_refill": True, "unit_price_cents": 1999}
    save("trade-invariants.json", result)
    print(result)


if __name__ == "__main__":
    main()
