# 하치와레 상태 모션

| 상태 | 동작 | 그림 출처 |
|---|---|---|
| 작업 | 두 손으로 파란 사스마타를 앞으로 찌른다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/805188759/iPhone/sticker_animation@2x.png) |
| 수면 | 옆으로 누워 이불을 안고 숨을 쉰다. | [원작 만화](https://x.com/ngnchiikawa/status/1445676327252545538) |
| 확인 | 책을 보다가 고개를 든다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/838685753/iPhone/sticker_animation@2x.png) |
| 권한 | 웃으며 발을 번갈아 들고 앞발로 박자를 맞춘다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/816451350/iPhone/sticker_animation@2x.png) |

개성 있게(B) 시안에서 내보낸 투명 PNG다. 토벌 프레임은 246×192px, 나머지는 192×192px다. 초당 16프레임으로 재생한다. clips.json의 값은 프레임 수와 한 줄의 칸 수다. 물음표와 느낌표는 패널의 상태 표시다.

작업 모션은 원본 첫 프레임의 몸통을 고정하고, 원래 두 손과 사스마타를 한 레이어로 분리해 움직인다. 두 손의 연결을 유지하면서 17장의 동작이 이어진다. Pillow가 있으면 `python3 claude/assets/chiikawa/motion/hachiware/work-layers/compose.py`로 재합성하고, `--check`를 붙여 기존 파일과 대조할 수 있다.

© nagano / chiikawa committee. 그림 권리는 원저작자에게 있다.
