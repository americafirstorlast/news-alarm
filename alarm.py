"""NEWS ALARM. Free, no AI, no accounts. Reads public news feeds and prints an alert only when
  1) the White House, Pentagon or State Department goes live, or
  2) C-SPAN or LiveNOW posts a big name speaking (one outlet is enough), or
  3) two or more news outlets put out the same new story within the hour.
python3 alarm.py STATE.json ALERT.md   writes ALERT.md only when there is something new. The state remembers what was already told."""
import email.utils, html, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

YT = "https://www.youtube.com/feeds/videos.xml?channel_id="
FEEDS = {  # outlet: addresses
    "Reuters": [YT+"UChqUTb7kYRX8-EiaN3XFrSQ"], "AP": [YT+"UC52X5wxOL_s5yw0dQk7NtgA"], "CNN": [YT+"UCupvZG-5ko_eiXAupbDfxWw"],
    "Fox News": [YT+"UCXIJgqnII2ZOINSWNOGFThA", "https://moxie.foxnews.com/google-publisher/latest.xml", "https://moxie.foxnews.com/google-publisher/politics.xml"],
    "LiveNOW from FOX": [YT+"UCJg9wBPyKMNA5sRDnvzmkdg"], "C-SPAN": [YT+"UCb--64Gl51jIEVE-GLDAVTg"], "BBC": ["https://feeds.bbci.co.uk/news/world/rss.xml", "https://feeds.bbci.co.uk/news/rss.xml"],
    "Google News": ["https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en", "https://news.google.com/rss/headlines/section/topic/NATION?hl=en-US&gl=US&ceid=US:en",
                    "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en"],
    # world leaders: found by name, because a story like "Putin admits the missile was Russian" can miss the front pages on a busy day
    "World leaders": ["https://news.google.com/rss/search?q=(Putin+OR+Zelensky+OR+Netanyahu+OR+%22Xi+Jinping%22+OR+%22Kim+Jong+Un%22+OR+Khamenei+OR+Macron)+(admits+OR+confirms+OR+warns+OR+threatens+OR+apologizes+OR+vows)+when:1h&hl=en-US&gl=US&ceid=US:en"]}
LIVES = {"WhiteHouse": "White House", "DeptofWar": "Pentagon", "StateDept": "State Department"}
BIG = re.compile(r"\b(strikes?|struck|attack\w*|bomb\w*|missile\w*|war|invad\w*|invasion|killed|dead|dies|shot|shooting|explo\w+|resign\w*|fired|oust\w*|arrest\w*|indict\w*|impeach\w*|sever\w*|expel\w*|cuts? ties|ceasefire|declares?|emergency|supreme court|sanction\w*|tariff\w*|nuclear|assassin\w*|coup|hostage\w*|crash\w*|evacuat\w*|warns?|threat\w*|veto\w*)\b", re.I)
POL = re.compile(r"\b(trump|vance|hegseth|rubio|white house|president|senat\w*|congress\w*|speaker|democrat\w*|republican\w*|gop|ice|immigra\w*|iran|israel\w*|gaza|cuba\w*|havana|china|chinese|taiwan|russia\w*|putin|ukrain\w*|zelensky\w*|venezuela|korea\w*|nato|pentagon|supreme court|governor|minister|fbi|cia|military)\b", re.I)
SKIP = re.compile(r"\b(nfl|nba|mlb|nhl|playoffs?|touchdown|quarterback|coach|recipe|horoscope|lottery|powerball|box office|trailer|celebrit\w*|movie|weather forecast|sale|deals?)\b", re.I)
STOP = set("the a an and or of to in on for with from by at as is are was were be been it its his her their this that after before over under about into says say said new live watch video news how why what who when where will would could should has have had not no more than amid during against us u.s president trump trump's white house people day days year years first latest update updates breaking".split())
now = time.time()


def get(u):
    try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read().decode("utf-8", "replace")
    except Exception as e: return "ERROR "+str(e)[:80]


def clean(s): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", s))).strip()


