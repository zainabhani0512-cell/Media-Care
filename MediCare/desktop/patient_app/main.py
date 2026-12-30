"""نقطة تشغيل تطبيق المريض (Tkinter)."""
import os
import tkinter as tk

from common import theme, workers
from common.api_client import DEFAULT_BASE_URL, ApiClient
from common.login_page import LoginPage
from common.settings import Settings
from patient_app.dashboard_page import DashboardPage


class App(tk.Tk):
    def __init__(self, base_url: str | None = None):
        super().__init__()
        self.title("MediCare — واجهة المريض")
        self.geometry("1040x720")
        self.minsize(900, 620)
        theme.setup(self)
        workers.install(self)

        settings = Settings("patient")
        url = base_url or os.environ.get("MEDICARE_API_URL") or settings.get("server", DEFAULT_BASE_URL)
        self.api = ApiClient(url)

        self.login = LoginPage(self, self.api, settings, self.show_dashboard, expected_role="patient")
        self.dashboard = DashboardPage(self, self.api, on_logout=self.logout,
                                       on_expired=lambda: self.to_login("انتهت الجلسة، سجّل دخولك تاني."))
        self.login.pack(fill="both", expand=True)

    def show_dashboard(self):
        self.login.pack_forget()
        self.dashboard.pack(fill="both", expand=True)
        self.dashboard.start()

    def logout(self):
        self.dashboard.stop()
        if self.api.token:
            workers.run_async(self.api.revoke, (self.api.token,))
        self.to_login("")

    def to_login(self, message: str):
        self.dashboard.stop()
        self.api.token = None
        self.dashboard.pack_forget()
        self.login.pack(fill="both", expand=True)
        self.login.reset(message)


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
