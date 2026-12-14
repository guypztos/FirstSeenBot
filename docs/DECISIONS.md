# Design decisions

One entry per decision, in the order they were made. Each records what was chosen,
why, what was rejected, and what it costs. IDs match [PLAN.md](PLAN.md); decisions
D7 to D24 are listed there as recommendations and move here when their step is built.

## D1. uv with a committed lockfile (2026-11-27)
- **Decision:** Dependencies are declared in `pyproject.toml` and pinned exactly,
  including transitive packages, in `uv.lock`. Development tools live in a `dev`
  dependency group, so a production install can leave them out.
- **Why:** The lockfile makes every machine and CI install the same versions. It
  plays the role of a Maven or Gradle lockfile.
- **Rejected:** pip with `requirements.txt`. It has no lock for transitive packages
  unless a second tool generates one, and then two files must be kept in sync.
- **Trade-off:** Anyone who builds the project must install uv first.

## D2. src layout, installed into the virtual environment (2026-11-27)
- **Decision:** Application code lives in `src/firstseen/`. uv builds it with its own
  build backend (`uv_build`) and installs it into `.venv` in editable mode.
- **Why:** Tests import the installed package, exactly as production will. With a
  flat layout Python would import the folder in the working directory, which can
  hide a packaging mistake until deployment.
- **Rejected:** Flat layout (`firstseen/` at the repo root); and hatchling as the
  build backend, which is equally capable but one more tool to know.
- **Trade-off:** One extra directory level.

## D3. Strict gates: ruff rules, mypy strict on tests, warnings as errors (2026-11-27)
- **Decision:** ruff checks rule sets `E F W I B UP SIM RUF ASYNC DTZ` with a line
  length of 100. mypy runs in strict mode over `src` and `tests`. pytest treats every
  warning as an error and rejects unknown markers and config keys.
- **Why:** `ASYNC` flags blocking calls inside async functions and `DTZ` forbids
  timezone-naive datetimes, the two mistakes most likely in a polling service that
  stores timestamps. A forgotten `await` is only a `RuntimeWarning` in Python, so
  without warnings-as-errors it would pass silently.
- **Evidence:** A throwaway test with `asyncio.sleep(0)` and no `await` failed both
  mypy (`unused-coroutine`) and pytest (`coroutine 'sleep' was never awaited`).
- **Rejected:** ruff's security rule set (`S`): it flags every `assert` in the tests,
  which would need a blanket exemption.
- **Trade-off:** Test functions need type annotations (`-> None`). A deprecation
  warning from a library can break the build until it is explicitly allowed.

## D4. Local Postgres 18, Debian-based image (2026-11-27)
- **Decision:** `compose.yaml` runs `postgres:18`, published on `127.0.0.1` only.
- **Why:** Same engine and major version as production (the Neon project runs 18),
  so a query or migration that works locally is not surprised by a version
  difference. The Debian image uses the same C library family as Neon, so text sorts
  the same way in both; the smaller alpine image does not.
- **Detail:** From version 18 the image stores data in a per-version folder
  (`/var/lib/postgresql/18/docker`), so the volume is mounted at `/var/lib/postgresql`
  and not at `/var/lib/postgresql/data` as in older guides.
- **Evidence:** `select version()` returned PostgreSQL 18.7, and a table created
  before `make db-down` was still there after `make db-up`.
- **Trade-off:** Larger image than alpine. When Neon is upgraded to a new major
  version, the image tag must be changed by hand.

## D5. One-week cooldown on new releases (2026-11-27)
- **Decision:** `exclude-newer` in `pyproject.toml` makes uv ignore anything published
  after a fixed date, set one week back when dependencies are added or upgraded.
- **Why:** A compromised or broken release is usually caught within days. Waiting a
  week keeps such a release out of the lockfile.
- **Evidence:** httpx 0.29.0 was published on 2026-11-26. The lock resolved to 0.28.1.
- **Rejected:** Always taking the newest release.
- **Trade-off:** Fixes arrive a week late unless the date is moved by hand.

## D6. Async tests with anyio's pytest plugin, HTTP faked with httpx transports (2026-11-27)
- **Decision:** Async tests carry `pytest.mark.anyio` and run on asyncio only (the
  `anyio_backend` fixture in `tests/conftest.py`). HTTP is faked with transports that
  ship with httpx: `ASGITransport` to call the app in-process, and `MockTransport`
  for outbound calls from step 2.
