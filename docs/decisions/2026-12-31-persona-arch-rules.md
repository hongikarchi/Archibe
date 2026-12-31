# 페르소나 아치 규칙

**작성** 2026-12-31 · **Status:** 사용자 최종 승인 (2026-12-31) · **이슈** hongikarchi/Archibe#641
**시안** https://claude.ai/artifact/DGVnanFQXJ2ZWiMaQJoMnT (비공개)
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

### 소품 (옆에 하나, 기본 아치에는 두지 않음)
좋아한 건물의 `program`이 아래 종류 중 하나에 몰려 있으면 그 소품을 둔다. 2개 이상, 좋아한 건물의 40% 이상, 전체 평균의 1.2배 이상이어야 하고, 여러 개면 평균의 배수가 가장 큰 것을 고른다.

| 소품 | `program` (전체 건물 중 비율) |
|---|---|
| 우편함 | Housing (40.2%) |
| 그림 | Museum (5.8%) |
| 여행 가방 | Hospitality (7.6%) |
| 책 | Education (6.8%) |
| 스탠드 조명 | Office (7.7%) |
| 벤치 | Public (9.3%) |
| 공 | Sports (2.1%) |
| 종 | Religion (1.9%) |
| 교통 콘 | Transport (1.2%), Infrastructure (1.2%) |
| 작은 나무 | Landscape (3.4%) |
| 가로등 | Mixed Use (4.6%) |

Healthcare와 Other에는 소품이 없다.

소품은 머리와 상관없이 모든 페르소나 아치에 둔다. 집은 원래 많으므로 **우편함만 70% 이상**일 때 둔다.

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

## 5. 설명 한 줄
소품이 있으면 뒤에 붙인다: "유리로 된 몸통에 성곽이 있고, 옆에 스탠드 조명을 둔 아치예요."

그림과 같은 부품으로 만든다. 리포트 이름 아래와 공유 문구에 쓴다.
- "돌을 쌓은 몸통에 흘러내린 덩굴 정원이 있는 아치예요." / "An arch with a stone body and a hanging vine garden."
- "콘크리트 몸통의 아치예요." / "An arch with a concrete body."
- 전체 문구는 화면 코드의 `personaArchSentence`.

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
