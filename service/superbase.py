import os

from supabase import acreate_client, AsyncClient, AsyncClientOptions

url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")

supabase: AsyncClient | None = None

async def init_supabase():
    global supabase
    supabase = await acreate_client(url, key, AsyncClientOptions(postgrest_client_timeout=15))
