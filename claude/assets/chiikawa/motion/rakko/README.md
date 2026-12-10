# 랏코 상태 모션

| 패널 상태 | 동작 | 그림 출처 |
|---|---|---|
| 작업 | 검을 비껴 들었다가 한 번 베고, 뒤늦게 망토 자락이 따라온다. | [원작 만화 1](https://x.com/ngnchiikawa/status/1359913608608583685) · [원작 만화 2](https://x.com/ngnchiikawa/status/1619779808904495105) |
| 휴식 | 딸기 파르페 앞에서 두 볼을 누르며 단맛을 음미한다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/816451483/iPhone/sticker_animation@2x.png) |
| 확인 ? | 쪽지를 들어 읽다 눈을 한 번 깜박인다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/838685762/iPhone/sticker_animation@2x.png) |
| 권한 ! | 식사 자루를 앞으로 내밀고 한 박자 기다린다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/816451482/iPhone/sticker_animation@2x.png) |

원작 그림의 인물과 소품을 패널에 맞게 구성했다. 물음표와 느낌표는 세션 상태를 표시한다. 휴식은 패널의 `sleep` 슬롯에서 재생한다.

프레임은 192×192px다. 재생 속도는 초당 16프레임이다. `clips.json`에는 상태별 프레임 수와 한 줄의 칸 수가 들어 있다.

작업 모션은 원본 포즈의 손·검을 한 레이어로 분리해 팔의 접점에서 회전시킨다. 검이 지나가도 얼굴과 목도리 바탕은 같은 자리에 있고, 기존 망토 자락은 따로 뒤따라 움직인다. 작업 아틀라스는 Pillow로 `python3 claude/assets/chiikawa/motion/rakko/work-layers/compose.py`를 실행해 만들 수 있다. 같은 명령에 `--check`를 붙이면 파일을 쓰지 않고 검증한다.

© nagano / chiikawa committee. 그림 권리는 원저작자에게 있다.
