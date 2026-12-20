"""Finite local inquiry. Input is a public judgment envelope only."""
from itertools import combinations
import re


def need(value, reason):
    if not value:
        raise ValueError(reason)


def facts(rows):
    result = []
    for row in rows:
        loc, edition, kind, line = row
        if kind in ("後続本文","R4実比較","資料発話", "説明", "索引"):
            result.append((loc, edition, kind, line))
            continue
        patterns = [
            (r"［(昼|夜)］([XY])の参照根拠は([XY])の欄である。","source-column"),
            (r"［(昼|夜)］([XY])の参照欄は位置([123])にある。","position"),
            (r"［(昼|夜)］([XY])の候補欄に(葵|澪|陸)がある。", "candidate"),
            (r"［(昼|夜)］([XY])は(葵|澪|陸)を指す。", "yes"),
            (r"［(昼|夜)］([XY])は(葵|澪|陸)を指さない。", "no"),
            (r"([XY])の参照欄は昼夜で(分かれる|共通する)。", "layout"),
            (r"［(昼|夜)］([XY])の用例は(過去|現在)形である。", "tense"),
            (r"(欄は変更された。対象名は判読できない。|……。)", "unknown"),
        ]
        for pattern, tag in patterns:
            match = re.fullmatch(pattern, line)
            if match:
                result.append((loc, edition, tag, *match.groups()))
                break
        else:
            raise ValueError("line grammar")
    return result


def bound(rows, j):
    return [r for r in rows if r[1] == j["版"] and
            ((r[2] == "layout" and r[3] == j["対象"]) or
             (r[2] in ("candidate","yes","no","tense") and
              r[3] in j["条件"] and r[4] == j["対象"]))]


def question(j, names, relation, scope):
    return {"対象":j["対象"], "変数":j["変数"], "版":j["版"], "条件":sorted(scope),
            "候補":sorted(set(names)), "関係":relation}


def reference_cells(j, rows):
    material = bound(rows, j)
    cells = {}
    for condition in j["条件"]:
        local = [r for r in material if r[2] in ("candidate", "yes", "no") and r[3] == condition]
        positive = {r[5] for r in local if r[2] == "yes"}
        negative = {r[5] for r in local if r[2] == "no"}
        disputed = positive & negative
        conflict = len(positive) > 1 or bool(disputed)
        sources = [r[0] for r in local if
                   (r[2] == "yes" and (len(positive) > 1 or r[5] in disputed)) or
                   (r[2] == "no" and r[5] in disputed)]
        if conflict:
            state, values = "矛盾保留", []
        elif positive:
            state, values = "確定", sorted(positive)
        else:
            values = sorted({r[5] for r in local if r[2] == "candidate"} - negative)
            state = "競合" if len(values) >= 2 else "開放"
        cells[condition] = dict(state=state, values=values, conflict_sources=sorted(sources))
    return cells


def formation_scope(cells):
    return {s for s, cell in cells.items() if cell["state"] in ("開放", "競合")}


def form(p, rows):
    j = p["j"]
    scope = formation_scope(reference_cells(j, rows))
    material = bound(rows, dict(j, 条件=scope))
    return dict(question=question(p["j"], [r[5] for r in material if r[2]=="candidate"],
                                  "条件別", sorted(scope)),
                origin="分析者", basis=[r[0] for r in rows if r in material or (r[1]==p["j"]["版"] and r[2]=="説明" and r[3]==p["j"]["対象"]+"は昼夜共通の欄で説明できる")])


def uncovered_rows(old, rows, cells, scope):
    return [r for r in rows if r[2]=="candidate" and r[1]==old["版"] and r[4]==old["対象"]
            and r[3] in scope and r[5] in cells[r[3]]["values"] and r[5] not in old["候補"]]


def shared_column(rows, question):
    return any(r[1:]==(question["版"],"layout",question["対象"],"共通する") for r in rows)


