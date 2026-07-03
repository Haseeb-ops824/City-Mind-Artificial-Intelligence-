"""constants.py - Shared grid constants."""

EMPTY = 0
RESIDENTIAL = 1
HOSPITAL = 2
SCHOOL = 3
INDUSTRIAL = 4
POWER_PLANT = 5
AMBULANCE_DEPOT = 6
POLICE_STATION = 7

TYPE_NAMES = {
    EMPTY: "Empty",
    RESIDENTIAL: "Residential",
    HOSPITAL: "Hospital",
    SCHOOL: "School",
    INDUSTRIAL: "Industrial",
    POWER_PLANT: "Power Plant",
    AMBULANCE_DEPOT: "Ambulance Depot",
    POLICE_STATION: "Police Station",
}

TYPE_COLORS = {
    EMPTY: (60, 80, 60),
    RESIDENTIAL: (100, 180, 100),
    HOSPITAL: (220, 220, 255),
    SCHOOL: (255, 220, 120),
    INDUSTRIAL: (160, 140, 120),
    POWER_PLANT: (200, 160, 80),
    AMBULANCE_DEPOT: (80, 160, 200),
    POLICE_STATION: (40, 60, 200),
}

ILLEGAL_AMBULANCE = {INDUSTRIAL, POWER_PLANT}

INF = float("inf")
