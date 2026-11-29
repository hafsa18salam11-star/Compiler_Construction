from flask import Flask, Response, request, jsonify

app = Flask(__name__)
EPS = "ε"


def parse_grammar(text: str):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip() and not l.strip().startswith("#")]
    prods, nts, start = {}, [], None
    for line in lines:
        if "->" not in line:
            raise ValueError(f"Missing '->' in: {line}")
        lhs, rhs_raw = [x.strip() for x in line.split("->", 1)]
        if not lhs:
            raise ValueError(f"Empty LHS in: {line}")
        start = start or lhs
        prods.setdefault(lhs, [])
        if lhs not in nts:
            nts.append(lhs)
        for alt in rhs_raw.split("|"):
            toks = alt.strip().split()
            if not toks or toks == [EPS] or toks[0].lower() in ("epsilon", "#"):
                prods[lhs].append([EPS])
            else:
                prods[lhs].append([EPS if t.lower() in ("epsilon", "#") else t for t in toks])
    if not nts:
        raise ValueError("No productions found.")
    nt_set = set(nts)
    terms, seen = [], set()
    for lhs in nts:
        for rhs in prods[lhs]:
            for s in rhs:
                if s != EPS and s not in nt_set and s not in seen:
                    seen.add(s)
                    terms.append(s)
    return {"start_symbol": start, "non_terminals": nts, "terminals": terms, "productions": prods}


def sample_valid_ll1_input(g: dict) -> str:
    start = g["start_symbol"]
    terms = set(g["terminals"])
    if start == "E" and {"id", "+", "*"}.issubset(terms):
        return "id + id * id"
    if start == "S" and {"i", "b", "t", "a", "e"}.issubset(terms):
        return "i b t a e a"
    if start == "S" and {"(", ")"}.issubset(terms):
        return "( ( ) ) ( )"
    nt_set = set(g["non_terminals"])
    prods = g["productions"]
    seq = [start]
    for _ in range(25):
        nt_idx = next((idx for idx, sym in enumerate(seq) if sym in nt_set), None)
        if nt_idx is None:
            break
        nt = seq[nt_idx]
        rules = prods.get(nt, [])
        chosen = rules[0] if rules else [EPS]
        if nt_idx == 0 and len(rules) > 1 and chosen == [EPS]:
            chosen = rules[1]
        rep = [] if chosen == [EPS] else chosen
        seq = seq[:nt_idx] + rep + seq[nt_idx + 1:]
    out = [s for s in seq if s not in nt_set and s != EPS]
    return " ".join(out) if out else (g["terminals"][0] if g["terminals"] else "")


def compute_ff_ll1(g: dict):
    nts, nt_set, prods, start = g["non_terminals"], set(g["non_terminals"]), g["productions"], g["start_symbol"]
    first = {nt: set() for nt in nts}
    follow = {nt: set() for nt in nts}
    f_exp = {nt: [] for nt in nts}
    fl_exp = {nt: [] for nt in nts}

    def seq_first(seq):
        out, nullable = set(), True
        for s in seq:
            if s == EPS:
                out.add(EPS)
                break
            if s not in nt_set:
                out.add(s)
                nullable = False
                break
            out |= (first[s] - {EPS})
            if EPS not in first[s]:
                nullable = False
                break
        if nullable:
            out.add(EPS)
        return out

    changed = True
    while changed:
        changed = False
        for nt in nts:
            for rhs in prods[nt]:
                sf = seq_first(rhs)
                n = len(first[nt])
                first[nt] |= sf
                if len(first[nt]) > n:
                    changed = True
                    f_exp[nt].append(f"Rule {nt} -> {' '.join(rhs)} adds {{{', '.join(sorted(sf))}}}.")

    follow[start].add("$")
    fl_exp[start].append(f"Start symbol '{start}' gets '$' in FOLLOW({start}).")
    changed = True
    while changed:
        changed = False
        for lhs in nts:
            for rhs in prods[lhs]:
                for i, sym in enumerate(rhs):
                    if sym in nt_set:
                        beta = rhs[i + 1:]
                        n = len(follow[sym])
                        if beta:
                            bf = seq_first(beta)
                            follow[sym] |= (bf - {EPS})
                            if EPS in bf:
                                follow[sym] |= follow[lhs]
                            if len(follow[sym]) > n:
                                changed = True
                                fl_exp[sym].append(f"In {lhs} -> {' '.join(rhs)} after {sym}, updated FOLLOW({sym}).")
                        else:
                            follow[sym] |= follow[lhs]
                            if len(follow[sym]) > n:
                                changed = True
                                fl_exp[sym].append(f"{sym} is at end of {lhs} -> {' '.join(rhs)}, added FOLLOW({lhs}).")

    cols = g["terminals"] + ["$"]
    table = {nt: {c: [] for c in cols} for nt in nts}
    warnings = []
    reasons_en, reasons_rm, reasons_ur = [], [], []
    has_lr = False

    for nt, rules in prods.items():
        first_syms = [r[0] for r in rules if r and r[0] != EPS]
        if len(first_syms) != len(set(first_syms)):
            msg = f"Common prefix in '{nt}' rules (needs Left Factoring for LL(1))."
            warnings.append(msg)
            reasons_en.append(f"'{nt}' has alternatives starting with the same symbol, causing ambiguity without left factoring.")
            reasons_rm.append(f"'{nt}' ke rules same symbol se shuru ho rahe hain (common prefix), left factoring ke baghair LL(1) ambigous hai.")
            reasons_ur.append(f"'{nt}' کے رولز ایک ہی سمبل سے شروع ہو رہے ہیں (کامن پریفکس)، لیفٹ فیکٹرنگ کے بغیر LL(1) نہیں ہے۔")

        for rhs in rules:
            if rhs and rhs[0] == nt:
                has_lr = True
                msg = f"Left recursion in '{nt} -> {' '.join(rhs)}' (not LL(1))."
                warnings.append(msg)
                reasons_en.append(f"'{nt} -> {' '.join(rhs)}' is left-recursive, which causes infinite recursion in top-down LL(1) parsing.")
                reasons_rm.append(f"'{nt} -> {' '.join(rhs)}' left-recursive hai, jis se top-down LL(1) parser infinite loop mein ja sakta hai.")
                reasons_ur.append(f"'{nt} -> {' '.join(rhs)}' لیفٹ ریکرسیو ہے، اس لیے ٹاپ ڈاؤن LL(1) پارسر میں انفائٹ لوپ کا خطرہ ہے۔")

            rule_s = f"{nt} -> {' '.join(rhs)}"
            fs = seq_first(rhs)
            for t in (fs - {EPS}):
                if rule_s not in table[nt][t]:
                    table[nt][t].append(rule_s)
            if EPS in fs:
                for ft in follow[nt]:
                    if rule_s not in table[nt][ft]:
                        table[nt][ft].append(rule_s)

    for nt in nts:
        for c in cols:
            if len(table[nt][c]) > 1:
                c_txt = " | ".join(table[nt][c])
                warnings.append(f"LL(1) conflict at M[{nt}, {c}]: {c_txt}")
                reasons_en.append(f"Table cell M[{nt}, {c}] has multiple entries ({c_txt}), so LL(1) cannot pick a single rule.")
                reasons_rm.append(f"Table cell M[{nt}, {c}] mein ek se zyada rules ({c_txt}) aa gaye hain, isliye LL(1) nahi hai.")
                reasons_ur.append(f"ٹیبل سیل M[{nt}, {c}] میں ایک سے زیادہ رولز ({c_txt}) ہیں، اس لیے گرامر LL(1) نہیں ہے۔")

    valid_sample = sample_valid_ll1_input(g)

    if has_lr:
        fixed_lines, used = [], set(nts)
        for nt in nts:
            rules = prods[nt]
            rec = [r[1:] for r in rules if r and r[0] == nt]
            non_rec = [r for r in rules if not (r and r[0] == nt)]
            if rec:
                prime = f"{nt}'"
                while prime in used:
                    prime += "'"
                used.add(prime)
                base_alts = [((a if a != [EPS] else []) + [prime]) for a in (non_rec or [[EPS]])]
                prime_alts = [((b if b != [EPS] else []) + [prime]) for b in rec] + [[EPS]]
                fixed_lines.append(f"{nt} -> {' | '.join(' '.join(x) for x in base_alts)}")
                fixed_lines.append(f"{prime} -> {' | '.join(' '.join(x) for x in prime_alts)}")
            else:
                fixed_lines.append(f"{nt} -> {' | '.join(' '.join(x) for x in rules)}")

        fix = {
            "fixed_grammar": "\n".join(fixed_lines),
            "fixed_input": "id + id * id" if "id" in g["terminals"] else valid_sample,
            "en": "Why NOT LL(1): " + " ".join(reasons_en) + " How Fix worked: Replaced left-recursive rules with right-recursive rules using a new prime non-terminal and ε.",
            "roman": "LL(1) kyun nahi: " + " ".join(reasons_rm) + " Fix kaise hua: Left-recursive rules ko naye prime symbol aur ε ke sath right-recursive mein convert kiya gaya.",
            "ur": "LL(1) کیوں نہیں: " + " ".join(reasons_ur) + " فکس کیسے ہوا: لیفٹ ریکرسیو رولز کو نئے پرائم سمبل اور ε کے ساتھ رائٹ ریکرسیو میں تبدیل کیا گیا۔"
        }
    elif warnings:
        fix = {
            "fixed_grammar": "E -> T E'\nE' -> + T E' | ε\nT -> F T'\nT' -> * F T' | ε\nF -> ( E ) | id",
            "fixed_input": "id + id * id",
            "en": "Why NOT LL(1): " + " ".join(reasons_en) + " How Fix worked: Loaded a factored, conflict-free LL(1) expression grammar.",
            "roman": "LL(1) kyun nahi: " + " ".join(reasons_rm) + " Fix kaise hua: Conflict aur common prefix se pak aik clear LL(1) grammar load ki gayi.",
            "ur": "LL(1) کیوں نہیں: " + " ".join(reasons_ur) + " فکس کیسے ہوا: کنفلکٹ اور کامن پریفکس کے بغیر واضح LL(1) گرامر لوڈ کی گئی۔"
        }
    else:
        fix = {
            "fixed_grammar": None,
            "fixed_input": valid_sample,
            "en": f"Grammar IS LL(1) (no left recursion, common prefix, or table conflict). If input fails halfway, fix invalid tokens or click Fix for sample '{valid_sample}'.",
            "roman": f"Grammar LL(1) hai (koi conflict ya left recursion nahi). Agar input darmiyan ya aakhir mein galat ho to Fix se '{valid_sample}' lagayen.",
            "ur": f"گرامر LL(1) ہے (کوئی کنفلکٹ یا لیفٹ ریکرسیژن نہیں)۔ اگر ان پٹ درمیان یا آخر میں غلط ہو تو Fix سے '{valid_sample}' لگائیں۔"
        }

    return {
        "first": {k: sorted(v) for k, v in first.items()},
        "follow": {k: sorted(v) for k, v in follow.items()},
        "first_exp": f_exp,
        "follow_exp": fl_exp,
        "ll1": {"columns": cols, "table": table},
        "warnings": warnings,
        "fix": fix
    }