- **Why:** Both are already installed as part of httpx and Starlette, and this is the
  approach FastAPI's documentation uses. No test opens a socket.
- **Rejected:** pytest-asyncio and respx. Better known, but two more packages.
- **Trade-off:** Each async test module needs the marker line.

## D25. The localhost database URL may be committed (2026-11-27)
- **Decision:** `compose.yaml` and `.env.example` contain the URL and password of the
  local Docker database. No real token, chat ID or database URL is ever committed.
- **Why:** A fresh clone runs without manual setup. The credentials protect nothing:
  the container holds only development data and listens on localhost only.
- **Rejected:** Reading the local password from `.env`. Stricter, but it adds a manual
  step to every clone and a secret to CI for a database that holds nothing private.
- **Trade-off:** Secret scanners may flag the harmless URL.
- **Call:** Reviewed again the same day. The owner asked whether keeping the URL only
  in `.env` would do. It would work, and committing it is not required. It stays
  committed for three reasons: a fresh clone can start the database without creating
  `.env`; CI cannot read `.env`; and `.env` also holds the production URLs, so tests
  should take their database URL from a fixed localhost value and never from that
  file. One wrong variable name there would point the test suite at Neon, and the
  migration test drops tables. `SPEC.md` now states the exception.

## D26. Application factory instead of a module-level app (2026-11-27)
- **Decision:** `firstseen.main.create_app()` builds the FastAPI app. uvicorn is
  started with `--factory`.
- **Why:** Each test builds its own app, so no state leaks between tests. Importing
  the module has no side effects, which matters from step 6, when building the app
  starts to read settings from the environment.
- **Rejected:** `app = FastAPI()` at module level, the form most tutorials show.
- **Trade-off:** The run command needs the `--factory` flag.

## D27. The liveness endpoint is `/health`, not `/healthz` (2026-11-27)
- **Decision:** The endpoint is `GET /health`. `SPEC.md` said `/healthz` and was
  changed in the same commit.
- **Why:** The service is deployed on Cloud Run, which reserves some URL paths ending
  in "z". Google's front end answers a reserved path itself with a 404, so the
  request never reaches the container. The endpoint would have worked locally and in
  tests and failed only after deployment.
- **Evidence:** Google's "Known issues in Cloud Run" page lists reserved URL paths
  and recommends avoiding every path that ends in z. One forum report describes
  `/healthz` returning 404 until it was renamed to `/health`. This comes from a
  search summary of that page, not from reading it directly, and has not been tried
  on a deployed service. Step 15 checks `/health` on the public URL.
- **Rejected:** Keeping `/healthz`, the name Kubernetes made common, and finding out
  at deploy time.
- **Trade-off:** A less conventional name than `healthz`.

## D28. Stop hook runs `make check`, blocking once per turn (2026-11-27)
- **Decision:** `.claude/settings.json` registers a Claude Code Stop hook,
  `.claude/hooks/stop-make-check.sh`. It runs `make -k check` each time Claude is
  about to finish a turn. If a gate fails it exits with code 2, which blocks the
  stop and gives Claude the failing output. If Claude was already blocked once in
  the same turn and the check still fails, the hook lets Claude stop and shows a
  warning instead.
- **Why:** CLAUDE.md requires the gates after every change. The hook makes that a
  mechanism instead of a promise. The once-per-turn limit exists because some
  failures cannot be fixed by Claude: Docker not running, or a test the owner broke
  on purpose. Blocking without a limit would keep Claude working forever on those.
- **Evidence:** Run by hand against a throwaway test broken on purpose: exit code 2
  with the pytest failure on stderr; with `stop_hook_active` set, exit code 0 and the
  warning; with the test passing, exit code 0 and no output. In a live session the
  owner broke the same test and asked an unrelated question: the hook blocked the
  stop, Claude received the pytest failure, and the next stop went through. The
  throwaway test was then deleted.
- **Rejected:** Blocking every time with no limit (strictest, but can loop); and a
  hook after every file edit (slower, and fails halfway through a multi-file change).
- **Trade-off:** `make check` runs after every turn, including ones that changed
  nothing. Claude can end a turn with failing checks after one blocked attempt, but
  only with a visible warning.
