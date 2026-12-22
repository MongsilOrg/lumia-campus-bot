import asyncio
import logging

from repository.point_repository import fetch_point
from service.superbase import supabase

# 쿠폰 배정은 한 번에 하나씩 처리. 봇은 한 프로세스에서만 실행됨
_issue_lock = asyncio.Lock()

log = logging.getLogger("lumia-campus-bot.products")


async def _count_stock(product_name):
    response = (
        await supabase.table("store")
        .select("id", count="exact", head=True)
        .eq("store_name", product_name)
        .is_("user_id", "null")
        .execute()
    )
    return response.count or 0


# 상품별 재고(미할당 쿠폰 수) 조회
# return {"상품명": 재고수, ...}
async def fetch_product_stock(product_names):
    counts = await asyncio.gather(*(_count_stock(name) for name in product_names))
    return dict(zip(product_names, counts))


# return 상품 목록, {"상품명": 재고수}
async def fetch_products_with_stock():
    products = await fetch_product()
    stock = await fetch_product_stock([name for name, _cost, _image in products])
    return products, stock

# 상품 전체 조회
# return [[product_name : str , product_cost : int , product_image : str | None]]
async def fetch_product():
    response = (
        await supabase.table("products")
        .select("*")
        .order("id")
        .execute()
    )
    return [[data['product_name'], data['product_cost'], data.get('product_image')] for data in response.data]

# 상품추가
# return [id : int , name : str]
async def add_product(product_name , price , con , image_url = None):
    data = {
        "product_name" : product_name,
        "product_cost" : price,
        "product_image" : image_url,
        "constructor" : con,
    }
    res = await supabase.table("products").insert(data).execute()
    return [res.data[0]['id'],res.data[0]['product_name']] if res else None

# 상품 삭제
# return product_name : str
async def delete_product(product_name):
    res = await supabase.table("products").delete().eq("product_name", product_name).execute()
    if res.data and len(res.data) > 0:
        return res.data[0]['product_name']
    else:
        return None
    
# 상품 구매
# return 
# 상품이 없을 경우 = '주문하신 상품은 존재하지 않습니다 관리자에게 문의 주세요'
# 포인트가 부족할 경우 = '포인트가 부족합니다.'
# 재고가 없을 경우 = '재고가 없습니다 관리자에게 문의 주세요'
# return = [coupon code : str , point : int | None]
async def buy_product(user_id , product_name):
    async with _issue_lock:
        res = await supabase.rpc("buy_product", {'u_id': user_id, 'p_name': product_name}).execute()
    try:
        point = await fetch_point(user_id)
    except Exception:
        # 이미 끝난 구매를 실패로 처리하지 않음
        log.warning("[구매] 잔여 포인트 조회 실패: user=%s", user_id, exc_info=True)
        point = None
    return [res.data, point]

# 쿠폰 코드 추출
# 관리자들이 쿠폰 코드를 추출 할 때 사용 혹은 무료 코드도 사용 가능함.
# return
# 재고가 없는 경우 = '재고가 없습니다'
# return = coupon code : str
async def extract_coupon_code(user_id , product_name):
    async with _issue_lock:
        res = await supabase.rpc("extract_code", {'u_id': user_id, 'p_name': product_name}).execute()
    return res.data

# 유저가 이미 구매한 쿠폰 코드 조회
# return coupon_code : str | None
async def fetch_user_coupon(user_id, product_name):
    response = (
        await supabase.table("store")
        .select("store_product")
        .eq("user_id", user_id)
        .eq("store_name", product_name)
        .execute()
    )
    return response.data[0]['store_product'] if response.data else None
