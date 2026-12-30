# Sysruna / toolskim

하이브리드 BM25 + 다국어 벡터 + RRF(`k=60`) Tool RAG, 스키마 핀 검증 및 100라인 컨텍스트 슬라이서(`:8795`)입니다.

[English README](./README.md) · [`llms.txt`](./llms.txt) · [`llms-full.txt`](./llms-full.txt) · [서비스 매니페스트](./manifest/sysruna-service.json) · [쇼케이스](https://www.sysruna.com/oss/toolskim?lang=ko)

## 핵심 기능
- BM25 + 벡터 RRF 하이브리드 도구 검색 및 러그풀(Rug-Pull) 스키마 핀 검증
- 최대 80% 이상 압축된 MCP 도구 스키마 프로젝션(`/v1/tools/project`)
- 4-상태 grep 및 500라인 초과 출력 오프로드 계약

## 빠른 시작
```bash
git clone https://github.com/Sysruna/toolskim.git
```

## 생태계 호환성 및 라이선스
- **독립 실행 우선**: 다른 모듈 없이 단독으로 설치·실행·검증할 수 있습니다.
- **공통 계약**: Draft 2020-12 JSON Schema(`v0.2.2` 바이트 잠금) 및 RFC 9457 Problem Details 준수.
- **MSA 오케스트레이션**: [`Sysruna/ereon`](https://github.com/Sysruna/ereon) 뒤에 표준 HTTP/MCP 인터페이스로 연결됩니다.
- **라이선스 및 기여**: `Apache-2.0` (`git commit -s` DCO 1.1 서명 필수). 보안 제보: [`SECURITY.md`](./SECURITY.md) / `space@sysruna.com`.