- **Call:** The owner asked for a hook that blocks on failure. The once-per-turn
  limit was Claude's addition, and the owner accepted it after review.

## D29. FastAPI's built-in docs routes are switched off (2026-11-27)
- **Decision:** `create_app()` passes `docs_url=None`, `redoc_url=None` and
  `openapi_url=None`. The routes `/docs`, `/redoc`, `/openapi.json` and
  `/docs/oauth2-redirect` do not exist, locally or in production. A test asserts that
  the app serves exactly the endpoints listed in `SPEC.md`, so a new route cannot
  appear without that list being edited.
- **Why:** `SPEC.md` lists every endpoint. The service has to be public for Telegram
  to reach it, so every extra route is public too, and two of these pages load
  scripts from a third-party CDN. The pages would earn little here: the service has
  one GET with no input and two POSTs that are called by machines.
- **Not the reason:** Secrecy. The repository is public, so the API description
  reveals nothing new.
- **Rejected:** On locally and off in production through a setting: local would then
  differ from production, and it needs one more setting. It can be revisited at
  step 6 if the page is missed. Keeping the routes and adding them to `SPEC.md`: the
  spec would bend to a framework default. Keeping them behind the secret header:
  more code than the page is worth.
- **Trade-off:** No browser page for trying endpoints by hand. Use `curl` or the tests.
- **Call:** Chosen by the owner from four options on 2026-11-27.

## D30. CI runs `make -k check` on every push, with pinned actions (2026-11-27)
- **Decision:** `.github/workflows/ci.yml` runs `make -k check` on a GitHub-hosted
  Linux runner for every push to any branch. Both actions it uses are pinned to a
  full commit hash, taken from a release at least a week old. uv is pinned to
  0.13.8, the version on the development machine. The job sets `UV_LOCKED=1`, gets a
  read-only token that is not left in the checkout, and is stopped after 10 minutes.
- **Why:** The local check and the Stop hook (D28) run on one laptop and can be
  skipped. CI runs the same Makefile target on a clean machine, so the list of gates
  lives in one place and "works on my machine" is tested on every push. A tag such
  as `v7` can be moved to different code after it was reviewed; a commit hash
  cannot. `uv run` normally rewrites a stale `uv.lock` and carries on, which would
  let CI test versions other than the committed ones; `UV_LOCKED=1` turns that into
  a failure.
- **Evidence:** In a fresh clone with no `.venv` and no `.env`,
  `UV_LOCKED=1 make -k check` passed all four gates. After one version bound was
  loosened in that clone's `pyproject.toml`, every gate stopped with "The lockfile
  at `uv.lock` needs to be updated, but `UV_LOCKED=1` was provided", and `uv.lock`
  was left unchanged. setup-uv v10.4.0 was published on 2026-11-20 at 14:06 UTC,
  after the D5 cooldown date, so the workflow uses v10.3.3 (2026-10-28). setup-uv
  publishes no moving `v10` tag. The first run on GitHub, for commit `b591cff`,
  passed every step in 17 seconds:
  https://github.com/guypztos/FirstSeenBot/actions/runs/46005631875
- **Rejected:** One workflow step per gate (clearer on the GitHub page, but a second
  copy of the gate list). A `pull_request` trigger (only needed for pull requests
  from forks, and it runs branch pushes twice). `--locked` in the Makefile (every
  local dependency change would need a separate `uv lock` first). `version: latest`
  for uv (CI could change without a commit). A fixed runner image name (uv supplies
  Python and every tool, so little comes from the image).
- **Trade-off:** The pinned actions and the uv version are updated by hand. Nothing
  checks that the uv version in the workflow still matches the laptop's. A pull
  request from a fork would get no CI run.
- **Call:** The owner approved these choices from a table of eight on 2026-11-27.

## D7. Adapters receive the HTTP client through the constructor; tests block real requests (2026-12-02)
- **Decision:** `LeverAdapter(client, user_agent)` takes an `httpx.AsyncClient`. An
  autouse fixture in `tests/conftest.py` replaces httpx's real transports in every
  test, so any request that would open a connection raises instead.
- **Why:** Constructor injection, as in Java: tests pass a client backed by
  `httpx.MockTransport`, and production can share one client, with its timeouts and
  connection pool, across all adapters. The guard turns the rule "tests never make
  real network calls" into a failing test instead of a convention.
