#!/usr/bin/env python3
"""Synthetic-graph test for graph_tool.py. Exit 0 = all assertions hold."""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import graph_tool as gt

def mk(tmp):
    os.makedirs(os.path.join(tmp, "src"), exist_ok=True); os.makedirs(os.path.join(tmp, "docs"), exist_ok=True)
    open(os.path.join(tmp, "src", "a.py"), "w").write("x")
    open(os.path.join(tmp, "docs", "log.md"), "w").write("| D-001 | x |\n| D-002 | y |\n| TBD-01 | z |\n")
    g = {"current_node": None, "config": {"registries": [{"type": "decision", "id_pattern": "^D-\\d{3}$", "file": "docs/log.md"},
                                                          {"type": "issue", "id_pattern": "^TBD-\\d{2}$", "file": "docs/log.md"}], "growth_threshold": 2},
         "nodes": {"core": {"id": "core", "type": "component", "name": "Core", "docs": [], "code_targets": ["src/"]},
                   "f": {"id": "f", "type": "feature", "name": "Feature F", "docs": ["docs/log.md"], "code_targets": ["src/a.py"], "part_of": ["core"]},
                   "d-001": {"id": "d-001", "type": "decision", "name": "one", "docs": ["docs/log.md"], "code_targets": [], "source_ref": "D-001", "part_of": ["f"], "affects": ["f"], "wip_status": "DONE"},
                   "d-002": {"id": "d-002", "type": "decision", "name": "two", "docs": ["docs/log.md"], "code_targets": [], "source_ref": "D-002", "part_of": ["f"], "affects": ["f"], "supersedes": ["d-001"], "wip_status": "DONE"},
                   "tbd-01": {"id": "tbd-01", "type": "issue", "name": "q", "docs": ["docs/log.md"], "code_targets": [], "source_ref": "TBD-01", "part_of": ["f"], "affects": ["f"], "issue_status": "open", "owner": "user"}}}
    p = os.path.join(tmp, "dependency_graph.json"); gt.save(p, g); return p

