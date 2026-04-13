from pydantic import BaseModel


class SpendingByCategory(BaseModel):
    category_id: int | None
    category_name: str
    total: float
    percentage: float


class MonthlyTrend(BaseModel):
    month: str
    total: float
    by_holder: dict[str, float]


class HolderComparison(BaseModel):
    holder_name: str
    total: float
    domestic: float


class TopMerchant(BaseModel):
    description: str
    total: float
    count: int


class CardComparison(BaseModel):
    by_holder: list[HolderComparison]
    international_total: float


class DashboardSummary(BaseModel):
    total_spend: float
    avg_monthly_spend: float
    top_category: str | None
    transaction_count: int
    month_count: int
