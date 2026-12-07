# AI-DLC Workflow Rules

이 워크스페이스는 **AWS AI-DLC (Adaptive Software Development Workflow)** 를 사용하여 개발합니다.

- 사용자가 AI-DLC 워크플로우 시작·재개 또는 소프트웨어 개발 진행을 요청하면 반드시 아래 핵심 워크플로우 규칙을 먼저 읽고 절차대로 수행하세요:
  - 핵심 오케스트레이터: `.aidlc/aidlc-rules/core-workflow.md`
  - 단계별 상세 규칙 디렉터리: `.aidlc/aidlc-rules/aws-aidlc-rule-details/`
- 초기 입력 요구사항 문서 위치:
  - `requirements/preliminary-requirements.md`
  - `requirements/constraints.md`
- AI-DLC 산출물 규칙:
  - 워크플로우 문서 및 상태 추적(`aidlc-state.md`, `audit.md`, 단계별 산출물)은 워크플로우 실행 시 `aidlc-docs/` 하위에만 생성합니다.
  - 애플리케이션 코드는 워크스페이스 루트(예: `apps/` 등 프로젝트 구조)에 위치하며 `aidlc-docs/` 안에 작성하지 않습니다.
