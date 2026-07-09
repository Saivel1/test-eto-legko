import httpx

from app.config import settings


class KeitaroClient:
    def __init__(self):
        self._client: httpx.AsyncClient | None = None

    async def start(self):
        self._client = httpx.AsyncClient(
            base_url=settings.KEITARO_API_URL,
            headers={"Api-Key": settings.KEITARO_API_KEY},
            timeout=10.0,
        )

    async def stop(self):
        if self._client:
            await self._client.aclose()

    # ==== Creation Block ====

    async def create_campaign(self, payload: dict) -> dict:
        response = await self._client.post("/campaigns", json=payload)
        response.raise_for_status()
        return response.json()


    async def create_stream(self, payload: dict) -> dict:
        response = await self._client.post("/streams", json=payload)
        response.raise_for_status()
        return response.json()
    

    # ==== Getter block ====

    async def get_offers_list(self) -> list[dict]:
        response = await self._client.get("/offers")
        response.raise_for_status()
        return response.json()
    

    async def get_campaign_streams(self, id: int) -> list[dict]:
        response = await self._client.get(f"/campaigns/{id}/streams")
        response.raise_for_status()
        return response.json()

    
keitaro_client = KeitaroClient()
