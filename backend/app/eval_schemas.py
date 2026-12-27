from pydantic import BaseModel, ConfigDict, Field, field_validator

from .schemas import Allergen, City, Diet


class EvaluationProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diet: Diet
    city: City
    allergens: list[Allergen] = Field(default_factory=list, max_length=7)
    budget: int = Field(500, strict=True, gt=0, le=9007199254740991)

    @field_validator("allergens")
    @classmethod
    def unique_allergens(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("Duplicate allergen")
        return values


class EvaluationToken(BaseModel):
    token: str