def main():
    tmp = tempfile.mkdtemp(); cwd = os.getcwd(); os.chdir(tmp); ok = True
    try:
        p = mk(tmp); g = gt.load(p)
        problems, _ = gt.validate(g, want_schema=False); assert not problems, problems
        hop = gt.hops(g["nodes"], "f"); assert hop["core"][0] == 1 and hop["d-001"][0] == 1 and hop["tbd-01"][0] == 1
        assert gt.growth_candidates(g) == [("f", 3, 2)], gt.growth_candidates(g)
        fc = gt.fold_candidates(g); assert ("d-001", "d-002", "superseded, no other live in-edges") in fc, fc
        # negative R1: dangling edge
        bad = json.loads(json.dumps(g)); bad["nodes"]["f"]["depends_on"] = ["ghost"]
        problems, _ = gt.validate(bad, want_schema=False); assert any("dangling" in x for x in problems)
        # content layer: orphan source_ref
        bad = json.loads(json.dumps(g)); bad["nodes"]["d-002"]["source_ref"] = "D-999"
        cf = gt.content_checks(bad); assert any("orphan source_ref `D-999`" in x[2] for x in cf), cf
        # fold via CLI
        class A: graph = p; victim = "d-001"; survivor = "d-002"; lang = "en"
        rc = gt.cmd_fold(gt.load(p), A); g2 = gt.load(p)
        assert rc == 0 and g2["nodes"]["d-001"]["wip_status"] == "FOLDED" and "d-001" in g2["nodes"]["d-002"]["supersedes"] and "folded" not in g2["nodes"]["d-002"], g2["nodes"]["d-002"]
        assert ("d-001", "d-002", "superseded, no other live in-edges") not in gt.fold_candidates(g2), "a folded decision is no candidate"
        import io as _io, contextlib as _cl
        class HD: graph = p; node = "f"; dry_run = True; history = False; lang = "en"
        b_ = _io.StringIO()
        with _cl.redirect_stdout(b_): gt.cmd_hydrate(gt.load(p), HD)
        assert "| d-001 |" not in b_.getvalue() and "History hidden" in b_.getvalue(), b_.getvalue()[:400]
        HD.history = True; b_ = _io.StringIO()
        with _cl.redirect_stdout(b_): gt.cmd_hydrate(gt.load(p), HD)
        assert "d-001" in b_.getvalue(), "--history shows folded nodes"
        # u46: refines is a live in-edge that is never a fold candidate; remove-edge drops a supersedes
        g_r = gt.load(p); g_r["nodes"]["d-003x"] = {"id": "d-003x", "type": "decision", "name": "three", "docs": [], "code_targets": [], "part_of": ["f"], "refines": ["d-002"], "wip_status": "DONE"}
        g_r["nodes"]["d-004x"] = {"id": "d-004x", "type": "decision", "name": "four", "docs": [], "code_targets": [], "part_of": ["f"], "supersedes": ["d-002"], "wip_status": "DONE"}
        assert not any(c[0] == "d-002" for c in gt.fold_candidates(g_r)), "a refined decision is no fold candidate"
        g_r["nodes"]["d-003x"].pop("refines"); assert any(c[0] == "d-002" for c in gt.fold_candidates(g_r)), "superseded only -> candidate"
        bad_r = json.loads(json.dumps(g_r)); bad_r["nodes"]["f"]["refines"] = ["d-002"]
        assert any("decision nodes only" in x for x in gt.validate(bad_r, want_schema=False)[0])
        gt.save(p, g_r)
        class RE: graph = p; src = "d-004x"; kind = "supersedes"; dst = "d-002"; lang = "en"
        with _cl.redirect_stdout(_io.StringIO()): rc = gt.cmd_remove_edge(gt.load(p), RE)
        g_r = gt.load(p); assert rc == 0 and "supersedes" not in g_r["nodes"]["d-004x"]
        del g_r["nodes"]["d-003x"], g_r["nodes"]["d-004x"]; gt.save(p, g_r)
        # G12: a write that changes nothing logs nothing
        lp0 = gt.log_path(gt.load(p)); n0 = open(lp0).read().count("\n") if os.path.exists(lp0) else 0
        class NE: graph = p; src = "d-002"; kind = "supersedes"; dst = "d-001"; lang = "en"
        b_ = _io.StringIO()
        with _cl.redirect_stdout(b_): rc = gt.cmd_add_edge(gt.load(p), NE)
        n1 = open(lp0).read().count("\n") if os.path.exists(lp0) else 0
        assert rc == 0 and "unchanged" in b_.getvalue() and n1 == n0, (b_.getvalue(), n0, n1)
        # u49: add-node --source-ref copies the registry row verbatim (like migrate); an unknown ref writes nothing
        open("docs/log.md", "a").write("| D-007 | seven, from the register 「quoted」 |\n")
        class AN: graph = p; id = "d-007"; type = "decision"; name = "seven"; part_of = "f"; doc = None; code = None; source_ref = "D-007"; status = None; next = False; owner = None; trigger = None; summary = None; lang = "en"
        with _cl.redirect_stdout(_io.StringIO()): rc = gt.cmd_add_node(gt.load(p), AN)
        sec7 = gt.entity_sections("docs/entities/d-007.md")
        assert rc == 0 and sec7["Statement"] == "| D-007 | seven, from the register 「quoted」 |" and sec7["User's words"] == "「quoted」" and "docs/log.md:" in sec7["Primary source"], sec7
        AN.id = "d-008"; AN.source_ref = "D-008"; b_ = _io.StringIO()
        with _cl.redirect_stdout(b_): rc = gt.cmd_add_node(gt.load(p), AN)
        assert rc == 1 and "no registry row" in b_.getvalue() and "d-008" not in gt.load(p)["nodes"] and not os.path.exists("docs/entities/d-008.md"), b_.getvalue()
        g7 = gt.load(p); del g7["nodes"]["d-007"]; gt.save(p, g7); os.remove("docs/entities/d-007.md")
        # u48: hydrate of the current node writes nothing (graph bytes and log unchanged)
        HD.dry_run = False; HD.history = False
        with _cl.redirect_stdout(_io.StringIO()): gt.cmd_hydrate(gt.load(p), HD)
        lp = gt.log_path(gt.load(p)); gb, lb = open(p).read(), open(lp).read()
        b_ = _io.StringIO()
        with _cl.redirect_stdout(b_): gt.cmd_hydrate(gt.load(p), HD)
        assert open(p).read() == gb and open(lp).read() == lb and "nothing written" in b_.getvalue(), "re-hydrate of current_node must not write"
        # split via CLI
        class B: graph = p; node = "f"; children = ["f-sub=d-002"]; lang = "en"
        rc = gt.cmd_split(gt.load(p), B); g3 = gt.load(p)
        assert rc == 0 and g3["nodes"]["f-sub"]["part_of"] == ["f"] and g3["nodes"]["d-002"]["part_of"] == ["f-sub"]
        # add-node via CLI
        class C: graph = p; id = "g"; type = "feature"; name = "G"; part_of = "core"; doc = None; code = None; source_ref = None; status = "IN_PROGRESS"; lang = "en"
        rc = gt.cmd_add_node(gt.load(p), C); g4 = gt.load(p)
        assert rc == 0 and g4["nodes"]["g"]["part_of"] == ["core"]
        import io, contextlib
        g5 = gt.load(p); g5["current_node"] = "f"; gt.save(p, g5)
        class S2: graph = p; node = "g"; status = "DONE"; lang = "en"
        with contextlib.redirect_stdout(io.StringIO()): gt.cmd_set_status(gt.load(p), S2)
        # add-doc + dry-run hydrate
        class AD: graph = p; cmd = "add-doc"; node = "g"; path = "docs/log.md"; lang = "en"
        with contextlib.redirect_stdout(io.StringIO()): rc = gt.cmd_add_path(gt.load(p), AD)
        assert rc == 0 and "docs/log.md" in gt.load(p)["nodes"]["g"]["docs"]
        before = gt.md5(p)
        class DR: graph = p; node = "g"; dry_run = True; lang = "en"
        with contextlib.redirect_stdout(io.StringIO()): gt.cmd_hydrate(gt.load(p), DR)
        assert gt.md5(p) == before, "dry-run must not write"
        # D33: backlog, set-next, set-issue, close
        q = lambda **kw: type("A", (), dict(graph=p, lang="en", **kw))
        def _run(fn, a):
            b = io.StringIO()
            try:
                with contextlib.redirect_stdout(b): rc = fn(gt.load(p), a)
            except gt.WriteRefused as e:
                return 1, b.getvalue() + "write refused " + str(e.args[0])
            return rc, b.getvalue()
        rc, out = _run(gt.cmd_add_node, q(id="i2", type="issue", name="I2", part_of="f", doc=None, code=None, source_ref=None, status=None, next=False, owner="claude", trigger="after step 2"))
        assert rc == 0 and gt.load(p)["nodes"]["i2"]["issue_status"] == "open", out
        rc, out = _run(gt.cmd_add_node, q(id="p1", type="function", name="Plan step", part_of="f", doc=None, code=None, source_ref=None, status="PLANNED", next=False, owner=None, trigger=None))
        assert rc == 0 and gt.load(p)["nodes"]["p1"]["wip_status"] == "PLANNED", out
        rc, out = _run(gt.cmd_add_node, q(id="x1", type="feature", name="X", part_of="core", doc=None, code=None, source_ref=None, status=None, next=False, owner="user", trigger=None))
        assert rc == 1 and "x1" not in gt.load(p)["nodes"], "owner on a feature must be refused"
        rows, exc, _ = gt.backlog(gt.load(p))
        ids = [r[1] for r in rows]; assert "tbd-01" in ids and "i2" in ids and "p1" in ids and not exc, rows
        rows, exc, _ = gt.backlog(gt.load(p), owner="user")
        assert [r[1] for r in rows if r[0] == "issue"] == ["tbd-01"] and exc == {"core": 1}, (rows, exc)
        assert "Excluded by the filter: core: 1" in gt.backlog_md(gt.load(p), owner="user")
        assert "WARNING: no item carries `next`" in gt.backlog_md(gt.load(p))
        rc, _ = _run(gt.cmd_set_next, q(node="p1", off=False)); assert rc == 0 and gt.load(p)["nodes"]["p1"]["next"] is True
        rows, _, _ = gt.backlog(gt.load(p)); assert rows[0][1] == "p1" and rows[0][2] == "Plan step", rows
        rc, _ = _run(gt.cmd_set_next, q(node="d-002", off=False)); assert rc == 1, "next on a decision must be refused"
        rc, _ = _run(gt.cmd_set_issue, q(node="i2", owner="user", trigger="now")); assert rc == 0 and gt.load(p)["nodes"]["i2"]["trigger"] == "now"
        rc, _ = _run(gt.cmd_set_status, q(node="i2", status="DONE")); assert rc == 1, "set-status on an issue must be refused"
        rc, out = _run(gt.cmd_close, q(node="tbd-01", state="resolved", by="D-002"))
        g7 = gt.load(p); assert rc == 0 and g7["nodes"]["tbd-01"]["closed_by"] == "D-002" and "tbd-01" in g7["nodes"]["d-002"]["resolves"], out
        rc, out = _run(gt.cmd_close, q(node="i2", state="transferred", by="interlock session"))
        g8 = gt.load(p); assert rc == 0 and g8["nodes"]["i2"]["issue_status"] == "transferred" and "resolves" not in g8["nodes"].get("interlock session", {}), out
        rows, _, _ = gt.backlog(g8); assert not [r for r in rows if r[0] == "issue"], rows
        bad = json.loads(json.dumps(g8)); bad["nodes"]["tbd-01"]["issue_status"] = "open"
        problems, _ = gt.validate(bad, want_schema=False); assert any("must be resolved" in x for x in problems), problems
        # plan integrity-store: validate-before-save (U31), add with P4, entity hash (P2), append, views (P3)
        before = open(p).read()
        rc, out = _run(gt.cmd_add_edge, q(src="d-002", kind="resolves", dst="f"))
        assert rc == 1 and "write refused" in out and open(p).read() == before, "invalid write must leave the graph untouched"
        sec = ["Statement=Fold hides nodes", "Public summary=Fold hides", "User's words=「隠す」", "Reason=keep history", "Date=2026-09-25"]
        A = dict(id="d-003", type="decision", name="Fold hides", part_of="f", source_ref=None, status=None, owner=None, trigger=None, section=sec, new_not_duplicate=None, duplicate_of=None)
        rc, out = _run(gt.cmd_add, q(**A))
        assert rc == 1 and "NOT WRITTEN" in out and "d-002" in out and not os.path.exists("docs/entities/d-003.md"), out
        rc, out = _run(gt.cmd_add, q(**dict(A, section=sec[:2], new_not_duplicate="x")))
        assert rc == 1 and "needs sections" in out, out
        rc, out = _run(gt.cmd_add, q(**dict(A, new_not_duplicate="differs from d-002: hide vs fold")))
        g9 = gt.load(p); f3 = "docs/entities/d-003.md"
        assert rc == 0 and g9["nodes"]["d-003"]["file"] == f3 and g9["nodes"]["d-003"]["sha256"] == gt.sha256_of(f3), out
        assert "P4-outcome=new-not-duplicate" in open(".context/graph_tool.log").read() if os.path.exists(".context/graph_tool.log") else True
        rc, out = _run(gt.cmd_append, q(node="d-003", text="correction: also issues"))
        assert rc == 0 and "correction: also issues" in open(f3).read() and gt.load(p)["nodes"]["d-003"]["sha256"] == gt.sha256_of(f3), out
        open(f3, "a").write("hand edit\n")
        probs, _ = gt.validate(gt.load(p), want_schema=False); assert any("changed outside graph_tool" in x for x in probs), probs
        rc, out = _run(gt.cmd_append, q(node="d-003", text="more")); assert rc == 1, "append must refuse a hand-edited file"
        txt = open(f3).read(); open(f3, "w").write(txt.replace("hand edit\n", ""))
        probs, _ = gt.validate(gt.load(p), want_schema=False); assert not [x for x in probs if "d-003" in x], probs
        g10 = gt.load(p); g10["config"]["views"] = [{"kind": "decisions", "path": "docs/views/decisions.md"}, {"kind": "public-decisions", "path": "docs/views/public.md"}]; gt.save(p, g10)
        rc, out = _run(gt.cmd_render, q(check=False)); assert rc == 0 and os.path.exists("docs/views/public.md"), out
        assert "| D-001 |" not in open("docs/views/public.md").read() and "Fold hides" in open("docs/views/public.md").read(), "public view lists migrated decisions only"
        rc, out = _run(gt.cmd_set_next, q(node="p1", off=True)); assert rc == 0
        rc, out = _run(gt.cmd_render, q(check=True)); assert rc == 0, "views are re-rendered on every accepted write: " + out
        open("docs/views/decisions.md", "a").write("hand\n")
        rc, out = _run(gt.cmd_render, q(check=True)); assert rc == 1 and "DRIFT" in out, out
        probs, _ = gt.validate(gt.load(p), want_schema=False, drift=True)
        rc, out = _run(gt.cmd_attach, q(node="d-002", section=sec, as_plan=False))
        assert rc == 0 and gt.load(p)["nodes"]["d-002"]["file"] == "docs/entities/d-002.md", out
        rc, out = _run(gt.cmd_attach, q(node="d-002", section=sec, as_plan=False)); assert rc == 1, "attach twice must be refused"
        rc, out = _run(gt.cmd_attach, q(node="g", section=["Goal=G", "Approval=user OK"], as_plan=True))
        assert rc == 0 and gt.load(p)["nodes"]["g"]["type"] == "plan", out
        # migrate: deterministic, reproducible (same input -> same files), every node gets a file; rename keeps name == heading
        g11 = gt.load(p); g11["config"]["registries"][0]["public_column"] = 2; gt.save(p, g11)
        rc, out = _run(gt.cmd_migrate, q(dry_run=True)); assert rc == 0 and "core" in out and not os.path.exists("docs/entities/core.md"), out
        snap = {k: dict(v) for k, v in gt.load(p)["nodes"].items()}
        rc, out = _run(gt.cmd_migrate, q(dry_run=False)); g12 = gt.load(p)
        assert rc == 0 and all(n.get("file") for n in g12["nodes"].values()), out
        first = {k: open(n["file"]).read().split("## Log")[0] for k, n in g12["nodes"].items()}
        assert "(not recorded in the source)" in first["tbd-01"] or "TBD-01" in first["tbd-01"], first["tbd-01"]
        for k, n in g12["nodes"].items():
            if k in snap and not snap[k].get("file"):
                os.remove(n["file"]); n.pop("file"); n.pop("sha256")
        gt.save(p, g12)
        rc, out = _run(gt.cmd_migrate, q(dry_run=False)); g13 = gt.load(p)
        again = {k: open(n["file"]).read().split("## Log")[0] for k, n in g13["nodes"].items()}
        assert again == first, "migrate must be reproducible"
        rc, out = _run(gt.cmd_rename, q(node="core", name="Core v2")); g14 = gt.load(p)
        assert rc == 0 and g14["nodes"]["core"]["name"] == "Core v2" and gt.entity_title(g14["nodes"]["core"]["file"]) == "Core v2", out
        g14["nodes"]["core"]["name"] = "stale"; probs, _ = gt.validate(g14, want_schema=False); assert any("name differs from the heading" in x for x in probs)
        # retire-registry: lines moved into entity logs; a refused write restores everything
        open("docs/reg.md", "w").write("# reg\n| TBD-01 | q | open |\n- 2026-09-25 TBD-01: note about it\n")
        g15 = gt.load(p); g15["config"]["registries"].append({"type": "issue", "id_pattern": "^TBD-\\d{2}$", "file": "docs/reg.md"}); g15["nodes"]["tbd-01"]["docs"].append("docs/reg.md"); g15["config"]["views"].append({"kind": "issues", "path": "docs/views/issues.md"}); gt.save(p, g15)
        before_e = open(g15["nodes"]["tbd-01"]["file"]).read()
        g16 = gt.load(p); g16["nodes"]["core"]["part_of"] = ["f"]; gt.save(p, g16)  # make the graph invalid -> the retire write must be refused
        rc, out = _run(gt.cmd_migrate, q(dry_run=False, plans=False, retire_registry="docs/reg.md"))
        assert rc == 1 and os.path.exists("docs/reg.md") and open(gt.load(p)["nodes"]["tbd-01"]["file"]).read() == before_e, "refused retire must restore everything"
        g17 = gt.load(p); g17["nodes"]["core"].pop("part_of"); gt.save(p, g17)
        rc, out = _run(gt.cmd_migrate, q(dry_run=False, plans=False, retire_registry="docs/reg.md"))
        g18 = gt.load(p)
        assert rc == 0 and not os.path.exists("docs/reg.md") and "note about it" in open(g18["nodes"]["tbd-01"]["file"]).read() and "docs/reg.md" not in g18["nodes"]["tbd-01"]["docs"], out
        rc, out = _run(gt.cmd_append, q(node="core", text="Core runtime of the product", section="Summary"))
        assert rc == 0 and gt.entity_sections(gt.load(p)["nodes"]["core"]["file"])["Summary"] == "Core runtime of the product", out
        rc, out = _run(gt.cmd_config, q(action="set", key="growth_threshold", value="7")); assert rc == 0 and gt.load(p)["config"]["growth_threshold"] == 7, out
        rc, out = _run(gt.cmd_config, q(action="set", key="growth_threshold", value="0")); assert rc == 1 and gt.load(p)["config"]["growth_threshold"] == 7, "invalid config must be refused"
        rc, out = _run(gt.cmd_config, q(action="set", key="registries.0.public_column", value="3")); assert rc == 0 and gt.load(p)["config"]["registries"][0]["public_column"] == 3, out
        rc, out = _run(gt.cmd_add_node, q(id="h", type="function", name="H", part_of="f", doc=None, code=None, source_ref=None, status="PLANNED", next=False, owner=None, trigger=None, summary="does H"))
        gh = gt.load(p)["nodes"]["h"]; assert rc == 0 and gh["file"] == "docs/entities/h.md" and gt.entity_sections(gh["file"])["Summary"] == "does H", out
        # restore-folds: a legacy folded[] id comes back as a hidden history node from the verbatim Folded copy
        g19 = gt.load(p); sv = g19["nodes"]["d-003"]; sv["folded"] = ["D-009"]
        gt.append_section(sv["file"], "Folded", "- D-009 `docs/log.md:9`\n  | D-009 | old rule | — | folded into D-003 |")
        sv["sha256"] = gt.sha256_of(sv["file"]); gt.save(p, g19)
        rc, out = _run(gt.cmd_migrate, q(dry_run=False, plans=False, retire_registry=None, strip_graph_copies=False, restore_folds=True))
        g20 = gt.load(p)
        assert rc == 0 and g20["nodes"]["d-009"]["wip_status"] == "FOLDED" and "d-009" in g20["nodes"]["d-003"]["supersedes"], out
        assert "folded" not in g20["nodes"]["d-003"] and "Folded" not in gt.entity_sections(g20["nodes"]["d-003"]["file"]), "folded[] and the Folded section must be gone"
        assert "| D-009 | old rule |" in open(g20["nodes"]["d-009"]["file"]).read()
        # D30: config.handover_path is retired — validate names the migrate; migrate removes it and moves the log
        g21 = gt.load(p); g21["config"]["handover_path"] = "docs/ho/WIP.md"; gt.save(p, g21)
        problems, _ = gt.validate(gt.load(p), want_schema=False); assert any("--drop-handover-path" in x for x in problems), problems
        os.makedirs("docs/ho", exist_ok=True); shutil.move(gt.LOG_PATH, "docs/ho/graph_tool.log"); nlog = open("docs/ho/graph_tool.log").read().count("\n")
        rc, out = _run(gt.cmd_migrate, q(dry_run=False, plans=False, retire_registry=None, strip_graph_copies=False, restore_folds=False, drop_handover_path=True))
        assert rc == 0 and "handover_path" not in gt.load(p)["config"] and not os.path.exists("docs/ho/graph_tool.log"), out
        assert open(gt.LOG_PATH).read().count("\n") == nlog + 1, "log moved, then the migrate line appended"
        print("test_graph_tool: all assertions hold")
    except AssertionError as e:
        ok = False; print("FAIL:", e)
    finally:
        os.chdir(cwd); shutil.rmtree(tmp)
    return 0 if ok else 1