- **Evidence:** `tests/test_network_guard.py` sends a request with a plain
  `httpx.AsyncClient` and an `httpx.Client` and expects the guard's error. The
  address is a reserved `.invalid` host, so a broken guard fails without reaching a
  real server.
- **Rejected:** A module-level client that tests patch (hidden dependency, patching
  by import path). Blocking `socket` itself in tests: it would also block the
  localhost database the tests use from step 7.
- **Trade-off:** Whoever builds an adapter must pass a client. The guard covers httpx
  only; another HTTP library would need its own guard, and none is allowed without
  approval.
- **Call:** Approved by the owner on 2026-12-02.

## D8. Fixtures: one real response per system, trimmed (2026-12-02)
- **Decision:** Each adapter is tested against one real response, captured once with
  the owner's approval and trimmed to a few postings. Fields the adapter reads are
  kept as returned, apart from shortening; fields it does not read are replaced with a
  placeholder. Emails and phone numbers are removed. How each file was made is
  recorded in `tests/fixtures/README.md`.
- **Why:** A real response catches real quirks that a hand-written sample would not
  have. The Mobileye feed showed four: a posting with no `commitment`, one with an
  empty `descriptionPlain`, list items written as `<br>- ` inside one paragraph, and
  `<p>` nested inside `<li>`.
- **Evidence:** The capture on 2026-12-02 returned 175 postings and 1,154,189 bytes;
  the committed fixture holds 6 postings in 13,616 bytes. No email address was found
  in the full response; the phone-like numbers were Word formatting attributes.
- **Rejected:** The full 1.1 MB response: it republishes employer text in the
  repository. Hand-written JSON only: it tests the format I believe in, not the one
  Lever sends.
- **Trade-off:** The fixture is not byte-identical to production, and it ages. A
  format change is caught in production by `FetchError` (D32), not by the tests.
- **Call:** Approved by the owner on 2026-12-02, including the one request.

## D9. The User-Agent names the project and links the public repository (2026-12-02)
- **Decision:** Feed requests send
  `FirstSeenBot/0.1 (+https://github.com/guypztos/FirstSeenBot)`. The contact part will
  come from a required variable `FEED_CONTACT` once the settings loader exists
  (step 6); until then the adapter receives the finished string.
- **Why:** SPEC.md asks for a descriptive User-Agent with a contact. The repository is
  public and explains what the bot does and how often it polls, so a feed operator
  can find out who is calling and why. The `+URL` form is the convention crawlers use.
- **Rejected:** A personal email address (it would be sent to every feed and appear
  in their logs). A dedicated mailbox: possible later, but nothing reads it yet.
- **Trade-off:** Contact through the repository is slower than an email.
- **Call:** The owner chose the repository URL on 2026-12-02.

## D10. HTML to text with the standard library's `html.parser`, in step 2 (2026-12-02)
- **Decision:** `firstseen.adapters.text.html_to_text` subclasses `HTMLParser`. Block
  tags (`li`, `p`, `br`, `div`, headings and others) start a new line; inline tags
  (`span`, `strong`, `a`) do not; entities are decoded; empty lines are dropped. It
  moved from step 3 to step 2.
- **Why:** Lever's `lists` field, where requirements usually sit, is HTML only, so the
  Lever adapter already needs it. The matching step reads requirement lines line by
  line, so each list item must become its own line.
- **Rejected:** BeautifulSoup or another package for one small function. Regex tag
  stripping: it cannot tell a block tag from an inline one and breaks on `>` in
  attributes.
- **Trade-off:** We own the edge cases. `html.parser` never raises on broken markup,
  so bad HTML gives odd lines rather than a failed fetch.
- **Call:** Approved by the owner on 2026-12-02.

## D16. `Posting` keeps `created_at`; requirement lines are computed, not stored (2026-12-02)
- **Decision:** `Posting` has `created_at` (nullable, UTC) and no `requirement_lines`.
  The matching step (step 5) picks requirement lines out of `description_text` with
  the profile's keywords. The `postings` table gets a nullable `created_at` column in
  step 7 and no requirement-lines column. SPEC.md's `Posting` line was changed in the
  same commit.
