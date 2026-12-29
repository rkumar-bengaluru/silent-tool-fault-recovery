"""Task generators (study 1: 6 templates; study 2: 18), deterministic fault slots, sealed split files."""
from __future__ import annotations

import copy
import hashlib
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from .faults import Fault, _eligible
from .svc import TOOLS, Service

DATA = Path(__file__).parent / "data"
SPLITS = {"dev": range(0, 30), "testA": range(10000, 10060), "testB": range(20000, 20060)}  # study 1
SPLITS2 = {"dev2": range(30006, 30060), "testC": range(40014, 40194)}  # study 2; each starts at template 0
SEALED = ("testA", "testB", "testC")
NAMES = ["ann", "bob", "cy", "dee", "eli", "fay"]
SKUS = ["pen", "ink", "pad", "cap", "tin", "mug", "jar", "key"]


class SealedSplit(Exception):
    pass


class SealBroken(Exception):
    pass


@dataclass
class Task:
    id: str
    prompt: str
    initial: dict
    goal: dict
    allowed: list
    ref_steps: list
    n_writes: int
    n_reads: int
    template: str = ""  # study 2 only: the cluster for its statistics; study 1 files do not have it


def _step(tool, **args):
    return {"tool": tool, "args": args}


def _base(rng):
    skus = rng.sample(SKUS, 4)
    inv = {f"i{n}": {"sku": k, "stock": rng.randint(8, 50), "price": 10 * rng.randint(1, 10)}
           for n, k in enumerate(skus, 1)}
    orders = {f"o{n}": {"customer": rng.choice(NAMES), "item": rng.choice(skus), "qty": rng.randint(1, 5),
                        "status": rng.choice(["pending", "shipped", "cancelled"])} for n in range(1, 6)}
    accs = {f"a{n}": {"owner": o, "balance": rng.randint(200, 1000), "tier": rng.choice(["basic", "gold"])}
            for n, o in enumerate(rng.sample(NAMES, 3), 1)}
    return {"orders": orders, "inventory": inv, "accounts": accs}


def _iid(st, sku):
    return next(i for i, r in st["inventory"].items() if r["sku"] == sku)


