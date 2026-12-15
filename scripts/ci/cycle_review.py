"""Private offline review of an 08R-01 packet. No broker or network calls."""
import argparse
from collections import Counter
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import secrets

from cycle_audit import DIGEST, WIDTH
from market_structure import MONTHS

CLASSES = ("BO_UP","BO_DOWN","TIGHT_UP","TIGHT_DOWN","BROAD_UP","BROAD_DOWN","RANGE","UNSURE")
METRICS = ("precision","recall")


def save(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, allow_nan=False, indent=2)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def form(folder, role, cases, indices):
    order = list(indices)
    secrets.SystemRandom().shuffle(order)
    mapping = {secrets.token_hex(10): i for i in order}
    if not order:
        return mapping
    charts = [{"id": uid, "bars":cases[i]["bars"]} for uid,i in mapping.items()]
    payload = json.dumps({"role":role, "charts":charts}, separators=(",",":"), allow_nan=False)
    template = Path(__file__).with_name("cycle_review.html").read_text(encoding="utf-8")
    page = template.replace("__PACK__",payload.replace("<",r"\u003c"))
    with (folder/f"MarketIris-{role}.html").open("x", encoding="utf-8") as out:
        out.write(page)
    return mapping


def create(packet, folder):
    if packet["source"] != DIGEST or packet["protocol"] != "08R-01":
        raise ValueError("Unexpected source")
    cases = packet["cases"]
    if not cases or set(c["month"] for c in cases) != set(MONTHS):
        raise ValueError("Incomplete panel")
    for case in cases:
        if len(case["bars"]) != WIDTH or any(len(bar)!=4 or not all(
                type(x) in (float,int) and 0<=x<=100 for x in bar) for bar in case["bars"]):
            raise ValueError("Invalid normalized chart")
    folder.mkdir(mode=0o700)
    maps = {r:form(folder,r,cases,range(len(cases))) for r in ("A","B")}
    save(folder/"private.json", dict(source=DIGEST,cases=cases,maps=maps))


def votes(path, role, mapping):
    data = read(path)
    if data["role"] != role or data["protocol"] != "08R-01":
        raise ValueError("Wrong reviewer packet")
    answers = {}
    for vote in data["votes"]:
        uid, label, bounds = vote["id"],vote["label"],vote["bounds"]
        if uid not in mapping or mapping[uid] in answers or label not in CLASSES:
            raise ValueError("Unknown ID, duplicate or invalid label")
        if vote["confidence"] not in ("low","medium","high") or not vote["reason"].strip():
            raise ValueError("Confidence and reason required")
        if label == "RANGE":
            if not (isinstance(bounds,list) and len(bounds)==2 and
                    all(type(x) in (int,float) for x in bounds) and 0<=bounds[0]<bounds[1]<=100):
                raise ValueError("Invalid range")
        elif bounds is not None:
            raise ValueError("Unexpected bounds")
        answers[mapping[uid]] = vote
    if len(answers)!=len(mapping):
        raise ValueError("Incomplete ballot")
    return answers


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lock(folder, a, b):
    key = read(folder/"private.json")
    paths = {"A":a,"B":b}
    ballots = {r:votes(path,r,key["maps"][r]) for r,path in paths.items()}
    discord = [i for i,v in ballots["A"].items() if v["label"]!=ballots["B"][i]["label"]]
    third = form(folder,"C",key["cases"],discord)
    hashes = {r:digest(p) for r,p in paths.items()}
    save(folder/"locked.json",dict(key=digest(folder/"private.json"),ballots=hashes,third=third))
    print("Third reader cases:",len(third))


def adjudicate(folder, a, b, c):
    frozen, key = read(folder/"locked.json"), read(folder/"private.json")
    if (frozen["key"]!=digest(folder/"private.json") or
            frozen["ballots"]!={"A":digest(a),"B":digest(b)}):
        raise ValueError("Locked inputs changed")
    first = votes(a,"A",key["maps"]["A"])
    second = votes(b,"B",key["maps"]["B"])
    if bool(c)!=bool(frozen["third"]):
        raise ValueError("Third ballot must cover exactly disagreements")
    third = votes(c,"C",frozen["third"]) if c else {}
    for i,case in enumerate(key["cases"]):
        pair = [first[i],second[i]]
        if (pair[0]["label"]!=pair[1]["label"]) != (i in third):
            raise ValueError("Adjudication mismatch")
        panel = pair + ([third[i]] if i in third else [])
        winner,n = Counter(v["label"] for v in panel).most_common(1)[0]
        case["pair"] = [v["label"] for v in pair]
        case["panel"] = winner if n>=2 else "UNSURE"
        if case["panel"]=="RANGE":
            levels = [v["bounds"] for v in panel if v["label"]=="RANGE"]
            case["human_bounds"] = [sum(x)/len(x) for x in zip(*levels)]
    return key["cases"]


def week_index(d):
    return ((d-date(1970,1,1)).days+3)//7