def test_gate():
    """D30 completion gate: read-only; FAIL on a dirty tree, an open issue without trigger, no next; WARN only for unlinked commits."""
    import io, contextlib, subprocess
    tmp = tempfile.mkdtemp(); cwd = os.getcwd(); os.chdir(tmp)
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True, check=True)
    class A: graph = "dependency_graph.json"; lang = "en"
    def gate():
        b = io.StringIO()
        with contextlib.redirect_stdout(b): rc = gt.cmd_gate(gt.load(A.graph), A)
        return rc, b.getvalue()
    try:
        git("init", "-q")
        g = {"current_node": "w", "config": {"registries": []}, "nodes": {
            "c": {"id": "c", "type": "component", "name": "C", "docs": [], "code_targets": []},
            "w": {"id": "w", "type": "function", "name": "W", "docs": [], "code_targets": [], "part_of": ["c"], "wip_status": "IN_PROGRESS", "next": True},
            "i": {"id": "i", "type": "issue", "name": "I", "docs": [], "code_targets": [], "part_of": ["w"], "issue_status": "open", "owner": "user", "trigger": "t"}}}
        gt.save(A.graph, g); git("add", "-A"); git("commit", "-qm", "w: start")
        before = open(A.graph).read()
        rc, out = gate(); assert rc == 0 and "RESULT: OK" in out and "/graph:hydrate w" in out, out
        assert open(A.graph).read() == before and not os.path.exists(gt.LOG_PATH), "gate writes nothing"
        git("commit", "-q", "--allow-empty", "-m", "unrelated tweak")
        rc, out = gate(); assert rc == 0 and "| WARN | commits name" in out and "unrelated tweak" in out, out
        open("x.txt", "w").write("x")
        rc, out = gate(); assert rc == 1 and "| FAIL | working tree committed" in out and "x.txt" in out, out
        os.remove("x.txt")
        g["nodes"]["i"].pop("trigger"); g["nodes"]["w"]["next"] = False; gt.save(A.graph, g); git("commit", "-qam", "i, w")
        rc, out = gate(); assert rc == 1 and "missing on i" in out and "| FAIL | a next item exists" in out, out
        g["nodes"]["i"]["trigger"] = "t"; g["nodes"]["w"]["next"] = True; g["current_node"] = None; gt.save(A.graph, g); git("commit", "-qam", "w")
        rc, out = gate(); assert rc == 1 and "unset while 1 nodes" in out, out
        g["nodes"]["w"]["wip_status"] = "DONE"; g["nodes"]["w"]["next"] = False; gt.save(A.graph, g); git("commit", "-qam", "w done")
        rc, out = gate(); assert rc == 0 and "no pending work" in out, out
        print("test_gate: all assertions hold"); return 0
    except AssertionError as e:
        print("FAIL:", e); return 1
    finally:
        os.chdir(cwd); shutil.rmtree(tmp)

