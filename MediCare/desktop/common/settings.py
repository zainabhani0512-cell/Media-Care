"""حفظ إعدادات صغيرة (آخر إيميل، عنوان السيرفر) في ملف JSON في فولدر المستخدم."""
import json
from pathlib import Path


class Settings:
    def __init__(self, app_name: str):
        self.path = Path.home() / f".medicare_{app_name}.json"
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str, default=""):
        return self.data.get(key, default)

    def set(self, key: str, value) -> None:
        self.data[key] = value
        try:
            self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
