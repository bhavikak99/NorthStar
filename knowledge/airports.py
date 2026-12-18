"""Small airport table (hubs + common student destinations) for parsing and distance checks."""
import math

# IATA: (city, country, rights_region, lat, lon, min_connection_minutes)
# rights_region: EU (EU/EEA/Switzerland, EU261), UK (UK261), US, CA, OTHER
AIRPORTS = {
    "FRA": ("Frankfurt", "Germany", "EU", 50.03, 8.57, 45),
    "MUC": ("Munich", "Germany", "EU", 48.35, 11.79, 30),
    "BER": ("Berlin", "Germany", "EU", 52.37, 13.50, 45),
    "DUS": ("Dusseldorf", "Germany", "EU", 51.29, 6.77, 40),
    "HAM": ("Hamburg", "Germany", "EU", 53.63, 9.99, 40),
    "CDG": ("Paris", "France", "EU", 49.01, 2.55, 60),
    "AMS": ("Amsterdam", "Netherlands", "EU", 52.31, 4.76, 50),
    "DUB": ("Dublin", "Ireland", "EU", 53.42, -6.27, 60),
    "MAD": ("Madrid", "Spain", "EU", 40.47, -3.56, 60),
    "BCN": ("Barcelona", "Spain", "EU", 41.30, 2.08, 45),
    "FCO": ("Rome", "Italy", "EU", 41.80, 12.25, 60),
    "MXP": ("Milan", "Italy", "EU", 45.63, 8.72, 60),
    "ZRH": ("Zurich", "Switzerland", "EU", 47.46, 8.55, 40),
    "VIE": ("Vienna", "Austria", "EU", 48.11, 16.57, 30),
    "HEL": ("Helsinki", "Finland", "EU", 60.32, 24.96, 40),
    "ARN": ("Stockholm", "Sweden", "EU", 59.65, 17.92, 45),
    "CPH": ("Copenhagen", "Denmark", "EU", 55.62, 12.65, 45),
    "LIS": ("Lisbon", "Portugal", "EU", 38.77, -9.13, 60),
    "IST": ("Istanbul", "Turkey", "OTHER", 41.26, 28.74, 60),
    "LHR": ("London", "United Kingdom", "UK", 51.47, -0.45, 90),
    "MAN": ("Manchester", "United Kingdom", "UK", 53.35, -2.28, 60),
    "EDI": ("Edinburgh", "United Kingdom", "UK", 55.95, -3.36, 60),
    "DEL": ("Delhi", "India", "OTHER", 28.56, 77.10, 75),
    "BOM": ("Mumbai", "India", "OTHER", 19.09, 72.87, 75),
    "BLR": ("Bengaluru", "India", "OTHER", 13.20, 77.71, 75),
    "HYD": ("Hyderabad", "India", "OTHER", 17.24, 78.43, 75),
    "MAA": ("Chennai", "India", "OTHER", 12.99, 80.17, 75),
    "DXB": ("Dubai", "United Arab Emirates", "OTHER", 25.25, 55.36, 75),
    "DOH": ("Doha", "Qatar", "OTHER", 25.27, 51.61, 60),
    "AUH": ("Abu Dhabi", "United Arab Emirates", "OTHER", 24.43, 54.65, 60),
    "SIN": ("Singapore", "Singapore", "OTHER", 1.36, 103.99, 60),
    "HKG": ("Hong Kong", "Hong Kong", "OTHER", 22.31, 113.91, 60),
    "HND": ("Tokyo", "Japan", "OTHER", 35.55, 139.78, 60),
    "NRT": ("Tokyo Narita", "Japan", "OTHER", 35.77, 140.39, 60),
    "ICN": ("Seoul", "South Korea", "OTHER", 37.46, 126.44, 60),
    "PEK": ("Beijing", "China", "OTHER", 40.08, 116.58, 90),
    "PVG": ("Shanghai", "China", "OTHER", 31.14, 121.81, 90),
    "SYD": ("Sydney", "Australia", "OTHER", -33.94, 151.18, 90),
    "MEL": ("Melbourne", "Australia", "OTHER", -37.67, 144.84, 90),
    "JFK": ("New York", "United States", "US", 40.64, -73.78, 90),
    "EWR": ("Newark", "United States", "US", 40.69, -74.17, 90),
    "BOS": ("Boston", "United States", "US", 42.36, -71.01, 90),
    "ORD": ("Chicago", "United States", "US", 41.98, -87.90, 90),
    "SFO": ("San Francisco", "United States", "US", 37.62, -122.38, 90),
    "SJC": ("San Jose", "United States", "US", 37.36, -121.93, 60),
    "LAX": ("Los Angeles", "United States", "US", 33.94, -118.41, 90),
    "SEA": ("Seattle", "United States", "US", 47.45, -122.31, 90),
    "IAD": ("Washington", "United States", "US", 38.95, -77.46, 90),
    "ATL": ("Atlanta", "United States", "US", 33.64, -84.43, 90),
    "DFW": ("Dallas", "United States", "US", 32.90, -97.04, 90),
    "IAH": ("Houston", "United States", "US", 29.99, -95.34, 90),
    "YYZ": ("Toronto", "Canada", "CA", 43.68, -79.63, 90),
    "YVR": ("Vancouver", "Canada", "CA", 49.19, -123.18, 90),
    "YUL": ("Montreal", "Canada", "CA", 45.47, -73.74, 90),
    "LOS": ("Lagos", "Nigeria", "OTHER", 6.58, 3.32, 90),
    "NBO": ("Nairobi", "Kenya", "OTHER", -1.32, 36.93, 60),
}

