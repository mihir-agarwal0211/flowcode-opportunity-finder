# Flowcode Opportunity Finder (candidate prototype)

Give it a company name or website. It returns ranked places Flowcode could help, each with what is happening, why
Flowcode fits and where it was found. The web page combines every account into one **"Work these first"** list.

I assumed the user is a go-to-market rep or account manager, probably non-technical. The brief does not name one.

Sample outputs: [Delta Air Lines](samples/delta-air-lines.md), [Liquid Death](samples/liquid-death.md),
[US Open Tennis](samples/us-open-tennis.md), [e.l.f. Cosmetics](samples/e-l-f-cosmetics.md), [Sephora](samples/sephora.md), [Pret](samples/pret.md)

Saved results as a website (read-only): https://mihir-agarwal0211.github.io/flowcode-opportunity-finder/

Live app (new research needs an access code): https://flowcode.mihiragarwal.com/

All six samples are uninterrupted runs of the current pipeline with Tavily on, rerun together the same evening.

## Run it
Needs Python 3.10+ and a signed-in [Claude Code](https://claude.com/claude-code) CLI. No pip installs.

    python3 agent.py "Liquid Death"     # command line
    python3 app.py                      # web app on http://127.0.0.1:8931

Set `RUN_CODE` (and `HOST=0.0.0.0`) to share it; new research then requires the code.

After new research, `python3 build_site.py` refreshes the website files in `docs/`.

## How it works
1. **Research:** three parallel agents (campaigns; products and retail; events and partnerships), plus an optional
   Tavily agent (below), return dated signals, each with a URL and an exact quote.
2. **Verify:** plain code fetches each page and looks for the quote. Missing from a readable page: dropped.
   Page blocked: kept, labelled "unchecked".
3. **Ideas:** a model with no web access may use only those signals, and assigns a sales pod.
4. **Skeptic:** a separate agent with web access tries to disprove each idea. Is it over? Already using QR there?
   Generic? Unsupported? "Over" and "already uses QR" rejections only count if the skeptic's own quote passes step 2;
   otherwise the idea stays, marked CHECK FIRST. Rejected ideas stay visible with the reason.
5. **Rank:** the skeptic, not the idea writer, scores timing, fit and impact. Code adds evidence, recency and time left.
6. **Draft:** outreach is written only for survivors, and existing customers get a partner message, not a cold pitch.

In the Delta run the skeptic found Flowcode pages showing Delta already works with Flowcode, so those ideas were
relabelled as expansion. It rejected 11 of 30 ideas across the six samples, all run with Tavily on. Verdicts vary between runs: Sephora had 0 of 5 rejected in one run and 2 of 5 in the next two.

### Tavily: a second search engine (optional, on in the live app)
A fourth researcher runs alongside the other three and looks for what ordinary news misses: casting calls, agency news,
trade press, regional launches. Its signals go through the same quote check. If it fails, the run continues without it.
Set `USE_TAVILY=1` with the Tavily connector in Claude Code, and list your other connectors in `DENY_TOOLS`; without that
block list it does not run. Only Tavily's search and extract tools are allowed.

### Find the right person and their email (live app, access code)
1. **Person:** for one idea, an agent searches public professional pages for up to three likely owners. Code drops anyone
   whose quote does not contain their name, or is missing from a readable page. Unreadable pages say "check manually".
2. **Email:** shown if code finds that exact address on a public page. Otherwise a button asks Apollo (`APOLLO_API_KEY`)
   and accepts a result only if name and company match, then Hunter if `HUNTER_API_KEY` is set. The live app runs Apollo
   only. The provider and its confidence are shown.
3. **Use in drafts:** fills in the name and recipient. A person presses send.

People and emails stay in a git-ignored private file on the server, behind the access code. Daily limits: 10 research
runs, 30 people searches, 20 email lookups. Keys stay on the server and are not passed to the Claude calls.

## Ranking
Out of 100: timing 20, fit 25, impact 20, evidence 15, recency 10, window 10. The breakdown is shown per idea.
The weights are judgment and are not fitted to sales outcomes. "Unknown" window dates score in the middle.
To calibrate: reps label ideas accept / reject / already known, hold out a set of accounts, measure precision in the
top 5, and compare against simple baselines such as newest-first. Then refit weights on reply and meeting data.

## Tradeoffs
- A matched quote proves the text is on the page, not that the summary or idea is right.
- Not finding a QR code or a Flowcode relationship is not proof there is none. A CRM lookup should replace that check.
- Pods come from a public hiring post; account rules are unknown to me.
- Bot-blocking sites come back "unchecked" (15 of 24 signals in the e.l.f. run).
- Outreach is not auto-sent: no consent or opt-out handling yet. Next step is approve-and-send after
  a rep edits. Automated LinkedIn messages risk account restrictions.
- One run at a time, JSON files, job status in memory. Uses the Claude CLI for build speed; production would call the API.
- Tavily vs Claude search, same prompt and quote check, campaigns lane, two companies (one run each): Claude 9 of 12
  quotes verified, 12 dated, $0.61; Tavily 7 of 11, 8 dated, $1.03, faster. For Delta, 5 of Tavily's 6 signals were new.
- Found people can have changed jobs, and a match does not prove they own the project. Apollo and Hunter results can be
  wrong, so confidence is shown and a rep checks first.
- Two companies with similar names can be confused, and reports are saved by name. Entering the website helps; next is a
  confirm-the-company step and saving by website.
- One full Delta run with Tavily on: 24 sources, 22 verified, 4 of 6 Tavily quotes verified, $2.26, 212 seconds.

## Running it for thousands of companies
- **Cost:** the six samples were estimated at $2.01 to $2.49 each (average about $2.18, six runs, Tavily on; earlier runs without it averaged about $1.50), so roughly $2,200
  per 1,000 companies per full pass. Reduce it with a smaller model for research, batch pricing for non-urgent
  refreshes, and re-researching only what changed.
- **Speed:** 170 to 244 seconds per company in these samples. Use a queue, workers, per-site rate limits and retries.
- **Freshness:** a database of signals with first-seen, last-seen and expiry. Poll cheap sources (newsroom RSS, press
  wires) and compare page hashes before calling a model.
- **Quality:** keep the quote check and skeptic, score prompt and model changes against a hand-labelled set, and track
  which ideas reps use.

## Making it an always-on agent
Each run records URLs seen and flags new ones. Next:
1. Schedule refreshes by tier (customers daily, prospects weekly).
2. Re-rank only when a new verified signal appears; expire ideas when their window closes.
3. Sync to the CRM: the CSV columns (account, pod, relationship, team, next step, window, score, source) are the
   starting mapping. Customers route to customer success, prospects to the pod's account executive.
4. Alert the owner in Slack with the reason and draft; a person approves before anything is sent.
5. Feed accept / reject / reply data back into ranking.
