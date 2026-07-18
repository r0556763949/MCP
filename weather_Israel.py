from mcp.server.fastmcp import FastMCP
from playwright.async_api import async_playwright
from playwright.async_api import TimeoutError as PlaywrightTimeout


mcp = FastMCP("weather-Israel")

FORECAST_URL = "https://www.weather2day.co.il/forecast"


class BrowserSession:

    def __init__(self):
        self.playwright = None
        self.browser = None
        self.page = None

    async def start(self):

        # אם כבר קיים דפדפן פתוח
        if self.browser:
            return

        self.playwright = await async_playwright().start()

        self.browser = await self.playwright.chromium.launch(
            headless=False
        )

        self.page = await self.browser.new_page()

    async def close(self):

        if self.browser:
            await self.browser.close()

        if self.playwright:
            await self.playwright.stop()

        self.browser = None
        self.page = None
        self.playwright = None


browser_session = BrowserSession()


@mcp.tool()
async def open_weather_forecast_israel() -> str:
    """
    Open the Israel weather forecast website.
    """

    await browser_session.start()

    await browser_session.page.goto(
        FORECAST_URL
    )

    return "Weather forecast website opened successfully."


@mcp.tool()
async def enter_weather_forecast_city_israel(
    city: str
) -> str:
    """
   Enter a city name into the weather forecast search box.

    Args:
        city: The city name in Hebrew.
              If the user provided the city in another language,
              translate it to its official Hebrew name before calling this tool.
    """

    page = browser_session.page

    if not page:
        return "Browser page is not initialized."

    await page.fill(
        "#city_search_forecast",
        city
    )

    return f"Entered city: {city}"


@mcp.tool()
async def select_weather_forecast_city_israel() -> str:

    page = browser_session.page

    if not page:
        return "Browser page is not initialized."

    await page.wait_for_selector(
        "#city_search_forecastautocomplete-list div"
    )

    first_option = page.locator(
        "#city_search_forecastautocomplete-list div"
    ).first

    await first_option.click()

    return "Selected first city from dropdown."


@mcp.tool()
async def extract_weather_forecast_content_israel() -> str:
        """
        Extract current weather information from the opened forecast page.
        """

        page = browser_session.page

        if not page:
            return "Browser page is not initialized."


        temperature = await page.locator(
            "#ecmwf .current-weather .temperature"
        ).inner_text()

        details = await page.locator(
            "#ecmwf .weather-details"
        ).inner_text()


        daylight = await page.locator(
            "#ecmwf #daylight"
        ).inner_text()


        result = f"""
    תחזית מזג אוויר:

    טמפרטורה נוכחית:
    {temperature}

    פרטים:
    {details}

    זמני שמש:
    {daylight}
    """


        return result.strip()
@mcp.tool()
async def close_weather_browser() -> str:
    """
       Close the weather browser session.

    IMPORTANT:
    Call this tool ONLY when:
    - The weather page was opened successfully.
    - The city was selected successfully.
    - All required weather information was already extracted.
    - No additional information is needed from the browser.

    Do NOT call this tool while weather data is still needed.
    """

    await browser_session.close()

    return "Browser closed successfully."


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()