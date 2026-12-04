# Egress

`consent_signup.egress` pins each account to one proxy for its whole life. It is the queue half of
#25: one egress is chosen and health-checked per account, and this module distributes that pool
across the accounts waiting to run.

It does not launch a browser, rotate per request or test a proxy over the network. The health check
is passed in as a function, so #25 owns the network call and this module stays testable offline.

## The switch

```json
{ "egress": { "mode": "direct", "proxies_file": "data/proxies.txt" } }
```

- `direct` never opens the proxy file, even if one is configured. The plan is empty.
- `proxy` reads the pool, removes dead entries, pins every account and writes
  `data/egress.state.json`.

A bad mode is `E-EGRESS-INVALID`.

## The formula

With `M` accounts and `N` live proxies:

```text
share = ceil(M / N)
base, extra = divmod(M, N)
proxy(i) gets base + 1 accounts when i < extra, otherwise base
```

The remainder goes to the first proxies. The `ceil` matters: 11 accounts over 10 proxies gives the
first proxy two accounts and the other nine one each, not 1.1 accounts anywhere and not five proxies
with two each.

| Proxies | Accounts | Accounts per proxy | Proxies used |
| --- | --- | --- | --- |
| 10 | 10 | 1 | 10 |
| 10 | 20 | 2 | 10 |
| 1 | 20 | 20 | 1 |
| 3 | 2 | 1 | 2 (one idle) |
| 2 | 10 | 5 | 2 |
| 10 | 11 | one proxy 2, nine 1 | 10 |

Assignments follow the order the accounts are given, so a queue is allocated front to back. The
mapping is saved and reused on restart even if the queue comes back in a different order: the saved
plan wins, and only a queue whose members have changed is re-planned.

## The proxy file

`data/proxies.txt`, one endpoint per line, `#` comments and blank lines ignored:

```text
# home pool
http://user:pass@10.0.0.1:8080
socks5://10.0.0.2:1080
https://user:pass@proxy.example:443
```

A scheme and a port are required. Credentials are allowed, moved to the vault at import time in the
full flow, and never shown again: `Proxy.label` is `scheme://host:port`, `repr(proxy)` hides the
password, and the state file contains labels only. If you keep credentials in the file, make it
`chmod 600` and keep it out of git; `data/` is already ignored.

## Dead proxies and mid-account loss

- A proxy that fails the health check is removed **before** allocation. The count is reported once
  (`dropped`). It is not retried silently.
- The proxy pinned to an account is used until that account leaves. If it dies mid-account,
  `assert_sticky` raises `E-EGRESS-LOST` and the run pauses. The pin is unchanged: the tool does not
  hop to another proxy, because that is exactly the per-request rotation that links accounts.

## State file

```json
{
  "mode": "proxy",
  "share": 2,
  "proxy_count": 10,
  "dropped": 0,
  "assignments": {
    "3f2b1a2c-...": "http://10.0.0.1:8080"
  }
}
```

`Allocation.save()` writes a temporary sibling and replaces the target, so a crash cannot leave a
half-written plan. A missing or corrupt file is `E-EGRESS-STATE`.

## Python

```python
from consent_signup.egress import plan

allocation = plan(
    "proxy",
    ["account-0", "account-1", "account-2"],
    proxies_file="data/proxies.txt",
    health=check_proxy,  # from #25; None means "treat all as live"
)
label = allocation.assert_sticky("account-0", live_labels)
```

## CLI

```console
$ consent-signup --egress
state      data/egress.state.json
mode       proxy
proxies    10
share      2
dropped    0
  account-0  http://10.0.0.1:8080
  account-1  http://10.0.0.1:8080
```

`--egress PATH` reads another state file; `--json` emits the same object. Only labels are printed.