def cluster_weights(cases):
    import numpy as np
    rng = np.random.Generator(np.random.PCG64(3802))
    draws = {}
    for month in MONTHS:
        left = date.fromisoformat(month+"-01")
        right = (left.replace(day=28)+timedelta(days=4)).replace(day=1)-timedelta(days=1)
        lo,hi = week_index(left),week_index(right)
        n = hi-lo+1
        weeks = rng.integers(n,size=(10000,n))
        for j in range(n):
            draws[month,lo+j] = (weeks==j).sum(axis=1)
    return np.column_stack([draws[r["month"],r["week"]] for r in cases])


def compare(rows, family, weights, draws, reliable):
    import numpy as np
    table = {}
    def target(x):
        return x.startswith("TIGHT_") if family=="tight" else x=="RANGE"

    flags = []
    for row,w in zip(rows,weights):
        p,y = row[family], row["panel"]
        if family=="range" and p.startswith("RANGE_"):
            p="RANGE"
        cell = table.setdefault(p,{})
        cell[y] = cell.get(y,0.0)+float(w)
        valid = y!="UNSURE"
        flags.append([target(p) and p==y, valid and target(p), target(y),
                      not valid and target(p), not valid and not target(p)])
    X = np.array(flags,dtype=int)
    raw = X.sum(axis=0).tolist()
    weighted = X*weights[:,None]
    tp,pred,ref,up,un = weighted.sum(axis=0)
    totals = draws @ weighted
    result = dict(confusion=table, predicted=raw[1], reference=raw[2], correct=raw[0])
    enough = min(raw[1:3])>=30
    passes, fails = True, False
    for j,(name,denom,extra,gate) in enumerate(zip(METRICS,(pred,ref),(up,un),(.60,.40)),1):
        good = totals[:,j]>0
        enough &= bool(denom>0 and good.sum()>=9500)
        ci = None
        if good.sum()>=9500:
            samples = totals[good,0]/totals[good,j]
            ci = np.quantile(samples,[.025,.975]).tolist()
            passes &= ci[0]>=gate
            fails |= ci[1]<gate
        result[name] = dict(value=float(tp/denom) if denom else None,interval95=ci,
                            pessimistic=float(tp/(denom+extra)) if denom+extra else None,
                            undefined=int((~good).sum()))
    result["decision"] = ("REVIEW_RUBRIC" if not reliable else "INCONCLUSIVE" if not enough
                          else "STOP" if fails else "PLAN_VALIDATION_ONLY" if passes else "INCONCLUSIVE")
    return result


def agreement(cases, weights):
    import numpy as np
    matrix = np.zeros((len(CLASSES),len(CLASSES)))
    for case,w in zip(cases,weights):
        a,b = case["pair"]
        matrix[CLASSES.index(a),CLASSES.index(b)] += w
    matrix /= weights.sum()
    observed = float(matrix.trace())
    expected = float(matrix.sum(axis=0) @ matrix.sum(axis=1))
    return observed,(observed-expected)/(1-expected) if expected<1 else None


def geometry(rows):
    total = area = correct = 0.0
    n = 0
    for row in rows:
        if row["panel"]!="RANGE" or row["bounds"] is None:
            continue
        lo,hi = row["bounds"]
        a,b = row["human_bounds"]
        x = row["bars"][-1][-1]
        w = row["weight"]
        area += w*max(0,min(hi,b)-max(lo,a))/(max(hi,b)-min(lo,a))
        human = ("OUTSIDE" if not a<=x<=b else "RANGE_LOW" if x<=a+(b-a)/4
                 else "RANGE_HIGH" if x>=b-(b-a)/4 else "RANGE_MID")
        correct += w*(row["range"]==human)
        total += w
        n += 1
    return dict(n=n,mean_iou=area/total if n else None,zone_agreement=correct/total if n else None)


def score(cases):
    import numpy as np
    w = np.array([r["weight"] for r in cases],dtype=float)
    observed,kappa = agreement(cases,w)
    ambiguity = float(np.average([r["panel"]=="UNSURE" for r in cases],weights=w))
    reliable = kappa is not None and kappa>=.60 and ambiguity<=.20
    draws = cluster_weights(cases)
    return dict(n=len(cases),automatic_promotion=False,weighted_agreement=observed,kappa=kappa,
                ambiguity=ambiguity,coverage=1-ambiguity,range_geometry=geometry(cases),
                **{f:compare(cases,f,w,draws,reliable) for f in ("tight","range")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    sub = parser.add_subparsers(dest="action",required=True)
    sub.add_parser("create").add_argument("packet",type=Path)
    for name in ("lock","score"):
        cmd = sub.add_parser(name)
        cmd.add_argument("a",type=Path)
        cmd.add_argument("b",type=Path)
        if name=="score":
            cmd.add_argument("--third",type=Path)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if folder.is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Use a private folder outside the repository")
    if args.action=="create":
        create(read(args.packet),folder)
    elif args.action=="lock":
        lock(folder,args.a,args.b)
    else:
        results = score(adjudicate(folder,args.a,args.b,args.third))
        save(folder/"scores.json",results)


if __name__=="__main__":
    main()