def update_triggers(old, previous, incoming, prior, cells):
    changes = []
    for row in bound(incoming, old):
        kind, condition = row[2:4]
        if kind == "layout":
            if (row[4] == "分かれる" and old["関係"] != "条件別"
                    and not any(r[1:] == row[1:] for r in previous)):
                changes.append(row)
        elif kind == "yes":
            if cells[condition]["state"] == "確定" and prior[condition]["state"] != "確定":
                changes.append(row)
        elif kind == "candidate":
            name = row[5]
            if (cells[condition]["state"] in ("開放","競合") and name in cells[condition]["values"]
                    and name not in old["候補"] and name not in prior[condition]["values"]):
                changes.append(row)
    return changes


def revise(p, rows, changes=None):
    old = p["old"]
    if old["変数"]=="歴史的支持":
        fixed=historical([r for r in rows if r[1]==old["版"]])
        return dict(question=question(old,old["候補"],old["関係"],sorted(set(old["条件"])-fixed)),
                    basis=[r[0] for r in rows if r[2]=="R4実比較"],origin="分析者")
    if changes is not None:
        cells = reference_cells(old, rows)
        resolved = sorted(s for s,c in cells.items() if c["state"] == "確定")
        held = sorted(s for s,c in cells.items() if c["state"] == "矛盾保留")
        active = sorted(set(old["条件"]) - set(resolved) - set(held))
        changed_ids = {r[0] for r in changes}
        basis = [r[0] for r in bound(rows,old) if r[0] in changed_ids or
                 (r[2] == "yes" and r[3] in resolved)]
        result = dict(basis=basis, origin="分析者")
        if held:
            result["update_revision"] = dict(resolved=resolved, held=held, active=active,
                changed=sorted({r[3] for r in changes}), binding_basis=sorted(r[0] for r in
                bound(rows,old) if r[2:] == ("layout",old["対象"],"分かれる")),
                stop="改版完了" if active else "保留のみ")
        if active:
            names = set(old["候補"]) | {r[5] for r in changes if r[2]=="candidate"}
            relation = "条件別" if any(r[2]=="layout" for r in changes) else old["関係"]
            result["question"] = question(old,sorted(names),relation,active)
        return result
    material = bound(rows, old)
    scope = set(old["条件"]) - {r[3] for r in material if r[2]=="yes"}
    split = any(r[2]=="layout" and r[4]=="分かれる" for r in material)
    names = set(old["候補"]) | {r[5] for r in material if r[2]=="candidate"}
    return dict(question=question(old,sorted(names),"条件別" if split else old["関係"],sorted(scope)),
                basis=[r[0] for r in material], origin="分析者")


def key(c):
    return (c["owner"],c["版"],c["対象"],c["条件"],c["手法"],c["箇所"])


def witnesses(j,rows):
    local=bound(rows,j)
    if j["変数"]=="参照先":
        return {s:cell["values"] for s,cell in reference_cells(j,rows).items()
                if cell["state"] in ("競合","開放")}
    if j["変数"]=="時制":
        return {s:["過去","現在"] for s in j["条件"] if not any(r[2]=="tense" and r[3]==s for r in local)}
    return {s:["共通","分割"] if j["変数"]=="条件" else ["支持あり","支持なし"] for s in j["条件"]}

def supplies_mapping(m, target, j):
    required={"参照先":"参照欄","条件":"条件欄","時制":"時制欄","歴史的支持":"過去本文"}.get(j["変数"])
    return (target["手法"]==required and m["手法"]=="版対応表" and target["依存"]==m["箇所"] and
            m["版"]==target["版"]==j["版"] and m["対象"]==target["対象"]==j["対象"] and
            m["条件"]==target["条件"])

def mapped(target, maps, j, rows):
    coords=target.get("版位置")
    if not coords or not any(supplies_mapping(m,target,j) for m in maps):
        return False
    statement=f"旧稿の{coords['旧稿']}は現稿の{coords['現稿']}に対応する。"
    return any(r[:3]==(target["依存"],target["版"],"索引") and r[3]==statement for r in rows)

