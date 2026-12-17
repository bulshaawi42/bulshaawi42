#!/usr/bin/env python3
"""Render a complete, self-contained animated GitHub profile from profile.json."""
from __future__ import annotations
import base64, json, math, os, random, re, sys, time, urllib.error, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "profile"
CARDS = PROFILE / "cards"
DATA = json.loads((PROFILE / "profile.json").read_text(encoding="utf-8"))
ICONS = json.loads((PROFILE / "icons.json").read_text(encoding="utf-8"))
STATIC = os.getenv("STATIC", "0") == "1"
TOKEN = os.getenv("GITHUB_TOKEN", "")
USERNAME = os.getenv("GITHUB_USERNAME", DATA.get("username", ""))
BG, BORDER, FG, MUTED = "#F5F3EE", "#E2DED4", "#192B3A", "#667789"
PANEL, PANEL_HI = "#FFFFFF", "#EEF2F4"
TANGERINE, BUTTER, SAGE, BLUSH = "#315E9E", "#B98B43", "#397E67", "#BD7166"
HEAT = ["#EAE8E2", "#D6E5DE", "#AFD1C1", "#78AE91", "#478568", "#B98B43"]
OUT: dict[str, str] = {}
METRICS = {"commits": 0, "prs": 0, "issues": 0, "stars": 0, "followers": 0, "repos": 0,
           "contributed": 0, "contributions": 0, "calendar": [], "languages": {}, "account_years": 0,
           "avatar": "", "sample": True, "name": DATA.get("name", "Your Name"), "location": DATA.get("location", "Your City"),
           "bio": "Sample profile data · add your username to profile/profile.json"}

def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&apos;"))

