## WeKnora 로컬 실행

Mac에서 Docker Desktop을 실행한 뒤 저장소 루트에서 다음 명령을 실행합니다. 첫 실행은 WeKnora v0.9.1 이미지를 내려받고 서명·암호화 키를 `weknora/.env`에 생성합니다.

```sh
./scripts/weknora-up.sh
./scripts/weknora-health.sh
```

`OK`가 표시되면 브라우저에서 [WeKnora UI](http://127.0.0.1:18080/)를 엽니다. 포트를 바꾸려면 첫 실행 후 `weknora/.env`의 `FRONTEND_PORT`를 수정하고 기동 명령을 다시 실행합니다. 헬스체크는 Docker 데몬, API, 문서 파서와 UI를 확인하며 정상일 때 0, 중단되었거나 준비 중일 때 1을 반환합니다.

```sh
./scripts/weknora-down.sh
```

종료하면 컨테이너, 전용 네트워크와 문서 파서 임시 볼륨을 정리합니다. SQLite 데이터베이스와 업로드 파일은 `weknora/data/`에 보존합니다. 백업 시 이 디렉터리와 암호화 키가 담긴 `weknora/.env`를 함께 보관하세요. 로컬 단일 인스턴스 구성은 공식 Lite 설정을 따릅니다. [WeKnora v0.9.1](https://github.com/Tencent/WeKnora/tree/v0.9.1)
