# Case study — ai-platform

Four portfolio services already worked on their own. This one is about what happens at the
edge in front of them: who is allowed in, what a caller is allowed to send, what a reviewer can
see, and what happens when an upstream is missing or dead.

The verified runtime snapshot is published as
[v0.1.0](https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.1.0). This case study
documents that release and the opt-in evidence added immediately afterward.

## The constraint that shaped everything

A stranger must be able to clone this repository and see the whole thing work in one command,
with no account, no key, no upstream service, and no billed call. Everything below follows from
that, including the parts that look like restraint.

The consequence is a split that runs through the repository: the gateway can prove its **edge
contracts** for free, and it can never prove **portfolio behavior** for free, because the
portfolio behavior lives in four repositories this one does not own.

## Why a gateway instead of putting auth on P1

The obvious cheaper move is to add an API key check to production-rag, then copy it into the
other three. It was rejected for three reasons.

**Four copies of a policy are four policies.** The moment authentication lives in each service,
the key format, the 401 body, the header name, and the rotation story drift apart. A reviewer
comparing P1's 401 to P4's 401 sees two different systems. Here, `{"error", "error_type",
"request_id"}` is one envelope emitted from one place, and every service inherits it whether or
not its own repository has ever heard of it.

**The upstreams have to stay independently runnable.** Each of P1-P4 is a portfolio artifact in
its own right: clone it, run it, review it, no gateway involved. Pushing platform concerns down
into them would make each one worse at the job it exists to do, and would couple four release
cadences to one policy decision.

**The edge is the honest place for edge policy.** Rate limits, body caps, request correlation,
and credential redaction are properties of *the boundary*, not of retrieval or of orchestration.
Putting them in the gateway is not just tidier — it is the only place where the limit is
actually enforced once per caller instead of once per hop.

The cost is real and stated: one more process, one more failure mode, and a rewrite table that
must stay in sync with four upstream route contracts. That table is a documented contract in the
README and is exercised by tests for all four prefixes, so drift shows up as a red build rather
than as a 404 during a demo.

## Why `/health` is open and `/v1/*` is not

`/health` answers one question — is this process alive — and it answers it to anyone. That is
what makes it useful: a container orchestrator, a compose healthcheck, a load balancer, and a
reviewer with `curl` all need it *before* they have credentials, and an unauthenticated liveness
probe is the standard every one of those tools expects. It returns `{"status", "service"}` and
nothing else, so an open probe leaks nothing an attacker could not learn by connecting.

Everything under `/v1/*` is different: it either reaches an upstream or describes the platform's
shape. `/v1/platform/status` is protected for exactly that reason — it is the most tempting
route to leave open, because it renders nicely and proves the system works, and it is precisely
the route that tells an unauthenticated caller which upstreams exist and which are reachable.
That is reconnaissance, so it takes a key.

The console at `/` is the deliberate exception, and it is narrow: it renders the *same* snapshot
server-side, on a route that performs no proxying and accepts no input. It exists so the free
path has something a human can look at. It never shows an upstream response body, an upstream
URL, or a key.

`dev-local` is a public fixture, not a credential, and [ADR-0001](adr/0001-demo-key.md) records
that choice with its blast radius. A default key that is documented in the README as fake is
safer than a default key that looks real, and far safer than no auth at all.

## Why the in-memory rate limit is honest

The limiter is a fixed window in a Python dict behind a lock. No Redis, no token bucket, no
sliding log. This is a deliberate stopping point, not an unfinished one.

Adding Redis would buy correctness across replicas and cost the entire premise: a reviewer would
need infrastructure running before the first request succeeds, and CI would need a service
container to test a policy that is fifty lines of arithmetic. The free path would stop being
free to protect a demo that serves one process.

So the limit is exactly what it claims: **per key, per process, fixed window**, returning a typed
429 with `Retry-After`. Counters are not shared across replicas, and the README says so in the
sentence next to the configuration table rather than in a footnote. Behind two replicas a caller
gets roughly twice the configured rate — that is a real limitation, and naming it is cheaper
than a distributed store that would be under-tested here anyway.

What the design does buy is that the *shape* is right. The limiter is injected as a FastAPI
dependency with an injectable clock, so the tests advance time instead of sleeping, and the
window boundary is asserted rather than waited for. Swapping the backing store later changes one
class and no route. Distributed limiting stays PLANNED, in writing, where a reviewer can find it.

## Why the default compose is gateway-only

`docker compose up --build` starts one container. It does not start P1-P4, and there is no
submodule, no vendored source, and no `COPY ../production-rag` anywhere in the build.

The alternative — a compose file that brings up all five services — fails in the two ways that
matter. It would make the default experience depend on four sibling checkouts existing at the
right relative paths, so the advertised one-command path would break for everyone who cloned
only this repository. And it would quietly turn a portfolio of five independent systems into one
monorepo with five directories, which is the opposite of what the series is demonstrating.

The `portfolio` profile exists in `docker-compose.yml` for operators who *do* have the siblings
checked out. It references their build contexts by relative path; it never copies their code.
It is opt-in, it is not a CI gate, and `docs/SHIP.md` states plainly that CI has never built
those four images.

The same logic governs the tests. Default `pytest` mocks every socket, and CI runs with all four
upstream URLs and every provider key set to the empty string — so if the code ever starts
quietly needing a credential or a live service, the build goes red instead of a cloner finding
out. The live end-to-end suite is marked `e2e`, deselected by default, and skipped unless
`RUN_PORTFOLIO_E2E=1` *and* all four URLs are set. It is real evidence when a human runs it
against services they started; it is never evidence that this repository operates anything.

## What the evidence actually shows

![The status console on the free path: gateway up, all four upstreams unconfigured](assets/ui-status-unconfigured.png)

*Gateway-only free path. Four unconfigured upstreams, gateway up, request id visible in the
footer. The API key in this environment is the fake `dev-local` fixture.*

![The same console with one upstream reporting up](assets/ui-status-partial.png)

*The same console with one upstream pointed at a local stub that answers `/health`. It shows the
`up` badge rendering; it is not P1, and no portfolio service ran to produce it.*

Both files are generated by `python scripts/capture_ui.py`, which starts the gateway itself on an
ephemeral loopback port with empty upstream URLs, pins the viewport and the request id, and
prints a SHA-256 digest so a second run can be compared byte for byte. A change to the template
or the stylesheet refreshes these images in the same pull request, which makes a stale screenshot
provable rather than arguable.

## What this repository does not claim

It does not run P1-P4. It does not carry production traffic. It has no hosted deployment, no TLS
termination, and no key rotation automation. It does not show that routing four AI systems
through one edge improves any answer. Those are named as absent here and in
[SHIP.md](SHIP.md) rather than implied by a diagram.
