# Python Sentinel

매일 작은 기능을 완성하며 만드는 Python 웹사이트·API 모니터링 프로젝트입니다.

[English](README.md) · [개발 계획](docs/ROADMAP.md)

현재 버전은 HTTP 상태를 한 번 확인하는 CLI입니다. 대시보드, 기록 저장과 호스팅된 모니터링은 아직 구현되지 않았습니다.

## 로컬 실행

Python 3.11 이상이 필요합니다. 외부 패키지나 유료 API는 사용하지 않습니다.

```sh
python3 -m sentinel https://example.com --timeout 10
python3 -m sentinel https://example.com --json
python3 -m unittest discover -s tests -v
```

저장소 루트에서 실행하세요. 소유하거나 모니터링 권한이 있는 주소만 확인하세요. 실행할 때마다 GET 요청을 한 번 보내며, 응답 본문은 읽지 않습니다. 리다이렉트는 따라가지 않고 HTTP 상태만 표시합니다. 2xx/3xx는 성공이며, 최종 목적지의 정상 작동을 보장하지 않습니다.

테스트는 네트워크를 mock 처리합니다. 자동 재시도, 백그라운드 스케줄러, 배포, 유료 AI 호출은 없습니다. 쿼리와 fragment는 결과에서 제외하지만 URL 경로와 터미널 명령에 비밀 정보를 넣지 마세요. 타임아웃은 개별 소켓 작업 기준입니다.

현재 도구는 신뢰하는 운영자의 로컬 실행용입니다. 사설 IP를 차단하지 않으므로 공개 서버로 노출하면 안 됩니다. 서버 버전은 인증, SSRF 방어와 리소스 제한을 추가한 뒤 개발합니다.