- **Why:** Which lines count as requirements depends on the profile ("semester" for
  `student`, years of experience for `junior` later), so they are not a fact about the
  posting. Stored lines would go stale whenever the keywords change. `created_at` is
  a fact from the feed and costs one column.
- **Rejected:** Keeping `requirement_lines` on `Posting` (adapters would need the
  profile). Dropping `created_at` (the feed provides it and `/latest` can sort by it).
- **Trade-off:** One column beyond the spec's table. Requirement lines are recomputed
  on every match, which is cheap at this size.
- **Call:** Approved by the owner on 2026-12-02. It was first proposed as a separate
  D31 and folded into D16, which already covered it.

## D31. Several locations are joined into one `location` string (2026-12-02)
- **Decision:** The Lever adapter joins `categories.allLocations` with `"; "`, falls
  back to `categories.location`, and gives `None` when neither is present.
- **Why:** The spec has one `location` column, and the matching rule (D13) is "any
  location in range", which a substring search over the joined string answers.
- **Evidence:** 1 of the 175 Mobileye postings had two locations (Jerusalem and
  Petah Tikva).
- **Rejected:** A list of locations on `Posting` and a separate table or array column:
  more schema for a case that is rare in the feeds checked.
- **Trade-off:** The alert shows the joined string as is. A location name that
  contains `"; "` would be split wrongly by anyone who splits it again.
- **Call:** Approved by the owner on 2026-12-02.

## D32. Feeds are parsed with pydantic; one malformed posting fails the whole fetch (2026-12-02)
- **Decision:** Private pydantic models describe only the fields the adapter reads.
  Unknown fields are ignored; a missing required field, a wrong type or invalid JSON
  raises `FetchError` for the whole company. `pydantic` is now a declared dependency.
- **Why:** If a malformed posting were skipped, the poll would see it as missing from
  a successful fetch and close it, then reopen it later: a wrong closed state and a
  possible repeat alert. Failing the fetch closes nothing (SPEC.md, "Behaviour") and
  records the error in `poll_runs`. pydantic was already installed through FastAPI, so
  declaring it adds no package; it only stops the code relying on FastAPI's
  dependencies.
- **Evidence:** `uv add pydantic` changed only the dependency lists in `uv.lock`;
  pydantic stayed at 2.14.4. The error message includes the field path and error type
  but not the input (`include_input=False`), so employer text does not reach the logs.
- **Rejected:** Hand-written checks on `dict` access (more code, weaker types under
  mypy). Skipping bad postings (wrong closures, as above).
- **Trade-off:** One bad posting stops alerts for that whole company until the
  adapter is fixed. That failure is visible in `/status`; a silent skip would not be.
- **Call:** Approved by the owner on 2026-12-02.

## D11. Emails and phone numbers are removed from descriptions in the adapters (2026-12-14)
- **Decision:** `firstseen.adapters.text.redact_contacts` replaces email addresses with
  `[email removed]` and phone numbers with `[phone removed]`. Both adapters apply it to
  `description_text` before they return a `Posting`. A phone number is `+` and 8 to 15
  digits, or `0` and 8 or 9 more digits, with at most one space, dot or dash between
  two digits.
- **Why:** SPEC.md forbids storing recruiters' emails and phone numbers. Removing them
  in the adapter means no later step (storage, logs, alerts) ever holds them. The
  phone rule fits Israeli numbers (9 or 10 digits starting with 0) and international
  ones. The text the matching step needs ("2-3 semesters", "8+ years", "ISO 27001",
  "60%", "01.01.2027") does not fit it, and tests pin both lists.
- **Evidence:** All 156 NICE descriptions captured on 2026-12-14 (D33) went through
  the adapter offline. One recruiter email was replaced, no email remained, no phone
  number was found, and nothing else was replaced. The same response held hiring
  managers' names and emails in `metadata`, which the adapter does not read. One
  description names a manager in a "Reporting into:" line, and that name stays.
- **Rejected:** One call in the poll service (step 9) instead of one per adapter: a
  single call site, but every `Posting` would carry contacts until then. A phone
  number library: a new dependency for one pattern.
- **Trade-off:** Known limits, each pinned by a test: names are not detected, and a
  number written with brackets ("+1 (555) 123-4567") or broken across lines is missed.
  A long ID that starts with 0 could be removed by mistake. Each new adapter must call
  the function; each adapter's tests check that it does.
