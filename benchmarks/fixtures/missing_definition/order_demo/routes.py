"""用普通 Python 函数模拟订单路由。"""

from order_demo import order_service


def post_order(product_id: str) -> dict[str, str]:
    """调用订单服务，返回包含商品标识和订单状态的结果。"""
    return order_service.create_order(product_id)
