"""Domain enums shared across models, schemas, and services."""

from enum import StrEnum


class DietType(StrEnum):
    """Supported user dietary preferences."""

    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class SpiceLevel(StrEnum):
    """Standard dish spice classification."""

    MILD = "mild"
    MEDIUM = "medium"
    HOT = "hot"
    EXTRA_HOT = "extra_hot"


class OrderStatus(StrEnum):
    """Supported order lifecycle states."""

    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class OutboxStatus(StrEnum):
    """Delivery state for transactional outbox events."""

    PENDING = "PENDING"
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"