- **Call:** Approved by the owner on 2026-12-14.

## D33. Greenhouse field mapping; adapters share request code through functions (2026-12-14)
- **Decision:** `GreenhouseAdapter` maps a job to `Posting` as follows:

  | `Posting` field | Taken from |
  |---|---|
  | `external_id` | `str(id)` |
  | `title` | `title`, with surrounding whitespace removed |
  | `location` | `location.name`, else the office names joined with `"; "`, else `None` |
  | `team` | the department names joined with `"; "` |
  | `url` | `absolute_url` |
  | `created_at` | `first_published`, converted to UTC |
  | `commitment` | always `None` |
  | `description_text` | `content`, unescaped once, then `html_to_text`, then D11 |

  The request, the status check and the parsing that both adapters need moved out of
  `lever.py` into two functions in `adapters/http.py`: `get_feed` and `validate_feed`.
- **Why:**
  - `location.name` is the text the job page shows. In the NICE response it differed
    from the office names in 22 of 156 jobs, and it was always the more precise one.
    For example, it read "Germany - Berlin; Germany - Düsseldorf" where the office was
    "Germany", or "USA - Remote" where the office was in Hoboken.
  - `first_published`, never `updated_at`: an edit to an old job must not make it look
    new. The two differed in 131 of the 156 jobs.
  - The Job Board API has no employment-type field, so on Greenhouse a student role is
    found by its title only. SPEC.md now says so.
  - `content` is HTML that has been HTML-escaped once more (`&lt;p&gt;`). Unescaping
    once gives back the HTML, and `html_to_text` then decodes the HTML's own entities.
    Decoding both layers at once would turn the text "&lt;b&gt;" into a tag. A test
    pins this.
  - The two adapters had the same request, status check and error wrapping, word for
    word. With plain functions, each adapter still reads from top to bottom in one file.
- **Evidence:** One request on 2026-12-14 at 13:32 UTC returned HTTP 200 with
  2,867,136 bytes and 156 jobs. Every job had escaped HTML in `content` with no raw
  tag, a `first_published` with a UTC offset, an integer `id` and one department. The
  Lever tests passed unedited after the move to `http.py`.
- **Rejected:** A base class with a template method (an inherited `fetch_postings`
  calling steps that subclasses override). This is the usual Java design, but each
  adapter would then be read across two files, and a system with another flow
  (a POST, or pagination) would not fit its steps. Offices before `location.name`:
  structured, but less precise in the data. `updated_at` as a fallback for
  `created_at`.
- **Trade-off:**
  - Greenhouse roles cannot match on commitment.
  - `location.name` is free text written by each company. NICE writes "Israel -
    Raanana" without the apostrophe, so the matching step (D13) must allow for
    spellings like that.
  - The Greenhouse EU API host is not supported. NICE's job pages are on
    `boards.eu.greenhouse.io`, but its feed is served by the global API.
- **Call:** Approved by the owner on 2026-12-14. `validate_feed` was added to the
  approved design in the build plan, which the owner approved the same day.

## D34. Adapter lookup with `match` and `assert_never` (2026-12-14)
- **Decision:** `firstseen.adapters.adapter_for(system, client, user_agent)` picks the
  adapter with a `match` statement whose last case calls `typing.assert_never`. The
  `lever` and `lever_eu` systems share `LeverAdapter`.
- **Why:** mypy narrows the enum case by case. A member with no case reaches
  `assert_never`, which accepts only the type `Never`, so the type check fails before
  any test runs. The step that adds a system (Ashby, in version two) cannot forget
  its adapter.
- **Evidence:** With a temporary member `ASHBY = "ashby"` in `System`, mypy reported
  `src/firstseen/adapters/__init__.py:28: error: Argument 1 to "assert_never" has
  incompatible type "Literal[System.ASHBY]"; expected "Never"  [arg-type]`. The
  member was then removed.
- **Rejected:** A dict from system to adapter class. It is shorter, but a missing key
  shows up only when that system is first polled, as a `KeyError` at run time.
- **Trade-off:** Adding a system means editing one more place besides the new adapter
  class. The guarantee depends on mypy, which CI runs on every push (D30).
- **Call:** Approved by the owner on 2026-12-14.