def test_install():
    """install / uninstall: blocks appended without a blank line, idempotent, byte-identical restore (G3, G5)."""
    import io, contextlib, hashlib
    tmp = tempfile.mkdtemp(); cwd = os.getcwd(); os.chdir(tmp)
    try:
        def cli0(*a):
            b = io.StringIO()
            with contextlib.redirect_stdout(b): rc = gt.main(list(a))
            return rc, b.getvalue()
        rc, out = cli0("install", "--dry-run"); assert rc == 1 and "not a git repository" in out, out  # D48 (2): install needs git
        import subprocess as _sp; _sp.run(["git", "init", "-q"], check=True)
        open("CLAUDE.md", "w").write("# proj\nno final newline")  # .gitignore absent
        before = hashlib.sha256(open("CLAUDE.md", "rb").read()).hexdigest()
        def cli(*a):
            b = io.StringIO()
            with contextlib.redirect_stdout(b): rc = gt.main(list(a))
            return rc, b.getvalue()
        rc, out = cli("install", "--dry-run"); assert rc == 0 and not os.path.exists("dependency_graph.json") and "create from the template" in out, out
        rc, out = cli("install"); assert rc == 0, out
        g = gt.load("dependency_graph.json"); inst = g["config"]["install"]
        assert inst["claude_md_sha256_before"] == before and inst["gitignore_sha256_before"] is None, inst
        c = open("CLAUDE.md").read(); assert c == "# proj\nno final newline\n" + gt.CLAUDE_BLOCK, repr(c[:80])
        assert open(".gitignore").read() == gt.GITIGNORE_BLOCK
        rc, out = cli("install"); assert open("CLAUDE.md").read().count("graph-context:begin") == 1, "install is idempotent"
        skill = open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read()
        assert all(l.strip() in skill for l in gt.CLAUDE_BLOCK.splitlines()), "SKILL.md shows the block the tool writes"
        rc, out = cli("uninstall", "--dry-run"); assert rc == 0 and os.path.exists("dependency_graph.json"), out
        rc, out = cli("uninstall"); assert rc == 0 and "restored byte-identical" in out, out
        assert hashlib.sha256(open("CLAUDE.md", "rb").read()).hexdigest() == before and not os.path.exists(".gitignore") and not os.path.exists("dependency_graph.json") and not os.path.exists(".context"), os.listdir(".")
        print("test_install: all assertions hold"); return 0
    except AssertionError as e:
        print("FAIL:", e); return 1
    finally:
        os.chdir(cwd); shutil.rmtree(tmp)

