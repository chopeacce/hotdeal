# 미쿡집핫딜

미국 아마존 핫딜이랑 할인코드를 매시간 자동으로 모아서 보여주는 사이트예요.
모든 아마존 링크에는 `mikookzip-20` 태그가 자동으로 붙어요.

## 올리는 방법 (한 번만)

1. GitHub에서 새 저장소를 만들어요. 이름 예시: `hotdeal` (Public)
2. 이 폴더 안의 파일을 전부 업로드해요. `.github` 폴더도 꼭 같이 올려야 해요.
3. 저장소 **Settings → Pages** 에서 Source를 `Deploy from a branch`, 브랜치를 `main` / `(root)` 로 저장해요.
4. **Settings → Actions → General** 맨 아래 Workflow permissions를 `Read and write permissions` 로 바꿔요.
5. **Actions 탭 → "딜 수집 (매시간)" → Run workflow** 를 눌러 첫 수집을 돌려요.
6. 몇 분 뒤 `https://chopeacce.github.io/hotdeal/` 에서 확인해요.

이후에는 매시간 자동으로 딜이 업데이트돼요.

## 제목 한국어 번역 (선택)

Settings → Secrets and variables → Actions → New repository secret
- Name: `GEMINI_API_KEY`
- Value: Gemini API 키

넣으면 상품 제목이 한국어로 번역되고, 안 넣으면 영어 제목만 나와요.

## 파일 구조

- `index.html` 사이트 화면 (한국어 기본, EN 버튼으로 영어)
- `scripts/collect.py` 딜 수집기 (Slickdeals, DealNews, camelcamelcamel 피드)
- `data/my-deals.txt` 내가 직접 고른 딜 (미쿡집 PICK, 맨 위에 고정)
- `data/deals.json` 수집된 딜 (자동 갱신)
- `.github/workflows/collect.yml` 매시간 실행 설정

## 주의

- 가격은 24시간이 지나면 자동으로 내려가요. 아마존 어소시에이트 규정 때문이에요.
- 상품 이미지는 넣지 않았어요. 아마존 이미지는 공식 API로 받아야 규정에 맞아요.

## 내 추천 딜 넣기 (미쿡집 PICK)

GitHub에서 `data/my-deals.txt` 를 열고 연필 버튼으로 한 줄 추가한 다음 Commit 해요.

```
https://www.amazon.com/dp/B0XXXXXXXX | 할인코드 | 한 줄 소개
```

다음 수집 때 아마존 상품 사진, 제목, 가격이 자동으로 붙어서 맨 위에 떠요.
바로 보고 싶으면 Actions 탭에서 Run workflow 를 눌러요.
