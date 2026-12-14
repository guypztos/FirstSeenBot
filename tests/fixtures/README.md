# Test fixtures

Saved feed responses for the adapter tests. Tests never make real network calls
(the guard in `tests/conftest.py` fails any that try). Each file is one real response,
trimmed (docs/DECISIONS.md, D8).

## lever_mobileye.json

- **Request:** `GET https://api.eu.lever.co/v0/postings/mobileye?mode=json`, made once
  on 2026-12-02 at 13:10 UTC with the User-Agent
  `FirstSeenBot/0.1 (+https://github.com/guypztos/FirstSeenBot)`.
- **Response:** HTTP 200, `application/json`, 1,154,189 bytes, an array of 175 postings.
  The raw response was kept outside the repository and is not committed.
- **Kept:** 6 postings, in feed order, each for a case the tests need:

  | id (prefix) | Title | Why it is here |
  |---|---|---|
  | 0ea9583a | Algorithm Developer Student | commitment `Student`; the requirement "2-3 semesters left" sits in `lists` |
  | 89b5d584 | Cyber Security Solution Architect | two locations in `allLocations` |
  | 83eaec09 | Outstanding Graduate Algorithm Developer | `&nbsp;`, `<span>` and `<strong>` inside one list item |
  | 8f1ee531 | Senior Business Development Manager | no `commitment`, empty `descriptionPlain`, `<br>`-separated items, an unread `salaryRange` field |
  | fa8e04f5 | SOC Analyst (Student position) | commitment `Student`, title in brackets |
  | 1beaa9a2 | Technical PM | Haifa; `<p>` nested inside `<li>` |

- **Trimmed:**
  - `descriptionPlain` cut to its first sentence.
  - Each entry in `lists` cut to its first 3 items, with the closing tags restored.
    The items kept include each posting's requirement line, if any.
  - Fields the adapter does not read (`description`, `descriptionBody`,
    `descriptionBodyPlain`, `opening`, `openingPlain`, `additional`) replaced with
    `[trimmed: not read by the adapter]` when they were not empty.
  - Everything else unchanged, including ids, URLs, `createdAt` and `additionalPlain`.
- **Personal data:** none found. The full response was searched for email addresses
  (none) and phone numbers. The phone-like matches were Word formatting attributes
  (`data-list-defn-props`), none of them in the kept list items. The kept text was
  read by hand for recruiter names (none).

### Refreshing it

Only with the owner's approval, and at most one request per hour (SPEC.md). Save
the raw response outside the repository, apply the same trimming, and check the
tests that name a posting id still find it.