def headlines(outlet, x):   # [(time, outlet, title, link)]
    out = []
    for b in re.findall(r"<entry>(.*?)</entry>", x, re.S):
        out.append((datetime.fromisoformat(re.search(r"<published>(.*?)<", b).group(1)).timestamp(), outlet, clean(re.search(r"<title>(.*?)</title>", b, re.S).group(1)), "https://www.youtube.com/watch?v="+re.search(r"<yt:videoId>(.*?)<", b).group(1)))
    for b in re.findall(r"<item>(.*?)</item>", x, re.S):
        d = re.search(r"<pubDate>(.*?)</pubDate>", b)
        try: t = email.utils.parsedate_to_datetime(clean(d.group(1))).timestamp()
        except Exception: continue
        s = re.search(r"<source[^>]*>(.*?)</source>", b); title = clean(re.search(r"<title>(.*?)</title>", b, re.S).group(1)); src = clean(s.group(1)) if s else outlet
        out.append((t, src, title[:-len(src)-3] if title.endswith(" - "+src) else title, clean(re.search(r"<link>(.*?)</link>", b, re.S).group(1))))
    return out


def words(t): return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in re.findall(r"[a-z][a-z0-9.'’-]{2,}", t.lower().replace("’s", "").replace("'s", "")) if w not in STOP}


def lives(h):   # (id, title, start or None) for streams on now or announced; None when the page could not be read
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", get(f"https://www.youtube.com/@{h}/streams"), re.S); out = []
    if not m: return None
    def walk(o):
        if isinstance(o, list): [walk(v) for v in o]
        elif isinstance(o, dict):
            for k in ("videoRenderer", "lockupViewModel"):
                v = o.get(k)
                if isinstance(v, dict):
                    j = json.dumps(v, ensure_ascii=False); t = re.search(r'"title": \{"(?:runs": \[\{"text|content)": "((?:[^"\\]|\\.)*)"', j)
                    if re.search(r'"[\d.,KM]+ watching"', j): out.append((v.get("videoId") or v.get("contentId"), json.loads('"'+t.group(1)+'"') if t else "live"))
            [walk(v) for v in o.values()]
    walk(json.loads(m.group(1))); return out


SPEAKS = re.compile(r"\b(speaks?|responds?|reacts?|condemns?|calls?|slams?|denies|warns?|vows?|defends?|addresses|statement|remarks|press conference|briefing)\b", re.I)
WHO = re.compile(r"\b(ambassador|foreign minister|prime minister|president|secretary|trump|rubio|hegseth|vance|caine|speaker johnson|jeffries|u\.?n\.?)\b", re.I)
NEWTURN = re.compile(r"\b(retaliat\w*|fires? back|killed|shot down|ceasefire|cease-fire|surrender\w*|resigns?|declares? war|assassinat\w*|coup|evacuat\w*|just in)\b", re.I)


def un():   # UN Web TV: today's list, with the press area where ambassadors answer. (id, title, start); its times are UTC although the page writes -05:00
    x = get("https://webtv.un.org/en/schedule")
    if x.startswith("ERROR"): return None
    out = {}
    for b in x.split('<div class="un3-card-row-video')[1:]:
        t = re.search(r'data-nid="\d+">(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)', b); a = re.search(r'href="(/en/asset/[^"]+)"', b); n = re.search(r'<img[^>]+alt="([^"]+)"', b) or re.search(r"<h4[^>]*>.*?>([^<]{8,})<", b, re.S)
        if t and a and n: out[a.group(1)] = (clean(n.group(1)), datetime.fromisoformat(t.group(1)+"+00:00").timestamp())
    return [(k, *v) for k, v in out.items()]


