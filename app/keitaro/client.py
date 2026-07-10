import httpx

from app.config import settings


class KeitaroClient:
    """Thin async wrapper around the Keitaro Admin API."""

    def __init__(self):
        self._client: httpx.AsyncClient | None = None

    async def start(self):
        """Opens the underlying httpx client for the app's lifetime."""
        self._client = httpx.AsyncClient(
            base_url=settings.KEITARO_API_URL,
            headers={"Api-Key": settings.KEITARO_API_KEY},
            timeout=10.0,
        )

    async def stop(self):
        """Closes the underlying httpx client, if one is open."""
        if self._client:
            await self._client.aclose()

    @property
    def _client_or_raise(self) -> httpx.AsyncClient:
        """Returns the open httpx client.

        Raises:
          AssertionError: If `start()` has not been called yet.
        """
        assert self._client is not None, "KeitaroClient.start() must be called before making requests"
        return self._client

    # ==== Creation Block ====

    async def create_campaign(self, payload: dict) -> dict:
        """Creates a campaign in Keitaro.

        Args:
          payload: Campaign fields as expected by `POST /campaigns`.

        Returns:
          The created campaign as returned by Keitaro.

        Raises:
          httpx.HTTPStatusError: If Keitaro responds with a non-2xx status.
        """
        response = await self._client_or_raise.post("/campaigns", json=payload)
        response.raise_for_status()
        return response.json()


    async def create_stream(self, payload: dict) -> dict:
        """Creates a stream in Keitaro.

        Args:
          payload: Stream fields as expected by `POST /streams`.

        Returns:
          The created stream as returned by Keitaro.

        Raises:
          httpx.HTTPStatusError: If Keitaro responds with a non-2xx status.
        """
        response = await self._client_or_raise.post("/streams", json=payload)
        response.raise_for_status()
        return response.json()


    # ==== Getter block ====

    async def get_offers_list(self) -> list[dict]:
        """Fetches all offers configured in Keitaro.

        Returns:
          Raw offer list as returned by Keitaro.

        Raises:
          httpx.HTTPStatusError: If Keitaro responds with a non-2xx status.
        """
        response = await self._client_or_raise.get("/offers")
        response.raise_for_status()
        return response.json()


    async def get_campaign_streams(self, id: int) -> list[dict]:
        """Fetches the streams of a campaign from Keitaro.

        Args:
          id: Keitaro campaign id.

        Returns:
          Raw stream list as returned by Keitaro.

        Raises:
          httpx.HTTPStatusError: If Keitaro responds with a non-2xx status.
        """
        response = await self._client_or_raise.get(f"/campaigns/{id}/streams")
        response.raise_for_status()
        return response.json()


    # ==== Update block ====

    async def update_stream_offers(self, id: int, offers: list[dict]):
        """Replaces the offer list of a stream in Keitaro.

        Args:
          id: Keitaro stream id.
          offers: New offer list for the stream.

        Returns:
          The updated stream as returned by Keitaro.

        Raises:
          httpx.HTTPStatusError: If Keitaro responds with a non-2xx status.
        """
        payload = {'offers': offers}
        response = await self._client_or_raise.put(f"/streams/{id}", json=payload)
        response.raise_for_status()
        return response.json()

    
keitaro_client = KeitaroClient()
