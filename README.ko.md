# Python Sentinel

매일 작은 기능을 완성하며 만드는 Python 웹사이트·API 모니터링 프로젝트입니다.

[English](README.md) · [개발 계획](docs/ROADMAP.md)

현재 버전은 HTTP 상태를 한 번 확인하는 CLI입니다. `--save`로 로컬 SQLite 기록을 저장할 수 있습니다. 대시보드와 호스팅된 모니터링은 아직 구현되지 않았습니다.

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

## 로컬 기록 저장

```sh
python3 -m sentinel https://example.com --json --save
```

`--save`를 지정할 때만 프로젝트의 `.sentinel/history.sqlite3`에 결과를 추가합니다. 성공과 실패 모두 UTC 저장 시각과 함께 기록하며 기존 행은 유지합니다. 쿼리·fragment는 저장하지 않습니다. DB는 Git에서 제외됩니다. 저장 실패 시 종료 코드 `2`를 반환하고 웹 요청을 재시도하지 않습니다. 다른 프로젝트의 데이터베이스는 열지 않습니다. 기록 화면과 자동 정리는 아직 없습니다.

## 저장 기록 조회

```sh
python3 -m sentinel --history
python3 -m sentinel --history --limit 5 --json
```

최근 기록부터 읽기 전용으로 조회합니다. `--limit`은 1–100이며 기본값은 20입니다. 저장 파일이 없으면 파일 생성 없이 빈 결과를 반환합니다. 이 모드에서는 네트워크 요청을 보내거나 DB를 수정하지 않으며 URL 또는 `--save`와 함께 사용할 수 없습니다. 브라우저 대시보드는 다음 단계입니다.