def compare(c, j, catalog, rows):
    if c["access"] != "可" or c["版"] != j["版"]:
        return []
    deps = c["依存"]
    if deps and not mapped(c,catalog,j,rows):
        return []
    if c["手法"] == "版対応表":
        for target in catalog:
            if (supplies_mapping(c,target,j) and target["access"]=="可"
                    and not mapped(target,catalog,j,rows) and direct_observation(target,j,rows)):
                return ["束縛:"+c["箇所"]]
        return []
    return direct_observation(c,j,rows)


def direct_observation(c,j,rows):
    """Evidence the method could distinguish from PRE, independent of its missing mapping."""
    if c["対象"] != j["対象"] or c["版"] != j["版"]:
        return []
    if c["条件"] not in j["条件"] and c["手法"]!="参照欄":
        return []
    if c["手法"]=="過去本文":
        cue = [r for r in rows if r[0]==c["箇所"] and r[1:3]==(j["版"],"索引")]
        pairs={m[1]+"／残す／"+m[2] for r in rows if r[2]=="後続本文"
               and (m:=re.fullmatch("(葵|澪)は(灯|札)を残した。",r[3]))}
        return [j["変数"]] if pairs.intersection(r[3] for r in cue) and j["変数"]=="歴史的支持" else []
    if c["手法"]=="外在化":
        prefix="［"+c["条件"]+"］"+j["対象"]
        history=[r[3] for r in rows if r[1]==j["版"] and r[2]=="説明" and r[3].startswith(prefix+"の判断で")]
        rivals=witnesses(j,rows).get(c["条件"],[])
        return [j["変数"]] if len(history)>=2 and history[-1]==history[-2] and any(
            r[0]==c["箇所"] and r[1:3]==(j["版"],"索引") and r[3] in
            [prefix+"の反対資料で"+name+"を検討可能。" for name in rivals] for r in rows) else []
    observed = {"参照欄":"参照先","時制欄":"時制","条件欄":"条件"}.get(c["手法"])
    if observed!=j["変数"]:
        return []
    alternatives=witnesses(j,rows)
    proof=[]
    for condition in sorted(j["条件"]):
        if condition!=c["条件"]:
            link=f"［{condition}］{j['対象']}の参照欄は{c['箇所']}と同じ欄。"
            if c["手法"]!="参照欄" or not any(r[1:]==(j["版"],"索引",link) for r in rows):
                continue
        for left,right in combinations(sorted(alternatives.get(condition,[])),2):
            proof.append(f"{j['版']}/{j['対象']}/{condition}/{observed}:{left}≠{right}")
    return proof


def choose(p, rows, draw):
    cs = p["candidates"]
    reasons = {c["id"]:compare(c,p["j"],cs,rows) for c in cs}
    eligible = sorted((c for c in cs if reasons[c["id"]] and not any(
        set(reasons[c["id"]]) < set(v) for v in reasons.values())),key=key)
    if not eligible:
        return dict(state="比較不能", reasons=reasons, allowed=[], chosen=None)
    chosen = eligible[draw % len(eligible)]
    return dict(state="選択",reasons=reasons,allowed=[c["id"] for c in eligible],
                chosen=chosen["id"])


def historical(rows):
    fixed=set()
    for _,_,kind,*v in rows:
        if kind=="R4実比較":
            if v[0] in ("葵は灯を残した。","葵は灯を残さなかった。"):
                fixed.add("行為")
            elif v[0] in ("それは帰る人のためだった。","それは帰る人のためではなかった。"):
                fixed.add("目的")
    return fixed

def decide(p, draw, register):
    result=operate(p,draw,register)
    if "question" in result:
        q=result["question"]
        unit="・".join(q["条件"])
        relation="それぞれ" if q["関係"]=="条件別" else "共通して"
        terms="・".join(q["候補"])
        result["display"]=f"{q['版']}の{q['対象']}について、{unit}で{relation}どの{q['変数']}が成立するか" + (f"（明示候補 {terms}）" if terms else "")+"。"
    return result

