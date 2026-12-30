"""شكل موحد للأخطاء في الـ API: أي خطأ بيرجع JSON زي {"detail": "..."} مع كود الحالة."""


class ApiError(Exception):
    def __init__(self, status_code: int, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
