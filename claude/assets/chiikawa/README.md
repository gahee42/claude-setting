# 세션 캐릭터 이미지

`side.py`는 터미널 2칸×1줄에 얼굴 중심의 투명 PNG를 그린다. 귀와 갈기를 보존하면서 빈 여백을 줄이고, 극장판 캐릭터는 얼굴 쪽으로 표시 영역을 좁혔다. 갑옷 3종과 파자마 파티즈는 이미지 전체를 쓴다. 한잎이·두잎이와 인어는 각각 한 쌍을 유지한다. 표시 영역은 `CHARACTER_CROPS`에 있으며, 이미지는 실행 중 다운로드하지 않는다.

## 공식 얼굴 그림

아래 캐릭터는 [공식 굿즈숍](https://chiikawamarket.jp/)의 캐릭터 분류용 투명 PNG다. 원본을 다시 그리지 않았으며, 터미널에서 바깥 여백만 줄인다. © nagano / chiikawa committee. 이미지 권리는 원저작자에게 있다. 카니는 원본 파일명과 별개로 기존 이름을 유지한다.

| 배정 순서 | 파일 | 캐릭터 | 원본 |
|---|---|---|---|
| 1 | chiikawa.png | 치이카와 | [01chiikawa.png](https://chiikawamarket.jp/cdn/shop/collections/01chiikawa.png?v=1766471514&width=175) |
| 2 | hachiware.png | 하치와레 | [02hachiware.png](https://chiikawamarket.jp/cdn/shop/collections/02hachiware.png?v=1766471495&width=175) |
| 3 | usagi.png | 우사기 | [03usagi.png](https://chiikawamarket.jp/cdn/shop/collections/03usagi.png?v=1766471469&width=175) |
| 4 | momonga.png | 모몽가 | [04momonga.png](https://chiikawamarket.jp/cdn/shop/collections/04momonga.png?v=1766471446&width=175) |
| 5 | kurimanju.png | 쿠리만쥬 | [05kurimanju.png](https://chiikawamarket.jp/cdn/shop/collections/05kurimanju.png?v=1766471420&width=175) |
| 6 | rakko.png | 랏코 | [06rakko.png](https://chiikawamarket.jp/cdn/shop/collections/06rakko.png?v=1766471399&width=175) |
| 7 | shisa.png | 시사 | [07sisa.png](https://chiikawamarket.jp/cdn/shop/collections/07sisa.png?v=1766471376&width=175) |
| 8 | kani.png | 카니 | [08furuhonya.png](https://chiikawamarket.jp/cdn/shop/collections/08furuhonya.png?v=1766471345&width=175) |
| 13 | anoko.png | 아노코 | [09anoko.png](https://chiikawamarket.jp/cdn/shop/collections/09anoko.png?v=1766471317&width=175) |
| 14 | dekatsuyo.png | 데카츠요 | [10dekatsuyo.png](https://chiikawamarket.jp/cdn/shop/collections/10dekatsuyo.png?v=1766471286&width=175) |
| 15 | ode.png | 오데 | [11ode.png](https://chiikawamarket.jp/cdn/shop/collections/11ode.png?v=1766471207&width=175) |
| 16 | goblin.png | 고블린 | [15goburin.png](https://chiikawamarket.jp/cdn/shop/collections/15goburin.png?v=1766470815&width=175) |

## 갑옷과 파자마 파티즈

아래 네 종류는 [애니메이션 공식 캐릭터 소개](https://www.anime-chiikawa.jp/chara.html)의 선택 버튼에서 노란 원·장식과 이름을 제거했다. 내장 `imagegen`으로 편집한 이미지이며 공식 원본 그대로는 아니다. 알파 투명도를 유지한 채 `sips -Z 112`로 줄인 112×112 PNG다. © ナガノ / ちいかわ製作委員会.

편집 프롬프트 세트: `background-extraction`으로 원본의 노란 원, 버튼 장식, 분리된 이름만 제거하고 캐릭터의 윤곽·표정·색·포즈·소품과 인원수를 유지한다. 완전한 투명 배경의 정사각형 중앙에 배치하고 새 그림자·글자·스티커 테두리는 만들지 않는다. 포셰트 갑옷과 라멘 갑옷은 투구 위의 노란 귀 모양 버튼 장식도 제거하도록 추가 편집했다. 노동 갑옷은 모서리에 남은 작은 점을 제거했다.

| 배정 순서 | 파일 | 캐릭터 | 원본 |
|---|---|---|---|
| 9 | pochette.png | 포셰트 갑옷 | [bt_chara_06.png](https://www.anime-chiikawa.jp/images/characters/bt_chara_06.png) |
| 10 | labor.png | 노동 갑옷 | [bt_chara_07.png](https://www.anime-chiikawa.jp/images/characters/bt_chara_07.png) |
| 11 | ramen.png | 라멘 갑옷 | [bt_chara_08.png](https://www.anime-chiikawa.jp/images/characters/bt_chara_08.png) |
| 12 | pajamas.png | 파자마 파티즈 | [bt_chara_11.png](https://www.anime-chiikawa.jp/images/characters/bt_chara_11.png) |

## 인어섬 극장판

아래 네 종류는 [인어섬 극장판 공식 캐릭터 소개](https://chiikawa.toho-movie.jp/atm/characters.html)의 선택 아이콘을 PNG 형식으로 변환한 것이다. 그림을 다시 그리지 않았다. 이름을 제외하고 얼굴이나 한 쌍의 머리가 보이도록 터미널에서 표시 영역을 지정한다. © ナガノ / 2026「映画ちいかわ」製作委員会.

| 배정 순서 | 파일 | 캐릭터 | 원본 | 표시 영역 x, y, 폭, 높이 |
|---|---|---|---|---|
| 17 | shimajiro.png | 시마지로 | [ch_icon_10.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_10.webp) | 62, 0, 126, 104 |
| 18 | siren.png | 세이렌 | [ch_icon_11.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_11.webp) | 0, 0, 190, 136 |
| 19 | hitohafutaba.png | 한잎이·두잎이 | [ch_icon_09.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_09.webp) | 0, 56, 252, 132 |
| 20 | mermaid.png | 인어 | [ch_icon_12.webp](https://chiikawa.toho-movie.jp/atm/img/ch_icon_12.webp) | 0, 84, 252, 100 |
