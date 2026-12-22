def get_order_sms_message(order, event):

    order_number = order.order_number

    if event == "order_placed":
        return (
            f"Thank you for your order! Your order "
            f"#{order_number} has been received successfully. "
            f"Our team will contact you shortly."
        )

    if event == "order_delivered":
        return (
            f"Your order #{order_number} has been successfully "
            f"delivered. Thank you for choosing SAFALOOM. "
            f"We hope to serve you again!"
        )

    raise ValueError("Unsupported SMS event.")