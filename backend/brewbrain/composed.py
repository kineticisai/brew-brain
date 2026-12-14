"""Read the model's reply, in the approved output format."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator


class Unusable(Exception):
    """The model's output cannot be turned into a recipe."""


class Grain(BaseModel):
    name: str
    percent: float = Field(gt=0, le=100)


class Boil(BaseModel):
    name: str
    use: Literal["boil"]
    minutes: int = Field(gt=0, le=180)
    ibu_share: float = Field(ge=0, le=100)


class Whirlpool(BaseModel):
    name: str
    use: Literal["whirlpool"]
    minutes: int = Field(ge=0, le=180)
    oz_per_gal: float = Field(gt=0, le=10)


class DryHop(BaseModel):
    name: str
    use: Literal["dry_hop"]
    days: int = Field(gt=0, le=60)
    oz_per_gal: float = Field(gt=0, le=10)


class MashStep(BaseModel):
    temp_f: int = Field(ge=90, le=212)
    minutes: int = Field(gt=0, le=240)


class FermentationStage(BaseModel):
    temp_f: int = Field(ge=30, le=110)
    days: int = Field(gt=0, le=365)


class ComposedRecipe(BaseModel):
    og: float = Field(gt=1.0, lt=1.2)
    ibu: float = Field(ge=0, le=150)
    grains: list[Grain] = Field(min_length=1, max_length=20)
    hops: list[Annotated[Boil | Whirlpool | DryHop, Field(discriminator="use")]] = Field(max_length=20)
    yeast: str
    mash: list[MashStep] = Field(min_length=1, max_length=8)
    fermentation: list[FermentationStage] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def shares_add_up(self):
        self._whole("grain percentages", [g.percent for g in self.grains])
        shares = [h.ibu_share for h in self.hops if h.use == "boil"]
        if shares:
            self._whole("boil IBU shares", shares)
        return self

    @staticmethod
    def _whole(what, values):
        # Allow for rounding.
        if not 98 <= sum(values) <= 102:
            raise ValueError(f"the {what} add up to {sum(values):g}, not 100")


def read(reply):
    try:
        return ComposedRecipe.model_validate_json(reply.strip())
    except ValidationError as problem:
        first = problem.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        message = first["msg"].removeprefix("Value error, ")
        raise Unusable(f"{where}: {message}" if where else message) from problem
