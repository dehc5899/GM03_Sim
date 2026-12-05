"""Typed access to the firmware-derived configuration in config/generated/."""
from .loader import (  # noqa: F401
    AntennaLayout,
    ChirpSequence,
    ModulationGroup,
    SPEED_OF_LIGHT,
    load_antenna_layout,
    load_chirp_sequences,
    load_modulation_groups,
)