## D35. A Greenhouse board whose `meta.total` disagrees with its jobs is a failed fetch (2026-12-14)
- **Decision:** `GreenhouseAdapter` raises `FetchError` when `meta.total` differs from
  the number of jobs in the response.
- **Why:** A cut-off response would otherwise look like a complete board with fewer
  jobs. The poll would close the missing ones (SPEC.md, "Behaviour") and later reopen
  them, possibly sending a repeat alert. A failed fetch closes nothing.
- **Evidence:** The NICE response had `meta.total` 156 and 156 jobs. The approval
  depended on this. The trimmed fixture's total was set to the 5 jobs it keeps.
- **Rejected:** Ignoring `meta`, which gives no protection against a partial list.
  Logging a warning only, in which case the poll would still close the missing jobs.
- **Trade-off:** If Greenhouse ever counts differently, for example by paginating,
  every Greenhouse company fails until the adapter changes. That failure is visible
  in `/status`. Trimmed fixtures must keep `meta.total` equal to their job count.
- **Call:** Approved by the owner on 2026-12-14, on condition that the captured
  response showed the two numbers matching. It did.

## D12. `sources.toml`, read with `tomllib` and validated strictly with pydantic (2026-12-14)
- **Decision:** The companies the bot polls are listed in `sources.toml`, which replaces
  `sources.yaml`. `firstseen.sources.load_sources(path)` reads it with the standard
  library's `tomllib`, validates it with private pydantic models and returns the active
  companies in file order. The profiles file in step 5 is `profiles.toml`, for the same
  reasons. The rules:
  - `sources` holds at least one entry. Each entry has four required keys: `name` (not
    blank), `system` (a `System` value), `slug` (lowercase letters, digits and hyphens
    only, because it goes into a URL path) and `active` (`StrictBool`).
  - An unknown key is rejected (`extra="forbid"`), at the top level and in each entry.
    This is the opposite of D32: the feeds belong to others, this file is ours.
  - No two entries share a (system, slug) pair, or a name compared with `casefold()`.
    The same slug on two systems is allowed.
  - Inactive entries are validated too, but not returned.
  - Any problem raises `SourcesError`, with one line per problem naming the file, the
    entry (counted from 1, with its name) and the field. A TOML syntax error gives its
    line and column. A missing file raises Python's own `FileNotFoundError`.
- **Why:**
  - Fewer moving parts: `tomllib` has been in the standard library since Python 3.11,
    while YAML needs `pyyaml` and, for mypy, `types-pyyaml`.
  - Earlier, clearer errors: a typo such as an unquoted value fails while the file is
    parsed, with a line and column, before validation starts.
  - The validation itself is the same in either format: pydantic checks the parsed data
    whichever parser produced it.
- **Evidence:**
  - The 18 entries parsed from the new file are equal to the 18 in the committed
    `sources.yaml`, in the same order, and every comment line was kept. This was
    checked with a one-off script that is not committed.
  - `tomllib` reports `slug = acme` as "Invalid value (at line 4, column 8)". A test
    pins the whole message.
  - In lax mode pydantic read `"yes"` as `True`; `StrictBool` rejects it with
    `bool_type`. Strict mode on the whole model also rejected the string `"greenhouse"`
    as a `System`, so only `active` is strict.
  - Every key is required, so a typo already fails as a missing key. `extra="forbid"`
    adds a line that names the typo itself (`activ: Extra inputs are not permitted`).
- **Rejected:** PyYAML's `safe_load`, the earlier recommendation: two packages, an unsafe
  `yaml.load` to avoid, and YAML 1.1 reads an unquoted `no` as `False`. Hand-written
  checks instead of pydantic: more code, and pydantic reports every field error at once
  with its location. Strict mode on the whole model: it rejects `System` values given
  as strings.
- **Trade-off:**
  - A one-off rewrite of the file, and slightly wordier editing: every string is
    quoted and each entry starts with `[[sources]]`.
  - `tomllib` can only read, which is enough because the bot never writes the file. A
    later multi-user version would keep each user's preferences in the database, so
    the config files stay read-only.
  - The messages reuse pydantic's wording, which an upgrade can change. The tests pin
    whole lines, so such a change fails a test instead of going unnoticed.
  - A repeated entry is reported only once every field is valid, and only the first one.
- **Call:** The owner chose TOML on 2026-12-14 over the earlier PyYAML recommendation,
  and approved the validation rules the same day.
