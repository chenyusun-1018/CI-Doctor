"""旧版订单服务模块。"""


def create_order(product_id: str) -> dict[str, str]:
    """返回旧版订单的商品标识和创建状态，无需数据库。"""
    return {"product_id": product_id, "status": "created"}