def test_structure_model():
    """D38-D43: system / requirement / group, rank warning, code only on leaves, regrouping, contracts, code and tests without
    a node, expectations, the restructuring commands (move / group / dissolve), set-source-ref, migrate --add-system."""
    import io, contextlib
    tmp = tempfile.mkdtemp(); cwd = os.getcwd(); os.chdir(tmp)
    def cli(*a):
        b = io.StringIO()
        with contextlib.redirect_stdout(b): rc = gt.main(list(a))
        return rc, b.getvalue()
    try:
        for d in ("src/main/common", "src/main/pg", "src/test", "docs/design/common"): os.makedirs(d)
        for f in ("src/main/common/Router.java", "src/main/common/Loose.java", "src/main/pg/PgWriter.java", "src/main/pg/PgDates.java",
                  "src/test/RouterTest.java", "src/test/PgWriterIT.java", "src/test/TestSupport.java", "src/test/Odd.java"): open(f, "w").write("x")
        open("docs/design/common/routing.md", "w").write("# Routing\n## 2 Route order\n")
        g = {"current_node": None, "config": {"classes": [{"id": "common", "label": "Common", "rank": 0, "source": "docs/design/01#2"}, {"id": "features", "label": "Backend", "rank": 1}],
                                              "leaf_unit": "class", "source_extensions": [".java"], "child_threshold": 2, "test_roots": ["src/test/"],
                                              "test_kinds": {"unit": ["*Test.java"], "integration": ["*IT.java"], "helper": ["*Support.java"]}},
             "nodes": {"core": {"id": "core", "type": "component", "name": "Core", "docs": [], "code_targets": ["src/"]},
                       "common": {"id": "common", "type": "group", "name": "Common", "docs": [], "code_targets": [], "part_of": ["core"], "class": "common"},
                       "features": {"id": "features", "type": "group", "name": "Features", "docs": [], "code_targets": [], "part_of": ["core"], "class": "features"},
                       "router": {"id": "router", "type": "function", "name": "Router", "docs": ["docs/design/common/routing.md#2"], "code_targets": ["src/main/common/Router.java"], "part_of": ["common"], "depends_on": ["pg-writer"], "test_targets": ["src/test/RouterTest.java"]},
                       "pg": {"id": "pg", "type": "feature", "name": "PG", "docs": [], "code_targets": ["src/main/pg/"], "part_of": ["features"]},
                       "pg-writer": {"id": "pg-writer", "type": "function", "name": "PgWriter", "docs": [], "code_targets": ["src/main/pg/PgWriter.java"], "part_of": ["pg"], "depends_on": ["router"]},
                       "pg-dates": {"id": "pg-dates", "type": "function", "name": "PgDates", "docs": [], "code_targets": ["src/main/pg/PgDates.java"], "part_of": ["pg"]},
                       "pg-x": {"id": "pg-x", "type": "function", "name": "X", "docs": [], "code_targets": [], "part_of": ["pg"]}}}
        p = "dependency_graph.json"; gt.save(p, g)
        assert not gt.validate(gt.load(p), want_schema=False)[0], gt.validate(gt.load(p), want_schema=False)[0]
        # W2: R1 errors
        def errs(mut):
            b = json.loads(json.dumps(g)); mut(b["nodes"]); return gt.validate(b, want_schema=False)[0]
        SY = {"id": "sys", "type": "system", "name": "S", "docs": [], "code_targets": []}
        assert any("must be part_of the system" in e for e in errs(lambda n: n.__setitem__("sys", dict(SY)))), "component outside the system"
        assert any("more than one system" in e for e in errs(lambda n: [n.__setitem__("sys", dict(SY)), n.__setitem__("sys2", dict(SY, id="sys2")), n["core"].__setitem__("part_of", ["sys"])]))
        assert any("requirement `r` must be part_of the system" in e for e in errs(lambda n: n.__setitem__("r", {"id": "r", "type": "requirement", "name": "R", "docs": [], "code_targets": [], "part_of": ["core"]})))
        assert any("not a config.classes id" in e for e in errs(lambda n: n["common"].__setitem__("class", "nope")))
        assert any("must be part_of a component or a group" in e for e in errs(lambda n: n["common"].__setitem__("part_of", ["pg"])))
        assert any("has part_of but there is no system" in e for e in errs(lambda n: n["core"].__setitem__("part_of", ["common"])))
        # W4: structure checks
        f = gt.structure_checks(gt.load(p)); txt = "\n".join(f"{a} {b} {c}" for a, b, c in f)
        assert "warn router depends_on `pg-writer`: class `common` (rank 0) depends on class `features` (rank 1)" in txt, txt
        assert "pg-writer depends_on `router`: class" not in txt, "features -> common is allowed"
        assert "warn pg holds code_targets but has structure children" in txt, txt
        assert "proposal pg 3 structure children > child_threshold 2" in txt, txt
        assert "warn pg-writer contract missing" in txt and "router contract missing" not in txt, txt
        assert "pg-x contract missing" not in txt, "a leaf without code is not checked"
        assert "src/main/common/Loose.java" in txt and "src/main/common/Router.java, " not in txt, txt
        assert "src/test/PgWriterIT.java" in txt and "src/test/RouterTest.java" not in txt.split("tests without a node", 1)[1].split("\n")[0], txt
        assert "test files matching no rule 1 files" in txt and "Odd.java" in txt and "TestSupport.java" not in txt, txt
        assert "info pg-writer no test reaches this leaf" in txt and "info router no test reaches" not in txt, txt
        assert "warn pg-writer depends_on `router` but states no expectation" in txt and "router depends_on `pg-writer` but states" not in txt, "a caller with a design document is not warned"
        # W5: commands
        rc, out = cli("add-test", "pg-writer", "src/test/TestSupport.java"); assert rc == 1 and "helper" in out, out
        rc, out = cli("add-test", "pg-writer", "src/test/PgWriterIT.java"); assert rc == 0 and gt.load(p)["nodes"]["pg-writer"]["test_targets"] == ["src/test/PgWriterIT.java"], out
        rc, out = cli("add-node", "pg-json", "function", "PgJson", "--part-of", "pg", "--section", "Responsibility=Checks JSON input", "--section", "Expectations=router routes it"); assert rc == 0, out
        assert gt.entity_sections("docs/entities/pg-json.md")["Responsibility"] == "Checks JSON input", "add-node --section"
        rc, out = cli("group", "pg-time", "group", "PG time", "--under", "pg", "pg-dates", "pg-x", "--reason", "too many children"); assert rc == 1 and "group" in out and "must be part_of a component or a group" in out, "a group under a feature is refused"
        rc, out = cli("group", "pg-time", "function", "PG time", "--under", "pg", "pg-dates", "pg-x", "--summary", "date and time types", "--reason", "too many children"); assert rc == 0, out
        g2 = gt.load(p); assert g2["nodes"]["pg-dates"]["part_of"] == ["pg-time"] and g2["nodes"]["pg-time"]["part_of"] == ["pg"], g2["nodes"]["pg-time"]
        rc, out = cli("move", "pg-x", "pg", "--reason", "back up"); assert rc == 0 and gt.load(p)["nodes"]["pg-x"]["part_of"] == ["pg"], out
        rc, out = cli("add", "d-1", "decision", "Dates as text", "--part-of", "pg-time", "--section", "Statement=s", "--section", "Public summary=p", "--section", "User's words=u", "--section", "Reason=r", "--section", "Date=2026-10-21", "--new-not-duplicate", "first"); assert rc == 0, out
        rc, out = cli("dissolve", "pg-time", "--reason", "regroup"); assert rc == 1 and "d-1 (refers to `pg-time` by part_of)" in out and "nothing changed" in out, out
        assert gt.load(p)["nodes"]["pg-time"].get("wip_status") != "FOLDED", "a refused dissolve changes nothing"
        rc, out = cli("dissolve", "pg-time", "--map", "d-1=pg", "--reason", "regroup back"); assert rc == 0, out
        g3 = gt.load(p); assert g3["nodes"]["pg-time"]["wip_status"] == "FOLDED" and g3["nodes"]["pg-dates"]["part_of"] == ["pg"] and g3["nodes"]["d-1"]["part_of"] == ["pg"], g3["nodes"]["pg-time"]
        assert "dissolved into `pg`" in open("docs/entities/pg-time.md").read(), "the reason is logged in the dissolved node"
        assert "pg-time" not in [k for k, _, _ in gt.regroup_candidates(g3)] and gt.hidden(g3["nodes"]["pg-time"]), "dissolved = hidden history"
        rc, out = cli("add", "i-1", "issue", "Which date type", "--part-of", "pg", "--owner", "user", "--trigger", "t", "--section", "Text=t", "--section", "Source=s", "--new-not-duplicate", "first"); assert rc == 0, out
        rc, out = cli("close", "i-1", "resolved", "--by", "d-1"); assert rc == 0 and gt.load(p)["nodes"]["i-1"]["closed_by"] == "d-1", out
        rc, out = cli("set-source-ref", "d-1", "D-1"); assert rc == 0 and gt.load(p)["nodes"]["d-1"]["source_ref"] == "D-1" and gt.load(p)["nodes"]["i-1"]["closed_by"] == "D-1", out
        # W7 + W6: migrate --add-system, the apex is shown and never expanded; the backlog finds the component under it
        rc, out = cli("migrate", "--add-system", "--dry-run", "--system-name", "Demo"); assert rc == 0 and "part_of -> system" in out and "system" not in gt.load(p)["nodes"], out
        rc, out = cli("migrate", "--add-system", "--system-name", "Demo"); assert rc == 0 and gt.load(p)["nodes"]["core"]["part_of"] == ["system"], out
        g4 = gt.load(p); g4["nodes"]["other"] = {"id": "other", "type": "component", "name": "Other", "docs": [], "code_targets": ["docs/"], "part_of": ["system"]}; gt.save(p, g4)
        assert "other" not in gt.hops(gt.load(p)["nodes"], "core"), "hops do not pass through the system node"
        rc, out = cli("hydrate", "--dry-run", "router"); assert rc == 0 and "### System and requirements (always shown — D38)" in out and "| system | system | Demo |" in out, out[:600]
        assert gt.component_of(gt.load(p)["nodes"], "pg-writer") == "core", "component_of under a system"
        print("test_structure_model: all assertions hold"); return 0
    except AssertionError as e:
        print("FAIL:", e); return 1
    finally:
        os.chdir(cwd); shutil.rmtree(tmp)

