"""通过订单创建契约触发样例中的真实故障。"""

from order_demo.routes import post_order


def test_post_order_creates_order() -> None:
    """创建成功时应返回原商品标识和创建状态。"""
    assert post_order("SKU-123") == {"product_id": "SKU-123", "status": "created"}
