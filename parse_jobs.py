import json
import os
import re
from datetime import datetime
import requests
from bs4 import BeautifulSoup

LINKS_FILE = "links.txt"
OUTPUT_FILE = "jobs.json"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

def fetch_text(url: str) -> str:
    try:
        res = requests.get(url, headers=HEADERS, timeout=15)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
        return text[:8000]
    except Exception as e:
        return f"FETCH_ERROR: {e}"

def extract_with_gemini(url: str, page_text: str) -> dict:
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
    prompt = f"""
아래 채용 공고 텍스트에서 정보를 추출해 순수 JSON으로만 응답하세요. (마크다운 코드블록 금지)
규칙:
- careerType: "intern" 또는 "entry" (경력무관/신입은 "entry", 인턴/체험형/전환형 인턴은 "intern")
- beautyFit: 뷰티/화장품 직접이면 "high", 패션/라이프 인접이면 "mid", 그 외 "low"
- englishRequired: 영어 점수/토익/오픽/영어 회화가 필수면 true, 무관/우대면 false
- commuteMin: 서울 잠실역 기준 대중교통 예상 이동시간(분, 숫자만). 주소가 없으면 45로 추정.
- deadline: "YYYY-MM-DD" 형식. 상시채용이면 오늘 기준 30일 뒤 날짜.

필수 JSON 키:
{{
  "company": "회사명",
  "title": "공고명/직무",
  "careerType": "intern",
  "deadline": "2027-01-15",
  "status": "interest",
  "commuteMin": 35,
  "beautyFit": "high",
  "englishRequired": false,
  "platform": "사람인|잡코리아|코공고|링커리어|기타",
  "url": "{url}",
  "memo": "근무지 및 핵심 우대사항 한 줄 요약"
}}

공고 텍스트:
{page_text}
"""
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    res = requests.post(endpoint, json=payload, timeout=30)
    res.raise_for_status()
    raw = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.IGNORECASE)
    return json.loads(raw)

def main():
    if not os.path.exists(LINKS_FILE):
        print("links.txt 파일이 없습니다.")
        return

    with open(LINKS_FILE, "r", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip().startswith("http")]

    existing = []
    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            existing = json.load(f)

    existing_urls = {j.get("url") for j in existing}
    today = datetime.now().strftime("%Y-%m-%d")

    for url in urls:
        if url in existing_urls:
            continue
        text = fetch_text(url)
        if text.startswith("FETCH_ERROR"):
            print(f"[스킵 - 차단/오류] {url} -> {text}")
            continue
        try:
            job = extract_with_gemini(url, text)
            if job.get("englishRequired"):
                print(f"[제외 - 영어 필수] {job.get('company')} - {job.get('title')}")
                continue
            job["id"] = f"auto-{abs(hash(url))}"
            job["addedAt"] = today
            job.pop("englishRequired", None)
            existing.append(job)
            print(f"[추가 완료] {job.get('company')} - {job.get('title')}")
        except Exception as e:
            print(f"[파싱 실패] {url} -> {e}")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
