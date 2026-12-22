"""Diversify existing dev_seed menu_items across 230+ authentic Indian dishes.

Safety rules:
- NEVER touches `twiggy_genie_v1` (D0001..D3000) or `openstreetmap` rows.
- NEVER modifies any menu_item referenced by `order_items` or `cart_items`.
- Deterministic & idempotent (safe to re-run).
- Updates rows honestly with verification_status='estimated_diverse_catalog'.

Author: Aayush Dubey
"""

from __future__ import annotations

import asyncio
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any
from uuid import UUID

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_SRC = PROJECT_ROOT / "backend" / "src"
sys.path.insert(0, str(BACKEND_SRC))

from sqlalchemy import select, update  # noqa: E402

from twiggy.database.models.cart_item import CartItem  # noqa: E402
from twiggy.database.models.menu_item import MenuItem  # noqa: E402
from twiggy.database.models.order_item import OrderItem  # noqa: E402
from twiggy.database.session import dispose_engine, get_session_factory  # noqa: E402

# Tuple: (name, category, diet_type, is_jain_friendly, spice_int, price_inr, prep_min, allergens)
DishSpec = tuple[str, str, str, bool, int, int, int, list[str] | None]

CATALOG: list[DishSpec] = [
    # --- Desserts & Mithai (34 dishes) ---
    ("Rasgulla", "Desserts", "veg", True, 0, 120, 10, ["dairy"]),
    ("Bengali Sponge Rasgulla", "Desserts", "veg", True, 0, 140, 10, ["dairy"]),
    ("Kesar Rasmalai", "Desserts", "veg", True, 0, 160, 10, ["dairy", "tree_nut"]),
    ("Gulab Jamun", "Desserts", "veg", True, 0, 110, 10, ["dairy", "gluten"]),
    ("Kala Jamun", "Desserts", "veg", True, 0, 130, 10, ["dairy", "gluten"]),
    ("Desi Ghee Jalebi", "Desserts", "veg", True, 0, 110, 12, ["dairy", "gluten"]),
    ("Imarti", "Desserts", "veg", True, 0, 120, 12, ["dairy"]),
    ("Milk Cake", "Desserts", "veg", True, 0, 180, 10, ["dairy"]),
    ("Kalakand", "Desserts", "veg", True, 0, 170, 10, ["dairy", "tree_nut"]),
    ("Gajar Ka Halwa", "Desserts", "veg", False, 0, 160, 15, ["dairy", "tree_nut"]),
    ("Moong Dal Halwa", "Desserts", "veg", True, 0, 175, 15, ["dairy", "tree_nut"]),
    ("Kaju Katli", "Desserts", "veg", True, 0, 260, 10, ["tree_nut"]),
    ("Motichoor Ladoo", "Desserts", "veg", True, 0, 150, 10, ["dairy", "tree_nut"]),
    ("Besan Ladoo", "Desserts", "veg", True, 0, 140, 10, ["dairy"]),
    ("Soan Papdi", "Desserts", "veg", True, 0, 130, 10, ["dairy", "gluten"]),
    ("Malai Rabri", "Desserts", "veg", True, 0, 165, 10, ["dairy", "tree_nut"]),
    ("Malpua Rabri", "Desserts", "veg", True, 0, 180, 15, ["dairy", "gluten"]),
    ("Shahi Tukda", "Desserts", "veg", True, 0, 170, 12, ["dairy", "gluten", "tree_nut"]),
    ("Badam Phirni", "Desserts", "veg", True, 0, 145, 10, ["dairy", "tree_nut"]),
    ("Kesar Kheer", "Desserts", "veg", True, 0, 135, 10, ["dairy", "tree_nut"]),
    ("Kulfi Falooda", "Desserts", "veg", True, 0, 160, 12, ["dairy", "gluten"]),
    ("Matka Kulfi", "Desserts", "veg", True, 0, 110, 8, ["dairy", "tree_nut"]),
    ("Rajasthani Ghewar", "Desserts", "veg", True, 0, 220, 12, ["dairy", "gluten"]),
    ("Balushahi", "Desserts", "veg", True, 0, 120, 10, ["dairy", "gluten"]),
    ("Bengali Cham Cham", "Desserts", "veg", True, 0, 150, 10, ["dairy"]),
    ("Kesar Sandesh", "Desserts", "veg", True, 0, 160, 10, ["dairy"]),
    ("Mysore Pak", "Desserts", "veg", True, 0, 190, 10, ["dairy"]),
    ("Double Ka Meetha", "Desserts", "veg", True, 0, 165, 12, ["dairy", "gluten"]),
    ("Mathura Peda", "Desserts", "veg", True, 0, 150, 10, ["dairy"]),
    ("Khoya Barfi", "Desserts", "veg", True, 0, 160, 10, ["dairy", "tree_nut"]),
    ("Peanut Chikki Sundae", "Desserts", "veg", True, 0, 180, 10, ["dairy", "peanut"]),
    (
        "Walnut Brownie",
        "Desserts",
        "eggetarian",
        False,
        0,
        190,
        12,
        ["dairy", "gluten", "egg", "tree_nut"],
    ),
    ("Butterscotch Ice Cream", "Desserts", "veg", True, 0, 120, 5, ["dairy"]),
    ("Mango Ice Cream", "Desserts", "veg", True, 0, 130, 5, ["dairy"]),
    # --- Chaat & Street Food (25 dishes) ---
    ("Chole Bhature", "Chaat", "veg", False, 3, 180, 18, ["gluten"]),
    ("Punjabi Chole Kulche", "Chaat", "veg", False, 3, 170, 16, ["gluten"]),
    ("Pani Puri", "Chaat", "veg", False, 3, 80, 10, ["gluten"]),
    ("Dahi Puri", "Chaat", "veg", False, 2, 110, 10, ["dairy", "gluten"]),
    ("Sev Puri", "Chaat", "veg", False, 2, 100, 10, ["gluten"]),
    ("Bhel Puri", "Chaat", "veg", False, 2, 95, 10, ["peanut"]),
    ("Aloo Tikki Chaat", "Chaat", "veg", False, 3, 120, 14, ["dairy"]),
    ("Tamatar Chaat", "Chaat", "veg", True, 3, 110, 14, ["dairy"]),
    ("Palak Patta Chaat", "Chaat", "veg", True, 2, 130, 14, ["dairy"]),
    ("Raj Kachori", "Chaat", "veg", False, 2, 150, 12, ["dairy", "gluten"]),
    ("Papdi Chaat", "Chaat", "veg", False, 2, 115, 12, ["dairy", "gluten"]),
    ("Dahi Bhalla", "Chaat", "veg", True, 1, 120, 10, ["dairy"]),
    ("Pav Bhaji", "Chaat", "veg", False, 3, 160, 16, ["dairy", "gluten"]),
    ("Butter Pav Bhaji", "Chaat", "veg", False, 3, 180, 16, ["dairy", "gluten"]),
    ("Vada Pav", "Chaat", "veg", False, 3, 70, 10, ["gluten"]),
    ("Kutchi Dabeli", "Chaat", "veg", False, 2, 85, 10, ["gluten", "peanut"]),
    ("Samosa Chaat", "Chaat", "veg", False, 3, 110, 12, ["dairy", "gluten"]),
    ("Punjabi Samosa", "Chaat", "veg", False, 2, 60, 10, ["gluten"]),
    ("Aloo Kachori", "Chaat", "veg", False, 2, 90, 12, ["gluten"]),
    ("Khasta Kachori Sabzi", "Chaat", "veg", False, 3, 110, 14, ["gluten"]),
    ("Mirchi Vada", "Chaat", "veg", False, 4, 85, 12, []),
    ("Bread Pakora", "Chaat", "veg", False, 2, 75, 12, ["gluten"]),
    ("Paneer Pakora", "Chaat", "veg", True, 2, 140, 14, ["dairy"]),
    ("Moong Dal Chilla", "Chaat", "veg", True, 2, 130, 15, []),
    ("Paneer Kathi Roll", "Chaat", "veg", False, 3, 175, 16, ["dairy", "gluten"]),
    # --- Beverages & Drinks (26 dishes) ---
    ("Kulhad Lassi", "Beverages", "veg", True, 0, 95, 8, ["dairy"]),
    ("Sweet Punjabi Lassi", "Beverages", "veg", True, 0, 90, 8, ["dairy"]),
    ("Mango Lassi", "Beverages", "veg", True, 0, 120, 8, ["dairy"]),
    ("Masala Chaas", "Beverages", "veg", True, 1, 60, 6, ["dairy"]),
    ("Salted Buttermilk", "Beverages", "veg", True, 0, 55, 6, ["dairy"]),
    ("Nimbu Pani", "Beverages", "veg", True, 0, 55, 5, []),
    ("Fresh Lime Soda", "Beverages", "veg", True, 0, 75, 5, []),
    ("Aam Panna", "Beverages", "veg", True, 0, 85, 6, []),
    ("Jaljeera Cooler", "Beverages", "veg", True, 1, 65, 5, []),
    ("Kokum Sharbat", "Beverages", "veg", True, 0, 85, 5, []),
    ("Rose Milk", "Beverages", "veg", True, 0, 90, 6, ["dairy"]),
    ("Badam Milk", "Beverages", "veg", True, 0, 120, 8, ["dairy", "tree_nut"]),
    ("Kesar Thandai", "Beverages", "veg", True, 0, 130, 8, ["dairy", "tree_nut"]),
    ("Classic Cold Coffee", "Beverages", "veg", True, 0, 130, 8, ["dairy"]),
    ("Hazelnut Cold Coffee", "Beverages", "veg", True, 0, 160, 8, ["dairy", "tree_nut"]),
    ("Masala Chai", "Beverages", "veg", True, 1, 50, 8, ["dairy"]),
    ("Adrak Chai", "Beverages", "veg", True, 1, 55, 8, ["dairy"]),
    ("Kulhad Chai", "Beverages", "veg", True, 1, 60, 8, ["dairy"]),
    ("South Indian Filter Coffee", "Beverages", "veg", True, 0, 80, 8, ["dairy"]),
    ("Cappuccino", "Beverages", "veg", True, 0, 140, 8, ["dairy"]),
    ("Iced Lemon Tea", "Beverages", "veg", True, 0, 95, 6, []),
    ("Strawberry Milkshake", "Beverages", "veg", True, 0, 145, 8, ["dairy"]),
    ("Chocolate Milkshake", "Beverages", "veg", True, 0, 155, 8, ["dairy"]),
    ("Oreo Shake", "Beverages", "veg", True, 0, 165, 8, ["dairy", "gluten"]),
    ("Mango Shake", "Beverages", "veg", True, 0, 140, 8, ["dairy"]),
    ("Fresh Watermelon Juice", "Beverages", "veg", True, 0, 95, 6, []),
    # --- Starters & Tandoor (26 dishes) ---
    ("Paneer Tikka", "Starters", "veg", False, 3, 260, 20, ["dairy"]),
    ("Malai Paneer Tikka", "Starters", "veg", False, 2, 275, 20, ["dairy", "tree_nut"]),
    ("Achari Paneer Tikka", "Starters", "veg", False, 4, 265, 20, ["dairy"]),
    ("Hara Bhara Kabab", "Starters", "veg", False, 2, 220, 18, ["dairy"]),
    ("Dahi Ke Sholey", "Starters", "veg", False, 2, 240, 18, ["dairy", "gluten"]),
    ("Dahi Ke Kabab", "Starters", "veg", True, 2, 235, 18, ["dairy"]),
    ("Veg Seekh Kabab", "Starters", "veg", False, 3, 225, 18, []),
    ("Crispy Corn", "Starters", "veg", True, 3, 210, 16, []),
    ("Honey Chilli Potato", "Starters", "veg", False, 3, 195, 16, ["gluten"]),
    ("Chilli Paneer Dry", "Starters", "veg", False, 4, 245, 18, ["dairy", "soy", "gluten"]),
    ("Veg Manchurian Dry", "Starters", "veg", False, 3, 210, 18, ["soy", "gluten"]),
    ("Mushroom Tikka", "Starters", "veg", False, 3, 240, 20, ["dairy"]),
    ("Tandoori Soya Chaap", "Starters", "veg", False, 3, 230, 20, ["soy", "dairy"]),
    ("Malai Soya Chaap", "Starters", "veg", False, 2, 245, 20, ["soy", "dairy"]),
    ("Veg Spring Roll", "Starters", "veg", False, 2, 185, 15, ["gluten", "soy"]),
    ("Cheese Corn Balls", "Starters", "veg", True, 1, 210, 15, ["dairy", "gluten"]),
    ("Steamed Veg Momos", "Starters", "veg", False, 2, 130, 15, ["gluten"]),
    ("Tandoori Veg Momos", "Starters", "veg", False, 3, 170, 18, ["gluten", "dairy"]),
    ("Kurkure Veg Momos", "Starters", "veg", False, 3, 180, 18, ["gluten"]),
    ("Chicken Tikka", "Starters", "nonveg", False, 3, 310, 22, ["dairy"]),
    ("Malai Chicken Tikka", "Starters", "nonveg", False, 2, 325, 22, ["dairy", "tree_nut"]),
    ("Tandoori Chicken Half", "Starters", "nonveg", False, 3, 340, 25, ["dairy"]),
    ("Chicken Seekh Kabab", "Starters", "nonveg", False, 3, 295, 20, []),
    ("Chicken Lollipop", "Starters", "nonveg", False, 4, 290, 20, ["soy", "gluten"]),
    ("Fish Amritsari", "Starters", "nonveg", False, 3, 350, 22, ["fish"]),
    ("Prawn Koliwada", "Starters", "nonveg", False, 4, 410, 22, ["shellfish"]),
    # --- Main Course (34 dishes) ---
    ("Shahi Paneer", "Main Course", "veg", False, 2, 275, 22, ["dairy", "tree_nut"]),
    ("Kadai Paneer", "Main Course", "veg", False, 3, 270, 22, ["dairy"]),
    ("Paneer Butter Masala", "Main Course", "veg", False, 2, 280, 22, ["dairy", "tree_nut"]),
    ("Palak Paneer", "Main Course", "veg", False, 2, 260, 22, ["dairy"]),
    ("Matar Paneer", "Main Course", "veg", False, 2, 255, 20, ["dairy"]),
    ("Paneer Lababdar", "Main Course", "veg", False, 2, 285, 22, ["dairy", "tree_nut"]),
    ("Paneer Do Pyaza", "Main Course", "veg", False, 3, 265, 22, ["dairy"]),
    ("Paneer Bhurji", "Main Course", "veg", False, 3, 260, 18, ["dairy"]),
    ("Malai Kofta", "Main Course", "veg", False, 1, 290, 24, ["dairy", "tree_nut"]),
    ("Dal Makhani", "Main Course", "veg", False, 1, 240, 24, ["dairy"]),
    ("Dal Tadka", "Main Course", "veg", False, 2, 195, 18, ["dairy"]),
    ("Dal Fry", "Main Course", "veg", False, 2, 185, 18, ["dairy"]),
    ("Chana Masala", "Main Course", "veg", False, 3, 210, 20, []),
    ("Punjabi Chole", "Main Course", "veg", False, 3, 215, 20, []),
    ("Rajma Masala", "Main Course", "veg", False, 2, 205, 20, []),
    ("Aloo Gobhi", "Main Course", "veg", False, 2, 190, 18, []),
    ("Banarasi Dum Aloo", "Main Course", "veg", False, 3, 220, 22, ["dairy"]),
    ("Bhindi Masala", "Main Course", "veg", False, 2, 205, 18, []),
    ("Baingan Bharta", "Main Course", "veg", False, 3, 210, 20, []),
    ("Mix Veg Handi", "Main Course", "veg", False, 2, 230, 20, ["dairy"]),
    ("Mushroom Masala", "Main Course", "veg", False, 3, 245, 20, ["dairy"]),
    ("Navratan Korma", "Main Course", "veg", True, 1, 275, 22, ["dairy", "tree_nut"]),
    ("Jain Shahi Paneer", "Main Course", "jain", True, 1, 285, 22, ["dairy", "tree_nut"]),
    ("Jain Dal Tadka", "Main Course", "jain", True, 1, 205, 18, ["dairy"]),
    ("Jain Kadai Paneer", "Main Course", "jain", True, 2, 280, 22, ["dairy"]),
    ("Jain Malai Kofta", "Main Course", "jain", True, 1, 295, 24, ["dairy", "tree_nut"]),
    ("Butter Chicken", "Main Course", "nonveg", False, 2, 340, 25, ["dairy", "tree_nut"]),
    ("Chicken Curry", "Main Course", "nonveg", False, 3, 310, 24, []),
    ("Kadai Chicken", "Main Course", "nonveg", False, 4, 330, 24, ["dairy"]),
    ("Chicken Korma", "Main Course", "nonveg", False, 2, 345, 25, ["dairy", "tree_nut"]),
    ("Mutton Rogan Josh", "Main Course", "nonveg", False, 4, 410, 30, ["dairy"]),
    ("Egg Curry", "Main Course", "eggetarian", False, 3, 220, 20, ["egg"]),
    ("Egg Bhurji", "Main Course", "eggetarian", False, 3, 180, 15, ["egg"]),
    ("Goan Fish Curry", "Main Course", "nonveg", False, 3, 370, 25, ["fish"]),
    # --- South Indian (18 dishes) ---
    ("Masala Dosa", "South Indian", "veg", False, 2, 160, 15, []),
    ("Mysore Masala Dosa", "South Indian", "veg", False, 4, 185, 16, []),
    ("Rava Dosa", "South Indian", "veg", False, 2, 175, 16, ["gluten"]),
    ("Plain Dosa", "South Indian", "veg", True, 1, 120, 12, []),
    ("Butter Masala Dosa", "South Indian", "veg", False, 2, 180, 15, ["dairy"]),
    ("Paper Dosa", "South Indian", "veg", True, 1, 150, 14, []),
    ("Paneer Masala Dosa", "South Indian", "veg", False, 2, 205, 16, ["dairy"]),
    ("Ghee Roast Dosa", "South Indian", "veg", True, 1, 190, 15, ["dairy"]),
    ("Jain Sada Dosa", "South Indian", "jain", True, 1, 130, 12, []),
    ("Idli Sambar", "South Indian", "veg", True, 1, 110, 10, []),
    ("Rava Idli", "South Indian", "veg", True, 1, 130, 12, ["gluten"]),
    ("Ghee Podi Idli", "South Indian", "veg", True, 3, 145, 12, ["dairy"]),
    ("Medu Vada", "South Indian", "veg", True, 2, 115, 12, []),
    ("Onion Uttapam", "South Indian", "veg", False, 2, 155, 15, []),
    ("Mix Veg Uttapam", "South Indian", "veg", False, 2, 165, 15, []),
    ("Rava Upma", "South Indian", "veg", True, 1, 120, 12, ["gluten"]),
    ("Ven Pongal", "South Indian", "veg", True, 1, 140, 14, ["dairy", "tree_nut"]),
    ("Curd Rice", "South Indian", "veg", True, 1, 145, 12, ["dairy"]),
    # --- Chinese & Asian (16 dishes) ---
    ("Veg Hakka Noodles", "Chinese", "veg", False, 3, 210, 18, ["gluten", "soy"]),
    ("Schezwan Noodles", "Chinese", "veg", False, 4, 225, 18, ["gluten", "soy"]),
    ("Chilli Garlic Noodles", "Chinese", "veg", False, 4, 220, 18, ["gluten", "soy"]),
    ("Veg Fried Rice", "Chinese", "veg", False, 2, 200, 16, ["soy"]),
    ("Schezwan Fried Rice", "Chinese", "veg", False, 4, 215, 16, ["soy"]),
    ("Burnt Garlic Fried Rice", "Chinese", "veg", False, 2, 220, 16, ["soy"]),
    ("Paneer Fried Rice", "Chinese", "veg", False, 2, 235, 18, ["soy", "dairy"]),
    ("Veg Manchurian Gravy", "Chinese", "veg", False, 3, 225, 18, ["soy", "gluten"]),
    ("Chilli Paneer Gravy", "Chinese", "veg", False, 4, 255, 18, ["soy", "gluten", "dairy"]),
    ("Chilli Mushroom Gravy", "Chinese", "veg", False, 4, 245, 18, ["soy", "gluten"]),
    ("Sweet Corn Soup", "Chinese", "veg", True, 1, 130, 12, []),
    ("Hot and Sour Soup", "Chinese", "veg", False, 4, 140, 12, ["soy"]),
    ("Manchow Soup", "Chinese", "veg", False, 3, 145, 12, ["soy", "gluten"]),
    ("Chicken Hakka Noodles", "Chinese", "nonveg", False, 3, 250, 20, ["gluten", "soy"]),
    ("Chicken Fried Rice", "Chinese", "nonveg", False, 2, 245, 18, ["soy"]),
    ("Chilli Chicken Gravy", "Chinese", "nonveg", False, 4, 290, 20, ["soy", "gluten"]),
    # --- Biryani & Rice (16 dishes) ---
    ("Veg Dum Biryani", "Biryani", "veg", False, 3, 240, 24, ["dairy"]),
    ("Hyderabadi Veg Biryani", "Biryani", "veg", False, 4, 255, 25, ["dairy"]),
    ("Paneer Dum Biryani", "Biryani", "veg", False, 3, 275, 25, ["dairy"]),
    ("Soya Chaap Biryani", "Biryani", "veg", False, 3, 260, 24, ["soy", "dairy"]),
    ("Awadhi Veg Biryani", "Biryani", "veg", False, 2, 265, 24, ["dairy", "tree_nut"]),
    ("Chicken Dum Biryani", "Biryani", "nonveg", False, 3, 310, 28, ["dairy"]),
    ("Hyderabadi Chicken Biryani", "Biryani", "nonveg", False, 4, 330, 28, ["dairy"]),
    ("Lucknowi Chicken Biryani", "Biryani", "nonveg", False, 2, 335, 28, ["dairy", "tree_nut"]),
    ("Mutton Dum Biryani", "Biryani", "nonveg", False, 4, 395, 32, ["dairy"]),
    ("Egg Biryani", "Biryani", "eggetarian", False, 3, 250, 24, ["egg", "dairy"]),
    ("Jeera Rice", "Rice", "veg", True, 1, 145, 14, ["dairy"]),
    ("Steamed Basmati Rice", "Rice", "veg", True, 0, 125, 12, []),
    ("Peas Pulao", "Rice", "veg", True, 1, 165, 15, ["dairy"]),
    ("Kashmiri Pulao", "Rice", "veg", True, 0, 210, 18, ["dairy", "tree_nut"]),
    ("Lemon Rice", "Rice", "veg", True, 2, 160, 15, ["peanut"]),
    ("Tamarind Rice", "Rice", "veg", True, 2, 160, 15, ["peanut"]),
    # --- Breads & Roti (16 dishes) ---
    ("Tandoori Roti", "Breads", "veg", True, 0, 30, 8, ["gluten"]),
    ("Butter Roti", "Breads", "veg", True, 0, 38, 8, ["gluten", "dairy"]),
    ("Plain Naan", "Breads", "veg", True, 0, 50, 10, ["gluten", "dairy"]),
    ("Butter Naan", "Breads", "veg", True, 0, 60, 10, ["gluten", "dairy"]),
    ("Garlic Naan", "Breads", "veg", False, 1, 75, 10, ["gluten", "dairy"]),
    ("Cheese Garlic Naan", "Breads", "veg", False, 1, 95, 12, ["gluten", "dairy"]),
    ("Lachha Paratha", "Breads", "veg", True, 0, 65, 12, ["gluten", "dairy"]),
    ("Pudina Paratha", "Breads", "veg", True, 1, 70, 12, ["gluten", "dairy"]),
    ("Aloo Paratha", "Breads", "veg", False, 2, 95, 15, ["gluten", "dairy"]),
    ("Gobhi Paratha", "Breads", "veg", False, 2, 100, 15, ["gluten", "dairy"]),
    ("Paneer Paratha", "Breads", "veg", False, 2, 125, 15, ["gluten", "dairy"]),
    ("Missi Roti", "Breads", "veg", True, 1, 55, 10, ["gluten"]),
    ("Roomali Roti", "Breads", "veg", True, 0, 45, 8, ["gluten"]),
    ("Amritsari Kulcha", "Breads", "veg", False, 2, 120, 15, ["gluten", "dairy"]),
    ("Plain Kulcha", "Breads", "veg", True, 0, 55, 10, ["gluten", "dairy"]),
    ("Makki Ki Roti", "Breads", "veg", True, 0, 60, 12, ["dairy"]),
    # --- Thali, Combos & Fast Food (18 dishes) ---
    ("Jain Satvik Thali", "Thali", "jain", True, 1, 290, 22, ["dairy", "gluten"]),
    ("North Indian Deluxe Thali", "Thali", "veg", False, 2, 320, 24, ["dairy", "gluten"]),
    ("Maharaja Veg Thali", "Thali", "veg", False, 2, 380, 25, ["dairy", "gluten", "tree_nut"]),
    ("Mini Veg Thali", "Thali", "veg", False, 2, 220, 20, ["dairy", "gluten"]),
    ("South Indian Mini Meal", "Thali", "veg", True, 2, 240, 20, ["dairy"]),
    ("Dal Baati Churma", "Thali", "veg", True, 2, 295, 25, ["dairy", "gluten"]),
    ("Gujarati Thali", "Thali", "veg", True, 1, 310, 24, ["dairy", "gluten"]),
    ("Chole Bhature Combo", "Combos", "veg", False, 3, 210, 18, ["gluten", "dairy"]),
    ("Rajma Chawal Bowl", "Combos", "veg", False, 2, 185, 16, []),
    ("Kadhi Chawal Bowl", "Combos", "veg", False, 2, 180, 16, ["dairy"]),
    ("Dal Makhani Naan Combo", "Combos", "veg", False, 2, 240, 20, ["dairy", "gluten"]),
    ("Paneer Tikka Rice Bowl", "Combos", "veg", False, 3, 255, 20, ["dairy"]),
    ("Margherita Pizza", "Fast Food", "veg", False, 1, 249, 18, ["gluten", "dairy"]),
    ("Farmhouse Veg Pizza", "Fast Food", "veg", False, 2, 329, 20, ["gluten", "dairy"]),
    ("Paneer Tikka Pizza", "Fast Food", "veg", False, 3, 349, 20, ["gluten", "dairy"]),
    ("White Sauce Alfredo Pasta", "Fast Food", "veg", False, 1, 259, 18, ["gluten", "dairy"]),
    ("Classic Veg Burger", "Fast Food", "veg", False, 2, 139, 14, ["gluten", "dairy"]),
    ("Grilled Cheese Sandwich", "Fast Food", "veg", False, 1, 149, 12, ["gluten", "dairy"]),
]