def api(query: str):
    if not TOKEN or not USERNAME or USERNAME.startswith("YOUR_"): return None
    body = json.dumps({"query": query}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", body,
        {"Authorization": "bearer " + TOKEN, "Content-Type": "application/json", "User-Agent": "profile-cards-renderer"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp: return json.loads(resp.read())
    except Exception as e:
        print(f"GitHub GraphQL unavailable; using labelled sample values ({e})", file=sys.stderr); return None

def load_github():
    end = date.today(); start = end - timedelta(days=364)
    q = f'''query {{ user(login:"{USERNAME}") {{ name login location bio avatarUrl createdAt followers {{totalCount}}
      repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC) {{totalCount nodes {{ stargazerCount languages(first:10) {{edges {{size node {{name}}}}}} }} }}
      contributionsCollection(from:"{start}T00:00:00Z",to:"{end}T23:59:59Z") {{
       contributionCalendar {{ totalContributions weeks {{ contributionDays {{date contributionCount}} }} }}
       totalCommitContributions totalPullRequestContributions totalIssueContributions totalRepositoryContributions
      }} }} }}'''
    res = api(q)
    try:
        if not res: return
        u = res["data"]["user"]
        if not u: return
        cc = u["contributionsCollection"]; repos = u["repositories"]["nodes"]
        lang = {}
        for r in repos:
            for edge in r.get("languages", {}).get("edges", []):
                language = edge["node"]["name"]
                lang[language] = lang.get(language, 0) + edge["size"]
        avatar_bytes=fetch(u["avatarUrl"])
        avatar_href="data:image/jpeg;base64,"+base64.b64encode(avatar_bytes).decode() if avatar_bytes else u["avatarUrl"]
        METRICS.update(sample=False, name=u.get("name") or u["login"], location=u.get("location") or "",
          bio=u.get("bio") or "Building things one commit at a time", avatar=avatar_href, followers=u["followers"]["totalCount"],
          repos=u["repositories"]["totalCount"], stars=sum(r["stargazerCount"] for r in repos), contributed=cc["totalRepositoryContributions"],
          contributions=cc["contributionCalendar"]["totalContributions"], commits=cc["totalCommitContributions"], prs=cc["totalPullRequestContributions"],
          issues=cc["totalIssueContributions"], calendar=[d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]], languages=lang,
          account_years=max(0, (end - datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00")).date()).days // 365))
    except (TypeError, KeyError) as e: print(f"Incomplete GraphQL data; using sample values: {e}", file=sys.stderr)

def fetch(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent":"profile-cards-renderer"})
        with urllib.request.urlopen(req, timeout=20) as r: return r.read()
    except Exception as e:
        print(f"Asset unavailable: {url} ({e})", file=sys.stderr); return b""

FONT_CSS = ""
FONT_BYTES = {}
def load_fonts(chars):
    """Subset the @fontsource WOFF2 sources to the exact text used by this SVG."""
    global FONT_CSS
    try:
        from fontTools.subset import Options, Subsetter
        from fontTools.ttLib import TTFont
    except ImportError:
        return
    specs = [("Bricolage", "bricolage-grotesque", 500), ("Bricolage", "bricolage-grotesque", 700),
             ("Bricolage", "bricolage-grotesque", 800), ("Fragment", "fragment-mono", 400)]
    css = []
    for family, package, weight in specs:
        url = f"https://cdn.jsdelivr.net/npm/@fontsource/{package}/files/{package}-latin-{weight}-normal.woff2"
        raw = fetch(url)
        if not raw: continue
        try:
            font = TTFont(__import__('io').BytesIO(raw)); opt = Options(); opt.flavor = "woff2"
            sub = Subsetter(options=opt); sub.populate(text=chars); sub.subset(font)
            stream = __import__('io').BytesIO(); font.save(stream); payload = base64.b64encode(stream.getvalue()).decode()
            key = f"{family.lower()}-{weight}"; FONT_BYTES[key] = (font, payload)
            css.append(f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{weight};src:url(data:font/woff2;base64,{payload}) format('woff2')}}")
        except Exception as e: print(f"Font subset failed ({package} {weight}): {e}", file=sys.stderr)
    FONT_CSS = "".join(css)

def measure(text, size, family="Bricolage", weight=500):
    key = ("fragment" if family == "Fragment" else "bricolage") + f"-{weight}"
    if key in FONT_BYTES:
        font = FONT_BYTES[key][0]; cmap = font.getBestCmap(); hmtx = font["hmtx"].metrics; upm = font["head"].unitsPerEm
        return sum(hmtx.get(cmap.get(ord(c), ".notdef"), (upm * .55, 0))[0] for c in text) * size / upm
    return sum(0.61 if ord(c) > 255 else .57 for c in text) * size

def svg(name, w, h, body, title="GitHub profile card"):
    css = f'''<style>{FONT_CSS}
      :root{{--bg:{BG};--border:{BORDER};--fg:{FG};--muted:{MUTED};--orange:{TANGERINE};--butter:{BUTTER};--sage:{SAGE};--blush:{BLUSH}}}
      text{{font-family:'Bricolage',system-ui,sans-serif;fill:var(--fg)}} .mono{{font-family:'Fragment','Courier New',monospace}}
      .muted{{fill:var(--muted)}} .card{{fill:var(--bg);stroke:var(--border);stroke-width:1.5}}
      @keyframes float{{50%{{transform:translateY(-7px)}}}} @keyframes pulse{{50%{{opacity:.45}}}}
      @keyframes rise{{from{{transform:scaleY(.03);transform-origin:bottom}}to{{transform:scaleY(1);transform-origin:bottom}}}}
      @keyframes glow{{50%{{filter:drop-shadow(0 0 5px {TANGERINE})}}}} @keyframes orbit{{to{{transform:rotate(360deg)}}}}
      @keyframes type{{0%,15%{{width:0}}45%,70%{{width:100%}}100%{{width:0}}}} @keyframes blink{{50%{{opacity:0}}}}
      @keyframes bob{{50%{{transform:translateY(-4px)}}}} @keyframes sweep{{to{{transform:translateX(1500px)}}}}
      @keyframes turn{{to{{transform:rotateY(360deg)}}}} @keyframes assemble{{0%,100%{{opacity:.2;transform:translate(0,0)}}35%,70%{{opacity:1;transform:translate(0,0)}}}}
      @keyframes drop{{0%{{transform:translateY(-40px);opacity:0}}70%{{transform:translateY(5px);opacity:1}}100%{{transform:translateY(0)}}}}
      .float{{animation:float 4s ease-in-out infinite}} .pulse{{animation:pulse 1.5s infinite}} .rise{{animation:rise 1.2s ease-out both}}
      .orbit{{transform-origin:center;animation:orbit 18s linear infinite}} .glow{{animation:glow 3s ease-in-out infinite}}
      .drop{{animation:drop .5s cubic-bezier(.3,1.5,.5,1) both}} .bubble{{animation:float 3s ease-in-out infinite}}
      @media(prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}}}
      {'' if not STATIC else '*{animation:none!important;transition:none!important}'}
    </style>'''
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">{css}<title>{esc(title)}</title><defs>
      <linearGradient id="ring"><stop stop-color="{TANGERINE}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>
      <radialGradient id="ball"><stop stop-color="#fff"/><stop offset=".68" stop-color="#D7D0C5"/><stop offset=".91" stop-color="#B7AD9E"/><stop offset="1" stop-color="#81796E"/></radialGradient>
      <linearGradient id="gold"><stop stop-color="#80602F"/><stop offset=".3" stop-color="#C79C51"/><stop offset=".55" stop-color="#F4E2B7"/><stop offset=".8" stop-color="#B98B43"/><stop offset="1" stop-color="#604824"/></linearGradient>
      <linearGradient id="shine"><stop stop-color="#315E9E" stop-opacity="0"/><stop offset=".5" stop-color="#315E9E" stop-opacity=".10"/><stop offset="1" stop-color="#315E9E" stop-opacity="0"/></linearGradient>
      <clipPath id="round"><rect x="1" y="1" width="{w-2}" height="{h-2}" rx="18"/></clipPath>
      </defs><rect class="card" x=".75" y=".75" width="{w-1.5}" height="{h-1.5}" rx="18"/><g clip-path="url(#round)">{body}</g></svg>'''

def write(name,w,h,body,title=None): OUT[name] = svg(name,w,h,body,title or name.replace("-"," ").title())
def label(x,y,s,size=14,fill=None,weight=500,cls=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" class="{cls}"'+(f' fill="{fill}"' if fill else '')+f'>{esc(s)}</text>'
def icon(name,x,y,size=22,color=None):
    key=name.lower(); col=color or ICONS.get(key,{}).get("color",FG)
    if key=="website":
        return f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/></svg>'
    if key=="email":
        return f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/></svg>'
    it=ICONS.get(key,ICONS["github"])
    return f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24"><path fill="{col}" d="{it["path"]}"/></svg>'
def head(title,kicker="PROFILE / FIELD NOTES",w=1280):
    return label(34,38,kicker,11,SAGE,400,"mono")+label(34,78,title,34,FG,800)+f'<path d="M34 101 H{w-34}" stroke="{BORDER}"/><path d="M34 101 H76" stroke="{TANGERINE}" stroke-width="2"/>'
def safe_num(n): return f"{int(n):,}"

def avatar(x,y,r=44):
    if METRICS["avatar"]:
        return f'<circle cx="{x}" cy="{y}" r="{r+6}" fill="none" stroke="url(#ring)" stroke-width="3"/><image href="{esc(METRICS["avatar"])}" x="{x-r}" y="{y-r}" width="{2*r}" height="{2*r}" clip-path="url(#avatarclip)" preserveAspectRatio="xMidYMid slice"/><circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="{BORDER}"/>'
    return f'<circle cx="{x}" cy="{y}" r="{r+6}" fill="none" stroke="url(#ring)" stroke-width="3"/><circle cx="{x}" cy="{y}" r="{r}" fill="{PANEL_HI}"/><text x="{x}" y="{y+10}" font-size="30" text-anchor="middle" fill="{SAGE}">{esc((DATA.get("name") or "U")[:1])}</text>'

def make_header():
    b = '<defs><clipPath id="avatarclip"><circle cx="164" cy="179" r="76"/></clipPath></defs>'
    b += f'<circle cx="164" cy="179" r="96" fill="none" stroke="{BORDER}" stroke-dasharray="2 5"/>'
    cal=METRICS["calendar"] or [{"date":str(date.today()-timedelta(days=i)),"contributionCount":random.Random(i).randint(0,14)} for i in range(364,-1,-1)]
    for i in range(52):
        a=(i/52*math.tau)-math.pi/2; n=sum(d.get("contributionCount",0) for d in cal[i*7:(i+1)*7]); level=min(5,int(n/6))
        x1,y1=164+math.cos(a)*101,179+math.sin(a)*101; x2,y2=164+math.cos(a)*111,179+math.sin(a)*111
        b+=f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{HEAT[level]}" stroke-width="3" stroke-linecap="round"/>'
    b += '<g class="orbit" style="transform-origin:164px 179px">'
    for i,s in enumerate(["python","typescript","javascript","react","nodejs","docker","postgresql","github"]):
        a=i*math.tau/8; x,y=164+math.cos(a)*132,179+math.sin(a)*132; b+=icon(s,x-10,y-10,18)
    b += '</g>'+avatar(164,179,76)+f'<circle cx="220" cy="234" r="10" fill="{PANEL}" stroke="{SAGE}"/><circle cx="220" cy="234" r="4" fill="{SAGE}" class="pulse"/>'
    b += label(340,57,"~/github $ whoami",15,SAGE,400,"mono")+label(340,141,METRICS["name"],70,FG,800)
    role_line=" · ".join(DATA.get("roles",[DATA.get("role","Front-end Developer")])[:2])
    b+=f'<text x="343" y="183" class="mono" font-size="18" fill="{TANGERINE}">{esc(role_line)}<tspan fill="{TANGERINE}" class="pulse"> ▌</tspan></text>'
    detail_y=224
    if METRICS["location"]: b+=label(340,detail_y,"⌖  "+str(METRICS["location"]),15,MUTED,400,"mono"); detail_y+=28
    if DATA.get("college"): b+=label(340,detail_y,"▤  "+str(DATA["college"]),15,MUTED,400,"mono"); detail_y+=28
    if DATA.get("learning"): b+=label(340,detail_y,"↗  "+str(DATA["learning"]),15,MUTED,400,"mono"); detail_y+=28
    b+=label(340,316,str(METRICS["bio"])[:82],14,FG)
    for i,(v,k,c) in enumerate([(METRICS["followers"],"FOLLOWERS",TANGERINE),(METRICS["stars"],"STARS",BUTTER),(METRICS["repos"],"REPOS",SAGE),(METRICS["contributions"],"YEAR CONTRIBUTIONS",BLUSH)]):
        x=340+i*205;b+=label(x,370,safe_num(v),26,c,800)+label(x,393,k,10,MUTED,400,"mono")
    b+=label(340,429,"PROFILE · @"+USERNAME,11,MUTED,400,"mono")
    b+=f'<a href="https://github.com/{esc(USERNAME)}"><rect x="340" y="447" width="260" height="34" rx="8" fill="{PANEL_HI}" stroke="{BORDER}"/><text x="354" y="469" class="mono" font-size="13" fill="{TANGERINE}">↗  github.com/{esc(USERNAME)}</text></a>'
    # photo-tile mosaic cue and scan line, all within sandbox-safe SVG/CSS.
    b+='<circle cx="164" cy="179" r="71" fill="none" stroke="url(#shine)" stroke-width="18" opacity=".2" class="glow"/>'
    write("01-header.svg",1280,510,b,"Profile header")

def make_about():
    b=head("A little about me","02 / THE HUMAN BEHIND THE COMMITS")
    b+=avatar(90,122,22)+label(126,119,"online · usually replies in a commit",15,SAGE,600)+label(126,141,"a tiny conversation about how I work",11,MUTED,400,"mono")
    prompts=[("What are you building?","Useful things with thoughtful details."),("What do you enjoy most?","Turning a fuzzy idea into a clear interface."),("What is your default mode?","Curious, collaborative, and always learning."),("What are you learning now?",DATA.get("learning","New tools and better ways to build."))]
    y=205
    for i,(q,a) in enumerate(prompts):
        b+=f'<g class="bubble" style="animation-delay:{i*.18}s">{label(40,y,q,16,FG,500)}<rect x="40" y="{y+12}" width="12" height="22" rx="6" fill="{BORDER}"/>{label(54,y+29,"···",12,MUTED,400,"mono")}</g>'
        b+=f'<g class="bubble" style="animation-delay:{i*.18+.35}s"><rect x="620" y="{y-20}" width="620" height="52" rx="17" fill="{PANEL_HI}" stroke="{BORDER}"/><rect x="620" y="{y-20}" width="4" height="52" rx="2" fill="{TANGERINE}"/><text x="650" y="{y+12}" font-size="16" fill="{FG}">{esc(a)}</text></g>'
        y+=67
    write("02-about.svg",1280,500,b,"About me")

def make_stack():
    b=head("A focused toolkit","03 / FRONT-END FOUNDATIONS")
    skills=DATA.get("skills",[])[:4]
    details={"HTML":"Structure & semantics","CSS":"Responsive visual systems","JavaScript":"Interactive experiences","GitHub Pages":"Simple, reliable publishing"}
    accents=[TANGERINE,SAGE,BUTTER,BLUSH]
    for i,name in enumerate(skills):
        x=42+i*304; y=139; color=accents[i%len(accents)]
        key=re.sub(r'[^a-z]','',name.lower()); key=key if key in ICONS else "github"
        b+=f'<g class="float" style="animation-delay:{i*.12}s"><rect x="{x}" y="{y}" width="276" height="238" rx="18" fill="{PANEL}" stroke="{BORDER}"/><rect x="{x+1}" y="{y+1}" width="274" height="4" rx="2" fill="{color}"/>'
        b+=label(x+22,y+34,f"0{i+1}  /  CORE SKILL",10,MUTED,400,"mono")
        b+=f'<circle cx="{x+52}" cy="{y+102}" r="29" fill="{BG}" stroke="{BORDER}"/>{icon(key,x+40,y+90,24)}'
        b+=label(x+22,y+164,name,22,FG,700)+label(x+22,y+194,details.get(name,"Front-end development"),12,MUTED,400,"mono")
        b+=f'<path d="M{x+22} {y+214} H{x+254}" stroke="{BORDER}"/><circle cx="{x+254}" cy="{y+214}" r="3" fill="{color}"/></g>'
    write("03-tech-stack.svg",1280,500,b,"Tech stack")

def make_stats():
    b=head("GitHub stats","04A / THE NUMBERS",630)
    vals=[("Commits",METRICS["commits"],TANGERINE),("Pull requests",METRICS["prs"],SAGE),("Issues",METRICS["issues"],BUTTER),("Stars",METRICS["stars"],BLUSH),("Repositories",METRICS["repos"],SAGE)]
    for i,(name,val,c) in enumerate(vals):
        y=145+i*57; height=21+15*math.log10(val+1); b+=label(36,y+6,name,12,MUTED,400,"mono")
        b+=f'<path d="M185 {y+10} l16 -10 v{height} h-16z" fill="{c}" opacity=".5"/><rect class="rise" x="201" y="{y-height+10}" width="{min(250,math.log10(val+1)*68):.1f}" height="{height}" rx="5" fill="{c}"/>{label(470,y+6,safe_num(val),14,FG,700,"mono")}'
    b+=f'<circle cx="548" cy="183" r="38" fill="url(#gold)" stroke="{BUTTER}" stroke-width="2" class="glow"/><text x="548" y="194" text-anchor="middle" font-size="27" fill="#382716" font-weight="800">A</text>'
    b+=label(510,245,"CURRENT RANK",10,MUTED,400,"mono")
    write("04a-github-stats.svg",630,420,b,"GitHub stats")

def make_languages():
    b=head("Most used languages","04B / BY REPOSITORY",630); langs=METRICS["languages"] or {"Python":42,"TypeScript":31,"JavaScript":17,"Other":10}; total=sum(langs.values()) or 1
    palette=[TANGERINE,SAGE,BUTTER,BLUSH,"#B7AD9E","#9C745D"]; cx,cy,r=310,224,96; start=-math.pi/2
    for i,(name,val) in enumerate(sorted(langs.items(),key=lambda x:-x[1])[:6]):
        frac=val/total; end=start+frac*math.tau; x1,y1=cx+r*math.cos(start),cy+r*math.sin(start); x2,y2=cx+r*math.cos(end),cy+r*math.sin(end); large=1 if frac>.5 else 0; c=palette[i%len(palette)]
        b+=f'<path d="M{x1:.1f} {y1:.1f} A{r} {r} 0 {large} 1 {x2:.1f} {y2:.1f} L{cx} {cy}Z" fill="{c}" stroke="{BG}" stroke-width="4" class="drop" style="animation-delay:{i*.12}s"/><path d="M{x1:.1f} {y1+13:.1f} A{r} {r} 0 {large} 1 {x2:.1f} {y2+13:.1f} L{cx} {cy+13}Z" fill="{c}" opacity=".38"/>'
        start=end
    b+=f'<circle cx="{cx}" cy="{cy}" r="49" fill="{BG}"/>'+label(cx,cy,"LANGUAGES",10,MUTED,400,"mono")
    y=152
    for i,(name,val) in enumerate(sorted(langs.items(),key=lambda x:-x[1])[:6]):
        pct=val/total*100; c=palette[i%len(palette)]; b+=f'<circle cx="465" cy="{y-4}" r="5" fill="{c}"/>'+label(480,y,name,13,FG)+label(585,y,f"{pct:.0f}%",12,MUTED,400,"mono"); y+=36
    write("04b-languages.svg",630,420,b,"Most used languages")

def streak_info():
    c=METRICS["calendar"]
    vals=[int(x.get("contributionCount",0)) for x in c]
    total=sum(vals); longest=cur=0
    for x in vals:
        if x:cur+=1;longest=max(longest,cur)
        else:cur=0
    now=0
    for x in reversed(vals):
        if x:now+=1
        elif now:break
    return total,now,longest
def make_streak():
    total,cur,longest=streak_info(); b=head("Consistency, over time","05 / SHOWING UP")
    cards=[("TOTAL CONTRIBUTIONS",total,TANGERINE,"Last 12 months"),("CURRENT STREAK",cur,BUTTER,"Active days in a row"),("LONGEST STREAK",longest,SAGE,"Personal best")]
    for i,(title,val,c,sub) in enumerate(cards):
        x=45+i*410;b+=f'<rect x="{x}" y="145" width="370" height="225" rx="18" fill="{PANEL}" stroke="{BORDER}"/>'+label(x+24,185,title,11,MUTED,400,"mono")+label(x+24,260,safe_num(val),51,c,800)+label(x+24,300,sub,14,MUTED)
        if i==1:b+=f'<circle cx="{x+316}" cy="245" r="42" fill="none" stroke="{BORDER}" stroke-width="8"/><circle cx="{x+316}" cy="245" r="42" fill="none" stroke="{c}" stroke-width="8" stroke-dasharray="{min(264,cur*8)} 264" transform="rotate(-90 {x+316} 245)"/><text x="{x+316}" y="252" text-anchor="middle" font-size="27">🔥</text>'
        else:b+=f'<path d="M{x+280} 300 Q{x+316} 240 {x+352} 300" fill="none" stroke="{c}" stroke-width="3"/>'
        b+=label(x+24,340,(date.today()-timedelta(days=364)).isoformat()+"  →  "+date.today().isoformat(),10,MUTED,400,"mono")
    write("05-streak.svg",1280,420,b,"Contribution streak")

def make_tetris():
    b=head("Contribution Tetris","06 / EVERY DAY COUNTS")
    grid=METRICS["calendar"]
    if not grid:grid=[{"date":str(date.today()-timedelta(days=364-i)),"contributionCount":(i*7+i//5)%12} for i in range(365)]
    daynames=["Mon","Wed","Fri"]; months=[]; last=""
    for i,d in enumerate(grid):
        dt=datetime.strptime(d["date"],"%Y-%m-%d"); col=i//7; row=(dt.weekday()+1)%7; x=90+col*21; y=172+row*23; n=d.get("contributionCount",0); lev=min(5,int(n/5)); delay=col*.018+row*.012
        if dt.strftime("%b")!=last: months.append((x,dt.strftime("%b")));last=dt.strftime("%b")
        title=f'{dt.strftime("%b %d, %Y")}: {n} contributions'
        b+=f'<rect x="{x}" y="{y}" width="16" height="17" rx="4" fill="{HEAT[lev]}" class="drop" style="animation-delay:{delay:.2f}s"><title>{esc(title)}</title></rect>'
        if dt==date.today():b+=f'<rect x="{x-2}" y="{y-2}" width="20" height="21" rx="5" fill="none" stroke="{BUTTER}" class="pulse"/>'
    for x,m in months:b+=label(x,153,m,10,MUTED,400,"mono")
    for i,n in enumerate(daynames):b+=label(40,197+i*46,n,10,MUTED,400,"mono")
    # overhead crane with a trolley, cable, and claw aligned to a column
    b+=f'<path d="M76 137 H1200" stroke="{BORDER}" stroke-width="4"/><g class="float"><rect x="440" y="124" width="58" height="20" rx="5" fill="{BUTTER}"/><path d="M469 144v25m-10 0h20l-5 8h-10z" fill="none" stroke="{BUTTER}" stroke-width="3"/><rect x="460" y="160" width="18" height="18" rx="4" fill="{BUTTER}"/></g>'
    b+=label(90,367,"LESS",10,MUTED,400,"mono")
    for i,c in enumerate(HEAT):b+=f'<rect x="{145+i*23}" y="353" width="18" height="15" rx="3" fill="{c}"/>'
    b+=label(290,367,"MORE",10,MUTED,400,"mono")+label(965,367,"YEARLY CONTRIBUTIONS  ·  "+safe_num(METRICS["contributions"]),11,SAGE,400,"mono")
    write("06-contribution-tetris.svg",1280,410,b,"Contribution calendar")

def make_activity():
    b=head("The last 60 days","07 / ACTIVITY RIDGE")
    cal=METRICS["calendar"][-60:] or [{"date":"", "contributionCount":(i*7)%13} for i in range(60)]; vals=[d.get("contributionCount",0) for d in cal]; maxv=max(vals+[1]); points=[]
    for i,n in enumerate(vals):
        x=100+i*18; y=330-n/maxv*150; points.append((x,y))
    for i in range(0,61,5):
        x=100+i*18;b+=f'<path d="M{x} 345 l28 -13 M{x} 345 v-170" stroke="{BORDER}" stroke-width="1"/>'
    for (x,y),(nx,ny) in zip(points,points[1:]):
        mid=(x+nx)/2; b+=f'<path d="M{x} {y+22} L{nx} {ny+22} L{nx} {ny} L{x} {y}Z" fill="{TANGERINE}" opacity=".24"/><path d="M{x} {y} L{nx} {ny}" stroke="{BUTTER}" stroke-width="4"/>'
    b+=f'<path d="M100 345 L100 330 '+' '.join(f'L{x} {y}' for x,y in points)+f' L{points[-1][0]} 345Z" fill="url(#shine)" opacity=".4"/>'
    peak=max(range(len(vals)),key=lambda i:vals[i]);x,y=points[peak];b+=f'<circle cx="{x}" cy="{y}" r="7" fill="{TANGERINE}" class="glow"/><rect x="{x-53}" y="{y-42}" width="116" height="27" rx="8" fill="{PANEL}" stroke="{BORDER}"/>'+label(x-43,y-24,f"PEAK · {vals[peak]}",11,TANGERINE,600,"mono")
    b+=f'<circle r="5" fill="{FG}">'
    if not STATIC: b+='<animateMotion dur="12s" repeatCount="indefinite" path="M100 330 '+' '.join(f'L{x} {y}' for x,y in points)+'"/>'
    b+='</circle>'
    write("07-activity.svg",1280,420,b,"Recent contribution activity")

def make_trophies():
    b=head("Trophy cabinet","08 / EARNED OVER TIME")
    metrics=[("COMMITS",METRICS["commits"],500),("STARS",METRICS["stars"],250),("PULL REQUESTS",METRICS["prs"],100),("REPOSITORIES",METRICS["repos"],30),("FOLLOWERS",METRICS["followers"],250),("ISSUES",METRICS["issues"],80),("YEARS",METRICS["account_years"],5)]
    for i,(name,val,threshold) in enumerate(metrics):
        x=40+i*172; tier=2 if val>=threshold else (1 if val>=threshold*.4 else 0); metal=["#A97650","#AEB9C2","url(#gold)"][tier]; rank=["BRONZE","SILVER","GOLD"][tier]
        b+=f'<rect x="{x}" y="145" width="154" height="242" rx="16" fill="{PANEL}" stroke="{BORDER}"/><rect x="{x}" y="145" width="154" height="3" rx="2" fill="{metal}"/>'+label(x+16,177,name,9,MUTED,700,"mono")
        b+=f'<circle cx="{x+77}" cy="228" r="39" fill="{metal}" stroke="{BORDER}" stroke-width="2"/><circle cx="{x+77}" cy="228" r="30" fill="{PANEL}" opacity=".9"/><text x="{x+77}" y="238" text-anchor="middle" font-size="24" fill="{metal}" font-weight="800">✦</text>'
        b+=label(x+77,295,safe_num(val),25,FG,800)+label(x+77,319,rank,10,metal,700,"mono")
        b+=f'<rect x="{x+16}" y="350" width="122" height="5" rx="3" fill="{BORDER}"/><rect x="{x+16}" y="350" width="{122*min(1,val/threshold):.1f}" height="5" rx="3" fill="{metal}"/>'
    write("08-trophies.svg",1280,430,b,"Trophy cabinet")

def make_achievements():
    b=head("Achievements","09 / THE LITTLE MILESTONES")
    achievements=[]
    # GitHub's achievements tab is public HTML; scrape recognized titles when available.
    # GitHub may omit or reshape this page, so the illustrative glyph cabinet is retained as fallback.
    if USERNAME and not USERNAME.startswith("YOUR_"):
        page=fetch(f"https://github.com/{USERNAME}?tab=achievements").decode("utf-8","ignore")
        templates=[("Quickdraw","Fast close",BUTTER,"↯"),("Pair Extraordinaire","Co-authored commits",SAGE,"∞"),("Pull Shark","Merged pull requests",TANGERINE,"⌁"),("YOLO","Merged without review",BLUSH,"✦"),("Galaxy Brain","Helpful discussions",SAGE,"✧"),("Starstruck","Popular repository",BUTTER,"☆"),("Arctic Code Vault","Archive contributor",BLUSH,"⬡"),("Public Sponsor","Supports maintainers",TANGERINE,"♥")]
        known={"Quickdraw","Pair Extraordinaire","Pull Shark","YOLO","Galaxy Brain","Starstruck","Arctic Code Vault Contributor","Public Sponsor"}
        found=[]
        for title in known:
            if title.lower() in page.lower():
                title2="Arctic Code Vault" if title.startswith("Arctic") else title
                match=next((a for a in templates if a[0]==title2),None)
                if match and match not in found: found.append(match)
        if found: achievements=found
    if not achievements:
        b+=f'<rect x="40" y="135" width="1200" height="150" rx="18" fill="{PANEL}" stroke="{BORDER}"/>'+label(72,194,"No public achievement data available in this render.",20,FG,700)+label(72,228,"The scheduled GitHub refresh checks your achievements page and updates this card when it can.",13,MUTED,400,"mono")
        write("09-achievements.svg",1280,330,b,"GitHub achievements")
        return
    for i,(name,desc,c,glyph) in enumerate(achievements):
        col=i%4; row=i//4; x=55+col*305;y=145+row*145
        b+=f'<polygon points="{x+48},{y} {x+88},{y+23} {x+88},{y+69} {x+48},{y+92} {x+8},{y+69} {x+8},{y+23}" fill="{PANEL_HI}" stroke="{c}" stroke-width="2" class="float" style="animation-delay:{i*.15}s"/><text x="{x+48}" y="{y+59}" text-anchor="middle" font-size="35" fill="{c}">{glyph}</text>'+label(x+105,y+37,name,16,FG,700)+label(x+105,y+61,desc,11,MUTED,400,"mono")
        b+=f'<rect x="{x+105}" y="{y+75}" width="40" height="19" rx="9" fill="{c}"/><text x="{x+125}" y="{y+89}" font-size="10" text-anchor="middle" fill="{BG}" class="mono">x2</text>'
    b+=label(55,430,"Achievements can be personalized after a public GitHub profile is configured.",11,MUTED,400,"mono")
    write("09-achievements.svg",1280,465,b,"GitHub achievements")

def make_coding():
    b=head("Competitive programming","10 / SOLVE · LEARN · REPEAT")
    items=[("leetcode","LeetCode","Solved problems",DATA["coding"].get("leetcode",0),TANGERINE),("codechef","CodeChef","Problems practiced",DATA["coding"].get("codechef",0),BLUSH),("geeksforgeeks","GeeksforGeeks","Problems solved",DATA["coding"].get("geeksforgeeks",0),SAGE),("hackerrank","HackerRank","Skills earned",DATA["coding"].get("hackerrank",0),BUTTER)]
    for i,(key,name,sub,num,c) in enumerate(items):
        connected = num is not None
        progress = min(240,max(6,(num or 0)/2000*240)) if connected else 0
        x=38+i*310;b+=f'<rect x="{x}" y="130" width="286" height="240" rx="18" fill="{PANEL}" stroke="{BORDER}"/><rect x="{x}" y="130" width="286" height="4" rx="2" fill="{c}"/><text x="{x+266}" y="210" text-anchor="end" font-size="100" font-weight="800" fill="{c}" opacity=".10">{name[:1]}</text>'
        b+=icon(key,x+22,152,28,c)+f'<text x="{x+60}" y="174" font-size="18" fill="{FG}" font-weight="700">{esc(name)}</text>'
        shown=safe_num(num) if connected else "—"
        caption=sub if connected else "Connect your profile"
        b+=f'<text x="{x+22}" y="255" font-size="48" fill="{c}" font-weight="800">{shown}</text>'+f'<text x="{x+22}" y="280" font-size="12" fill="{MUTED}" class="mono">{esc(caption)}</text>'
        b+=f'<rect x="{x+22}" y="324" width="240" height="5" rx="3" fill="{BORDER}"/><rect x="{x+22}" y="324" width="{progress}" height="5" rx="3" fill="{c}"/><path d="M{x-15} 110l50 260h32l-50-260z" fill="url(#shine)" opacity=".35"/>'
    write("10-coding-platforms.svg",1280,410,b,"Competitive programming")

def make_projects():
    b=head("A few things I’ve made","11 / SMALL IDEAS, REAL BUILDS")
    for i,p in enumerate(DATA.get("projects",[])[:4]):
        x=38+i*310;y=132; c=[TANGERINE,BLUSH,SAGE,BUTTER][i]
        url=p.get("url",DATA.get("links",{}).get("website",f"https://github.com/{USERNAME}")+"#work")
        b+=f'<a href="{esc(url)}"><rect x="{x}" y="{y}" width="286" height="260" rx="18" fill="{PANEL}" stroke="{BORDER}"/><rect x="{x}" y="{y}" width="4" height="260" rx="2" fill="{c}"/><text x="{x+20}" y="{y+40}" font-size="19" font-weight="700" fill="{FG}">{esc(p["name"])}</text><rect x="{x+210}" y="{y+20}" width="58" height="22" rx="11" fill="{PANEL_HI}" stroke="{BORDER}"/><text x="{x+239}" y="{y+35}" text-anchor="middle" font-size="10" class="mono" fill="{MUTED}">PUBLIC</text>'
        desc=p["description"]
        # Two balanced description lines with a fixed visual width.
        words=desc.split(); lines=[""]; 
        for word in words:
            if len(lines[-1])+len(word)>34: lines.append("")
            lines[-1]+=(" " if lines[-1] else "")+word
        for j,line in enumerate(lines[:2]):b+=f'<text x="{x+20}" y="{y+100+j*19}" font-size="12" fill="{MUTED}">{esc(line)}</text>'
        b+=f'<rect x="{x+20}" y="{y+207}" width="95" height="24" rx="12" fill="{PANEL_HI}" stroke="{BORDER}"/><text x="{x+67}" y="{y+223}" text-anchor="middle" font-size="11" class="mono" fill="{FG}">● {esc(p["language"])}</text>'
        for k,key in enumerate(p.get("tech",[])[:4]):b+=icon(key,x+139+k*28,y+209,20)
        b+='</a>'
    write("10-projects.svg",1280,430,b,"Selected projects")

def make_links():
    b=head("Find me around the web","12 / SAY HELLO")
    links=[]
    for key,title,url in [("github","GITHUB",DATA["links"].get("github",f"https://github.com/{USERNAME}")),("website","PORTFOLIO",DATA["links"].get("website","")),("email","EMAIL","mailto:"+DATA["links"].get("email","")),("linkedin","LINKEDIN",DATA["links"].get("linkedin","")),("leetcode","LEETCODE",DATA["links"].get("leetcode","")),("codechef","CODECHEF",DATA["links"].get("codechef","")),("geeksforgeeks","GFG",DATA["links"].get("geeksforgeeks","")),("hackerrank","HACKERRANK",DATA["links"].get("hackerrank",""))]:
        if url: links.append((key,title,url))
    for key,title,url in [("somdev","SOMDEV TEAM",DATA["links"].get("somdev","")),("phpinnovators","PHP INNOVATORS",DATA["links"].get("phpinnovators",""))]:
        if url: links.append(("github",title,url))
    step=176; start_x=(1280-len(links)*step+18)//2
    for i,(key,title,url) in enumerate(links):
        x=start_x+i*step;b+=f'<a href="{esc(url)}"><rect x="{x}" y="120" width="170" height="82" rx="15" fill="{PANEL}" stroke="{BORDER}"/><path d="M{x+16} 199h138" stroke="{TANGERINE}" stroke-width="2" class="glow"/>'+icon(key,x+71,135,28)+f'<text x="{x+85}" y="185" text-anchor="middle" font-size="10" class="mono">{esc(title)}</text></a>'
    footer="Thanks for stopping by — let's build something that scales."
    b+=label(640,270,"$ "+footer,14,MUTED,400,"mono")
    write("11-links.svg",1280,320,b,"Links and contact")

def main():
    CARDS.mkdir(parents=True,exist_ok=True)
    for old in CARDS.glob("*.svg"): old.unlink()
    load_github()
    # Use chars from the exact card text; use the complete profile/card content as the subset.
    content=" ".join(str(DATA)+" "+str(METRICS)+" "+"GitHub profile stats commits followers repositories contributions About me Competitive programming")
    load_fonts(content)
    for maker in [make_header,make_about,make_stack,make_stats,make_languages,make_streak,make_tetris,make_activity,make_trophies,make_achievements,make_coding,make_projects,make_links]: maker()
    for name,markup in OUT.items(): (CARDS/name).write_text(markup,encoding="utf-8")
    print(f"Rendered {len(OUT)} SVG cards to {CARDS}")
    if METRICS["sample"]: print("Using labelled sample GitHub metrics. Set GITHUB_TOKEN and GITHUB_USERNAME to fetch your profile.")

if __name__ == "__main__": main()
