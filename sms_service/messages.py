def get_order_sms_message(order, event):

    customer_name = order.full_name or "Customer"
    order_number = order.order_number

    if event == "order_placed":

        message = (
            f"Dear {customer_name}, Thank you for your order! "
            f"Order number: {order_number} has been received by SAFALOOM. "
            f"Our support team will contact you before processing."
            f"Track your order: https://www.safaloom.com/track-order/"
        )

        delivery_from = order.expected_delivery_from
        delivery_to = order.expected_delivery_to

        if delivery_from and delivery_to:
            if delivery_from == delivery_to:
                delivery_date = delivery_from.strftime("%d %b %Y")
            else:
                delivery_date = (
                    f"{delivery_from.strftime('%d %b')} - "
                    f"{delivery_to.strftime('%d %b %Y')}"
                )

            message += (
                f" Expected delivery: {delivery_date}. "
                f"Kindly wait until then."
            )

        elif delivery_from:
            delivery_date = delivery_from.strftime("%d %b %Y")
            message += (
                f" Expected delivery: {delivery_date}. "
                f"Kindly wait until then."
            )

        elif delivery_to:
            delivery_date = delivery_to.strftime("%d %b %Y")
            message += (
                f" Expected delivery: {delivery_date}. "
                f"Kindly wait until then."
            )

        message += " Thank you!"

        return message

    if event == "order_delivered":
        return (
            f"Dear {customer_name},"
            f"Order number: {order_number} has been delivered successfully. "
            f"Stay with SAFALOOM for more amazing products and offers . "
            f"Visit our website: https://www.safaloom.com/ "
            f"Thank you for choosing SAFALOOM!"
        )

    raise ValueError("Unsupported SMS event.")