def main(state, alert):
    s = json.load(open(state)) if os.path.exists(state) else {}; told = {k: v for k, v in s.get("told", {}).items() if now-v < 3*86400}; first = not s; lines = []; bad = []
    pac = lambda t: datetime.fromtimestamp(t, ZoneInfo("America/Los_Angeles")).strftime("%b %-d %-I:%M %p Pacific")
    night = datetime.fromtimestamp(now, ZoneInfo("America/Los_Angeles")).hour in (23, 0, 1, 2, 3, 4, 5)   # Cristian sleeps: only big stories ring
    with ThreadPoolExecutor(16) as ex:
        lv = {h: ex.submit(lives, h) for h in LIVES}; fs = [(o, u, ex.submit(get, u)) for o, us in FEEDS.items() for u in us]; u = ex.submit(un).result()
    for h, f in lv.items():
        r = f.result()
        if r is None: bad.append(LIVES[h]+" lives"); continue
        for i, t in r:
            if i not in told: told[i] = now; lines.append(f"LIVE NOW | {LIVES[h]} | {t} | https://www.youtube.com/watch?v={i}")
    if u is None: bad.append("UN Web TV")
    for i, t, at in u or []:
        if i not in told and (POL.search(t) or "stakeout" in t.lower() or "emergency" in t.lower()) and at > now-3*3600: told[i] = now; lines.append(f"UN {'COMING UP' if at > now else 'SPEAKING'} | {t} | {pac(at)} | https://webtv.un.org{i}")
    heads = {}
    for o, u, f in fs:
        x = f.result()
        if x.startswith("ERROR") or ("<item>" not in x and "<entry>" not in x): bad.append(o+" "+x[:60].replace("\n", " ")); continue
        for t, src, title, link in headlines(o, x):
            if 0 <= now-t+600 and now-t < 3600 and not SKIP.search(title): heads[(src, title)] = (t, src, title, link, words(title))
    H = sorted(heads.values(), reverse=True); used = set()
    for a in sorted(H, key=lambda a: -len({b[1] for b in H if len(a[4] & b[4]) >= 2})):
        g = [b for b in H if len(a[4] & b[4]) >= 2 or b is a]; src = {b[1] for b in g}
        if a[2] in used or len(src) < (3 if BIG.search(a[2]) and POL.search(a[2]) else 5)+(3 if night else 0): continue
        used |= {b[2] for b in g}; key = " ".join(sorted(a[4]))
        # already told: at least half of this headline's words were in a story we sent
        if any(k.startswith("w:") and len(a[4] & set(k[2:].split())) >= max(2, len(a[4])/2) for k in told): continue
        # same subject as an alarm of the last 20 minutes to 3 hours: wait (it is looked at again next time), unless two outlets show a clear new turn
        n = {}
        for b in g:
            for w in b[4]: n[w] = n.get(w, 0)+1
        top = ["s:"+w for w in sorted(sorted(n), key=n.get, reverse=True)[:4]]   # two of the four main words the same = same subject
        last = sorted((told.get(t, 0) for t in top+["-", "-"]), reverse=True)[1]; times = sorted((sum(k.startswith("n:"+t+" ") for k in told) for t in top+["-", "-"]), reverse=True)[1]
        if now-last < 1200*min(9, 1+times) and sum(bool(NEWTURN.search(b[2])) for b in g if "w:"+" ".join(sorted(b[4])) not in told) < 2: continue
        for t in top: told[t] = now; told[f"n:{t} {int(now)}"] = now   # each repeat of a subject waits longer, up to 3 hours
        seen = {b[2] for b in g if "w:"+" ".join(sorted(b[4])) in told}   # headlines already sent go last
        for b in g: told["w:"+" ".join(sorted(b[4]))] = now
        lines.append(f"BREAKING, {len(src)} outlets | " + " // ".join(f"{b[1]}: {b[2]} ({pac(b[0])}) {b[3] if len(b[3]) < 120 else ''}".strip() for b in sorted(g, key=lambda b: b[2] in seen)[:4]))
    for t, src, title, link, w in H:   # a big name speaking: one outlet is enough, so we are not waiting for a second one
        if src not in ("C-SPAN", "LiveNOW from FOX") or now-t > 2700 or not (SPEAKS.search(title) and WHO.search(title) and POL.search(title)): continue
        if any(k[:2] in ("w:", "p:") and len(w & set(k[2:].split())) >= max(2, len(w)/2) for k in told): continue
        told["p:"+" ".join(sorted(w))] = now; lines.append(f"SPEAKING | {src} | {title} ({pac(t)}) {link}")
    if lines and (not first or os.environ.get("TEST")): open(alert, "w").write("NEWS ALARM "+pac(now)+"\n\n"+"\n\n".join("- "+x for x in lines[:6])+"\n")
    json.dump({"told": told, "last": pac(now), "bad": bad}, open(state, "w"), indent=0)
    print(f"{len(H)} headlines in the last hour, {len(lines)} new, first run: {first}, could not read: {bad}"); print("\n".join(lines))


if __name__ == "__main__": main(sys.argv[1], sys.argv[2])