def test_run2_fixes():
    """plan-run2: heading registries (u61), revises (D45), apply / refs (u62), placement checks (D46)."""
    import io, contextlib
    tmp = tempfile.mkdtemp(); cwd = os.getcwd(); os.chdir(tmp)
    def cli(*a):
        b = io.StringIO()
        with contextlib.redirect_stdout(b): rc = gt.main(list(a))
        return rc, b.getvalue()
    try:
        for d in ("src/main", "tools/main", "docs/design"): os.makedirs(d)
        for f in ("src/main/Router.java", "src/main/PgWriter.java", "tools/main/Jobs.java"): open(f, "w").write("x")
        open("docs/design/log.md", "w").write("# Log\n\n### D-007（D-001 の改定）: seven 2026-10-19\n- body 「quoted」\n\n### D-008: eight\n- b\n")
        open("docs/design/routing.md", "w").write("# Routing\n## 2 Order\nRouter calls `src/main/PgWriter.java`.\n")
        open("docs/design/loose.md", "w").write("# Loose\n")
        g = {"current_node": None, "config": {"registries": [{"type": "decision", "id_pattern": "^D-\\d{3}$", "file": "docs/design/log.md"}],
                                              "docs_scope": ["docs/design/**/*.md"], "source_extensions": [".java"], "test_roots": ["tools/"]},
             "nodes": {"core": {"id": "core", "type": "component", "name": "Core", "docs": [], "code_targets": ["src/"]},
                       "tools": {"id": "tools", "type": "component", "name": "Tools", "docs": [], "code_targets": ["tools/"]},
                       "routing": {"id": "routing", "type": "feature", "name": "Routing", "docs": ["docs/design/routing.md"], "code_targets": [], "part_of": ["core"]},
                       "router": {"id": "router", "type": "function", "name": "Router", "docs": ["docs/design/routing.md#2"], "code_targets": ["src/main/Router.java"], "part_of": ["routing"]},
                       "jobs": {"id": "jobs", "type": "function", "name": "Jobs", "docs": ["docs/design/routing.md#2"], "code_targets": ["tools/main/Jobs.java"], "part_of": ["routing"]}}}
        p = "dependency_graph.json"; gt.save(p, g)
        # u61: heading entries
        rc, out = cli("add-node", "d-007", "decision", "seven", "--part-of", "routing", "--source-ref", "D-007"); assert rc == 0, out
        s7 = gt.entity_sections("docs/entities/d-007.md")
        assert s7["Statement"].startswith("### D-007") and "body" in s7["Statement"] and s7["Date"] == "2026-10-19" and s7["User's words"] == "「quoted」" and "heading entry" in s7["Copies"], s7
        rc, out = cli("add-node", "d-008", "decision", "eight", "--part-of", "routing", "--source-ref", "D-008"); assert rc == 0, out
        # D45: revises is decision -> decision, never a fold candidate
        rc, out = cli("add-edge", "d-007", "revises", "d-008"); assert rc == 0, out
        assert not any(c[0] == "d-008" for c in gt.fold_candidates(gt.load(p))), "a revised decision is no fold candidate"
        rc, out = cli("add-edge", "routing", "revises", "d-008"); assert rc == 1 and "decision nodes only" in out, out
        rc, out = cli("hydrate", "--dry-run", "d-007"); assert "revises" in out and "d-008" in out.split("Decisions to re-examine", 1)[1].split("###", 1)[0], out[-800:]
        # u62: apply is all or nothing
        open("ok.jsonl", "w").write(json.dumps(["add-node", "pg", "feature", "PG", "--part-of", "core", "--summary", "pg"]) + "\n" + json.dumps(["add-edge", "pg", "depends_on", "routing"]) + "\n")
        rc, out = cli("apply", "ok.jsonl"); assert rc == 0 and "2 commands applied" in out and gt.load(p)["nodes"]["pg"]["depends_on"] == ["routing"], out
        log0 = open(".context/graph_tool.log").read(); graph0 = open(p).read()
        open("bad.jsonl", "w").write(json.dumps(["add-node", "pg2", "feature", "PG2", "--part-of", "core"]) + "\n" + json.dumps(["add-edge", "pg2", "depends_on", "ghost"]) + "\n")
        rc, out = cli("apply", "bad.jsonl"); assert rc == 1 and "refused at line 2" in out, out
        assert open(p).read() == graph0 and not os.path.exists("docs/entities/pg2.md") and open(".context/graph_tool.log").read() == log0, "a refused apply keeps nothing"
        open("bad2.jsonl", "w").write(json.dumps(["uninstall"]) + "\n"); rc, out = cli("apply", "bad2.jsonl"); assert rc == 1 and "refuses" in out, out
        # u62: refs lists names and paths per document with the section
        rc, out = cli("refs"); assert rc == 0 and "| docs/design/routing.md | 2 Order | Router | code | src/main/Router.java |" in out and "| PgWriter |" in out, out
        rc, out = cli("refs", "--json", "--doc", "docs/design/routing.md"); assert rc == 0 and json.loads(out.split("<!--")[0])[0]["section"] == "2 Order", out
        # D46: leaf in another component, documents attached nowhere, test_roots swallowing a component root
        txt = "\n".join(f"{a} {b} {c}" for a, b, c in gt.structure_checks(gt.load(p)))
        assert "warn jobs its file `tools/main/Jobs.java` is in component `tools` but the leaf is under `core`" in txt, txt
        assert "docs/design/loose.md" in txt and "docs/design/log.md" not in txt.split("documents attached nowhere", 1)[1].split("\n")[0], txt
        assert "test root `tools/` contains the root `tools/` of component `tools`" in txt, txt
        print("test_run2_fixes: all assertions hold"); return 0
    except AssertionError as e:
        print("FAIL:", e); return 1
    finally:
        os.chdir(cwd); shutil.rmtree(tmp)

