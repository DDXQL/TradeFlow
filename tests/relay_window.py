"""On an isolated stack, hold one outbox row between Kafka ACK and sent_at."""
import subprocess
from contextlib import contextmanager

from support import account, buy, compose, eventually, product, ready, ROOT, save, sql, unique

LEASE = "lease:outbox"


def redis(*args):
    return compose("exec", "-T", "redis", "redis-cli", "--raw", *args)


def release(owner):
    redis("EVAL", "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) end return 0",
          "1", LEASE, owner)


@contextmanager
def owned_lease():
    owner = unique()
    eventually(lambda: redis("SET", LEASE, owner, "NX", "EX", "60") == "OK", 40)
    try:
        yield owner
    finally:
        release(owner)


@contextmanager
def hold_sent_marker(event):
    session = subprocess.Popen(
        ["docker", "compose", "exec", "-T", "db", "sh", "-c",
         'MYSQL_PWD="$MYSQL_PASSWORD" mysql -utradeflow -NB --unbuffered tradeflow'],
        cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        session.stdin.write(f"BEGIN; SELECT id FROM outbox WHERE id={event} FOR UPDATE;\n")
        session.stdin.flush()
        assert session.stdout.readline().strip() == str(event)
        yield
    finally:
        session.communicate("ROLLBACK;\n", timeout=10)


def main():
    ready()
    buyer, admin = account(), account(True)
    sku = product(admin, 2, "投递窗口")
    observed = {}
    for crash in (False, True):
        successor = unique()
        try:
            with owned_lease() as gate:
                status, order = buy(buyer, sku)
                assert status == 200
                event = int(sql(f"SELECT id FROM outbox WHERE order_id='{order['id']}'"))
                check = (f"SELECT COUNT(*) FROM audit_events a JOIN outbox o ON o.id=a.event_id "
                         f"WHERE o.id={event} AND o.sent_at IS NULL")
                with hold_sent_marker(event):
                    release(gate)
                    eventually(lambda: sql(check) == "1")
                    if crash:
                        compose("kill", "-s", "SIGKILL", "app")
                    else:
                        # The original relay is still waiting in UPDATE. Let its actual TTL elapse.
                        eventually(lambda: redis("SET", LEASE, successor, "NX", "EX", "60") == "OK", 35)
            if crash:
                compose("start", "app")
                ready()
            eventually(lambda: sql(f"SELECT COUNT(*) FROM outbox WHERE id={event} AND sent_at IS NOT NULL") == "1")
            if not crash:
                assert redis("GET", LEASE) == successor
            assert sql(f"SELECT COUNT(*) FROM audit_events WHERE event_id={event}") == "1"
            observed["kill_after_delivery" if crash else "expired_owner"] = {
                "event": event, "audited_while_unsent": True, "eventually_marked_sent": True,
                "audit_rows": 1, **({} if crash else {"successor_lease_preserved": True})}
        finally:
            release(successor)
            if crash:
                compose("start", "app")
    assert sql(f"SELECT stock FROM products WHERE id={sku}") == "0"
    save("relay-window.json", observed)
    print(observed)


if __name__ == "__main__":
    main()
