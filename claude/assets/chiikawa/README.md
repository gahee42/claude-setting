# 세션 캐릭터 이미지

[애니메이션 공식 캐릭터 소개](https://www.anime-chiikawa.jp/chara.html)의 캐릭터 선택 버튼에서 노란 원·장식과 이름을 제거한 투명 PNG다. 내장 `imagegen`으로 편집한 이미지이며 공식 원본 그대로는 아니다. © ナガノ / ちいかわ製作委員会. 이미지 권리는 원저작자에게 있다.

`side.py`는 터미널 2칸×1줄에 캐릭터를 그린다. 애니메이션 버튼 12종은 알파 투명도를 유지해 112×112로 줄였으며 이미지 전체를 표시한다. 추가 캐릭터는 아래 출처의 이미지를 쓰며, `CHARACTER_CROPS`에 표시 영역을 따로 정한다. 실행 중에는 다운로드하지 않는다.

편집 프롬프트: 노란 원·버튼 장식·분리된 이름만 제거하고 캐릭터의 윤곽·표정·색·포즈·소품과 인원수를 유지한다. 실제 투명 배경의 정사각형 중앙에 배치하고 새 그림자·글자·테두리는 만들지 않는다. 포셰트·라멘 갑옷의 노란 귀 모양 장식과 노동 갑옷 모서리의 점도 제거했다. 생성 결과는 `sips -Z 112`로 축소했다.

원본 주소: `https://www.anime-chiikawa.jp/images/characters/bt_chara_NN.png`

| 배정 순서 | 파일 | 캐릭터 | NN |
|---|---|---|---|
| 1 | chiikawa.png | 치이카와 | 01 |
| 2 | hachiware.png | 하치와레 | 02 |
| 3 | usagi.png | 우사기 | 03 |
| 4 | momonga.png | 모몽가 | 04 |
| 5 | kurimanju.png | 쿠리만쥬 | 05 |
| 6 | rakko.png | 랏코 | 09 |
| 7 | shisa.png | 시사 | 10 |
| 8 | kani.png | 카니 | 12 |
| 9 | pochette.png | 포셰트 갑옷 | 06 |
| 10 | labor.png | 노동 갑옷 | 07 |
| 11 | ramen.png | 라멘 갑옷 | 08 |
| 12 | pajamas.png | 파자마 파티즈 | 11 |

## 추가 캐릭터

13~16번은 [공식 굿즈숍](https://chiikawamarket.jp/)의 캐릭터 분류용 PNG다. 얼굴 전체를 표시한다. © nagano / chiikawa committee.

| 배정 순서 | 파일 | 캐릭터 | 원본 |
|---|---|---|---|
| 13 | anoko.png | 아노코 | [09anoko.png](https://chiikawamarket.jp/cdn/shop/collections/09anoko.png?v=1766471317&width=175) |
| 14 | dekatsuyo.png | 데카츠요 | [10dekatsuyo.png](https://chiikawamarket.jp/cdn/shop/collections/10dekatsuyo.png?v=1766471286&width=175) |
| 15 | ode.png | 오데 | [11ode.png](https://chiikawamarket.jp/cdn/shop/collections/11ode.png?v=1766471207&width=175) |
| 16 | goblin.png | 고블린 | [15goburin.png](https://chiikawamarket.jp/cdn/shop/collections/15goburin.png?v=1766470815&width=175) |

17~20번은 [인어섬 극장판 공식 캐릭터 소개](https://chiikawa.toho-movie.jp/atm/characters.html)의 선택 아이콘을 PNG 형식으로 변환한 것이다. 그림을 다시 그리지 않았다. 이름을 제외하고 얼굴이나 캐릭터 쌍이 보이도록 터미널에서 표시 영역을 지정한다. © ナガノ / 2026「映画ちいかわ」製作委員会.

| 배정 순서 | 파일 | 캐릭터 | 원본 | 표시 영역 x, y, 폭, 높이 |
|---|---|---|---|---|
| 17 | shimajiro.png | 시마지로 | [ch_icon_10.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_10.webp) | 64, 0, 128, 120 |
| 18 | siren.png | 세이렌 | [ch_icon_11.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_11.webp) | 0, 0, 196, 180 |
| 19 | hitohafutaba.png | 한잎이·두잎이 | [ch_icon_09.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_09.webp) | 0, 48, 252, 192 |
| 20 | mermaid.png | 인어 | [ch_icon_12.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_12.webp) | 0, 80, 252, 144 |
