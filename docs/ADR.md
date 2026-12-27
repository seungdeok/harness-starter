# Architecture Decision Records

## 철학

harness 는 **남의 레포에서 도는 plugin** 이다. 대상의 언어도 툴체인도 모르는 게 기본값이라는
제약이 여기 있는 결정 대부분을 설명한다.

- **강제는 도구가 아니라 규범으로.** lefthook·CI·훅은 대상 레포에 런타임 의존을 만든다.
  지킬 규칙은 `CLAUDE.md` 와 `GUARDRAILS.md` 에 적고, 기계적 검증이 없다는 비용을
  그때마다 명시한다 ([ADR-005](#adr-005)·[007](#adr-007)·[013](#adr-013)).
  **후속**: 이 원칙의 근거는 "대상 레포에 런타임 의존"이었다. **plugin 자신의 훅**은 plugin 캐시에
  살아 대상 레포에 아무것도 남기지 않으므로 그 근거에 걸리지 않는다 — 실행 직전에 막아야 하는
  파괴적 git 명령·파이프 검증은 plugin 훅으로 강제한다 ([ADR-016](#adr-016)).
- **이미 있는 것을 재구현하지 않는다.** 에이전트가 컨텍스트로 가진 정보, git·gh 가 이미 아는
  사실을 코드로 다시 추측하지 않는다 ([ADR-007](#adr-007)·[012](#adr-012)).
- **degrade 는 깔끔하게.** 전제가 없으면 기능을 반쯤 하지 말고 그 경로를 통째로 닫고 대안을
  안내한다 ([ADR-008](#adr-008) 의 hex fail-closed).

각 항목은 **결정 / 이유 / 트레이드오프** 로 적고, 뒤집힌 결정은 지우지 않고 `**후속**` 을 붙인다 —
원본을 남겨야 판단의 전제가 무엇이었는지 읽을 수 있다.

## 목차
- [ADR-001](#adr-001) — 파이프라인 phase 규칙 — 브랜치 이름과 compound 분리
- [ADR-002](#adr-002) — 레포 자체를 Claude Code plugin(`harness`)으로 패키징
- [ADR-003](#adr-003) — harness 설정 저장소를 `.claude/harness.json` → `.claude/settings.local.json` 의 `env.HARNESS_*` 로 이전
- [ADR-004](#adr-004) — pipeline stage 재구성 — TDD splice·human gate·resume 전용 run (issue #7)
- [ADR-005](#adr-005) — `phases/` 를 커밋 대상에서 제외하고 gitignore 규칙도 두지 않는다 (issue #11)
- [ADR-006](#adr-006) — make-pr·make-issue 는 레포 템플릿을 읽고, 없을 때만 스킬 내장 형식으로 fallback (issue #12)
- [ADR-007](#adr-007) — 하드 의존 스킬 점검은 코드가 아니라 스킬 지침으로, init 이전에 한다 (issue #13)
- [ADR-008](#adr-008) — 프로젝트 scope 로 복사한 `pipeline.py` 는 출처 헤더를 달고, 출처를 모르면 복사하지 않는다 (issue #16)
- [ADR-009](#adr-009) — v0 범위 재정의 — 무커밋을 폐기하고, 축적은 docs=규범 / wiki=사실 로 나누며, compound 는 `done` 이 강제한다
- [ADR-010](#adr-010) — 배포 관리 3건 — 수동 CHANGELOG·license 명시·매니페스트 검증의 paths 격리 (issue #24)
- [ADR-011](#adr-011) — 지식 저장소를 `docs/` 로 단일화하고 `.omc/` 는 전부 무시한다 (PR #31)
- [ADR-012](#adr-012) — compound 게이트는 "건드렸는가"가 아니라 "`origin/<base>` 에 도착했는가"를 묻는다 (issue #32)
- [ADR-013](#adr-013) — setup 재실행의 확인은 사전 스캔 한 곳에서만 받고, 판정할 수 없으면 `판정불가` 로 적는다 (issue #34)
- [ADR-014](#adr-014) — `CLAUDE.md` 템플릿을 가이드라인/문서참조 두 조각으로 쪼개고, 조각별 scope 를 허용하되 조합은 2개만 둔다 (issue #38)
- [ADR-015](#adr-015) — worktree 위치를 선택 가능하게 하고, `done` 은 지우는 대신 정리 명령을 안내한다 (issue #40)
- [ADR-016](#adr-016) — 파괴적 git 명령·파이프 검증·`git add -A` 는 plugin 의 PreToolUse 훅으로 강제한다
- [ADR-017](#adr-017) — PR·이슈 생성 스킬을 번들하지 않고, `make-pr` stage 는 사용자의 PR 스킬을 우선한다

---

<a id="adr-001"></a>
### ADR-001: 파이프라인 phase 규칙 — 브랜치 이름과 compound 분리
**결정**: `/pipeline` 파이프라인에서 phase 브랜치는 입력한 이름(slug)을 대문자로 한 `<SLUG>`(예: `SHARE-FORTUNE`, `feat-` 접두어 없음)로 만든다. compound(교훈 기록, CLAUDE.md 5장)는 파이프라인 stage 에서 빼고 `/ce-compound` 로 수동 실행한다.
**이유**: 브랜치는 phase 이름과 1:1로 눈에 띄게 대응시키는 편이 추적이 쉽다. compound 는 사람이 회고를 판단해야 하는 단계라 자동화 stage 로 묶으면 형식적 기록만 남는다.
**트레이드오프**: compound 를 파이프라인 밖에 두면 빼먹을 수 있다 → make-pr 종료 시 `/ce-compound` 안내로 완화. 대문자 브랜치는 대소문자 구분 없는 파일시스템/툴에서 충돌 여지가 있으나 현재 워크플로우에선 문제 없음.
**후속**: "안내로 완화"는 강제가 아니었다 — `pipeline.py done` 이 compound 여부를 보지 않고 worktree 를 지웠다. ADR-009 가 `done` 에 게이트를 넣어 이 트레이드오프를 실제로 막는다.

---

<a id="adr-002"></a>
### ADR-002: 레포 자체를 Claude Code plugin(`harness`)으로 패키징
**결정**: 이 레포 루트에 `.claude-plugin/{plugin.json, marketplace.json}` 을 두어 레포 = plugin = marketplace 로 만든다. 스킬(pipeline·make-pr·make-issue)은 `skills/` 로 이동하고 `pipeline.py` 는 `skills/pipeline/scripts/` 에 번들한다. install-time 스크립팅이 없으므로 프로젝트 초기화는 `/harness:setup` 스킬이 담당한다: scope(글로벌=번들 스크립트+phases 만 / 프로젝트=pipeline.py·docs·CLAUDE.md 전부 복사)와 docs 경로를 물어 `.claude/harness.json` 에 저장하고, CLAUDE.md 는 마커(`<!-- harness:start/end -->`) append 만 한다. `plugin.json` 의 `version` 은 생략해 커밋 SHA 가 버전이 되게 한다. gstack 벤더 스킬(plan-ceo-review/plan-eng-review)은 plugin 에서 제외하고 `.claude/skills/` 에 남긴다.
**이유**: 레포 하나로 개발·배포·업데이트(`/plugin marketplace update`)가 끝난다. version 생략은 push=업데이트라 "쉬운 업데이트" 요구에 부합. CLAUDE.md append-only 는 사내 프로젝트의 기존 지침 보호. `pipeline.py` 의 ROOT 를 스크립트 위치 → cwd 기준 git root 로 바꿔 글로벌 캐시에서 실행해도 대상 레포에 phase 가 생기고 worktree 동작이 유지된다.
**트레이드오프**: 프로젝트 scope 로 복사된 `pipeline.py` 는 plugin 업데이트를 자동으로 받지 못한다 → setup 재실행으로 갱신 안내. plugin 활성화는 보안상 커밋 설정으로 공유 불가 → README 의 settings.local.json 안내로 완화(claude-plugin-config-scope.md 학습).
**후속**: `version` 생략의 대가로 "사용자가 무엇이 바뀌었는지 알 방법이 없다"는 비용이 딸려 있었으나 여기 적히지 않았다. ADR-010 이 그 비용을 명시하고 `CHANGELOG.md` 로 메꾼다 — 동시에 `version` 을 계속 생략해야 하는 이유(넣으면 ADR-008 의 hex fail-closed 가 project scope 복사를 거부)도 기록한다.

---

<a id="adr-003"></a>
### ADR-003: harness 설정 저장소를 `.claude/harness.json` → `.claude/settings.local.json` 의 `env.HARNESS_*` 로 이전
**결정**: harness 설정(`scope`, `docsPath`)을 별도 파일 `.claude/harness.json` 대신 `.claude/settings.local.json` 의 `env` 키에 `HARNESS_SCOPE`/`HARNESS_DOCS_PATH` 환경변수로 저장한다. 스킬은 환경변수를 먼저 읽고, 없으면 파일의 `env` 객체를 직접 읽는다(setup 직후 세션 재시작 전에는 env 주입이 안 되므로). setup 은 이 파일을 merge 만 하고(기존 `enabledPlugins`·다른 env 변수 보존) 덮어쓰지 않는다.
**이유**: 설정 파일을 하나로 통합(plugin 활성화와 harness 설정이 같은 파일). `env` 는 settings 스키마가 지원하는 키라 unknown-key 경고가 없고, Claude Code 가 세션 환경변수로 주입해 스킬·스크립트가 JSON 파싱 없이 읽을 수 있다.
**트레이드오프**: settings.local.json 은 gitignore 대상이라 설정이 커밋/공유되지 않는다(기존 harness.json 은 커밋 대상이었음) → 팀원 각자 `/harness:setup` 을 한 번 실행해야 한다. 일부 도구/샌드박스 환경은 이 파일 쓰기를 제한한다 → setup 실행 시 권한 프롬프트가 뜰 수 있다.

---

<a id="adr-004"></a>
### ADR-004: pipeline stage 재구성 — TDD splice·human gate·resume 전용 run (issue #7)
**결정**: pipeline stage 를 `discuss → plan → [ceo] → [eng] → approve → implement-red/green(TDD, 기본; --no-tdd 시 implement 단일) → verify → commit-push → make-pr` 로 재구성한다. red/green 은 `STAGES` 상수가 아니라 doc-build(`new_phase_doc`) 시 `implement` 자리에 splice 한다. discuss/approve 는 opt-out 없는 필수 human gate 다(계획 승인이 파이프라인의 목적이라 생략 대상이 아니다). headless `run` 은 resume 전용 헬퍼로 격하한다(discuss·approve·implement-red 직후 멈춘다). `verify` 는 `/verify` — `implement` 와 함께 oh-my-claudecode(OMC) 하드 의존이다. plan 산출물은 `phases/<slug>/plan.md` 로 커밋 대상화한다(`.gitignore` 를 `phases/*/*` + `!phases/*/plan.md` 로 재구성).
**이유**: 계획 승인 게이트·TDD·증거 기반 검증 단계 부재를 해소하면서 브랜치/worktree 병렬성을 유지한다.
**트레이드오프**: 모든 phase 에 human stop 2개(discuss/approve)가 추가된다 → 의도된 설계. `run` 자동화 범위가 축소된다 → resume 전용으로 문서화. OMC 의존을 명시화한다. CLAUDE.md §5 hook 승격 지침은 issue #7 과 무관한 사용자 요청 rider 로 별도 커밋한다.
**후속**: "plan 산출물을 `phases/<slug>/plan.md` 로 커밋 대상화한다(`.gitignore` 를 `phases/*/*` + `!phases/*/plan.md` 로 재구성)" 조항은 ADR-005 로 뒤집혔다.

---

<a id="adr-005"></a>
### ADR-005: `phases/` 를 커밋 대상에서 제외하고 gitignore 규칙도 두지 않는다 (issue #11)
**결정**: `phases/<slug>/` 하위 전체(`plan.md` 포함)를 커밋하지 않는다. 동시에 `.gitignore` 에서 phases 관련 규칙(`phases/*/*` + `!phases/*/plan.md`)을 **제거**하고, `/harness:setup` 도 대상 레포에 `phases/` 를 뿌리지 않는다(gitignore 블록은 `.claude/worktrees/` + `.claude/settings.local.json` 두 줄). 방침은 도구가 아니라 CLAUDE.md §6 규범으로 강제한다. ADR-004 의 plan.md 커밋 대상화 조항을 대체한다.
**이유**: issue #11 은 setup 이 뿌린 `phases/` 가 plan.md 추적을 막는 문제였다. git 은 디렉토리가 제외되면 하위를 `!` 로 되살릴 수 없어 두 줄 + 재포함 트릭이 필요했고, 그 규칙을 대상 레포마다 정확히 전파하는 비용이 얻는 것보다 컸다. plan.md 를 커밋 대상에서 빼면 규칙 자체가 불필요해져 문제가 증상이 아니라 원인에서 사라진다.
**트레이드오프**: `phases/` 가 `git status` 에 항상 untracked 로 뜬다 → 의도된 상태로 CLAUDE.md §6 에 명시하고, `git add .` 금지·commit-push stage 의 범위 확인 절차로 오커밋을 막는다. plan.md 가 PR diff 에 안 보여 리뷰어가 계획 문서를 볼 수 없다 → PR 본문에 계획 요약을 넣는 것으로 대체. 검토했으나 버린 안: lefthook pre-commit 차단(대상 레포에 런타임 의존 강요, 설치 보장 불가), 상태 파일을 `.git/harness/<slug>/` 로 이동(`pipeline.py` 변경이 따라와 범위 초과 — 재검토 여지 있음).
**관련 노트**: [plugin-target-repo-no-dependency.md](solutions/plugin-target-repo-no-dependency.md)

---

<a id="adr-006"></a>
### ADR-006: make-pr·make-issue 는 레포 템플릿을 읽고, 없을 때만 스킬 내장 형식으로 fallback (issue #12)
**결정**: 두 스킬이 본문을 만들기 전에 레포 템플릿을 탐색한다. PR 은 단일 파일(`.github`/`docs`/루트의 `pull_request_template.md`)과 다중 디렉토리(`.github/PULL_REQUEST_TEMPLATE/*.md`)를 모두 훑고, 이슈는 `.github/ISSUE_TEMPLATE/*.md` 와 레거시 단일 파일을 훑는다. 찾으면 헤딩 구조를 그대로 두고 내용만 채우고, 못 찾을 때만 스킬에 명시된 기본 형식을 쓴다. 이슈 템플릿은 `.md` 만 지원하고 `.yml`(Issue Forms)은 fallback 으로 보낸다. 라벨은 `gh label list` 로 존재를 확인해 있는 것만 붙이고, 없으면 조용히 생략한다(자동 생성하지 않는다). 탐색 명령은 `ls`+glob 이 아니라 `find` 로 통일한다.
**이유**: 스킬 서술("레포 템플릿 형식에 맞춰")과 실제 동작(하드코딩 본문)이 어긋나 있었다. harness 는 다른 레포에 설치되는 plugin 이라, 템플릿 구조가 다른 레포에서 조용히 틀린 본문을 만들어낸다. `gh pr create --template` 위임은 설치된 gh 2.7.0 에 없고 대화형 에디터 prefill 전용이라 비대화형 `--body` 흐름과 충돌해 탈락했다. 탐색 로직을 공유 문서로 DRY 화하는 안도 호출 지점이 2곳뿐이고 plugin 스킬이 각자 로드되어 상대 참조가 보장되지 않아 탈락했다. `find` 통일은 zsh 에서 glob 매칭 실패가 `2>/dev/null` 을 뚫고 에러를 내기 때문이다.
**트레이드오프**: `.yml` Issue Forms 를 쓰는 레포는 여전히 fallback 본문을 받는다 → 폼 파싱은 구조 변환이 필요해 범위에서 제외. 라벨을 조용히 생략하므로 의도한 라벨이 안 붙어도 사용자가 모를 수 있다 → 생성 전 최종 확인 단계에서 라벨을 함께 보여주는 것으로 완화. `gh label list --limit 100` 이라 라벨이 100개를 넘는 레포는 뒤쪽이 누락될 수 있다.
**후속**: 두 스킬은 [ADR-017](#adr-017) 로 **삭제됐다**. 템플릿을 읽는 동작도 함께 사라졌고, PR 은 사용자가 가진 PR 스킬이나 `gh pr create --fill` 로 만든다.
**관련 노트**: [skill-prose-commands.md](solutions/skill-prose-commands.md)

---

<a id="adr-007"></a>
### ADR-007: 하드 의존 스킬 점검은 코드가 아니라 스킬 지침으로, init 이전에 한다 (issue #13)
**결정**: 파이프라인의 하드 의존 스킬(OMC `/plan`·`/ultrawork`·`/verify`, gstack plan review) 가용성 점검을 `pipeline.py` 코드가 아니라 `skills/pipeline/SKILL.md` §0-1 지침으로 둔다. 판정 근거는 에이전트 컨텍스트에 이미 주어지는 "사용 가능한 스킬 목록"이며, 표에는 목록에 뜨는 식별자(OMC 는 `oh-my-claudecode:` 접두어, gstack 은 무접두어)를 그대로 적는다. 위치는 `init` **이전** — worktree·브랜치 생성 전이라야 손해가 0이다. gstack 누락 시 plan review 를 "권유"가 아니라 **질문 자체에서 제거**하고 `--no-review` 로 고정한다. `STAGES` 주석에 §0-1 동시 갱신 cross-ref 를 둔다(`TDD_PAIR` 주석 선례).
**이유**: `~/.claude/plugins/cache/**` 등을 glob 하는 코드 점검은 plugin 캐시 경로 규칙·marketplace 이름·플러그인 활성화 여부에 종속돼 오탐과 누락이 모두 난다. 에이전트는 이미 정확한 목록을 갖고 있으므로 코드 0줄이 더 정확하다. 규범을 도구 대신 문서로 강제하는 것은 ADR-005 가 세운 이 레포의 선례다. 미설치는 선호가 아니라 제약이므로 고를 수 없는 선택지를 남기지 않는다(GUARDRAILS 2026-08-01).
**트레이드오프**: 지침 준수 여부를 기계적으로 검증할 수 없다 → 인정된 비용. 표가 `STAGES` 와 갈라질 수 있다 → 주석 cross-ref 로 완화. `make-pr`(harness 자기 자신)·`compound`(파이프라인이 항상 `--no-compound`)는 표에서 의도적으로 제외했다.
**관련 노트**: [pipeline-worktree-cwd.md](solutions/pipeline-worktree-cwd.md)

---

<a id="adr-008"></a>
### ADR-008: 프로젝트 scope 로 복사한 `pipeline.py` 는 출처 헤더를 달고, 출처를 모르면 복사하지 않는다 (issue #16)
**결정**: `/harness:setup` 이 project scope 로 `pipeline.py` 를 복사할 때 shebang 바로 아래에 출처 2줄(`# harness plugin <sha> 에서 복사 (<날짜>) — 갱신: /harness:setup 재실행` + `# 직접 수정하지 마세요 — 재실행 시 덮어쓰입니다.`)을 넣는다. SHA 는 setup 스킬의 base directory 경로 `~/.claude/plugins/cache/harness/harness/<sha>/skills/setup` 에서 읽는다(캐시는 git 레포가 아니라 `git rev-parse` 불가). **그 자리가 12자리 hex 가 아니면 — 즉 plugin 으로 설치된 게 아니면 — 복사 자체를 거부**하고 plugin 설치 또는 글로벌 scope 를 안내한다. 재실행 시에는 헤더 SHA 와 번들 SHA 를 비교해 같으면 스킵, 다르거나 헤더가 없으면(구본) 확인 후 덮어쓰되, 묻기 전에 대상 파일의 uncommitted 수정 여부를 확인해 유실을 경고한다. 이 덮어쓰기를 "기존 파일을 덮어쓰지 않는다" 절대 규칙의 **유일한 명시적 예외**로 문서화한다. ADR-002 가 남긴 "복사본은 자동 갱신되지 않는다" 트레이드오프의 후속 완화다.
**이유**: 캐시에 여러 SHA 가 실제로 공존하고 그 사이 stage 구성이 바뀌었다(ADR-004). 출처가 없으면 사용자는 자기 복사본이 낡았는지 알 수 없고, ADR-002 가 약속한 "setup 재실행으로 갱신"은 절대 규칙과 충돌해 실제로 동작하지 않았다. SHA 를 못 구할 때 그럴듯한 문자열을 적는 것은 이슈가 고치려는 증상(출처를 믿을 수 없음)을 그대로 재생산하므로, 거짓 출처를 만드느니 복사하지 않는다 — 덤으로 `unknown` 상태가 없어 재실행 비교에 분기가 늘지 않는다. 헤더는 주석 2줄이라 대상 레포에 런타임 의존을 만들지 않고(GUARDRAILS), git 상태 확인도 이미 대상 레포의 전제다.
**트레이드오프**: 비-plugin 설치(로컬 clone·symlink 개발)에서는 project scope 를 못 쓴다 → 글로벌 scope 로 정상 동작하므로 degrade 는 깔끔하다. CI 는 헤더 없는 번들 원본만 검사하므로 헤더 경로를 영영 덮지 않는다 → 주석 2줄이 파이썬을 깨뜨리는지 CI 로 지키는 것은 과잉이라 판단하고, 헤더 삽입본의 `selftest` 통과·2줄 제거 시 원본과 byte-identical·`__file__` 미사용을 1회 실증으로 대신했다. 실제 미검증 리스크는 코드가 아니라 절차의 재현성이며 CI 로 잡을 수 없다. 검토했으나 버린 안: shim(복사 대신 plugin 번들 exec — project scope 의 존재 이유를 깨고 캐시 런타임 의존 발생), 사이드카 파일(복사본과 분리돼 유실), `.bak` 백업(git 이 이미 하는 일). `pipeline.py status` 가 번들 SHA 와 비교해 경고하는 안은 실행 스크립트에 글로벌 캐시 경로 의존을 만들어 제외했다(이슈도 우선순위 낮음으로 명시).
**관련 노트**: [pr-scope-two-dot-diff.md](solutions/pr-scope-two-dot-diff.md)

---

<a id="adr-009"></a>
### ADR-009: v0 범위 재정의 — 무커밋을 폐기하고, 축적은 docs=규범 / wiki=사실 로 나누며, compound 는 `done` 이 강제한다
**결정**: 외부 설계 문서("AI Native OS 구축 계획")가 제시한 v0 작업 9개 중 **2개만** 채택한다. (a) `_git_root()` 를 fail-closed 로 — git 밖이면 `Path.cwd()` 폴백 대신 `sys.exit`. (b) `pipeline.py done` 에 compound 게이트 — 정리 전에 그 브랜치가 `<docs>/solutions/` 를 건드렸는지 `git diff --name-only origin/<base>...<branch>` 로 확인하고, 아니면 **아무것도 지우지 않고 거부**한다(`--force` 로 우회, base 는 `origin/HEAD` 에서 읽고, origin 이 없으면 차단이 아니라 경고). 함께 그 문서의 §3.1 **무커밋 원칙을 폐기**한다 — 축적은 커밋 대상이다. 축적점은 역할로 나눈다: `docs/` 는 사람이 쓰고 PR 로 리뷰하는 **규범**(ADR·GUARDRAILS·solutions), `.omc/wiki/` 는 OMC 가 세션을 넘겨 쌓는 **사실**. 후자를 gitignore 에서 풀어 커밋하고 `CLAUDE.md` 가 `@.omc/wiki/index.md` 한 장만 물게 한다. `--where`·`--version`·`--repo`·plan-first 훅·phase 산출물 이동·`phase.json` schema 버전은 **채택하지 않는다**.
**이유**: 그 문서의 "현재 상태" 절이 레포보다 낡아 있었다 — plugin 전환(ADR-002)·`.gitignore` 의 `.omc/` 는 이미 완료였고, phase 산출물 이동은 ADR-005 가(issue #11), 훅 강제는 ADR-007 이 이미 검토하고 거부한 안이었다. 반대로 그 문서가 "이미 강제된다"고 적어 둔 compound 누락이 유일한 실제 구멍이었다(ADR-001 이 compound 를 파이프라인에서 뺐고 SKILL 은 늘 `--no-compound` 로 돈다). 미검증으로 표시된 V-1(`--git-common-dir` 이 worktree 에서 메인을 가리키는가)은 임시 worktree 로 즉시 실증됐고 이미 `_main_root()` 에서 쓰이고 있었다. `.omc/wiki` 를 축적지로 삼으라는 제안은 그 경로가 OMC 의 라이브 데이터스토어(자동 재생성 `index.md`, `wiki_lint`, 세션 훅)라 성립하지 않았고, 대신 그 wiki 를 잃지 않게 커밋 대상으로 올리는 쪽이 같은 목적을 더 싸게 달성한다. 무커밋은 ADR-008 의 project scope 복사와도 정면 충돌했다.
**트레이드오프**: `ROOT` 가 모듈 로드 시점 평가라 fail-closed 이후 `selftest`·`--help` 도 git repo 안에서만 돈다 → CI 는 checkout 후 실행이라 영향 없고, docstring 에 의도된 비용으로 명시했다. compound 게이트는 "`docs/solutions/` 를 건드렸는가"라는 **대리 지표**라 빈 파일을 만들어도 통과한다 → 형식적 통과를 막는 것은 사람의 몫이고, 게이트의 목적은 증류를 잊는 것을 막는 데 있다. `.omc/wiki` 커밋은 OMC 가 `.omc/.gitignore` 에 `wiki/` 를 매 실행 되돌리는 것과 싸운다 → 재생성 조건이 `content.includes('wiki/')` 부분 문자열 검사라 `!wiki/` 로 두면 유지되고, 그 파일도 함께 커밋해야 clone 직후 첫 실행에서 다시 무시되지 않는다(OMC 구현 세부에 의존하는 취약점으로, 상류가 바뀌면 재검토 대상). 루트 `.gitignore` 의 `.omc/` 를 `.omc/*` 로 바꾸면 루트 고정이 되어 하위 `.omc` 가 새므로 `*/**/.omc/` 를 함께 둔다. 채택하지 않은 6개는 필요가 실증되면 그때 되살린다 — 특히 `--where` 는 V-2(worktree 세션에 env 가 도달하는가)·V-5(서브에이전트 cwd 상속)를 판정할 수단이었으나, env 계층과 `--repo` 를 만들지 않기로 해 판정 대상 자체가 사라졌다.
**후속**: 게이트의 판정 기준(`origin/<base>...<branch>`)은 우변이 로컬 ref 라 push·머지 안 된 커밋을 통과시켰다 — ADR-012 가 "도착했는가"로 고친다. `.omc/wiki` 를 커밋 대상으로 올린 조항은 ADR-011 로 **철회됐다**. 그 조항의 목적은 "OMC 가 자동으로 쌓는 것을 잃지 말자"였는데, 정작 자동 생성물이 쓸모없어 issue #29 에서 전부 무시 대상이 됐고, 지키려던 대상이 사라졌다.
**후속 2**: (b) 의 `done` 게이트에서 "**아무것도 지우지 않고 거부**"라는 표현은 이제 문자 그대로는
맞지 않는다 — [ADR-015](#adr-015) 가 `done` 을 비파괴로 바꿔 **통과해도 지우지 않기** 때문이다.
게이트가 막을 때 하지 않는 일이 "삭제"에서 "정리 명령 안내"로 바뀌었을 뿐, 판정 로직과 목적
(정리하면 이 작업이 아무것도 남기지 못하는 상황을 막는다)은 그대로다.
**관련 노트**: [spec-baseline-drift.md](solutions/spec-baseline-drift.md)

---

<a id="adr-010"></a>
### ADR-010: 배포 관리 3건 — 수동 CHANGELOG·license 명시·매니페스트 검증의 paths 격리 (issue #24)
**결정**: (a) `CHANGELOG.md` 를 새로 두고 **사람이** 사용자 영향 있는 변경만 한 줄씩 적는다. 헤딩은 `## <YYYY-MM-DD>` 날짜만 쓰고 항목 끝에 이슈/PR 번호를 단다. (b) `plugin.json` 에 `"license": "MIT"` 를 넣되 **`version` 은 계속 생략한다**(ADR-002 유지). (c) `claude plugin validate` 를 `validate.yml` 에서 떼어 `plugin-validate.yml` 로 옮기고 `paths: ['.claude-plugin/**']` 를 건다 — `validate.yml` 에는 `pipeline.py selftest` 만 남아 모든 PR 에서 계속 돈다. 규범은 루트 `CLAUDE.md` §7 에만 두고 `skills/setup/templates/CLAUDE-section.md` 미러에는 **넣지 않는다**.
**이유**: `version` 필드를 넣으면 플러그인 캐시 경로가 `harness/<version>` 이 되어 ADR-008 의 12자리 hex fail-closed 가 project scope 복사를 **거부**한다(`ponytail/4.8.4`·`oh-my-claudecode/4.15.7` 캐시 경로로 실증). release-please 는 그 bump 를 강제하므로 CHANGELOG 를 얻는 대가로 setup 의 절반을 깬다. **GitHub Releases 는 다르다** — 태그만 찍으면 `plugin.json` 을 안 건드려 ADR-008 이 깨지지 않는다. Releases 를 배제한 진짜 이유는 릴리스 작성이 **머지 후 별도 행동**이라 PR 리뷰가 누락을 못 잡고, 에이전트가 clone 한 상태에서 확인할 수 없다는 것이다. 이 레포는 에이전트가 `CLAUDE.md` 를 읽고 굴리므로 같은 PR 안에서 고쳐야 하는 파일만 규범으로 강제된다 — 같은 이유로 미러에는 넣지 않는다(대상 레포는 플러그인이 아니라 지킬 이유가 없다). CI 분리의 근거는 `docs/solutions/ci-check-coverage.md`(2026-08-01, issue #15) 가 이미 실측해 둔 것이다: `validate` 는 `.claude-plugin/*.json` 만 보고 `skills/**/SKILL.md` 는 안 본다. **그 커버리지 사실은 그때도 알고 유지하기로 한 것이라 결정을 뒤집는 새 정보가 아니다.** 이번의 새 정보는 unpinned CLI 가 매니페스트와 무관한 PR 을 빨갛게 만드는 비용이며, paths 필터는 그 비용만 없애고 게이트는 그대로 둔다. 부수 효과로 unpinned `npm i -g` 실행 빈도가 "모든 PR" 에서 "매니페스트 변경 시"로 떨어져 공급망 노출도 함께 준다.
**트레이드오프**: 수동 CHANGELOG 는 자동으로 쌓이지 않아 빼먹으면 그냥 구멍이다 — 강제 수단 없이 `CLAUDE.md` §7 규범과 PR 리뷰로만 막는다(도구 대신 문서로 강제하는 ADR-005/007 의 선례, 인정된 비용). 헤딩에 SHA 를 못 넣는다: 사용자가 받는 SHA 는 머지 후 생기는 커밋의 것인데 `CHANGELOG.md` 는 그 커밋 *안에* 들어가므로 작성 시점에 알 수 없고, 머지 후 채우는 절차는 반드시 썩는다 → 날짜 + 이슈/PR 번호로 갈음. `paths` 필터 탓에 매니페스트를 안 건드리는 PR 은 매니페스트 검증을 못 받지만, 그런 PR 은 매니페스트를 바꾸지 않으므로 검증할 것이 없다. 더 위험한 것은 `paths` 값의 오타다 — 워크플로우가 영영 안 도는데 "체크가 안 보이는 것"이 이 설계에선 정상 동작이라 구분이 안 된다(침묵 실패). 매칭을 실측해 보면 위험한 오타는 `*`/`**` 가 아니라 **디렉토리명**이다: `.claude-plugin/**` 와 `.claude-plugin/*` 는 이 평평한 디렉토리에서 똑같이 2/2 를 잡고(`*` 는 `/` 를 안 넘을 뿐 한 단계 파일은 잡는다), `.claude-plugins/**`·`claude-plugin/**` 는 0/2 를 잡으며 조용히 통과한다. `**` 를 택한 것은 나중에 `.claude-plugin/` 아래 하위 디렉토리가 생겨도 계속 잡히게 하려는 것이다. 그래서 매니페스트를 바꾼 PR 에서 `plugin-validate` 가 실제로 뜨는지 확인하는 것을 도입 시 필수 절차로 둔다(GUARDRAILS 2026-08-01 "일부러 깨뜨려 확인한다"의 역방향 — 여기선 "돌아야 할 때 도는지"가 침묵 쪽이다). 게이트 자체는 살아 있음을 실측했다: `plugin.json` 을 파손하면 `claude plugin validate` 가 `exit 1`, 정상이면 `exit 0`. 검토했으나 버린 안: CLI 버전 고정(dependabot 이 없어 검증이 영영 낡는다), 스텝 완전 제거(매니페스트가 깨지면 플러그인 전체가 설치 불가라 파급이 크다), CI 자동 생성(git-cliff — `contents: write` 권한 + 내용 없는 업데이트 커밋 + 커밋 필터 설정이 커밋 18개 레포에는 과하다), 기존 커밋 소급 기재(이슈가 요구한 "앞으로 뭐가 바뀌는지 안다"에 기여하지 않는다 → 커밋 히스토리 링크로 갈음).
**관련 노트**: [ci-check-coverage.md](solutions/ci-check-coverage.md)

---

<a id="adr-011"></a>
### ADR-011: 지식 저장소를 `docs/` 로 단일화하고 `.omc/` 는 전부 무시한다 (PR #31)
**결정**: ADR-009 가 세운 "축적은 `docs/`=규범 / `.omc/wiki/`=사실 로 나눈다" 중 **후자를 철회**한다. 루트 `.gitignore` 를 `.omc/*` + `!.omc/wiki/` + `!.omc/.gitignore` + `*/**/.omc/` 네 줄에서 **`.omc/` 한 줄**로 되돌리고(슬래시 앞에 경로가 없어 모든 깊이를 잡는다), 추적 중이던 `.omc/.gitignore`·`.omc/wiki/*.md` 를 untrack 한다. `CLAUDE.md` 의 `@.omc/wiki/index.md` 임포트를 제거한다. 지식은 `docs/` 한 곳에만 쌓는다 — 사건 서사는 `docs/solutions/<slug>.md`, 일반화된 규칙은 `GUARDRAILS.md`, 결정은 `ADR.md`, 구조·용어는 `ARCHITECTURE.md`.
**이유**: ADR-009 는 `.omc/wiki` 를 **축적지로 삼는 안을 이미 기각**했고("그 경로가 OMC 의 라이브 데이터스토어라 성립하지 않았다"), 커밋한 것은 순전히 **잃지 않기 위해서**였다. 그런데 issue #29 가 OMC 자동 생성물(`session-log-*`·`log.md`·`environment.md`)을 전부 무시 대상으로 뺐다 — 지키려던 대상이 사라지고 추적되는 건 파생물인 `index.md` 하나만 남았다. 그 상태에서 사람이 페이지를 손으로 써 넣으면 그건 ADR-009 가 기각한 바로 그 안이 되는데, 실제로 PR #31 에서 9장을 그렇게 만들었다가 되돌린다. 자동화 기능은 이 레포에서 한 주 동안 전부 마이너스였다: 세션 캡처는 정보량 0, `environment.md` 는 `[object Object]`, `index.md` 는 페이지 수가 틀리고 무시 대상을 링크하며, `links` frontmatter 는 본문과 갈라져 broken-ref 를 두 번 유발했다. `wiki_query` 의 키워드·태그 검색은 `docs/` 를 Grep 하는 것과 동등하고, 인덱스가 낡지 않는 만큼 Grep 이 낫다. 반대로 `docs/` 는 PR 리뷰를 거치고 `GUARDRAILS.md` 가 `@` 로 매 세션 확실히 로드된다. 저장소가 둘이면 같은 교훈이 서사·레퍼런스·한 줄 규칙 3중으로 존재해 파생층이 조용히 낡는다.
**트레이드오프**: OMC 의 wiki 축적은 이제 로컬에만 남아 clone 하면 사라진다 → 애초에 지킬 값이 있는 내용을 만들지 못했으므로 손실이 아니고, 값이 생기면 `docs/` 로 증류하는 경로가 이미 있다(compound). `wiki_query`·`wiki_lint` 를 쓰지 못한다 → Grep 과 PR 리뷰로 대체되며, lint 가 잡던 broken-ref 는 저장소가 하나면 발생 빈도 자체가 준다. `.omc/` 를 다시 통짜로 무시하므로 나중에 일부만 되살리려면 ADR-005 가 지적한 "디렉토리를 제외하면 하위를 `!` 로 되살릴 수 없다" 제약을 다시 만난다 → 되살릴 필요가 실증되면 그때 `.omc/*` 형태로 되돌린다. 구조·용어 문서는 `ARCHITECTURE.md` 가 아직 빈 템플릿이라 갈 곳이 준비돼 있지 않다 → 별도 작업으로 채운다(이 PR 범위 밖).
**후속**: "`ARCHITECTURE.md` 가 빈 템플릿이라 구조·용어가 갈 곳이 없다"는 트레이드오프는 해소됐다 — `docs/solutions/pipeline.md`(해결 노트 형식을 안 따르는 레퍼런스 문서였다)를 `ARCHITECTURE.md` 로 옮겨 채웠다. 같은 정리에서 다른 프로젝트 노트(`click-cooldown.md`)를 지우고, ADR↔노트↔GUARDRAILS 상호참조를 실제 링크로 바꿨다(ADR 에 `<a id="adr-NNN">` 앵커 + 목차). 노트의 YAML frontmatter 는 **지우려다 되돌렸다** — 이 ADR 이 wiki 를 버렸으니 `tags` 의 소비자가 없다고 판단했으나, 소비자는 wiki 가 아니라 `/ce-compound` 자신이었다(다음 노트를 쓸 때 `tags:` 를 Grep 해 기존 노트 갱신 여부를 정한다). 지웠으면 같은 주제 노트가 중복으로 쌓였을 것이다. `solutions/README.md` 에 그 계약을 명시했다.
**관련 노트**: [verification-trigger-coverage.md](solutions/verification-trigger-coverage.md) · [omc-wiki-page-authoring.md](solutions/omc-wiki-page-authoring.md)

---

<a id="adr-012"></a>
### ADR-012: compound 게이트는 "건드렸는가"가 아니라 "`origin/<base>` 에 도착했는가"를 묻는다 (issue #32)
**결정**: ADR-009 가 넣은 `done` 의 compound 게이트를 두 단계로 나눈다. (1) **귀속** — `git diff --name-only origin/<base>...<branch>` 로 이 브랜치가 바꾼 `<docs>/solutions/` 파일 목록을 얻는다(없으면 `compound 미수행`). (2) **도착** — `gh pr list --head <branch> --state all --json state,commits` 로 PR 을 보고, `state != MERGED` 거나 로컬 tip 이 PR 커밋 SHA 목록에 없으면 거부한다. gh 미설치·미인증·비-GitHub·오프라인·PR 없음이면 `None` 이 나오고 내용 비교로 폴백한다 — 노트 목록 중 **하나라도** `git diff --quiet origin/<base> <branch> -- <file>` 이 exit 0 이면 통과. 판정 전에 `git fetch --quiet origin <base>` 를 시도하고 실패는 무시한다. 두 실패는 **다른 메시지**를 낸다(할 일이 `/ce-compound` 실행 vs push·머지로 다르다). `--force` 우회와 "origin 없으면 차단이 아니라 경고"는 ADR-009 그대로 유지한다. 코드는 `_compounded(...) -> bool` 을 `_solution_notes(...) -> list[str]` 로 바꾸고, 3분기 판정은 순수 함수로 뽑지 않고 `cmd_done` 에 인라인한다. 함께 **`git branch -d` 가 실패했을 때 `✓ 정리 완료` 를 찍지 않는다** — 남았다고 말하고 `git diff origin/<base> <branch>` 를 안내한다(게이트가 아니라 출력이라 `--force` 여부와 무관하게 적용).
**이유**: 기존 비교식 `origin/{base}...{branch}` 는 좌변이 원격 ref, **우변이 로컬 ref** 였다. 그래서 push 도 머지도 안 된 로컬 커밋이 게이트를 통과했다 — 게이트가 막으려던 상황("정리하면 이 작업이 아무것도 남기지 못한다")이 정확히 그 상태인데도. 2026-08-01 phase `omc-wiki-gitignore` 에서 실제로 발생했다: PR #30 이 머지된 **뒤** `/ce-compound` 가 `d5268b5` 를 만들었고(파이프라인의 `commit-push` stage 는 이미 지나갔고 compound 는 파이프라인 밖이라 push 를 유도하는 단계가 없다 — ADR-001 의 구조적 귀결), `done` 은 `✓ 정리 완료` 를 찍었다. 커밋이 살아남은 것은 squash 머지라 `git branch -d` 가 "not fully merged" 로 거부했기 때문이지 게이트의 설계가 아니었다 — 보호의 근거가 "compound 가 안 올라갔다"가 아니라 "머지 방식이 squash 였다"인 것은 안전장치가 아니다. two-dot 은 도달 가능성이 아니라 **내용**을 묻기 때문에 squash·rebase·cherry-pick·별도 PR 어느 경로로 머지돼도 같은 답을 낸다(실제로 이번 노트는 `WIKI-PROJECT-TERMS` 로 cherry-pick 해 구조했다). 임시 레포로 세 케이스를 실증했다: A(머지 후 compound 가 로컬에만) 현행 오통과 → 신규 차단, B(도착 + base 가 남의 노트로 전진) 양쪽 통과, C(compound 미수행) 양쪽 차단. `fetch` 를 넣은 것은 `done` 이 PR 머지 직후에 돌아 로컬 `origin/<base>` 가 낡아 있기 쉽고, 낡으면 도착한 노트를 미도착으로 오판해 `--force` 를 습관화시키기 때문이다. 3분기를 순수 함수로 뽑지 않은 것은 그 안에 로직이 없어서다 — 진짜 로직(prefix 매칭·two-dot)은 바깥에 남고 분기만 검증하게 되며, git 쪽에 pathspec 을 함께 주면 경로 필터가 두 곳에 생겨 드리프트한다(ADR-007 이 세운 "이미 있는 것을 재구현하지 않는다"의 같은 축).
**트레이드오프**: `any()` 판정이라 compound 가 **`GUARDRAILS.md` 만** 건드린 경우, base 가 남의 규칙으로 전진했으면 내용이 갈려 오탐 차단된다 → `--force`. CLAUDE.md §5 가 `<slug>.md` 를 먼저 쓰고 GUARDRAILS 는 승격이라 정상 흐름엔 노트 파일이 있다. `fetch` 에 타임아웃을 못 건다 — macOS 기본에 `timeout(1)` 이 없어 portable 하지 않고, 네트워크가 죽으면 `done` 이 git 기본 타임아웃까지 매달린다(fetch 를 빼는 대안은 오탐 차단을 늘려 더 나쁘다). `git diff --quiet` 의 exit 128(잘못된 ref)이 exit 1 과 함께 "미도착"으로 묶여 차단된다 — 판정 불가일 때 막는 쪽이 안전하므로 의도한 동작이다. ADR-009 가 이미 명시한 한계(빈 파일을 만들어도 통과하는 대리 지표)는 **그대로 남는다** — 이 이슈는 다른 축이었다. 게이트가 git 호출에 의존해 `selftest` 로 못 덮는다 → 순수 함수 `_solution_notes` 만 selftest 가 덮고, 3분기와 도착 판정은 임시 레포 실증으로 대신한다(ADR-008 의 "1회 실증" 선례). gh 경로를 채택하면서 얻은 것과 남은 것: PR 판정은 squash·rebase·base 전진에 전부 무관하고 `docs/solutions/` **밖** 작업까지 지켜서, 내용 비교가 안고 있던 `GUARDRAILS.md` 오탐 한계가 그 경로에서는 사라진다. 대신 `gh` 는 **하드 의존이 될 수 없다** — harness 는 남의 레포에 설치되는 plugin 이고 GUARDRAILS 가 "대상 레포에 런타임 의존을 만들지 않는다"를 명시한다. 그래서 폴백을 유지하며 코드 경로가 둘로 늘어나는 것은 인정된 비용이고, 폴백 쪽에는 `GUARDRAILS.md` 단독 오탐이 그대로 남는다. gh 버전 의존도 실재한다: `headRefOid` 는 설치된 2.7.0 에 없어 `commits[].oid` 로 우회했다(GUARDRAILS "CLI 플래그는 설치된 버전에 실제 있는지 확인한다"가 JSON 필드에도 적용된다). 검토했으나 버린 안: **로컬 git 으로 같은 2단계 판정**(`git diff --quiet origin/<base> <branch>` → `git log origin/<base>..<branch>`; 실측에서 무너졌다 — 1단계는 base 가 전진하면 남의 파일 때문에 exit 1 이 되고, 2단계는 squash 라 이미 머지된 커밋을 계속 세어 케이스 A(로컬에만)와 케이스 B(전부 머지됨)가 **양쪽 신호 모두 동일**해진다 → 정상 상황에서 모든 phase 차단. `git cherry` 도 squash 는 patch-id 가 달라져 안 된다. 같은 질문을 GitHub 에 물어서 해결했다), **`origin/{branch}` 로만 교체**(이슈의 "최소 수정" — 이번 사고는 PR 머지 *후* compound 라 push 했어도 `main` 에 못 들어가 같은 사고가 재발하고, 원격 브랜치를 머지 후 자동 삭제하는 레포에선 ref 가 없어 판정 자체가 불가), **미push 커밋 경고만**(게이트가 아니게 된다), **`origin/<base>` 에 solutions 파일이 있는지만 확인**(`GUARDRAILS.md` 가 항상 있어 무조건 통과 — 귀속 단계 없이는 성립하지 않는다).
**후속**: 이 항목이 만든 출력 분기(`git branch -d` 가 실패하면 `✓` 대신 확인 명령을 안내)는
**사라졌다** — ADR-015 가 `done` 을 비파괴로 바꾸면서 `-d` 를 아예 실행하지 않기 때문이다.
게이트 판정 로직(귀속 → 도착, gh → 내용 비교 폴백)은 **그대로**이고, 바뀐 것은 통과했을 때
"지운다"가 "정리 명령을 안내한다"가 된 것뿐이다. 차단 시에는 안내조차 하지 않는다.
**관련 노트**: [gate-ref-symmetry.md](solutions/gate-ref-symmetry.md)

---

<a id="adr-013"></a>
### ADR-013: setup 재실행의 확인은 사전 스캔 한 곳에서만 받고, 판정할 수 없으면 `판정불가` 로 적는다 (issue #34)
**결정**: `/harness:setup` 에 `## 2. 사전 스캔` 절을 신설한다(§1 질문 뒤, 어떤 쓰기보다 앞. 기존 §2~§5 는 §3~§6 으로 밀린다). 스캔은 대상 6종(`settings.local.json` 의 `env.HARNESS_*`, `.gitignore` 두 줄, `.gitignore` 의 `phases/` 잔재, `scripts/pipeline.py`, `<docs>` 템플릿 5종, `CLAUDE.md` 마커)을 훑어 `없음`/`동일`/`다름`/`판정불가` 로 분류한다. (a) **확인 지점을 스캔 하나로 수렴한다** — 기존 인라인 확인 3곳(`:52` settings·`:97` pipeline.py·`:117` CLAUDE.md 마커)은 "스캔 결정을 적용"만 하고 다시 묻지 않으며, ADR-008 이 요구한 "로컬 수정이 있습니다" 경고도 스캔 프롬프트로 함께 옮긴다. 신규 append 미리보기(`:116`)는 `없음` 경로라 그대로 둔다. (b) **번들 SHA 를 읽을 자리가 12자리 hex 가 아니면 `판정불가`** 로 적고 갱신 후보에서 뺀다. (c) **`CLAUDE.md` 마커 행은 §6 의 "모두 최신" 판정에서만 제외**한다. 함께 `.gitignore` 두 줄은 블록이 아니라 **줄 단위**로 판정하고, `<docs>` 템플릿 5종은 존재하면 무조건 스킵하며 내용을 비교하지 않고, §6 종료 안내에 `생성`/`갱신`/`스킵` 을 파일 단위로 사유와 함께 출력한다(변경 0건에도 출력). SHA 스탬프(`<!-- harness:start sha=... -->`)는 도입하지 않는다.
**이유**: (a) 사전 스캔만 얹으면 확인 지점이 4곳 → 5곳으로 **늘어난다** — 이슈가 고치려던 "확인을 한 번에"의 정반대다. 결정 지점이 둘이면 같은 질문이 두 번 나가고, 판정 근거가 두 곳에 살아 조용히 갈라진다(ADR-007 이 `STAGES`↔`§0-1` cross-ref 로 다룬 것과 같은 축이라 스캔 표에도 같은 형태의 cross-ref 를 둔다). (b) 비-plugin 설치는 ADR-008 이 명시적으로 허용한 degrade 경로인데, 거기서 `동일` 로 찍는 것은 ADR-008 이 "거짓 출처를 만드느니 복사하지 않는다"로 거부한 바로 그 실수를 상태 표에서 반복하는 것이다 — 모르는 것은 모른다고 적는다. (c) 마커 존재 여부로만 판정하므로 setup 을 한 번 돌린 레포에서는 마커 행이 **영구히 `다름`** 이다. 이걸 "모두 최신" 판정에 넣으면 다른 게 전부 그대로여도 그 문구가 **영영 출력되지 않아** AC 가 죽은 조건이 된다. 이건 추론이 아니라 실측이다 — 임시 git 레포에 새 절차를 적용해 setup 을 2회 돌린 probe(V9·V10)가 `다름=1건`·요약 블록 미출력로 잡아냈고, 그 전에 통과한 V1~V8(셸 명령 단위 8건)은 전부 초록불이었다. `<docs>` 템플릿을 2상태로 둔 것도 같은 종류의 판단이다: 사용자가 채우는 문서라 재실행 시 **항상** 템플릿과 다르고(이 레포 `docs/ADR.md` 만 봐도 빈 템플릿과 100% 다르다), diff 를 띄우면 매번 노이즈라 진짜 신호를 묻는다.
**트레이드오프**: (c) 의 예외는 **하드코딩된 특수 케이스**라 근거 없이 보면 임의로 읽힌다 → §2·§6 양쪽에 이유를 인라인으로 적었다. 그 대가로 `CLAUDE.md` 마커가 있는 레포는 **재실행마다 확인 프롬프트가 1회 뜬다** — 검토한 대안은 마커 사이 내용을 치환된 템플릿과 문자열 비교해 같으면 `동일` 로 두는 것이었고 그러면 프롬프트가 0회가 되지만, 판정 방식을 바꾸지 않기로 한 결정과 부딪혀 채택하지 않았다(필요가 실증되면 되살린다). SHA 스탬프를 안 넣으므로 "플러그인이 업데이트돼서 다른 것"과 "사용자가 블록을 고쳐서 다른 것"은 여전히 구분되지 않는다 — 구분하려면 *이전* 템플릿이 필요한데 옛 SHA 캐시 디렉토리가 남는다는 보장이 없다. 스캔 표와 §3~§5 서술은 갈라질 수 있다 → cross-ref 한 줄로 완화(ADR-007 과 같은, 기계적 검증 없는 인정된 비용). 이 변경은 산문이라 **어떤 CI 도 검증하지 않는다**(`ci-check-coverage.md`, issue #15 가 실측: `validate` 는 `.claude-plugin/*.json` 만 본다) → 임시 레포 probe 로 대신했고, 조건을 뒤집는 역방향 확인(`phases/` 주입 시 `없음`→`다름`, 원복 시 복귀)까지 붙여 스캔이 실제 파일 상태를 읽는다는 것을 실증했다. 남는 미검증은 "실제 에이전트가 이 산문을 읽고 같은 판정을 내리는가"이며, probe 는 절차를 사람이 그대로 적용한 것이라 거기까지는 보증하지 않는다. `skills/setup/templates/CLAUDE-section.md` 미러는 건드리지 않았다 — 이번 변경은 setup 자신의 절차이지 대상 레포에 뿌리는 규범이 아니다(ADR-010 의 미러 판단 기준). 검토했으나 버린 안: **`판정불가` 행을 표에서 아예 숨기기**(복사본이 실재하는데 안 보여 "없는 것"과 "모르는 것"이 구분 안 됨 — 침묵 실패), **`CLAUDE.md` 를 `판정불가` 로 분류**(프롬프트는 0회가 되지만 setup 재실행으로 블록을 영영 갱신 못 해 기능 후퇴), **섹션 번호 대신 앵커 도입**(`§N` 참조가 레포 전체에 `SKILL.md:22` 단 1건이라 renumber 가 더 싸다 — 실측), **`TODOS.md` 신설**(ADR-011 이 지식 저장소를 `docs/` 하나로 정했다).
**후속**: 스캔 대상 6종 중 **`.gitignore` 의 `phases/` 잔재 행은 제거**했다(2026-08-04). 스캔이 유일하게 **남의 파일을 지우자고 제안하는** 행이었고, 그 대상은 setup 이 만든 것도 아니어서 "기존 파일을 덮어쓰지 않는다"는 원칙과 결이 어긋났다. 잔재는 사용자가 직접 지운다. 나머지 5종과 §2 의 단일 확인 지점 설계는 그대로다.
**후속 2**: "재실행마다 확인 프롬프트 1회"는 **2회가 됐다**(2026-08-05, ADR-014). `CLAUDE.md` 가 두 조각으로 나뉘면서 마커 행이 2개가 됐기 때문이다 — 조각이 서로 다른 파일에 갈 수 있으면 한 행으로는 상태를 표현할 수 없다. 여기서 "인정된 비용"으로 받아들인 그 비용이 두 배가 된 것이므로, 프롬프트 0회로 만드는 대안(마커 사이 내용을 템플릿과 문자열 비교)은 **여전히 미채택**이지만 재검토 압력은 그만큼 커졌다.
**관련 노트**: [procedure-level-changes.md](solutions/procedure-level-changes.md)

---

<a id="adr-014"></a>
### ADR-014: `CLAUDE.md` 템플릿을 두 조각으로 쪼개고, 조각별 scope 를 허용하되 조합은 2개만 둔다 (issue #38)
**결정**: `templates/CLAUDE-section.md` 를 `CLAUDE-guidelines.md`(§1~6 행동 가이드라인)와 `CLAUDE-docs.md`(`## Project Docs` @import 블록)로 **파일 단위 분리**하고, 마커도 `harness:guidelines`/`harness:docs` 두 쌍으로 나눈다. §1 의 CLAUDE.md 질문은 **개수를 늘리지 않고 선택지만** 바꿔 `둘 다 프로젝트` / `A 는 글로벌·B 는 프로젝트` / `건너뛰기` 세 개를 둔다 — **B 를 글로벌에 두는 선택지는 만들지 않는다.** §2 스캔의 마커 행은 2개가 되고, `harness:guidelines` 는 §1 답변과 **무관하게 프로젝트·글로벌 두 파일을 모두** 본다. 레거시 `<!-- harness:start -->` 판정이 두 신규 행보다 **먼저** 오며, 위치별로 담긴 내용이 다르다(프로젝트=A+B, 글로벌=A만). 함께 `TESTING.md` 템플릿(질문 형식)을 6번째 docs 템플릿으로 추가해 @import 에 넣고, §5 가 append 뒤 @import 6개 경로의 실재를 확인하며, A 를 글로벌에 넣은 경우 §6 이 제거 방법을 안내한다.
**이유**: `@` 는 **파일 위치 기준 상대경로**다(실측: `~/.claude/CLAUDE.md` 의 `@RTK.md` → `~/.claude/RTK.md`). 그래서 B 를 글로벌에 두려면 절대경로여야 하고, 그러면 **모든 프로젝트 세션에 특정 레포의 문서가 실린다** — 기술적으로 가능하지만 의미가 뒤집히므로 고를 수 없는 것을 선택지에 남기지 않는다(GUARDRAILS 2026-08-01). 파일 분리를 택한 것은, 한 파일을 `## Project Docs` 헤딩에서 잘라 쓰면 그 파싱 규칙이 산문에 생겨 템플릿을 편집할 때마다 조용히 깨지기 때문이다 — 이 레포의 산문은 **어떤 CI 도 검증하지 않는다**(`ci-check-coverage.md`). 파일 2개가 규칙 0개보다 싸다.
**트레이드오프**: **재실행 확인 프롬프트가 1회 → 2회**가 된다 — ADR-013 이 인정된 비용으로 명시한 것을 두 배로 만들며, 그쪽에 후속으로 적었다. 미러 규칙의 대상이 1개에서 2개로 늘어 `GUARDRAILS.md` 를 "해당하는 쪽"으로 고쳐야 했다. `@import` 가 4 → 6줄이 되어 매 세션 컨텍스트가 는다(`ADR.md`·`ARCHITECTURE.md` 가 각각 150줄대) → 비용이 체감되면 그때 다룰 축으로 남긴다. **조합을 늘리자 "이전 상태"의 가짓수도 늘어 파생 결함이 연달아 나왔다** — 마커 행 분리(F2)가 레거시 중복 append 를 만들었고(D10), 그 수정이 다시 "scope 를 바꿔 재실행하면 A 가 두 곳에 남는" 결함을 만들었다(D11). 셋 다 계획이 "이번 실행"만 보고 설계된 데서 나왔고, 리뷰 단계에서 하나씩 잡혔다. 산문이라 CI 가 못 덮으므로 임시 레포 probe 10케이스로 대신하며, "실제 에이전트가 이 산문을 읽고 같은 판정을 내리는가"는 ADR-013 과 마찬가지로 **미검증으로 남는다**. 검토했으나 버린 안: **한 파일 유지 + 헤딩에서 자르기**(검증 안 되는 파싱 규칙이 생긴다), **글로벌 B 를 절대경로로 허용**(위 이유), **§1 질문을 2개로 분리**(확인 지점이 늘어 ADR-013 의 "확인은 한 번만"과 부딪힌다), **레거시 자동 마이그레이션**("기존 파일을 덮어쓰지 않는다"의 예외를 늘린다 — 갱신을 명시적으로 고른 경우에만 교체), **setup 에 블록 제거 기능 추가**(설치 마법사가 관리 도구로 성격이 바뀐다 → 안내 1줄로 갈음), **마커 내용 비교 판정 부활**(ADR-013 이 요구한 "필요의 실증"이 아직 없다).

---

<a id="adr-015"></a>
### ADR-015: worktree 위치를 선택 가능하게 하고, `done` 은 지우는 대신 정리 명령을 안내한다 (issue #40)
**결정**: (a) `init` 의 worktree 기본 위치를 `<repo>/.claude/worktrees/<slug>` → 레포 형제 `<repo>/../<repo>-worktrees/<slug>` 로 바꾸고, `--worktree-dir <부모>` 로 지정할 수 있게 한다 — 부모를 받고 `<slug>` 을 뒤에 붙이므로 `--worktree-dir .claude/worktrees` 가 구동작을 정확히 재현한다. 상대 경로는 메인 체크아웃 기준, `--no-worktree` 와는 argparse `add_mutually_exclusive_group()` 으로 상호배타. 이슈가 제안한 **4지선다 `input()` 피커는 만들지 않는다.** (b) `cmd_done` 은 경로를 유도하지 않고 `git worktree list --porcelain` 으로 **조회**하며, 메인 체크아웃과 같은 경로는 제외한다. (c) **`done` 은 더 이상 지우지 않는다** — compound 게이트를 통과하면 `git worktree remove`·`git branch -d` 를 **출력**하고 사람이 실행한다. `shutil.rmtree`·`worktree remove`·`branch -d` 실행과 그 rc 분기, 고아가 된 `import shutil` 을 제거한다.
**이유**: `.claude` 는 숨김 디렉토리라 파일트리·Finder 에서 안 보인다. 피커를 안 만든 것은 `skills/pipeline/SKILL.md` §0-2 가 이미 AskUserQuestion 으로 같은 질문을 하기 때문이다 — 확인 지점이 둘로 갈라지면 같은 질문이 두 번 나가고 판정 근거가 두 곳에 산다([ADR-013](#adr-013) 축). `done` 을 git 조회로 바꾼 것은 위치가 선택 가능해지는 순간 slug 로 경로를 유도할 수 없어서다(`phase.json` 이 worktree **안**에 있는 닭-달걀). git 이 이미 아는 사실을 설정으로 다시 추측하지 않는다는 [ADR-007](#adr-007)·[ADR-012](#adr-012) 와 같은 축이고, 부수 효과로 **기존 `.claude/worktrees/` phase 도 그대로 잡혀 마이그레이션이 불필요**해진다. `done` 을 비파괴로 바꾼 것은 세 문제를 한꺼번에 없애기 때문이다: ① `--no-worktree` phase 엔 지울 게 없는데 지우는 코드가 있었다 ② `git branch -d` 는 squash 머지에서 **정상 상황에도** 실패해 ADR-012 가 출력 분기를 따로 만들어야 했다 ③ `git worktree list` 가 실패하면 빈 stdout → "이미 정리됨" 오보고 + 브랜치 삭제라는 **침묵 실패**가 있었다(plan-review 에서 발견). 실패할 명령을 사람에게 넘기면 세 분기가 전부 없어지고, git 이 실패 이유를 스스로 설명한다. `rmtree` 가 `worktree remove` 의 거부보다 **먼저** 돌아 메인 체크아웃이 `<SLUG>` 일 때 `main/phases/` 가 유실되던 순서 위험도 함께 사라진다.
**이슈 근거의 정정**: 이슈가 든 근거 셋 중 **둘은 실측에서 성립하지 않았다.** ~~"레포 안이라 IDE 인덱싱·검색·`rg` 결과에 중복 매치가 섞인다"~~ — **거짓**. `.claude/worktrees/` 는 숨김 디렉토리이자 gitignore 대상이라 `rg` 가 두 겹으로 건너뛴다(`rg`·`rg --hidden`·`rg --no-ignore` 모두 0건, 둘을 동시에 줘야 잡힌다). gitignore 를 존중하는 도구도 마찬가지다. ~~"레포 크기가 조용히 불어난다"~~ — **절반만 맞다**. worktree 는 gitignore 대상이라 git object·clone 크기와 무관하고, 이 변경은 디스크 사용을 옆으로 **옮길 뿐 줄이지 않는다**(실제 이득은 `du -sh <repo>` 가 정직해지는 것). **"`.claude` 는 숨김이라 안 보인다"만 참이고 유일하게 살아남은 근거**다. 성립하지 않는 근거를 남기면 다음 사람이 틀린 전제를 물려받으므로 지우지 않고 정정해 적는다([spec-baseline-drift.md](solutions/spec-baseline-drift.md)).
**트레이드오프**: **샌드박스 비용(이슈에 없던 신규 비용, 실측)** — 형제 디렉토리는 Claude Code Bash 샌드박스의 쓰기 허용 경로 **밖**이다(`touch` → `Operation not permitted`). `.claude/worktrees/` 는 안이었다. 이 phase 를 도는 동안 worktree 안의 **모든** Bash 명령이 샌드박스 우회를 필요로 했다. harness 의 주 사용처가 에이전트 세션이므로, 사람의 편의(파일트리 가시성)를 위해 에이전트의 마찰을 늘린 맞교환이고, PRD §6 의 첫 미증명 마일스톤("남의 레포에서 실제로 돈다")과 반대 방향인 점을 인정한다 — 되돌리려면 `--worktree-dir .claude/worktrees` 로 구동작을 그대로 얻는다. **`done` 이 2단계 의식이 된다**(돌리고, 출력된 명령을 복붙) — 대신 실패하는 명령을 안 돌리고 `-D` 유도 위험이 사라진다. **compound 게이트의 성격이 "지우기 전 차단"에서 "안내 전 차단"으로 바뀐다** — 사용자가 무시하고 직접 지울 수는 있으나 `--force` 가 이미 있었으므로 게이트는 처음부터 물리적 강제가 아니라 규범이었다([ADR-005](#adr-005)·[007](#adr-007) 의 축). **`git worktree list --porcelain` 출력 형식에 의존**한다 — 안정적인 plumbing 이지만 파싱은 파싱이라 순수 함수로 뽑아 selftest 8케이스로 덮는다. 실측한 형식 제약 둘: 경로 파싱은 `split(" ", 1)` 이라야 한다(공백 든 경로를 raw 로 내보낸다), `locked`·`prunable` 은 `branch` 뒤에 줄이 더 붙는다(무시하면 되고, `prunable` 은 `remove` 가 exit 0 로 정리하며 `locked` 은 git 이 스스로 안내한다). **출력 경로를 셸 쿼팅하지 않는다** — 공백 경로에서 복붙이 깨질 수 있으나 YAGNI 로 판단했고, 신고가 들어오면 `shlex.quote()` 한 줄로 되살린다. 산문(SKILL.md·README)은 **어떤 CI 도 검증하지 않으므로**([ci-check-coverage.md](solutions/ci-check-coverage.md)) 임시 레포 probe 8케이스 25단언으로 대신하며, 그중 4건(P3 메인 체크아웃·P7 미수행·P8 미도착·P2 구위치)이 역방향 확인이다. "실제 에이전트가 이 산문을 읽고 같은 판정을 내리는가"는 ADR-013·014 와 마찬가지로 **미검증으로 남는다**. `skills/setup/SKILL.md` 의 `.gitignore` 줄(`.claude/worktrees/`)은 **남긴다** — 그 위치를 고른 사용자에게 여전히 필요하고, 지우면 ADR-013 사전 스캔의 `없음`/`동일` 판정이 기존 레포에서 어긋난다.
**검토했으나 버린 안**: **4지선다 `input()` 피커**(확인 지점 이중화 — 위 이유), **사이드카 위치 파일**(추적 안 되는 상태 파일이 늘고 사람이 `git worktree move` 하면 조용히 틀린다 — 이슈 본문도 같은 결론), **`--worktree-dir` 가 전체 경로를 받기**(사용자가 slug 를 직접 적어야 해 init 과 done 이 다른 slug 를 쓸 여지가 생긴다), **레포 안 경로일 때 `.gitignore` 자동 추가**(대상 레포에 규칙을 뿌리지 않는다 — [ADR-005](#adr-005)), **`done` 서브커맨드 통째 제거**(compound 게이트가 사라져 ADR-009·012·issue #32 의 작업과 PRD FR9 를 되돌린다), **기본값을 `.claude/worktrees/` 로 유지**(plan-review 가 위 정정과 샌드박스 비용을 근거로 제안했으나 사용자가 이슈 원안을 재확인했다 — 샌드박스 마찰이 실사용에서 체감되면 되살릴 축), **`git worktree list` rc 를 따로 분기해 "판정 불가"를 구분**(지우는 게 없어 구분에 걸린 게 없다 — 분기만 있는 코드는 만들지 않는다는 GUARDRAILS).

---

<a id="adr-016"></a>
### ADR-016: 파괴적 git 명령·파이프 검증·`git add -A` 는 plugin 의 PreToolUse 훅으로 강제한다
**결정**: plugin 루트에 `hooks/hooks.json` + `hooks/bash-guard.py`(stdlib 파이썬)를 두어 Bash 도구 호출 **직전**에 다음을 `permissionDecision: "deny"` 로 거부한다 — `git stash`(`list`/`show` 제외)·워킹트리 `git restore`·`git clean`·`git reset --hard`·`git checkout .`, `git add -A`/`.`/`--all` 과 `phases/`·`.omc/` 스테이징, 실행기(`pnpm`·`npx`·`tsc`·`pytest` 등)로 시작하는 검증 명령 뒤의 파이프(`pipefail` 이 있으면 허용). 거부 사유는 `[harness bash-guard]` 접두어를 달고 올바른 대안을 적어, 모델이 읽고 다시 시도하게 한다. 커밋 서명(`Co-Authored-By`) 금지 같은 **개인 취향 규칙은 넣지 않는다** — 공개 plugin 설치자에게 강제할 근거가 없다.
**이유**: §철학 의 "강제는 규범으로" 는 **대상 레포에 런타임 의존을 만들지 않기 위해서**였다(lefthook·CI 를 뿌리면 대상 툴체인에 묶인다). plugin 훅은 plugin 캐시 안에서 돌고 대상 레포에 파일·설정을 하나도 남기지 않으므로 그 근거에 걸리지 않는다. 반면 규범만으로는 막지 못하는 실패가 있다 — `pnpm lint | tail -20` 은 `tail` 의 exit 0 을 넘겨 린트 실패를 통과로 기록하고, 린트 전후로 stash 를 넣고 빼는 체인은 린트 실패 시 다른 세션의 변경을 stash 에 남긴다. 둘 다 에이전트가 출력을 줄이거나 작업트리를 정리하려는 선의에서 나오는 명령이라 문서 규칙으로는 "지켜지길 기대하는" 단계에 머문다. CLAUDE.md §6 의 `git add -A` 금지도 [ADR-005](#adr-005) 가 "범위 확인 절차로 막는다"고 했던 같은 종류의 규범이라 함께 올린다.
**트레이드오프**: **python3 가 설치자 PC 의 전제가 된다** — `pipeline.py` 가 이미 같은 전제라 새 의존은 아니다(jq 는 쓰지 않는다 — jq 가 없는 환경에서 다른 훅이 조용히 no-op 이 된 것을 실측했다). 훅은 **명령 문자열 전체**를 정규식으로 보므로 문자열 안에 등장만 해도 막는다 — `echo` 인자·heredoc 본문·`claude -p` 프롬프트에 금지 명령이 적혀 있으면 막히는 것을 이 ADR 을 쓰는 동안 실제로 겪었다. 셸 파싱을 넣으면 정확해지지만 YAGNI 로 두고, 우회는 입력을 파일로 넘기는 것이다. 반대 방향 오탐(`echo lint | tail`·`grep test src | head`)은 "실행기로 시작하는 세그먼트"로 좁혀 없앴다. 사용자가 정말 stash 가 필요하면 터미널에서 직접 실행해야 한다 — 의도된 비용. 규칙 판정은 `python3 hooks/bash-guard.py --test`(deny 14·allow 13) 로 CI 가 덮지만, "Claude Code 가 이 출력을 읽고 실제로 막는가"는 CI 로 못 덮는다 → `claude -p --setting-sources project --plugin-dir .` 로 글로벌 훅을 뺀 세션에서 `[harness bash-guard]` 사유로 거부되고 stash 가 0건인 것을 1회 실증했다(단위 테스트는 출력 모양만 본다 — 도구가 실제로 그 출력을 읽고 막는지는 세션에서만 보인다). 검토했으나 버린 안: **Stop 훅으로 미완료 단계 종료 차단**(`pipeline.py` 의 human gate 와 판정 지점이 이중화된다 — [ADR-013](#adr-013) 축), **PostToolUse 로 검증 결과를 파일에 기록**(`phase.json` 의 stage summary 가 같은 역할), **규칙을 `.claude/settings.json` 템플릿으로 대상 레포에 뿌리기**(대상 레포에 설정 의존 — GUARDRAILS 2026-08-01).

---

<a id="adr-017"></a>
### ADR-017: PR·이슈 생성 스킬을 번들하지 않고, `make-pr` stage 는 사용자의 PR 스킬을 우선한다
**결정**: `skills/make-pr/`·`skills/make-issue/` 를 삭제한다. 파이프라인의 `make-pr` stage 는 스킬 stage 에서 명령 stage 로 바뀌고, `skills/pipeline/SKILL.md` 지침으로 "사용 가능한 스킬 목록에 PR 생성 스킬이 있으면 그것, 없으면 `gh pr create --draft --fill`"을 따른다. stage 이름(`make-pr`)은 유지한다 — 진행 중인 `phase.json` 이 그대로 읽힌다.
**이유**: 같은 역할의 스킬이 사용자 환경에 이미 있으면(예: compound-engineering 의 `ce-commit-push-pr`) 그쪽이 우선이어야 하는데, "PR 만들어줘" 같은 트리거가 겹칠 때 스킬 간 우선순위를 정하는 설정이 마땅치 않다. 번들 스킬을 빼는 것이 충돌을 원인에서 없앤다. 어느 PR 스킬이 있는지는 에이전트가 컨텍스트로 이미 아는 사실이라 코드로 탐지하지 않는다([ADR-007](#adr-007) 과 같은 축). `make-issue` 는 파이프라인 어디에서도 쓰이지 않았다.
**트레이드오프**: fallback 경로(`gh pr create --fill`)는 레포 PR 템플릿을 읽지 않고([ADR-006](#adr-006) 의 PR 쪽이 사라진다), `make-pr` 이 하던 PRD/ADR/ARCHITECTURE 동기화 확인과 stacked PR opt-in 도 없어진다 — 문서 동기화는 리뷰와 compound 루프가 메꾸는 것으로 본다. 이미 진행 중인 phase 의 `phase.json`(과 setup 을 재실행하지 않은 project scope 복사본이 만드는 새 phase)은 옛 action `/make-pr` 을 들고 있어 없는 스킬을 가리킨다 → 마이그레이션하지 않고, `run` 이 action 이 아니라 **stage 이름**으로 `make-pr` 에서 멈추게 해 없는 스킬로 `claude -p` 를 띄우지 않는다. 사람이 PR 을 만들고 `advance` 하면 된다. 위임한 PR 스킬이 커밋·푸시까지 하는 종류(`ce-commit-push-pr`)면 commit-push 에서 사용자가 고른 커밋 범위를 넘어설 수 있다 → SKILL.md 에 draft 로 만들고 미커밋 변경은 커밋하지 말라고 지시하는 것으로 막는다(규범, 기계적 강제 없음). 검토했으나 버린 안: **`ce-commit-push-pr` 에 위임**(compound-engineering 이 하드 의존이 된다), **트리거 문구만 제거하고 스킬 유지**(이름 충돌·역할 중복이 그대로 남는다), **파이프라인 SKILL.md 로 절차 흡수**(번들을 줄이려는 목적과 반대로 같은 절차가 남는다).
