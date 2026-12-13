"""The AI Samri server for CultureLens.

    POST /compose  {"topic": "النخلة"}
        Claude writes two abyat of Samri on the topic, checked for the meter and the rhyme the rows sing.
        -> {"ok": true, "poem": {"topic", "mean", "abyat": [{"sadr": half, "ajz": half}, ...]}}
    GET  /health

Settings (environment): ANTHROPIC_API_KEY (without it, or with SAMRI_MOCK=1, /compose answers from the
poems that ship with the app), SAMRI_MODEL, ALLOWED_ORIGINS (comma separated), SAMRI_PER_HOUR (compose
requests per visitor per hour), SAMRI_PER_DAY (compose requests for everyone per day, a cap on the API
bill), PORT.
The app hums the poem itself (made in code), so this server only writes it.
See README.md.
"""
import os, time, threading, collections
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import compose as C
import samri_verse as V

ORIGINS = [o.strip() for o in os.environ.get('ALLOWED_ORIGINS', 'https://fredicilla.github.io,http://localhost:5500,http://127.0.0.1:5500,http://localhost:8000,http://127.0.0.1:8000').split(',') if o.strip()]
PER_HOUR = int(os.environ.get('SAMRI_PER_HOUR', '20'))
PER_DAY = int(os.environ.get('SAMRI_PER_DAY', '150'))
WORKERS = max(1, int(os.environ.get('SAMRI_WORKERS', str(os.cpu_count() or 2))))

app = FastAPI(title='CultureLens AI Samri')
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=['GET', 'POST'], allow_headers=['content-type'], max_age=86400)
pool = ThreadPoolExecutor(max_workers=WORKERS)
hits = collections.defaultdict(collections.deque); hits_lock = threading.Lock()
day = {'d': None, 'n': 0}


def visitor(req):
    return (req.headers.get('cf-connecting-ip') or req.headers.get('x-forwarded-for') or (req.client.host if req.client else '?')).split(',')[0].strip()


def allowed(req, book=None, per_hour=None, count_day=True):
    """per visitor per hour, and (for poems) a cap for everyone per day, so the API bill can't run away"""
    book = hits if book is None else book; per_hour = PER_HOUR if per_hour is None else per_hour
    ip = visitor(req); now = time.time()
    with hits_lock:
        if len(book) > 5000:
            for k in [k for k, q in book.items() if not q or now - q[-1] > 3600]: del book[k]
        today = time.strftime('%Y-%m-%d', time.gmtime(now))
        if day['d'] != today: day['d'] = today; day['n'] = 0
        if count_day and day['n'] >= PER_DAY: return False
        q = book[ip]
        while q and now - q[0] > 3600: q.popleft()
        if len(q) >= per_hour: return False
        q.append(now)
        if count_day: day['n'] += 1
    return True


class ComposeIn(BaseModel):
    topic: str
    lang: str = 'ar'


@app.get('/health')
def health():
    return {'ok': True, 'model': C.MODEL, 'mock': bool(os.environ.get('SAMRI_MOCK') or not os.environ.get('ANTHROPIC_API_KEY')), 'workers': WORKERS}


@app.post('/compose')
async def compose(body: ComposeIn, req: Request):
    if not allowed(req):
        return JSONResponse({'ok': False, 'error': 'busy', 'reason': 'too many poems from here for now; try again later'}, status_code=429)
    t0 = time.time()
    import asyncio
    out = await asyncio.get_running_loop().run_in_executor(pool, C.compose, body.topic)
    out['ms'] = int((time.time() - t0) * 1000)
    # one line per poem for the host's logs (not the topic: that's what the visitor typed)
    print('compose', 'ok' if out.get('ok') else out.get('error'), 'tries=%s' % out.get('tries', '-'), 'ms=%d' % out['ms'], 'today=%d' % day['n'], flush=True)
    return out
