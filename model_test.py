"""교재 02의 실제 모델 다운로드 및 추론 확인."""
from sentiment.hf_model import get_classifier, normalize_prediction

if __name__ == "__main__":
    text = "오늘 정말 기분이 좋아요"
    result = normalize_prediction(get_classifier()(text, truncation=True, max_length=512))
    print({"input": text, **result})
