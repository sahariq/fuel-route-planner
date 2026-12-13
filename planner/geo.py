"""Small distance helpers."""

import numpy as np
from numpy.typing import ArrayLike

EARTH_RADIUS_MILES = 3958.8


def to_unit_vectors(lat: ArrayLike, lon: ArrayLike) -> np.ndarray:
    """Degrees to points on a sphere of radius 1, so straight-line search works anywhere."""
    lat, lon = np.radians(lat), np.radians(lon)
    return np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def chord_to_miles(chord: ArrayLike) -> np.ndarray:
    """Length of a straight line through the unit sphere to miles along the surface."""
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.clip(chord / 2, 0, 1))


def miles_to_chord(miles: float) -> float:
    return 2 * np.sin(miles / EARTH_RADIUS_MILES / 2)


def miles_between(lat1: ArrayLike, lon1: ArrayLike, lat2: ArrayLike, lon2: ArrayLike) -> np.ndarray:
    """Great-circle distance. Accepts single numbers or numpy arrays."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(a))
