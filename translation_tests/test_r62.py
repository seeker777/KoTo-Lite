#!/usr/bin/env python3
"""r62 synthetic tests. Python MIRROR of the Kotlin heuristics in
TranslateMemory.kt (no kotlinc/java on this box), plus structural checks
on the patched tree: delimiter balance, anchors, unresolved symbols.
hasGarbledLatin/hasSemanticError are existing r50-r52 Kotlin; the mirror
stubs them with their documented cases only."""
import pathlib, re, sys
TREE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                    pathlib.Path(__file__).parent / "tree")
MT = TREE / "app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate"
fails = []
def need(label, cond):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond: fails.append(label)

# ---- mirror of TranslateQuality.score ----
KEEP = {"ok","hp","mp","xp","lv","id","vs","tv","pc","ai","ex","ss"}
NEG_EN = {"not","never","no","none","nothing","nobody","nowhere","cannot",
 "don't","doesn't","didn't","won't","wouldn't","can't","couldn't","isn't",
 "aren't","wasn't","weren't","haven't","hasn't","shouldn't"}
NEG_AR = ["لا ","لم ","لن ","ليس","ليست","ما ","غير","أبدا","أبدًا","دون","مستحيل","كلا","ولا","فلا"]
def semantic(s,a):  # documented r52 cases only
    s=s.lower()
    return ("won't" in s and "وونت" in a) or ("going" in s and "جوينج" in a) or \
           ("franken" in s and "صريح" in a) or ("deaf" in s and "ميت" in a)
def score(src,out,protected=()):
    src,out=src.strip(),out.strip()
    if not any(c.isalpha() for c in src): return 0
    if not out: return 10
    if out==src and sum(c.isalpha() for c in src)<=6: return 0
    if len(src.split())==1 and out.strip(".!?…")==src.strip(".!?…"): return 0
    p=0
    if re.search(r"\{\d+\}|\[\d+\]",out): p+=6
    if re.search(r"[぀-ヿ一-鿿가-힯]",out): p+=5
    if not any("؀"<=c<="ۿ" for c in out): p+=6
    if semantic(src,out): p+=5
    latin=[t for t in re.findall(r"[A-Za-z][A-Za-z']*",out)
           if len(t)>1 and t.lower() not in KEEP and not (len(t)<=3 and t.isupper())]
    p+= 5 if len(latin)>=3 else 4 if len(latin)==2 else 2 if latin and len(latin[0])>=5 else 0
    if any(a and a not in out for a in protected): p+=4
    if len(src)>=50 and len(out)*100 < len(src)*30: p+=4
    elif len(src)>=40 and len(out)*100 < len(src)*38: p+=2
    if (len(src)>=20 and len(out)>len(src)*3) or (len(out)>=30 and len(out)>len(src)*6): p+=4
    digits=out.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩","0123456789")).replace(",","")
    if any(n not in digits for n in re.findall(r"\d{2,}",src.replace(",",""))): p+=3
    w=out.split()
    if any(len(w[i])>1 and w[i]==w[i-1]==w[i-2] for i in range(2,len(w))): p+=3
    words=set(re.findall(r"[\w']+",src.lower()))
    if (words & NEG_EN or any(k in src for k in ("않","못하","없","안 "))) \
       and not any(k in out for k in NEG_AR): p+=2
    if re.search(r"(^|\s)[ا-ي](?=\s|[.،؟!]|$)",out): p+=2
    if src.endswith("?") and not out.endswith(("؟","?")): p+=1
    return p

CLEAN = [
 ("I will kill you all right now!","سأقتلكم جميعا الآن!"),
 ("You really think you can defeat me with that pathetic sword of yours?",
  "أتظن حقا أنك تستطيع هزيمتي بسيفك البائس هذا؟"),
 ("Not bad.","جيد."),
 ("Don't worry about me, I will be fine.","لا تقلق علي، سأكون بخير."),
 ("BOOM","BOOM"), ("HP: 500 / 500","HP: 500 / 500"),
 ("Level 100","المستوى 100"), ("너는 누구냐?","من أنت؟"),
 ("Franken, behind you!","فرانكن، خلفك!"),
 ("What are you doing here?","ما الذي تفعله هنا؟"),
 ("The demon king has returned after a thousand years of sleep.",
  "لقد عاد ملك الشياطين بعد ألف عام من النوم."),
 ("Yes.","نعم."), ("...","..."), ("100,000","100,000"),
 ("I won't let you go.","لن أدعك تذهب."),
 ("She is stronger than anyone I have ever met in this tower.",
  "إنها أقوى من أي شخص قابلته في هذا البرج."),
]
for s,a in CLEAN:
    need(f"clean not reviewed: {s[:38]!r} score={score(s,a)}", score(s,a) < 4)
