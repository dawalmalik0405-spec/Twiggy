from math import asin, ceil, cos, radians, sin, sqrt

# Approximate city centres for browsing without saved coordinates.
CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def delivery_point(customer: dict, city: str):
    for address in customer["addresses"]:
        if (
            address["id"] == customer["default_address_id"]
            and address["city"] == city
            and address.get("lat") is not None
            and address.get("lng") is not None
        ):
            return (address["lat"], address["lng"]), "default_address"
    return CENTRES[city], "city_center"


def travel(
    point: tuple[float, float], restaurant: dict, speed: float
) -> tuple[float, int]:
    lat1, lng1 = map(radians, point)
    lat2, lng2 = radians(restaurant["lat"]), radians(restaurant["lng"])
    a = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    )
    km = 2 * 6371 * asin(min(1, sqrt(a)))
    return km, ceil(km * 60 / speed)
