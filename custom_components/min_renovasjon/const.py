VERSION = "2.6.1"
NAME = "Min Renovasjon"
ISSUE_URL = "https://github.com/eyesoft/home_assistant_min_renovasjon/issues"
DOMAIN = "min_renovasjon"
CONF_STREET_NAME = "street_name"
CONF_STREET_CODE = "street_code"
CONF_HOUSE_NO = "house_no"
CONF_COUNTY_ID = "county_id"
CONF_DATE_FORMAT = "date_format"
DEFAULT_DATE_FORMAT = "%d/%m/%Y"


def address_unique_id(county_id: str, street_code: str, house_no: str) -> str:
    """Unique ID of a config entry: one entry per address."""
    return f"{county_id}_{street_code}_{house_no}"


CONST_KOMMUNE_NUMMER = "Kommunenr"
CONST_APP_KEY = "RenovasjonAppKey"
CONST_APP_KEY_VALUE = "AE13DEEC-804F-4615-A74E-B4FAC11F0A30"
CONF_FRACTION_IDS = "fraction_ids"
CONF_FRACTION_ID = "fraction_id"
ADDRESS_LOOKUP_URL = "https://ws.geonorge.no/adresser/v1/sok"
APP_CUSTOMERS_URL = "https://www.webatlas.no/wacloud/servicerepository/CatalogueService.svc/json/GetRegisteredAppCustomers"
# The Komtek API requires a token that only Norkart's proxy adds, so it can't be
# called directly. The first proxy is where the second one redirects to; the
# second is kept as a fallback in case the first one is moved again.
KOMTEK_PROXY_URLS = (
    "https://minrenovasjonweb.api.nkprod.no/edge/proxyserver.ashx",
    "https://norkartrenovasjon.azurewebsites.net/proxyserver.ashx",
)
KOMTEK_API_URL = "https://komteksky.norkart.no/MinRenovasjon.Api/api"
KOMTEK_CALENDAR_API_VERSION = "2"
NUM_MONTHS = 6
STARTUP_MESSAGE = f"""
-------------------------------------------------------------------
{NAME}
Version: {VERSION}
This is a custom integration!
If you have any issues with this you need to open an issue here:
{ISSUE_URL}
-------------------------------------------------------------------
"""