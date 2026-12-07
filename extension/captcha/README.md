# CAPTCHA observer extension (detection-only)

This MV3 extension is the pinned artifact used by the #33 safety checks. It reports visible frame
and container semantics to the local extension worker. It has no permissions, provider endpoint,
credential storage, solver client, token injection or network call.

It does **not** solve a CAPTCHA yet, and the Playwright driver does not load it yet. Those are later
#33 integration steps, after provider and token-channel designs are reviewed. Do not describe this
artifact as a working solver.

`PINNED.json` covers every file in this directory except itself. `verify_extension()` refuses any
missing, extra, changed or linked file before a future browser launch can use the directory.
