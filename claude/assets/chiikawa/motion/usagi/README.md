# 우사기 상태 모션

| 상태 | 동작 | 그림 출처 |
|---|---|---|
| 작업 | 우쿨렐레 줄을 두 번 튕긴다. | [원작 만화](https://x.com/ngnchiikawa/status/2073010064387109357) |
| 수면 | 풀밭에 누워 옆구리로 숨을 쉰다. | [원작 만화](https://x.com/ngnchiikawa/status/2097361577469256139) |
| 확인 | 팔짱을 끼고 “하아?” 하고 되묻는다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/805188764/iPhone/sticker_animation@2x.png) |
| 권한 | “우라라라!” 하며 두 앞발을 번갈아 움직인다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/805188761/iPhone/sticker_animation@2x.png) |

개성 있게(B) 시안에서 내보낸 투명 PNG다. 프레임은 192×192px다. 초당 16프레임으로 재생한다. clips.json의 값은 프레임 수와 한 줄의 칸 수다. 물음표와 느낌표는 패널의 상태 표시다.

작업 모션은 기준 프레임의 얼굴과 악기를 고정한다. 원본의 앞발을 잘라 어깨 축에서 두 번 돌린다. 앞발이 가린 악기 왼쪽 가장자리만 바탕에 한 번 그렸다. `work-layers/`의 `body.png` → `paw.png` → `shoulder.png` 순으로 합성한다. Pillow가 있는 환경에서 `python3 claude/assets/chiikawa/motion/usagi/work-layers/compose.py`로 작업 아틀라스를 다시 만든다. `--check`는 아틀라스를 쓰지 않고 확인한다.

© nagano / chiikawa committee. 그림 권리는 원저작자에게 있다.
