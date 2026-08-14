# Rate limiter matrix — memory vs Redis

Free-path default is **memory**. Redis is opt-in and **not** required on Vercel.

| Aspect | Memory (`InMemoryLimiter`) | Redis (`RedisLimiter`) |
| --- | --- | --- |
| Env | `GATEWAY_REDIS_URL` empty (default) | `GATEWAY_REDIS_URL=redis://…` |
| Install | core deps | optional extra `.[redis]` |
| Scope in `/metrics` | `process` | `deployment` |
| Window | fixed; default from policy **30 / 60s** | same fixed window, shared store |
| Per-key policy file | yes (default + `keys` map) | default limit from policy/spec (shared script) |
| Failure mode | never network-fails | **fail-open** + `unavailable_total` when store down |
| CI | always exercised | stub client always; real server only if `REDIS_URL` set |
| Public host claim | process-scoped 429 only | must not claim global 429 while URL unset |

## Skip rule

```text
REDIS_URL unset → integration test skipped (not failed)
```

Do not add a Redis service container to default CI. Do not set `GATEWAY_REDIS_URL` on the
public Vercel project unless the captain intentionally wants a shared window.

## Related

- [ADR-0002](adr/0002-rate-limiter-backend.md)
- `tests/test_redis_limiter.py`
- `config/quota_policy.json` (policy-as-data for the free path)