# Airlines whose home base puts them under EU261 / UK261 when flying *into* the EU / UK
EU_CARRIERS = {"LH": "Lufthansa", "AF": "Air France", "KL": "KLM", "IB": "Iberia", "AZ": "ITA Airways",
               "LX": "SWISS", "OS": "Austrian", "SN": "Brussels Airlines", "SK": "SAS", "AY": "Finnair",
               "EI": "Aer Lingus", "TP": "TAP", "LO": "LOT", "FR": "Ryanair", "VY": "Vueling", "EW": "Eurowings"}
UK_CARRIERS = {"BA": "British Airways", "VS": "Virgin Atlantic", "U2": "easyJet"}
OTHER_CARRIERS = {"AI": "Air India", "6E": "IndiGo", "EK": "Emirates", "QR": "Qatar Airways", "EY": "Etihad",
                  "TK": "Turkish Airlines", "SQ": "Singapore Airlines", "UA": "United", "AA": "American",
                  "DL": "Delta", "AC": "Air Canada", "WS": "WestJet", "QF": "Qantas", "NH": "ANA", "JL": "JAL"}
ALL_CARRIERS = {**EU_CARRIERS, **UK_CARRIERS, **OTHER_CARRIERS}

DEFAULT_MCT = 60


def find_airport(token: str) -> str | None:
    t = token.strip().lower()
    if t.upper() in AIRPORTS:
        return t.upper()
    for code, (city, *_rest) in AIRPORTS.items():
        if city.lower() == t:
            return code
    return None


def city_index() -> dict[str, str]:
    """lowercase city name -> IATA, for scanning free text."""
    out = {}
    for code, (city, *_rest) in AIRPORTS.items():
        out.setdefault(city.lower(), code)
    out.update({"bangalore": "BLR", "new delhi": "DEL", "bombay": "BOM", "madras": "MAA", "nyc": "JFK",
                "munchen": "MUC", "münchen": "MUC", "narita": "NRT", "heathrow": "LHR"})
    return out


def distance_km(a: str, b: str) -> float | None:
    if a not in AIRPORTS or b not in AIRPORTS:
        return None
    lat1, lon1 = map(math.radians, AIRPORTS[a][3:5])
    lat2, lon2 = map(math.radians, AIRPORTS[b][3:5])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def label(code: str | None) -> str:
    return f"{AIRPORTS[code][0]} ({code})" if code in AIRPORTS else (code or "unknown")
