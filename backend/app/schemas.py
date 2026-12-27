from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Diet = Literal["veg", "nonveg", "jain", "eggetarian"]
Allergen = Literal["peanut", "tree_nut", "dairy", "gluten", "egg", "soy", "shellfish"]


class PartialUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("Supply at least one field")
        for key in self.model_fields_set:
            if getattr(self, key) is None and key != "phone":
                raise ValueError("Only phone may be cleared with null")
        return self


class ProfileUpdate(PartialUpdate):
    name: str | None = Field(None, min_length=2, max_length=80)
    email: EmailStr | None = None
    phone: str | None = Field(None, pattern=r"^(?:\+91)?[0-9]{10}$")
    city: City | None = None


class PreferenceUpdate(PartialUpdate):
    diet: Diet | None = None
    allergens: list[Allergen] | None = Field(None, max_length=7)
    budget: int | None = Field(None, strict=True, gt=0, le=9007199254740991)

    @field_validator("allergens")
    @classmethod
    def unique_allergens(cls, values):
        if values is not None and len(values) != len(set(values)):
            raise ValueError("Duplicate allergen")
        return values


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=128)
    city: City

    @field_validator("name", "email", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def reject_blank(cls, password: SecretStr):
        if not password.get_secret_value().strip():
            raise ValueError("Password cannot be blank")
        return password


class RegisteredUser(BaseModel):
    id: str
    name: str
    email: EmailStr
    city: City


class ApiError(BaseModel):
    code: str
    message: str


AddressText = Annotated[str, Field(min_length=1, max_length=140)]
PostalCode = Annotated[str, Field(pattern=r"^[1-9][0-9]{5}$")]


class AddressOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    lat: float | None = Field(None, strict=True, ge=-90, le=90)
    lng: float | None = Field(None, strict=True, ge=-180, le=180)
    make_default: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def coordinate_pair(self):
        supplied = self.model_fields_set & {"lat", "lng"}
        if len(supplied) == 1 or (self.lat is None) != (self.lng is None):
            raise ValueError("Supply or clear both coordinates together")
        return self


class AddressCreate(AddressOptions):
    label: AddressText
    house: AddressText
    line: AddressText
    locality: AddressText
    city: City
    postal: PostalCode


class AddressUpdate(AddressOptions):
    label: AddressText | None = None
    house: AddressText | None = None
    line: AddressText | None = None
    locality: AddressText | None = None
    city: City | None = None
    postal: PostalCode | None = None

    @model_validator(mode="after")
    def changes(self):
        fields = self.model_fields_set - {"make_default"}
        if not fields and not self.make_default:
            raise ValueError("Supply a change")
        if any(getattr(self, key) is None for key in fields - {"lat", "lng"}):
            raise ValueError("Required address fields cannot be cleared")
        return self


class ProfileAddress(BaseModel):
    id: str
    label: str
    house: str
    line: str
    locality: str
    city: City
    postal: str
    lat: float | None = None
    lng: float | None = None


class AddressBook(BaseModel):
    addresses: list[ProfileAddress]
    default_address_id: str | None


class Profile(RegisteredUser, AddressBook):
    phone: str | None
    diet: Diet | None
    allergens: list[str]
    budget: int
    preferences_complete: bool
    account_type: Literal["customer"]
    created_at: datetime
    updated_at: datetime


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: RegisteredUser
