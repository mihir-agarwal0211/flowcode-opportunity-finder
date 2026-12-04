"""Small web app. Saved reports are viewable by anyone; new research needs RUN_CODE if set."""
import csv, datetime, hmac, io, json, os, re, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import agent

CODE = os.getenv("RUN_CODE", "")
HOST, PORT = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8931"))
JOBS, BUSY = {}, threading.Lock()
DAILY_CAP = int(os.getenv("DAILY_CAP", "10"))  # runs per day, so a leaked code cannot drain the plan
RUNS, LOGIN = {}, threading.Lock()
PRIVATE = agent.ROOT / "private"  # git-ignored: named people found on request, readable only with the access code
EMAIL = threading.Lock()
FINDING = {}  # (slug, title) -> job id, so a page refresh can rejoin a search

def people_cache(key=None, people=None):
    f = PRIVATE / "people.json"
    data = json.loads(f.read_text()) if f.exists() else {}
    if key:
        PRIVATE.mkdir(mode=0o700, exist_ok=True)
        data[key] = people
        tmp = f.with_suffix(".tmp")
        tmp.touch(mode=0o600)
        tmp.write_text(json.dumps(data))
        tmp.replace(f)
    return data

def feed():
    """Every surviving opportunity across saved reports, best first."""
    rows = []
    for p in agent.OUT.glob("*.json"):
        r = json.loads(p.read_text())
        new = set(r.get("new_since_last_run", []))
        for o in r["opportunities"]:
            if "breakdown" not in o:
                continue  # v1 report, never reviewed by the skeptic
            src = o["sources"]
            rows.append({"slug": r["slug"], "account": r["company"], "title": o["title"], "pod": o["pod"],
                         "relationship": o["relationship"], "team": o["team"], "next_step": o["next_step"],
                         "window_ends": o["window_end"], "score": o["score"], "verified": o["verified"],
                         "new": any(s["url"] in new for s in src), "source": src[0]["url"]})
    return sorted(rows, key=lambda x: -x["score"])

def to_csv(rows):
    out = io.StringIO()
    cols = ["account", "title", "pod", "relationship", "team", "next_step", "window_ends", "score", "verified", "new", "source"]
    w = csv.DictWriter(out, cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:  # prefix formula-like cells so spreadsheets treat them as text
        w.writerow({k: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v for k, v in r.items()})
    return out.getvalue().encode()

def work(job, company):
    try:
        r = agent.run(company, log=lambda m: JOBS[job].update(step=m))
        JOBS[job].update(done=True, slug=r["slug"])
    except Exception as e:
        print("run failed:", e)
        JOBS[job].update(done=True, error="Research failed. Please try again.")
    finally:
        BUSY.release()

def work_people(job, company, o, key):
    try:
        people = agent.find_people(company, o)
        people_cache(key, people)
        JOBS[job].update(done=True, people=people)
    except Exception as e:
        print("people search failed:", type(e).__name__)
        JOBS[job].update(done=True, error="Search failed. Please try again.")
    finally:
        FINDING.pop(key, None)
        BUSY.release()

class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def send(self, body, status=200, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.path = self.path.split("?")[0]
        if self.path == "/":
            return self.send((agent.ROOT / "static/index.html").read_bytes(), kind="text/html; charset=utf-8")
        if self.path == "/api/reports":
            return self.send(sorted(p.stem for p in (agent.OUT).glob("*.json")))
        if self.path == "/api/version":  # changes when a report is added, replaced or removed
            return self.send({p.stem: str(p.stat().st_mtime_ns) for p in agent.OUT.glob("*.json")})
        if self.path == "/api/feed":
            return self.send(feed())
        if self.path == "/feed.csv":
            return self.send(to_csv(feed()), kind="text/csv; charset=utf-8")
        m = re.fullmatch(r"/api/(reports|jobs)/([a-z0-9-]+)", self.path)
        if m and m[1] == "jobs" and m[2] in JOBS:
            return self.send(JOBS[m[2]])
        if m and m[1] == "reports" and (p := agent.OUT / f"{m[2]}.json").exists():
            return self.send(p.read_bytes())
        self.send({"error": "Not found"}, 404)

    def do_POST(self):
        if self.path not in ("/api/run", "/api/people", "/api/email") or self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "Not found"}, 404)
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 2000)))
            company = str(body["company"]).strip()
            idea = None
            if self.path != "/api/run":  # company is the report slug here
                report = json.loads((agent.OUT / (re.sub(r"[^a-z0-9-]", "", company) + ".json")).read_text())
                key = report["slug"] + "|" + str(body["title"])
                company, idea = report["company"], next(o for o in report["opportunities"] if o["title"] == body["title"])
        except (ValueError, KeyError, TypeError, OSError, StopIteration):
            return self.send({"error": "Bad request"}, 400)
        if CODE and not hmac.compare_digest(str(body.get("code", "")).encode(), CODE.encode()):
            with LOGIN:  # one wrong guess per second, across all visitors
                time.sleep(1)
            return self.send({"error": "Wrong access code"}, 403)
        if not company:
            return self.send({"error": "Enter a company"}, 400)
        if self.path == "/api/email":  # only for a person this app already found; saved so a click is paid for once
            with EMAIL:
                people = people_cache().get(key) or []
                p = next((x for x in people if x["name"] == body.get("name")), None)
                if not p:
                    return self.send({"error": "Find the person first"}, 400)
                if "lookup" not in p:
                    day = datetime.date.today().isoformat() + " email"
                    if RUNS.get(day, 0) >= 20:
                        return self.send({"error": "Daily email lookup limit reached"}, 429)
                    RUNS[day] = RUNS.get(day, 0) + 1
                    found = agent.find_email(p["name"], p.get("employer") or company)
                    if not found["email"]:
                        return self.send(found)
                    p["lookup"] = found
                    people_cache(key, people)
                return self.send(p["lookup"])
        if idea:
            if key in FINDING:
                return self.send({"job": FINDING[key]})
            saved = people_cache().get(key)
            if saved is not None and not body.get("again"):
                return self.send({"people": saved})
            if body.get("resume"):  # a refreshed page asks what exists; it never starts a paid search
                return self.send({"people": None})
        if not BUSY.acquire(blocking=False):
            return self.send({"error": "Another research run is in progress"}, 429)
        today = datetime.date.today().isoformat() + (" people" if idea else "")
        if RUNS.get(today, 0) >= DAILY_CAP * (3 if idea else 1):
            BUSY.release()
            return self.send({"error": "Daily research limit reached"}, 429)
        RUNS[today] = RUNS.get(today, 0) + 1
        job = uuid.uuid4().hex[:12]
        JOBS[job] = {"step": "Starting", "done": False}
        if idea:
            FINDING[key] = job
            threading.Thread(target=work_people, args=(job, company, idea, key), daemon=True).start()
        else:
            threading.Thread(target=work, args=(job, company), daemon=True).start()
        self.send({"job": job})

if __name__ == "__main__":
    if HOST != "127.0.0.1" and not CODE:
        raise SystemExit("Set RUN_CODE before exposing the app beyond localhost.")
    print(f"http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
