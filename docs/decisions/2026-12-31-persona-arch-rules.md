# 페르소나 아치 규칙

**작성** 2026-12-31 · **Status:** 사용자 최종 승인 (2026-12-31) · **이슈** hongikarchi/Archibe#641
**시안** https://claude.ai/artifact/DGVnanFQXJ2ZWiMaQJoMnT (비공개)
**바뀐 점 (2027-01-02, hongikarchi/Archibe#681)** 머리 장식은 덩굴과 풀만 보인다. 나머지 여섯 개는 화면에서만 숨겼다 (§3 머리, §5).
**바뀐 점 (2027-01-03)** 소품은 보드 이름과 같은 장소 기준을 쓴다 (§3 소품).
**코드** 규칙은 `backend/apps/recommendation/services/persona_arch.py`, 그림은 `frontend/src/components/archParts.tsx`

## 1. 이름
- **페르소나 아치** (persona arch): 페르소나 리포트마다 하나씩 만들어지는 아치.
- **기본 아치** (basic arch): 지금의 검은 아치.
- "내 아치", "나만의 아치"라고 쓰지 않는다.

## 2. 어디에 쓰나
| 아치 | 화면 |
|---|---|
| 페르소나 아치 | 페르소나 리포트, 결과 카드, 소셜과 프로필의 리포트 카드 |
| 기본 아치 | 검색, 채팅 결과, 로딩, 취향 발견, 빈 메시지, 리포트가 없는 보드 |

## 3. 만드는 방법
AI 그림이 아니라 미리 그린 부품을 규칙으로 합친다. 같은 데이터면 늘 같은 아치가 나온다.

### 입력
- 좋아한 건물 (`liked_ids` 중 `is_publishable = true`)의 `material_visual` 태그
- `axis_scores`의 `materiality`, `scale`, `energy`, `tradition` 점수. -1에서 +1이고, 아래의 15%는 0.15를 뜻한다. `confidence`는 쓰지 않는다.
- `final_report.dominant_materials`는 쓰지 않는다. 건물별 개수를 알 수 없기 때문이다.

### 몸통 (위에서부터 처음 맞는 것)
1. 좋아한 건물이 3개보다 적으면 **기본 아치**, 머리 장식 없음.
2. **뚜렷한 재료**가 있으면 그 재료. 조건을 모두 만족해야 한다.
   - 건물 2개 이상에 있다.
   - 좋아한 건물의 40% 이상에 있다. **벽돌과 흙은 25% 이상.**
   - 전체 건물 평균의 1.2배 이상이다.
   - `materiality`가 -0.15 이하면 자연 재료 중에서만, +0.15 이상이면 인공 재료 중에서만 고른다.
   - 여러 개면 평균의 배수가 가장 큰 것.
3. 뚜렷한 재료도 취향 점수도 없으면 **기본 아치**, 머리 장식 없음.
4. `materiality` +0.15 이상(인공)이거나 `tradition` +0.15 이상(실험적)이면 **컬러풀**, 한 가지 색.

   | | 역동적 (`energy` 0 이상) | 차분한 (`energy` 0 미만) |
   |---|---|---|
   | 실험적 +0.15 이상 | 산호 | 보라 |
   | 그 외 (인공) | 노랑 | 민트 |
5. 나머지는 **흰 회벽**.

자연 재료: 나무, 돌, 벽돌, 흙. 인공 재료: 콘크리트, 유리, 금속, 회벽.

### 머리 (위에서부터 처음 맞는 것, 하나만)
1. 정원 있는 건물 35% 이상: **흘러내린 덩굴**
2. 정원 있는 건물 20% 이상: **풀 조금**
3. 아래 중 점수가 가장 뚜렷한 것 하나: `tradition` -0.30 이하 **기와지붕**, `tradition` +0.30 이상 **안테나**, `scale` -0.30 이하 **굴뚝**
4. 아래 중 점수가 가장 뚜렷한 것 하나: `scale` +0.30 이상 **성곽**, `energy` +0.30 이상 **바람개비**, `energy` -0.30 이하 **새**
5. 없음

**2027-01-02부터 화면에는 1번과 2번만 보인다.** 서버는 3번과 4번도 전처럼 정해서 저장하고, 화면이 이 여섯 장식을 "없음"으로 읽는다. 사람마다 갖는 특별 아치(#652)가 머리 장식을 쓰게 되어 두 아치가 서로 달라 보이게 하려는 것이다. 되돌리려면 `frontend/src/utils/personaArch.ts`의 보이는 머리 목록에 다시 넣는다. 저장된 값과 그림은 그대로라 예전 리포트도 바로 돌아온다.

### 소품 (옆에 하나, 기본 아치에는 두지 않음)
소품은 보드 이름에 들어가는 장소를 그대로 따른다. 이름에 "사무실"이 있으면 스탠드 조명이 있고, 이름이 "건물"로 끝나면 소품이 없다 (2027-01-03 사용자 결정). 그 전에는 이름은 15%, 소품은 40%(집 70%)로 기준이 달라서 서로 어긋났다.

장소는 좋아한 건물의 `typology_primary`로 정한다.
- 좋아한 건물의 **25% 이상**. **집은 원래 많으므로 50% 이상.**
- 2곳 이상이고, 전체 건물에서 차지하는 평소 비율보다 낮지 않아야 한다.
- 여러 곳이 통과하면 하나만 고른다. 고르는 순서, 장소 목록과 평소 비율은 `backend/apps/recommendation/services/persona_place.py`에 있다.

| 소품 | 장소 |
|---|---|
| 우편함 | 집 |
| 그림 | 전시관 |
| 여행 가방 | 호텔, 식당, 와이너리 |
| 책 | 학교, 유치원 |
| 스탠드 조명 | 사무실, 은행 |
| 벤치 | 공공건물, 도서관, 극장, 쉼터, 추모관 |
| 공 | 체육관 |
| 종 | 예배당 |
| 교통 콘 | 기차역, 공항, 다리 |
| 작은 나무 | 공원 |

가게, 공장, 병원, 요양원, 주차장, 창고에는 소품이 없다. 가로등은 복합 건물의 소품이었는데 이름에 복합 건물이 없어서 새로 만드는 아치에는 나오지 않는다. 그림과 문구는 남겨 둔다.

소품은 머리와 상관없이 모든 페르소나 아치에 둔다.

### 모양
- 테두리 선 없음. 창문은 재료에 어울리는 색.
- 배경(하늘, 땅, 그림자)은 몸통에 맞춘 색. 리포트 화면도 같다.
- 아치와 배경색은 네 테마에서 같다. 회색 몸통은 기본 아치에만 쓴다.

## 4. 재료 태그 묶기
태그 하나는 위에서부터 처음 맞는 묶음 하나에만 넣는다. 한 건물에 같은 재료 태그가 여러 개여도 한 번만 센다.

| 묶음 | 들어가는 말 | 전체 건물 평균 |
|---|---|---|
| 금속 | steel, metal, aluminum/aluminium, iron, zinc, copper, brass, titanium, corten | 28.9% |
| 콘크리트 | concrete, cement | 29.7% |
| 유리 | glass, glazing, curtain wall | 42.7% |
| 벽돌 | brick | 10.1% |
| 흙 | earth, rammed, adobe, clay, terracotta, mud | 4.0% |
| 나무 | wood, timber, bamboo, oak, cedar, larch, pine, walnut, birch, cork, log | 37.5% |
| 돌 | stone, masonry, granite, marble, limestone, travertine, slate, rock, basalt | 25.2% |
| 회벽 | plaster, stucco, render | 12.4% |
| 정원 | vegetation, plant, greenery, green roof, green wall, tree, landscape, garden, grass, moss, ivy | 16.7% |

평균은 2026-12-31 개발용 건물 데이터(공개 가능한 36,864개) 기준이다. 건물 데이터가 크게 바뀌면 다시 계산한다.

## 5. 설명 문구
생김새가 아니라 **왜 그렇게 생겼는지**를 말한다 (2026-12-31 사용자 최종 승인). AI는 쓰지 않는다. 리포트 이름 아래, 결과 카드, 공유 문구에 쓴다.

- 몸통 문구 + 정원 문구 + 소품 문구를 빈칸 하나로 잇는다. 없는 것은 뺀다.
- 머리에서는 정원(덩굴, 풀)만 말한다 (2027-01-02). 기본 아치는 문구가 없다.
- 재료는 "유독"이라고 쓴다. 몸통은 평균과 비교해서 고르므로 "가장 많이"는 사실과 다를 수 있다.
- 공유하면 다른 사람도 읽으므로 "당신"이라고 쓰지 않는다.
- `plaster`는 회벽을 좋아한 경우와 뚜렷한 재료가 없는 경우에 같은 문구를 쓴다.
- 자르거나 말줄임하지 않는다.

| 부품 | ko | en |
|---|---|---|
| `wood` | 나무를 유독 좋아해서 나무 옷을 입었어요. | Extra fond of wood, so it wears a wooden coat. |
| `stone` | 돌을 유독 좋아해서 돌을 차곡차곡 쌓았어요. | Extra fond of stone, so it's stacked stone by stone. |
| `brick` | 벽돌을 유독 좋아해서 한 장씩 쌓아 올렸어요. | Extra fond of brick, so it's laid brick by brick. |
| `earth` | 흙을 유독 좋아해서 흙을 꾹꾹 다졌어요. | Extra fond of earth, so it's pressed layer by layer. |
| `concrete` | 콘크리트를 유독 좋아해서 단단하게 굳혔어요. | Extra fond of concrete, so it set good and solid. |
| `glass` | 유리를 유독 좋아해서 투명하게 반짝여요. | Extra fond of glass, so it sparkles crystal clear. |
| `metal` | 금속을 유독 좋아해서 금속 갑옷을 입었어요. | Extra fond of metal, so it wears metal armor. |
| `plaster` | 여러 재료를 두루 좋아해서 하얀 벽을 골랐어요. | Fond of all kinds of materials, so it chose a white wall. |
| `sunny` | 인공 재료와 역동적인 쪽에 끌려서 노란색이 됐어요. | Drawn to the man-made and dynamic, so it turned yellow. |
| `mint` | 인공 재료와 차분한 쪽에 끌려서 민트색이 됐어요. | Drawn to the man-made and calm, so it turned mint. |
| `coral` | 실험적이고 역동적인 쪽에 끌려서 산호색이 됐어요. | Drawn to the experimental and dynamic, so it turned coral. |
| `violet` | 실험적이고 차분한 쪽에 끌려서 보라색이 됐어요. | Drawn to the experimental and calm, so it turned violet. |

| 부품 | ko | en |
|---|---|---|
| `vine` | 정원이 있는 곳을 자주 골라서 덩굴이 자랐어요. | Often picks places with gardens, so vines grew all over. |
| `little` | 정원도 종종 골라서 풀이 조금 돋았어요. | Picks a garden now and then, so a little grass sprouted. |

| 부품 | ko | en |
|---|---|---|
| `mailbox` | 집을 유난히 많이 골라서 우편함을 세웠어요. | Picks homes again and again, so it put up a mailbox. |
| `easel` | 전시관을 자주 골라서 그림을 놓았어요. | Often picks museums, so it set out a painting. |
| `suitcase` | 호텔이나 식당을 자주 골라서 여행 가방을 챙겼어요. | Often picks hotels or restaurants, so it packed a suitcase. |
| `books` | 학교 건물을 자주 골라서 책을 쌓아 뒀어요. | Often picks schools, so it piled up some books. |
| `lamp` | 사무실을 자주 골라서 스탠드를 켜 뒀어요. | Often picks offices, so it left a lamp on. |
| `bench` | 함께 쓰는 곳을 자주 골라서 벤치를 놓았어요. | Often picks places we share, so it set out a bench. |
| `ball` | 운동하는 곳을 자주 골라서 공을 가져왔어요. | Often picks places for sports, so it brought a ball. |
| `bell` | 기도하는 곳을 자주 골라서 종을 달았어요. | Often picks places of prayer, so it hung a bell. |
| `cone` | 역이나 다리를 자주 골라서 교통 콘을 세웠어요. | Often picks stations or bridges, so it put out a traffic cone. |
| `plant` | 공원을 자주 골라서 작은 나무를 심었어요. | Often picks parks, so it planted a small tree. |
| `streetlamp` | 복합 건물을 자주 골라서 가로등을 켰어요. | Often picks mixed-use buildings, so it lit a street lamp. |

## 6. 예전 리포트와 다시 만들기
- 예전 리포트에도 같은 규칙으로 준다. AI 호출은 없다.
- 취향 막대가 옛날 형식인 리포트는 점수가 없는 것으로 본다. 뚜렷한 재료가 있으면 그 재료, 없으면 기본 아치. 이때 기와, 굴뚝, 안테나는 나오지 않는다.
- 리포트를 다시 만들면 페르소나 아치와 설명도 다시 정한다.

## 7. 앱에서
- 리포트를 만들 때 서버가 부품을 정해 `Project.persona_arch`에 저장한다. 화면을 열 때는 건물 데이터를 다시 읽지 않는다.
- 값이 없거나 모르는 몸통이면 기본 아치를 그린다. 모르는 머리 장식이나 소품은 빼고 그린다.
- 예전 리포트는 `manage.py backfill_persona_arch`로 채운다. `--dry-run`은 결과만 보여주고, `--all`은 이미 있는 아치도 다시 정한다.
- 재료 이름은 단어 단위로 맞춘다. 예를 들어 `loggia`는 나무(`log`)로, `street furniture`는 정원(`tree`)으로 세지 않는다. `plywood`, `sandstone`, `planting` 같은 말은 센다.
- 기준 숫자는 가상 사용자 2,000명의 추정치로 정했다. 실제 리포트가 쌓이면 다시 본다.