def related_layout(event,old,current,rows):
    _,edition,_,other,change=event
    scopes=set(old["条件"]) & set(current["条件"])
    if not scopes or old["変数"]!="参照先": return "関係未識別"
    bindings={s:{r[5] for r in rows if r[1:3]==(old["版"],"source-column") and
                   r[3:5]==(s,old["対象"])} for s in scopes}
    if all(len(values)==1 and other not in values for values in bindings.values()):
        return "非関与"
    if change!="分かれる" or not any(r[1:]==(old["版"],"説明",other+"は昼夜共通の欄で説明できる") for r in rows):
        return "関係未識別"
    for s,values in bindings.items():
        if values!={other}: continue
        if edition==old["版"]: return "独立残差"
        positions={v:{r[5] for r in rows if r[1:3]==(v,"position") and r[3:5]==(s,other)}
                   for v in ("旧稿","現稿")}
        if {edition,old["版"]}==set(positions) and all(len(ps)==1 for ps in positions.values()):
            a,=positions["旧稿"]
            b,=positions["現稿"]
            if any(r[1:]==(old["版"],"索引",f"旧稿の{a}は現稿の{b}に対応する。") for r in rows):
                return "独立残差"
    return "関係未識別"

def operate(p, draw, register):
    j, old, cs = p["j"], p["old"], p["candidates"]
    rows = facts(p["rows"])
    newer = facts(p["new"])
    out = dict(request=p["request"], old=old, confirmed=p["rows"]+p["new"], state="停止")
    scope = old if p["occasion"] == "更新" and old else j
    if scope["変数"] == "参照先":
        if p["occasion"] == "更新" and old and all(old[k] == j[k] for k in ("対象","版","変数")):
            scope = dict(old, 条件=sorted(set(old["条件"]) | set(j["条件"])))
        evidence = rows + newer if p["occasion"] == "更新" else rows
        if p["occasion"]=="更新" and old and shared_column(evidence, old):
            scope = dict(scope, 条件=["昼","夜"])
        out["reference_cells"] = reference_cells(scope, evidence)
    def start(op):
        register(op)
        out["op"] = op
    if p["occasion"]=="形成":
        if j["変数"] != "参照先":
            return out
        cells = out["reference_cells"]
        scope = formation_scope(cells)
        if not scope:
            held = any(cell["state"] == "矛盾保留" for cell in cells.values())
            out["formation_stop"] = {"reason": "矛盾保留" if held else "全確定"}
            return out
        missing = []
        if not any(r[1:] == (j["版"], "説明", j["対象"]+"は昼夜共通の欄で説明できる") for r in rows):
            missing.append("同対象・同版の共通欄説明")
        if not any(r[2]=="layout" and r[4]=="分かれる" for r in bound(rows,j)):
            missing.append("同対象・同版の欄分割根拠")
        if missing:
            out["formation_stop"] = {"reason":"説明との差未識別", "missing":missing}
            return out
        if (old and all(old[k]==j[k] for k in ("対象","版","変数"))
                and set(old["条件"]) >= scope and old["関係"] == "条件別"):
            missing_rows = uncovered_rows(old, rows, cells, scope)
            if missing_rows:
                difference = [dict(版=r[1],対象=r[4],条件=r[3],変数=j["変数"],値=r[5],出典=r[0])
                              for r in sorted(missing_rows)]
                out.update(state="更新候補配送", update_handoff=dict(owner="ROW 11",source="PRE",difference=difference))
            else:
                out["formation_stop"] = {"reason":"既存問いで被覆"}
            return out
        if len(cs)==1 and cs[0]["条件"] in scope and cs[0]["対象"]==j["対象"] and cs[0]["版"]==j["版"] and not cs[0]["依存"] and len(scope)==1 and cs[0]["手法"]=="参照欄" and cs[0]["access"]=="可":
            out.update(state="直接確認",handoff=cs[0]["id"])
        else:
            start("形成")
            out.update(state="形成", **form(p,rows))
    elif p["occasion"]=="更新" and old:
        if old["変数"]=="歴史的支持":
            fixed=historical([r for r in newer if r[1]==old["版"]])
            scope=set(old["条件"])
            if scope<=fixed:
                out["state"]="閉鎖"
            elif scope & fixed:
                start("更新")
                out.update(state="更新",**revise(p,newer))
            else:
                out["state"]="維持"
            return out
        material = bound(newer,old)
        acquired=bound(rows+newer,old)
        positive = [r for r in acquired if r[2]=="yes"]
        resolved = {r[3] for r in positive}
        conflict = any(len({r[5] for r in positive if r[3]==s})>1 or any(
            r[2]=="no" and r[3]==s and r[5] in {v[5] for v in positive if v[3]==s} for r in acquired) for s in resolved)
        if old["変数"] == "参照先":
            cells = {s:out["reference_cells"][s] for s in old["条件"]}
            prior = reference_cells(old, rows)
            changes = update_triggers(old, rows, newer, prior, cells)
            layouts = {r[4] for r in acquired if r[2]=="layout"}
            separate = old["関係"]=="条件別" and layouts=={"分かれる"}
            if not newer and p["request"]["完了"]=="記述" and all(old[k]==j[k] for k in ("対象","版","変数")):
                needed = formation_scope({s:out["reference_cells"][s] for s in j["条件"]})
                if old["関係"]=="条件別" and needed <= set(old["条件"]):
                    changes = uncovered_rows(old, rows, cells, needed)
                    if changes and not separate:
                        out["state"]="未識別"
                        return out
            if (shared_column(rows+newer,old) and
                    any(c["state"]=="矛盾保留" for c in out["reference_cells"].values()) and
                    (changes or all(c["state"]=="確定" for c in cells.values()))):
                out["state"]="未識別"
                return out
            if conflict and (not separate or not changes):
                newly_held = any(c["state"]=="矛盾保留" and prior[s]["state"]!="矛盾保留"
                                 for s,c in cells.items())
                out["state"] = "未識別" if not separate or newly_held else "維持"
                return out
            if all(c["state"]=="確定" for c in cells.values()):
                out["state"]="閉鎖"
                return out
            if changes:
                start("更新")
                out.update(state="更新", **revise(p,rows+newer,changes))
                if not newer:
                    out["update_source"]="PRE"
                return out
        if conflict:
            out["state"]="未識別"
        elif old["変数"]!="参照先" and set(old["条件"])<=resolved:
            out["state"]="閉鎖"
        elif old["変数"]!="参照先" and (resolved or any((r[2]=="candidate" and r[5] not in old["候補"]) or
                (r[2]=="layout" and r[4]=="分かれる" and old["関係"]!="条件別") for r in material)):
            start("更新")
            out.update(state="更新", **revise(p,[r for r in rows if r[2]=="yes"]+newer))
        elif any(r[2]=="unknown" for r in newer):
            out["state"]="未識別"
        elif any(r[2]=="layout" and r[3]!=old["対象"] for r in newer):
            relations={r[0]:related_layout(r,old,j,rows+newer) for r in newer if r[2]=="layout" and r[3]!=old["対象"]}
            residual=[k for k,v in relations.items() if v=="独立残差"]
            out.update(state="独立残差" if residual else "関係未識別" if "関係未識別" in relations.values() else "維持",
                       relations=relations,residual=residual)
        else:
            out["state"]="維持"
    elif p["occasion"]=="次手":
        if p["request"]["完了"]=="候補提示":
            out["state"]="並列保持"
        elif len(cs)==1:
            out.update(state="単一配送",handoff=cs[0]["id"])
        elif cs and all(c["access"]=="不可" for c in cs) and any(len(v)>=2 for v in witnesses(j,rows).values()):
            out.update(state="アクセス不能",handoff="0-6")
        elif len(cs)>=2 and any(len(v)>=2 for v in witnesses(j,rows).values()):
            start("次手")
            out.update(choose(p,rows,draw))
    return out
