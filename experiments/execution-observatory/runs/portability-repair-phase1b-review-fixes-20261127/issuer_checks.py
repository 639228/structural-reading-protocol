"""Negative seal probes run only inside a newly executing offline acceptance session."""
from pathlib import Path
from unittest.mock import patch

from obs import provenance
from obs.events import write_json


def install():
    original = provenance.finish
    def probe(output,receipt,trial):
        state = provenance._active.get()
        registry = state[2]
        rows = []
        final = output/"final-proof.json"
        def reject(label,context,expected):
            receipt_copy=Path(receipt).with_name(label+".json")
            with context:
                try:
                    original(output,receipt_copy,trial)
                except ValueError as exc:
                    actual=str(exc)
                else:
                    raise AssertionError(label+" unexpectedly published")
                assert expected in actual, (label,actual)
                assert not final.exists() and not receipt_copy.exists()
                rows.append({"case":label,"diagnostic":actual,"final_exists":False,"receipt_exists":False})
        for label, capability in (("unbound-process",provenance.FreshLaunch(output)),("claimed-session",registry.fresh)):
            try:
                with provenance.session(output,state[1],fresh=capability):
                    raise AssertionError("unauthorized session")
            except ValueError as exc:
                assert str(exc)=="NO_FRESH_ISSUING_SESSION" and not final.exists()
                rows.append({"case":label,"diagnostic":str(exc),"final_exists":False})
        reject("reuse",provenance.session(output,None),"NO_FRESH_ISSUING_SESSION")
        reject("absent-confirmation",patch.dict(registry.confirmed,{},clear=True),"ISSUANCE_NOT_CONFIRMED")
        reject("missing-issuances",patch.dict(registry,{},clear=True),"ISSUANCE")
        reject("other-session",provenance.session(output,state[1]),"NO_FRESH_ISSUING_SESSION")
        read=Path.read_bytes
        counter=0
        def changed(p):
            nonlocal counter
            data=read(p)
            if p==output/"execution-ledger.json":
                counter+=1
                if counter==2:return data+b" "
            return data
        reject("seal-mutation",patch.object(Path,"read_bytes",changed),"ORIGINAL_CHANGED")
        fake=output/"derivation-unissued.json"
        with fake.open("xb") as f:f.write(b"{}")
        result=original(output,receipt,trial)
        from obs.events import read_json
        members=read_json(final)["members"]
        assert len(members)==4 and all("unissued" not in key for key in members)
        rows.append({"case":"unissued-file-before-seal","authorized_members":list(members)})
        write_json(output/"issuer-counterexamples.json",rows)
        return result
    provenance.finish=probe
