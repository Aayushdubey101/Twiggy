"""Locust load testing script for Twiggy V1 FastAPI backend.

Usage:
    locust -f evaluation/load/locustfile.py --host=http://127.0.0.1:8000
    # Headless 10-min style run:
    locust -f evaluation/load/locustfile.py --host=http://127.0.0.1:8000 --headless -u 200 -r 20 -t 2m

Optional LLM stress test (OFF by default to avoid saturating local Ollama):
    ENABLE_LLM_LOAD=1 locust -f evaluation/load/locustfile.py --host=http://127.0.0.1:8000
"""

from __future__ import annotations

import os
import random

from locust import HttpUser, between, task

ENABLE_LLM_LOAD = os.getenv("ENABLE_LLM_LOAD", "0") == "1"
CITIES = ["Prayagraj", "Lucknow", "Kanpur", "Varanasi"]
DISH_TERMS = ["paneer", "dosa", "biryani", "lassi", "paratha", "thali"]


class TwiggyUser(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self) -> None:
        self.city = random.choice(CITIES)
        self.token: str | None = None
        if ENABLE_LLM_LOAD:
            resp = self.client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": self.city, "budget": 1500},
                name="/api/eval/token",
            )
            if resp.status_code == 200:
                self.token = resp.json().get("token")

    @task(2)
    def health_live(self) -> None:
        self.client.get("/health/live", name="/health/live")

    @task(5)
    def search_restaurants(self) -> None:
        sort_by = random.choice(["rating", "popular"])
        self.client.get(
            f"/api/v1/restaurants?city={self.city}&diet=veg&sort_by={sort_by}&open_only=true&limit=10",
            name="/api/v1/restaurants",
        )

    @task(3)
    def search_dishes(self) -> None:
        term = random.choice(DISH_TERMS)
        self.client.get(
            f"/api/v1/restaurants/dishes/search?query={term}&city={self.city}&diet=veg&limit=8",
            name="/api/v1/restaurants/dishes/search",
        )

    @task(1)
    def genie_chat_optional(self) -> None:
        if not ENABLE_LLM_LOAD or not self.token:
            return
        self.client.post(
            "/api/v1/genie/chat",
            headers={"Authorization": f"Bearer {self.token}"},
            json={"message": "Show top veg restaurants here"},
            name="/api/v1/genie/chat",
        )