def test_graph_first():
    """D48: revision / rev, tracked log, import-doc, export, install needs git."""
    import io, contextlib, subprocess as sp_
    tmp = tempfile.mkdtemp(); cwd = os.getcwd(); os.chdir(tmp)
    def cli(*a):
        b = io.StringIO()
        with contextlib.redirect_stdout(b): rc = gt.main(list(a))
        return rc, b.getvalue()
    try:
        sp_.run(["git", "init", "-q"], check=True)
        rc, out = cli("install"); assert rc == 0, out
        assert "!.context/graph_tool.log" in open(".gitignore").read(), "the operations log is tracked (D48)"
        os.makedirs("src/main"); open("src/main/Router.java", "w").write("x"); os.makedirs("docs/design")
        open("docs/design/routing.md", "w").write("# Routing\n\n## 1 Scope\nall\n\n## 2 Route order\nFirst the catalog, then the table.\n### 2.1 detail\nkeep\n\n## 3 Other\nno\n")
        rc, out = cli("add-node", "app", "system", "App", "--section", "Purpose=Route queries", "--section", "Premises=Never cut guarantees"); assert rc == 0, out
        r1 = gt.load("dependency_graph.json")["revision"]["serial"]
        assert gt.load("dependency_graph.json")["nodes"]["app"]["rev"] == r1, "a new node gets rev = serial"
        cli("add-node", "core", "component", "Core", "--part-of", "app", "--code", "src/")
        cli("add-node", "routing", "feature", "Routing", "--part-of", "core", "--doc", "docs/design/routing.md", "--summary", "routing")
        rc, out = cli("add-node", "router", "function", "Router", "--part-of", "routing", "--code", "src/main/Router.java"); assert rc == 0, out
        g = gt.load("dependency_graph.json"); r2 = g["revision"]["serial"]
        assert r2 == r1 + 3 and g["nodes"]["app"]["rev"] == r1 and g["nodes"]["router"]["rev"] == r2, (r1, r2, g["revision"])
        cli("set-current", "router"); assert gt.load("dependency_graph.json")["revision"]["serial"] == r2, "current_node alone raises nothing"
        # import-doc: verbatim section, pointer dropped, provenance kept
        rc, out = cli("import-doc", "routing", "docs/design/routing.md#2 Route order", "--dry-run"); assert rc == 0 and "dry-run" in out and "## Imported" not in open("docs/entities/routing.md").read(), out
        rc, out = cli("import-doc", "routing", "docs/design/routing.md"); assert rc == 0, out
        s = gt.entity_sections("docs/entities/routing.md"); h = [x for x in s if x.startswith("Imported from docs/design/routing.md")][0]
        assert "lines 1-" in h and "First the catalog" in s[h] and "##### 2.1 detail" in s[h] and "#### 2 Route order" in s[h] and "2 Route order" not in s, s
        g = gt.load("dependency_graph.json"); assert g["nodes"]["routing"]["docs"] == [] and g["nodes"]["routing"]["rev"] == g["revision"]["serial"], g["nodes"]["routing"]
        assert open("docs/design/routing.md").read().startswith("# Routing"), "the document is never changed"
        rc, out = cli("import-doc", "router", "docs/design/routing.md#2 Route order"); assert rc == 0, out
        s2 = gt.entity_sections("docs/entities/router.md"); h2 = [x for x in s2 if x.startswith("Imported from")][0]
        assert "#2 Route order (lines 6-10" in h2 and "## 3 Other" not in s2[h2], (h2, s2[h2])
        txt = "\n".join(f"{a} {b} {c}" for a, b, c in gt.structure_checks(gt.load("dependency_graph.json")))
        assert "router contract missing" not in txt, "an imported section is a contract source"
        rc, out = cli("import-doc", "router", "docs/design/routing.md#9 none"); assert rc == 1 and "no heading" in out, out
        # export: snapshot headed by the revision, never into the store, no silent overwrite
        g = gt.load("dependency_graph.json"); serial = g["revision"]["serial"]; nlog = open(".context/graph_tool.log").read().count("\n")
        rc, out = cli("export", "--out", "out/design.md", "--since", str(r1)); assert rc == 0, out
        d = open("out/design.md").read()
        assert f"Graph revision {serial}" in d and "**Purpose**" in d and "Route queries" in d and "### Routing (`routing`, feature)" in d and "First the catalog" in d and "## Changed since revision" in d and "`router`" in d, d[:900]
        assert open(".context/graph_tool.log").read().count("\n") == nlog + 1 and gt.load("dependency_graph.json")["revision"]["serial"] == serial, "export logs one line and changes no revision"
        rc, out = cli("export", "--out", "out/design.md"); assert rc == 1 and "--force" in out, out
        rc, out = cli("export", "--out", "docs/entities/x.md"); assert rc == 1, out
        rc, out = cli("export", "--out", "out/r.md", "--node", "routing"); assert rc == 0 and "# Routing — design snapshot" in open("out/r.md").read(), open("out/r.md").read()[:200]
        # migrate --track-log rewrites an old block
        open(".gitignore", "w").write("x\n# graph-context:begin\n.context/\n# graph-context:end\n")
        rc, out = cli("migrate", "--track-log"); assert rc == 0 and open(".gitignore").read() == "x\n" + gt.GITIGNORE_BLOCK, open(".gitignore").read()
        rc, out = cli("migrate", "--track-log"); assert rc == 0 and "nothing to do" in out, out
        # D49: a component may exist before its directories; check reports it as information
        rc, out = cli("add-node", "ext", "component", "Extension", "--part-of", "app", "--summary", "planned at src/, sql/"); assert rc == 0, out
        rc, out = cli("add-node", "ext2", "component", "Bad", "--part-of", "app", "--code", "nope/"); assert rc == 1 and "path missing `nope/`" in out, out
        txt = "\n".join(f"{a} {b} {c}" for a, b, c in gt.structure_checks(gt.load("dependency_graph.json")))
        assert "info ext component without roots" in txt and "info core component without roots" not in txt, txt
        # D50: the current view follows the structure, every active decision exactly once; the issues view shows the name
        new = ["--new-not-duplicate", "test"]; dsec = lambda t: [x for h in ("Public summary", "User's words", "Reason", "Date") for x in ("--section", f"{h}=x")] + ["--section", f"Statement={t}"]
        g0 = gt.load("dependency_graph.json"); sysn = [k for k, n in g0["nodes"].items() if n["type"] == "system"][0]
        chk = lambda: "\n".join(f"{a} {b} {c}" for a, b, c in gt.structure_checks(gt.load("dependency_graph.json")))
        assert f"info {sysn} system without requirements" in chk() and "no system node" not in chk() and "system without Purpose" not in chk(), chk()  # D51
        rc, out = cli("add", "req-a", "requirement", "Req A", "--part-of", sysn, "--section", "Statement=Must hold A.", "--section", "Source=user", *new); assert rc == 0, out
        assert "system without requirements" not in chk(), chk()
        rc, out = cli("add", "pl", "plan", "Plan", "--part-of", sysn, "--section", "Goal=g", "--section", "Approval=a", *new); assert rc == 0, out
        rc, out = cli("add-node", "pl-1", "function", "Step", "--part-of", "pl", "--status", "PLANNED", "--summary", "s"); assert rc == 0, out
        for i, p in (("dx-sys", sysn), ("dx-req", "req-a"), ("dx-feat", "routing"), ("dx-step", "pl-1")):
            rc, out = cli("add", i, "decision", i, "--part-of", p, *dsec(f"Says {i}."), *new); assert rc == 0, out
        for i in range(5):
            rc, out = cli("add", f"q{i}", "issue", f"Question name {i}", "--part-of", sysn, "--owner", "user", "--trigger", "t", "--section", f"Text=Background {i}.", "--section", "Source=s", *new); assert rc == 0, out
        g = gt.load("dependency_graph.json"); cur = gt.render_view(g, "current")
        order = [cur.index(x) for x in (f"(`{sysn}`, system)", "**Purpose**", "**Premises**", "**Values**", "### Requirements", "Must hold A.", "Says dx-sys.", "(`core`, component)", "(`routing`, feature)", "Says dx-feat.", "outside the structure", "Says dx-step.")]
        assert order == sorted(order), (order, cur)
        assert all(cur.count(f"Says {i}.") == 1 for i in ("dx-sys", "dx-req", "dx-feat", "dx-step")) and "(`pl-1`" not in cur, cur
        assert "| q0 | Question name 0 | Background 0. | open |" in gt.render_view(g, "issues"), gt.render_view(g, "issues")
        # D52: the system is measured; the proposal there is not a split
        row = [r for r in gt.growth_rows(g) if r[0] == sysn][0]; assert row[1:] == ("system", 6, 5, "MOVE DOWN / ASK"), row
        assert any(f"`{sysn}` (system)" in l and "split `" not in l for l in gt.proposals(g, "en")) and any("ここでは分割しない" in l for l in gt.proposals(g, "ja")), gt.proposals(g, "en")
        # D50 / D51 without a system: the tree starts at its top nodes, the missing system is information
        g["nodes"] = {k: n for k, n in g["nodes"].items() if n["type"] in ("component", "feature", "function") and not k.startswith("pl")}
        for n in g["nodes"].values():
            if n["type"] == "component": n.pop("part_of", None)
        cur = gt.render_view(g, "current"); assert "## " in cur and "(`core`, component)" in cur and "(`routing`, feature)" in cur, cur
        assert any(b == "(graph)" and "no system node" in c for _, b, c in gt.structure_checks(g))
        print("test_graph_first: all assertions hold"); return 0
    except AssertionError as e:
        print("FAIL:", e); return 1
    finally:
        os.chdir(cwd); shutil.rmtree(tmp)

if __name__ == "__main__":
    sys.exit(main() or test_gate() or test_install() or test_structure_model() or test_run2_fixes() or test_graph_first())