need("clean protected name present", score("Franken, behind you!","فرانكن، خلفك!",["فرانكن"]) < 4)

BAD = [
 ("Where did he go?","",()),
 ("Franken, behind you!","{1}، خلفك!",["فرانكن"]),
 ("그는 이미 떠났다","그는 이미 떠났다",()),
 ("I have to find the evacuation team before sunset","علي أن أجد evacuation team before",()),
 ("You cannot escape from this place no matter how hard you try to run away from me","لا تستطيع.",()),
 ("Franken, behind you!","خلفك!",["فرانكن"]),
 ("I won't go there.","وونت أذهب إلى هناك.",()),
 ("Franken is here.","صريح هنا.",()),
 ("You have 25000 gold and you will never see it again","لديك ذهب وستراه مجددا",()),
 ("Run!","اهرب اهرب اهرب اهرب اهرب اهرب اهرب اهرب اهرب اهرب",()),
]
for s,a,pr in BAD:
    need(f"suspicious reviewed: {s[:38]!r} score={score(s,a,pr)}", score(s,a,pr) >= 4)

# acceptance: strictly better only
def acceptable(s,c,pr,eff):
    return bool(c.strip()) and any("؀"<=x<="ۿ" for x in c) and score(s,c,pr) < eff
need("better candidate accepted", acceptable("Franken, behind you!","فرانكن، خلفك!",["فرانكن"],8))
need("equal candidate rejected", not acceptable("Franken, behind you!","خلفك!",["فرانكن"],4))
need("english candidate rejected", not acceptable("Where is he?","Where is he?",(),10))
need("blank candidate rejected", not acceptable("Where is he?","",(),10))

# ---- memory mirror: 2 distinct pages, first spelling, cap ----
class Mem:
    def __init__(self): self.e={}
    def learn(self,page,names):
        for n,ar in names.items():
            if n not in self.e: self.e[n]=[ar,1,page]
            elif self.e[n][2]!=page: self.e[n][1]+=1; self.e[n][2]=page
        while len(self.e)>300:
            del self.e[sorted(self.e,key=lambda k:self.e[k][1])[0]]
    def known(self): return {n:v[0] for n,v in self.e.items() if v[1]>=2}
m=Mem(); m.learn(11,{"kaelith":"كيليث"})
need("one page = not active", m.known()=={})
m.learn(11,{"kaelith":"كيليث"})
need("same page retry does not activate", m.known()=={})
m.learn(12,{"kaelith":"كايليث"})
need("two pages = active, first spelling wins", m.known()=={"kaelith":"كيليث"})
for i in range(400): m.learn(20+i,{f"name{i:03d}x":"اسم"})
need("cap 300 entries", len(m.e)<=300)

# ordinary English can never be a candidate (real embedded list)
kt=(MT/"TranslateTextCleanup.kt").read_text(encoding="utf-8")
mm=re.search(r"private val COMMON_WORDS.*?split\(' '\)",kt,re.S)
common=set("".join(re.findall(r'"([^"]*)"',mm.group(0))).split())
for w in ("won't","going","guarantee","evacuation","excellent","yourself","hundred","amount"):
    need(f"ordinary word in common list: {w}", w in common or w.rstrip("s") in common)
need("known-name gate is AFTER isNameCandidate",
     kt.index("if (!isNameCandidate(lower)) return false") < kt.index("if (lower in known) return true"))
need("memory Latin/en + mangaId only",
     'mangaId == 0L || sourceLanguage != "en"' in (MT/"TranslateMemory.kt").read_text(encoding="utf-8"))

