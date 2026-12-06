# Egress

Two modules share the work:

- `consent_signup.egress` pins each account to one proxy for its whole life. It distributes a
  pool across the accounts waiting to run and never tests one over the network.
- `consent_signup.egress_health` proves the chosen route before the first step: direct, one
  proxy, or an existing VPN tunnel. A route that cannot be proven is refused, and the route is
  fixed for the run.

Neither launches a browser or rotates per request.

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

## Health check before the first step (#25)

The operator picks one route. It is checked once, before anything is typed, and cannot change
for the rest of the run.

```json
{ "egress": { "mode": "direct" } }
{ "egress": { "mode": "vpn" } }
{ "egress": { "mode": "proxy", "proxy": {
    "scheme": "http", "host": "10.0.0.1", "port": 8080,
    "username": "user", "password_ref": "consent-signup/egress" } } }
```

The password is passed in from the vault at check time; it is never read from the config file,
and a proxy URL that carries one is refused.

| Mode | What is proven |
| --- | --- |
| `direct` | one probe over the normal connection |
| `proxy` | a probe over the proxy, compared with the direct exit IP |
| `vpn` | a local tunnel interface is up, then one probe |

VPN mode is the weakest of the three and says so. It can prove that an interface whose name
looks like a tunnel is up and that traffic flows; it cannot prove that this traffic uses that
interface, because a split tunnel may route only some destinations. The command prints the
matched interface name and a `note` line, so the operator can judge. Proxy mode does not have
this gap: it compares the exit IP with the direct route and refuses a silent fallback.

A proxy that reports the same exit IP as the direct route is refused: that is a silent
fallback, not a working proxy. VPN mode only reads interface names; it never starts, stops or
reconfigures a service, and it never shells out.

```python
from consent_signup.egress_health import EgressChoice, RunEgress, check

choice = EgressChoice.from_config(payload, password=vault_value)
run_egress = RunEgress(choice, check(choice))
run_egress.checkpoint()  # {"mode": "proxy", "endpoint": "http://10.0.0.1:8080", ...}
```

The checkpoint records the mode, the credential-free endpoint label, the exit IP and the exit
country. It never records a username or a password. `RunEgress.assert_unchanged` refuses a
different route mid-run.

The probe endpoint is `https://api.country.is/` by default: no key, and it answers
`{"ip": ..., "country": ...}`. Set `probe_url` to use another one. A 429 is reported as
`HTTP 429`, so a rate limit is not mistaken for a dead route.

## Check a route from the command line

```console
$ consent-signup --egress-check config.json
mode       direct
endpoint   direct
exit_ip    203.0.113.7
country    NG
$ consent-signup --egress-check dead-proxy.json
E-EGRESS-DOWN: http://127.0.0.1:1 did not answer the probe: URLError
$ consent-signup --egress-check vpn.json
mode       vpn
endpoint   vpn
exit_ip    203.0.113.7
country    NG
tunnel     wg0
note       a tunnel interface is up and traffic flows; this cannot prove the traffic uses it
```

Exit `0` proven, `3` refused (`E-EGRESS-DOWN`, `E-NETWORK-NO-TUNNEL`, or a missing keyring
secret), `2` for a bad file or a config error (`E-EGRESS-CONFIG`). A config file with a byte-order
mark, as Notepad writes one, is read correctly. The password named by `password_ref` is read from
the OS keyring; it is never read from the file, and a proxy URL that carries one is refused.

| Refusal | When |
| --- | --- |
| `E-EGRESS-DOWN` | the proxy did not answer, timed out, or reported the direct exit IP |
| `E-NETWORK-NO-TUNNEL` | `vpn` mode and no interface matched `wireguard`, `wg`, `tun`, `tap`, `vpn` or `tailscale` |
| `E-EGRESS-FIXED` | the route changed after the run started |
| `E-EGRESS-CONFIG` | bad mode, a proxy without an endpoint, or a credential in the config |
