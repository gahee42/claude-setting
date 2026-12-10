# 치이카와 상태 모션

| 상태 | 동작 | 그림 출처 |
|---|---|---|
| 작업 | 잡초를 쥔 손으로 뿌리를 당긴다. | [원작 만화](https://x.com/ngnchiikawa/status/1268956330552786944) |
| 수면 | 곰 인형을 안고 자며 숨을 내쉰다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/737443204/iPhone/sticker@2x.png) |
| 확인 | 고개를 기울이고 눈을 가늘게 뜬다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/838685755/iPhone/sticker_animation@2x.png) |
| 권한 | 입을 벌리고 울며 눈물을 떨어뜨린다. | [공식 스티커](https://stickershop.line-scdn.net/stickershop/v1/sticker/805188760/iPhone/sticker_animation@2x.png) |

개성 있게(B) 시안에서 내보낸 투명 PNG다. 프레임은 192×192px다. 초당 16프레임으로 재생한다. clips.json의 값은 프레임 수와 한 줄의 칸 수다. 물음표와 느낌표는 패널의 상태 표시다.

작업 프레임은 원본의 왼팔·손·잡초를 하나의 컷아웃(`grip.png`)으로 분리한다. 어깨를 축으로 잡초를 당기며 얼굴·오른손·발은 고정한다. 가려졌던 몸통 외곽만 바탕(`body.png`)에 복원했다. 수면·확인·권한 프레임은 기존 동작을 유지한다.

작업 아틀라스를 다시 만들려면 Pillow가 있는 환경에서 `python3 claude/assets/chiikawa/motion/chiikawa/work-layers/compose.py`를 실행한다. `--check`를 붙이면 쓰지 않고 비교한다.

© nagano / chiikawa committee. 그림 권리는 원저작자에게 있다.