SPICE_LABEL = {0: "mild", 1: "mild", 2: "medium", 3: "medium", 4: "hot", 5: "hot"}

# Key signature dishes guaranteed high coverage across cities
SIGNATURE_MUST_HAVE = {
    "Rasgulla",
    "Kesar Rasmalai",
    "Gulab Jamun",
    "Desi Ghee Jalebi",
    "Chole Bhature",
    "Pani Puri",
    "Aloo Tikki Chaat",
    "Kulhad Lassi",
    "Paneer Tikka",
    "Masala Dosa",
    "Classic Cold Coffee",
    "Veg Dum Biryani",
}


async def diversify() -> None:
    session_factory = get_session_factory()
    async with session_factory() as session:
        # Protect any menu_item referenced in carts or orders
        cart_refs = set((await session.execute(select(CartItem.menu_item_id))).scalars().all())
        order_refs = set((await session.execute(select(OrderItem.menu_item_id))).scalars().all())
        protected_ids: set[UUID] = cart_refs | order_refs

        rows = (
            await session.execute(
                select(MenuItem.id, MenuItem.restaurant_id)
                .where(MenuItem.data_source == "dev_seed")
                .order_by(MenuItem.restaurant_id, MenuItem.external_id)
            )
        ).all()

        by_rest: dict[UUID, list[UUID]] = defaultdict(list)
        for item_id, rest_id in rows:
            if item_id not in protected_ids:
                by_rest[rest_id].append(item_id)

        rng = random.Random(20261221)
        by_cat: dict[str, list[DishSpec]] = defaultdict(list)
        for spec in CATALOG:
            by_cat[spec[1]].append(spec)
        must_pool = [s for s in CATALOG if s[0] in SIGNATURE_MUST_HAVE]

        updates: list[dict[str, Any]] = []
        used_names: set[str] = set()

        for _rest_id, item_ids in by_rest.items():
            # Deterministic per-restaurant selection:
            # 1) Include 4 signature dishes (diverse across restaurants)
            # 2) Pick 1-2 from each category to guarantee broad variety (Sweets, Chaat,
            #    Beverages, Starters, Main Course, South Indian, Chinese, Biryani, Breads, Thali)
            # 3) Fill remaining slots randomly without duplicates inside this restaurant.
            chosen: list[DishSpec] = []
            chosen_names: set[str] = set()

            for sig in rng.sample(must_pool, k=min(4, len(must_pool))):
                if sig[0] not in chosen_names:
                    chosen.append(sig)
                    chosen_names.add(sig[0])

            for cat_name, cat_items in by_cat.items():
                take = 2 if cat_name in ("Desserts", "Chaat", "Beverages", "Main Course") else 1
                picks = rng.sample(cat_items, k=min(take, len(cat_items)))
                for p in picks:
                    if p[0] not in chosen_names:
                        chosen.append(p)
                        chosen_names.add(p[0])

            pool_remaining = [s for s in CATALOG if s[0] not in chosen_names]
            rng.shuffle(pool_remaining)
            while len(chosen) < len(item_ids) and pool_remaining:
                nxt = pool_remaining.pop()
                chosen.append(nxt)
                chosen_names.add(nxt[0])

            for idx, item_id in enumerate(item_ids):
                spec = chosen[idx % len(chosen)]
                name, cat, diet, is_jain, spice_int, base_price_inr, prep_min, allergens = spec
                # Small realistic price variation per restaurant (+/- 10-15%)
                delta = rng.randint(-15, 25)
                price_inr = max(30, base_price_inr + delta)
                dish_rating = round(rng.uniform(3.7, 4.9), 1)
                used_names.add(name)
                updates.append(
                    {
                        "id": item_id,
                        "name": name,
                        "description": f"{name} ({cat}) freshly prepared to order.",
                        "category": cat,
                        "diet_type": diet,
                        "is_jain_friendly": is_jain,
                        "spice_level": SPICE_LABEL[spice_int],
                        "spice_level_int": spice_int,
                        "price_paise": price_inr * 100,
                        "prep_time_minutes": prep_min,
                        "rating": dish_rating,
                        "allergens": allergens,
                        "verification_status": "estimated_diverse_catalog",
                    }
                )

        print(
            f"Updating {len(updates)} dev_seed menu_items across {len(by_rest)} restaurants "
            f"(protected={len(protected_ids)}, unique_catalog_dishes={len(used_names)})..."
        )
        for start in range(0, len(updates), 1000):
            batch = updates[start : start + 1000]
            await session.execute(update(MenuItem), batch)
            if (start + len(batch)) % 5000 == 0 or start + len(batch) == len(updates):
                print(f"  updated {start + len(batch)}/{len(updates)}")

        await session.commit()

    await dispose_engine()
    print(f"DONE! Catalog diversified with {len(used_names)} unique authentic Indian dishes.")


if __name__ == "__main__":
    asyncio.run(diversify())
