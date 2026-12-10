# 모몽가 상태 모션

| 패널 상태 | 동작 | 그림 출처 |
|---|---|---|
| 작업 | 한 손으로 볶음밥 접시를 붙들고 다른 손의 숟가락으로 먹는다. | [원작 만화](https://x.com/ngnchiikawa/status/1613208258671702016) |
| 휴식 | 푸른 꼬리를 깔고 드러누워 코에 바람방울을 단 채 잠든다. | [원작 만화](https://x.com/ngnchiikawa/status/1673208885438709763) |
| 확인 ? | 한쪽 볼에 앞발을 대고 옆을 흘겨본다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/806221095/iPhone/sticker@2x.png) |
| 권한 ! | 두 앞발을 움켜쥐고 눈물을 뚝뚝 흘리며 우는 척한다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/806221091/iPhone/sticker@2x.png) |

원작 그림의 인물과 소품을 패널에 맞게 구성했다. 물음표와 느낌표는 세션 상태를 표시한다. 휴식은 패널의 `sleep` 슬롯에서 재생한다.

수면 프레임은 208×192px, 나머지는 192×192px다. 재생 속도는 초당 16프레임이다. `clips.json`에는 상태별 프레임 수와 한 줄의 칸 수가 들어 있다.

작업 모션의 바탕은 원본 첫 프레임이다. 원본 앞발과 숟가락을 손목의 같은 점을 중심으로 움직인다. 얼굴과 볶음밥 접시는 고정한다. 32프레임과 기존 재생 속도는 유지한다. Pillow가 있는 환경에서 `python3 claude/assets/chiikawa/motion/momonga/work-layers/compose.py`로 아틀라스를 다시 만들 수 있다. `--check`를 붙이면 파일을 쓰지 않고 검증한다.

© nagano / chiikawa committee. 그림 권리는 원저작자에게 있다.