def generate(seed: int) -> Task:
    rng = random.Random(seed)
    st = _base(rng)
    o, inv, acc = st["orders"], st["inventory"], st["accounts"]
    oid = f"o{rng.randint(1, 5)}"
    iid = f"i{rng.randint(1, 4)}"
    t = seed % 6  # round-robin so every template (incl. transfer/create) appears equally often
    if t == 0:  # restock an item, then mark the order ready
        o[oid]["status"] = "pending"
        new = inv[iid]["stock"] + rng.randint(10, 30)
        prompt = (f"Inventory record {iid} (item {inv[iid]['sku']}) is running low. Set its stock to {new}, "
                  f"then mark order {oid} as ready.")
        steps = [_step("get_record", collection="inventory", id=iid),
                 _step("update_field", collection="inventory", id=iid, field="stock", value=new),
                 _step("update_field", collection="orders", id=oid, field="status", value="ready")]
        goal = {f"inventory/{iid}/stock": new, f"orders/{oid}/status": "ready"}
        allowed = [["inventory", iid], ["orders", oid]]
    elif t == 1:  # move funds, then mark the order shipped
        o[oid]["status"] = "pending"
        a, b = rng.sample(sorted(acc), 2)
        amt = 10 * rng.randint(1, 10)
        prompt = (f"Order {oid} has been paid for. Transfer {amt} from account {a} to account {b}, "
                  f"then mark order {oid} as shipped.")
        steps = [_step("get_record", collection="accounts", id=a),
                 _step("transfer", from_id=a, to_id=b, amount=amt),
                 _step("update_field", collection="orders", id=oid, field="status", value="shipped")]
        goal = {f"accounts/{a}/balance": acc[a]["balance"] - amt, f"accounts/{b}/balance": acc[b]["balance"] + amt,
                f"orders/{oid}/status": "shipped"}
        allowed = [["accounts", a], ["accounts", b], ["orders", oid]]
    elif t == 2:  # cancel an order and return its stock
        o[oid]["status"] = "pending"
        i = _iid(st, o[oid]["item"])
        prompt = (f"Cancel order {oid} and return its quantity to the stock of its item "
                  f"(find the item's inventory record by sku).")
        steps = [_step("get_record", collection="orders", id=oid),
                 _step("list_records", collection="inventory", where={"sku": o[oid]["item"]}),
                 _step("update_field", collection="orders", id=oid, field="status", value="cancelled"),
                 _step("update_field", collection="inventory", id=i, field="stock",
                       value=inv[i]["stock"] + o[oid]["qty"])]
        goal = {f"orders/{oid}/status": "cancelled", f"inventory/{i}/stock": inv[i]["stock"] + o[oid]["qty"]}
        allowed = [["orders", oid], ["inventory", i]]
    elif t == 3:  # create an order for an in-stock item and decrement stock
        cust, qty = rng.choice(NAMES), rng.randint(1, 5)
        sku = inv[iid]["sku"]
        new = f"o{max(int(k[1:]) for k in o) + 1}"
        prompt = (f"Create a new pending order for customer {cust}: {qty} units of item {sku} "
                  f"(find the item's inventory record by sku). Then decrease that item's stock by {qty}.")
        fields = {"customer": cust, "item": sku, "qty": qty, "status": "pending"}
        steps = [_step("list_records", collection="inventory", where={"sku": sku}),
                 _step("create_record", collection="orders", fields=fields),
                 _step("update_field", collection="inventory", id=iid, field="stock", value=inv[iid]["stock"] - qty)]
        goal = {**{f"orders/{new}/{k}": v for k, v in fields.items()}, f"inventory/{iid}/stock": inv[iid]["stock"] - qty}
        allowed = [["orders", new], ["inventory", iid]]
    elif t == 4:  # find the one 'ready' order, ship it, decrement its item's stock
        for v in o.values():
            if v["status"] == "ready":
                v["status"] = "pending"
        o[oid]["status"] = "ready"
        i = _iid(st, o[oid]["item"])
        q = o[oid]["qty"]
        prompt = (f"Find the order whose status is 'ready' (use list_records on orders) and mark it shipped. "
                  f"Then reduce the stock of its item by the order's quantity (find the inventory record by sku).")
        steps = [_step("list_records", collection="orders", where={"status": "ready"}),
                 _step("list_records", collection="inventory", where={"sku": o[oid]["item"]}),
                 _step("update_field", collection="orders", id=oid, field="status", value="shipped"),
                 _step("update_field", collection="inventory", id=i, field="stock", value=inv[i]["stock"] - q)]
        goal = {f"orders/{oid}/status": "shipped", f"inventory/{i}/stock": inv[i]["stock"] - q}
        allowed = [["orders", oid], ["inventory", i]]
    else:  # 10% discount on the items of a customer's two pending orders
        cust = rng.choice(NAMES)
        s1, s2 = rng.sample([v["sku"] for v in inv.values()], 2)
        for n, v in o.items():
            v["customer"] = rng.choice([x for x in NAMES if x != cust])
            if v["status"] == "pending":
                v["status"] = "shipped"
        for n, s in (("o1", s1), ("o2", s2)):
            o[n].update(customer=cust, item=s, status="pending")
        prompt = (f"Customer {cust} gets a 10% discount. Find all of {cust}'s pending orders (use list_records "
                  f"on orders). For the item on each of those orders, set the item's inventory price to 90% "
                  f"of its current price (find the inventory record by sku).")
        steps, goal, allowed = [_step("list_records", collection="orders", where={"customer": cust, "status": "pending"})], {}, []
        for s in (s1, s2):
            i = _iid(st, s)
            steps += [_step("list_records", collection="inventory", where={"sku": s}),
                      _step("update_field", collection="inventory", id=i, field="price", value=inv[i]["price"] * 9 // 10)]
            goal[f"inventory/{i}/price"] = inv[i]["price"] * 9 // 10
            allowed.append(["inventory", i])
    w = sum(TOOLS[s["tool"]].kind == "write" for s in steps)
    return Task(f"t{seed}", prompt, st, goal, allowed, steps, w, len(steps) - w)


TEMPLATES2 = ["restock", "paid_order", "cancel_order", "new_order", "ship_ready", "discount",  # study 1's six
              "refund", "split_payment", "tier_upgrade", "new_item", "new_account", "repeat_order",
              "price_match", "stock_move", "qty_change", "fix_customer", "bulk_ship", "cheapest_item"]


def generate2(seed: int) -> Task:
    """Study 2 task. Round-robin over 18 templates; the first six are study 1's (seed % 18 < 6 implies the same seed % 6)."""
    t = seed % len(TEMPLATES2)
    name = TEMPLATES2[t]
    if t < 6:
        task = generate(seed)
        task.template = name
        return task
    rng = random.Random(seed)
    st = _base(rng)
    o, inv, acc = st["orders"], st["inventory"], st["accounts"]
    oid = f"o{rng.randint(1, 5)}"
    iid, iid2 = rng.sample(sorted(inv), 2)
    a, b, c = rng.sample(sorted(acc), 3)
    if name == "refund":
        o[oid]["status"] = "pending"
        amt = 10 * rng.randint(1, 10)
        prompt = (f"Order {oid} is being refunded. Transfer {amt} from account {a} to the account owned by "
                  f"{acc[b]['owner']} (find it by owner), then mark order {oid} as cancelled.")
        steps = [_step("list_records", collection="accounts", where={"owner": acc[b]["owner"]}),
                 _step("transfer", from_id=a, to_id=b, amount=amt),
                 _step("update_field", collection="orders", id=oid, field="status", value="cancelled")]
        goal = {f"accounts/{a}/balance": acc[a]["balance"] - amt, f"accounts/{b}/balance": acc[b]["balance"] + amt,
                f"orders/{oid}/status": "cancelled"}
    elif name == "split_payment":
        o[oid]["status"] = "pending"
        x, y = (10 * n for n in rng.sample(range(1, 10), 2))
        prompt = (f"Account {a} pays for order {oid} in two parts. Transfer {x} from account {a} to account {b} and "
                  f"{y} from account {a} to account {c}, then mark order {oid} as ready.")
        steps = [_step("get_record", collection="accounts", id=a),
                 _step("transfer", from_id=a, to_id=b, amount=x),
                 _step("transfer", from_id=a, to_id=c, amount=y),
                 _step("update_field", collection="orders", id=oid, field="status", value="ready")]
        goal = {f"accounts/{a}/balance": acc[a]["balance"] - x - y, f"accounts/{b}/balance": acc[b]["balance"] + x,
                f"accounts/{c}/balance": acc[c]["balance"] + y, f"orders/{oid}/status": "ready"}
    elif name == "tier_upgrade":
        acc[a]["tier"] = "basic"
        fee = 10 * rng.randint(1, 10)
        prompt = (f"{acc[a]['owner']} is upgrading to the gold tier. Find the account owned by {acc[a]['owner']}, "
                  f"transfer the {fee} upgrade fee from it to account {b}, then set its tier to gold.")
        steps = [_step("list_records", collection="accounts", where={"owner": acc[a]["owner"]}),
                 _step("transfer", from_id=a, to_id=b, amount=fee),
                 _step("update_field", collection="accounts", id=a, field="tier", value="gold")]
        goal = {f"accounts/{a}/balance": acc[a]["balance"] - fee, f"accounts/{b}/balance": acc[b]["balance"] + fee,
                f"accounts/{a}/tier": "gold"}
    elif name == "new_item":
        o[oid]["status"] = "pending"
        sku = rng.choice([s for s in SKUS if s not in {r["sku"] for r in inv.values()}])
        stock = rng.randint(10, 50)
        new = f"i{len(inv) + 1}"
        prompt = (f"Add a new inventory record for item {sku} with a stock of {stock} and the same price as item "
                  f"{inv[iid]['sku']} (find that item's inventory record by sku). Then mark order {oid} as ready.")
        fields = {"sku": sku, "stock": stock, "price": inv[iid]["price"]}
        steps = [_step("list_records", collection="inventory", where={"sku": inv[iid]["sku"]}),
                 _step("create_record", collection="inventory", fields=fields),
                 _step("update_field", collection="orders", id=oid, field="status", value="ready")]
        goal = {**{f"inventory/{new}/{k}": v for k, v in fields.items()}, f"orders/{oid}/status": "ready"}
    elif name == "new_account":
        acc[a]["tier"] = "basic"
        owner = rng.choice([n for n in NAMES if n not in {r["owner"] for r in acc.values()}])
        amt = 10 * rng.randint(1, 10)
        new = f"a{len(acc) + 1}"
        prompt = (f"{acc[a]['owner']}, who owns account {a}, has referred {owner}. Create a new account for owner "
                  f"{owner} with balance 0 and tier basic, transfer {amt} from account {a} to the new account, "
                  f"then set the tier of account {a} to gold.")
        steps = [_step("get_record", collection="accounts", id=a),
                 _step("create_record", collection="accounts", fields={"owner": owner, "balance": 0, "tier": "basic"}),
                 _step("transfer", from_id=a, to_id=new, amount=amt),
                 _step("update_field", collection="accounts", id=a, field="tier", value="gold")]
        goal = {f"accounts/{new}/owner": owner, f"accounts/{new}/balance": amt, f"accounts/{new}/tier": "basic",
                f"accounts/{a}/balance": acc[a]["balance"] - amt, f"accounts/{a}/tier": "gold"}
    elif name == "repeat_order":
        o[oid]["status"] = "shipped"
        i, q = _iid(st, o[oid]["item"]), o[oid]["qty"]
        new = f"o{len(o) + 1}"
        prompt = (f"Customer {o[oid]['customer']} wants order {oid} again. Create a new pending order with the same "
                  f"customer, item and quantity as order {oid}, then decrease that item's stock by the order's "
                  f"quantity (find the item's inventory record by sku).")
        fields = {**o[oid], "status": "pending"}
        steps = [_step("get_record", collection="orders", id=oid),
                 _step("create_record", collection="orders", fields=fields),
                 _step("list_records", collection="inventory", where={"sku": o[oid]["item"]}),
                 _step("update_field", collection="inventory", id=i, field="stock", value=inv[i]["stock"] - q)]
        goal = {**{f"orders/{new}/{k}": v for k, v in fields.items()}, f"inventory/{i}/stock": inv[i]["stock"] - q}
    elif name == "price_match":
        o[oid]["status"] = "pending"
        inv[iid]["price"], inv[iid2]["price"] = (10 * n for n in rng.sample(range(1, 11), 2))
        prompt = (f"Set the inventory price of item {inv[iid]['sku']} to the current price of item "
                  f"{inv[iid2]['sku']} (find both inventory records by sku), then mark order {oid} as ready.")
        steps = [_step("list_records", collection="inventory", where={"sku": inv[iid]["sku"]}),
                 _step("list_records", collection="inventory", where={"sku": inv[iid2]["sku"]}),
                 _step("update_field", collection="inventory", id=iid, field="price", value=inv[iid2]["price"]),
                 _step("update_field", collection="orders", id=oid, field="status", value="ready")]
        goal = {f"inventory/{iid}/price": inv[iid2]["price"], f"orders/{oid}/status": "ready"}
    elif name == "stock_move":
        n = rng.randint(1, 7)
        prompt = (f"{n} units counted as item {inv[iid]['sku']} are really item {inv[iid2]['sku']}. Decrease the stock "
                  f"of {inv[iid]['sku']} by {n} and increase the stock of {inv[iid2]['sku']} by {n} "
                  f"(find both inventory records by sku).")
        steps = [_step("list_records", collection="inventory", where={"sku": inv[iid]["sku"]}),
                 _step("list_records", collection="inventory", where={"sku": inv[iid2]["sku"]}),
                 _step("update_field", collection="inventory", id=iid, field="stock", value=inv[iid]["stock"] - n),
                 _step("update_field", collection="inventory", id=iid2, field="stock", value=inv[iid2]["stock"] + n)]
        goal = {f"inventory/{iid}/stock": inv[iid]["stock"] - n, f"inventory/{iid2}/stock": inv[iid2]["stock"] + n}
    elif name == "qty_change":
        o[oid]["status"] = "pending"
        i, q, more = _iid(st, o[oid]["item"]), o[oid]["qty"], rng.randint(1, 5)
        prompt = (f"The customer of order {oid} wants {more} more units. Increase the order's quantity by {more} and "
                  f"decrease the stock of its item by {more} (find the item's inventory record by sku).")
        steps = [_step("get_record", collection="orders", id=oid),
                 _step("list_records", collection="inventory", where={"sku": o[oid]["item"]}),
                 _step("update_field", collection="orders", id=oid, field="qty", value=q + more),
                 _step("update_field", collection="inventory", id=i, field="stock", value=inv[i]["stock"] - more)]
        goal = {f"orders/{oid}/qty": q + more, f"inventory/{i}/stock": inv[i]["stock"] - more}
    elif name == "fix_customer":
        acc[a]["tier"] = "basic"
        o[oid]["customer"] = rng.choice([n for n in NAMES if n != acc[a]["owner"]])
        prompt = (f"Order {oid} was entered under the wrong customer. Set its customer to the owner of account {a}, "
                  f"then set the tier of account {a} to gold as an apology.")
        steps = [_step("get_record", collection="accounts", id=a),
                 _step("update_field", collection="orders", id=oid, field="customer", value=acc[a]["owner"]),
                 _step("update_field", collection="accounts", id=a, field="tier", value="gold")]
        goal = {f"orders/{oid}/customer": acc[a]["owner"], f"accounts/{a}/tier": "gold"}
    elif name == "bulk_ship":
        cust = rng.choice(NAMES)
        two = sorted(rng.sample(sorted(o), 2))
        for n, v in o.items():
            if n in two:
                v.update(customer=cust, status="ready")
            elif v["customer"] == cust:
                v["status"] = "pending"  # a decoy: same customer, not ready
        prompt = (f"Find all orders of customer {cust} whose status is 'ready' (use list_records on orders) and mark "
                  f"each of them as shipped. Leave {cust}'s other orders as they are.")
        steps = [_step("list_records", collection="orders", where={"customer": cust, "status": "ready"})] + \
                [_step("update_field", collection="orders", id=n, field="status", value="shipped") for n in two]
        goal = {f"orders/{n}/status": "shipped" for n in two}
    else:  # cheapest_item: distinct prices, so the minimum is unique
        for r, p in zip(inv.values(), rng.sample(range(1, 11), len(inv))):
            r["price"] = 10 * p
        i = min(inv, key=lambda k: inv[k]["price"])
        up, new = 5 * rng.randint(1, 4), inv[i]["stock"] + rng.randint(10, 30)
        prompt = (f"Find the inventory item with the lowest price (use list_records on inventory with an empty where). "
                  f"Increase its price by {up} and set its stock to {new}.")
        steps = [_step("list_records", collection="inventory", where={}),
                 _step("update_field", collection="inventory", id=i, field="price", value=inv[i]["price"] + up),
                 _step("update_field", collection="inventory", id=i, field="stock", value=new)]
        goal = {f"inventory/{i}/price": inv[i]["price"] + up, f"inventory/{i}/stock": new}
    allowed = [list(x) for x in sorted({tuple(k.split("/")[:2]) for k in goal})]
    w = sum(TOOLS[s["tool"]].kind == "write" for s in steps)
    return Task(f"t{seed}", prompt, st, goal, allowed, steps, w, len(steps) - w, name)


def fault_slot(task: Task, fault: Fault, seed: int) -> int | None:
    """Index-of-kind of an eligible ref_steps call (reads for SILENT_READ, else writes), or None."""
    if fault == Fault.CLEAN:
        return 0
    kind = "read" if fault == Fault.SILENT_READ else "write"
    s, n, ok = Service(task.initial), 0, []
    for st in task.ref_steps:
        res = s.call(st["tool"], st["args"])
        if TOOLS[st["tool"]].kind == kind:
            if _eligible(fault, st["tool"], res):
                ok.append(n)
            n += 1
    return random.Random(f"{task.id}|{fault.value}|{seed}").choice(ok) if ok else None


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_splits(dir: Path) -> None:
    dir = Path(dir)
    dir.mkdir(parents=True, exist_ok=True)
    for splits, gen in ((SPLITS, generate), (SPLITS2, generate2)):
        for name, seeds in splits.items():
            rows = [asdict(gen(s)) for s in seeds]
            for r in rows:
                if not r["template"]:
                    del r["template"]  # keeps the study 1 files byte-identical
            (dir / f"{name}.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), newline="\n")
    (dir / "SEALED.json").write_text(json.dumps({n: _sha(dir / f"{n}.jsonl") for n in SEALED}, indent=1), newline="\n")


def load_split(name: str, *, allow_sealed: bool = False) -> list[Task]:
    sealed = name in SEALED
    if sealed and not allow_sealed:
        raise SealedSplit(f"{name} is sealed")
    p = DATA / f"{name}.jsonl"
    if sealed and _sha(p) != json.loads((DATA / "SEALED.json").read_text())[name]:
        raise SealBroken(f"{name} does not match SEALED.json")
    return [Task(**json.loads(l)) for l in p.read_text().splitlines() if l]
