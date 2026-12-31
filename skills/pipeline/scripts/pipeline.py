#!/usr/bin/env python3
"""
Harness Pipeline — discuss → plan → plan-review → approve → implement(red/green) →
verify → commit-push → make-pr → compound 를 한 phase 씩 돌리고,
phase.json 으로 어느 stage 까지 왔는지 추적한다.

기본은 대화형: init 으로 phase 를 만들고, status 로 "지금 실행할 스킬"을 확인해
그 스킬을 세션에서 직접 실행한 뒤 advance 로 다음 stage 로 넘어간다.
--headless(run)는 각 stage 를 claude -p 로 자동 실행한다. (docs/ARCHITECTURE.md 참고)

Usage:
    python3 pipeline.py init <phase-name>
    python3 pipeline.py status [phase]
    python3 pipeline.py advance [phase] [--summary "..."]
    python3 pipeline.py run [phase]      # headless: 남은 stage 자동 실행
    python3 pipeline.py block [phase] --reason "..."   # 사람 개입 대기로 표시
    python3 pipeline.py unblock [phase]  # blocked/error → pending
    python3 pipeline.py done <phase>     # worktree 제거 + 브랜치 정리 (compound 미수행이면 거부)
    python3 pipeline.py selftest
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path


def _git_root() -> Path:
    """ROOT 는 스크립트 위치가 아니라 cwd 기준 git root. plugin 설치 시 스크립트는
    ~/.claude/plugins/ 캐시에 있으므로, phase 는 '지금 작업 중인 레포'에 속해야 한다.
    worktree 안에서 실행하면 worktree root 가 잡혀 기존 동작이 유지된다.

    git 밖이면 죽는다(fail-closed). cwd 로 폴백하면 에이전트가 다른 디렉토리에 있거나
    서브에이전트 cwd 가 다를 때 조용히 엉뚱한 곳에 phases/ 를 만든다.
    모듈 로드 시점에 평가되므로 selftest·--help 도 git repo 안에서만 돈다 — 의도된 비용."""
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("ERROR: git repo 밖에서 실행됐어요 — phase 위치를 결정할 수 없어요.\n"
                 "  대상 레포 안에서 실행하세요.")
    return Path(r.stdout.strip())


ROOT = _git_root()
PHASES = ROOT / "phases"
KST = timezone(timedelta(hours=9))

# stage 이름 → 실행할 action. "/"로 시작하면 스킬(대화형/claude -p), 아니면 셸 명령.
# discuss/approve 는 INTERACTIVE_STAGES — 스킬도 명령도 아닌 대화형 stage.
# implement/verify 는 OMC(/ultrawork·/verify) 하드 의존 (ADR-004).
# 스킬 stage 를 추가/변경하면 pipeline SKILL.md §0-1 의 사전 점검 표도 함께 갱신한다.
STAGES = [
    ("discuss", "이슈·요구사항을 사용자와 자유 대화로 논의"),
    ("plan", "/plan"),
    ("plan-review-ceo", "/plan-ceo-review"),
    ("plan-review-eng", "/plan-eng-review"),
    ("approve", "phases/<slug>/plan.md 를 사용자에게 승인받기"),
    ("implement", "/ultrawork"),
    ("verify", "/verify"),
    ("commit-push", "커밋 범위 확인 후 git commit && git push -u origin HEAD"),
    # PR 스킬은 번들하지 않는다 — 사용자가 가진 같은 역할 스킬이 우선이다 (ADR-017).
    ("make-pr", "PR 생성 — 설치된 PR 스킬 우선, 없으면 gh pr create --draft --fill"),
    ("compound", "/ce-compound"),
]

# init 때 한 번 물어보고 생략할 수 있는 선택 stage.
REVIEW_STAGES = {"plan-review-ceo", "plan-review-eng"}
COMPOUND_STAGE = "compound"  # 교훈 기록(CLAUDE.md 5장). /ce-compound 로 수동 실행이라 생략 가능.
INTERACTIVE_STAGES = {"discuss", "approve"}  # 사람과의 대화가 곧 실행 — headless 불가.

# stage 지시문. hint 는 optional 필드라 접근은 항상 s.get("hint", "") — status 출력과
# run 프롬프트에 함께 실린다. 문구의 원본은 SKILL.md §2 — 수정 시 함께 갱신.
# init 때 phase.json 에 복사되므로 진행 중 phase 에는 반영되지 않는다.
STAGE_HINTS = {
    # plan.md 는 이 대화를 모르는 run 서브세션도 읽는다 (issue #49).
    "plan": "plan.md 는 이 대화를 모르는 세션이 읽는다: 대화를 참조하지 말고 필요한 정보를 다 적기, "
            "작업 전에 읽을 파일 경로 명시, 한 번에 한 영역만, 인터페이스와 꼭 지킬 규칙까지만 정하기, "
            "완료 조건은 exit code 로 성공/실패가 갈리는 명령으로, 주의사항은 \"X 하지 마라. 이유: Y\" 형식.",
    "verify": "plan.md 완료 조건의 명령을 실제로 돌려 명령과 exit code 를 남기기(대화형은 advance --summary, "
              "run 은 마지막 출력이 summary 가 된다). 조건을 뒤집어 결과가 바뀌는지 역방향 확인. "
              "실패한 명령이 있으면 advance 하지 말고 block --reason 으로 멈추기.",
}

# TDD 시 implement 자리에 splice 되는 record 쌍.
TDD_PAIR = [
    {"name": "implement-red", "action": "/ultrawork",
     "hint": "RED: 실패하는 테스트만 먼저 작성하고, 올바른 이유로 실패하는지 확인. 구현 코드는 건드리지 않기."},
    {"name": "implement-green", "action": "/ultrawork",
     "hint": "GREEN: 최소 구현으로 테스트 통과. red 에서 만든 테스트를 수정해 통과시키는 것 금지."},
]


def _stamp() -> str:
    return datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%S%z")


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _write(p: Path, data: dict):
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _slug(name: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z가-힣-]+", "-", name.strip().lower())
    return re.sub(r"-+", "-", s).strip("-")


def _branch(slug: str) -> str:
    """브랜치는 입력한 이름(slug) 그대로, 항상 대문자."""
    return slug.upper()


def _run_git(*args, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd or ROOT), capture_output=True, text=True)


def _main_root() -> Path:
    """메인 체크아웃 루트. worktree 안에서도 `.git` 은 메인 쪽을 가리키므로
    done 은 여기서 git 을 실행해야 자기 worktree 를 제거할 수 있다.
    git 이 cwd 기준 상대 경로(`../.git`)를 줄 수 있어 resolve() 가 필요하다."""
    r = subprocess.run(["git", "rev-parse", "--git-common-dir"],
                       capture_output=True, text=True)
    return Path(r.stdout.strip()).resolve().parent if r.returncode == 0 else ROOT


def _base_branch(main: Path) -> str:
    """PR 의 base. origin/HEAD 가 가리키는 기본 브랜치이고, 없으면 main 으로 본다."""
    r = _run_git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=main)
    return r.stdout.strip().rsplit("/", 1)[-1] if r.returncode == 0 else "main"


def _branch_changed_files(main: Path, base: str, branch: str) -> list[str] | None:
    """base 대비 이 브랜치가 바꾼 파일. three-dot 이라 base 가 전진해도 남의 커밋이 안 섞인다
    (GUARDRAILS). base 를 못 찾으면 None — 판정 불가와 '안 바꿈'을 구별해야 한다."""
    r = _run_git("diff", "--name-only", f"origin/{base}...{branch}", cwd=main)
    return r.stdout.splitlines() if r.returncode == 0 else None


def _pr_status(main: Path, branch: str) -> tuple[str, list[str]] | None:
    """이 브랜치 PR 의 (state, PR 에 포함된 커밋 SHA 목록). 판정 불가면 None.

    로컬 git 은 squash 머지를 판정하지 못한다 — `branch -d`·`log A..B`·`cherry` 는 전부
    "미머지"라고 답한다. GitHub 은 확정적으로 알고, 머지 뒤에 붙은 커밋도 PR 목록에 없어서
    드러난다(issue #32 의 사고가 정확히 그 모양이었다).

    None 을 주는 경우가 여럿이라 호출부는 내용 비교로 폴백한다: gh 미설치·미인증,
    비-GitHub 레포, 오프라인, 그 브랜치의 PR 없음."""
    try:
        r = subprocess.run(
            ["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "1",
             "--json", "state,commits"],
            cwd=str(main), capture_output=True, text=True)
    except OSError:
        return None  # gh 미설치
    if r.returncode != 0:
        return None  # 미인증·비-GitHub·네트워크
    try:
        prs = json.loads(r.stdout)
    except json.JSONDecodeError:
        return None
    if not prs:
        return None  # PR 없음
    return prs[0].get("state", ""), [c["oid"] for c in prs[0].get("commits", [])]


def _arrived(main: Path, base: str, branch: str, path: str) -> bool:
    """이 파일의 내용이 origin/<base> 에 도착했는가. two-dot 이라 내용 비교이고,
    squash/rebase/cherry-pick/별도 PR 어느 방식으로 머지돼도 같은 답이 나온다.
    exit 128(잘못된 ref) 도 미도착으로 묶인다 — 판정 불가일 때는 막는 쪽이 안전하다."""
    return _run_git("diff", "--quiet", f"origin/{base}", branch, "--", path,
                    cwd=main).returncode == 0


def _wt_path(root: Path, slug: str, parent: str | None = None) -> Path:
    """phase 전용 worktree 경로. init 이 만들 자리를 정한다 (issue #40).

    기본은 레포 **형제** 디렉토리 — `.claude` 는 숨김이라 파일트리·Finder 에서 안 보인다.
    parent 는 부모 디렉토리이고 slug 를 뒤에 붙이므로, `--worktree-dir .claude/worktrees` 가
    구동작을 정확히 재현한다. 상대 경로는 메인 체크아웃 기준이고, 절대 경로는 pathlib 이
    알아서 처리한다(`Path("/r") / "/abs"` → `/abs`).

    done 은 이 함수를 쓰지 않는다 — 위치가 선택 가능해지면 slug 로 유도할 수 없어서
    git 에게 묻는다(_worktree_for). 그래서 둘이 갈라질 여지 자체가 없다."""
    if parent:
        return (root / parent).resolve() / slug
    return root.parent / f"{root.name}-worktrees" / slug


def _worktree_for(porcelain: str, branch: str, main: str) -> str | None:
    """`git worktree list --porcelain` 에서 이 브랜치가 체크아웃된 worktree 경로.

    경로를 slug 로 유도하지 않고 git 에게 묻는다 — 위치가 선택 가능해졌고(issue #40),
    phase.json 은 worktree 안에 있어 경로를 모르면 못 읽는다(닭-달걀). 덤으로 기존
    `.claude/worktrees/` phase 도 그대로 잡혀 마이그레이션이 필요 없다.

    레코드는 빈 줄로 구분되고 `worktree <path>` 로 시작한다:

        worktree /path/to/wt      ← split(" ", 1): 경로에 공백이 들어갈 수 있다
        HEAD <sha>
        branch refs/heads/NAME    ← 없을 수 있다(detached)
        locked / prunable         ← 뒤에 더 붙을 수 있다 (무시)

    메인 체크아웃도 목록에 포함되므로 제외한다 — 포함하면 "메인을 지우세요"라고
    안내하게 된다. 매칭은 정확 일치라 `A-B` 가 `A-B-C` 를 잡지 않는다."""
    for record in porcelain.split("\n\n"):
        lines = record.strip().splitlines()
        if not lines or not lines[0].startswith("worktree "):
            continue
        path = lines[0].split(" ", 1)[1]
        if f"branch refs/heads/{branch}" in lines and Path(path) != Path(main):
            return path
    return None


# --- 순수 상태 로직 (git/io 없음 → selftest 대상) --------------------------

def new_phase_doc(slug: str, include_review: bool = True, include_compound: bool = True,
                  include_tdd: bool = True) -> dict:
    def keep(name: str) -> bool:
        if not include_review and name in REVIEW_STAGES:
            return False
        if not include_compound and name == COMPOUND_STAGE:
            return False
        return True
    stages = []
    for n, a in STAGES:
        if not keep(n):
            continue
        if n == "implement" and include_tdd:
            # TDD: implement 자리에 red/green 을 splice — 항상 정확히 한 구현 경로만 남는다.
            stages.extend({**s, "status": "pending"} for s in TDD_PAIR)
        else:
            rec = {"name": n, "action": a, "status": "pending"}
            if n in STAGE_HINTS:
                rec["hint"] = STAGE_HINTS[n]
            stages.append(rec)
    return {
        "phase": slug,
        "branch": _branch(slug),
        "created_at": _stamp(),
        "cursor": 0,
        "stages": stages,
    }


def mark_advance(doc: dict, summary: str | None = None) -> dict:
    i = doc["cursor"]
    if i >= len(doc["stages"]):
        return doc
    stage = doc["stages"][i]
    stage["status"] = "completed"
    stage["completed_at"] = _stamp()
    stage.pop("reason", None); stage.pop("marked_at", None)
    if summary:
        stage["summary"] = summary
    doc["cursor"] = i + 1
    if doc["cursor"] >= len(doc["stages"]):
        doc["completed_at"] = _stamp()
    return doc


def mark_stage(doc: dict, status: str, reason: str | None = None) -> dict:
    """현재 stage 를 error(실패)·blocked(사람 개입 대기)로 표시하거나 pending 으로 되돌린다.
    둘 다 사유가 있어야 다음 사람이 무엇을 할지 안다 — 사유 없이 표시하지 않는다 (issue #47)."""
    i = doc["cursor"]
    if i >= len(doc["stages"]):
        return doc
    s = doc["stages"][i]
    s["status"] = status
    if status == "pending":
        s.pop("reason", None); s.pop("marked_at", None)
    else:
        s["reason"] = reason
        s["marked_at"] = _stamp()
    return doc


def run_prompt(doc: dict, script: str = "pipeline.py") -> str:
    """run 이 claude -p 서브세션에 넘기는 프롬프트. 서브세션은 이 대화를 모르므로
    계획 문서 위치와 앞 stage 들의 summary 를 실어 보낸다 (issue #46).
    CLAUDE.md·GUARDRAILS 는 cwd=ROOT 라 자동 로드되므로 다시 넣지 않는다."""
    s = doc["stages"][doc["cursor"]]
    lines = [f"{s['action']} — phase '{doc['phase']}' {s['name']} 작업. {s.get('hint', '')}".rstrip(),
             f"계획 문서: phases/{doc['phase']}/plan.md",
             f"사람 개입(API 키·외부 인증·수동 설정)이 필요하면 작업을 멈추고 "
             f"`python3 {shlex.quote(script)} block {doc['phase']} --reason \"<사유>\"` 를 실행한 뒤 종료하세요."]
    done = [f"- {d['name']}: {d['summary']}" for d in doc["stages"][:doc["cursor"]] if d.get("summary")]
    if done:
        lines += ["완료된 stage 요약:", *done]
    return "\n".join(lines)


def _blocking(status_lines: list[str]) -> list[str]:
    """`git status --porcelain` 줄에서 '정리해도 되는 것'이 아닌 경로만 골라낸다.
    phases/ 는 done 이 지워도 되는 자기 산출물(CLAUDE.md §6), 나머지는 사용자 작업이다.
    비어 있지 않으면 done 은 아무것도 지우지 않고 멈춘다 — 순서를 뒤집으면
    remove 실패 시 phase 상태만 날아가고 worktree 는 남는다."""
    paths = [ln[3:] for ln in status_lines if ln.strip()]
    return [p for p in paths if not p.startswith("phases/")]


def _solution_notes(changed: list[str], docs_path: str) -> list[str]:
    """이 브랜치가 건드린 <docs>/solutions/ 파일 = compound 로 남긴 것들.
    파이프라인에 compound stage 가 없으므로(ADR-001) done 이 유일한 확인 지점이다.
    bool 이 아니라 목록인 것은 도착 확인(cmd_done)이 이 목록 위에서 돌기 때문 —
    경로 필터를 여기 한 곳에만 두려고 git 쪽엔 pathspec 을 주지 않는다."""
    prefix = f"{docs_path.strip('/')}/solutions/"
    return [p for p in changed if p.startswith(prefix)]


# --- 경로/조회 -------------------------------------------------------------

def _phase_file(slug: str) -> Path:
    return PHASES / slug / "phase.json"


def _resolve(arg: str | None) -> Path:
    """인자로 받은 phase, 없으면 진행 중(cursor<총) phase 하나를 찾는다."""
    if arg:
        f = _phase_file(_slug(arg))
        if not f.exists():
            sys.exit(f"ERROR: {f} 없음. 먼저 init 하세요.")
        return f
    active = [
        f for f in PHASES.glob("*/phase.json")
        if _read(f)["cursor"] < len(_read(f)["stages"])
    ]
    if not active:
        sys.exit("진행 중인 phase 가 없어요. `pipeline.py init <name>` 으로 시작하세요.")
    if len(active) > 1:
        names = ", ".join(f.parent.name for f in active)
        sys.exit(f"진행 중 phase 가 여러 개예요 ({names}). 인자로 하나 지정하세요.")
    return active[0]


def _show_next(doc: dict):
    i = doc["cursor"]
    if i >= len(doc["stages"]):
        print(f"  ✓ '{doc['phase']}' 모든 stage 완료. 새 phase 는 `init`.")
        return
    s = doc["stages"][i]
    if s["name"] in INTERACTIVE_STAGES:
        kind = "대화형"
    else:
        kind = "스킬" if s["action"].startswith("/") else "명령"
    print(f"  ▶ [{i + 1}/{len(doc['stages'])}] {s['name']} — {kind}: {s['action']}")
    if s.get("hint", ""):
        print(f"    {s['hint']}")
    if s["status"] == "blocked":
        print(f"    ⏸ blocked: {s.get('reason')} — 해결 후 `pipeline.py unblock`.")
    elif s["status"] == "error":
        print(f"    ✗ error: {s.get('reason')} — 고친 뒤 다시 실행(run 이면 재실행).")
    if s["name"] in INTERACTIVE_STAGES:
        print(f"    대화형: 이 세션에서 사용자와 진행 후 `pipeline.py advance` 로 넘어가세요.")
    elif s["action"].startswith("/"):
        print(f"    대화형: 이 스킬을 실행 후 `pipeline.py advance` 로 넘어가세요.")
    elif s["name"] == "commit-push":
        # 변경분을 통째로 커밋하지 않는다 — 범위를 먼저 확인받는다 (issue #9).
        print(f"    먼저 `git status --short` / `git diff --stat` 요약과 제안 메시지를 보여주고 확인받기:")
        print(f"      이대로 전체 커밋 / 일부만 커밋 / 직전 커밋에 합치기(amend) / 건너뛰기")
        # 메시지는 임의가 아니라 Conventional Commits 규칙. git-master 위임이 제일 편함.
        print(f"    메시지 규칙: feat({doc['phase']}): <뭐 했는지>  (git-master/ce-commit 위임 권장)")
        print(f"    실행 후 `pipeline.py advance`.")
    else:
        print(f"    실행: {s['action']}  → 통과하면 `pipeline.py advance`.")


# --- 서브커맨드 ------------------------------------------------------------

def _ask_review(no_review: bool) -> bool:
    """plan-review stage 를 포함할지 한 번만 물어본다.
    --no-review 면 안 물어보고 생략. 비대화형(headless)이면 기본 포함."""
    if no_review:
        return False
    if not sys.stdin.isatty():
        return True
    ans = input("  plan review(CEO/Eng) stage 를 실행할까요? [Y/n] ").strip().lower()
    return ans not in ("n", "no")


def cmd_init(name: str, no_review: bool = False, no_worktree: bool = False,
             no_compound: bool = False, no_tdd: bool = False,
             worktree_dir: str | None = None):
    """phase 전용 worktree(기본: ../<repo>-worktrees/<slug>)를 만들고 phase.json 을 심는다.
    메인 체크아웃 브랜치는 건드리지 않아 phase 를 병렬로 돌릴 수 있다.
    --no-worktree 면 현재 체크아웃에서 바로 진행하고,
    --worktree-dir <부모> 면 그 아래에 <slug> 로 만든다."""
    slug = _slug(name)
    branch = _branch(slug)
    # 기준은 ROOT 가 아니라 메인 체크아웃 — worktree 안에서 init 해도 중첩되지 않는다.
    wt = None if no_worktree else _wt_path(_main_root(), slug, worktree_dir)
    f = _phase_file(slug) if wt is None else wt / "phases" / slug / "phase.json"
    if f.exists():
        sys.exit(f"ERROR: {f} 이미 있음.")
    include_review = _ask_review(no_review)
    if wt is not None and not wt.exists():
        exists = _run_git("rev-parse", "--verify", branch).returncode == 0
        r = _run_git("worktree", "add", str(wt), *([branch] if exists else ["-b", branch]))
        if r.returncode != 0:
            sys.exit(f"ERROR: worktree '{wt}' 생성 실패: {r.stderr.strip()}")
    f.parent.mkdir(parents=True, exist_ok=True)
    _write(f, new_phase_doc(slug, include_review, not no_compound, not no_tdd))
    if not include_review:
        print("  (plan review 생략)")
    if no_compound:
        print("  (compound stage 생략 — /ce-compound 는 수동)")
    if no_tdd:
        print("  (TDD 생략 — implement 단일 stage)")
    if wt is None:
        print(f"  Phase '{slug}' 시작 (현재 체크아웃, branch 유지)")
    else:
        print(f"  Phase '{slug}' 시작 (worktree: {wt}, branch: {branch})")
        print(f"  이후 명령은 worktree 안에서 실행하세요: cd {wt}")
    _show_next(_read(f))


def cmd_status(arg):
    _show_next(_read(_resolve(arg)))


def cmd_advance(arg, summary):
    f = _resolve(arg)
    doc = mark_advance(_read(f), summary)
    _write(f, doc)
    _show_next(doc)


def cmd_mark(arg, status, reason=None):
    f = _resolve(arg)
    doc = _read(f)
    if doc["cursor"] >= len(doc["stages"]):
        sys.exit(f"  '{doc['phase']}' 는 모든 stage 가 끝나 표시할 stage 가 없어요.")
    doc = mark_stage(doc, status, reason)
    _write(f, doc)
    _show_next(doc)


def cmd_done(name: str, force: bool = False):
    """phase 가 정리해도 되는 상태인지 확인하고, 정리 **명령을 안내**한다.

    직접 지우지 않는다 (issue #40). worktree 를 안 쓰는 phase 도 있고, `git branch -d` 는
    squash 머지에서 정상 상황에도 실패한다 — 실패할 명령을 대신 돌리는 대신 사람에게 넘기면
    그 분기들이 전부 없어지고, git 이 실패 이유를 스스로 설명한다.

    완료된 phase 는 _resolve 가 못 찾으므로(cursor == 총 stage 수) 이름을 반드시 받는다."""
    slug = _slug(name)
    branch = _branch(slug)
    main = _main_root()
    base = _base_branch(main)  # 게이트와 마지막 안내가 모두 쓴다 (--force 여도 필요)

    # compound 게이트 — 지우기 전에, 아무것도 지우기 전에 확인한다.
    # 묻는 것은 "건드렸는가"가 아니라 "교훈이 origin/<base> 에 도착했는가"다 (issue #32).
    if not force:
        # 로컬 origin/<base> 가 낡으면 도착한 노트를 미도착으로 오판한다. 실패는 무시 —
        # 오프라인이면 있는 ref 로 판정하고, 막는 쪽으로 틀리므로 안전하다.
        # 타임아웃은 걸지 않는다: macOS 기본에 timeout(1) 이 없어 portable 하지 않다.
        _run_git("fetch", "--quiet", "origin", base, cwd=main)
        changed = _branch_changed_files(main, base, branch)
        if changed is None:
            print(f"  경고: base 를 못 찾아 compound 여부를 확인하지 못했어요 ({branch}).")
        else:
            notes = _solution_notes(changed, os.environ.get("HARNESS_DOCS_PATH", "docs"))
            if not notes:
                sys.exit(f"ERROR: compound 미수행 — '{slug}' 는 아무것도 남기지 못해요.\n"
                         "  이 브랜치가 <docs>/solutions/ 를 하나도 건드리지 않았어요.\n"
                         "  /ce-compound 로 교훈을 남긴 뒤 다시 실행하거나,\n"
                         "  남길 게 정말 없으면 --force 로 건너뛰세요.")
            # 도착 판정 — PR 을 볼 수 있으면 그게 정확하다. 못 보면 내용 비교로 폴백한다.
            pr = _pr_status(main, branch)
            if pr is not None:
                state, oids = pr
                tip = _run_git("rev-parse", branch, cwd=main).stdout.strip()
                if state != "MERGED":
                    sys.exit(f"ERROR: PR 이 아직 머지되지 않았어요 (state={state}) — "
                             f"'{slug}' 를 지우면 작업이 사라져요.\n"
                             "  PR 을 머지한 뒤 다시 실행하거나, 정말 버려도 되면 --force 로 건너뛰세요.")
                if tip and tip not in oids:
                    sys.exit(f"ERROR: PR 머지 뒤에 붙은 커밋이 있어요 — '{slug}' 를 지우면 사라져요.\n"
                             f"  로컬 tip {tip[:7]} 이 PR 커밋 목록에 없어요:\n"
                             f"    git log --oneline {oids[-1][:7] if oids else base}..{branch}\n"
                             "  새 PR 로 올려 머지한 뒤 다시 실행하거나, 정말 버려도 되면 --force 로 건너뛰세요.")
            elif not any(_arrived(main, base, branch, p) for p in notes):
                sys.exit(f"ERROR: 교훈이 origin/{base} 에 없어요 — '{slug}' 를 지우면 사라져요.\n"
                         "  남긴 노트: " + ", ".join(notes) + "\n"
                         "  커밋만 하고 push·머지가 안 됐어요. push 한 뒤 PR 을 머지하고 다시 실행하거나,\n"
                         "  정말 버려도 되면 --force 로 건너뛰세요.")

    # 경로는 유도하지 않고 git 에게 묻는다 — 위치가 선택 가능해졌기 때문(issue #40).
    wt = _worktree_for(
        _run_git("worktree", "list", "--porcelain", cwd=main).stdout, branch, str(main))

    if wt is not None and Path(wt).exists():
        # 커밋 안 된 작업이 있으면 정리를 권하지 않는다 — 안내를 따르면 사라질 것들이다.
        blocking = _blocking(_run_git("status", "--porcelain", cwd=Path(wt)).stdout.splitlines())
        if blocking:
            sys.exit("ERROR: 정리 안 된 변경이 있어요 (정리하기 전에 처리하세요):\n  "
                     + "\n  ".join(blocking))

    print(f"  '{slug}' 는 정리해도 돼요. 아래를 직접 실행하세요:")
    if wt is not None and Path(wt).exists():
        print(f"    git worktree remove {wt}")
    else:
        # 조회 실패와 "worktree 없음"을 구분하지 않는다 — 지우는 게 없어 구분에 걸린 게 없다.
        print(f"    (worktree 경로를 못 찾았어요 — `git worktree list` 로 확인하세요)")
    # `-d` 는 도달 가능성으로 판정하므로 squash 머지면 다 머지됐어도 거부한다. 그래도 -D 를
    # 권하지 않는다 — 확인 없이 지우는 게 issue #32 의 실제 피해 경로였다.
    print(f"    git branch -d {branch}")
    print(f"  `-d` 가 미머지라고 거부하면 squash 머지라서 정상일 수 있어요.")
    print(f"  내용을 확인하기 전엔 -D 로 지우지 마세요: git diff origin/{base} {branch}")


def cmd_run(arg):
    """headless: 남은 stage 를 claude -p / 셸로 자동 실행. 실패하면 그 자리에서 멈춘다."""
    f = _resolve(arg)
    doc = _read(f)
    while doc["cursor"] < len(doc["stages"]):
        s = doc["stages"][doc["cursor"]]
        name, action = s["name"], s["action"]
        if s["status"] == "blocked":
            sys.exit(f"  ⏸ '{name}' blocked: {s.get('reason')}\n    해결 후 `pipeline.py unblock` → 다시 run.")
        if name in INTERACTIVE_STAGES:
            # 대화형 stage(discuss/approve)는 사람과의 대화가 곧 실행 — headless 불가.
            sys.exit(f"  ⏸ '{name}' 은 대화형 stage 예요. 대화형 세션에서 진행 후 advance 하세요.")
        if not action.startswith("/") or name == "make-pr":
            # 명령 stage(commit-push 등)는 메시지·판단이 필요해 headless 자동화 대상이 아님.
            # make-pr 은 이름으로도 막는다 — ADR-017 이전 phase.json 은 action 이 아직 "/make-pr" 이다.
            sys.exit(f"  ⏸ '{name}' 은 명령 stage 예요. 직접 실행 후 advance:\n    {action}")
        print(f"  ▶ {name}: {action}")
        try:
            r = subprocess.run(
                ["claude", "-p", "--dangerously-skip-permissions",
                 run_prompt(doc, str(Path(sys.argv[0]).resolve()))],
                cwd=str(ROOT), capture_output=True, text=True, timeout=1800,
            )
        except subprocess.TimeoutExpired:
            r = subprocess.CompletedProcess([], 124, "", "timeout 1800s")
        (f.parent / f"stage-{name}-output.json").write_text(
            json.dumps({"stage": name, "exitCode": r.returncode,
                        "stdout": r.stdout, "stderr": r.stderr},
                       indent=2, ensure_ascii=False), encoding="utf-8")
        fresh = _read(f)  # 서브세션이 `block` 을 불렀을 수 있다 — 그 기록을 덮어쓰지 않는다.
        if fresh["cursor"] < len(fresh["stages"]) and fresh["stages"][fresh["cursor"]]["status"] == "blocked":
            sys.exit(f"  ⏸ '{name}' blocked: {fresh['stages'][fresh['cursor']].get('reason')}\n"
                     f"    해결 후 `pipeline.py unblock` → 다시 run.")
        if r.returncode != 0:
            tail = (r.stderr or r.stdout).strip()[-300:] or f"exit {r.returncode}"
            _write(f, mark_stage(doc, "error", tail))
            sys.exit(f"  ✗ '{name}' 실패 (code {r.returncode}). 고친 뒤 다시 run.\n"
                     f"    로그: {f.parent / f'stage-{name}-output.json'}")
        if fresh["cursor"] > doc["cursor"]:
            doc = fresh  # 서브세션이 스스로 advance 했다 — 그 summary 를 덮어쓰지 않는다.
        else:
            # 서브세션의 마지막 출력을 summary 로 남긴다 — verify 의 명령·exit code 기록이 여기 남는다 (#49).
            doc = mark_advance(fresh, summary=r.stdout.strip()[-1000:] or None)
            _write(f, doc)
        print(f"  ✓ {name}")
        if name == "implement-red":
            # RED 의 성공 조건(올바른 이유로 실패하는 테스트)은 exit code 로 판정 불가 —
            # 사람이 확인한 뒤 다시 run 으로 이어간다.
            sys.exit("  ⏸ RED 완료 — 테스트가 올바른 이유로 실패하는지 확인 후 다시 run 하세요.")
    print(f"  ✓ '{doc['phase']}' 완료.")


def selftest():
    import io
    from contextlib import redirect_stdout

    doc = new_phase_doc("데모-phase")
    assert doc["branch"] == "데모-PHASE"
    assert doc["cursor"] == 0
    # 기본 doc: TDD on — implement 가 red/green 으로 splice 되어 11개.
    assert [s["name"] for s in doc["stages"]] == [
        "discuss", "plan", "plan-review-ceo", "plan-review-eng", "approve",
        "implement-red", "implement-green", "verify", "commit-push", "make-pr",
        "compound",
    ]
    red, green = doc["stages"][5], doc["stages"][6]
    assert red["action"] == "/ultrawork" and green["action"] == "/ultrawork"
    assert red.get("hint") and green.get("hint")
    assert doc["stages"][0].get("hint", "") == ""  # hint 는 optional
    # plan/verify hint — plan.md 자기완결 규칙과 완료 조건 실행 (issue #49).
    by = {s["name"]: s for s in doc["stages"]}
    assert "exit code" in by["plan"]["hint"] and "대화를 참조하지" in by["plan"]["hint"]
    assert "exit code" in by["verify"]["hint"]
    assert by["plan"]["action"] == "/plan"  # action 은 그대로
    for i in range(len(doc["stages"])):
        assert doc["cursor"] == i
        mark_advance(doc, summary=f"s{i}")
    assert doc["cursor"] == len(doc["stages"])
    assert "completed_at" in doc
    assert all(s["status"] == "completed" for s in doc["stages"])
    mark_advance(doc)  # 끝난 뒤 advance 는 no-op
    assert doc["cursor"] == len(doc["stages"])
    no_tdd = new_phase_doc("데모", include_tdd=False)
    names = [s["name"] for s in no_tdd["stages"]]
    assert len(names) == 10 and "implement" in names
    assert "implement-red" not in names and "implement-green" not in names
    no_rev = new_phase_doc("데모", include_review=False)
    assert len(no_rev["stages"]) == 9
    assert not any(s["name"] in REVIEW_STAGES for s in no_rev["stages"])
    no_comp = new_phase_doc("데모", include_compound=False)
    assert len(no_comp["stages"]) == 10
    assert not any(s["name"] == COMPOUND_STAGE for s in no_comp["stages"])
    # 인자 배선 조합 — positional swap 을 잡는다.
    all_off = new_phase_doc("데모", include_review=False, include_compound=False,
                            include_tdd=False)
    assert [s["name"] for s in all_off["stages"]] == [
        "discuss", "plan", "approve", "implement", "verify", "commit-push", "make-pr",
    ]
    # _show_next 출력: 대화형 안내(discuss)와 red hint.
    fresh = new_phase_doc("데모")
    buf = io.StringIO()
    with redirect_stdout(buf):
        _show_next(fresh)
    assert "대화형" in buf.getvalue()
    fresh["cursor"] = 5  # implement-red
    buf = io.StringIO()
    with redirect_stdout(buf):
        _show_next(fresh)
    assert "RED" in buf.getvalue()
    fresh["cursor"] = [s["name"] for s in fresh["stages"]].index("commit-push")
    buf = io.StringIO()
    with redirect_stdout(buf):
        _show_next(fresh)
    assert "일부만 커밋" in buf.getvalue()  # 통째 커밋 대신 범위를 물어본다
    # run_prompt — 서브세션이 계획 위치와 앞 stage summary 를 받는다 (issue #46).
    rp = new_phase_doc("데모")
    rp["cursor"] = 5  # implement-red
    rp["stages"][0]["summary"] = "요구사항 합의"
    p = run_prompt(rp)
    assert "phases/데모/plan.md" in p and "- discuss: 요구사항 합의" in p and "RED" in p
    assert "- plan:" not in p  # summary 없는 stage 는 싣지 않는다
    rp["cursor"] = 1  # plan — 서브세션 프롬프트에도 작성 규칙이 실린다
    assert "대화를 참조하지" in run_prompt(rp)
    rp["stages"][0].pop("summary")
    assert "완료된 stage 요약" not in run_prompt(rp)
    # mark_stage — error/blocked 는 사유와 함께 남고, unblock·advance 가 지운다 (issue #47).
    ms = new_phase_doc("데모")
    mark_stage(ms, "blocked", "API 키 필요")
    st = ms["stages"][0]
    assert st["status"] == "blocked" and st["reason"] == "API 키 필요" and "marked_at" in st
    buf = io.StringIO()
    with redirect_stdout(buf):
        _show_next(ms)
    assert "blocked: API 키 필요" in buf.getvalue()
    mark_stage(ms, "pending")
    assert st["status"] == "pending" and "reason" not in st and "marked_at" not in st
    mark_stage(ms, "error", "exit 1")
    mark_advance(ms)
    assert st["status"] == "completed" and "reason" not in st
    assert "python3 /x/pipeline.py block 데모 --reason" in run_prompt(ms, "/x/pipeline.py")
    assert "'/x y/pipeline.py' block" in run_prompt(ms, "/x y/pipeline.py")  # 공백 경로는 쿼팅
    assert _slug("Share Fortune!!") == "share-fortune"
    # worktree 경로 규칙 (issue #40) — 기본은 레포 형제 디렉토리.
    assert _wt_path(Path("/p/r"), "a-b") == Path("/p/r-worktrees/a-b")
    # --worktree-dir 은 부모를 받고 slug 를 뒤에 붙인다 → 구동작을 정확히 재현할 수 있다.
    assert _wt_path(Path("/p/r"), "a-b", ".claude/worktrees") == Path("/p/r/.claude/worktrees/a-b")
    assert _wt_path(Path("/p/r"), "a-b", "worktrees") == Path("/p/r/worktrees/a-b")
    # 절대 경로는 pathlib 이 알아서 처리하고, 상대 경로의 .. 는 resolve 가 정규화한다.
    # 실재하지 않는 경로를 쓴다 — resolve() 는 심볼릭 링크도 풀어서 macOS 의 /tmp 는
    # /private/tmp 가 된다(실측). 있는 경로를 쓰면 이 케이스가 플랫폼마다 갈린다.
    assert _wt_path(Path("/p/r"), "a-b", "/nonexistent-abs/wt") == Path("/nonexistent-abs/wt/a-b")
    assert _wt_path(Path("/p/r"), "a-b", "../elsewhere") == Path("/p/elsewhere/a-b")

    # done 의 worktree 조회 — 경로를 유도하지 않고 git 출력에서 찾는다 (issue #40).
    _PC = (
        "worktree /main\nHEAD abc\nbranch refs/heads/main\n\n"
        "worktree /wt/a-b\nHEAD abc\nbranch refs/heads/A-B\n\n"
        "worktree /wt/detached\nHEAD abc\ndetached\n\n"
        "worktree /wt/a-b-c\nHEAD abc\nbranch refs/heads/A-B-C\n"
    )
    assert _worktree_for(_PC, "A-B", "/main") == "/wt/a-b"
    assert _worktree_for(_PC, "NOPE", "/main") is None
    # prefix 충돌: A-B 가 A-B-C 를 잡으면 엉뚱한 worktree 를 지우라고 안내한다.
    assert _worktree_for(_PC, "A-B-C", "/main") == "/wt/a-b-c"
    # 메인 체크아웃은 제외 — 포함하면 "메인을 지우세요"라고 안내하게 된다.
    assert _worktree_for(_PC, "main", "/main") is None
    assert _worktree_for("", "A-B", "/main") is None
    # 경로에 공백이 들어갈 수 있다 → split(" ", 1) 이라야 안 잘린다.
    assert _worktree_for(
        "worktree /wt/my repo\nHEAD abc\nbranch refs/heads/A-B\n", "A-B", "/main"
    ) == "/wt/my repo"
    # locked/prunable 은 branch 뒤에 줄이 더 붙는다 — 무시하고 그대로 찾아야 한다.
    assert _worktree_for(
        "worktree /wt/l\nHEAD abc\nbranch refs/heads/A-B\nlocked\n", "A-B", "/main"
    ) == "/wt/l"
    # 정리 가능 여부 판정: phases/ 만이면 진행, 그 외가 섞이면 그것만 막는다.
    assert _blocking(["?? phases/", "?? phases/x/plan.md"]) == []
    assert _blocking([]) == []
    assert _blocking(["?? phases/x/", " M skills/pipeline/SKILL.md", "?? note.txt"]) == [
        "skills/pipeline/SKILL.md", "note.txt",
    ]
    # compound 게이트 1단(귀속): 이 브랜치가 건드린 <docs>/solutions/ 파일.
    # bool 이 아니라 목록을 돌려줘야 2단(도착 확인)이 그 위에서 돈다 — 필터가 한 곳뿐이다.
    assert _solution_notes(["docs/solutions/foo.md"], "docs") == ["docs/solutions/foo.md"]
    assert _solution_notes(["src/a.py", "docs/solutions/GUARDRAILS.md"], "docs") == [
        "docs/solutions/GUARDRAILS.md",
    ]
    assert _solution_notes(["src/a.py", "docs/ADR.md"], "docs") == []
    assert _solution_notes([], "docs") == []
    # 여러 장을 남긴 경우 전부 — 하나라도 도착하면 통과시키려면 목록이 온전해야 한다.
    assert _solution_notes(["docs/solutions/GUARDRAILS.md", "docs/solutions/a.md"], "docs") == [
        "docs/solutions/GUARDRAILS.md", "docs/solutions/a.md",
    ]
    # docs 경로가 다른 레포도 판정된다 (HARNESS_DOCS_PATH).
    assert _solution_notes(["documentation/solutions/x.md"], "documentation") == [
        "documentation/solutions/x.md",
    ]
    assert _solution_notes(["docs/solutions/x.md"], "documentation") == []
    # 앞뒤 슬래시가 붙어 와도 같은 결과 — env 값을 그대로 받기 때문.
    assert _solution_notes(["docs/solutions/x.md"], "/docs/") == ["docs/solutions/x.md"]
    # solutions 로 시작만 하는 남의 경로를 compound 로 오인하지 않는다.
    assert _solution_notes(["docs/solutions-old/x.md"], "docs") == []
    print("selftest OK")


def main():
    ap = argparse.ArgumentParser(description="Harness Pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("name")
    p.add_argument("--no-review", action="store_true", help="plan-review(ceo/eng) stage 생략(안 물어봄)")
    # 위치를 고르는 두 플래그는 서로 배타적 — argparse 가 처리한다.
    g = p.add_mutually_exclusive_group()
    g.add_argument("--no-worktree", action="store_true", help="worktree 없이 현재 체크아웃에서 진행")
    g.add_argument("--worktree-dir", metavar="부모경로",
                   help="worktree 를 만들 부모 디렉토리 (기본: ../<repo>-worktrees). "
                        "<slug> 이 뒤에 붙고, 상대 경로는 메인 체크아웃 기준")
    p.add_argument("--no-compound", action="store_true", help="compound stage 생략(/ce-compound 는 수동)")
    p.add_argument("--no-tdd", action="store_true", help="TDD(red/green) 대신 단일 implement stage")
    p = sub.add_parser("status"); p.add_argument("phase", nargs="?")
    p = sub.add_parser("advance"); p.add_argument("phase", nargs="?"); p.add_argument("--summary")
    p = sub.add_parser("run"); p.add_argument("phase", nargs="?")
    p = sub.add_parser("block", help="현재 stage 를 사람 개입 대기로 표시")
    p.add_argument("phase", nargs="?"); p.add_argument("--reason", required=True)
    p = sub.add_parser("unblock", help="blocked/error stage 를 pending 으로 되돌림")
    p.add_argument("phase", nargs="?")
    p = sub.add_parser("done"); p.add_argument("phase")
    p.add_argument("--force", action="store_true", help="compound 미수행이어도 정리 강행")
    sub.add_parser("selftest")
    a = ap.parse_args()

    if a.cmd == "init":
        cmd_init(a.name, a.no_review, a.no_worktree, a.no_compound, a.no_tdd, a.worktree_dir)
    elif a.cmd == "status":
        cmd_status(a.phase)
    elif a.cmd == "advance":
        cmd_advance(a.phase, a.summary)
    elif a.cmd == "run":
        cmd_run(a.phase)
    elif a.cmd == "block":
        cmd_mark(a.phase, "blocked", a.reason)
    elif a.cmd == "unblock":
        cmd_mark(a.phase, "pending")
    elif a.cmd == "done":
        cmd_done(a.phase, a.force)
    elif a.cmd == "selftest":
        selftest()


if __name__ == "__main__":
    main()
