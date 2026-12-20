"""Pinned, line-metered finite comparisons. Tags name logical comparison sites."""
from .r13_data import (ASK, BLANK, BYPASS, DEFER, ENDS, HOLD, OPEN, OTHERS, PROPOSE,
                       BEAT, PROMISE, SILENT, VOTES, WORDS, WRITE, decoded, digest)


def F(ctx, packet):
    raw = bytes.fromhex(packet["raw"])  # F.bytes
    n, scene, obj, actor, word = decoded(packet)  # F.parse
    if packet["version"] != ctx["version"] or scene != ctx["scene"] or obj != ctx["u"]:  # F.scope
        return "outside"  # F.outside
    if int(n) != packet["n"] or int(n) > ctx["t"] or digest(raw) != packet["sha"] or len(raw) != packet["size"]:  # F.position
        return "invalid"  # F.invalid
    if actor == "Q":  # F.quoted
        return "quote"  # F.quote
    if actor == "N":  # F.narrator
        return word if word in WORDS else "unknown"  # F.description
    if word == ASK:  # F.ask
        return "answer"  # F.answer
    if word.endswith(PROPOSE):  # F.propose
        if word[:-len(PROPOSE)] == obj:  # F.target
            return "proposal"  # F.proposal
        return "target-mismatch"  # F.mismatch
    return "unsupported" if word in OTHERS else "unknown"  # F.other


def S(ctx, packets, coverage):
    timeline = []  # S.start
    origins = []  # S.origins
    last = 0  # S.last
    for packet in packets:  # S.loop
        n, scene, obj, actor, word = decoded(packet)  # S.parse
        if scene != ctx["scene"] or obj != ctx["u"] or not last < int(n) <= ctx["t"]:  # S.order
            return {"issue":"invalid","timeline":timeline}  # S.invalid
        last = int(n)  # S.advance
        if actor == "N":  # S.actor
            timeline.append([last, word if word in WORDS else "unknown"])  # S.record
        elif actor != "Q":  # S.voice
            origins.append((last, word))  # S.origin
    positions = []  # S.positions
    state_words = []  # S.words
    for n, token in timeline:  # S.scan
        state_words.append(token)  # S.word
        if token in (BLANK,DEFER):  # S.fact
            positions.append(n)  # S.positionfact
    status = "not-requested"  # S.default
    if ctx["main"] == "何がまだ決まっていないか":  # S.purpose
        if coverage != "complete":  # S.coverage
            status = coverage  # S.gap
        elif "unknown" in state_words:  # S.unclear
            status = "unknown"  # S.unresolved
        else:
            explicit = []  # S.ends
            reopened = False  # S.reopeninit
            for n, token in timeline:  # S.entries
                if token in ENDS or token == BYPASS:  # S.terminal
                    explicit.append((n, token))  # S.addterminal
                elif explicit and token in (HOLD, OPEN, BLANK, DEFER):  # S.reopen
                    reopened = True  # S.reopened
            ordered_pair = BLANK in state_words and OPEN in state_words[:state_words.index(BLANK)]  # S.pair
            if len(explicit) > 1 or state_words.count(OPEN) > 1 or reopened:  # S.conflict
                status = "conflict"  # S.contradiction
            elif explicit and ordered_pair and len(origins) == 1 and origins[0][0] < timeline[state_words.index(OPEN)][0] and positions[-1] < explicit[0][0]:  # S.link
                action = explicit[0][1]  # S.action
                origin = origins[0][1]  # S.startword
                if origin in (ASK, ctx["u"] + PROPOSE) and action == BYPASS:  # S.bypass
                    status = "blank-vote-closed"  # S.blankclosed
                elif origin == ASK and action == WRITE:  # S.written
                    status = "answer-recorded"  # S.answered
                elif origin == ASK and action == SILENT:  # S.silent
                    status = "closed-without-answer"  # S.closed
                elif origin == ctx["u"] + PROPOSE and action in VOTES:  # S.vote
                    status = "proposal-decided"  # S.decided
                else:
                    status = "incompatible"  # S.foreign
            elif not explicit and (DEFER in state_words or ordered_pair):  # S.pending
                status = "pending"  # S.confirmed
            else:
                status = "state-undetermined"  # S.insufficient
    return {"issue":coverage,"timeline":timeline,"status":status,"positions":positions}  # S.return