def sim_ll1(g: dict, table: dict, inp: str):
    nt_set = set(g["non_terminals"])
    start = g["start_symbol"]
    tokens = [t for t in inp.strip().split() if t] + ["$"]
    stack = ["$", start]
    stack_ids = ["$", "n0"]
    root = {"id": "n0", "label": start, "parent": None, "is_terminal": False}
    steps, ip, nid_c = [], 0, 1

    while len(steps) < 120:
        top = stack[-1]
        top_id = stack_ids[-1]
        cur = tokens[ip] if ip < len(tokens) else "$"
        rem = " ".join(tokens[ip:])

        if top == "$" and cur == "$":
            steps.append({
                "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [],
                "prod_push": None,
                "input": rem, "lookahead": cur, "top": top, "action_type": "ACCEPT", "rule": "Rule: Top=='$' & Input=='$'",
                "stopped": True, "highlight": None, "new_nodes": [],
                "en": "CHECK: Stack top is '$' and lookahead is '$'. Rule [ACCEPT]: Input string is VALID and ACCEPTED! Final stack completed with only '$'.",
                "roman": "CHECK: Stack top '$' aur lookahead '$' hai. Rule [ACCEPT]: Input VALID hai aur ACCEPTED ho gaya! Final stack sirf '$' ke sath complete ho gaya.",
                "ur": "چیک: اسٹیک ٹاپ '$' اور لک اہیڈ '$' ہے۔ رول [ACCEPT]: ان پٹ درست ہے اور قبول ہو گیا! فائنل اسٹیک صرف '$' کے ساتھ مکمل ہوا۔"
            })
            break

        if top not in nt_set:
            if top == cur:
                stack.pop(); stack_ids.pop(); ip += 1
                steps.append({
                    "step": len(steps) + 1, "stack": list(stack), "popped": [top], "pushed": [],
                    "prod_push": None,
                    "input": " ".join(tokens[ip:]), "lookahead": cur, "top": top, "action_type": "MATCH",
                    "rule": f"Rule: Terminal '{top}' == '{cur}'", "stopped": False, "highlight": None, "new_nodes": [],
                    "en": f"CHECK: Top '{top}' is a terminal. Comparing top '{top}' with input '{cur}' -> MATCH! Popped '{top}' (arrow out) and moved input forward.",
                    "roman": f"CHECK: Top '{top}' terminal hai. Top '{top}' aur input '{cur}' compare kiya -> MATCH! '{top}' pop (bahar arrow) aur input aage barhaya.",
                    "ur": f"چیک: ٹاپ '{top}' ٹرمینل ہے۔ ٹاپ '{top}' اور ان پٹ '{cur}' کا موازنہ کیا -> ملاپ! '{top}' پاپ (باہر کا تیر) اور ان پٹ آگے بڑھائی۔"
                })
            else:
                steps.append({
                    "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [],
                    "prod_push": None,
                    "input": rem, "lookahead": cur, "top": top, "action_type": "ERROR",
                    "rule": f"Rule: Terminal '{top}' != '{cur}'", "stopped": True, "highlight": None, "new_nodes": [],
                    "en": f"STOPPED AT INVALID TOKEN '{cur}': Earlier tokens were valid, but here stack top '{top}' != lookahead '{cur}'. Input is INVALID, parsing stopped.",
                    "roman": f"GALAT TOKEN '{cur}' PAR RUK GAYA: Shuru ka input sahi tha, lekin yahan stack top '{top}' aur lookahead '{cur}' match nahi hue. Input INVALID hai, parsing ruk gayi.",
                    "ur": f"غلط ٹوکن '{cur}' پر رک گیا: شروع کا ان پٹ درست تھا، لیکن یہاں اسٹیک ٹاپ '{top}' اور لک اہیڈ '{cur}' میں فرق ہے۔ ان پٹ غلط ہے، پارسنگ رک گئی۔"
                })
                break
        else:
            rules = table.get(top, {}).get(cur, [])
            if not rules:
                steps.append({
                    "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [],
                    "prod_push": None,
                    "input": rem, "lookahead": cur, "top": top, "action_type": "ERROR",
                    "rule": f"Check M[{top}, {cur}] -> Empty", "stopped": True,
                    "highlight": {"row": top, "col": cur}, "new_nodes": [],
                    "en": f"STOPPED AT INVALID TOKEN '{cur}': Earlier input was valid, but M[{top}, {cur}] is EMPTY! Input is INVALID, parsing stopped here.",
                    "roman": f"GALAT TOKEN '{cur}' PAR RUK GAYA: Pehle ka input sahi tha, lekin M[{top}, {cur}] KHALI hai! Input INVALID hai, yahin parsing ruk gayi.",
                    "ur": f"غلط ٹوکن '{cur}' پر رک گیا: پہلے کا ان پٹ درست تھا، لیکن M[{top}, {cur}] خالی ہے! ان پٹ غلط ہے، یہیں پارسنگ رک گئی۔"
                })
                break

            rule = rules[0]
            rhs = rule.split("->", 1)[1].strip().split()
            stack.pop(); stack_ids.pop()
            new_nodes, pushed = [], []
            if rhs == [EPS]:
                nid = f"n{nid_c}"; nid_c += 1
                new_nodes.append({"id": nid, "label": EPS, "parent": top_id, "is_terminal": True})
                exp_en = f"CHECK: Top '{top}' is non-terminal. Looked up M[{top}, {cur}] -> '{rule}'. Popped '{top}' (out) and pushed ε (in)."
                exp_rm = f"CHECK: Top '{top}' non-terminal hai. M[{top}, {cur}] se rule '{rule}' mila. '{top}' pop (bahar) aur ε push (andar)."
                exp_ur = f"چیک: ٹاپ '{top}' نان ٹرمینل ہے۔ M[{top}, {cur}] سے رول '{rule}' ملا۔ '{top}' پاپ (باہر) اور ε پش (اندر)۔"
            else:
                cids = []
                for s in rhs:
                    nid = f"n{nid_c}"; nid_c += 1
                    cids.append(nid)
                    new_nodes.append({"id": nid, "label": s, "parent": top_id, "is_terminal": s not in nt_set})
                pushed = list(reversed(rhs))
                for s, cid in reversed(list(zip(rhs, cids))):
                    stack.append(s); stack_ids.append(cid)
                exp_en = f"CHECK: Top '{top}' is non-terminal. Looked up M[{top}, {cur}] -> '{rule}'. Popped '{top}' (out) and pushed {pushed} (curved in)."
                exp_rm = f"CHECK: Top '{top}' non-terminal hai. M[{top}, {cur}] se rule '{rule}' mila. '{top}' pop (bahar) aur {pushed} push (curved andar)."
                exp_ur = f"چیک: ٹاپ '{top}' نان ٹرمینل ہے۔ M[{top}, {cur}] سے رول '{rule}' ملا۔ '{top}' پاپ (باہر) اور {pushed} پش (مڑے تیر سے اندر)۔"

            steps.append({
                "step": len(steps) + 1, "stack": list(stack), "popped": [top], "pushed": pushed,
                "prod_push": rule,
                "input": rem, "lookahead": cur, "top": top, "action_type": "EXPAND", "rule": rule,
                "stopped": False, "highlight": {"row": top, "col": cur}, "new_nodes": new_nodes,
                "en": exp_en, "roman": exp_rm, "ur": exp_ur
            })

    valid = bool(steps and steps[-1]["action_type"] == "ACCEPT")
    err_msg = steps[-1]["en"] if (steps and steps[-1]["action_type"] == "ERROR") else ""
    return {"root": root, "steps": steps, "is_valid_input": valid, "error_reason": err_msg}


