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

## greenhouse_nice.json

- **Request:** `GET https://boards-api.greenhouse.io/v1/boards/nice/jobs?content=true`,
  made once on 2026-12-14 at 13:32 UTC with the User-Agent
  `FirstSeenBot/0.1 (+https://github.com/guypztos/FirstSeenBot)`.
- **Response:** HTTP 200, `application/json`, 2,867,136 bytes: 156 jobs with
  `meta.total` 156. The raw response was kept outside the repository and is not
  committed.
- **Kept:** 5 jobs, in feed order, each for a case the tests need:

  | id | Title | Why it is here |
  |---|---|---|
  | 5049440101 | AI Product Owner | `&amp;amp;` in headings, five short lists |
  | 5056262101 | Application Security Lead | title ends in a space; a heading split across nine `<span>` tags; `&#39;`; "ISO 27001" in a list item |
  | 5056086101 | Data Scientist | the job the mapping test checks field by field; `first_published` differs from `updated_at` |
  | 4940747101 | Senior AI Product Engineer | `location.name` lists Berlin and Düsseldorf while the only office is Düsseldorf; Word-exported lists, one item per `<ul>`, with long `data-*` attributes |
  | 5034959101 | Telephony Network Engineer, Tech Lead | requirement lines such as "4 years' experience"; `R&amp;amp;D` in list items |

- **Trimmed:** `content` was cut in its escaped form, a whole line at a time (NICE's
  markup puts each block on its own line), so Greenhouse's escaping is unchanged and
  nothing is escaped twice. The result is 30,881 bytes.
  - The standard opening paragraph cut to its first sentence.
  - Each list cut to its first 3 items, plus any item that mentions semester, GPA,
    grade or year. In a run of one-item lists (Word export), only the first list is
    kept, plus any with such an item.
  - A paragraph longer than 200 characters cut to its first sentence, or dropped if
    it has tags inside.
  - The closing "About NiCE" paragraphs dropped. Their heading and the `div` around
    them are kept.
  - `metadata` replaced with `[trimmed: not read by the adapter]` in every job,
    because it holds the hiring manager's name and email.
  - `meta.total` set to 5, the number of jobs kept. The adapter rejects a board whose
    total disagrees with its jobs (D35).
  - Everything else unchanged, including ids, URLs, `first_published`, `updated_at`,
    offices and departments.
- **Personal data:**
  - The full response held hiring managers' names and emails in `metadata`, which is
    replaced as described above.
  - One description held a recruiter's email, and another named a manager in its
    "Reporting into:" line. Neither job is kept.
  - No phone number was found.
  - The kept text was read by hand. Its "Reporting into:" lines name roles, not people.

## Refreshing a fixture

Only with the owner's approval, and at most one request per hour (SPEC.md). Save
the raw response outside the repository, apply the same trimming, and check that
the tests that name a posting id still find it. For Greenhouse, also set `meta.total`
to the number of jobs kept.