# ---- context prefix / parse mirror ----
def prefix(earlier):
    p=[t.strip()[:280] for t in earlier[-4:] if t.strip()]
    while len(p)>1 and sum(map(len,p))>700: p=p[1:]
    return p
need("prefix last 4", prefix([str(i) for i in range(9)])==["5","6","7","8"])
need("prefix char cap", sum(map(len,prefix(["x"*400]*4)))<=700)
def parse(ans,count):
    hits=list(re.finditer(r"\[(\d{1,3})\]",ans))
    if len(hits)!=count: return None
    parts=[]
    for i,h in enumerate(hits):
        if int(h.group(1))!=i+1: return None
        end=hits[i+1].start() if i+1<len(hits) else len(ans)
        part=ans[h.end():end].strip()
        if not part: return None
        parts.append(part)
    return parts
parsed=parse("[1] قديم [2] أهلا [3] بك",3)
need("prefix answer discarded, chunk aligned", parsed[1:]==["أهلا","بك"])
need("merged prefix answer rejected -> old chunk retry", parse("[1] قديم أهلا [3] بك",3) is None)

# ---- structural checks on patched Kotlin ----
def balance(text):
    text=re.sub(r'"""(?:.|\n)*?"""','""',text)
    text=re.sub(r'//[^\n]*','',text); text=re.sub(r'/\*(?:.|\n)*?\*/','',text)
    text=re.sub(r'"(?:\\.|[^"\\])*"','""',text)
    text=re.sub(r"'(?:\\.|[^'\\])'","'x'",text)
    return {c:text.count(c) for c in "(){}[]"}
for name in ("TranslateMemory.kt","PageTranslationEngine.kt","TranslateRunner.kt",
             "AiTranslator.kt","TranslateTextCleanup.kt"):
    b=balance((MT/name).read_text(encoding="utf-8"))
    # AiTranslator/Cleanup carry this stripper imbalance in r61 too
    # (delimiters inside templates/char literals); r62 delta must be even.
    base={"AiTranslator.kt":(-3,1),"TranslateTextCleanup.kt":(-1,2)}.get(name,(0,0))
    need(f"delimiter balance {name} {b}",
         b["("]-b[")"]==base[0] and b["{"]-b["}"]==base[1] and b["["]==b["]"])

allkt={p.name:p.read_text(encoding="utf-8") for p in MT.glob("*.kt")}
joined="\n".join(allkt.values())
for sym in ("TranslateSession","TranslateQuality","SuspiciousBubble","protectNamesDetailed",
            "previousFastSources","applyChapterReview","reviewCollected","reviewNow",
            "knownNames","glossaryFor","notePage","previousBubbles","MAX_DOUBTFUL_PER_PAGE"):
    need(f"symbol defined+used: {sym}", joined.count(sym)>=2)
for existing in ("fun guardOutput","fun hasGarbledLatin","fun hasSemanticError",
                 "fun sourceLanguage","fun currentMangaId","fun aiKey","fun aiProvider",
                 "fun aiModel","fun aiEndpoint","suspend fun translateBatch",
                 "enum class TranslateEngine","data class AiConfig"):
    need(f"existing symbol present: {existing}", existing in joined)
mem=allkt["TranslateMemory.kt"]
need("one AI call site in review", mem.count("AI.translate(")==1)
need("AI gated on key + not FAST", "TranslateEngine.FAST" in mem and "key.isBlank()" in mem)
need("caps 40/24/8/300", all(x in mem for x in ("= 40","= 24","= 8","= 300")))
need("review never throws (timeout+catch)", "withTimeoutOrNull" in mem and "catch (e: Throwable)" in mem)
need("no OCR files referenced", "OcrEngine" not in mem and "MlKit" not in mem)
need("chapter review before packing finally",
     allkt["TranslateRunner.kt"].index("applyChapterReview(context, loader, pages") <
     allkt["TranslateRunner.kt"].index("pack what the run produced") if "pack what" in allkt["TranslateRunner.kt"]
     else allkt["TranslateRunner.kt"].index("applyChapterReview(context, loader, pages") <
          allkt["TranslateRunner.kt"].rindex("packChapter"))
need("Gemini reader path intact", "previousContext(context, page, config, overlay)" in allkt["TranslateRunner.kt"])
print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.exit(1 if fails else 0)
