"""PODCAST BELL. Free, no AI, no accounts. Reads YouTube's public channel feeds.
Rings when 1) one of the MAIN shows puts out a new full episode, or 2) any clip or episode of any show is exploding (views per hour).
python3 podcasts.py STATE.json ALERT.md [--test]     ALERT.md is written only when there is something new."""
import html, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
MAIN = {"Diary of a CEO": "UCGq-a57w-aPwyi3pW7XLiHw", "PBD Podcast": "UCGX7nGXpz-CmO_Arg-cgJ7A", "Tucker Carlson": "UCGttrUON87gWfU6dMWm1fcA", "Jack Neel": "UCFRCiFkWWJN2rO6dsKU9-1A",
        "Predictive History": "UC11aHtNnc5bEPLI4jf6mnYg", "Cyrus Janssen": "UCxEQsjgRRfGWiJJu_PDygxw", "Myron Gaines": "UC4HttNRwamCTHVu_H6i-uvw", "60 Minutes": "UCsN32BtMd0IoByjJRNF12cw", "Candace Owens": "UCL0u5uz7KZ9q-pe-VC8TY-w"}
MORE = {"Shawn Ryan Show": "UCkoujZQZatbqy4KGcgjpVxQ", "Joe Rogan": "UCzQUP1qoWDoEbmsQxvdjxgQ", "Piers Morgan Uncensored": "UCatt7TBjfBkiJWx8khav_Gg", "Megyn Kelly": "UCzJXNzqz6VMHSNInQt_7q6w", "Ben Shapiro": "UCnQC_G5Xsjhp9fEJKuIcrSw",
        "Theo Von": "UC5AQEUAwCh1sGDvkQtkDWUQ", "Lex Fridman": "UCSHZKyawb77ixDdsGog4iWA", "Russell Brand": "UCswH8ovgUp5Bdg-0_JTYFNw", "All-In": "UCESLZhusAkFfsNsApnjF_Cg", "Breaking Points": "UCDRIjKy6eZOvKtOELtTdeUA",
        "Judging Freedom": "UCDkEYb-TXJVWLvOokshtlsw", "Glenn Diesen": "UCZFCDIHTe9HGxtIuVDpBz7g", "Dave Smith": "UCEfe80CP2cs1eLRNQazffZw", "Triggernometry": "UC7oPkqeHTwuOZ5CZ-R9f-6w", "Rubin Report": "UCJdKr0Bgd_5saZYqLCa9mng",
        "Jimmy Dore": "UC3M7l8ved_rYQ45AVzS0RGA", "Timcast IRL": "UCLwNTXWEjVd2qIHLcXxQWxA", "Chris Williamson": "UCIaH-gZIVC432YRjNVvnyCA", "Valuetainment": "UCIHdDJ0tjn_3j-FS7s_X1kQ", "Danny Jones": "UCbtV5L8TVB0zQ9khThGApLw"}
SKIP = re.compile(r"\b(fuentes|groyper\w*)\b", re.I)   # shows and guests we leave out
HOT = 20000   # views per hour that count as exploding
now = time.time()


def feed(a):
    n, i = a
    try: x = urllib.request.urlopen(urllib.request.Request("https://www.youtube.com/feeds/videos.xml?channel_id="+i, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read().decode("utf-8", "replace")
    except Exception as e: return n, None
    out = []
    for b in re.findall(r"<entry>(.*?)</entry>", x, re.S):
        g = lambda p: (re.search(p, b, re.S) or [0, ""])[1]
        t = datetime.fromisoformat(g(r"<published>(.*?)<")).timestamp(); v = int(g(r'views="(\d+)"') or 0); url = g(r'<link rel="alternate" href="(.*?)"')
        out.append((g(r"<yt:videoId>(.*?)<"), html.unescape(g(r"<title>(.*?)</title>")), t, v, url))
    return n, out


def main(state, alert):
    s = json.load(open(state)) if os.path.exists(state) else {}; told = {k: v for k, v in s.items() if now-v < 20*86400}; first = not s; ep, hot, bad = [], [], []
    pac = lambda t: datetime.fromtimestamp(t, ZoneInfo("America/Los_Angeles")).strftime("%b %-d %-I:%M %p Pacific")
    with ThreadPoolExecutor(8) as ex: res = list(ex.map(feed, [*MAIN.items(), *MORE.items()]))
    for n, r in res:
        if r is None: bad.append(n); continue
        for i, title, t, v, url in r:
            h = (now-t)/3600
            if h > 48 or SKIP.search(title): continue
            if n in MAIN and "/shorts/" not in url and "e:"+i not in told: told["e:"+i] = now; ep.append(f"NEW | {n} | {title} | {pac(t)} | {url}")
            if h > .5 and v/h >= HOT and v > 40000 and "h:"+i not in told: told["h:"+i] = now; hot.append((v/h, f"EXPLODING, {v/h:,.0f} views an hour | {n} | {title} | {v:,} views in {h:.0f} h | {url}"))
    lines = [x for _, x in sorted(hot, reverse=True)[:5]]+ep[:20]
    if lines and (not first or "--test" in sys.argv): open(alert, "w").write("PODCAST BELL "+pac(now)+"\n\n"+"\n\n".join("- "+x for x in lines)+"\n")
    json.dump(told, open(state, "w"), indent=0); print(len(ep), "new episodes,", len(hot), "exploding, first run:", first, "could not read:", bad); print("\n".join(lines))
    if len(bad) > 15: sys.exit("most feeds could not be read")


if __name__ == "__main__": main(sys.argv[1], sys.argv[2])
