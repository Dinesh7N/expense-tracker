from pydantic import BaseModel


class CategoryBase(BaseModel):
    name: str
    icon: str | None = None
    parent_id: int | None = None
    exclude_from_analytics: bool = False


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(CategoryBase):
    pass


class CategoryOut(CategoryBase):
    id: int
    model_config = {"from_attributes": True}


class CategoryRuleBase(BaseModel):
    keyword: str
    category_id: int


class CategoryRuleCreate(CategoryRuleBase):
    pass


class CategoryRuleOut(CategoryRuleBase):
    id: int
    model_config = {"from_attributes": True}


class CategoryChildOut(CategoryOut):
    rules: list[CategoryRuleOut] = []


class CategoryWithRulesOut(CategoryOut):
    rules: list[CategoryRuleOut] = []
    children: list[CategoryChildOut] = []
