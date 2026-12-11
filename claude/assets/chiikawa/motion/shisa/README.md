# 시사 상태 모션

| 패널 상태 | 동작 | 그림 출처 |
|---|---|---|
| 작업 | 라멘집 조리모를 쓰고 냄비를 젓는다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/737443213/iPhone/sticker@2x.png) |
| 휴식 | 나무 그루터기에 펼친 문제집에 펜으로 답을 적는다. | [원작 만화](https://x.com/ngnchiikawa/status/1542775065673998336) |
| 확인 ? | 고개를 기울인 채 앞발을 들어 묻는다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/641811407/iPhone/sticker@2x.png) |
| 권한 ! | 눈을 감고 인사한 뒤 고개를 들며 스승을 부른다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/838685767/iPhone/sticker_animation@2x.png) |

원작 그림의 인물과 소품을 패널에 맞게 구성했다. 물음표와 느낌표는 세션 상태를 표시한다. 휴식은 패널의 `sleep` 슬롯에서 재생한다.

프레임은 192×192px다. 재생 속도는 초당 16프레임이다. `clips.json`에는 상태별 프레임 수와 한 줄의 칸 수가 들어 있다.

작업 모션은 원본 첫 프레임을 기준으로 한다. 소매·손·잡고 있는 국자를 원본에서 한 덩어리로 분리해 어깨 축을 중심으로 돌린다. 가려졌던 볼 아래 선과 냄비 테두리만 복원했다. 합성은 바탕(`body.png`) → 원본 팔·국자(`stir.png`) → 냄비 앞면(`pot-front.png`) 순서다. 예전 `steam.png`, `paw.png`, `placements.json`은 새 합성에서 읽지 않는다. 기존 24프레임·16fps는 유지한다.

Pillow가 있는 환경에서 `python3 claude/assets/chiikawa/motion/shisa/work-layers/compose.py`로 `work.png`를 다시 만든다. 같은 명령에 `--check`를 붙이면 쓰지 않고 검증한다.

© nagano / chiikawa committee. 그림 권리는 원저작자에게 있다.
