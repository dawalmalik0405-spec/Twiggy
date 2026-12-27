from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas import Allergen, City


class RestaurantFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    city: City | None = None
    q: str = Field("", max_length=120)
    cuisine: str | None = Field(None, min_length=1, max_length=80)
    veg: bool = False
    diet: Literal["veg", "egg", "nonveg", "jain", "eggetarian"] | None = None
    exclude_allergens: list[Allergen] = Field(default_factory=list, max_length=7)
    max_price: int | None = Field(None, ge=0)
    min_rating: float = Field(0, ge=0, le=5)
    max_eta: int | None = Field(None, ge=0)
    spice_level: int | None = Field(None, ge=0, le=5)
    price_band: int | None = Field(None, ge=1, le=4)
    open_only: bool = False
    sort: Literal[
        "recommended", "rating", "eta", "distance", "price_asc", "price_desc"
    ] = "recommended"
    page: int = Field(1, ge=1)
    page_size: int = Field(12, ge=1, le=50)


class CityList(BaseModel):
    cities: list[City]


class RestaurantInfo(BaseModel):
    id: str
    name: str
    city: City
    cuisine: str
    rating: float
    is_open: bool
    price_band: int
    distance_km: float


class RestaurantDetails(RestaurantInfo):
    open_hours: str
    location_source: Literal["default_address", "city_center"]
    eta_minutes: int | None


class RestaurantResult(RestaurantInfo):
    eta_minutes: int
    min_price: int
    max_price: int
    matching_dishes: int
    cheapest_dish: str


class RestaurantPage(BaseModel):
    city: City
    location_source: Literal["default_address", "city_center"]
    cuisines: list[str]
    restaurants: list[RestaurantResult]
    total: int
    page: int
    page_size: int


class MenuFilters(RestaurantFilters):
    page_size: int = Field(50, ge=1, le=50)


class DishResult(BaseModel):
    id: str
    name: str
    restaurant_id: str
    restaurant: RestaurantInfo
    price: int
    rating: float
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    allergens: list[Allergen]
    spice_level: int
    prep_minutes: int
    eta_minutes: int
    blocked_reason: str | None


class DishPage(BaseModel):
    city: City
    location_source: Literal["default_address", "city_center"]
    dishes: list[DishResult]
    total: int
    page: int
    page_size: int


class MenuPage(DishPage):
    restaurant: RestaurantDetails


class SearchPage(RestaurantPage):
    dishes: list[DishResult]
    dish_total: int