def check_opp_grammar(g_text: str):
    if not g_text.strip():
        return {
            "ok": True, "issues": [],
            "explanation": {
                "en": "No custom CFG entered; using standard operator precedence terminals {+, *, (, ), id, $}.",
                "roman": "Koi custom grammar nahi di gayi; standard OPP terminals {+, *, (, ), id, $} istemal ho rahe hain.",
                "ur": "کوئی کسٹم گرامر نہیں دی گئی؛ معیاری OPP ٹرمینلز {+, *, (, ), id, $} استعمال ہو رہے ہیں۔"
            },
            "fix": None
        }
    try:
        g = parse_grammar(g_text)
    except Exception as e:
        return {
            "ok": False, "issues": [str(e)],
            "explanation": {
                "en": f"Grammar is NOT valid for OPP because it failed to parse: {e}.",
                "roman": f"Grammar OPP ke liye valid nahi hai kyunke parse nahi ho saki: {e}.",
                "ur": f"گرامر OPP کے لیے درست نہیں کیونکہ پارس نہیں ہو سکی: {e}۔"
            },
            "fix": {
                "grammar": "E -> E + E | E * E | ( E ) | id", "input": "id + id * id",
                "en": "Why NOT OPP: Grammar syntax error. How Fix worked: Loaded valid OPP grammar 'E -> E + E | E * E | ( E ) | id' with no ε or adjacent non-terminals.",
                "roman": "OPP kyun nahi: Grammar mein syntax masla tha. Fix kaise hua: Valid OPP grammar 'E -> E + E | E * E | ( E ) | id' load kar di gayi.",
                "ur": "OPP کیوں نہیں: گرامر میں سنٹیکس مسئلہ تھا۔ فکس کیسے ہوا: درست OPP گرامر 'E -> E + E | E * E | ( E ) | id' لوڈ کر دی گئی۔"
            }
        }
    nt_set = set(g["non_terminals"])
    issues, exp_en, exp_rm, exp_ur = [], [], [], []
    for lhs, rules in g["productions"].items():
        for rhs in rules:
            if rhs == [EPS]:
                issues.append(f"'{lhs} -> ε' not allowed in OPP.")
                exp_en.append(f"Production '{lhs} -> ε' has ε, which is not allowed in Operator Precedence Parsing (OPP).")
                exp_rm.append(f"Rule '{lhs} -> ε' mein ε hai, jo OPP grammar mein allow nahi hota.")
                exp_ur.append(f"رول '{lhs} -> ε' میں ε ہے، جو OPP گرامر میں درست نہیں۔")
            for i in range(len(rhs) - 1):
                if rhs[i] in nt_set and rhs[i + 1] in nt_set:
                    issues.append(f"Adjacent non-terminals '{rhs[i]} {rhs[i+1]}' in '{lhs}' violates OPP.")
                    exp_en.append(f"'{lhs}' has adjacent non-terminals '{rhs[i]} {rhs[i+1]}', violating OPP rules.")
                    exp_rm.append(f"'{lhs}' mein '{rhs[i]} {rhs[i+1]}' saath non-terminals hain, jo OPP ke khilaf hai.")
                    exp_ur.append(f"'{lhs}' میں '{rhs[i]} {rhs[i+1]}' ساتھ نان ٹرمینلز ہیں، جو OPP کے خلاف ہے۔")
    if issues:
        return {
            "ok": False, "issues": issues,
            "explanation": {
                "en": "Grammar is NOT valid OPP: " + " ".join(exp_en),
                "roman": "Grammar valid OPP nahi hai: " + " ".join(exp_rm),
                "ur": "گرامر درست OPP نہیں ہے: " + " ".join(exp_ur)
            },
            "fix": {
                "grammar": "E -> E + E | E * E | ( E ) | id", "input": "id + id * id",
                "en": "Why NOT OPP: " + " ".join(exp_en) + " How Fix worked: Replaced with 'E -> E + E | E * E | ( E ) | id' so there is no ε or adjacent non-terminals.",
                "roman": "OPP kyun nahi: " + " ".join(exp_rm) + " Fix kaise hua: Grammar ko 'E -> E + E | E * E | ( E ) | id' se badal diya taake ε ya saath non-terminals na rahen.",
                "ur": "OPP کیوں نہیں: " + " ".join(exp_ur) + " فکس کیسے ہوا: گرامر کو 'E -> E + E | E * E | ( E ) | id' میں بدل دیا تاکہ ε یا ساتھ نان ٹرمینلز نہ رہیں۔"
            }
        }
    return {
        "ok": True, "issues": [],
        "explanation": {
            "en": "Grammar IS valid for OPP (no ε productions and no adjacent non-terminals).",
            "roman": "Grammar OPP ke liye valid hai (na ε hai aur na saath non-terminals).",
            "ur": "گرامر OPP کے لیے درست ہے (نہ ε ہے اور نہ ساتھ نان ٹرمینلز)۔"
        },
        "fix": None
    }


