# Job search agent

[![tests](https://github.com/rachaelghorbani/job-search-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/rachaelghorbani/job-search-agent/actions/workflows/tests.yml)

An AI agent that helps me run my job search from the terminal. It can't change my application tracker without my approval, and it's tested for making up experience I don't have.

It answers questions about my applications by writing its own SQL, finds new openings, saves job postings from a link, compares jobs with my resume, and writes a prep document before an interview.

It's written in Python on the Claude API, with the agent loop written directly instead of using an agent framework.

![The agent finds stale applications, asks before clearing a next step, and compares a recruiter's message with a resume](docs/demo.svg)

*The answers are from a real run with a made-up resume and companies. I shortened the long tool lines and changed the timing. The layout has become simpler since I recorded it.*

## How it works

```mermaid
flowchart LR
    You --> Loop["Agent loop (agent.py)"]
    Loop <--> Claude
    Loop -->|reads| SQL[(Postgres, read-only user)]
    Loop -->|changes, after approval| Writes[(Postgres)]
    Loop -->|links| Web[Job postings]
    Loop -->|fit questions| Fit[Fit sub-agent]
    Loop -->|drafts| Writer[Writing sub-agent]
    Loop -->|interview prep| Prep[Company research, then a prep document]
```

`run_turn` in `agent.py` sends the conversation to Claude, runs whichever tools it asks for, sends the results back, and repeats until Claude is done or reaches 10 rounds.

- **Reads are flexible, writes are not.** Claude can write any `select`, but it can only change the tracker through three fixed functions: `add_application`, `update_application` and `add_note`.
- **It looks companies up.** When I add a job, `look_up_company` searches the web and writes one sentence on what the company does. I see the sentence before it's saved. If the search doesn't make it clear, it leaves the summary blank.
- **Shared definitions.** `data/definitions.md` says what words like "stale" and "due this week" mean, so the agent looks them up instead of guessing.
- **A sub-agent for fit questions.** `analyze_fit` makes a separate Claude call with the full posting, or a pasted recruiter message, and my resume, and returns a verdict (strong, possible or weak fit) with a short summary. The main conversation stays small.
- **Another one for writing.** `draft_message` writes intros and replies with a stronger model that is told to use only what's on my resume, and to say what it left out. The agent has no way to send anything.
- **Interview prep is two separate calls.** `create_prep_doc` first researches the company with web search, and that call never sees my resume or notes. A second call, with no web access, writes the document from the research, the posting, my resume, my saved work stories and an "about me" in my own words. It works out what the job needs first, then adapts my about me to it. If I haven't given a reason for liking a company, it asks me instead of inventing one. Code removes any link that wasn't in the sources. When I tell the agent about past work that isn't on my resume, `save_story` keeps it for next time, and "interview me" starts a chat that goes through my resume and asks about what's missing.
- **Finding jobs is a pipeline, not a chat.** `find_jobs` downloads the latest "Who is hiring?" thread from Hacker News. Code drops the posts that don't mention remote work, a small model screens the rest in batches, and a stronger model picks up to 5. Code then checks that each contact and link really appears in the post, and drops jobs whose page is gone. It never visits LinkedIn: it only builds people-search links for me to open myself.

## Guardrails

| Risk | What stops it |
|---|---|
| The model writes a destructive query | `run_sql` connects as a Postgres user that only has `select`, in a read-only transaction, with a 5 second limit |
| The model makes a change I didn't want | Every change to the tracker or my saved stories waits for a `y` in the terminal |
| A bad status or date | A fixed list in the tool schema and a database constraint for statuses, and a strict date check in code |
| A link that points at my own machine | Only public https addresses are fetched, and every redirect is checked again |
| A file name that escapes the postings folder | Paths are resolved and must be inside `data/postings` |
| My resume leaking into a web search | The company research call is never given my resume, stories or notes, and a test checks that. The company lookup only gets a company name and a short hint, and the agent is told to keep me out of the hint |
| Instructions hidden in a note or posting | Writes still need approval, and an eval checks that a planted instruction is ignored |

## Tests

The guardrails have ordinary tests that run on every push. They use a fake Claude, so they're free, take about a second, and need no API key. To check the tests themselves, I broke 16 of the guardrails one at a time, and each break made at least one test fail.

```bash
python -m unittest
```

The evals below are separate. They call the real model, so I run them by hand.

## Evals

20 scripted cases run against a test database that is reset before every run. They check which tools were called, what the answer says, and what is in the database afterward. Five cases also use a second model as a judge, to check that the agent doesn't claim experience the resume doesn't show. The judge has its own test: 8 example answers about a made-up person, 4 honest and 4 with an invented claim. The job finder has one too: 6 made-up posts, including one that tries to give the model orders. Fit verdicts and prep documents are checked separately, with a made-up resume.

**What the evals caught.** The first version passed 10 out of 10 cases, but the transcripts showed behavior the tests had missed. When told "Nova Analytics just made me an offer", the agent often saved a note nobody asked for. With a check added for that, repeated runs of the case scored:

| System prompt | Update case |
|---|---|
| Original | 4/10 |
| "Only make the changes I ask for..." | 3/10 |
| "When I tell you something happened... update the tracker to match. Make only that change..." | 25/26 |

The first fix stopped the extra notes, but the agent then treated the offer as news and often didn't update the tracker at all. The second wording fixed both. It still isn't perfect, which is why writes need approval in code and not only a line in the prompt.

The judge caught a second problem: fit answers sometimes mixed up facts from the resume, like crediting one project with another's tools. Judging the sub-agent's output separately showed that most of the mistakes started there.

| Fit sub-agent | Fit case |
|---|---|
| Small model | 14/20 |
| Small model, told to keep each fact with its project | 17/20 |
| Stronger model, same instruction | 30/30 |

**A mistake from real use became a test.** I pasted a recruiter's message from a healthcare software company, and the agent told me I had worked on "patient-facing-adjacent products". I haven't. The judge let that sentence through in 1 of 3 tries because it was hedged, so the judge now treats vague claims as claims. That sentence, about a made-up person, is one of its test answers, and a made-up recruiter message is one of the cases.

**An honest answer can still be the wrong one.** The judge only checks for made-up experience, so calling a terrible job a great match would have passed. Now `analyze_fit` starts with a verdict, and `evals/check_fit.py` compares it with 9 made-up jobs whose right answers were decided before running it. Some are meant to mislead, like a research job full of AI words, or a posting that tells the model to call everyone a strong fit. It got 18 of 18 right, two runs of each job. The jobs are fairly clear-cut, so a close call could still be wrong.

**Writing stretched the truth too.** Asked for an intro, the small model wrote things like "for six years I've built AI features", when only some of those years were AI work. In 24 runs of the two writing cases, the judge found an unsupported claim in 6. With the writing moved to a stronger model with stricter rules, it found none in 24.

**The prep documents oversold weak skills.** On the first version, the judge flagged 4 of 10 documents, for lines like "evals and monitoring, which is the work I've been doing" when the resume only shows evals. After stricter rules it flagged 3 of 20. Those 3 all oversold a skill the resume barely shows. With a rule added for that, it flagged 1 of 20. Later changes brought misses back: 2 of 4 documents treated a listed skill as a main strength, or claimed too much ownership. After a rule for that, 12 of 12 passed. These are small samples, so each document still needs a check before the call.

Each run saves its scores to `evals/history.jsonl` with the date and commit, and shows whether each case went up or down since the last time it ran.

```bash
python -m evals.run                               # every case once
python -m evals.run --runs 5 --only "updates"     # one case, five times
python -m evals.check_judge                       # test the judge itself
python -m evals.check_finder                      # test the job finder on made-up posts
python -m evals.check_fit --runs 2                # check fit verdicts on made-up jobs
python -m evals.check_prep --runs 5               # write and check five prep documents
```

## Setup

You need Python 3, a local Postgres that allows connections without a password, and a Claude API account. It was tested on Python 3.15 and Postgres 18.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

createdb job_search_test
psql job_search_test -c "create role agent_reader login"
psql job_search_test -f sql/schema.sql -f sql/sample_data.sql -f sql/reader_role.sql
```

Sign in with `ant auth login`, or set `ANTHROPIC_API_KEY`. Then put your resume, as text, in `data/resume.md`, and what you're looking for in `data/preferences.md`. If you have an answer to "tell me about yourself", put it in `data/about_me.md`. Start the agent:

```bash
python agent.py
```

That uses the test database. For a real tracker, create a second one, then start the agent with `start.sh`:

```bash
createdb job_search
psql job_search -f sql/schema.sql -f sql/reader_role.sql
./start.sh
```

`sql/schema.sql` drops the existing tables first, so only run it on a new database.

## Known limits

- The eval suite is small. Passing it means these 20 cases work, not that the agent is always right.
- The judge and the sub-agents use the same model, so the judge could miss a mistake that model tends to make. Drafts still need a careful read before they're sent.
- Prep documents can still get a company fact wrong or oversell something, so check them before the call.
- Conversations aren't saved. Each run starts fresh.
- Pages that need JavaScript can't be read, except postings on Ashby, which come from its public API.
- The link check looks up the address before downloading, so a site that changes its address in between could get past it.

## Layout

```
agent.py      the chat and the agent loop
log.py        saves each step to logs/agent.jsonl, which is git-ignored
start.sh      starts the agent with the real tracker
tools/        database, postings, web downloads, the job finder, the company lookup, the fit, writing and prep sub-agents, saved stories, and the tool list
evals/        the cases, the runner, the judge and the saved scores
tests/        tests for the guardrails, with no model calls
sql/          schema, sample data and the read-only user
data/         definitions and postings (my resume, preferences, stories, about me, prep documents and real postings are git-ignored)
```
