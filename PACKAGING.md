# 배포 가이드 (Packaging & Distribution)

비전공자도 쓸 수 있게 배포하는 두 가지 방법입니다.

---

## A. 오프라인 실행 파일 (.exe) — 파일로 나눠줄 때

인터넷 없이 동작하고, 사용자가 올린 이미지가 PC 밖으로 나가지 않습니다.
**Windows에서** 빌드해야 합니다 (Python이 깔린 PC 하나면 됨).

### 빌드 (개발자가 1회)

```bat
git clone <repo-url>
cd SEM-analyzer
build.bat
```

`build.bat`이 가상환경 생성 → 의존성 설치 → PyInstaller 빌드까지 자동으로 합니다.
몇 분 뒤 결과물:

```
dist\SEM-analyzer\SEM-analyzer.exe   ← 실행 파일
dist\SEM-analyzer\ ...               ← 같이 있어야 하는 폴더
```

### 배포 & 사용 (비전공자)

1. `dist\SEM-analyzer` **폴더 전체**를 zip으로 압축해 전달 (USB·메신저 등).
2. 받은 사람은 압축을 풀고 **`SEM-analyzer.exe` 더블클릭**.
3. 검은 콘솔 창이 뜨고 잠시 후 브라우저에 앱이 자동으로 열립니다.
   - 창에 "이 창을 닫으면 종료됩니다" 안내가 나옵니다 — 쓰는 동안 닫지 마세요.

> ⚠️ `.exe` 하나만 떼어내면 동작하지 않습니다. **폴더 통째로** 주고받아야 합니다(onedir 방식).
> Windows SmartScreen 경고가 뜨면 "추가 정보 → 실행"으로 진행하면 됩니다(서명 안 된 자체 빌드라서 그렇습니다).

---

## B. 웹 링크 — 그냥 링크로 써보게 할 때

설치가 전혀 필요 없습니다. 링크만 클릭하면 됩니다.
단, 사용자가 올린 이미지가 서버를 거치므로 **미발표 연구 데이터에는 부적합**합니다.

### Streamlit Community Cloud (무료)

1. 이 저장소를 GitHub에 push 합니다.
   ```bash
   gh repo create SEM-analyzer --public --source=. --remote=origin --push
   ```
2. <https://share.streamlit.io> 접속 → GitHub 로그인.
3. **New app** → 저장소 / 브랜치 / `app.py` 선택 → **Deploy**.
4. 몇 분 뒤 `https://<이름>.streamlit.app` URL이 나옵니다. 이 링크를 공유하면 끝.

`requirements.txt`는 이미 클라우드용으로 맞춰져 있습니다
(`opencv-python-headless` 사용 — GUI 라이브러리 없이 동작).

---

## 참고: 개발자용 로컬 실행

```bash
streamlit run app.py
```
