"""One execution edition. Old sessions use their frozen application and sources."""
VERSION = "v8.3.22"
PROTOCOL = ('構造的読解プロトコル v8.3.22.txt', '39e64fd30cd73b71af8a6f2bb203ffcc602377e6ded634b28959e1f281e35444')
NAMES = {
    "Trigger_Index_candidate_v0.4.txt": "4f460fb4a58614c1c6eb45627250efadad10abce0328ee4c2891a2a533ef3d63",
    "Artifact_Retrieval_Index_candidate_v1.12.json": "533230ee2a10316cb2de791ea185daeb01b6a1a8cc4b4e4ca38536f0cfce39de",
    "Coverage_Map_candidate_v0.11.json": "23adba2be813ebc650126377c006189deae9d0acb92d4d2682174d99c3d74ad7",
    "Materialization_Source_Manifest_v0.11.json": "272eb91b4fd6784ffe508e61c116967d1d0283e0ebc3a2b0fe8fc9db0d4b2696"
}
TRIGGER, ARI, COVERAGE, MANIFEST = NAMES
SPEC = {"protocol": PROTOCOL, "trigger": (TRIGGER, NAMES[TRIGGER])}
CANDIDATE = {k:(n,NAMES[n]) for k,n in zip(("current","ranges","coverage","manifest"),NAMES)}