def sim_opp(inp: str, g_text: str):
    g_check = check_opp_grammar(g_text)
    ops = ["+", "*", "(", ")", "id", "$"]
    table = {
        "+":  {"+": "·>", "*": "<·", "(": "<·", ")": "·>", "id": "<·", "$": "·>"},
        "*":  {"+": "·>", "*": "·>", "(": "<·", ")": "·>", "id": "<·", "$": "·>"},
        "(":  {"+": "<·", "*": "<·", "(": "<·", ")": "=·", "id": "<·", "$": ""},
        ")":  {"+": "·>", "*": "·>", "(": "",   ")": "·>", "id": "",   "$": "·>"},
        "id": {"+": "·>", "*": "·>", "(": "",   ")": "·>", "id": "",   "$": "·>"},
        "$":  {"+": "<·", "*": "<·", "(": "<·", ")": "",   "id": "<·", "$": "ACCEPT"},
    }
    tokens = [t for t in inp.strip().split() if t] + ["$"]
    stack, stack_ids, nodes, edges = ["$"], [None], [], []
    nid_c = 0

    def add_node(lbl, term=False):
        nonlocal nid_c
        nid = f"o{nid_c}"; nid_c += 1
        nodes.append({"id": nid, "label": lbl, "is_terminal": term})
        return nid

    def top_term():
        for s in reversed(stack):
            if s in ops:
                return s
        return "$"

    steps, ip = [], 0
    while len(steps) < 100:
        a, b = top_term(), tokens[ip]
        rem = " ".join(tokens[ip:])

        if b not in ops:
            steps.append({
                "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [], "prod_push": None,
                "relation": f"Token '{b}' invalid", "cell": None, "input": rem,
                "action": "INVALID INPUT", "kind": "ERROR", "stopped": True,
                "nodes": list(nodes), "edges": list(edges),
                "en": f"STOPPED AT INVALID TOKEN '{b}': Previous tokens were valid, but '{b}' is not in OPP terminals {{+, *, (, ), id, $}}. Parsing stopped.",
                "roman": f"GALAT TOKEN '{b}' PAR RUK GAYA: Pehle ka input sahi tha, lekin '{b}' OPP terminals {{+, *, (, ), id, $}} mein nahi hai. Parsing ruk gayi.",
                "ur": f"غلط ٹوکن '{b}' پر رک گیا: پہلے کا ان پٹ درست تھا، لیکن '{b}' OPP ٹرمینلز {{+, *, (, ), id, $}} میں نہیں ہے۔ پارسنگ رک گئی۔"
            })
            break

        rel = table.get(a, {}).get(b, "")

        if a == "$" and b == "$":
            steps.append({
                "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [], "prod_push": None,
                "relation": f"Compare ('{a}', '{b}') -> ACCEPT", "cell": {"row": "$", "col": "$"}, "input": rem,
                "action": "ACCEPT (VALID)", "kind": "ACCEPT", "stopped": True,
                "nodes": list(nodes), "edges": list(edges),
                "en": "CHECK: Stack top terminal is '$' and lookahead is '$'. Rule [ACCEPT]: Expression is VALID and ACCEPTED!",
                "roman": "CHECK: Stack top terminal '$' aur lookahead '$' hai. Rule [ACCEPT]: Expression VALID hai aur ACCEPTED ho gaya!",
                "ur": "چیک: اسٹیک ٹاپ ٹرمینل '$' اور لک اہیڈ '$' ہے۔ رول [ACCEPT]: ایکسپریشن درست ہے اور قبول ہو گیا!"
            })
            break

        if rel == "":
            steps.append({
                "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [], "prod_push": None,
                "relation": f"Compare ('{a}', '{b}') -> Empty Cell", "cell": {"row": a, "col": b}, "input": rem,
                "action": "INVALID INPUT", "kind": "ERROR", "stopped": True,
                "nodes": list(nodes), "edges": list(edges),
                "en": f"STOPPED AT INVALID TOKEN '{b}': Earlier part was valid, but matrix cell [{a}, {b}] is EMPTY! Input is INVALID, parsing stopped here.",
                "roman": f"GALAT TOKEN '{b}' PAR RUK GAYA: Shuru ka hissa sahi tha, lekin cell [{a}, {b}] KHALI hai! Input INVALID hai, yahin ruk gaya.",
                "ur": f"غلط ٹوکن '{b}' پر رک گیا: شروع کا حصہ درست تھا، لیکن سیل [{a}, {b}] خالی ہے! ان پٹ غلط ہے، یہیں رک گیا۔"
            })
            break

        if rel in ("<·", "=·"):
            stack.append(b); stack_ids.append(add_node(b, term=True)); ip += 1
            rule_lbl = "Shift (<·)" if rel == "<·" else "Equal Precedence (=·)"
            steps.append({
                "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [b], "prod_push": f"SHIFT {b}",
                "relation": f"{a} {rel} {b}", "cell": {"row": a, "col": b}, "input": " ".join(tokens[ip:]),
                "action": f"SHIFT '{b}'", "kind": "SHIFT", "stopped": False,
                "nodes": list(nodes), "edges": list(edges),
                "en": f"CHECK: Comparing top terminal '{a}' and lookahead '{b}' -> Relation is '{a} {rel} {b}'. Rule [{rule_lbl}]: Pushed '{b}' (curved in) onto stack.",
                "roman": f"CHECK: Top terminal '{a}' aur lookahead '{b}' compare kiya -> Relation '{a} {rel} {b}' mila. Rule [{rule_lbl}]: '{b}' ko stack mein push (curved andar) kiya.",
                "ur": f"چیک: ٹاپ ٹرمینل '{a}' اور لک اہیڈ '{b}' کا موازنہ کیا -> تعلق '{a} {rel} {b}' ملا۔ رول [{rule_lbl}]: '{b}' کو اسٹیک میں پش (مڑے تیر سے اندر) کیا۔"
            })
        else:
            popped, cids, prod_used = [], [], ""
            if stack[-1] == "id":
                popped = ["id"]; cids = [stack_ids.pop()]; stack.pop(); prod_used = "E -> id"
            elif len(stack) >= 4 and stack[-3:] == ["(", "E", ")"]:
                popped = ["(", "E", ")"]; cids = stack_ids[-3:]; del stack[-3:]; del stack_ids[-3:]; prod_used = "E -> ( E )"
            elif len(stack) >= 4 and stack[-3] == "E" and stack[-2] in ("+", "*") and stack[-1] == "E":
                popped = ["E", stack[-2], "E"]; cids = stack_ids[-3:]; del stack[-3:]; del stack_ids[-3:]; prod_used = f"E -> E {popped[1]} E"
            else:
                steps.append({
                    "step": len(steps) + 1, "stack": list(stack), "popped": [], "pushed": [], "prod_push": None,
                    "relation": f"{a} ·> {b}", "cell": {"row": a, "col": b}, "input": rem,
                    "action": "INVALID INPUT", "kind": "ERROR", "stopped": True,
                    "nodes": list(nodes), "edges": list(edges),
                    "en": f"STOPPED AT INVALID TOKEN '{b}': Earlier part was valid, but '{a} ·> {b}' has no valid handle at {stack[-3:]}. Input INVALID, stopped.",
                    "roman": f"GALAT TOKEN '{b}' PAR RUK GAYA: Shuru ka input sahi tha, lekin '{a} ·> {b}' par {stack[-3:]} valid handle nahi hai. Input INVALID, ruk gaya.",
                    "ur": f"غلط ٹوکن '{b}' پر رک گیا: شروع کا ان پٹ درست تھا، لیکن '{a} ·> {b}' پر {stack[-3:]} درست ہینڈل نہیں ہے۔ ان پٹ غلط، رک گیا۔"
                })
                break

            pid = add_node("E", term=False)
            for cid in cids:
                if cid:
                    edges.append({"from": pid, "to": cid})
            stack.append("E"); stack_ids.append(pid)
            steps.append({
                "step": len(steps) + 1, "stack": list(stack), "popped": popped, "pushed": ["E"],
                "prod_push": prod_used,
                "relation": f"{a} ·> {b}", "cell": {"row": a, "col": b}, "input": rem,
                "action": f"REDUCE ({prod_used})", "kind": "REDUCE", "stopped": False,
                "nodes": list(nodes), "edges": list(edges),
                "en": f"CHECK: Relation is '{a} ·> {b}'. Found handle {popped} -> Popped {popped} (out) and pushed 'E' via [{prod_used}] (curved in).",
                "roman": f"CHECK: Relation '{a} ·> {b}' hai. Handle {popped} mila -> {popped} pop (bahar) aur 'E' push [{prod_used}] (curved andar).",
                "ur": f"چیک: تعلق '{a} ·> {b}' ہے۔ ہینڈل {popped} ملا -> {popped} پاپ (باہر) اور 'E' پش [{prod_used}] (مڑے تیر سے اندر)۔"
            })

    valid = bool(steps and steps[-1]["kind"] == "ACCEPT")
    err_msg = steps[-1]["en"] if (steps and steps[-1]["kind"] == "ERROR") else ""
    return {
        "operators": ops, "table": table, "steps": steps, "grammar_check": g_check,
        "is_valid_input": valid, "error_reason": err_msg,
        "input_fix": {
            "input": "id + id * id",
            "en": "Operands ('id') and operators ('+', '*') should alternate properly (e.g. 'id + id * id'). Click Fix to restore valid input.",
            "roman": "id aur operators (+, *) sahi sequence mein hon (jaise 'id + id * id'). Fix dabayen.",
            "ur": "آپریینڈز (id) اور آپریٹرز (+, *) درست ترتیب میں ہوں (مثلاً 'id + id * id')۔ Fix دبائیں۔"
        }
    }


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>LL(1) & OPP Visualizer — Validity, Fix & Partial-Input Stop</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; line-height: 1.5; }
    header { display: flex; justify-content: space-between; align-items: center; padding: 12px 20px; background: #1e293b; border-bottom: 1px solid #334155; flex-wrap: wrap; gap: 10px; }
    .tabs { display: flex; gap: 8px; padding: 10px 20px; background: #0f172a; border-bottom: 1px solid #1e293b; flex-wrap: wrap; }
    .tab { padding: 8px 14px; border-radius: 8px; border: 1px solid #334155; background: #1e293b; color: #cbd5e1; cursor: pointer; font-weight: 600; }
    .tab.active { background: #2563eb; color: #fff; border-color: #3b82f6; }
    .panel { display: none; padding: 16px 20px; max-width: 1420px; margin: 0 auto; }
    .panel.active { display: block; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 16px; margin-bottom: 16px; }
    .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
    .grid3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
    @media (max-width: 900px) { .grid2, .grid3 { grid-template-columns: 1fr; } }
    textarea, input, select { width: 100%; background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 8px; padding: 8px 10px; font-family: monospace; margin-top: 4px; }
    select { width: auto; font-family: system-ui, sans-serif; font-weight: 600; }
    .btn { padding: 7px 12px; border-radius: 8px; border: none; font-weight: 600; cursor: pointer; background: #334155; color: #fff; }
    .btn-blue { background: #2563eb; }
    .btn-fix { background: #10b981; color: #052e16; font-weight: 800; }
    .btn-voice { background: #0d9488; color: #fff; }
    .btn-voice.on { background: #e11d48; }
    .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 10px; }
    .badge { padding: 4px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }
    .ok { background: rgba(16,185,129,0.2); color: #6ee7b7; border: 1px solid #10b981; }
    .bad { background: rgba(239,68,68,0.22); color: #fca5a5; border: 1px solid #ef4444; }
    .banner { padding: 10px 14px; border-radius: 8px; border-left: 4px solid #38bdf8; background: #0f172a; margin-bottom: 12px; }
    .banner.err { border-left-color: #ef4444; background: rgba(239,68,68,0.18); color: #fecaca; }
    .banner.acc { border-left-color: #10b981; background: rgba(16,185,129,0.18); color: #d1fae5; }
    .box { background: #0f172a; border: 1px solid #334155; border-radius: 10px; padding: 12px; }
    .rule-box { margin-top: 8px; padding: 8px 10px; border-radius: 8px; background: rgba(56,189,248,0.1); border: 1px solid rgba(56,189,248,0.3); font-size: 0.85rem; color: #e0f2fe; }
    .status-note { margin-top: 8px; padding: 8px 10px; border-radius: 8px; background: #020617; border: 1px solid #334155; font-size: 0.84rem; color: #cbd5e1; }
    .status-note.bad-note { border-color: #ef4444; color: #fecaca; }
    .status-note.ok-note { border-color: #10b981; color: #a7f3d0; }

    /* Stack with side scroller + outside POP arrow + inside curved PUSH arrow */
    .stack-stage { display: flex; align-items: stretch; gap: 8px; margin-top: 8px; }
    .stack-scroll { flex: 1; max-height: 220px; overflow-y: auto; overflow-x: auto; padding: 8px; border-radius: 8px; background: #020617; border: 1px solid #334155; scrollbar-width: thin; scrollbar-color: #38bdf8 #0f172a; }
    .stack-scroll::-webkit-scrollbar { width: 8px; height: 8px; }
    .stack-scroll::-webkit-scrollbar-thumb { background: #38bdf8; border-radius: 6px; }
    .vstack { display: flex; flex-direction: column; align-items: center; gap: 5px; min-width: 150px; }
    .vitem { width: 100%; max-width: 165px; padding: 5px 10px; border-radius: 6px; background: #334155; text-align: center; font-family: monospace; font-weight: 700; font-size: 0.85rem; }
    .vitem.top { background: #2563eb; border: 1px solid #93c5fd; }
    .vitem.err { background: #dc2626; }
    .vitem.done { background: #059669; color: #ecfdf5; }
    .flow-svg-wrap { width: 165px; display: flex; flex-direction: column; align-items: center; justify-content: center; background: #020617; border: 1px dashed #475569; border-radius: 8px; padding: 4px; }
    .flow-legend { font-size: 0.74rem; color: #cbd5e1; text-align: center; margin-top: 4px; line-height: 1.3; }
    .full-trace { display: none; margin-top: 8px; padding: 8px; border-radius: 8px; background: #020617; border: 1px solid #38bdf8; max-height: 210px; overflow-y: auto; }
    .trace-row { padding: 5px 7px; border-bottom: 1px solid #1e293b; font-size: 0.78rem; font-family: monospace; cursor: pointer; }
    .trace-row:hover { background: rgba(56,189,248,0.12); }
    .trace-row:last-child { border-bottom: none; }

    table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
    th, td { border: 1px solid #334155; padding: 5px 7px; text-align: center; }
    th { background: #0f172a; color: #38bdf8; }
    #ff-tbl tbody tr { cursor: pointer; }
    #ff-tbl tbody tr:hover { background: rgba(56,189,248,0.12); }
    .hi { background: #2563eb !important; color: #fff !important; }
    .hi-err { background: #dc2626 !important; color: #fff !important; }
    .fix-bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 10px; padding: 10px 12px; border-radius: 8px; background: #0f172a; border: 1px solid #f59e0b; }
    .log { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
    .log-btn { padding: 4px 8px; border-radius: 6px; font-size: 0.76rem; border: 1px solid #334155; background: #1e293b; color: #cbd5e1; cursor: pointer; }
    .log-btn.cur { border-color: #38bdf8; background: rgba(56,189,248,0.2); color: #fff; }
    .log-btn.err { border-color: #ef4444; background: rgba(239,68,68,0.22); color: #fecaca; }
  </style>
</head>
<body>
  <header>
    <strong>Compiler Visualizer — LL(1) & OPP</strong>
    <div class="row" style="margin-top:0;">
      <select id="lang" onchange="onLang()">
        <option value="en">English</option>
        <option value="roman">Roman English</option>
        <option value="ur">اردو</option>
      </select>
      <button id="voice-btn" class="btn btn-voice" onclick="toggleVoice()">🔊 Voice: OFF</button>
    </div>
  </header>

  <div class="tabs">
    <button id="tab-btn-ll1" class="tab active" onclick="openTab('ll1')">1. LL(1) Parsing</button>
    <button id="tab-btn-opp" class="tab" onclick="openTab('opp')">2. OPP Parsing</button>
    <button id="tab-btn-guide" class="tab" onclick="openTab('guide')">3. Beginner Guide</button>
  </div>

  <!-- LL(1) -->
  <div id="tab-ll1" class="panel active">
    <div class="card">
      <div class="row" style="justify-content:space-between; margin-top:0;">
        <h3>Grammar & Input</h3>
        <div class="row" style="margin-top:0;">
          <span id="ll1-g-badge" class="badge ok">Grammar: LL(1)</span>
          <span id="ll1-i-badge" class="badge ok">Input: Valid</span>
          <button class="btn" onclick="preset('E -> T E\'\nE\' -> + T E\' | ε\nT -> F T\'\nT\' -> * F T\' | ε\nF -> ( E ) | id', 'id + id * id')">Expr</button>
          <button class="btn" onclick="preset('S -> i E t S S\' | a\nS\' -> e S | ε\nE -> b', 'i b t a e a')">If-Else</button>
          <button class="btn" onclick="preset('E -> E + T | T\nT -> id', 'id + id *')">Left Rec + Bad End</button>
          <button class="btn" onclick="preset('S -> a b c | a b d', 'a b d')">Common Prefix</button>
        </div>
      </div>
      <div class="grid2" style="margin-top:10px;">
        <div><label>CFG:</label><textarea id="ll1-g" rows="4">E -> T E'
E' -> + T E' | ε
T -> F T'
T' -> * F T' | ε
F -> ( E ) | id</textarea></div>
        <div>
          <label>Input:</label><input id="ll1-i" value="id + id * id" />
          <div class="row">
            <button class="btn btn-blue" onclick="runLl1()">Analyze</button>
            <button class="btn" onclick="speakNow('ll1')">🗣️ Speak Step</button>
          </div>
        </div>
      </div>
      <div id="ll1-g-exp" class="status-note ok-note"></div>
      <div class="fix-bar">
        <div style="flex:1;"><strong style="color:#fbbf24;">Validity & Fix Explanation:</strong> <span id="ll1-fix-txt"></span></div>
        <button class="btn btn-fix" onclick="fixLl1()">Fix</button>
      </div>
    </div>

    <div class="card">
      <div class="row" style="justify-content:space-between; margin-top:0;">
        <h3>3-Panel LL(1) Stage</h3>
        <div class="row" style="margin-top:0;">
          <button class="btn" onclick="ll1Reset()">Reset</button>
          <button class="btn" onclick="ll1Prev()">Prev</button>
          <button class="btn btn-blue" id="ll1-play-btn" onclick="ll1TogglePlay()">Play</button>
          <button class="btn" onclick="ll1Next()">Next</button>
        </div>
      </div>
      <div id="ll1-banner" class="banner" style="margin-top:10px;">Ready.</div>
      <div class="grid3">
        <div class="box">
          <strong>Rule Check & Explanation</strong>
          <p id="ll1-act" style="margin-top:6px; font-family:monospace;">—</p>
          <p id="ll1-rem" style="margin-top:6px; font-family:monospace; color:#38bdf8;">—</p>
          <div id="ll1-step-exp" class="rule-box">Click Play or Next to see what is checked in each step.</div>
        </div>
        <div class="box">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
            <strong>Stack & Push/Pop Arrows</strong>
            <button class="btn" style="padding:3px 8px; font-size:0.75rem;" onclick="toggleLl1FullTrace()">Final Stack (Step 1 → Last)</button>
          </div>
          <div class="stack-stage">
            <div class="stack-scroll"><div id="ll1-stack" class="vstack"></div></div>
            <div class="flow-svg-wrap">
              <svg id="ll1-flow-svg" width="155" height="145" viewBox="0 0 155 145"></svg>
              <div id="ll1-flow-lbl" class="flow-legend">POP: outside arrow →<br>PUSH: curved arrow ↩</div>
            </div>
          </div>
          <div id="ll1-full-trace" class="full-trace"></div>
        </div>
        <div class="box" style="overflow:auto;">
          <strong>LL(1) Table</strong>
          <div style="overflow:auto; max-height:220px; margin-top:6px;"><table id="ll1-tbl"></table></div>
        </div>
      </div>
      <div id="ll1-log" class="log"></div>
      <div class="box" style="margin-top:12px;">
        <strong>Parse Tree</strong>
        <svg id="ll1-svg" width="100%" height="230" viewBox="0 0 760 230"></svg>
      </div>
    </div>

    <div class="card grid2">
      <div class="box">
        <strong>FIRST & FOLLOW Sets (Click Row)</strong>
        <div style="overflow:auto; margin-top:8px;">
          <table id="ff-tbl">
            <thead><tr><th>Non-Terminal</th><th>FIRST</th><th>FOLLOW</th></tr></thead>
            <tbody></tbody>
          </table>
        </div>
        <p id="ff-reason" style="margin-top:8px; font-size:0.86rem; color:#cbd5e1;">Click any row to see FIRST & FOLLOW explanation.</p>
      </div>
      <div class="box">
        <strong>Quick Beginner Note (LL(1))</strong>
        <p id="ll1-mini-guide" style="margin-top:8px; font-size:0.88rem; color:#cbd5e1;"></p>
      </div>
    </div>
  </div>

  <!-- OPP -->
  <div id="tab-opp" class="panel">
    <div class="card">
      <div class="row" style="justify-content:space-between; margin-top:0;">
        <h3>OPP Grammar & Input</h3>
        <div class="row" style="margin-top:0;">
          <span id="opp-g-badge" class="badge ok">OPP Grammar: Valid</span>
          <span id="opp-i-badge" class="badge ok">Input: Valid</span>
        </div>
      </div>
      <div class="grid2" style="margin-top:10px;">
        <div><label>Grammar:</label><textarea id="opp-g" rows="2">E -> E + E | E * E | ( E ) | id</textarea></div>
        <div>
          <label>Input (empty cell = Invalid):</label><input id="opp-i" value="id + id * id" />
          <div class="row">
            <button class="btn btn-blue" onclick="runOpp()">Load OPP</button>
            <button class="btn" onclick="document.getElementById('opp-i').value='id + id *'; runOpp();">Valid Start, Bad End</button>
            <button class="btn" onclick="speakNow('opp')">🗣️ Speak Step</button>
          </div>
        </div>
      </div>
      <div id="opp-g-exp" class="status-note ok-note"></div>
      <div class="fix-bar">
        <div style="flex:1;"><strong style="color:#fbbf24;">Validity & Fix Explanation:</strong> <span id="opp-fix-txt"></span></div>
        <button class="btn btn-fix" onclick="fixOpp()">Fix</button>
      </div>
    </div>

    <div class="card">
      <div class="row" style="justify-content:space-between; margin-top:0;">
        <h3>3-Panel OPP Stage</h3>
        <div class="row" style="margin-top:0;">
          <button class="btn" onclick="oppReset()">Reset</button>
          <button class="btn" onclick="oppPrev()">Prev</button>
          <button class="btn btn-blue" id="opp-play-btn" onclick="oppTogglePlay()">Play</button>
          <button class="btn" onclick="oppNext()">Next</button>
        </div>
      </div>
      <div id="opp-banner" class="banner" style="margin-top:10px;">Ready.</div>
      <div class="grid3">
        <div class="box">
          <strong>Relation Check & Explanation</strong>
          <p id="opp-act" style="margin-top:6px; font-family:monospace;">—</p>
          <p id="opp-rem" style="margin-top:6px; font-family:monospace; color:#38bdf8;">—</p>
          <div id="opp-step-exp" class="rule-box">Click Play or Next to see stack/input comparison and applied rule.</div>
        </div>
        <div class="box">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
            <strong>Stack & Push/Pop Arrows</strong>
            <button class="btn" style="padding:3px 8px; font-size:0.75rem;" onclick="toggleOppFullTrace()">Final Stack (Step 1 → Last)</button>
          </div>
          <div class="stack-stage">
            <div class="stack-scroll"><div id="opp-stack" class="vstack"></div></div>
            <div class="flow-svg-wrap">
              <svg id="opp-flow-svg" width="155" height="145" viewBox="0 0 155 145"></svg>
              <div id="opp-flow-lbl" class="flow-legend">POP: outside arrow →<br>PUSH: curved arrow ↩</div>
            </div>
          </div>
          <div id="opp-full-trace" class="full-trace"></div>
        </div>
        <div class="box" style="overflow:auto;">
          <strong>Precedence Matrix</strong>
          <div style="overflow:auto; max-height:220px; margin-top:6px;"><table id="opp-tbl"></table></div>
        </div>
      </div>
      <div id="opp-log" class="log"></div>
      <div class="box" style="margin-top:12px;">
        <strong>Reduction Tree</strong>
        <svg id="opp-svg" width="100%" height="230" viewBox="0 0 760 230"></svg>
      </div>
    </div>
  </div>

  <!-- BEGINNER GUIDE -->
  <div id="tab-guide" class="panel">
    <div class="grid3">
      <div class="card">
        <h3>1. FIRST & FOLLOW (Beginner)</h3>
        <p id="g-first-follow" style="margin-top:8px;"></p>
        <div class="row"><button class="btn" onclick="speakText(document.getElementById('g-first-follow').textContent, true)">🔊 Listen</button></div>
      </div>
      <div class="card">
        <h3>2. LL(1) Parsing (Beginner)</h3>
        <p id="g-ll1" style="margin-top:8px;"></p>
        <div class="row"><button class="btn" onclick="speakText(document.getElementById('g-ll1').textContent, true)">🔊 Listen</button></div>
      </div>
      <div class="card">
        <h3>3. OPP Parsing (Beginner)</h3>
        <p id="g-opp" style="margin-top:8px;"></p>
        <div class="row"><button class="btn" onclick="speakText(document.getElementById('g-opp').textContent, true)">🔊 Listen</button></div>
      </div>
    </div>
  </div>

<script>
let lang = "en", voiceOn = false;
let ll1Data = null, ll1Idx = -1, ll1Timer = null;
let oppData = null, oppIdx = 0, oppTimer = null;

const GUIDE = {
  en: {
    ff: "FIRST(X) shows which terminal can start a string from X (or ε if empty). FOLLOW(A) shows which terminal can come right after A ('$' marks end of input).",
    ll1: "LL(1) is a top-down parser: it reads left-to-right, checks M[StackTop, Lookahead], pops StackTop, and pushes the right-hand side symbols in reverse order.",
    opp: "OPP compares stack top terminal and input lookahead using <· (shift), =·, or ·> (reduce). If the table cell is empty, input is invalid and parsing stops."
  },
  roman: {
    ff: "FIRST(X) batata hai ke X se banne wali string kis terminal se shuru ho sakti hai (ya ε). FOLLOW(A) batata hai ke A ke foran baad kya aa sakta hai.",
    ll1: "LL(1) top-down parser hai: left-to-right parhta hai, M[Top, Lookahead] se rule leta hai, top pop karta hai, aur RHS ulte order mein push karta hai.",
    opp: "OPP har step par stack aur input ka relation (<· shift, =·, ·> reduce) dekhta hai. Agar cell khali ho to input invalid hai aur parsing ruk jati hai."
  },
  ur: {
    ff: "FIRST(X) بتاتا ہے کہ X سے بننے والی اسٹرنگ کس ٹرمینل سے شروع ہو سکتی ہے (یا ε)۔ FOLLOW(A) بتاتا ہے کہ A کے فوراً بعد کون سا ٹرمینل آ سکتا ہے۔",
    ll1: "LL(1) ٹاپ ڈاؤن پارسر ہے: بائیں سے دائیں پڑھتا ہے، M[Top, Lookahead] سے رول لے کر ٹاپ پاپ کرتا ہے اور سمبلز الٹی ترتیب میں پش کرتا ہے۔",
    opp: "OPP ہر قدم پر اسٹیک اور ان پٹ کا تعلق (<· شفٹ، =·، ·> ریڈیوس) دیکھتا ہے۔ اگر سیل خالی ہو تو ان پٹ غلط ہے اور پارسنگ رک جاتی ہے۔"
  }
};

function renderGuide() {
  const g = GUIDE[lang] || GUIDE.en;
  document.getElementById("g-first-follow").textContent = g.ff;
  document.getElementById("g-ll1").textContent = g.ll1;
  document.getElementById("g-opp").textContent = g.opp;
  document.getElementById("ll1-mini-guide").textContent = g.ff + " " + g.ll1;
}

function toggleVoice() {
  voiceOn = !voiceOn;
  const b = document.getElementById("voice-btn");
  b.textContent = voiceOn ? "🔊 Voice: ON" : "🔊 Voice: OFF";
  b.classList.toggle("on", voiceOn);
  if (voiceOn) speakText(lang === "ur" ? "وائس آن ہے" : lang === "roman" ? "Voice on hai" : "Voice enabled", true);
  else if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}

function speakText(t, force = false) {
  if ((!voiceOn && !force) || !("speechSynthesis" in window) || !t) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(t.replace(/ε/g, "epsilon").replace(/->/g, " derives "));
  u.lang = lang === "ur" ? "ur-PK" : "en-US";
  window.speechSynthesis.speak(u);
}

function speakNow(mode) {
  if (mode === "opp" && oppData) speakText(txt(oppData.steps[oppIdx]), true);
  else if (ll1Data && ll1Idx >= 0) speakText(txt(ll1Data.sim.steps[ll1Idx]), true);
}

function openTab(name) {
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.id === "tab-btn-" + name));
  document.querySelectorAll(".panel").forEach(p => p.classList.toggle("active", p.id === "tab-" + name));
}
function onLang() {
  lang = document.getElementById("lang").value;
  renderGuide();
  if (ll1Data) { renderLl1Status(); renderLl1Fix(); if (ll1Idx >= 0) showLl1Step(ll1Idx, false); else ll1Reset(); }
  if (oppData) { renderOppStatus(); renderOppFix(); showOppStep(oppIdx, false); }
}
function txt(obj) { return obj ? (obj[lang] || obj.en || "") : ""; }
function preset(g, i) { document.getElementById("ll1-g").value = g; document.getElementById("ll1-i").value = i; runLl1(); }

function drawStack(elId, arr, isErr, isDone = false) {
  const el = document.getElementById(elId);
  const rev = [...arr].reverse();
  el.innerHTML = rev.map((s, i) => {
    const cls = i === 0 ? (isErr ? "err" : (isDone ? "done" : "top")) : (isDone ? "done" : "");
    return `<div class="vitem ${cls}">${i === 0 ? "▲ " + s + " (TOP)" : s}</div>`;
  }).join("");
}

function drawStackFlow(svgId, lblId, popped, pushed, prodPush, isDone) {
  const svg = document.getElementById(svgId);
  const lbl = document.getElementById(lblId);
  const hasPop = popped && popped.length > 0;
  const hasPush = pushed && pushed.length > 0;

  let parts = [];
  if (hasPop) {
    parts.push(`
      <path d="M 18 32 L 108 32" stroke="#f87171" stroke-width="2.6" fill="none"/>
      <polygon points="108,26 122,32 108,38" fill="#f87171"/>
      <text x="68" y="22" text-anchor="middle" fill="#fca5a5" font-size="10.5" font-weight="bold" font-family="monospace">POP: ${popped.join(" ")}</text>
    `);
  }
  if (hasPush) {
    parts.push(`
      <path d="M 118 76 C 145 76, 145 112, 24 112" stroke="#34d399" stroke-width="2.6" fill="none"/>
      <polygon points="28,106 14,112 28,118" fill="#34d399"/>
      <text x="78" y="68" text-anchor="middle" fill="#6ee7b7" font-size="10" font-weight="bold" font-family="monospace">PUSH: ${pushed.join(" ")}</text>
      <text x="78" y="130" text-anchor="middle" fill="#fde68a" font-size="10" font-weight="bold" font-family="monospace">${prodPush ? prodPush : ""}</text>
    `);
  }
  if (!hasPop && !hasPush) {
    parts.push(`
      <text x="78" y="72" text-anchor="middle" fill="${isDone ? "#6ee7b7" : "#94a3b8"}" font-size="11" font-weight="bold" font-family="monospace">${isDone ? "ACCEPTED ($)" : "NO PUSH/POP"}</text>
    `);
  }

  svg.innerHTML = parts.join("");
  const popTxt = hasPop ? `POP (out): ${popped.join(" ")}` : "POP (out): —";
  const pushTxt = hasPush ? `PUSH (curved in): ${pushed.join(" ")}${prodPush ? " [" + prodPush + "]" : ""}` : "PUSH (in): —";
  lbl.innerHTML = `${popTxt}<br>${pushTxt}`;
}

function buildFullTraceHtml(steps, onSelectFnName) {
  if (!steps || !steps.length) return "";
  return steps.map((s, idx) => {
    const popStr = (s.popped && s.popped.length) ? `OUT:${s.popped.join(" ")}` : "";
    const pushStr = (s.pushed && s.pushed.length) ? `IN:${s.pushed.join(" ")}` : "";
    const opStr = [popStr, pushStr].filter(Boolean).join(" | ") || (s.prod_push || s.action_type || s.action || "");
    return `<div class="trace-row" onclick="${onSelectFnName}(${idx})"><strong>Step ${s.step}</strong>: [${s.stack.join(" ")}] ${opStr ? "→ " + opStr : ""}</div>`;
  }).join("");
}

function invalidMsg(mode, msg) {
  const b = document.getElementById(mode + "-banner");
  b.className = "banner err";
  b.textContent = "❌ INVALID INPUT: " + msg;
  speakText(msg, true);
  alert("❌ INVALID INPUT\n\n" + msg);
}

// LL(1)
async function runLl1() {
  stopLl1();
  const r = await fetch("/api/ll1", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ grammar: document.getElementById("ll1-g").value, input: document.getElementById("ll1-i").value })
  });
  const d = await r.json();
  if (!d.ok) { alert(d.error); return; }
  ll1Data = d;
  renderLl1Status();
  renderLl1Fix();

  const cols = d.ll1.columns;
  let th = "<tr><th>NT</th>" + cols.map(c => `<th>${c}</th>`).join("") + "</tr>";
  let tb = d.grammar.non_terminals.map(nt =>
    `<tr><th>${nt}</th>` + cols.map(c => `<td id="l-${nt}-${c}">${(d.ll1.table[nt][c] || []).join("<br>") || "—"}</td>`).join("") + "</tr>"
  ).join("");
  document.getElementById("ll1-tbl").innerHTML = "<thead>" + th + "</thead><tbody>" + tb + "</tbody>";

  const ffBody = document.querySelector("#ff-tbl tbody");
  ffBody.innerHTML = "";
  d.grammar.non_terminals.forEach(nt => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td><strong>${nt}</strong></td><td>{ ${(d.first[nt] || []).join(", ")} }</td><td>{ ${(d.follow[nt] || []).join(", ")} }</td>`;
    tr.onclick = () => {
      document.getElementById("ff-reason").textContent =
        `${nt}: FIRST = {${(d.first[nt] || []).join(", ")}} (${(d.first_exp[nt] || []).join(" ") || "Direct"}) | FOLLOW = {${(d.follow[nt] || []).join(", ")}} (${(d.follow_exp[nt] || []).join(" ") || "Context"})`;
    };
    ffBody.appendChild(tr);
  });
  document.getElementById("ff-reason").textContent = "Click any row to see FIRST & FOLLOW explanation.";

  ll1Reset();
}

function renderLl1Status() {
  const gOk = ll1Data.warnings.length === 0;
  const iOk = ll1Data.sim.is_valid_input;
  const gb = document.getElementById("ll1-g-badge");
  const ib = document.getElementById("ll1-i-badge");
  gb.className = "badge " + (gOk ? "ok" : "bad");
  gb.textContent = gOk ? "Grammar: LL(1)" : "Grammar: Not LL(1)";
  ib.className = "badge " + (iOk ? "ok" : "bad");
  ib.textContent = iOk ? "Input: Valid" : "Input: Invalid";

  const note = document.getElementById("ll1-g-exp");
  note.className = "status-note " + (gOk ? "ok-note" : "bad-note");
  note.textContent = gOk
    ? (lang === "ur" ? "یہ گرامر LL(1) ہے۔" : lang === "roman" ? "Yeh grammar LL(1) hai." : "This grammar IS LL(1).")
    : ((lang === "ur" ? "یہ گرامر LL(1) نہیں ہے: " : lang === "roman" ? "Yeh grammar LL(1) nahi hai: " : "This grammar is NOT LL(1): ") + ll1Data.warnings.join(" | "));
}

function renderLl1Fix() {
  document.getElementById("ll1-fix-txt").textContent = txt(ll1Data.fix) + (ll1Data.sim.error_reason ? " | " + ll1Data.sim.error_reason : "");
}

function fixLl1() {
  if (!ll1Data) return;
  if (ll1Data.fix.fixed_grammar) document.getElementById("ll1-g").value = ll1Data.fix.fixed_grammar;
  if (!ll1Data.sim.is_valid_input) document.getElementById("ll1-i").value = ll1Data.fix.fixed_input || "id + id * id";
  runLl1();
}

function renderLl1Log() {
  document.getElementById("ll1-log").innerHTML = ll1Data.sim.steps.map((s, idx) =>
    `<button class="log-btn ${idx === ll1Idx ? "cur" : ""} ${s.action_type === "ERROR" ? "err" : ""}" onclick="stopLl1(); ll1Idx=${idx}; showLl1Step(${idx});">#${s.step} ${s.action_type}</button>`
  ).join("");
}

function toggleLl1FullTrace() {
  if (!ll1Data) return;
  const el = document.getElementById("ll1-full-trace");
  const show = el.style.display !== "block";
  el.innerHTML = buildFullTraceHtml(ll1Data.sim.steps, "jumpLl1FromTrace");
  el.style.display = show ? "block" : "none";
}

function jumpLl1FromTrace(idx) {
  stopLl1();
  ll1Idx = idx;
  showLl1Step(idx, false);
}

function ll1Reset() {
  stopLl1(); ll1Idx = -1;
  document.getElementById("ll1-full-trace").style.display = "none";
  document.querySelectorAll("#ll1-tbl .hi").forEach(e => e.classList.remove("hi"));
  drawStack("ll1-stack", ["$", ll1Data.grammar.start_symbol], false, false);
  drawStackFlow("ll1-flow-svg", "ll1-flow-lbl", [], [], null, false);
  document.getElementById("ll1-act").textContent = "Init";
  document.getElementById("ll1-rem").textContent = "Input: " + document.getElementById("ll1-i").value + " $";
  document.getElementById("ll1-step-exp").textContent = "Start check: Stack initialized with '$' at bottom and '" + ll1Data.grammar.start_symbol + "' on top.";
  const b = document.getElementById("ll1-banner");
  b.className = "banner " + (ll1Data.sim.is_valid_input ? "" : "err");
  b.textContent = ll1Data.sim.is_valid_input ? "Input is VALID. Click Play, Next, or Final Stack." : "Input has an invalid part! Valid prefix runs first, then stops at the invalid point.";
  renderLl1Log();
  drawLl1Tree(-1);
}

function showLl1Step(i, speak = true) {
  const st = ll1Data.sim.steps[i];
  const isDone = st.action_type === "ACCEPT";
  document.querySelectorAll("#ll1-tbl .hi").forEach(e => e.classList.remove("hi"));
  if (st.highlight) {
    const cell = document.getElementById(`l-${st.highlight.row}-${st.highlight.col}`);
    if (cell) cell.classList.add("hi");
  }
  drawStack("ll1-stack", st.stack, st.action_type === "ERROR", isDone);
  drawStackFlow("ll1-flow-svg", "ll1-flow-lbl", st.popped || [], st.pushed || [], st.prod_push, isDone);
  document.getElementById("ll1-act").textContent = `Step ${st.step}: ${st.rule} (Top=${st.top}, Lookahead=${st.lookahead})`;
  document.getElementById("ll1-rem").textContent = "Remaining: " + st.input;
  const msg = txt(st);
  document.getElementById("ll1-step-exp").textContent = msg;
  const b = document.getElementById("ll1-banner");
  b.className = "banner " + (st.action_type === "ERROR" ? "err" : isDone ? "acc" : "");
  b.textContent = msg;
  renderLl1Log();
  drawLl1Tree(i);
  if (speak) speakText(msg);
}

function ll1Next() {
  if (!ll1Data) return;
  const steps = ll1Data.sim.steps;
  if (ll1Idx >= 0 && steps[ll1Idx].action_type === "ERROR") { stopLl1(); invalidMsg("ll1", txt(steps[ll1Idx])); return; }
  if (ll1Idx < steps.length - 1) {
    ll1Idx++; showLl1Step(ll1Idx);
    if (steps[ll1Idx].action_type === "ERROR") { stopLl1(); invalidMsg("ll1", txt(steps[ll1Idx])); }
  } else if (!ll1Data.sim.is_valid_input) { stopLl1(); invalidMsg("ll1", ll1Data.sim.error_reason); }
}

function ll1Prev() { stopLl1(); if (ll1Idx > 0) { ll1Idx--; showLl1Step(ll1Idx); } else ll1Reset(); }
function stopLl1() { if (ll1Timer) { clearInterval(ll1Timer); ll1Timer = null; } document.getElementById("ll1-play-btn").textContent = "Play"; }
function ll1TogglePlay() {
  if (ll1Timer) { stopLl1(); return; }
  if (!ll1Data) return;
  if (!ll1Data.sim.is_valid_input && ll1Idx >= ll1Data.sim.steps.length - 1) { invalidMsg("ll1", ll1Data.sim.error_reason); return; }
  if (ll1Idx >= ll1Data.sim.steps.length - 1) ll1Idx = -1;
  document.getElementById("ll1-play-btn").textContent = "Pause";
  ll1Timer = setInterval(() => {
    if (ll1Idx < ll1Data.sim.steps.length - 1) {
      ll1Idx++; showLl1Step(ll1Idx);
      if (ll1Data.sim.steps[ll1Idx].action_type === "ERROR") { stopLl1(); invalidMsg("ll1", txt(ll1Data.sim.steps[ll1Idx])); }
    } else stopLl1();
  }, 1200);
}

function drawLl1Tree(upTo) {
  const svg = document.getElementById("ll1-svg"); svg.innerHTML = "";
  if (!ll1Data) return;
  const nodes = [Object.assign({}, ll1Data.sim.root, { children: [] })];
  const map = { n0: nodes[0] };
  for (let k = 0; k <= upTo; k++) {
    (ll1Data.sim.steps[k].new_nodes || []).forEach(n => {
      const c = Object.assign({}, n, { children: [] });
      nodes.push(c); map[c.id] = c;
      if (map[c.parent]) map[c.parent].children.push(c);
    });
  }
  let x = 35;
  function place(n, d) {
    n.y = 28 + d * 48;
    if (!n.children.length) { n.x = x; x += 52; }
    else { n.children.forEach(ch => place(ch, d + 1)); n.x = (n.children[0].x + n.children[n.children.length - 1].x) / 2; }
  }
  place(nodes[0], 0);
  svg.setAttribute("viewBox", `0 0 ${Math.max(760, x + 30)} 230`);
  nodes.forEach(n => n.children.forEach(c => {
    svg.innerHTML += `<line x1="${n.x}" y1="${n.y}" x2="${c.x}" y2="${c.y}" stroke="#64748b" stroke-width="2"/>`;
  }));
  nodes.forEach(n => {
    svg.innerHTML += `<circle cx="${n.x}" cy="${n.y}" r="14" fill="${n.is_terminal ? "#0d9488" : "#2563eb"}" stroke="#fff"/>` +
      `<text x="${n.x}" y="${n.y + 4}" text-anchor="middle" fill="#fff" font-size="11" font-family="monospace">${n.label}</text>`;
  });
}

// OPP
async function runOpp() {
  stopOpp();
  const r = await fetch("/api/opp", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ grammar: document.getElementById("opp-g").value, input: document.getElementById("opp-i").value })
  });
  const d = await r.json();
  if (!d.ok) { alert(d.error); return; }
  oppData = d.opp; oppIdx = 0;
  document.getElementById("opp-full-trace").style.display = "none";

  renderOppStatus();
  renderOppFix();

  const ops = oppData.operators;
  document.getElementById("opp-tbl").innerHTML =
    "<thead><tr><th>S\\I</th>" + ops.map(o => `<th>${o}</th>`).join("") + "</tr></thead><tbody>" +
    ops.map(r => `<tr><th>${r}</th>` + ops.map(c => `<td id="o-${r}-${c}">${oppData.table[r][c] || "—"}</td>`).join("") + "</tr>").join("") +
    "</tbody>";
  showOppStep(0, false);
}

function renderOppStatus() {
  const gOk = oppData.grammar_check.ok;
  const iOk = oppData.is_valid_input;
  const gb = document.getElementById("opp-g-badge");
  const ib = document.getElementById("opp-i-badge");
  gb.className = "badge " + (gOk ? "ok" : "bad");
  gb.textContent = gOk ? "OPP Grammar: Valid" : "OPP Grammar: Not OPP";
  ib.className = "badge " + (iOk ? "ok" : "bad");
  ib.textContent = iOk ? "Input: Valid" : "Input: Invalid";

  const note = document.getElementById("opp-g-exp");
  note.className = "status-note " + (gOk ? "ok-note" : "bad-note");
  note.textContent = txt(oppData.grammar_check.explanation);
}

function renderOppFix() {
  const fx = !oppData.grammar_check.ok ? oppData.grammar_check.fix : oppData.input_fix;
  document.getElementById("opp-fix-txt").textContent = txt(fx) + (oppData.error_reason ? " | " + oppData.error_reason : "");
}

function fixOpp() {
  if (!oppData) return;
  if (!oppData.grammar_check.ok && oppData.grammar_check.fix) {
    document.getElementById("opp-g").value = oppData.grammar_check.fix.grammar;
    document.getElementById("opp-i").value = oppData.grammar_check.fix.input;
  } else if (!oppData.is_valid_input && oppData.input_fix) {
    document.getElementById("opp-i").value = oppData.input_fix.input;
  }
  runOpp();
}

function renderOppLog() {
  document.getElementById("opp-log").innerHTML = oppData.steps.map((s, idx) =>
    `<button class="log-btn ${idx === oppIdx ? "cur" : ""} ${s.kind === "ERROR" ? "err" : ""}" onclick="stopOpp(); oppIdx=${idx}; showOppStep(${idx});">#${s.step} ${s.kind}</button>`
  ).join("");
}

function toggleOppFullTrace() {
  if (!oppData) return;
  const el = document.getElementById("opp-full-trace");
  const show = el.style.display !== "block";
  el.innerHTML = buildFullTraceHtml(oppData.steps, "jumpOppFromTrace");
  el.style.display = show ? "block" : "none";
}

function jumpOppFromTrace(idx) {
  stopOpp();
  oppIdx = idx;
  showOppStep(idx, false);
}

function oppReset() { stopOpp(); if (oppData) { oppIdx = 0; showOppStep(0, false); } }

function showOppStep(i, speak = true) {
  const st = oppData.steps[i];
  const isErr = st.kind === "ERROR";
  const isDone = st.kind === "ACCEPT";
  document.querySelectorAll("#opp-tbl .hi, #opp-tbl .hi-err").forEach(e => e.classList.remove("hi", "hi-err"));
  if (st.cell) {
    const cell = document.getElementById(`o-${st.cell.row}-${st.cell.col}`);
    if (cell) cell.classList.add(isErr ? "hi-err" : "hi");
  }
  drawStack("opp-stack", st.stack, isErr, isDone);
  drawStackFlow("opp-flow-svg", "opp-flow-lbl", st.popped || [], st.pushed || [], st.prod_push, isDone);
  document.getElementById("opp-act").textContent = `Step ${st.step}: ${st.relation} -> ${st.action}`;
  document.getElementById("opp-rem").textContent = "Remaining: " + st.input;
  const msg = txt(st);
  document.getElementById("opp-step-exp").textContent = msg;
  const b = document.getElementById("opp-banner");
  b.className = "banner " + (isErr ? "err" : isDone ? "acc" : "");
  b.textContent = msg;
  renderOppLog();
  drawOppTree(st.nodes || [], st.edges || [], isErr);
  if (speak) speakText(msg);
}

function oppNext() {
  if (!oppData) return;
  const st = oppData.steps[oppIdx];
  if (st.kind === "ERROR") { stopOpp(); invalidMsg("opp", txt(st)); return; }
  if (oppIdx < oppData.steps.length - 1) {
    oppIdx++; showOppStep(oppIdx);
    if (oppData.steps[oppIdx].kind === "ERROR") { stopOpp(); invalidMsg("opp", txt(oppData.steps[oppIdx])); }
  }
}

function oppPrev() { stopOpp(); if (oppIdx > 0) { oppIdx--; showOppStep(oppIdx); } }
function stopOpp() { if (oppTimer) { clearInterval(oppTimer); oppTimer = null; } document.getElementById("opp-play-btn").textContent = "Play"; }
function oppTogglePlay() {
  if (oppTimer) { stopOpp(); return; }
  if (!oppData) return;
  if (oppData.steps[oppIdx].kind === "ERROR") { invalidMsg("opp", txt(oppData.steps[oppIdx])); return; }
  if (oppIdx >= oppData.steps.length - 1) oppIdx = 0;
  document.getElementById("opp-play-btn").textContent = "Pause";
  showOppStep(oppIdx);
  if (oppData.steps[oppIdx].kind === "ERROR") { stopOpp(); invalidMsg("opp", txt(oppData.steps[oppIdx])); return; }
  oppTimer = setInterval(() => {
    if (oppIdx < oppData.steps.length - 1) {
      oppIdx++; showOppStep(oppIdx);
      if (oppData.steps[oppIdx].kind === "ERROR") { stopOpp(); invalidMsg("opp", txt(oppData.steps[oppIdx])); }
    } else stopOpp();
  }, 1200);
}

function drawOppTree(nodes, edges, isErr) {
  const svg = document.getElementById("opp-svg"); svg.innerHTML = "";
  if (!nodes.length) return;
  const kids = {}, hasP = new Set();
  nodes.forEach(n => kids[n.id] = []);
  edges.forEach(e => { kids[e.from]?.push(e.to); hasP.add(e.to); });
  const pos = {}; let x = 40;
  function place(id, d) {
    const y = 30 + d * 52, ch = kids[id] || [];
    if (!ch.length) { pos[id] = { x, y }; x += 56; }
    else { ch.forEach(k => place(k, d + 1)); pos[id] = { x: (pos[ch[0]].x + pos[ch[ch.length - 1]].x) / 2, y }; }
  }
  nodes.filter(n => !hasP.has(n.id)).forEach(r => place(r.id, 0));
  svg.setAttribute("viewBox", `0 0 ${Math.max(760, x + 30)} 230`);
  edges.forEach(e => {
    const p1 = pos[e.from], p2 = pos[e.to];
    if (p1 && p2) svg.innerHTML += `<line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="#64748b" stroke-width="2"/>`;
  });
  nodes.forEach(n => {
    const p = pos[n.id];
    if (p) svg.innerHTML += `<circle cx="${p.x}" cy="${p.y}" r="14" fill="${isErr ? "#dc2626" : (n.is_terminal ? "#0d9488" : "#2563eb")}" stroke="#fff"/>` +
      `<text x="${p.x}" y="${p.y + 4}" text-anchor="middle" fill="#fff" font-size="11" font-family="monospace">${n.label}</text>`;
  });
}

window.addEventListener("DOMContentLoaded", () => { renderGuide(); runLl1(); runOpp(); });
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return Response(HTML, mimetype="text/html")


@app.route("/api/ll1", methods=["POST"])
def api_ll1():
    d = request.get_json(force=True)
    try:
        g = parse_grammar(d.get("grammar", ""))
        ff = compute_ff_ll1(g)
        sim = sim_ll1(g, ff["ll1"]["table"], d.get("input", ""))
        return jsonify({
            "ok": True, "grammar": g, "ll1": ff["ll1"],
            "first": ff["first"], "follow": ff["follow"],
            "first_exp": ff["first_exp"], "follow_exp": ff["follow_exp"],
            "warnings": ff["warnings"], "fix": ff["fix"], "sim": sim
        })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/opp", methods=["POST"])
def api_opp():
    d = request.get_json(force=True)
    try:
        return jsonify({"ok": True, "opp": sim_opp(d.get("input", ""), d.get("grammar", ""))})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


if __name__ == "__main__":
    app.run(debug=True, port=5000)