def R(ctx, grain, packets, state, coverage):
    starts = []  # R.init
    descriptions = []  # R.desc
    quoted = False  # R.qinit
    for packet in packets:  # R.loop
        n, scene, obj, actor, word = decoded(packet)  # R.parse
        if scene != ctx["scene"] or obj != ctx["u"] or int(n) > ctx["t"]:  # R.scope
            return ["unconfirmed","invalid"]  # R.invalid
        if actor == "Q":  # R.isquote
            quoted = True  # R.qu
        elif actor == "N":  # R.isdesc
            descriptions.append(word)  # R.adddesc
        else:
            starts.append((int(n),word))  # R.addstart
    if grain == "candidate":  # R.grain
        if quoted and coverage == "attribution-only":  # R.quoted
            return ["nonmaterial","quote"]  # R.quote
        if BYPASS in descriptions and (BEAT in descriptions or PROMISE in descriptions):  # R.other
            if ctx["main"] != "この場面の待ちに効くのは何か":  # R.main
                return ["material","bypass"]  # R.localneg
            return ["handoff","R9" if BEAT in descriptions else "R8"]  # R.handoff
        if HOLD in descriptions:  # R.material
            return ["material","wait"]  # R.escalate
        return ["undecided",coverage]  # R.undecided
    if len(starts) != 1:  # R.single
        return ["unconfirmed","scope"]  # R.multiple
    begin, word = starts[0]  # R.begin
    if word.endswith(PROPOSE) and word != ctx["u"]+PROPOSE:  # R.target
        return ["unconfirmed","target-mismatch"]  # R.mismatch
    if word not in (ASK,ctx["u"]+PROPOSE):  # R.support
        return ["unconfirmed","unsupported"]  # R.unsupported
    kind = "answer" if word == ASK else "proposal"  # R.kind
    if coverage != "complete":  # R.cover
        return ["unconfirmed",coverage]  # R.gap
    words = []  # R.words
    outcomes = set()  # R.ends
    for n, entry in state["timeline"]:  # R.states
        if n > begin:  # R.after
            words.append(entry)  # R.append
            if entry in ENDS:  # R.terminal
                outcomes.add(entry)  # R.addend
    if "unknown" in words:  # R.unknown
        return ["unconfirmed","unknown"]  # R.unknownret
    finished = outcomes.union({BYPASS})  # R.finished
    seen_end = False  # R.seen
    for token in words:  # R.orderloop
        if token in finished:  # R.isfinished
            seen_end = True  # R.setend
        elif seen_end and token in (OPEN,BLANK,HOLD):  # R.reopened
            return ["unconfirmed","conflict"]  # R.late
    if len(outcomes) > 1 or words.count(OPEN) > 1:  # R.conflict
        return ["unconfirmed","conflict"]  # R.conflictret
    if OPEN not in words or BLANK not in words or words.index(OPEN) >= words.index(BLANK):  # R.pair
        return ["unconfirmed","normal-end"]  # R.nopair
    tail = words[words.index(BLANK)+1:]  # R.tail
    if BYPASS in tail:  # R.bypass
        return ["negative","bypass"]  # R.bypassed
    compatible = (WRITE,SILENT) if kind == "answer" else VOTES  # R.compatible
    if set(tail).intersection(compatible):  # R.process
        return ["negative","processed"]  # R.done
    if SILENT in tail:  # R.silent
        return ["unconfirmed","incompatible"]  # R.closed
    if HOLD in tail:  # R.hold
        return ["required",kind]  # R.required
    return ["unconfirmed","normal-end"]  # R.end
